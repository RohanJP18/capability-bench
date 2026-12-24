"""Use Git object fixtures only. No checkout, candidate import or network."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@pytest.fixture
def fixture_dir():
    with TemporaryDirectory(prefix="history-") as directory:
        yield Path(directory)


def repository(tmp_path):
    repo = tmp_path / "demo.git"
    subprocess.run(["git", "init", "--bare", "--quiet", str(repo)], check=True)

    def git(*args, data=b""):
        return (
            subprocess.check_output(
                [
                    "git",
                    "--git-dir",
                    str(repo),
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=fixture@example.invalid",
                    *args,
                ],
                input=data,
            )
            .strip()
            .decode()
        )

    def commit(number, message, *parents):
        lines = []
        for name, content in [
            ("api.py", f"def answer(): return {number}\n"),
            ("test_api.py", f"from api import answer\ndef test_{number}(): assert answer()==2\n"),
            ("README.md", f"{number}\n"),
        ]:
            oid = git("hash-object", "-w", "--stdin", data=content.encode())
            lines.append(f"100644 blob {oid}\t{name}\n")
        tree = git("mktree", data="".join(lines).encode())
        args = [arg for parent in parents for arg in ("-p", parent)]
        return git("commit-tree", tree, *args, "-m", message)

    root = commit(1, "base")
    fix = commit(2, "Add answer feature (#12)\n\nFixes #43", root)
    merge = commit(3, "merge", fix, root)
    return repo, root, fix, merge


def test_scan_and_reconstruct(fixture_dir):
    from experiments.full_application_rl.v13 import history

    repo, root, fix, merge = repository(fixture_dir)
    rows = history.scan(repo, merge)
    assert rows == json.loads(json.dumps(history.scan(repo, merge)))
    rejected, lead, base = rows
    assert rejected["parents"] == [fix, root] and not rejected["history_lead"]
    assert base["parent"] is None and not base["missing_ancestry"]
    assert lead["production"] == ["api.py"] and lead["tests"] == ["test_api.py"]
    assert lead["issues"] == [12, 43] and lead["links"] == [43]
    assert lead["feature_lead"] and lead["history_lead"] and not lead["qualified"]
    assert lead["parent"] == root and lead["child"] == fix
    change = history.reconstruct(repo, lead)
    assert change.before == {"api.py": b"def answer(): return 1\n"}
    assert change.after == {"api.py": b"def answer(): return 2\n"}
    assert b"test_2" in change.tests_after["test_api.py"]
    lead["edits"][0]["before"] = "a" * 40
    with pytest.raises(ValueError):
        history.reconstruct(repo, lead)


def test_missing_ancestry_and_invalid_input(fixture_dir):
    from experiments.full_application_rl.v13 import history

    repo, root, fix, _ = repository(fixture_dir)
    (repo / "shallow").write_bytes((fix + "\n").encode())
    (row,) = history.scan(repo, fix)
    assert row["parent"] == root and row["missing_ancestry"]
    assert not row["history_lead"] and not row["feature_lead"]
    with pytest.raises(ValueError):
        history.reconstruct(repo, row)
    for revision, limit in [("HEAD", 1), (fix, 0), (fix, 201), (fix, True)]:
        with pytest.raises(ValueError):
            history.scan(repo, revision, limit)


def test_multi_commit_linked_feature_replay(fixture_dir, monkeypatch):
    from experiments.full_application_rl.v13 import __main__ as cli
    from experiments.full_application_rl.v13 import history

    repo = fixture_dir / "linked.git"
    subprocess.run(["git", "init", "--bare", "--quiet", str(repo)], check=True)

    def git(*args, data=b""):
        return (
            subprocess.check_output(
                [
                    "git",
                    "--git-dir",
                    str(repo),
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.invalid",
                    *args,
                ],
                input=data,
            )
            .decode()
            .strip()
        )

    tree = {"util.py": "def scale(x): return x\n", "view.py": "def present(x): return x\n"}

    def commit(msg, parent=None):
        content = "".join(
            "100644 blob "
            + git("hash-object", "-w", "--stdin", data=value.encode())
            + "\t"
            + file
            + "\n"
            for file, value in tree.items()
        )
        oid = git("mktree", data=content.encode())
        return git("commit-tree", oid, *(("-p", parent) if parent else ()), data=msg.encode())

    root = commit("start")
    tree["util.py"] = "def scale(x): return 2*x\n"
    mid = commit("Add scaling support #17", root)
    tree["view.py"] = "from util import scale\ndef present(x): return scale(x)\n"
    last = commit("route presentation through scaling #17", mid)
    tree["test_spec.py"] = "from view import present\ndef test_display(): assert present(2)==4\n"
    end = commit("Closes #17", last)
    rows = history.scan(repo, end)
    monkeypatch.setattr(cli, "_path", lambda _: repo)
    outcomes = cli.feature_experiment({"history": rows, "source": {"origin": "unit-test"}})
    assert len(outcomes) == 1
    result = outcomes[0]
    assert result["interval"] == [mid, last, end] and result["parent"] == root
    assert result["closure"] == ["util.scale", "view.present"]
    assert result["issue"] == 17 and result["qualified"] is False and len(result["images"]) == 3
    assert not list(history.linked_intervals([rows[0], rows[2]]))
    for change in ({"issues": [44]}, {"missing_ancestry": True}, {"parent": None}, {"edits": []}):
        assert not list(history.linked_intervals([rows[0], {**rows[1], **change}, *rows[2:]]))
    with pytest.raises(ValueError):
        list(history.linked_intervals(rows * 51))
