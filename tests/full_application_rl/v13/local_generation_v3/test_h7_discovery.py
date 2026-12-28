"""Frozen candidate order and ancestry coverage, independent of solving outcomes."""

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3 import h7_discovery as h


def row(i, origin="project", symbol="f"):
    return dict(
        origin=origin,
        revision="pin",
        candidate_index=i,
        task_id=f"id{i}",
        fix=f"commit{i}",
        parent=f"commit{i - 1}",
        issues=[],
        test_paths=["test_f.py"],
        starter_root=f"root{i}",
        shape="same",
        analysis=dict(functions=[f"p.py:{symbol}"], possible_calls=[], signals=["iteration"]),
    )


def scan(data, available=("project",), graph=None):
    return h.scan(data, {"project": "pin", "other": "pin"}, available, graph or {})


def test_no_reorder_or_rejection_loss():
    rows = [row(1), row(2), dict(origin="project", candidate_index=3, rejection="invalid")]
    report = scan(rows)
    assert scan(rows[::-1]) == report
    assert report["prefixes"]["3"] == dict(
        attempts=3, built=2, unique=2, shapes=1, rejected=1, projects=1
    )
    assert report["links"][0]["indices"] == [1, 2]
    assert report["links"][0]["basis"] == ["symbol", "test"]
    assert report["performance"] == [1, 2]
    assert report["admitted"] == 0


@pytest.mark.parametrize(
    "mutation",
    [
        {"revision": "bad"},
        {"origin": "foreign"},
        {"candidate_index": 1},
        {"candidate_index": 3},
        {"task_id": "id1"},
        {"fix": "commit1"},
        {"parent": "commit2"},
    ],
)
def test_corrupt_rows_fail(mutation):
    with pytest.raises(Reject):
        scan([row(1), row(2) | mutation])


def test_file_overlap_alone_is_inadequate_and_project_limits_are_real():
    assert not scan([row(1), row(2, symbol="g")])["links"]
    assert not scan([row(1), row(2, origin="other")])["links"]
    assert not scan([row(1), row(2) | {"parent": "elsewhere"}])["links"]
    report = scan([row(1), row(2)], available=())
    assert report["missing"] == ["project"]
    assert not report["links"][0]["available"]
    assert report["admitted"] == 0


def test_explicit_ancestry_only_and_chains_are_bounded():
    rows = [row(i) for i in range(1, 8)]
    rows[1]["parent"] = "intervening"
    links = scan(rows, graph={("project", "intervening"): "commit1"})["links"]
    assert any(r["indices"] == [1, 2] and r["distance"] == 2 for r in links)
    assert max(len(c) for c in scan(rows)["chains"]) == 5
    with pytest.raises(Reject, match="cycle"):
        scan(rows, graph={("project", "intervening"): "commit2"})


def test_shared_issue_can_nominate_separate_files_but_cannot_prove_them():
    a, b = row(1), row(2, symbol="g")
    a["issues"] = b["issues"] = [107]
    b["test_paths"] = ["test_g.py"]
    report = scan([a, b])
    assert report["links"][0]["basis"] == ["issue"]
    assert report["admitted"] == 0
