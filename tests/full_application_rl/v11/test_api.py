import json
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from experiments.full_application_rl import core
from experiments.full_application_rl.v11 import api


def sample():
    return core.Public(
        "return one", {"worker.py": "if True:\n    value = 0\nprint(value)\n"}, [0], [1]
    )


def session(**kw):
    return api.reset(sample(), seed=17, version="repair.v1", **kw)


def test_isolation_submission_and_replay():
    x, y = session(), session()
    y.step("1", "edit worker.py 2 value = 1", 5)
    assert x.snapshot() != y.snapshot()
    assert x.snapshot().files()["worker.py"] == sample().files["worker.py"]
    old = y.snapshot()
    old.files().clear()
    assert y.snapshot() == old
    r = y.step("2", "submit", 1)
    assert r["terminated"] and not r["truncated"] and r["remaining_tokens"] == 2040 - 6
    assert r == y.step("2", "submit", 1)
    r["status"] = "changed"
    assert y.step("2", "submit", 1)["status"] == "submitted"
    with pytest.raises(ValueError):
        y.step("2", "test", 1)
    with pytest.raises(RuntimeError):
        y.step("3", "submit", 1)
    assert y.snapshot() == old


def change(name="worker.py", old="if True:\n    value = 0", new="value = 1"):
    return dict(file=name, old=old, new=new)


def test_atomic_patch_undo_diff():
    e = session()
    first = e.snapshot()
    bad = [change(), change("worker.py", "oops", "ok")]
    assert e.step("1", "patch " + json.dumps(bad), 1)["status"] == "invalid"
    assert first == e.snapshot()
    create = change("test_new.py", None, "assert 1\n")
    good = [change(), create]
    assert e.step("2", "patch " + json.dumps(good), 4)["status"] == "edited"
    assert e.snapshot().files()["worker.py"] == "value = 1\nprint(value)\n"
    assert "test_new.py" in e.step("3", "diff", 2)["output"]
    assert (
        e.step("4", "patch " + json.dumps([change("test_new.py", "assert 1\n", None)]), 1)["status"]
        == "edited"
    )
    assert "test_new.py" not in e.snapshot().files()
    assert e.step("5", "undo", 1)["status"] == "edited"
    assert "test_new.py" in e.snapshot().files()
    assert e.step("6", "undo", 1)["status"] == "edited" and e.snapshot() == first
    assert e.step("7", "undo", 1)["status"] == "invalid"


@pytest.mark.parametrize(
    "bad",
    [
        change("../test_bad.py", None, "a"),
        change("/test_bad.py", None, "b"),
        change("worker.py", None, "pass"),
        change("worker.py", sample().files["worker.py"], None),
        change("worker.py", "v", "w"),
        change("test_a.py", None, ""),
        change("test_a.py", None, "a\x00"),
    ],
)
def test_bad_patch(bad):
    e = session()
    assert e.step("x", "patch " + json.dumps([bad]), 1)["status"] == "invalid"
    assert e.snapshot().files() == sample().files


def test_contract_and_horizon():
    with pytest.raises(ValueError):
        api.reset(sample(), seed=0, version="repair.v2")
    e = session(turns=2, tokens=10)
    for qty in (0, -1, 11, False):
        with pytest.raises(ValueError):
            e.step("a", "test", qty)
    assert e.step("1", "read worker.py 99", 1)["status"] == "invalid"
    assert e.step("2", "edit worker.py 2 pass", 1)["truncated"]
    w = session(tokens=1)
    assert w.step("1", "read worker.py", 1)["reason"] == "token_limit"


def test_concurrency_cancellation():
    ready, done = threading.Event(), threading.Event()

    def execute(*args):
        ready.set()
        assert done.wait(4)
        return dict(status="executed", output="out")

    e = session(execute=execute)
    with ThreadPoolExecutor(1) as pool:
        f = pool.submit(e.step, "run", "test", 1)
        assert ready.wait(2)
        try:
            with pytest.raises(RuntimeError):
                e.step("other", "submit", 1)
            e.cancel()
        finally:
            done.set()
        assert f.result()["reason"] == "cancelled"
    assert e.snapshot().files() == sample().files


def test_infrastructure():
    def broken(*args):
        raise OSError("private error detail")

    r = session(execute=broken).step("r", "test", 4)
    assert r["reason"] == "infrastructure" and not (r["terminated"] or r["truncated"])
    assert "private" not in r["output"]


def test_context():
    e = session()
    for i in range(17):
        e.step(str(i), "read worker.py", 1)
    e.step("error", "edit worker.py 200 pass", 1)
    e.step("tail", "read worker.py", 1)
    text, meta = e.observe(len, limit=1400)
    assert "return one" in text and "invalid line number" in text and "commands" in text.lower()
    assert meta["dropped"] > 0 and meta["size"] <= 1400
    with pytest.raises(ValueError):
        e.observe(len, limit=4)
