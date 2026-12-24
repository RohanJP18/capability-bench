import json

import pytest


def test_cli(tmp_path, monkeypatch, capsys):
    from experiments.full_application_rl.v13.local_generation_v2 import __main__ as cli
    from experiments.full_application_rl.v13.local_generation_v2 import audit as a

    monkeypatch.setattr(a, "ROOT", tmp_path)
    assert cli.main(["prepare", "--input", "flow"]) == 0
    lock = json.loads(capsys.readouterr().out)["input_lock"]
    assert len(lock) == 64
    assert a.prepare("flow") == lock
    assert a.registered("flow", lock)["rows"][0]["origin"] == "ubernostrum/webcolors"
    with pytest.raises(ValueError):
        a.registered("open", lock)
    assert (
        cli.main(
            [
                "check",
                "--profile",
                "discovery",
                "--input",
                "flow",
                "--input-lock",
                "0" * 64,
                "--run",
                "bad",
            ]
        )
        == 1
    )
    assert cli.main(["check", "--profile", "discovery", "--input", "flow", "--run", "bad"]) == 2
    assert cli.main(["check", "--profile", "scored"]) == 2
    assert cli.main(["check", "--profile", "scored", "--input", "flow"]) == 1
    assert cli.main(["verify", "--run", "../oops", "--lock", lock]) == 1
    assert cli.main(["verify", "--run", "absent", "--lock", lock]) == 2
    assert not (tmp_path / "bad").exists()
    monkeypatch.setattr(a, "producer", lambda: {"malformed": "file changed"})
    with pytest.raises(ValueError):
        a.registered("flow", lock)
