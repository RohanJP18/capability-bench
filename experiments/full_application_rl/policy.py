"""One resident offline policy. Every row is sampled, including repeated actions."""

import copy
import json
import time
from concurrent.futures import ThreadPoolExecutor

from experiments.capability_training.fetch import REV
from experiments.capability_training.pilot import ROOT as V7
from experiments.capability_training.training import compute as c
from experiments.capability_training.training.experiment import sha

from . import core
from .sandbox import execute

WIDTH = 4096
PER_TURN = 170
POLICIES = [("base", 0)] + [
    (arm, seed) for arm in ("public", "ours", "uniform", "adaptive") for seed in c.SEEDS
]


def adapter_path(arm, seed):
    return V7 / "adapters" / f"{arm}-{seed}" / "adapter_model.safetensors"


def verify():
    lock = json.loads((V7 / "freeze-test.json").read_bytes())["verified_adapters"]
    got = {f"{a}-{s}": sha(adapter_path(a, s)) for a, s in POLICIES[1:]}
    if lock != got:
        raise ValueError("adapter drift")
    return got


def base():
    weights = json.loads((V7 / "weights.json").read_bytes())
    if (
        weights["rev"] != REV
        or len(weights["files"]) != 10
        or any(sha(V7 / "model" / n) != h for n, h in weights["files"].items())
    ):
        raise ValueError("base changed")
    return weights


def load(model, a, s):
    import torch
    from peft import get_peft_model_state_dict, set_peft_model_state_dict
    from safetensors.torch import load_file

    if a == "base":
        c.reset(model, 0)
        if any(torch.count_nonzero(p) for n, p in model.named_parameters() if "lora_B" in n):
            raise ValueError("nonzero LoRA")
    else:
        state = load_file(adapter_path(a, s))
        if set(state) != set(get_peft_model_state_dict(model)):
            raise ValueError("LoRA keys")
        set_peft_model_state_dict(model, state)
        after = get_peft_model_state_dict(model)
        if not all(torch.equal(v, after[k].cpu()) for k, v in state.items()):
            raise ValueError("adapter reload")
    model.eval()


def observe(tok, e):
    def render(memory):
        return tok.apply_chat_template(
            [dict(role="user", content=e.observation()), *memory],
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
        )

    memory = []
    out = render([])
    if len(out) > WIDTH:
        raise ValueError("public ticket exceeds context")
    for r in reversed(e.log):
        reply = f"{r['status']}: {r['output']}\nNext command only."
        memory = [
            dict(role="assistant", content=r["action"]),
            dict(role="user", content=reply),
        ] + memory
        current = render(memory)
        if len(current) > WIDTH:
            break
        out = current
    return out


def transition(e, decision):
    r = e.step(decision["action"], decision["generated"])
    r.update(decision)
    return r


def sample(model, tok, episodes, rng):
    import torch

    prefixes = [observe(tok, e) for e in episodes]
    width = max(map(len, prefixes))
    x = torch.tensor(c.pad(prefixes, width, tok.pad_token_id), device="cuda")
    attention = torch.tensor(c.pad([[1] * len(row) for row in prefixes], width, 0), device="cuda")
    cfg = copy.deepcopy(model.generation_config)
    cfg.do_sample = True
    cfg.top_p = 1.0
    cfg.top_k = 0
    cfg.temperature = 0.8
    cfg.repetition_penalty = 1.0
    cfg.max_new_tokens = PER_TURN
    cfg.pad_token_id = tok.pad_token_id
    cfg.eos_token_id = tok.eos_token_id
    torch.manual_seed(rng)
    with torch.inference_mode():
        result = model.generate(
            input_ids=x,
            attention_mask=attention,
            generation_config=cfg,
            use_model_defaults=False,
            top_k=0,
            top_p=1.0,
            use_cache=True,
        )
    decisions = []
    for slot, (prefix, ids) in enumerate(zip(prefixes, result[:, width:].tolist(), strict=True)):
        complete = tok.eos_token_id in ids
        if complete:
            ids = ids[: ids.index(tok.eos_token_id) + 1]
        text = tok.decode(ids, skip_special_tokens=True)
        decisions.append(
            dict(
                action=text if complete else "",
                generated=len(ids),
                complete=complete,
                response=text,
                prefix=prefix,
                label=ids,
                rng=rng,
                slot=slot,
            )
        )
    return decisions


def rollout(model, tok, tasks, rng, trace=None):
    import torch

    torch.cuda.reset_peak_memory_stats()
    start = time.monotonic()
    tools = execute
    episodes = [core.reset(t, rng, tools) for t in tasks]
    rounds = []
    with ThreadPoolExecutor(max_workers=3) as workers:
        for j in range(core.MAX_TURNS):
            active = [e for e in episodes if not e.done]
            if not active:
                break
            t = time.monotonic()
            rows = sample(model, tok, active, rng + j)
            sampled = time.monotonic()
            if sampled - start > core.TIME:
                for e in active:
                    e.reason = "agent_deadline"
                break
            jobs = [workers.submit(transition, e, r) for e, r in zip(active, rows, strict=True)]
            for f in jobs:
                f.result()
            rounds.append(
                dict(active=len(active), generation=sampled - t, tools=time.monotonic() - sampled)
            )
            if trace:
                trace(j, episodes)
            if time.monotonic() - start >= core.TIME:
                for e in active:
                    if not e.done:
                        e.reason = "agent_deadline"
                break
    return episodes, dict(
        timing=rounds, elapsed=time.monotonic() - start, peak=torch.cuda.max_memory_allocated()
    )


def smoke():
    from .core import ROOT

    base()
    model, tok = c.initialize()
    load(model, "base", 0)
    # Development fixture is unrelated to the study applications.
    t = core.Public(
        "The addition function returns the wrong sum. Read worker.py, fix it and submit.",
        {
            "worker.py": (
                "import json, sys\nfor line in sys.stdin:\n"
                "    a,b = json.loads(line)\n    print(a - b)\n"
            )
        },
        [[2, 3]],
        [5],
    )
    episodes, summary = rollout(model, tok, [t] * 5, 70801)
    print(summary, flush=True)
    out = dict(timing=summary, status=[[r["status"] for r in e.log] for e in episodes])
    (ROOT / "smoke.json").write_text(json.dumps(out, indent=2))
    print(out["status"], flush=True)


if __name__ == "__main__":
    smoke()
