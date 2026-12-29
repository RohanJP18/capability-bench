"""Contract tests. All examples use inert source strings."""

from copy import deepcopy

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject
from experiments.full_application_rl.v13.local_generation_v3 import h13_review as review
from tools import lg3_h11 as cli

NODE = "tests/test_widget.py::test_widget[value]"
ISSUE = dict(path=NODE.split("::")[0], line=2, type="AssertionError", api="")
FAIL = {NODE: ISSUE}
PROMPT = "Use the maximum width of five characters."


def case():
    task = dict(
        prompt=PROMPT,
        id="a" * 64,
        suite={ISSUE["path"]: b"def test_widget():\n    assert widget() == 5\n"},
    )
    clause = dict(
        quote=PROMPT,
        explanation="The boundary example accepts exactly five characters.",
        sites=review.sites(FAIL),
    )
    plan = dict(task=task["id"], reviewer="alice", solver="bob", blind=True, clauses=[clause])
    return task, plan


def test_review_allows_different_solution_and_rejects_exact_defect():
    task, plan = case()
    covered = review.validate(task, plan, [FAIL])
    review.confirm(covered, {}, [FAIL])
    result = review.score(task, [("solved", {}), ("failed", FAIL)], covered)
    assert result["rewards"] == [1, 0]
    assert result["requirements"] == [[], [1]]
    assert result["variance"] == dict(numerator=1, denominator=4)
    assert "test_widget" not in str(result)


@pytest.mark.parametrize(
    "what", ["quote", "explanation", "task", "solver", "blind", "duplicate", "missing", "bad_site"]
)
def test_evidence_cannot_be_swapped_or_vague(what):
    task, plan = case()
    clause = plan["clauses"][0]
    if what == "quote":
        clause["quote"] = "Keep all strings short."
    if what == "explanation":
        clause["explanation"] = ""
    if what == "task":
        plan["task"] = "b" * 64
    if what == "solver":
        plan["solver"] = plan["reviewer"]
    if what == "blind":
        plan["blind"] = False
    if what == "duplicate":
        plan["clauses"].append(deepcopy(clause))
    if what == "missing":
        clause["sites"].clear()
    if what == "bad_site":
        clause["sites"][0]["line"] = 4
    with pytest.raises((Hold, Reject)):
        review.validate(task, plan, [FAIL])


@pytest.mark.parametrize(
    "change",
    [
        dict(path="other.py"),
        dict(line=3),
        dict(api="other"),
        dict(type="DidNotRaise"),
        dict(type="unclassified"),
    ],
)
def test_unknown_failure_quarantines_whole_task(change):
    task, plan = case()
    covered = review.validate(task, plan, [FAIL])
    result = review.score(
        task, [("solved", {}), ("failed", {NODE: dict(ISSUE, **change)})], covered
    )
    assert result["reason"] == "unmapped_failure" and result["rewards"] == [None, None]
    assert result["variance"] is None


def test_one_valid_assertion_cannot_hide_another_failure():
    task, plan = case()
    two = {**FAIL, NODE + "x": ISSUE}
    with pytest.raises(Hold):
        review.validate(task, plan, [two])
    covered = review.validate(task, plan, [FAIL])
    for good, bad in [(FAIL, [FAIL]), ({}, [{}]), ({}, [two]), ({}, [])]:
        with pytest.raises((Hold, Reject)):
            review.confirm(covered, good, bad)
    assert review.score(task, [("failed", two)], covered)["failed"] == 0


def test_incomplete_and_unapproved_records_do_not_earn_zeros():
    task, plan = case()
    draws = [("unscored", {}), ("failed", FAIL)]
    assert review.score(task, draws, None)["rewards"] == [None, None]
    result = review.score(task, draws, review.validate(task, plan, [FAIL]))
    assert result["rewards"] == [None, 0] and result["variance"] is None
    assert result["unscored"] == 1


@pytest.mark.parametrize(
    "body",
    [
        "assert obj._state == 1",
        "time.sleep(0.1)",
        "random.seed(1)\n    assert sample() == [4, 6, 7]",
    ],
)
def test_hidden_implementation_schedule_or_rng(body):
    task, plan = case()
    task["suite"][ISSUE["path"]] = f"def test_widget():\n    {body}\n".encode()
    assert cli.screen(task, [FAIL])


def test_numeric_limit_and_undisclosed_parameter():
    task = dict(
        prompt="Set smaller MAX_INLINE_NESTING to avoid python:3.13-alpine crash",
        starter={"x.py": b""},
        reference={"x.py": b""},
    )
    assert cli.screen(task, []) == "missing_numeric_limit"
    task.update(
        prompt="Don't split a hyphenated word",
        reference={
            "x.py": b"def wrap(width):\n"
            b'    """:param width: A longer word goes on its own line."""\n'
        },
    )
    assert cli.screen(task, []) == "missing_public_rule"
    task["prompt"] += "\nwrap (width): A longer word goes on its own line."
    assert not cli.screen(task, [])


def test_timing_screen_does_not_confuse_two_tests_with_same_name():
    task, _ = case()
    task["suite"][ISSUE["path"]] = (
        b"class Other:\n    def test_widget(self): time.sleep(1)\n"
        b"class Real:\n    def test_widget(self): assert widget() == 5\n"
    )
    assert not review.timing(task, [ISSUE["path"] + "::Real::test_widget[value]"])
    assert review.timing(task, [ISSUE["path"] + "::Other::test_widget[value]"])


def test_chain_needs_independent_evidence_for_both_parts():
    task, plan = case()
    task["chain"] = {}
    late = {NODE + "2": ISSUE}
    plan["clauses"][0]["sites"] += review.sites(late)
    with pytest.raises(Hold, match="chain"):
        review.validate(task, plan, [dict(FAIL, **late), late])


def test_private_attribute_name_must_be_disclosed_as_an_identifier():
    task, plan = case()
    case_site = plan["clauses"][0]["sites"][0]
    case_site.update(type="AttributeError", api="pkg.char")
    with pytest.raises(Hold, match="witness"):
        review.validate(task, plan, [{NODE: dict(ISSUE, type="AttributeError", api="pkg.char")}])
