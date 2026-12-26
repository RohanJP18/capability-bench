import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from experiments.full_application_rl.v13.local_generation_v3.h5_validation import (
    behavior_digest,
    catalog,
    mask_files,
    overlay,
    public_task,
)


def _task():
    paths = ["pkg/a.py", "pkg/b.py"]
    tree = {
        paths[0]: b"old",
        paths[1]: b"old",
        "pkg/tests/test_x.py": b"secret",
        "README.md": b"answer",
        "pkg/__init__.py": b"",
    }
    return dict(
        starter_files=tree,
        starter_modes=dict.fromkeys(tree, "100644"),
        reference_files={**tree, "pkg/a.py": b"a", "pkg/b.py": b"b"},
        task_id="1" * 64,
        source=dict(
            origin="org/p",
            production_paths=paths,
            roots=["pkg"],
            acceptance_test_paths=["pkg/tests/test_x.py"],
            limits={},
        ),
        prompt="unreviewed hint",
    )


def test_catalog_and_public_view():
    rows = catalog()
    assert len(rows) == 10 == len({r["origin"] for r in rows})
    task = _task()
    solver = public_task(task, "Fix both operations. Example x becomes y.", "advanced")
    assert "unreviewed" not in str(solver)
    assert "secret" not in str(solver)
    assert "answer" not in str(solver)
    assert solver["source"]["limits"]["seconds"] == 1200
    assert "reference_files" not in solver


def test_masks_and_checked_overlays():
    task = _task()
    plan = {"units": [["pkg/a.py"], ["pkg/b.py"]]}
    variants = mask_files(task, plan)
    assert variants[0] == task["starter_files"] and variants[3] == task["reference_files"]
    assert variants[1]["pkg/a.py"] == b"a" and variants[1]["pkg/b.py"] == b"old"
    with pytest.raises(Reject):
        overlay(task, {"README.md": b"rewrite"})
    with pytest.raises(Reject):
        mask_files(task, {"units": [["pkg/b.py"], ["pkg/b.py"]]})


def test_replay_requires_outcomes_and_ignores_runtime():
    a = dict(run_id="a", elapsed_ns=1, failed=["bad"], tree_root="v")
    assert behavior_digest(a) == behavior_digest(dict(a, run_id="b", elapsed_ns=2))
    assert behavior_digest(a) != behavior_digest(dict(a, failed=[]))
