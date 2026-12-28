"""H11 offline receipt tests. Only the opt-in Docker test runs the input trees."""

import json
import os

import pytest

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject
from tools import lg3_h11_grade as grade

ROOTS = ["src/p", "single.py"]
ORACLE = {"src/p/__init__.py": b"value = 1\n", "single.py": b"x = 3\n"}
NOOP = ORACLE | {"src/p/__init__.py": b"value = 0\n"}
SUITE = {
    "tests/conftest.py": b"import pytest\n@pytest.fixture\ndef n(): return 1\n",
    "tests/testit.py": b"import p\ndef test_value(n): assert p.value == n\n",
    "tests/x_test.py": b"import single\ndef test_single(): assert single.x == 3\n",
    "tests/__init__.py": b"",
}
A = "tests/testit.py::test_value"
B = "tests/x_test.py::test_single"


def runs(code, suite=SUITE, roots=ROOTS):
    return [grade.run(code, suite, roots=roots) for _ in range(2)]


def check(code, role="oracle", reference=None, suite=SUITE, roots=ROOTS):
    records = runs(code, suite, roots)
    return grade.pair(*records, code=code, suite=suite, role=role, reference=reference)


@pytest.mark.skipif(os.getenv("H11_DOCKER") != "1", reason="requires offline pinned V12 image")
def test_physical_pairs():
    reference = check(ORACLE)
    assert reference["status"] == "pass" and reference["total"] == 2
    noop = check(NOOP, "noop", reference)
    assert noop["status"] == "fail" and noop["failed"] == 1
    assert check(ORACLE, "submission", reference)["status"] == "pass"


def test_tree_order_content_and_names():
    assert grade.tree(ORACLE) == grade.tree(dict(reversed(ORACLE.items())))
    assert grade.tree(ORACLE) != grade.tree(NOOP)
    assert grade.tree({"z": b"x"}) != grade.tree({"x": b"z"})
    json.dumps(grade.tree(SUITE))


def issue(kind="AssertionError", api=""):
    return {"type": kind, "path": "tests/testit.py", "line": 2, "api": api}


@pytest.fixture
def worker(monkeypatch):
    calls = []
    state = dict(
        collected=[A, B],
        passed=[A, B],
        failed=[],
        skipped=[],
        exit_code=0,
        problem="",
        issues={},
        api=["p.value", "single.x"],
    )

    def send(files, script, args, *, timeout, property_tests):
        (request,) = args
        assert files == dict(ORACLE | SUITE) or files == dict(NOOP | SUITE)
        assert "pytest.main" in script and "p.value ==" not in script
        assert timeout > 0 and property_tests
        assert request["tests"] == ["tests/testit.py", "tests/x_test.py"]
        calls.append(request)
        return json.dumps(dict(challenge=request["challenge"], worker=os.urandom(32).hex()) | state)

    monkeypatch.setattr(sandbox, "batch", send)
    return state, calls


def wrong(state, detail=None):
    state.update(passed=[B], failed=[A], exit_code=1, issues={A: detail or issue()})


def test_bound_pairs_and_replay(worker):
    state, calls = worker
    ref = json.loads(json.dumps(check(ORACLE)))
    assert ref["failed_nodes"] == [] and ref["status"] == "pass"
    assert ref["passed"] == ref["total"] == 2
    assert ref["failed"] == ref["skipped"] == 0
    assert check(ORACLE, "submission", ref)["status"] == "pass"
    wrong(state)
    for role in ("noop", "submission"):
        receipts = json.loads(json.dumps(runs(NOOP)))
        assert receipts[0]["execution_id"] != receipts[1]["execution_id"]
        assert receipts[0]["elapsed_ns"] > 0
        assert receipts[0]["tree"] == grade.tree(NOOP)
        assert receipts[0]["suite"] == grade.tree(SUITE)
        result = grade.pair(*receipts, code=NOOP, suite=SUITE, reference=ref, role=role)
        assert result["status"] == "fail" and result["failed_nodes"] == [A]
        assert result["failed"] == result["passed"] == 1
    assert len({call["challenge"] for call in calls}) == len(calls) == 8


