"""First-edit teacher forcing only. No gradient or policy sampling."""

import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean

from .. import policy, sandbox
from ..core import digest
from ..store import Ledger
from ..v9 import train
from ..v9.trial import Episode
from . import calibrate, diversity, submission, tasks

OUT = submission.ROOT / "loss"
OLD = OUT.parents[1] / "v10"
SPEC = Path("specs/006-critique-remediation/loss.md")


def summary(rows):
    clusters = defaultdict(list)
    for r in rows:
        if not math.isfinite(r["s"]) or r["s"] < 0 or r["n"] <= 0:
            raise ValueError("invalid score")
        clusters[r["cluster"]].append(r["s"] / r["n"])
    tokens = sum(r["n"] for r in rows)
    return dict(
        tickets=len(rows),
        clusters=len(clusters),
        tokens=tokens,
        token_nll=sum(r["s"] for r in rows) / tokens,
        ticket_nll=mean(r["s"] / r["n"] for r in rows),
        cluster_nll=mean(mean(v) for v in clusters.values()),
    )


def data(tok):
    old = [
        z
        for line in (OLD / "clean.jsonl").read_text().splitlines()
        if (z := json.loads(line))["turn"] == 4
    ]
    if len(old) != 96 or len({r["id"] for r in old}) != 96:
        raise ValueError("roster")
    new = []
    for i in range(24):
        t = tasks.build(i)
        view = tasks.public(t)
        name, n = submission.location(t, view)
        ep = Episode(view, 8257, sandbox.execute, 24)
        for act, status in zip(
            ["read worker.py", "test", f"read {name}"], ["read", "executed", "read"], strict=True
        ):
            if ep.step(act)["status"] != status:
                raise ValueError((i, act))
        prefix = policy.observe(tok, ep)
        command = f"edit {name} {n} {t['edits'][0][1].strip()}"
        if ep.step(command)["status"] != "edited" or ep.files != t["files"]:
            raise ValueError((i, command))
        label = tok.encode(command, add_special_tokens=False) + [tok.eos_token_id]
        new.append(dict(id=t["id"], prefix=prefix, label=label))
    for r in old + new:
        line = tok.decode(r["label"][:-1])
        if not line.startswith("edit ") or r["label"][-1] != tok.eos_token_id:
            raise ValueError("canonical edit")
        r["cluster"] = digest(diversity._line(line.split(maxsplit=3)[3]))
    return {"seen": old, "dev": new}


def report(rows):
    result = {}
    for split, size in (("seen", 96), ("dev", 24)):
        for arm in ("base", "clean-17"):
            records = [r for r in rows if r["split"] == split and r["arm"] == arm]
            if len(records) != size or len({x["id"] for x in records}) != size:
                raise ValueError("coverage")
            for r in records:
                if r["n"] != len(r["lp"]) or r["s"] != -math.fsum(r["lp"]):
                    raise ValueError("tokens")
            result[split + "/" + arm] = dict(
                **summary(records),
                mean_prefix=mean(x["prefix_tokens"] for x in records),
                mean_edit=mean(x["n"] for x in records),
            )
    return result


def run():
    import torch

    if (OUT / "jobs.sqlite").exists():
        raise FileExistsError("preserve results")
    base = policy.base()
    adapter = json.loads((OLD / "evaluation-lock.json").read_bytes())["policies"]["clean-17"]
    sandbox.ROOT = OUT
    OUT.mkdir(exist_ok=True, parents=True)
    model, tok = policy.c.initialize()
    rows = []
    splits = data(tok)
    cfg = dict(
        data=digest(splits),
        base=digest(base),
        adapter=adapter,
        plan=digest(SPEC.read_text(encoding="utf8")),
    )

    def score(batch):
        return [p.tolist() for p in policy.c.likelihood(model, tok, batch)]

    with Ledger(OUT) as db, torch.inference_mode():
        db.start("loss", cfg)
        for arm in ("base", "clean-17"):
            if arm == "base":
                policy.load(model, "base", 0)
            else:
                train.load_adapter(model, OLD / "adapters" / arm, adapter)
            for split, items in splits.items():
                for i in range(0, len(items), 2):
                    batch = items[i : i + 2]
                    for r, lp in zip(batch, score(batch), strict=True):
                        rows.append(
                            dict(
                                arm=arm,
                                split=split,
                                id=r["id"],
                                n=len(r["label"]),
                                cluster=r["cluster"],
                                prefix_tokens=len(r["prefix"]),
                                lp=lp,
                                s=-math.fsum(lp),
                            )
                        )
        train.load_adapter(model, OLD / "adapters" / "clean-17", adapter)
        again = score(splits["seen"][:2])
        drift = max(
            abs(a - b)
            for x, y in zip(rows[120:122], again, strict=True)
            for a, b in zip(x["lp"], y, strict=True)
        )
        result = dict(**cfg, cells=report(rows), max_abs_lp_change=drift)
        db.finish("loss", dict(report=result, rows=rows, repeat=again))
        calibrate.persist(OUT / "report.json", result)
        print(result)


if __name__ == "__main__":
    run()
