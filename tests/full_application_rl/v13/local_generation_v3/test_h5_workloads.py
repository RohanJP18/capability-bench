"""H5 LFU contracts. Upstream code is only run by the V12 isolation adapter."""

import json
from unittest.mock import Mock

import pytest

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation import generators, sources
from experiments.full_application_rl.v13.local_generation_v3 import h5_workloads as w
from experiments.full_application_rl.v13.local_generation_v3.source_tasks import build_history_task


@pytest.fixture(scope="module")
def task():
    spec = next(row for row in sources.OPEN if row["origin"] == "tkem/cachetools")
    if not sources.repo(spec["origin"]).exists():
        pytest.skip("cachetools mirror unavailable")
    src = sources._read(spec)
    leads = generators.history_leads(src, max_production_files=8)["leads"]
    lead = next(row for row in leads if row["fix"] == "e96310286ed0f5a8bcb5a2f52adc1bab7ebe8634")
    (restored,) = generators.restore(src, [lead])
    return build_history_task(src, lead, restored)


def test_history_contract_and_ticket(task):
    original = task["prompt"]
    profile = w.profile(task)
    assert profile == json.loads(json.dumps(profile))
    ticket = profile["public_prompt"]
    assert profile["mechanism"] and ticket == w.profile(task, 7)["public_prompt"]
    assert profile["edition_id"] != w.profile(task, 7)["edition_id"]
    assert all(term in ticket for term in ("LFUCache", "4096", "2048", "20", "CPU"))
    assert task["prompt"] == original
    for private in ("heapq", "OrderedDict", "test_lfu", task["source"]["fix_commit"], original):
        assert private not in ticket
    assert not w.validate(dict(task, task_id="0" * 64))["passed"]


def test_oracle_frequency_recency_and_reinsertion():
    ops = [
        ["put", 7, 20],
        ["put", 5, 31],
        ["get", 5],
        ["put", 7, 21],
        ["pop"],
        ["put", 5, 33],
        ["del", 7],
        ["put", 7, 44],
        ["put", 9, 11],
        ["get", 9],
        ["get", 9],
        ["get", 7],
        ["pop"],
    ]
    steps = w._oracle(2, ops)
    assert steps[2] == [31, 2, [[5, 31], [7, 20]]]
    assert steps[4] == [[5, 31], 1, [[7, 21]]]
    assert steps[8] == [None, 2, [[7, 44], [9, 11]]]
    assert steps[-1] == [[7, 44], 1, [[9, 11]]]


def test_seeded_challenges_are_valid_separate_and_replayable():
    cases = w._cases(43)
    assert cases == w._cases(43) and cases != w._cases(44)
    assert {case["phase"] for case in cases} == {"screen", "challenge"}
    assert len({str(case["ops"]) for case in cases}) == len(cases)
    assert {case["capacity"] for case in cases} >= {1, 2, 3}
    for case in cases:
        live = set()
        deleted = set()
        reinserted = False
        assert len(case["ops"]) == len(case["expected"]) <= 80
        for op, (_, size, items) in zip(case["ops"], case["expected"], strict=True):
            if op[0] in ("get", "del"):
                assert op[1] in live
            if op[0] == "pop":
                assert live
            if op[0] == "del":
                deleted.add(op[1])
            if op[0] == "put" and op[1] in deleted:
                reinserted = True
            live = set(dict(items))
            assert len(live) == size <= case["capacity"]
        assert reinserted


@pytest.mark.parametrize(
    "times, decision",
    [
        ([3, 4, 4, 4, 5], "pass"),
        ([35, 36, 34, 36, 35], "slow"),
        ([20, 20, 20, 20, 20], "hold"),
        ([3, 4, 5, 11, 13], "hold"),
        ([2, 3, 4, 35, 40], "hold"),
        ([1, 2, 3], "hold"),
        ([0, 0, 0, 0, 0], "hold"),
    ],
)
def test_performance_margin_and_dispersion(times, decision):
    assert w._timing_decision([us * 1000 * 2048 for us in times]) == decision


