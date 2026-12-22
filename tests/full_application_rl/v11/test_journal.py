import sqlite3
import time

import pytest

from experiments.full_application_rl.v11.journal import Journal, Worker


def echo(c):
    c.send("ready")
    while True:
        x = c.recv()
        if x == "hang":
            time.sleep(10)
        c.send(x)


def test_worker():
    with Worker(echo, (), 10) as w:
        assert w.call("answer", 2) == "answer"
        t = time.monotonic()
        with pytest.raises(TimeoutError):
            w.call("hang", 0.15)
        assert not w.proc.is_alive() and time.monotonic() - t < 4


def test_atomic_grade(tmp_path):
    path = tmp_path / "run.sqlite"
    with Journal(path) as a, Journal(path) as b:
        a.queue("q", {"v": 1})
        b.queue("q", {"v": 1})
        with pytest.raises(ValueError):
            b.queue("q", {"v": 2})
        attempt = a.take("q", ttl=30)
        assert attempt and not b.take("q")
        a.start(attempt)
        a.beat(attempt, 10)
        a.grade(attempt, {"value": 3})
    with Journal(path) as a:
        assert a.state("q") == "graded"
        a.commit(attempt)
        a.commit(attempt)
        assert a.get("q") == {"value": 3}
        with pytest.raises(ValueError):
            a.grade(attempt, {"value": 8})
        assert a.take("q") is None


def test_reap_and_retry(tmp_path):
    with Journal(tmp_path / "run.sqlite") as q:
        q.queue("f", {}, limit=2)
        a = q.take("f", ttl=1, now=1)
        assert q.reap(now=3) == 1
        assert q.state("f") == "retryable"
        b = q.take("f")
        assert a != b
        with pytest.raises(ValueError):
            q.start(a)
        q.start(b)
        q.fail(b, "worker")
        assert q.state("f") == "dead" and q.take("f") is None


def test_lost_lease(tmp_path):
    with Journal(tmp_path / "run.sqlite") as q:
        q.queue("j", {})
        a = q.take("j", ttl=10, now=1)
        with pytest.raises(ValueError):
            q.start(a)
        q.reap()
        assert q.state("j") == "dead"


def test_tamper(tmp_path):
    p = tmp_path / "run.sqlite"
    with Journal(p) as q:
        q.queue("j", {})
        a = q.take("j")
        q.start(a)
        q.grade(a, {"v": 1})
        q.commit(a)
        with sqlite3.connect(p) as db:
            db.execute("UPDATE attempts SET result='{}'")
        with pytest.raises(ValueError):
            q.get("j")
