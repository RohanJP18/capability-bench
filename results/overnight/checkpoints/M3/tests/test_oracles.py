import itertools
import random
from pathlib import Path

import pytest

from capability_bench.config import load_config
from capability_bench.evaluation.validation import validate
from capability_bench.families.constraints import AllocationFamily
from capability_bench.oracles.matching import MatchingOracle, maximum_matching
from capability_bench.schemas import AllocationPayload


def graph(rows, fixed=()):
    projects = tuple(map(str, range(len(rows))))
    return AllocationPayload(
        projects=projects,
        resources=tuple("ABCDEF"[: len(rows)]),
        eligibility=tuple(zip(projects, map(tuple, rows), strict=True)),
        fixed=fixed,
    )


@pytest.mark.parametrize(
    ("rows", "size"),
    [
        (["A", "B"], 2),
        (["AB", "A"], 2),
        (["A", "A"], 1),
        (["", "B"], 1),
        (["AB", "AB", "CD", "CD"], 4),
    ],
)
def test_cases(rows, size):
    assert len(maximum_matching(graph(rows))) == size


def test_anchors_and_infeasible():
    assert maximum_matching(graph(["A", "B"], (("0", "A"), ("1", "B")))) == {"0": "A", "1": "B"}
    f = AllocationFamily()
    task = f.generate(load_config(Path("configs/m1_mock.yaml")), 0)
    assert MatchingOracle().solve(task).status == "feasible"
    bad = task.model_copy(update={"payload": graph(["A", "A"])})
    result = MatchingOracle().solve(bad)
    assert result.status == "infeasible" and result.solution is None
    assert validate(bad, result, f).status == "rejected"


def test_exhaustive_120_graphs():
    rng = random.Random(61)
    for n in range(1, 7):
        resources = "ABCDEF"[:n]
        for _ in range(20):
            rows = [{v for v in resources if rng.randrange(2)} for _ in resources]
            result = maximum_matching(graph([sorted(row) for row in rows]))
            optimum = max(
                sum(v in rows[i] for i, v in enumerate(perm))
                for perm in itertools.permutations(resources)
            )
            assert len(result) == len(set(result.values())) == optimum
            assert all(v in rows[int(i)] for i, v in result.items())


def test_long_augmenting_path():
    n = 1500
    p = tuple(map(str, range(n)))
    rows = tuple((p[i], (p[i], p[i + 1])) for i in range(n - 1)) + ((p[-1], ("0",)),)
    assert len(maximum_matching(AllocationPayload(projects=p, resources=p, eligibility=rows))) == n
