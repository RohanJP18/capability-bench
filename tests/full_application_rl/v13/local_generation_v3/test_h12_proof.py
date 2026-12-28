"""Exercise chain admission through H11's real pairing logic with offline guest reports."""

import json

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject
from experiments.full_application_rl.v13.local_generation_v3 import h12_proof as proof
from tools import lg3_h11_grade as grade

EARLY = "tests/test_old.py"
LATE = "tests/test_new.py"
A = EARLY + "::test_old"
B = LATE + "::Case::test_new[x::y]"
C = LATE + "::Case::test_new[2]"
OTHER = LATE + "::test_other[test_new]"
SKIP = LATE + "::test_optional"
TASK = dict(chain=dict(early_tests=[EARLY], late_tests=[LATE], late_nodes=["test_new"]))


@pytest.fixture
def pairs(monkeypatch):
    suite = {EARLY: b"def test_old(): pass", LATE: b"class Case: pass"}
    nodes = []
    skipped = []
    sequence = iter(range(100))

    def pair(version, failed, role, oracle=None, unknown=()):
        code = {"p.py": f"x = {version}".encode()}

        def guest(files, script, args, **kwargs):
            issues = {
                n: dict(type="unclassified", path="", line=0, api="")
                if n in unknown
                else dict(type="AssertionError", path=n.partition("::")[0], line=1, api="")
                for n in failed
            }
            return json.dumps(
                dict(
                    challenge=args[0]["challenge"],
                    worker=f"{next(sequence):064x}",
                    collected=nodes,
                    failed=failed,
                    skipped=skipped,
                    passed=[n for n in nodes if n not in failed and n not in skipped],
                    exit_code=int(bool(failed)),
                    problem="",
                    api=[],
                    issues=issues,
                )
            )

        monkeypatch.setattr(grade.sandbox, "batch", guest)
        raw = [grade.run(code, suite, roots=["p.py"]) for _ in range(2)]
        return grade.pair(*raw, code=code, suite=suite, role=role, reference=oracle)

    def build(start=(A,), first=(B,), unknown=(), role="submission", *, reorder=False, skip=True):
        nodes[:] = [B, A, C, OTHER, SKIP] if reorder else [A, B, C, OTHER, SKIP]
        skipped[:] = [SKIP] if skip else []
        oracle = pair(2, [], "oracle")
        return (
            pair(0, list(start), "noop", oracle, unknown),
            pair(1, list(first), role, oracle, unknown),
            oracle,
        )

    return build


@pytest.mark.parametrize("role", ["noop", "submission"])
def test_new_and_existing_late_failures(pairs, role):
    assert proof.check(TASK, *pairs([A, C], [B, C, OTHER], role=role)) == dict(
        early_fixed=1, late_failures=2
    )


@pytest.mark.parametrize(
    "start,first,unknown",
    [
        ([A], [A, B], []),
        ([A, OTHER], [B], [A]),
        ([OTHER], [B], []),
        ([A], [B, OTHER], [B]),
        ([A], [OTHER], []),
        ([A], [], []),
    ],
)
def test_missing_witness(pairs, start, first, unknown):
    with pytest.raises(Hold):
        proof.check(TASK, *pairs(start, first, unknown))


@pytest.mark.parametrize(
    "change",
    [
        dict(late_tests=[EARLY]),
        dict(early_tests=[LATE]),
        dict(late_nodes=["test_ne"]),
        dict(late_nodes=[]),
    ],
)
def test_scope(pairs, change):
    with pytest.raises(Hold):
        proof.check(dict(chain=TASK["chain"] | change), *pairs())


@pytest.mark.parametrize(
    "field",
    [
        "suite",
        "runtime",
        "roots",
        "collected",
        "skipped_nodes",
        "failed_nodes",
        "witness_nodes",
        "passed",
    ],
)
def test_drift(pairs, field):
    starter, first, oracle = pairs()
    first[field] = [] if field != "passed" else 100
    with pytest.raises(Reject):
        proof.check(TASK, starter, first, oracle)


@pytest.mark.parametrize("option", [dict(reorder=True), dict(skip=False)])
def test_distinct_valid_inventories(pairs, option):
    starter, _, oracle = pairs()
    _, first, _ = pairs(**option)
    with pytest.raises(Reject, match="inventory or skips"):
        proof.check(TASK, starter, first, oracle)


def test_test_names():
    old = {
        LATE: b"""
class Case(unittest.TestCase):
    def testOld(self): pass
    def testSame(self): pass
def test_removed(): pass
@pytest.mark.parametrize('n', [1])
def test_values(n): pass
"""
    }
    new = {
        LATE: b"""
class Case(unittest.TestCase):
    def testOld(self): self.assertTrue(x)
    def testSame(self): pass  # moved
    def helper(self): pass
@pytest.mark.parametrize('n', [1, 2])
def test_values(n): pass
def helper():
    def test_nested(): pass
""",
        EARLY: b"async def test_added(): pass",
        "ignored.py": b"def test_ignore(): pass",
    }
    assert proof.test_names(old, new, [EARLY, LATE]) == ["testOld", "test_added", "test_values"]


def test_unparseable_source():
    with pytest.raises(Hold):
        proof.test_names({}, {LATE: b"def test_broken("}, [LATE])
