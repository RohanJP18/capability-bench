import sqlite3
from contextlib import closing

import pytest

from capability_bench.evaluation.ledger import Ledger
from capability_bench.evaluation.scheduler import Limits

protocol = {"limits": Limits(requests=2, budget=10)}


def test_restart(tmp_path):
    p = tmp_path / "run"
    with closing(Ledger(p, protocol)) as ledger:
        with pytest.raises(sqlite3.OperationalError):
            Ledger(p, protocol)
        assert ledger.reserve("a", {}) and ledger.reserve("b", {})
        assert ledger.admit(("a", 0, 0), 4, 6)
        assert not ledger.admit(("b", 0, 0), 4, 6)
        assert ledger.state() == (1, 6, "budget")
    with closing(Ledger(p, protocol)) as ledger:
        assert ledger.state() == (1, 6, "uncertain")
        assert not ledger.reserve("a", {})
        assert ledger.db.execute("SELECT status FROM attempts").fetchone() == ("uncertain",)
        assert ledger.db.execute("SELECT status FROM jobs WHERE id='b'").fetchone() == ("ready",)


def test_reconcile(tmp_path):
    p = tmp_path / "run"
    with closing(Ledger(p, protocol)) as ledger:
        assert ledger.reserve("a", {})
        assert ledger.admit(("a", 0, 0), 6, 6)
        ledger.reconcile(("a", 0, 0), "ok", None, 4, 0)
        with pytest.raises(ValueError):
            ledger.reconcile(("a", 0, 0), "ok", None, 4, 0)
        ledger.finish("a", "completed", 1, "success", [], 0)
        assert not ledger.reserve("a", {})
        assert ledger.reserve("b", {})
        assert ledger.admit(("b", 0, 0), 6, 6)
        assert ledger.state() == (2, 10, None)
        ledger.reconcile(("b", 0, 0), "ok", None, 6, 0)
        ledger.finish("b", "completed", 0, "format", [], 0)
        assert not ledger.admit(("b", 0, 1), 1, 0)
        (ledger.root / "a.json").write_text("broken")
    with closing(Ledger(p, protocol)) as ledger:
        assert ledger.state()[2] == "corrupt"
        assert ledger.db.execute("SELECT status FROM jobs WHERE id='a'").fetchone() == ("corrupt",)


def test_atomic(tmp_path):
    with closing(Ledger(tmp_path / "db", protocol)) as ledger:
        ledger.reserve("c", {})
        ledger.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON results
                        BEGIN SELECT RAISE(ABORT,'injected'); END""")
        with pytest.raises(sqlite3.IntegrityError):
            ledger.finish("c", "completed", 1, "ok", [], 0)
        assert ledger.db.execute("SELECT status FROM jobs").fetchone() == ("running",)
        assert not ledger.db.execute("SELECT * FROM results").fetchall()
        ledger.recover()
        with pytest.raises(ValueError, match="Orphan"):
            ledger.reserve("c", {})
