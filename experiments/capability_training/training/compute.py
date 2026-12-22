"""Frozen NF4 policy and a small LoRA head. Logits only at completion positions."""

import json
import random
import time

from experiments.coding_rl_v2.package import digest

from ..execution import Grader
from ..pilot import ROOT
from .policy import action, advantage, mask, prompt

SEEDS = (17, 29, 43)
WIDTH = 448
TEMP = 0.8


def pad(rows, width, pad_id):
    if any(len(r) > width for r in rows):
        raise ValueError("truncation prohibited")
    return [[pad_id] * (width - len(row)) + row for row in rows]


def sft_plan(public, ours, seed):
    if len(public) != 40 or len(ours) != 40:
        raise ValueError("fixed SFT design")
    rng = random.Random(seed)
    plans = []
    for _ in range(4):
        x = rng.sample(public, len(public))
        y = rng.sample(ours, len(ours))
        for i in range(0, len(x), 8):
            groups = [x[i : i + 8], y[i : i + 8]]
            budget = min(sum(len(r["label"]) for r in g) for g in groups)
            step = []
            for group in groups:
                masks = mask([r["label"] for r in group], budget, rng.randrange(2**31))
                step.append([dict(r, mask=m) for r, m in zip(group, masks, strict=True)])
            plans.append(step)
    return plans


def advantages(batch):
    if len(batch) != 4:
        raise ValueError("incomplete group")
    if None in batch:
        return [0.0] * 4
    return advantage(batch)


def initialize():
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    torch.set_num_threads(3)
    torch.manual_seed(17)
    tok = AutoTokenizer.from_pretrained(ROOT / "model", local_files_only=True, padding_side="left")
    config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=False,
    )
    base = AutoModelForCausalLM.from_pretrained(
        ROOT / "model",
        local_files_only=True,
        use_safetensors=True,
        device_map={"": 0},
        dtype=torch.bfloat16,
        quantization_config=config,
        attn_implementation="sdpa",
    )
    model = get_peft_model(
        base,
        LoraConfig(
            r=8,
            lora_alpha=16,
            lora_dropout=0.0,
            bias="none",
            target_modules=["q_proj", "v_proj"],
            task_type="CAUSAL_LM",
        ),
    )
    assert all("lora_" in n for n, p in model.named_parameters() if p.requires_grad)
    model.eval()
    return model, tok


def reset(model, seed):
    import math

    import torch

    torch.manual_seed(seed)
    with torch.no_grad():
        for name, p in model.named_parameters():
            if "lora_A" in name:
                torch.nn.init.kaiming_uniform_(p, a=math.sqrt(5))
            elif "lora_B" in name:
                p.zero_()


def observation(tok, t):
    return tok.apply_chat_template(
        [dict(role="user", content=prompt(t))],
        add_generation_prompt=True,
        enable_thinking=False,
        tokenize=True,
    )


def encode(tok, t):
    if t["split"] != "train":
        raise ValueError("training only")
    return dict(
        id=t["id"],
        prefix=observation(tok, t),
        label=tok.encode(t["new"], add_special_tokens=False) + [tok.eos_token_id],
    )


def likelihood(model, tok, batch, temp=1.0, width=None):
    import torch

    seq = [r["prefix"] + r["label"][:-1] for r in batch]
    width = width or max(map(len, seq))
    x = torch.tensor(pad(seq, width, tok.pad_token_id), device="cuda")
    attention = torch.tensor(pad([[1] * len(s) for s in seq], width, 0), device="cuda")
    core = model.get_base_model()
    hidden = core.model(
        input_ids=x,
        attention_mask=attention,
        use_cache=False,
        position_ids=(attention.cumsum(-1) - 1).clamp(min=0),
    ).last_hidden_state
    # Last prompt position predicts the first completion token. Return every target logp.
    flat = torch.cat([h[-len(r["label"]) :] for h, r in zip(hidden, batch, strict=True)])
    logits = core.lm_head(flat).float() / temp
    y = torch.tensor([k for r in batch for k in r["label"]], device="cuda")
    lp = -torch.nn.functional.cross_entropy(logits, y, reduction="none")
    return list(torch.split(lp, [len(r["label"]) for r in batch]))


def trained(model):
    return [p for p in model.parameters() if p.requires_grad]


def optimize(model, optimizer):
    import torch

    norm = torch.nn.utils.clip_grad_norm_(trained(model), 1.0, error_if_nonfinite=True)
    optimizer.step()
    optimizer.zero_grad(set_to_none=True)
    return float(norm.item())