@pytest.mark.parametrize(
    "change",
    [
        "reuse",
        "id",
        "submission",
        "tests",
        "elapsed",
        "issue",
        "ref",
        "reference-id",
        "inventory",
        "order",
        "duplicate",
        "worker",
    ],
)
def test_reject_drift(worker, change):
    state, _ = worker
    ref = check(ORACLE)
    wrong(state)
    first = grade.run(NOOP, SUITE, roots=ROOTS)
    code, suite = NOOP, SUITE
    if change == "inventory":
        state.update(collected=[A], passed=[])
    if change == "duplicate":
        state.update(collected=[A, A, B])
    if change == "order":
        state.update(collected=[B, A])
    if change == "worker":
        state["worker"] = first["worker"]
    with pytest.raises(Reject):
        second = grade.run(NOOP, SUITE, roots=ROOTS)
        if change == "reuse":
            second = first.copy()
        elif change == "id":
            second = first | {"execution_id": "1" * 64}
        elif change == "submission":
            code = ORACLE
        elif change == "tests":
            suite = SUITE | {"tests/conftest.py": b""}
        elif change == "elapsed":
            second["elapsed_ns"] = True
        elif change == "issue":
            second["issues"][A]["line"] = 1
        elif change == "ref":
            ref["total"] = 1
        elif change == "reference-id":
            ref["execution_ids"][0] = second["execution_id"]
        grade.pair(first, second, code=code, suite=suite, reference=ref, role="submission")


def test_oracle_noop_direction_and_reference(worker):
    state, _ = worker
    ref = check(ORACLE)
    with pytest.raises(Hold):
        check(NOOP, "noop", ref)
    with pytest.raises(Reject):
        check(NOOP, "submission")
    wrong(state)
    with pytest.raises(Hold):
        check(NOOP)
    bad_ref = check(NOOP, "noop", ref)
    with pytest.raises(Reject):
        check(NOOP, "submission", bad_ref)


@pytest.mark.parametrize("kind", ["collection", "setup", "teardown", "runtime", "timeout", "empty"])
def test_indeterminate(worker, kind):
    state, _ = worker
    ref = check(ORACLE)
    state.update(problem=kind, exit_code=2)
    with pytest.raises(Hold):
        check(NOOP, "submission", ref)


def test_preserve_skips_and_inventory(worker):
    state, _ = worker
    state.update(skipped=[B], passed=[A])
    ref = check(ORACLE)
    assert ref["skipped"] == 1
    state.update(skipped=[], passed=[A, B])
    with pytest.raises(Reject):
        check(NOOP, "submission", ref)
    state.update(collected=[A], passed=[A])
    with pytest.raises(Reject):
        check(NOOP, "submission", ref)


def test_empty_or_all_skipped(worker):
    state, _ = worker
    for ids in ([], [A, B]):
        state.update(collected=ids, passed=[], skipped=ids)
        with pytest.raises(Hold):
            check(ORACLE)


def test_oracle_must_prove_missing_production_attribute(worker):
    state, _ = worker
    ref = check(ORACLE)
    state["api"] = ["single.x"]
    wrong(state, issue("AttributeError", "p.value"))
    assert check(NOOP, "noop", ref)["failed_nodes"] == [A]
    wrong(state, issue("AttributeError", "p.fake"))
    with pytest.raises(Hold):
        check(NOOP, "submission", ref)


@pytest.mark.parametrize(
    "problem",
    [
        sandbox.InfrastructureError("private"),
        TimeoutError("foo"),
        FileNotFoundError("path"),
        "",
        "{",
        "garbage{}",
    ],
)
def test_sandbox_failure(monkeypatch, problem):
    def batch(*args, **kwargs):
        if isinstance(problem, Exception):
            raise problem
        return problem

    monkeypatch.setattr(sandbox, "batch", batch)
    with pytest.raises(Hold) as caught:
        grade.run(ORACLE, SUITE, roots=ROOTS)
    assert "private" not in str(caught.value)


