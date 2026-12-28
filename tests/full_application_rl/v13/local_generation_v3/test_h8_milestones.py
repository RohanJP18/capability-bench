"""Synthetic guest records exercise the full private milestone protocol."""

import json
from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject, key
from experiments.full_application_rl.v13.local_generation_v3 import h8_milestones as ms


def token(label):
    return key("test", label)


def fixture(names="abc", pairs=("ab", "bc")):
    requirements = {
        name: {"change": token(name), "checks": {name: token("predicate " + name)}}
        for name in names
    }
    observations = {}
    for pair in pairs:
        source, target = pair
        observations[pair] = {
            "predicate": token("predicate " + pair),
            "events": [
                {"requirement": source, "writes": ["buffer"], "reads": []},
                {"requirement": target, "writes": [], "reads": ["buffer"]},
            ],
        }
    return requirements, {
        "case": token("feature"),
        "starter": token("cut"),
        "environment": token("guest"),
        "reference": token("full"),
        "alternative": token("independent"),
        "preserved": {"neighbor": token("unchanged")},
        "interactions": observations,
        "omissions": {token(n): token("without " + n) for n in names},
    }


def receipt(request, failed=()):
    return {
        "nonce": token(request),
        "request": request,
        "outcomes": {
            name: {"assertion": predicate} if name in failed else "pass"
            for name, predicate in request["checks"].items()
        },
    }


def run_controls(req, evidence):
    runs = []
    for job in ms.probes(req, evidence):
        absent = {
            r
            for r, row in req.items()
            if job["role"] == "omission" and row["change"] not in job["changes"]
        }
        killed = {test for test in evidence["interactions"] if absent.intersection(test)}
        runs.append(receipt(job, absent | killed))
    return evidence | {"runs": runs}


def complete(req, base, trees=None):
    controls = run_controls(req, base)
    if trees is None:
        last = ms.discover(req, controls)["stages"][-1]["new"]
        trees = [token("one"), base["omissions"][req[last[0]]["change"]], base["reference"]]
    jobs = ms.boundaries(req, controls, trees)
    return controls | {"trees": trees, "endpoints": [receipt(job) for job in jobs]}


def test_end_to_end_order_independent_and_cumulative():
    req, base = fixture("dcba")
    evidence = complete(req, base)
    evidence["runs"].reverse()
    evidence["endpoints"].reverse()
    original = deepcopy(evidence)
    result = ms.schedule(req, evidence)
    assert result["edges"] == [["a", "b"], ["b", "c"]]
    assert result["depth"] == 3
    assert [s["new"] for s in result["stages"]] == [["a", "d"], ["b"], ["c"]]
    middle = result["stages"][1]
    assert middle["cumulative"] == ["a", "b", "d"]
    assert middle["tree"] == token("without c")
    assert set(middle["checks"]) == {"neighbor", "a", "d", "b", "ab"}
    assert result == json.loads(json.dumps(result))
    assert evidence == original
    assert result == ms.schedule(dict(sorted(req.items())), json.loads(json.dumps(evidence)))


def test_collapse_cycles_and_shared_implementation_before_depth():
    req, base = fixture("abcde", ("ab", "ba", "bc", "cd"))
    req["e"]["change"] = req["d"]["change"]
    del base["omissions"][token("e")]
    result = ms.schedule(req, complete(req, base))
    assert result["depth"] == 3
    assert [s["new"] for s in result["stages"]] == [["a", "b"], ["c"], ["d", "e"]]


def test_long_chain_coalesced_at_five_without_losing_any_checks():
    req, base = fixture("abcdef", ("ab", "bc", "cd", "de", "ef"))
    trees = [token(str(i)) for i in range(4)] + [base["reference"]]
    result = ms.schedule(req, complete(req, base, trees))
    assert result["depth"] == 6
    assert len(result["stages"]) == 5
    assert result["stages"][-1]["new"] == ["e", "f"]
    assert "ef" in result["stages"][-1]["checks"]


def test_cycle_cannot_inflate_depth():
    req, base = fixture("abc", ("ab", "ba", "bc"))
    controls = run_controls(req, base)
    plan = ms.discover(req, controls)
    assert plan["depth"] == 2 and plan["stages"] == []
    with pytest.raises(Reject):
        ms.schedule(req, controls | {"trees": [], "endpoints": []})