def supervise(model, tok, plan, arm, steps=20):
    import torch

    optimizer = torch.optim.AdamW(trained(model), lr=2e-4, weight_decay=0.0)
    model.train()
    logs = []
    for i, parts in enumerate(plan[:steps]):
        batch = parts[0 if arm == "public" else 1]
        n = sum(sum(r["mask"]) for r in batch)
        losses = []
        for pos in range(0, len(batch), 2):
            chunk = batch[pos : pos + 2]
            prob = likelihood(model, tok, chunk, width=WIDTH)
            loss = (
                -sum(
                    (p * torch.tensor(r["mask"], device="cuda")).sum()
                    for p, r in zip(prob, chunk, strict=True)
                )
                / n
            )
            loss.backward()
            losses.append(loss.detach())
            del prob, loss
        norm = optimize(model, optimizer)
        logs.append(
            dict(
                step=i,
                tokens=n,
                loss=float(sum(losses).item()),
                grad_norm=norm,
                ids=[r["id"] for r in batch],
            )
        )
        if (i + 1) % 5 == 0:
            print("SFT", arm, i + 1, round(logs[-1]["loss"], 3), flush=True)
    model.eval()
    return logs


def sample(model, tok, tasks, draws, rngseed, batch_size=20):
    import copy

    import torch

    model.eval()
    torch.manual_seed(rngseed)
    inputs = [(t, observation(tok, t), d) for t in tasks for d in range(draws)]
    # Sampling without top-k, top-p or repetition reweighting. No rewards in prompts.
    cfg = copy.deepcopy(model.generation_config)
    cfg.do_sample = True
    cfg.top_k = 0
    cfg.top_p = 1.0
    cfg.temperature = TEMP
    cfg.repetition_penalty = 1.0
    cfg.max_new_tokens = 48
    cfg.pad_token_id = tok.pad_token_id
    cfg.eos_token_id = tok.eos_token_id
    rows = []
    for i in range(0, len(inputs), batch_size):
        # EOS timing in one batch cannot shift the next batch's draw schedule.
        batch_seed = rngseed + i // batch_size
        torch.manual_seed(batch_seed)
        group = inputs[i : i + batch_size]
        width = max(len(p) for _, p, _ in group)
        x = torch.tensor(pad([p for _, p, _ in group], width, tok.pad_token_id), device="cuda")
        with torch.inference_mode():
            out = model.generate(
                input_ids=x,
                attention_mask=(x != tok.pad_token_id).long(),
                generation_config=cfg,
                use_model_defaults=False,
                top_p=1.0,
                top_k=0,
                use_cache=True,
            )
        for (task, prefix, draw), label in zip(group, out[:, width:].tolist(), strict=True):
            done = tok.eos_token_id in label
            if done:
                label = label[: label.index(tok.eos_token_id) + 1]
            text = tok.decode(label, skip_special_tokens=True)
            rows.append(
                dict(
                    id=task["id"],
                    repo=task["repo"],
                    draw=draw,
                    prefix=prefix,
                    label=label,
                    text=text,
                    line=action(text),
                    complete=done,
                    rng=batch_seed,
                    prompt_hash=digest(prefix),
                )
            )
        del out
    return rows


def assess(grader, tasks, samples):
    table = {t["id"]: t for t in tasks}
    todo = [(table[r["id"]], r["line"]) for r in samples if r["complete"]]
    grades = iter(grader.many(todo))
    return [
        {**r, **(next(grades) if r["complete"] else dict(reward=None, reason="truncated"))}
        for r in samples
    ]


def probe():
    import torch

    from ..verification.audit import frozen
    from .public_data import validate

    rows = frozen()
    start = time.monotonic()
    model, tok = initialize()
    x = [encode(tok, r) for r in validate()]
    x = sorted(x, key=lambda r: (len(r["label"]), r["id"]))[:40]
    y = [encode(tok, r) for r in rows if r["split"] == "train"]
    print("max length", max(len(r["label"]) + len(r["prefix"]) for r in x + y), flush=True)
    print("model loaded", time.monotonic() - start, flush=True)
    dev = [r for r in rows if r["split"] == "dev"]
    reset(model, 17)
    seeds = sample(model, tok, dev, 2, 19001)
    r = assess(Grader(), dev, seeds)
    (ROOT / "development.json").write_text(json.dumps(r, indent=2), encoding="utf8")
    print(
        "development",
        sum(s["reward"] or 0 for s in r),
        len(r),
        time.monotonic() - start,
        flush=True,
    )
    before = time.monotonic()
    a = supervise(model, tok, sft_plan(x, y, 17), "public", steps=1)
    print(a, torch.cuda.max_memory_allocated(), time.monotonic() - before, flush=True)
    print("smoke weights discarded")


if __name__ == "__main__":
    probe()