def test_no_unverified_history_or_submission_reaches_batch(task, monkeypatch):
    batch = Mock(side_effect=AssertionError("cannot run untrusted files via BuildKit"))
    monkeypatch.setattr(sandbox, "batch", batch)
    monkeypatch.setattr(sandbox, "image_id", Mock(side_effect=FileNotFoundError))
    for tree in ("starter_files", "reference_files"):
        altered = dict(task[tree], **{"tests/test_lfu.py": b""})
        assert not w.validate(dict(task, **{tree: altered}))["passed"]
    assert not w.grade(task, task["starter_files"], {"passed": True})["passed"]
    with pytest.raises(w.Hold):
        w._backend(controls=False)
    batch.assert_not_called()


def test_lost_collection_and_skipped_calls_do_not_count():
    native = {"collected": ["a", "b"], "passed": ["a", "b"], "failed": [], "code": 0}
    assert w._native_ok(native, ["a", "b"])
    assert not w._native_ok(native, ["a", "b", "c"])
    assert not w._native_ok(dict(native, passed=["a"]), ["a", "b"])
    assert not w._native_ok(dict(native, code=2), ["a", "b"])


def test_every_panel_exposes_reusing_a_deleted_frequency():
    for case in w._cases(96):
        if case["capacity"] == 1:
            continue
        ops = case["ops"]
        i = next(
            i
            for i in range(3, len(ops) - 3)
            if ops[i][0] == "del"
            and ops[i - 1][0] == "get"
            and ops[i + 1][0] == "put"
            and ops[i + 2][0] == "put"
            and ops[i + 3] == ["pop"]
        )
        assert ops[i][1] == ops[i - 1][1] == ops[i + 1][1] == case["expected"][i + 3][0][0]


def test_submission_scope_rejects_edits_outside_the_class(task):
    files = dict(task["starter_files"])
    for path in ("tests/test_lfu.py", "src/cachetools/__init__.py"):
        with pytest.raises(w.Hold):
            w._submission(task, {**files, path: b"# changed\n" + files[path]})
    with pytest.raises(w.Hold):
        w._submission(task, {**files, "unrelated": b""})


def test_isolated_pinned_controls_and_submission_decisions(task):
    if not (sandbox.ROOT / "image.txt").is_file():
        pytest.skip("V12 run image required for submission checks")
    report = w.validate(task, 17)
    assert report["passed"], report["reason"]
    assert report == json.loads(json.dumps(report))
    rows = report["evidence"]["controls"]
    assert rows["starter"]["mismatches"]
    assert rows["stale"]["native"]["code"] == 0 and rows["stale"]["mismatches"]
    assert rows["reference"]["performance"] == rows["alternative"]["performance"] == "pass"
    assert rows["slow"]["performance"] == "slow"
    assert w.grade(task, task["reference_files"], report, 17)["passed"]
    assert w.grade(task, w._control(task, "stale"), report, 17)["reason"] == "semantic"
    assert w.grade(task, w._control(task, "slow"), report, 17)["reason"] == "performance"
    assert w.grade(task, task["reference_files"], report, 18)["state"] == "held"
    rows["reference"]["timings"][-1]["samples_ns"][0] += 1
    assert w.grade(task, task["reference_files"], report, 17)["state"] == "held"


def test_challenge_uses_overwrites_for_promotion():
    for case in w._cases(10):
        if case["phase"] != "challenge":
            continue
        before_pop = case["ops"][: case["ops"].index(["pop"])]
        written = [op[1] for op in before_pop if op[0] == "put"]
        assert len(written) > len(set(written))


def test_changed_image_identity_cannot_enable_the_runner(monkeypatch):
    image = "sha256:" + "a" * 64
    monkeypatch.setattr(sandbox, "image_id", lambda: image)
    monkeypatch.setattr(sandbox, "call", lambda *args: (0, "sha256:" + "b" * 64))
    with pytest.raises(w.Hold, match="image mismatch"):
        w._backend(controls=True)


def test_malformed_and_truncated_worker_responses_hold():
    case = {"capacity": 1, "ops": [["put", 2, 22]], "expected": [[None, 1, [[2, 22]]]]}
    native = {"code": 1, "collected": ["a"], "passed": [], "failed": ["a"]}
    for bad in ([], [[]]):
        runner = Mock(return_value=json.dumps({"native": native, "observed": bad}))
        with pytest.raises(w.Hold):
            w._run((runner, "mock"), {w._MODULE: b""}, [case], [])
