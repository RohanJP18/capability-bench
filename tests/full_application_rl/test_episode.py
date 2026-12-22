import pytest

from experiments.full_application_rl import core as c


def sample():
    return c.Public("ticket", {"worker.py": "if True:\n    return 1\n"}, [{"id": 1}], [2])


def test_actions():
    t = sample()
    ep = c.reset(t, 11)
    for cmd in [
        "edit ../worker.py 1 return 0",
        "edit worker.py 3 1",
        "bad",
        "read other.py",
        "read ../worker.py",
    ]:
        assert ep.step(cmd)["status"] == "invalid"
    assert ep.files == t.files
    assert "2" in ep.step("read worker.py")["output"]
    assert "worker.py" in ep.step("find return")["output"]
    assert ep.step("edit worker.py 2 return 2")["status"] == "edited"
    assert ep.files["worker.py"] == "if True:\n    return 2\n"
    assert "return 1" in ep.step("diff")["output"]
    assert not ep.done
    ep.step("submit")
    assert ep.done and ep.reason == "submitted"
    assert ep.submit() == ep.files and ep.submit() is not ep.files
    with pytest.raises(RuntimeError):
        ep.step("ls")
    assert "return 1" in c.reset(t, 12).files["worker.py"]


def test_run():
    def sandbox(files, cmd, requests):
        assert isinstance(requests, list)
        assert set(files) == {"worker.py"}
        return {"status": "executed", "output": "X" * 10000}

    ep = c.reset(sample(), 1, sandbox)
    assert len(ep.step("test")["output"]) <= 3200
    ep.step("run echo xyz")
    for _ in range(10):
        ep.step("oops")
    assert ep.done and ep.reason == "turn_limit"
    with pytest.raises(RuntimeError):
        ep.submit()


def test_originals():
    for i in (1, 2):
        t = c.original(i)
        assert len(t.inputs) == len(t.outputs) > 0
        assert "worker.py" in t.files
        assert set(vars(t)) == {"ticket", "files", "inputs", "outputs"}
        assert "solution/" not in c.reset(t, 0).observation()


def test_rename():
    ep = c.reset(sample(), 1)
    assert ep.step("write ../../worker.py\npass")["status"] == "invalid"
    assert ep.step("write worker.py\npass")["status"] == "edited"
    assert ep.files == {"worker.py": "pass\n"}


def test_complete_command_fence():
    ep = c.reset(sample(), 5)
    assert ep.step("```\nread worker.py\n```")["status"] == "read"
    assert ep.step("```bash\nedit worker.py 2 return 8\n```")["status"] == "edited"
    assert ep.step("```\nsubmit\nread worker.py\n```")["status"] == "invalid"
    assert ep.step("prefix\n```\nsubmit\n```")["status"] == "invalid"
    assert not ep.done
