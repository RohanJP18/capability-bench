"""Synthetic control identities exercise policy only, never supply campaign evidence."""

from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, encode, key
from experiments.full_application_rl.v13.local_generation_v3 import h8_select as selection


def proof(i=0):
    return dict(
        requirements=list("abcd"),
        edges=[["a", "b"], ["b", "c"]],
        joint=["a", "b"],
        modules=["one", "two"],
        transitions=["open", "close"],
        boundaries=["empty", "full"],
        protected=["neighbor"],
        speed=None,
        controls=key("fixture", i),
        performance_only=False,
    )


def test_protocol_example_repeated_checks_and_controls():
    p = proof()
    result = selection.rank(p)
    assert result["signals"] == dict(
        depth=2, modules=1, transitions=2, requirements=1, boundaries=2, speed=0, protected=1
    )
    assert result["score"] == 9 and result["high"] and result["threshold"] == 7
    for field in (
        "requirements",
        "edges",
        "joint",
        "modules",
        "transitions",
        "boundaries",
        "protected",
    ):
        p[field] *= 5
    assert selection.rank(p) == result
    for change in (
        dict(controls=None),
        dict(joint=["a", "a"]),
        dict(edges=[["x", "b"]]),
        dict(edges=[["a", "b"], ["b", "a"]]),
        dict(requirements=["a"] * 6),
    ):
        with pytest.raises(Reject):
            selection.rank(p | change)


@pytest.mark.parametrize(("slow", "points"), [(149, 0), (150, 1), (299, 1), (300, 2)])
def test_cost_signal_requires_stable_measured_bottleneck(slow, points):
    p = proof() | dict(speed=[slow, 100])
    assert selection.rank(p)["signals"]["speed"] == points
    p.update(performance_only=True, requirements=["a", "b"], joint=[], edges=[], modules=[])
    if not points:
        with pytest.raises(Reject):
            selection.rank(p)
    else:
        result = selection.rank(p)
        assert result["threshold"] == 5 and result["high"]
    with pytest.raises(Reject):
        selection.rank(p | dict(speed=None))


def candidate(i):
    return dict(
        id=str(i),
        family=f"f{i}",
        history=[f"h{i}"],
        contract=f"c{i}",
        behavior=f"b{i}",
        predicates=[f"p{i}"],
        implementation="def f(x):\n    return x + 1",
        spans=[["module.py", 1, 12]],
        exposed=False,
    )


def test_cross_origin_near_duplicate_exact_boundary_transitive_and_exposed():
    rows = [candidate(i) for i in range(8)]
    rows[0].update(predicates=list("abcd"), exposed=True)
    rows[1].update(predicates=list("abcde"), implementation="def g(y):\n    return y + 100")
    rows[2]["history"].append("h1")
    rows[3].update(contract="c2", behavior="b2")
    rows[4].update(family="f3", spans=[["module.py", 11, 13]])
    rows[5].update(family="f3", spans=[["module.py", 15, 20]])
    rows[6].update(predicates=list("abcde"), implementation="if x:\n    raise ValueError()")
    rows[7].update(predicates=list("ab"))
    result = selection.lineages(rows)
    assert result["groups"] == {"0": list("01234"), "5": ["5"], "6": ["6"], "7": ["7"]}
    assert result["by_id"]["4"] == "0" and result["exposed"] == ["0"]
    assert result["raw"] == 8 and result["unique"] == 4 and result["pairs"] > 0
    assert encode(result) == encode(selection.lineages(rows[::-1]))
    with pytest.raises(Reject, match="truncated"):
        selection.lineages([rows[0] | dict(truncated=True)])
    with pytest.raises(Reject):
        selection.lineages(rows + rows[:1])


def task(i, arm, phase="confirmation"):
    mechanism = selection.MECHANISMS[i % 10]
    p = proof(i)
    if arm in ("D", "E"):
        p.update(speed=[200, 100], performance_only=arm == "D")
    return dict(
        id=str(i),
        lineage=f"l{i}",
        family=f"f{i % 10}",
        phase=phase,
        mechanism=mechanism,
        witnesses={mechanism: dict(test="hidden", control="killed")},
        score=selection.rank(p)["score"],
        proof=p,
        arms=[arm],
        stages=3 if arm in ("C", "E") else 1,
    )


def pool(split="confirmation"):
    arms = (
        "B" * 10 + "C" * 6 + "DD" + "EE"
        if split == "confirmation"
        else "B" * 40 + "C" * 30 + "D" * 6 + "E" * 4
    )
    return [task(i, arm, split) for i, arm in enumerate(arms)]


@pytest.mark.parametrize("split", ["confirmation", "calibration"])
def test_freeze_is_order_independent_and_bounded(split):
    items = pool(split)
    original = deepcopy(items)
    result = selection.select(items, split, {"seed": 42})
    assert result["status"] == "selected" and len(result["tasks"]) == len(items)
    assert items == original
    assert result == selection.select(items[::-1], split, {"seed": 42})
    assert result["tasks"][0]["arm"] == "E"
    hit = selection.select(items, split, {"seed": 42, "max_states": 1})
    assert hit["status"] == "capped" and hit["states"] == 1 and not hit["tasks"]
    for change in (
        dict(family="f1"),
        dict(lineage="l1"),
        dict(phase="pilot"),
        dict(exposed=True),
        dict(arms=["C"], stages=3),
    ):
        short = selection.select([items[0] | change, *items[1:]], split, {"seed": 42})
        assert short["status"] == "infeasible" and not short["tasks"]


def test_backtrack_avoids_lineage_conflict_and_checks_witness_priority():
    items = pool()
    # A high scoring E alternative would consume a lineage needed to fill the B seats.
    trap = deepcopy(items[18])
    trap.update(id="trap", lineage=items[0]["lineage"])
    trap["proof"]["protected"] = list("abc")
    trap["score"] += 1
    result = selection.select([trap, *items], "confirmation", {"seed": 42})
    assert result["status"] == "selected"
    assert "trap" not in {t["id"] for t in result["tasks"]}
    items[2]["witnesses"][selection.MECHANISMS[0]] = dict(test="sync", control="race")
    with pytest.raises(Reject, match="mechanism"):
        selection.select(items, "confirmation", {"seed": 42})
    items[2]["witnesses"] = {}
    with pytest.raises(Reject, match="mechanism"):
        selection.select(items, "confirmation", {"seed": 42})
    with pytest.raises(Reject, match="score"):
        selection.select([task(0, "B") | dict(score=14)], "confirmation", {"seed": 42})


def test_prior_exposure_alias_blocks_all_presentations():
    tasks = pool()
    known = task(50, "B", "pilot") | dict(exposed=True, lineage=tasks[0]["lineage"])
    result = selection.select([*tasks, known], "confirmation", {"seed": 12})
    assert result["status"] == "infeasible" and result["rejected"]["0"] == "exposed"


def test_final_seat_backtracks_to_preserve_diversity():
    tasks = pool("calibration")
    for i, t in enumerate(tasks):
        name = selection.MECHANISMS[i % 7]
        t.update(mechanism=name, witnesses={name: dict(test="test", control="killed")})
    rare = task(87, "B", "calibration")
    last = max(tasks[:40], key=lambda t: key("h8/v1/tie", [42, t["id"]]))
    rare["family"] = last["family"]
    rare["proof"]["protected"] = []
    rare["score"] -= 1
    selected = selection.select([*tasks, rare], "calibration", {"seed": 42})
    assert selected["status"] == "selected"
    assert rare["id"] in {t["id"] for t in selected["tasks"]}
