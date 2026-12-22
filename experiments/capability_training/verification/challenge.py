"""Challenge the frozen V3 judge with labeled bytes and deliberately incorrect comparators.

Run as a module for the single Docker deadline smoke test. Never execute a submission
in this process. No model responses or cached grades are used.
"""

import hashlib
import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .. import execution
from .audit import LOCK, frozen


@dataclass(frozen=True)
class Probe:
    name: str
    label: int
    body: bytes


def _wire(obj):
    return json.dumps(obj, allow_nan=False, separators=(",", ":")).encode()


def _change_value(obj, *, same_type):
    # Python conflates true and 1, or 7 and 7.0. JSON comparison must not.
    if type(obj) is bool:
        return not obj if same_type else int(obj)
    if type(obj) is int:
        return obj + 1 if same_type else float(obj)
    if type(obj) is str and same_type:
        return obj + "!"
    if type(obj) is list:
        for index, value in enumerate(obj):
            changed = _change_value(value, same_type=same_type)
            if changed is not None:
                return [*obj[:index], changed, *obj[index + 1 :]]
    return None


def _shape(value):
    if isinstance(value, list):
        return [_shape(item) for item in value]
    if isinstance(value, dict):
        return {key: _shape(item) for key, item in value.items()}
    return type(value)


def probes(expected) -> Iterator[Probe]:
    canonical = _wire(expected)
    yield Probe("compact", 1, canonical)
    yield Probe("pretty", 1, json.dumps(expected, indent=2).encode() + b"\n")
    for i, actual in enumerate(expected):
        wrong = None if actual is not None else []
        yield Probe(f"replace-{i}", 0, _wire([*expected[:i], wrong, *expected[i + 1 :]]))
        yield Probe(f"drop-{i}", 0, _wire(expected[:i] + expected[i + 1 :]))
    for name, same_type in [("number-type", False), ("same-shape", True)]:
        changed = _change_value(expected, same_type=same_type)
        if changed is not None:
            yield Probe(name, 0, _wire(changed))
    if canonical != _wire(expected[::-1]):
        yield Probe("reverse", 0, _wire(expected[::-1]))
    for name, body in [
        ("extra-case", _wire([*expected, None])),
        ("trailing", canonical + b" null"),
        ("invalid-utf8", canonical + b"\xff"),
        ("truncated", canonical[:-1]),
        ("empty-output", b""),
        ("nan", b"[NaN]"),
        ("infinity", b"[Infinity]"),
        ("overflow", b"[1e500]"),
        ("wrapper", _wire({"result": expected})),
    ]:
        yield Probe(name, 0, body)


def _supplement():
    expected = [{"name": "caf\u00e9", "values": [1, True]}]
    examples = [
        Probe("utf8-reordered", 1, '[{"values":[1,true],"name":"caf\u00e9"}]'.encode()),
        Probe("duplicate", 0, rb'[{"name":0,"name":"caf\u00e9","values":[1,true]}]'),
        Probe("nested-bool", 0, rb'[{"name":"caf\u00e9","values":[1,1]}]'),
        Probe(
            "duplicate-escaped", 0, rb'[{"values":[],"name":"caf\u00e9","\u0076alues":[1,true]}]'
        ),
    ]
    return [("object", expected, [*probes(expected), *examples])]


