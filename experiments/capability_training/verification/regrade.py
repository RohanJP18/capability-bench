"""Repeat the grading audit in a separate, new directory. No model calls."""

import json
import time
from collections import Counter

from experiments.capability_training.execution import Grader
from experiments.capability_training.verification.offline import frozen, stream

from ..pilot import ROOT


def main():
    ts = {t["id"]: t for t in frozen()}
    root = ROOT / "audit-executions"
    root.mkdir()
    original = {}
    for r in stream(ROOT / "evidence/test.jsonl"):
        if r["reward"] is not None:
            pair = (r["id"], r["line"])
            fingerprint = (r["reward"], r["reason"], r["grade_key"])
            if original.setdefault(pair, fingerprint) != fingerprint:
                raise ValueError("earlier results disagree")
    grade = Grader(root, workers=5)
    t0 = time.monotonic()
    ev = grade.many([(ts[i], line) for i, line in original], refresh=True)
    results = [
        dict(
            id=i,
            line=line,
            match=tuple(v[k] for k in ("reward", "reason", "grade_key")) == original[i, line],
            **v,
        )
        for (i, line), v in zip(original, ev, strict=True)
    ]
    output = dict(
        elapsed=time.monotonic() - t0, matched=sum(r["match"] for r in results), rows=results
    )
    assert not any(r["from_cache"] for r in results)
    (root / "replay-grades.json").write_text(json.dumps(output, indent=2), encoding="utf8")
    print(output["elapsed"], output["matched"], len(results), Counter(r["reason"] for r in results))
    assert all(r["match"] for r in results)


if __name__ == "__main__":
    main()
