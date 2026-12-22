import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from capability_bench.design import PILOT, planning_variants
from capability_bench.evaluation.validation import quality
from capability_bench.families.planning import plant
from capability_bench.generation import build, inspect
from capability_bench.oracles.planning import solve
from capability_bench.probes import Plan, PlanningCell, Probe, verify


@pytest.mark.parametrize(
    "index,wins,h", [(0, 1, 5), (1, 1, 5), (2, 38, 6), (3, 5, 7), (4, 66, 8), (5, 484, 8)]
)
def test_complete_sets(index, wins, h):
    task, d, _ = list(planning_variants())[index]
    assert Probe.model_validate_json(task.model_dump_json()) == task
    raw = task.prompt_bytes()
    assert hashlib.sha256(raw).hexdigest() == PILOT[task.config.id][1]
    assert json.loads(raw.splitlines()[-1]) == d.model_dump(mode="json", exclude={"kind"})
    assert b"optimal" not in raw and b"planted" not in raw
    result = solve(d.public(), sample_limit=None)
    assert result["winning"] == len(result["sample"]) == wins and result["horizon"] == h
    for p in result["sample"]:
        assert verify(d, json.dumps(p)).reward == 1
        assert not verify(d, json.dumps(p + [p[0]])).reward
    _, p = plant(task.config.level, task.seed)
    assert verify(d, json.dumps(p)).reward
    for bad in ("null", "[]", '["missing"]', "[1]", "[", json.dumps(result["optimal"][:-1])):
        assert not verify(d, bad).reward
    assert quality(task, {"plan": []}).status == "quarantined"
    assert verify(d, " " * 9000 + json.dumps(p)).reward


def test_catalog(tmp_path):
    path = tmp_path / "db"
    plan = Plan(master=73, replicates=2, cells=(PlanningCell(id="P1", level="P1"),))
    build(plan, path)
    assert inspect(path)["quality"] == {"accepted": 2}
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT DISTINCT version FROM oracle_cache").fetchall() == [
            ("planning-mask-1",)
        ]


def test_guards():
    d = next(planning_variants())[1]
    for p, why in [
        (["r08"], "goal_guard"),
        (["r02", "r02"], "unknown_or_reused"),
        (["r01"], "stock"),
        (["r07"], "unfinished"),
        (["r02"] * 6, "budget"),
    ]:
        result = verify(d, json.dumps(p))
        assert result.reward == 0 and result.violations == (why,)


def test_accepted_plans_and_multiplicity():
    from capability_bench.design import D3, D3_EVIDENCE, ROOT, calibration_variants, pattern
    from capability_bench.families.planning import incidence_signature
    from capability_bench.probes import Planning

    evidence = (ROOT / "results/m7d3-v1/proposal_private.json").read_bytes()
    assert hashlib.sha256(evidence).hexdigest() == D3_EVIDENCE
    total = 0
    for t, d, _ in calibration_variants(None):
        row = json.loads(evidence)[t.config.id]
        assert pattern(d) == row["signature"] == D3[t.config.id][3]
        assert (
            t.prompt_bytes()
            == (ROOT / "results/m7d3-v1/proposal" / (t.config.id + ".txt")).read_bytes()
        )
        assert json.loads(t.prompt_bytes().splitlines()[-1]) == row["task"]
        result = solve(d.public(), None)
        assert result["horizon"] == row["bfs"]["h"] == len(row["bfs"]["solution"])
        assert verify(d, json.dumps(row["bfs"]["solution"])).reward
        assert result["winning"] == len(result["sample"]) == row["bfs"]["wins"]
        assert all(verify(d, json.dumps(p)).reward for p in result["sample"])
        total += result["winning"]
        p = result["optimal"]
        for wrong in (p[:-1], p + [p[0]], p[:1] + p, ["missing"], []):
            assert not verify(d, json.dumps(wrong)).reward
        renamed = d.public()
        renamed["recipes"] = {f"x{i}": r for i, r in enumerate(reversed(d.recipes.values()))}
        assert incidence_signature(renamed) == pattern(d)
        with pytest.raises(ValueError):
            Planning(**(d.public() | dict(budget=d.budget + 1)))
    assert total == 989
    _, d, _ = next(calibration_variants(None))
    assert not verify(d, '["r07"]').reward
    assert not verify(d, '["r09","r09"]').reward
    with pytest.raises(ValueError):
        Planning(**(d.public() | dict(recipes=d.recipes | {"r07": ("AZ", "BD", "L", "K")})))
