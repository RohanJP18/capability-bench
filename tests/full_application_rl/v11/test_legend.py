from experiments.full_application_rl.v11 import api, gateway


def test_help():
    for item in gateway.public_release():
        assert '"a.py"' not in item["tools"]
        assert '"worker.py"' in item["tools"] and "worker.py" in item["files"]
        assert item["tools"] == api.HELP.replace('"a.py"', '"worker.py"')
    assert (
        gateway.reset(0, version=gateway.VERSION, seed=1).legend
        == gateway.public_release()[0]["tools"]
    )
