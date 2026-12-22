"""Require all three controls for every task, plus independent verifier mutation tests."""

import hashlib
import json
import time
from collections import Counter

from ..execution import Grader
from ..generation import manifest, tasks
from ..pilot import ROOT

LOCK = "389e87d852373f95158bcbb464a6ef546893f2fd849d50571b7187d91ec4fa6b"


def frozen():
    data = (ROOT / "generation/manifest.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != LOCK or json.loads(data) != manifest():
        raise ValueError("generation drift")
    return tasks()


def check():
    rows = frozen()
    grader = Grader(workers=5)
    started = time.monotonic()
    cases = [(t, field) for t in rows for field in ("old", "new", "alternate")]
    receipt = grader.many([(t, t[field]) for t, field in cases])
    checks = [
        dict(id=t["id"], version=f, expected=int(f != "old"), **entry)
        for (t, f), entry in zip(cases, receipt, strict=True)
    ]
    bad = [r for r in checks if r["reward"] != r["expected"]]
    out = dict(
        elapsed=time.monotonic() - started,
        count=len(checks),
        manifest=LOCK,
        controls=checks,
        reasons=Counter(r["reason"] for r in checks),
        bad=bad,
    )
    (ROOT / "generation/docker-controls.json").write_text(json.dumps(out, indent=2))
    print(
        out["count"],
        out["reasons"],
        round(out["elapsed"], 2),
        "s",
        len(bad),
        "unexpected",
        flush=True,
    )
    if bad:
        raise ValueError("unsound control")


if __name__ == "__main__":
    check()
