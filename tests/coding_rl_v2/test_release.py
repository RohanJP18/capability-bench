from zipfile import ZipFile

import pytest

from experiments.coding_rl_v2 import pipeline as p
from experiments.coding_rl_v2 import release as rel
from experiments.coding_rl_v2.package import tree_hash


def test_portability(tmp_path):
    paths = {"workspace/README.md": b"manual", "tasks/task-1/x": b"1", "tasks/task-2/x": b"2"}
    z = tmp_path / "one.zip"
    a = rel.bundle(z, paths)
    assert rel.bundle(tmp_path / "two.zip", paths) == a
    with ZipFile(z) as f:
        assert f.testzip() is None
        assert sorted(f.namelist()) == sorted([*paths, "workspace/SHA256SUMS"])
    for name in [
        "workspace/.env",
        "workspace/../private",
        "workspace/x\\z",
        "tasks/task-3/x",
        "profile/secret",
    ]:
        with pytest.raises(ValueError):
            rel.bundle(tmp_path / "other.zip", {**paths, name: b"x"})
    with pytest.raises(ValueError):
        rel.bundle(tmp_path / "bad.zip", {"workspace/x": b"a"})


def test_balanced_export(tmp_path):
    p.generate(tmp_path, 48, 48, p.COHORT, 2)
    entries = rel.sample(tmp_path, tmp_path / "other", 4)
    assert [r["job"]["family"] for r in entries] == ["systems", "data"] * 2
    for r in entries:
        assert r["job"]["split"] == "dev" and r["job"]["id"] not in (0, 1)
        assert tree_hash(tmp_path / "other" / r["name"]) == r["tree"]
    with pytest.raises(ValueError):
        rel.sample(tmp_path, tmp_path / "no", 80)
    assert not (tmp_path / "no").exists()
