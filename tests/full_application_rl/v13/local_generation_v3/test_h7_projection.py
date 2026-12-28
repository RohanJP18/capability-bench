"""Projection adds witnessed behaviors while keeping an unrelated API change out."""

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3 import h7_projection as project


def test_retains_original_assertions_without_bridging_export_reorder():
    assert project.extend(b"v1", b"v2", b"v2\nnew") == b"v1\nnew"
    for end in (b"same", b"other\nmore"):
        with pytest.raises(Reject):
            project.extend(b"base", b"same", end)


def test_no_silent_dependency_change():
    before = {"target.py": b"A", "other.py": b"frozen"}
    parent = {"target.py": b"A", "other.py": b"intervening"}
    after = parent | {"target.py": b"B"}
    assert project.extract(before, parent, after, "target.py") == before | {"target.py": b"B"}
    with pytest.raises(Reject):
        project.extract(before, before, after, "target.py")
    with pytest.raises(Reject):
        project.extract(after, parent, after, "target.py")
    with pytest.raises(Reject):
        project.extract(before, parent, parent, "target.py")


def test_cannot_reorder_fix_history():
    assert project.ancestry({"v3": ["m"], "m": ["v1", "other"]}, "v1", "v3") == ["m", "v3"]
    with pytest.raises(Reject):
        project.ancestry({"v3": ["m"], "m": ["v1", "other"]}, "other", "v3")
    with pytest.raises(Reject):
        project.ancestry({"v3": ["v3"]}, "v1", "v3")


def test_allow_direct_pull_request_merge_only_onto_original_base():
    graph = {"v3": ["m"], "m": ["v0", "fix"], "fix": ["v0"]}
    assert project.ancestry(graph, "fix", "v3") == ["m", "v3"]
    graph["fix"] = ["other"]
    with pytest.raises(Reject):
        project.ancestry(graph, "fix", "v3")


def test_parallel_history_mining_retains_rejections_and_raw_order():
    def position(i):
        return dict(
            origin="lib",
            candidate_index=i,
            production_paths=["lib.py"],
            test_paths=["tests/t.py"],
            fix=str(10 - i),
            parent=str(9 - i),
            production_edit_bytes=7,
        )

    rows = [position(i) for i in (4, 2, 1, 3)]
    assert list(project.windows(rows)) == [
        ("lib", "lib.py", "tests/t.py", (4, 3, 2)),
        ("lib", "lib.py", "tests/t.py", (3, 2, 1)),
    ]
    graph = {str(i): [str(i - 1)] for i in range(1, 10)}
    ids = [position(i) for i in (4, 3, 2)]
    assert project.screen(ids, graph, "lib.py", lambda oid, path: oid) == "linked"
    ids[1]["parent"] = "5"
    assert project.screen(ids, graph, "lib.py", lambda oid, path: oid) == "parent_mismatch"
    ids = [position(i) for i in (4, 2, 1)]
    assert project.screen(ids, graph, "lib.py", lambda oid, path: oid) == "intervening_edit"
    assert project.screen(ids, graph, "lib.py", lambda oid, path: None) == "missing_blob"
