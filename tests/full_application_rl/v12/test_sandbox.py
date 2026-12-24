import pytest

from experiments.full_application_rl.v12.sandbox import Episode, options, package, public_tree


def test_scopes():
    flags = " ".join(options("example"))
    for flag in (
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--user=65534:65534",
        "--pids-limit",
        "--memory=",
    ):
        assert flag in flags
    assert public_tree(
        {
            "pkg/a.py": "ok",
            "pkg/tests/test_a.py": "x",
            "test_x.py": "x",
            ".git/config": "s",
            "LICENSE": "text",
        }
    ) == {"pkg/a.py": "ok", "LICENSE": "text"}
    with pytest.raises(ValueError):
        package({"../test": "x"})
    with pytest.raises(ValueError):
        Episode({}, ["other.py"])
