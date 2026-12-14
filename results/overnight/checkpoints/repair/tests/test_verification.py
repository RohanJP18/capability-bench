import itertools
import json
from pathlib import Path

import pytest

from capability_bench.config import load_config
from capability_bench.evaluation.validation import validate
from capability_bench.families.constraints import AllocationFamily
from capability_bench.oracles.matching import MatchingOracle

family = AllocationFamily()
task = family.generate(load_config(Path("configs/m1_mock.yaml")), 0)


def answer(values):
    return json.dumps({f"P{i}": v for i, v in enumerate(values, 1)})


def test_all_720():
    valid = {
        "".join(p)
        for p in itertools.permutations("ABCDEF")
        if family.verify(task, answer(p)).reward
    }
    assert valid == {"BCADEF", "BCAEFD"}
    assert validate(task, MatchingOracle().solve(task), family).status == "accepted"


def test_gate_exception(monkeypatch):
    def broken(*args):
        raise RuntimeError("untrusted details")

    monkeypatch.setattr(family, "verify", broken)
    report = validate(task, MatchingOracle().solve(task), family)
    assert report.status == "quarantined"
    assert report.reason == "validation_error_RuntimeError"


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{",
        "[]",
        '{"P1":true}',
        answer("BCADE"),
        answer("BCADEFX"),
        answer("BCADEX"),
        answer("BCADED"),
        answer("ABCDEF"),
        answer("BACDEF"),
        answer("BCADEF") + " trailing",
        '{"P1":"B",' + answer("BCADEF")[1:],
    ],
)
def test_invalid(text):
    assert family.verify(task, text).reward == 0


def test_fence():
    assert family.verify(task, "  ```json\n" + answer("BCADEF") + "\n``` ").reward == 1


def test_relabel():
    # Consistent bijection on all resource references preserves validity.
    swap = dict(zip("ABCDEF", "FEDCBA", strict=True))
    g = task.payload
    renamed = type(g)(
        projects=g.projects,
        resources=tuple(swap.values()),
        eligibility=tuple((p, tuple(swap[v] for v in vs)) for p, vs in g.eligibility),
        fixed=(("P1", swap["B"]),),
    )
    assert family.verify(
        task.model_copy(update={"payload": renamed}), answer([swap[v] for v in "BCADEF"])
    ).reward
