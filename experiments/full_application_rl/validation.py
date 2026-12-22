"""Expanded authored inputs, command-level negative controls and wire policy review."""

import json
import time

from . import runtime, sandbox
from .catalog import partition, publish, read, stream
from .core import digest
from .generation import factory as f
from .store import Ledger

SECOND = 781231


def cross(main, new):
    if not main or len(main) != len(new):
        raise ValueError("grid")
    for a, b in zip(main, new, strict=True):
        if not (
            a["ok"]
            and b["ok"]
            and a["private"] != b["private"]
            and all(a[k] == b[k] for k in ("id", "public", "starter"))
        ):
            raise ValueError("changed public projection or failed control")
    return len(main)


def changes(before, after):
    names = {(1, 1): "intact", (1, 0): "regressions", (0, 1): "repairs", (0, 0): "unresolved"}
    counters = dict.fromkeys(names.values(), 0)
    for a, b in zip(before, after, strict=True):
        counters[names[a, b]] += 1
    return counters


def wire():
    tests = [
        ("ordering", [{"a": 1, "b": 2}], ' {"b":2, "a":1}\n', 1),
        ("dup", [{"n": 1}], '{"n":4,"n":1}', 0),
        ("boolean", [1], "true", 0),
        ("decimal", [2], "2.0", 0),
        ("overflow", [0], "1e99999", 0),
        ("nan", [1], "NaN", 0),
        ("blank", [0], "0\n\n", 0),
        ("extra", [None], "null\n0", 0),
        ("order", [1, 2], "2\n1", 0),
        ("empty", [[]], "", 0),
        ("unicode", ["α"], '"\\u03b1"\n', 1),
    ]

    def permissive(expected, text):
        return [json.loads(s) for s in text.splitlines()] == expected

    def last(expected, text):
        return sandbox.raw([json.loads(s) for s in text.splitlines()]) == sandbox.raw(expected)

    mutants = {
        "python coercion": permissive,
        "last duplicate key wins": last,
        "first answer": lambda y, x: sandbox.score([y[0]], x.splitlines()[0]),
        "sorted rows": lambda y, x: sandbox.score(sorted(y), "\n".join(sorted(x.splitlines()))),
        "byte equality": lambda y, x: x == "\n".join(map(sandbox.raw, y)),
    }
    detected = {m: [] for m in mutants}
    bad = []
    for name, answer, text, expected in tests:
        if sandbox.score(answer, text) != expected:
            bad.append(name)
        for m, fn in mutants.items():
            try:
                out = fn(answer, text)
            except (ValueError, IndexError, TypeError):
                out = 0
            if int(out) != expected:
                detected[m].append(name)
    return dict(
        ok=not bad and all(detected.values()), detected=detected, bad=bad, probes=len(tests)
    )


def negative():
    cases = [
        (
            "identity",
            "import os,json,sys\n"
            "for line in sys.stdin: print(json.dumps([os.getuid(),os.getgid()]))",
            [[65534, 65534]],
            "pass",
        ),
        ("syntax", "if this is not python!", [1], "candidate_exit"),
        ("nonfinite", "print('NaN')", [1], "mismatch"),
        ("duplicate", 'print(\'{"id":1,"id":2}\')', [{"id": 2}], "mismatch"),
        (
            "role",
            "from pathlib import Path\n"
            "print(int(any(Path(s).exists() for s in "
            "['/tests','/solution','/var/run/docker.sock'])))",
            [0],
            "pass",
        ),
        ("exit", "raise SystemExit(2)", [1], "candidate_exit"),
        ("wall", "import time\ntime.sleep(9)", [1], "deadline"),
        ("bytes", "import sys\nsys.stdout.buffer.write(b'\\xff')", [1], "mismatch"),
        ("extra", "print(3)\nprint(4)", [3], "mismatch"),
    ]
    records = {}
    for name, source, target, reason in cases:
        record = runtime.grade({"worker.py": source}, [1], target)
        if record["reason"] != reason or record["reward"] != int(reason == "pass"):
            raise ValueError(name, record)
        records[name] = record
    return records


def run():
    initial = read()
    with Ledger() as db:
        name = "cross-audit-v2"
        if db.get(name):
            print(db.get(name))
            return
        db.start(name, dict(seed=SECOND, manifest=digest(initial)))
        wire_check = wire()
        if not wire_check["ok"]:
            raise ValueError("wire format")
        commands = negative()
        out = []
        start = time.monotonic()
        for j, batch, duration in stream(2, partition(), lambda g: f.inspect_group(g, SECOND)):
            job = f"second-{j}"
            db.start(job, dict(sequence=j))
            db.finish(job, dict(rows=batch, elapsed=duration))
            out.extend(batch)
        out.sort(key=lambda r: r["id"])
        n = cross(initial, out)
        summary = dict(
            tasks=n,
            seed=SECOND,
            controls=n * 9,
            cases=sum(r["cases"] for r in out),
            manifest=digest(out),
            wire=wire_check,
            commands=commands,
            elapsed=time.monotonic() - start,
        )
        db.finish(name, summary)
        publish("independent-seed.json", summary)
        print(n, summary["elapsed"], wire_check, flush=True)


if __name__ == "__main__":
    run()