def test_no_edge_without_actual_counterexample():
    req, base = fixture()
    controls = run_controls(req, base)
    for run in controls["runs"]:
        if run["request"]["tree"] == token("without a"):
            run["outcomes"]["ab"] = "pass"
    result = ms.discover(req, controls)
    assert result["edges"] == [["b", "c"]] and result["stages"] == []


@pytest.mark.parametrize(
    "fault", ["reversed", "unrelated", "repeated", "alias", "unknown", "empty"]
)
def test_reject_artificial_or_redundant_joint(fault):
    req, base = fixture()
    joint = base["interactions"]["ab"]
    if fault == "reversed":
        joint["events"].reverse()
    elif fault == "unrelated":
        joint["events"][0]["writes"] = ["different"]
    elif fault == "repeated":
        joint["predicate"] = req["a"]["checks"]["a"]
    elif fault == "alias":
        joint["predicate"] = base["interactions"]["bc"]["predicate"]
    elif fault == "unknown":
        joint["events"][1]["requirement"] = "absent"
    else:
        joint["events"] = []
    with pytest.raises(Reject):
        ms.probes(req, base)


def test_only_latest_writer_is_a_candidate():
    req, base = fixture()
    base["interactions"]["ab"]["events"].insert(
        0, {"requirement": "c", "reads": [], "writes": ["buffer"]}
    )
    plan = ms.discover(req, run_controls(req, base))
    assert plan["edges"] == [["a", "b"], ["b", "c"]]
    assert "ab" not in plan["stages"][1]["checks"]


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "duplicate",
        "changed",
        "copied",
        "instrument",
        "alternative",
        "unconfirmed",
        "wrong_reason",
        "direct",
        "successor",
        "unknown",
        "preserved",
        "injected",
        "bool",
    ],
)
def test_malformed_or_unsubstantiated_controls_rejected(fault):
    req, base = fixture()
    evidence = run_controls(req, base)
    runs = evidence["runs"]
    omitted = [run for run in runs if run["request"]["tree"] == token("without a")]
    if fault == "missing":
        runs.pop()
    elif fault == "duplicate":
        runs[0]["nonce"] = runs[-1]["nonce"]
    elif fault == "changed":
        evidence["case"] = token("other")
    elif fault == "copied":
        evidence["alternative"] = evidence["reference"]
    elif fault == "instrument":
        runs[0]["request"]["instrumented"] = True
    elif fault == "alternative":
        next(r for r in runs if r["request"]["role"] == "alternative")["outcomes"]["ab"] = (
            "assertion"
        )
    elif fault == "unconfirmed":
        omitted[0]["outcomes"]["ab"] = "pass"
    elif fault == "injected":
        evidence["edges"] = [["a", "c"]]
    elif fault == "bool":
        omitted[0]["request"]["round"] = True
    else:
        for run in omitted:
            if fault == "wrong_reason":
                run["outcomes"]["ab"] = "setup_error"
            elif fault == "direct":
                run["outcomes"]["a"] = "pass"
            elif fault == "successor":
                run["outcomes"]["b"] = {"assertion": req["b"]["checks"]["b"]}
            elif fault == "unknown":
                run["outcomes"]["extra"] = "pass"
            elif fault == "preserved":
                run["outcomes"]["neighbor"] = {"assertion": base["preserved"]["neighbor"]}
    with pytest.raises(Reject):
        ms.discover(req, evidence)


@pytest.mark.parametrize(
    "fault", ["leak", "regression", "missing", "build", "replay", "copied", "stale", "changed"]
)
def test_stage_proof_must_replay_exact_boundaries(fault):
    req, base = fixture()
    evidence = complete(req, base)
    run = next(r for r in evidence["endpoints"] if r["request"]["stage"] == 2)
    if fault == "leak":
        run["request"]["disclosed"].append("c")
    elif fault == "regression":
        run["outcomes"]["a"] = "assertion"
    elif fault == "missing":
        del run["outcomes"]["ab"]
    elif fault == "build":
        run["outcomes"]["b"] = "collection_error"
    elif fault == "replay":
        run["nonce"] = evidence["runs"][0]["nonce"]
    elif fault == "copied":
        evidence["trees"][1] = evidence["reference"]
    elif fault == "stale":
        evidence["trees"][-1] = token("other")
    elif fault == "changed":
        run["request"]["checks"]["a"] = token("easier")
    with pytest.raises(Reject):
        ms.schedule(req, evidence)