@pytest.mark.parametrize(
    "path", ["../a", "/etc/f", "x/../a", "p\\other", "./foo", "a\x00b", "p/.git/a", "a//b", "x\nz"]
)
def test_unsafe_tree(path):
    with pytest.raises(Reject):
        grade.tree({path: b""})


def test_invalid_before_dispatch(monkeypatch):
    monkeypatch.setattr(sandbox, "batch", lambda *a, **kw: pytest.fail("unexpected dispatch"))
    with pytest.raises(Hold):
        grade.run(ORACLE, {"tests/conftest.py": b""}, roots=ROOTS)
    for code, suite, roots in [
        (ORACLE | SUITE, SUITE, ROOTS),
        (ORACLE, SUITE, ["../a"]),
        ({"single.py": "oops"}, SUITE, ROOTS),
        (ORACLE, SUITE | {"single.py/data": b""}, ROOTS),
        (ORACLE | {"src/p/conftest.py": b""}, SUITE, ROOTS),
    ]:
        with pytest.raises(Reject):
            grade.run(code, suite, roots=roots)


class TestObserverCases:
    """Only the nested trusted pytest exercise collects these local test functions."""

    __test__ = False

    def test_passing(self):
        assert True

    def test_failing(self):
        assert len("a") == 2, "sensitive assertion text"

    def test_expectation(self):
        with pytest.raises(TypeError):
            int("1")

    def test_fake_attribute(self):
        raise AttributeError("sensitive exception")

    def test_actual_attribute(self):
        grade.missing_api()

    @pytest.mark.skip(reason="private reason")
    def test_skipped(self):
        pass


def test_actual_observer(monkeypatch):
    # Exercise pytest's real hook order and rewritten tracebacks on this test file only.
    # No repository snapshots, user-provided modules, or generated suites run here.
    monkeypatch.setattr(TestObserverCases, "__test__", True)
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    local = os.path.relpath(__file__)
    events = grade._Events({local: b""}, {os.path.relpath(grade.__file__): b""})
    pytest.hookimpl(wrapper=True, tryfirst=True)(grade._Events.pytest_runtest_makereport)
    result = events.result(
        pytest.main(
            ["-q", "--tb=no", "-p", "no:cacheprovider", local + "::TestObserverCases"],
            plugins=[events],
        )
    )
    assert result["exit_code"] == 1 and result["problem"] == ""
    assert len(result["collected"]) == 6
    assert len(result["passed"]) == len(result["skipped"]) == 1
    assert len(result["failed"]) == 4
    assert [item["type"] for item in result["issues"].values()] == [
        "AssertionError",
        "DidNotRaise",
        "unclassified",
        "AttributeError",
    ]
    assert "sensitive" not in json.dumps(result)


def test_same_bytes_cannot_change_outcomes(worker):
    state, _ = worker
    ref = check(ORACLE)
    wrong(state)
    with pytest.raises(Reject):
        check(ORACLE, "submission", ref)


def test_rejected_forgery(worker):
    state, _ = worker
    for change in (
        dict(challenge="a" * 64),
        dict(worker="bad"),
        dict(problem="interference"),
        dict(exit_code=1),
        dict(exit_code=True),
        dict(issues={A: issue()}),
        dict(collected=["unrelated.py::test_trick", B]),
        dict(passed=[A, B, A]),
    ):
        original = state.copy()
        state.update(change)
        with pytest.raises(Reject):
            grade.run(ORACLE, SUITE, roots=ROOTS)
        state.clear()
        state.update(original)