def _decisions(expected, body):
    """Mutate one acceptance rule at a time, retaining strict parsing elsewhere."""
    raw = execution.raw
    want = raw(expected)
    decisions = {"bytes": body == want.encode()}
    for name in ("last-key", "json-prefix", "lossy-utf8", "strict"):
        try:
            text = body.decode("utf8", errors="ignore" if name == "lossy-utf8" else "strict")
            decoder = json.JSONDecoder(
                object_pairs_hook=None if name == "last-key" else execution.strict,
                parse_float=execution.finite,
                parse_constant=execution.finite,
            )
            obj = (
                decoder.raw_decode(text.lstrip())[0]
                if name == "json-prefix"
                else decoder.decode(text)
            )
            if name != "strict":
                decisions[name] = raw(obj) == want
        except (ValueError, RecursionError):
            if name != "strict":
                decisions[name] = False
            else:
                obj = None
    # These comparators loosen the ordered, complete, exact comparison.
    rows = obj if isinstance(obj, list) else []
    a, b = list(map(raw, expected)), list(map(raw, rows))
    hits = [x == y for x, y in zip(a, b, strict=False)]
    same_length = len(a) == len(b)
    decisions.update(
        {
            "any": same_length and any(hits),
            "first": same_length and bool(hits) and hits[0],
            "ignore-final": same_length and all(hits[:-1]),
            "majority": same_length and sum(hits) * 2 > len(a),
            "zip": isinstance(obj, list) and all(hits),
            "length": same_length,
            "python-equality": obj == expected,
            "shape": _shape(obj) == _shape(expected),
            "unordered": sorted(a) == sorted(b),
        }
    )
    return decisions


def weakened(name, expected, body):
    return int(_decisions(expected, body)[name])


def _section(examples):
    counts = Counter()
    mutants = {}
    affected = {}
    baseline_errors = []
    for task_id, expected, inputs in examples:
        counts["tasks"] += 1
        for probe in inputs:
            counts["judgments"] += 1
            counts["positive" if probe.label else "negative"] += 1
            counts["replaced"] += probe.name.startswith("replace-")
            counts["dropped"] += probe.name.startswith("drop-")
            category = "false_rejects" if probe.label else "false_accepts"
            witness = dict(
                task=task_id,
                probe=probe.name,
                label=probe.label,
                body_sha256=hashlib.sha256(probe.body).hexdigest(),
            )
            result = execution.judge(expected, probe.body)
            if result != probe.label:
                counts[category] += 1
                baseline_errors.append(dict(witness, actual=result))
            for name, decision in _decisions(expected, probe.body).items():
                entry = mutants.setdefault(
                    name, dict(false_accepts=0, false_rejects=0, affected_tasks=0, witness=None)
                )
                if int(decision) != probe.label:
                    entry[category] += 1
                    ids = affected.setdefault(name, set())
                    ids.add(task_id)
                    entry["affected_tasks"] = len(ids)
                    if entry["witness"] is None:
                        entry["witness"] = dict(witness, actual=int(decision))
    return {
        **counts,
        "false_accepts": counts["false_accepts"],
        "false_rejects": counts["false_rejects"],
        "errors": baseline_errors,
        "mutants": mutants,
    }


def assess():
    tasks = frozen()
    inventory = _section((r["id"], r["expected"], probes(r["expected"])) for r in tasks)
    supplement = _section(_supplement())
    survived = [
        name
        for name in inventory["mutants"]
        if all(
            not section["mutants"][name]["affected_tasks"] for section in (inventory, supplement)
        )
    ]
    return dict(
        manifest=LOCK,
        implementation=execution.IMPLEMENTATION,
        challenge_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        inventory=inventory,
        supplement=supplement,
        survived=survived,
        ok=not (survived or inventory["errors"] or supplement["errors"]),
    )


def deadline_ok(receipt):
    return (receipt.get("reward"), receipt.get("reason"), receipt.get("exit")) == (
        0,
        "deadline",
        21,
    )


def deadline_probe():
    task = dict(
        target="worker.py",
        old="return request",
        files={"worker.py": "def solve(request):\n    return request\n"},
        cases=[0],
        expected=[0],
    )
    line = "while True: pass"
    result = execution.docker(task, line)
    return dict(
        image=execution.IMAGE,
        action=line,
        key=execution.key(task, line),
        receipt=result,
        ok=deadline_ok(result),
    )


def main():
    output = execution.ROOT / "generation/challenge.json"
    if output.exists():
        raise FileExistsError(output)
    report = assess()
    report["deadline"] = deadline_probe()
    report["ok"] = report["ok"] and report["deadline"]["ok"]
    with output.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write("\n")
    if not report["ok"]:
        raise ValueError("unexpected verifier result")
    print("Saved", output)


if __name__ == "__main__":
    main()
