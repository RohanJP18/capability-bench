"""A V9 episode exposes the V8 command interface and a configurable finite horizon."""

import copy
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from .. import core, pilot, runtime, sandbox
from .. import policy as p
from ..generation import factory as f
from ..replay import require
from . import grammar

CAP = 2040


class Episode(core.Episode):
    def __init__(self, task, seed, execute, turns):
        super().__init__(task, seed, execute)
        require(turns in (12, 24), "horizon")
        self.horizon = turns

    @property
    def left(self):
        return min(p.PER_TURN, CAP - self.tokens)

    def observation(self):
        return super().observation().rsplit(" ", 1)[0] + " " + str(self.horizon - len(self.log))

    def step(self, action, generated=0):
        require(type(generated) is int and 0 <= generated <= self.left, "over budget")
        event = super().step(action, generated)
        if self.reason == "turn_limit" and len(self.log) < self.horizon:
            self.reason = None
        if self.tokens == CAP and self.reason in (None, "turn_limit"):
            self.reason = "token_limit"
        return event


def packs(episodes):
    by_cap = defaultdict(list)
    for i, e in enumerate(episodes):
        if not e.done:
            by_cap[e.left].append(i)
    return sorted(by_cap.items())


def timeout(eps):
    for e in eps:
        if not e.done:
            e.reason = "agent_deadline"


def judge(t, e):
    if not e.done:
        raise RuntimeError("unfinished episode")
    if e.reason != "submitted":
        return dict(reward=None if e.reason == "infrastructure" else 0, reason=e.reason)
    return runtime.grade(e.submit(), t["cases"], t["expected"])


def sample(model, tok, eps, rng, limit, constrained):
    import torch
    from transformers import LogitsProcessorList

    prefixes = [p.observe(tok, e) for e in eps]
    width = max(map(len, prefixes))
    ids = torch.tensor(p.c.pad(prefixes, width, tok.pad_token_id), device="cuda")
    mask = torch.tensor(p.c.pad([[1] * len(x) for x in prefixes], width, 0), device="cuda")
    cfg = copy.deepcopy(model.generation_config)
    cfg.do_sample = True
    cfg.temperature = 0.8
    cfg.top_p = 1.0
    cfg.top_k = 0
    cfg.repetition_penalty = 1.0
    cfg.eos_token_id = tok.eos_token_id
    cfg.pad_token_id = tok.pad_token_id
    cfg.max_new_tokens = limit
    procs = LogitsProcessorList()
    if constrained:
        procs.append(grammar.Processor(tok, [e.files for e in eps], width))
    torch.manual_seed(rng)
    with torch.inference_mode():
        y = model.generate(
            input_ids=ids,
            attention_mask=mask,
            generation_config=cfg,
            use_model_defaults=False,
            use_cache=True,
            top_k=0,
            top_p=1.0,
            logits_processor=procs,
        )
    out = []
    for i, (prefix, tokens) in enumerate(zip(prefixes, y[:, width:].tolist(), strict=True)):
        complete = tok.eos_token_id in tokens
        if complete:
            tokens = tokens[: tokens.index(tok.eos_token_id) + 1]
        if constrained:
            require(grammar.validate(tok, eps[i].files, tokens), "mask violation")
        text = tok.decode(tokens, skip_special_tokens=True)
        out.append(
            dict(
                label=tokens,
                prefix=prefix,
                response=text,
                action=text if complete else "",
                generated=len(tokens),
                slot=i,
                rng=rng,
                complete=complete,
            )
        )
    return out


def play(model, tok, tasks, cfg, checkpoint):
    import torch

    eps = [Episode(f.expose(t), cfg["rng"], sandbox.execute, cfg["turns"]) for t in tasks]
    torch.cuda.reset_peak_memory_stats()
    start = time.monotonic()
    stop = start + cfg["seconds"]
    stats = []
    late = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for j in range(cfg["turns"]):
            active = packs(eps)
            if not active:
                break
            for group, (limit, indices) in enumerate(active):
                begin = time.monotonic()
                if begin >= stop:
                    timeout(eps)
                    break
                rng = cfg["rng"] + 8 * j + group
                decisions = sample(
                    model, tok, [eps[i] for i in indices], rng, limit, cfg["grammar"]
                )
                mid = time.monotonic()
                if mid > stop:
                    late.append(
                        dict(turn=j, indices=indices, decisions=decisions, seconds=mid - start)
                    )
                    timeout(eps)
                    break
                jobs = [
                    pool.submit(p.transition, eps[i], decision)
                    for i, decision in zip(indices, decisions, strict=True)
                ]
                events = [job.result() for job in jobs]
                timestamp = time.monotonic()
                timing = dict(
                    turn=j,
                    pack=group,
                    indices=indices,
                    generation=mid - begin,
                    tools=timestamp - mid,
                    elapsed=timestamp - start,
                    limit=limit,
                )
                stats.append(timing)
                checkpoint(timing, events)
            if time.monotonic() >= stop:
                timeout(eps)
                break
    elapsed = time.monotonic() - start
    rows = []
    for t, e in zip(tasks, eps, strict=True):
        record = pilot.record(e, cfg["job"] + "-" + t["id"])
        vote = judge(t, e)
        rows.append(
            dict(task=t["id"], trial=record, verdict=vote, link=core.digest([record, vote]))
        )
    return dict(
        rows=rows, stats=stats, seconds=elapsed, late=late, peak=torch.cuda.max_memory_allocated()
    )
