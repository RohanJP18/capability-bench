from concurrent.futures import ThreadPoolExecutor

import pytest

from experiments.full_application_rl.v13.benchmark import bounded, capacity, detect


def test_admission():
    assert capacity(4, 1024, 1280, 8, 512) == 1
    assert capacity(8, 1023, 4096, 4, 512) == 0
    assert capacity(8, 2048, 1279, 3, 512) == 0
    assert capacity(2, 16384, 8192, 8, 512) == 1
    assert capacity(8, 16 * 1024, 50 * 1024, 8, 512, production=True) == 4
    assert capacity(8, 8 * 1024, 50 * 1024, 8, 512, production=True) == 0
    with pytest.raises(ValueError):
        capacity(4, 1024, 2048, 0, 512)
    data = detect(".")
    assert data["cpu"] > 0 and data["ram"] > 0 and data["disk"] > 0


def test_backpressure_and_failures():
    pending = []

    def source():
        for n in range(17):
            pending.append(n)
            assert len(pending) <= 4
            yield n

    with ThreadPoolExecutor(max_workers=2) as ex:
        out = []
        for i in bounded(ex, abs, source(), 2):
            assert i == pending.pop(0)
            out.append(i)
        assert out == list(range(17))
        with pytest.raises(ValueError):
            list(bounded(ex, int, ["invalid"], 1))
        with pytest.raises(ValueError):
            list(bounded(ex, abs, [], 0))


def test_measured_worker_and_backpressure():
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import benchmark as b

    with TemporaryDirectory() as tmp:
        values, row = b.measure(abs, [-3, -4, -5], tmp, 1, 512)
        assert values == [3, 4, 5] and row["queue_cap"] == 2
        assert row["admitted"] == 1 and row["limit_mib"] == 512
        assert row["wall_ns"] > 0


def test_locate_true_original_coordinates():
    from experiments.full_application_rl.v13 import benchmark as b

    source = "def cost(n):\n    value=n*2\n    return value <= 10\n"
    site = {"edit": {"path": "a.py", "line": 3}}
    rows = b.localization_control({"a.py": source}, [site])
    assert rows["attempted"] == 1
    assert rows["localized"] == 1 and rows["whole_precision"] == "1/3"
    assert rows["oracle_precision"] == "1"
    assert rows["oracle_recall"] == "1"


def test_timeout_terminates_discovery_pool():
    import time
    from multiprocessing import active_children
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import benchmark as b

    before = {c.pid for c in active_children()}
    t = time.monotonic()
    with TemporaryDirectory() as tmp, pytest.raises(TimeoutError):
        b.measure(time.sleep, [9], tmp, 1, deadline=0.3)
    assert time.monotonic() - t < 5
    assert not {c.pid for c in active_children()} - before


def test_truth_uses_changed_continuation_in_starter():
    from experiments.full_application_rl.v13 import benchmark as b
    from experiments.full_application_rl.v13 import mutation

    src = {"pkg/a.py": "def f(x,y):\n    return max(\n        x,\n        y,\n    )\n"}
    (edit,) = mutation.proposals(src)
    result = b.localization_control(src, [dict(edit=edit)])
    assert result["localized"] == 1
    # Swapping the arguments preserves line breaks. Both lines changed out of four.
    assert result["oracle_precision"] == "1" and result["whole_precision"] == "1/2"


def test_public_marker_scan_uses_full_production_tree():
    from experiments.full_application_rl.v13 import benchmark, mutation

    base = {
        "pkg/a.py": "def pick(x):\n    if x:\n        return 2\n    return 0\n",
        "tests/test_a.py": "if True: pass",
    }
    # Recreate the retired constant-guard edit with a bound identity.
    import hashlib

    from experiments.full_application_rl.v13.records import digest

    path = "pkg/a.py"
    data = base[path].encode()
    offset = data.index(b"x:")
    edit = dict(
        path=path,
        fn="pick",
        first=1,
        file_id=hashlib.sha256(data).hexdigest(),
        start=offset,
        end=offset + 1,
        before="x",
        after="True",
        line=2,
        op="guard",
    )
    edit["id"] = digest(edit)
    item = benchmark.starters_with_markers(base, [edit], "snapshot")[0]
    assert item["marker_lines"] == [["pkg/a.py", 2]]
    distracted = benchmark.starters_with_markers(
        {**base, "pkg/b.py": "if False: pass"}, [edit], "another"
    )[0]
    assert distracted["marker_lines"] == [["pkg/a.py", 2], ["pkg/b.py", 1]]
    assert item["starter"] != distracted["starter"]
    ordinary = {"pkg/x.py": "def f(x): return x < 5"}
    assert (
        benchmark.starters_with_markers(ordinary, mutation.proposals(ordinary), "ordinary")[0][
            "marker_lines"
        ]
        == []
    )


def test_nonadjacent_swap_keeps_middle_operand_out_of_truth():
    from experiments.full_application_rl.v13 import benchmark as b
    from experiments.full_application_rl.v13 import mutation

    src = {"pkg/x.py": "def f(x,y,z):\n    return g(\n        x,\n        y,\n        z,\n    )\n"}
    edit = next(
        e
        for e in mutation.proposals(src)
        if e["before"].startswith("x") and e["before"].endswith("z")
    )
    result = b.localization_control(src, [dict(edit=edit)])
    assert result["whole_precision"] == "2/5"


def test_slice_probe_scores_only_a_unique_full_restoration():
    import hashlib

    from experiments.full_application_rl.v13 import benchmark
    from experiments.full_application_rl.v13.records import digest

    text = "def f(x,n): return x[:n]\n"
    path = "app.py"
    offset = text.index(":n") + 1
    edit = dict(
        path=path,
        fn="f",
        first=1,
        file_id=hashlib.sha256(text.encode()).hexdigest(),
        start=offset,
        end=offset + 1,
        before="n",
        after="(n+1)",
        line=1,
        op="slice",
    )
    edit["id"] = digest(edit)

    def probe(other):
        files = {path: text, "other.py": other}
        return benchmark.starters_with_markers(files, [edit], digest(files))[0]["slice_probe"]

    assert probe("") == {"matches": 1, "location": ["app.py", 1], "restored": True}
    assert probe("b[(idx+1):]") == {"matches": 2, "location": None, "restored": False}
    edit.update(after="(m-1)")
    edit["id"] = digest({k: v for k, v in edit.items() if k != "id"})
    assert not probe("")["restored"]
