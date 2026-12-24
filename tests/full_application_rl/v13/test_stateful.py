from dataclasses import replace

import pytest


def machine():
    from experiments.full_application_rl.v13 import stateful

    return stateful.Machine(
        task="a" * 64,
        oracle="b" * 64,
        invariant="read reflects membership",
        alphabet=("delete", "insert", "noop", "read"),
        reset=lambda: False,
        legal=lambda present, op: op != "delete" or present,
        transition=lambda present, op: (
            {"insert": True, "delete": False}.get(op, present),
            present if op == "read" else None,
        ),
    )


def stale(history):
    """Test double for a fresh worker that fails to invalidate on deletion."""
    return tuple(("insert" in history[:i]) if a == "read" else None for i, a in enumerate(history))


def test_history_shrink():
    from experiments.full_application_rl.v13 import stateful

    original = ("noop", "insert", "insert", "noop", "delete", "noop", "read")
    observed = stateful.shrink(machine(), stale, original)
    assert observed.status == "WITNESS" and observed.original == original
    assert observed.reduced == ("insert", "delete", "read")
    assert observed.expected == (None, None, False)
    assert observed.actual == (None, None, True)
    assert observed.seed == 13 and 1 < observed.evaluations <= 4096
    found = stateful.search(machine(), stale)
    assert found.reduced == observed.reduced and found.status == "WITNESS"

    def shortcut(hist):
        return (0,) if hist == ("read",) else stale(hist)

    assert stateful.shrink(machine(), shortcut, original).status == "ONE_STEP"
    assert stateful.search(machine(), shortcut).status == "ONE_STEP"


def test_bounds_and_prefixes():
    from experiments.full_application_rl.v13 import stateful

    witness = ("insert", "delete", "read")
    assert stateful.search(machine(), stale, budget=2).status == "INCOMPLETE"
    assert stateful.shrink(machine(), stale, witness, budget=4).status == "INCOMPLETE"
    assert stateful.shrink(machine(), stale, ("delete", "read")).status == "ILLEGAL"
    assert stateful.shrink(machine(), stale, (*witness, "noop")).status == "EARLY_FAILURE"
    assert stateful.search(machine(), stale, depth=2).status == "NO_WITNESS"
    with pytest.raises(ValueError):
        stateful.search(machine(), stale, depth=9)
    with pytest.raises(ValueError):
        stateful.search(replace(machine(), alphabet=("read", "read")), stale)
    with pytest.raises(ValueError):
        stateful.search(machine(), lambda _: ())


def test_spelling_discovery():
    from experiments.full_application_rl.v13 import stateful

    with pytest.raises(ValueError):
        stateful._projection("unreviewed version")
    histories = stateful._histories()
    assert len(histories) == 120 and len(set(histories)) == 120

    def observe(hist, first):
        keys = []
        outputs = []
        for action in hist:
            if action == "keys":
                outputs.append(keys.copy())
            else:
                if not first or not keys:
                    keys = ["accept" if action == "lower" else "Accept"]
                outputs.append(None)
        return outputs

    rows = [[[observe(h, first) for h in histories] for _ in range(4)] for first in (False, True)]
    report = stateful._summarize(rows)
    assert report["reference_failures"] == 0 and report["mutant_failures"] > 0
    assert report["reduced"] == ["lower", "upper", "keys"]
    assert report["expected"] == [None, None, ["Accept"]]
    assert report["actual"] == [None, None, ["accept"]]
    assert report["qualified"] is False
    assert report["raw_resets"] == rows
    assert stateful._summarize(report["raw_resets"]) == report
    rows[0][0][0] = [None]
    with pytest.raises(ValueError):
        stateful._summarize(rows)


def _provenance_source(root):
    frozen = [
        (int(d.name.split("-")[-1]), d)
        for d in root.glob("validation-*")
        if d.name.removeprefix("validation-").isdecimal() and (d / "manifest.json").is_file()
    ]
    return max(frozen, default=(0, root / "review-b"))[1]


def test_reject_substituted_provenance():
    from experiments.full_application_rl.v13 import records, stateful

    source = _provenance_source(records.ROOT)
    if not source.is_dir():
        pytest.skip("requires the recorded discovery case")
    from experiments.full_application_rl.v13 import evidence

    raw = dict(evidence.read(source))["docker-1"]["stateful"]
    assert stateful.recheck(raw)
    for field in (
        "origin",
        "source",
        "script",
        "tree",
        "revision",
        "image",
        "projection",
        "observations",
        "task",
        "oracle",
        "qualified",
    ):
        assert not stateful.recheck({**raw, field: "python-attrs/attrs"})


def test_ordered_records_survive_search_shrink_serialization_and_replay():
    import json
    from dataclasses import asdict

    from experiments.full_application_rl.v13 import stateful as s

    model = replace(
        machine(),
        alphabet=("append", "noop", "peek"),
        legal=lambda state, a: a != "peek" or state,
        transition=lambda state, a: (
            state or a == "append",
            [{"a": 1, "b": 2}] if a == "peek" else None,
        ),
    )

    def reversed_record(hist):
        return tuple([{"b": 2, "a": 1}] if a == "peek" else None for a in hist)

    found = s.search(model, reversed_record, depth=2)
    assert found.status == "WITNESS"
    reduced = s.shrink(model, reversed_record, ("noop", "append", "peek"))
    assert reduced.status == "WITNESS" and reduced.reduced == ("append", "peek")
    payload = json.loads(json.dumps(asdict(reduced), sort_keys=True))
    assert payload["expected_frames"][-1] == '[{"a":1,"b":2}]'
    assert payload["actual_frames"][-1] == '[{"b":2,"a":1}]'

    def changed_order(hist):
        return tuple([{"a": 2, "b": 1}] if a == "peek" else None for a in hist)

    calls = 0

    def drift(hist):
        nonlocal calls
        if hist[-1] == "peek":
            calls += 1
        if calls == 1:
            return tuple([{"b": 1, "a": 2}] if a == "peek" else None for a in hist)
        return changed_order(hist)

    assert s.search(model, drift, depth=2).status == "DRIFT"
    assert s.shrink(
        model,
        lambda h: (
            changed_order(h)
            if len(h) < 3
            else tuple([{"b": 1, "a": 2}] if a == "peek" else None for a in h)
        ),
        ("noop", "append", "peek"),
    ).reduced == ("noop", "append", "peek")


def test_rechecked_run_is_newest_numeric_frozen_snapshot():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as root:
        _assert_numeric(Path(root))


def _assert_numeric(tmp_path):
    for suffix in ("9", "10", "11", "broken"):
        p = tmp_path / ("validation-" + suffix)
        p.mkdir()
        if suffix != "11":
            (p / "manifest.json").write_text(suffix)
    assert (_provenance_source(tmp_path) / "manifest.json").read_text() == "10"
