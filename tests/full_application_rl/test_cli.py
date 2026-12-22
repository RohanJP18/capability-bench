import pytest

from experiments.full_application_rl import cli
from experiments.full_application_rl.generation import factory as f


def test_public_projection():
    obj = cli.ticket("inventory", 5)
    t = f.get("inventory", 5)
    assert set(obj) == {"id", "split", "ticket", "files", "inputs", "outputs"}
    assert obj["files"] == f.expose(t).files
    assert obj["inputs"] == t["cases"][:1]
    with pytest.raises(ValueError):
        cli.ticket("bogus", 99)


def test_router(capsys):
    cli.main(["show", "cache", "6"])
    assert "cache-006" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main(["train"])
