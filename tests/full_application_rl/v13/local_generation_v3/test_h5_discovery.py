import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3.h5_discovery import (
    analyze,
    load_index,
    related,
    summary,
)


def test_static_evidence_does_not_prove_difficulty():
    old = {"pkg/lib.py": b"def decode(x): return x\ndef consume(x): return x\n"}
    new = {
        "pkg/lib.py": (
            b"def decode(x): return x+1\ndef consume(x):\n"
            b" for a in x:\n  if a < 3: x[a] = decode(a)\n"
        )
    }
    result = analyze(old, new)
    assert result["function_count"] == 2
    assert result["possible_calls"] == [["pkg/lib.py:consume", "pkg/lib.py:decode"]]
    assert result["signals"] == ["boundary", "iteration", "state_write"]
    assert result["demonstrated"] == []
    assert analyze(old, {k: b"# comment\n" + v for k, v in old.items()})["function_count"] == 0
    assert analyze(old, {"pkg/lib.py": b"!!!"})["function_count"] is None


def test_contiguous_links_only():
    rows = [
        dict(origin="x", fix="a", parent="z", issues=[1]),
        dict(origin="x", fix="b", parent="a", issues=[1, 2]),
        dict(origin="x", fix="c", parent="a", issues=[2]),
        dict(origin="y", fix="d", parent="a", issues=[1]),
    ]
    assert related(rows) == [["a", "b"]]


def test_refuse_reordered_archive(tmp_path):
    p = tmp_path / "data"
    p.write_bytes(b'{"candidate_index":2}\n')
    with pytest.raises(Reject):
        load_index(p)


def test_diversity_does_not_multiply_identical_starters():
    row = dict(
        origin="x",
        starter_root="s",
        exact_edit="e",
        shape="p",
        tier="core",
        analysis=dict(function_count=2, signals=["boundary"]),
    )
    result = summary([row, dict(row, origin="y"), {"rejection": "bad test"}])
    assert result["reconstructions"] == 2 and result["distinct_starters"] == 1
    assert result["distinct_shapes"] == 1 and result["projects"] == 2
    assert result["rejections"] == {"bad test": 1}
    assert result["verified_tasks"] == 0


def test_triage_groups_variants_before_scheduling_and_never_admits():
    from tools.lg3_h_profile import triage

    def row(index, origin, shape):
        return dict(
            origin=origin,
            task_id=str(index),
            candidate_index=index,
            shape=shape,
            starter_root="tree" + str(index),
            changed_test_case_count=4,
            analysis={
                "signals": ["iteration", "boundary", "state_write"],
                "possible_calls": [["caller", "callee"]],
            },
        )

    rows = [
        row(1, "A", "x"),
        row(2, "A", "x"),
        row(3, "A", "y"),
        row(4, "B", "z"),
        dict(row(5, "B", "w"), starter_root="tree1"),
        dict(row(6, "B", "a"), changed_test_case_count=0),
    ]
    result = triage(rows, [])
    assert [r["candidate_index"] for r in result["review"]] == [1, 4, 3]
    assert result["deferred"] == {
        "duplicate_starter": 1,
        "duplicate_shape": 1,
        "insufficient_signals": 1,
    }
    assert triage(rows, ["B"])["review"] == [result["review"][2]]
    assert result["verified"] == 0
