import pytest

from experiments.full_application_rl import sandbox
from experiments.full_application_rl.v11 import api, smoke


def test_public_material():
    rows = smoke.export()
    assert len(rows) == len(set(api.enumerate_tasks())) == 24
    for r in rows:
        assert set(r) == {
            "schema",
            "id",
            "ticket",
            "files",
            "inputs",
            "outputs",
            "tools",
            "limits",
            "image",
        }
        assert r["schema"] == api.VERSION and len(r["inputs"]) == len(r["outputs"]) == 1
        assert r["image"] == sandbox.IMAGE
        assert r["id"] in api.enumerate_tasks()


def test_version():
    with pytest.raises(ValueError):
        api.provision(25)
    with pytest.raises(ValueError):
        api.provision(0, "v0")
    _, view = api.provision(0)
    ep = api.reset(view, seed=0, version=api.VERSION)
    with pytest.raises(ValueError):
        api.final_grade(0, ep)
    ep.step("s", "submit", 1)
    with pytest.raises(ValueError):
        api.final_grade(1, ep)


def test_trust_contract(monkeypatch):
    assert smoke.inspect_flags()
    f = sandbox.flags()
    for option in ["--privileged", "--network=host", "--volume=/tmp:/tmp"]:
        monkeypatch.setattr(sandbox, "flags", lambda option=option: [*f, option])
        with pytest.raises(ValueError):
            smoke.inspect_flags()
