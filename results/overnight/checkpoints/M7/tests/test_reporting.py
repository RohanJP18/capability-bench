import asyncio
import json
from pathlib import Path

import pytest

from capability_bench.analysis.metrics import (
    aggregate,
    paired,
    pass_at_k,
    probe_consistency,
    wilson,
)
from capability_bench.analysis.reporting import publish, report, timing
from capability_bench.evaluation.scheduler import Limits, Model, evaluate
from capability_bench.generation import build, load


def test_numbers():
    assert pass_at_k(4, 2, 2) == pytest.approx(5 / 6)
    assert pass_at_k(2, 1, 1) == 0.5
    assert pass_at_k(3, 3, 2) == 1 and pass_at_k(3, 0, 2) == 0
    assert pass_at_k(1, 1, 2) is None
    assert wilson(0, 0) is None
    assert wilson(10, 5) == pytest.approx((0.236593, 0.763407), abs=1e-6)
    d = {
        ("a", "1", "x"): [1, 1, 1],
        ("a", "1", "y"): [1],
        ("b", "2", "z"): [0],
        ("c", "3", "q"): [],
    }
    assert aggregate(d)["pass_k"] is None
    s = aggregate(d, iid=True)
    assert s["micro"] == pytest.approx(2 / 3) and s["macro_family"] == 0.5
    assert s["pass_k"] == 1 and s["k_coverage"] == 1
    assert paired({"a": 1, "b": 0}, {"b": 1})["delta"] == -1
    assert paired({}, {})["delta"] is None
    inv = probe_consistency({"x": 1, "y": 1}, {"x": 0, "y": 1}, "INV")
    assert inv["agreement"] == 0.5 and inv["both_pass"] == 1
    assert timing(range(1, 101))["p95"] == 95
    with pytest.raises(ValueError):
        aggregate({("a", "b", "c"): [None]})


def test_report(tmp_path):
    catalog = tmp_path / "c"
    build(load(Path("configs/screen.yaml")), catalog)
    db = tmp_path / "demo"
    models = (Model(name="mock-malformed"), Model(name="mock-empty"))
    asyncio.run(evaluate(catalog, db, models, Limits()))
    a = report(db, catalog)
    assert a == report(db, catalog)
    assert a["pairs"][0]["task"]["n"] == 15 and a["verifier_s"]["n"] == 30
    assert a["generation"]["counts"]["variant"] == 12
    publish(db, catalog, tmp_path / "out")
    path = tmp_path / "out/summary.json"
    assert "failure_candidates" not in json.loads(path.read_text())
    assert "mock" in (tmp_path / "out/report.md").read_text("utf8")
    next((tmp_path / "demo.artifacts").glob("*.json")).write_text("broken")
    b = report(db, catalog)
    assert sum(s["excluded"].get("corrupt", 0) for s in b["models"].values()) == 1
    assert b["pairs"][0]["task"]["n"] == 14
