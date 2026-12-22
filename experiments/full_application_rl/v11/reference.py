"""Adjudicate public-only programming reviews. No agent calls in this module."""

import json
import sys

from .. import evidence, sandbox
from ..core import digest
from ..replay import require
from ..store import Ledger
from . import calibrate as c
from . import revision, tasks
from . import submission as s

ROOT = s.ROOT / "reference"


def apply(item, text):
    index = item["ticket"]
    task = tasks.build(index)
    view = tasks.public(task)
    require(
        index in range(24) and s.prompt(task, view, "open") == item["prompt"], "wrong public input"
    )
    files, status = s.apply(view, "open", text)
    return task, files, status


def run(audit=False):
    sandbox.ROOT = ROOT
    lock = json.loads((c.OUT / "lock.json").read_bytes())
    seen = {}
    with evidence.Archive(ROOT) if audit else Ledger(ROOT) as db:
        for side in range(2):
            requests = json.loads((ROOT / f"public-{side}.json").read_bytes())
            replies = json.loads((ROOT / f"replies-{side}.json").read_bytes())
            require([r["ticket"] for r in requests] == list(range(side, 24, 2)), "partition")
            require(set(replies) == {str(r["ticket"]) for r in requests}, "incomplete reviews")
            for item in requests:
                i = item["ticket"]
                name = str(i)
                reply = replies[name]
                task, files, status = apply(item, reply)
                require(
                    digest(item["prompt"]) == lock["prompts"][f"base-1-{i:02}-open"], "prompt drift"
                )
                panels = [task, tasks.build(i, seed=s.SEEDS[1]), revision.panel(i)]
                pairs = list(zip(panels, [*s.SEEDS, revision.VERSION], strict=True))
                cfg = dict(
                    public=digest(item),
                    response=reply,
                    reviewer=side,
                    keys=[s.key(t, k, files) for t, k in pairs],
                )
                if not audit:
                    db.start(name, cfg)
                    db.finish(name, dict(grades=[s.grade(t, k, files, status) for t, k in pairs]))
                evidence.config(db, name, cfg)
                grades = db.get(name)["grades"]
                require(
                    [r["contract_key"] for r in grades] == cfg["keys"]
                    and all(
                        r["snapshot"] == digest(files) and r["status"] == status for r in grades
                    ),
                    "receipt",
                )
                from .analysis import verify_grade

                seen[name] = [
                    verify_grade(t, files, k, status, g)
                    for (t, k), g in zip(pairs, grades, strict=True)
                ]
        require(
            len(seen) == db.db.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 24, "coverage"
        )
    metrics = dict(
        count=24,
        passed=[sum(row[k] == 1 for row in seen.values()) for k in range(3)],
        missing=sum(None in row for row in seen.values()),
        by_ticket=seen,
    )
    if audit:
        require(metrics == json.loads((ROOT / "report.json").read_bytes()), "review report drift")
    else:
        c.persist(ROOT / "report.json", metrics)
    print(metrics)


if __name__ == "__main__":
    run("--audit" in sys.argv)