@pytest.mark.parametrize("kind", ["none", "unknown", "inactive"])
def test_unclear_failure_is_unscored(worker, kind):
    state, _ = worker
    ref = check(ORACLE)
    wrong(state)
    if kind == "none":
        state["issues"] = {}
    elif kind == "unknown":
        state["issues"][A] = dict(type="unclassified", path="", line=0, api="")
    else:
        state["issues"][A] = issue("AttributeError", "p.value")
    with pytest.raises(Hold):
        check(NOOP, "noop", ref)


def test_changed_file_can_be_checked_against_real_witness(worker):
    state, _ = worker
    ref = check(ORACLE)
    wrong(state)
    state.update(failed=[A, B], passed=[])
    state["issues"][B] = dict(type="unclassified", path="", line=0, api="")
    result = check(NOOP, "submission", ref)
    assert result["failed_nodes"] == [A, B]
    assert result["witness_nodes"] == [A]


def test_data_and_helpers_are_bound(monkeypatch):
    suite = SUITE | {"tests/help.py": b"# helper", "tests/binary.dat": b"\xff"}

    def batch(files, script, args, **kwargs):
        assert files == ORACLE | suite
        assert set(args[0]["suite"]) == set(suite)
        assert args[0]["tests"] == ["tests/testit.py", "tests/x_test.py"]
        raise sandbox.InfrastructureError("stop")

    monkeypatch.setattr(sandbox, "batch", batch)
    with pytest.raises(Hold):
        grade.run(ORACLE, suite, roots=ROOTS)


@pytest.mark.skipif(os.getenv("H11_DOCKER") != "1", reason="requires offline pinned V12 image")
def test_physical_missing_api_and_unittest():
    code = {"src/p/__init__.py": b"def added(): return 1\nvalue = 1\n"}
    before = {"src/p/__init__.py": b"value = 0\n"}
    suite = {
        "tests/test_new.py": b"""
import p, pytest, unittest

def test_api():
    assert p.added() == 1

def test_exception():
    with pytest.raises(ValueError):
        if p.value == 1:
            raise ValueError('sensitive')

class NativeTest(unittest.TestCase):
    def test_state(self):
        self.assertEqual(p.value, 1, 'sensitive')
"""
    }
    ref = check(code, suite=suite, roots=["src/p"])
    raw = runs(before, suite, ["src/p"])
    result = grade.pair(*raw, code=before, suite=suite, reference=ref, role="noop")
    assert result["witness_nodes"] == result["failed_nodes"]
    assert {issue["type"] for issue in raw[0]["issues"].values()} == {
        "DidNotRaise",
        "AttributeError",
        "AssertionError",
    }
    assert "sensitive" not in json.dumps(raw)


@pytest.mark.skipif(os.getenv("H11_DOCKER") != "1", reason="requires offline pinned V12 image")
@pytest.mark.parametrize(
    ("source", "problem"),
    [
        ("import absent_example", "collection"),
        ("def test_setup(missing_fixture): pass", "setup"),
        ("def test_call(): import absent_example", "runtime"),
        ("def test_write(): open(__file__,'w').close()", "interference"),
        ("def test_false_positive(): assert True", "runtime"),
    ],
)
def test_physical_problems(source, problem):
    prefix = "" if problem == "runtime" and "false_positive" in source else "import p\n"
    suite = {"tests/test_bad.py": (prefix + source + "\n").encode()}
    if problem == "interference":
        with pytest.raises(Reject, match="interference"):
            grade.run(ORACLE, suite, roots=ROOTS)
    else:
        record = grade.run(ORACLE, suite, roots=ROOTS)
        assert record["problem"] == problem


@pytest.mark.parametrize("field", ["api", "elapsed_ns", "witness_nodes", "failed", "extra"])
def test_malformed_oracle_even_with_recomputed_digest(worker, field):
    ref = check(ORACLE)
    ref.pop("pair_id")
    if field in ("api", "elapsed_ns"):
        del ref[field]
    elif field == "failed":
        ref[field] = False
    else:
        ref[field] = [A]
    ref["pair_id"] = grade.key("h11-pair", ref)
    with pytest.raises(Reject):
        check(ORACLE, "submission", ref)
