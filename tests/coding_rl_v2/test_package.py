import tomllib

import pytest

from experiments.coding_rl_v2 import harness, package


def toy():
    return dict(
        title="toy",
        instruction="input and output",
        starter={"worker.py": "print(0)"},
        reference={"worker.py": "print(1)"},
        alternative={"worker.py": "print(True)"},
        judge="def check(request, answer): assert answer == 1",
        defects=["a"],
        algorithm="lookup",
        rules={},
    )


def test_separation(tmp_path):
    root = tmp_path / "task"
    key = package.export(root, "data", toy())
    assert key == package.tree_hash(root)
    cfg = tomllib.loads((root / "task.toml").read_text())
    assert cfg["artifacts"] == ["/app"] and cfg["verifier"]["environment_mode"] == "separate"
    assert sorted(x.name for x in (root / "environment").rglob("*") if x.is_file()) == [
        "Dockerfile",
        "worker.py",
    ]
    assert b"print(0)" in (root / "environment/app/worker.py").read_bytes()
    assert b"print(1)" in (root / "solution/app/worker.py").read_bytes()
    assert "assert" in (root / "tests/judge.py").read_text()
    assert package.export(tmp_path / "other", "data", toy()) == key
    with pytest.raises(FileExistsError):
        package.export(root, "data", toy())
    (root / "instruction.md").write_text("mutated")
    assert package.tree_hash(root) != key


@pytest.mark.parametrize(
    "path",
    ["../foo.py", "/root.py", "dir/a.py", "C:escape.py", "bad.sh", ".py", "sitecustomize.py"],
)
def test_reject_bad_artifacts(path, tmp_path):
    t = toy()
    t["starter"][path] = ""
    with pytest.raises(ValueError):
        package.export(tmp_path / "bad", "systems", t)


@pytest.mark.parametrize(
    "raw", [b"", b"1\n1\n", b"NaN\n", b"1e500\n", b'{"n":1,"n":3}\n', b"\x80", b"1\n\n"]
)
def test_fail_one(raw):
    with pytest.raises(harness.Wrong):
        harness.assess([1], raw, lambda a, b: None)


def test_no_internal_zero():
    def broken(q, a):
        raise KeyError()

    with pytest.raises(KeyError):
        harness.assess([1], b"1\n", broken)

    def exact(q, a):
        assert q == a

    harness.assess([4, 5], b"4\n5\n", exact)
    with pytest.raises(harness.Wrong, match="request 2"):
        harness.assess([4, 5], b"4\n4\n", exact)
