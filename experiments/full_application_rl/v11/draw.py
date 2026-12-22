"""Row-local random streams. Sample from exactly the distribution recorded."""

import copy
import math
import random
import time

from ..core import digest


def streams(index, window, size):
    return [int(digest(["v11.draw.1", index, window, i])[:16], 16) for i in range(size)]


class Draw:
    def __init__(self, keys, allowed=None):
        if not keys or len(set(keys)) != len(keys):
            raise ValueError("duplicate stream")
        if allowed is not None and (not allowed or len(set(allowed)) != len(allowed)):
            raise ValueError("mask")
        self.allowed = allowed
        self.rng = [random.Random(key) for key in keys]
        self.steps = []
        self.first = None

    def __call__(self, input_ids, scores):
        import torch

        if self.first is None:
            self.first = time.monotonic()
        if scores.shape[0] != len(self.rng):
            raise ValueError("rows")
        logits = scores if self.allowed is None else scores[:, self.allowed]
        lp = (logits.float() / 0.8).log_softmax(-1)
        if not bool(lp.isfinite().all()):
            raise ValueError("non-finite scores")
        cdf = lp.exp().cumsum(-1, dtype=torch.float64)
        u = cdf.new_tensor([[g.random()] for g in self.rng])
        ix = torch.searchsorted(cdf, u * cdf[:, -1:], right=True).clamp_max(lp.shape[1] - 1)
        chosen = ix if self.allowed is None else ix.new_tensor(self.allowed)[ix]
        self.steps.append(
            torch.cat((chosen.float(), lp.gather(1, ix), -(lp.exp() * lp).sum(1, keepdim=True)), 1)
        )
        return torch.full_like(scores, -float("inf")).scatter_(1, chosen, 0.0)

    def stats(self):
        import torch

        return torch.stack(self.steps, 1).cpu().tolist()


def summarize(tokens, stats, eos, letter):
    if not tokens or len(tokens) != len(stats):
        raise ValueError("empty or mismatched")
    stop = tokens.index(eos) + 1 if eos in tokens else len(tokens)
    tokens = tokens[:stop]
    items = stats[:stop]
    if tokens != [int(t[0]) for t in items] or any(
        not math.isfinite(p) or p > 0 for _, p, _ in items
    ):
        raise ValueError("sample drift")
    return dict(
        tokens=tokens,
        lp=[s[1] for s in items],
        entropy=[s[2] for s in items],
        complete=bool(eos in tokens or (letter and len(tokens) == 1)),
    )


def generate(model, tok, prompt, keys, letter, cap=96):
    import torch
    from transformers import LogitsProcessorList

    prefix = tok.apply_chat_template(
        [dict(role="user", content=prompt)],
        tokenize=True,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    if not 0 < len(prefix) <= 4096 or not 1 <= len(keys) <= 4:
        raise ValueError("input limit")
    allowed = None
    if letter:
        ids = [tok.encode(x, add_special_tokens=False) for x in "ABCD"]
        if any(len(xs) != 1 for xs in ids):
            raise ValueError("letters")
        allowed = [xs[0] for xs in ids]
    drawer = Draw(keys, allowed)
    x = torch.tensor([prefix] * len(keys), device="cuda")
    cfg = copy.deepcopy(model.generation_config)
    cfg.do_sample = False
    cfg.top_k = cfg.top_p = cfg.temperature = cfg.min_p = None
    cfg.repetition_penalty = 1.0
    cfg.max_new_tokens = 1 if letter else cap
    cfg.pad_token_id = tok.pad_token_id
    cfg.eos_token_id = tok.eos_token_id
    torch.cuda.reset_peak_memory_stats()
    start = time.monotonic()
    with torch.inference_mode():
        y = model.generate(
            input_ids=x,
            attention_mask=torch.ones_like(x),
            generation_config=cfg,
            logits_processor=LogitsProcessorList([drawer]),
            use_cache=True,
            use_model_defaults=False,
        )
    outputs = y[:, len(prefix) :].tolist()
    stats = drawer.stats()
    elapsed = time.monotonic() - start
    records = []
    for rng, tokens, row in zip(keys, outputs, stats, strict=True):
        sample = summarize(tokens, row, tok.eos_token_id, letter)
        ids = sample["tokens"]
        if not letter and sample["complete"]:
            ids = ids[:-1]
        sample.update(rng=rng, text=tok.decode(ids, skip_special_tokens=False))
        records.append(sample)
    return dict(
        prefix=prefix,
        mask=allowed,
        rows=records,
        elapsed=elapsed,
        first=drawer.first - start,
        padded=len(outputs[0]) * len(outputs),
        allocated=torch.cuda.max_memory_allocated(),
        reserved=torch.cuda.max_memory_reserved(),
        free=torch.cuda.mem_get_info()[0],
    )