def test_joint_must_actually_exercise_the_successor():
    req, base = fixture()
    controls = run_controls(req, base)
    for run in controls["runs"]:
        if run["request"]["tree"] == token("without b"):
            run["outcomes"]["ab"] = "pass"
    assert ms.discover(req, controls)["stages"] == []


def test_omission_and_boundary_cannot_materialize_different_trees_for_same_changes():
    req, base = fixture()
    controls = run_controls(req, base)
    with pytest.raises(Reject):
        ms.boundaries(req, controls, [token("one"), token("different ab"), base["reference"]])


def test_endpoints_are_bound_to_entire_plan():
    req, base = fixture()
    old = complete(req, base)
    new = complete(req, base, [token("other a"), token("without c"), base["reference"]])
    new["endpoints"][-1] = old["endpoints"][-1]
    with pytest.raises(Reject):
        ms.schedule(req, new)


def test_different_physical_probes_require_new_boundary_executions():
    req, base = fixture()
    evidence = complete(req, base)
    evidence["runs"][0]["nonce"] = token("later probe")
    with pytest.raises(Reject):
        ms.schedule(req, evidence)


def test_cannot_stage_if_interaction_needs_a_future_requirement():
    req, base = fixture()
    base["interactions"]["ab"]["events"].insert(
        0, {"requirement": "c", "reads": [], "writes": ["other"]}
    )
    controls = run_controls(req, base)
    with pytest.raises(Reject):
        ms.boundaries(req, controls, [token("one"), token("without c"), base["reference"]])


def test_cannot_certify_an_unattributed_assertion_in_the_right_test():
    req, base = fixture()
    controls = run_controls(req, base)
    for run in controls["runs"]:
        if run["request"]["tree"] == token("without a"):
            run["outcomes"]["ab"] = "assertion"
    with pytest.raises(Reject):
        ms.discover(req, controls)


def test_witnessed_unimplemented_operation_is_scoped_to_the_omitted_change():
    req, base = fixture()
    controls = run_controls(req, base)
    omitted = [r for r in controls["runs"] if r["request"]["tree"] == token("without a")]
    for run in omitted:
        run["outcomes"]["a"] = {"unimplemented": token("a")}
    assert ms.discover(req, controls)["depth"] == 3
    for run in omitted:
        run["outcomes"]["a"] = {"unimplemented": token("b")}
    with pytest.raises(Reject):
        ms.discover(req, controls)


def test_cumulative_feature_probe_preserves_all_previous_behavior():
    rows = [dict(id=x, api=x, positive=[x]) for x in "abcd"]
    graph = dict(requirements=list("abcd"), edges=[["a", "b"], ["b", "c"]])
    plan = ms.feature_prefixes(rows, graph)
    assert plan == [["a", "d"], ["a", "b", "d"], ["a", "b", "c", "d"]]
    assert ms.feature_prefixes(rows, dict(graph, edges=[["a", "b"]])) == []
    with pytest.raises(ValueError):
        ms.feature_prefixes(rows, dict(graph, edges=graph["edges"] + [["c", "a"]]))
    with pytest.raises(ValueError):
        ms.feature_prefixes(rows, dict(graph, requirements=list("abc")))


def test_prefix_checks_forbid_regression_early_success_and_repeated_receipt():
    checks = [dict(api=x, positive=[x]) for x in "abc"]

    def observation(nonce):
        return dict(nonce=nonce, passed=list("abx"), failed=["c"])

    pair = [observation("1"), observation("2")]
    valid = ms.check_prefix(checks, ["a", "b"], ["x"], pair, {"x", "a"})
    assert valid == {"x", "a", "b"}
    for invalid in [[pair[0]] * 2, [pair[0], dict(pair[1], passed=["a", "x", "c"])]]:
        with pytest.raises(ValueError):
            ms.check_prefix(checks, ["a", "b"], ["x"], invalid, {"x"})
    with pytest.raises(ValueError):
        ms.check_prefix(checks, ["a", "b"], ["x"], pair, {"x", "c"})
    with pytest.raises(ValueError):
        ms.check_prefix(checks, ["a"], ["x"], pair, {"x"})
