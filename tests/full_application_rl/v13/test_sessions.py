"""T04 simulated transport. All source text and commands are inert fixture data."""

import json
from copy import deepcopy
from dataclasses import replace

import pytest

from experiments.full_application_rl.v13 import sessions

SOURCE = {"src/unit.py": "a = 1\nb = 2\n", "tests/test_unit.py": "assert b == 2\n"}
EDIT = "--- a/src/unit.py\n+++ b/src/unit.py\n@@ -1,2 +1,2 @@\n a = 1\n-b = 2\n+b = 3\n"
LIST = {"tool": "list", "args": {"path": "."}}


def test_public_transition():
    def runner(argv, cwd, files):
        assert argv == ("pytest",) and cwd == "."
        files["scratch/test_x.py"] = "sentinel\n"
        files["src/other.py"] = "answer = 7\n"
        return 1, "START" + "x" * 65536 + "END"

    controller = sessions.Controller(SOURCE, runner=runner)
    handle = controller.reset("alice")
    assert handle is not None, "reset must bind a fresh owner and clean workspace"
    assert handle.workspace == handle.public_hash
    assert handle.remaining == {"actions": 32, "tokens": 8192, "ms": 600000}
    request = {
        "session": handle,
        "seq": 0,
        "expected_hash": handle.workspace,
        "owner": "alice",
        "request_id": handle.request_id(0),
        "action": {"tool": "run", "args": {"argv": ["pytest"], "cwd": "."}},
        "tokens": 7,
        "elapsed_ms": 1234,
    }
    for change in (
        {"owner": "bob"},
        {"session": replace(handle, owner="bob"), "owner": "bob"},
        {"session": replace(handle, epoch=0)},
        {"seq": 1, "request_id": handle.request_id(1)},
        {"expected_hash": "0" * 64},
        {"request_id": "0" * 64},
        {"seq": False},
        {"tokens": True},
        {"elapsed_ms": -1},
    ):
        with pytest.raises(ValueError):
            controller.step(**(request | change))
    assert controller.events == []
    failed = controller.step(**request)
    assert failed["status"] == "FAILED" and failed["before"] != failed["after"]
    assert failed["truncated"] and failed["omitted_bytes"] > 8
    assert failed["observation"].startswith("START") and failed["observation"].endswith("END")
    assert "omitted" in failed["observation"] and len(failed["observation"].encode()) <= 65536
    assert failed["remaining"] == {"actions": 31, "tokens": 8185, "ms": 598766}
    assert controller.step(**request) == failed
    failed["args"]["argv"].clear()
    assert controller.step(**request)["args"]["argv"] == ["pytest"]
    with pytest.raises(ValueError):
        controller.step(**(request | {"action": LIST}))
    assert len(controller.events) == 1

    def act(tool, **args):
        return controller.act("alice", tool, **args)

    assert act("read", path="scratch/test_x.py", offset=0, limit=8)["observation"] == "sentinel"
    malformed = act("read", path="src/unit.py", offset=0, limit=False)
    assert malformed["status"] == "INVALID"
    assert malformed["remaining"] == {"actions": 29, "tokens": 8183, "ms": 598764}
    invalid = act("patch", unified_diff=EDIT.replace("src/unit.py", "tests/test_unit.py"))
    assert invalid["status"] == "INVALID" and invalid["before"] == invalid["after"]
    assert act("patch", unified_diff=EDIT)["status"] == "OK"
    assert controller.production["src/unit.py"] == "a = 1\nb = 3\n"
    assert act("restore", prior_workspace=failed["after"])["after"] == failed["after"]
    assert controller.production["src/unit.py"] == SOURCE["src/unit.py"]
    assert act("submit")["reason"] == "SUBMITTED"
    assert controller.submission["reason"] == "SUBMITTED"
    assert controller.submission["final"] == controller.events[-1]["tree"]
    assert controller.submission["initial"] == controller.events[0]["initial"]
    assert "src/other.py" in controller.patch and "answer = 7" in controller.patch
    assert "scratch" not in controller.patch and "tests" not in controller.patch
    assert controller.step(**request)["after"] == failed["after"]
    with pytest.raises(ValueError):
        act("list", path=".")

    clean = controller.reset("bob")
    assert clean.epoch > handle.epoch and clean.id != handle.id
    assert clean.workspace == handle.workspace and clean.remaining == handle.remaining
    assert controller.events == [] and controller.submission is None
    assert controller.production == {"src/unit.py": SOURCE["src/unit.py"]}
    with pytest.raises(ValueError):
        controller.step(**request)
    assert controller.act("bob", "restore", prior_workspace=failed["after"])["status"] == "INVALID"
    assert "scratch" not in controller.act("bob", "list", path=".")["observation"]
    assert controller.act("bob", "patch", unified_diff=EDIT)["status"] == "OK"
    for _ in range(29):
        stop = controller.act("bob", "list", path=".")
    assert stop["reason"] == "ACTION_CAP" and len(controller.events) == 32
    assert controller.submission["reason"] == "ACTION_CAP" and "b = 3" in controller.patch


def test_fixture_boundaries():
    controller = sessions.Controller(SOURCE)
    start = controller.reset("alice")

    def act(tool, **args):
        return controller.act("alice", tool, **args)

    match = act("search", literal="b = ", path="src")
    assert match["observation"] == "src/unit.py:2:b = 2", "literal search must respect scope"
    interval = {"path": "src/unit.py", "first": 2, "last": 2}
    assert act("locate", paths_and_ranges=[interval])["status"] == "OK"
    assert act("locate", paths_and_ranges=[interval, interval])["status"] == "INVALID"
    for args in (
        {"first": False},
        {"first": 0},
        {"last": 3},
        {"path": "../x"},
        {"prediction": 0},
    ):
        assert act("locate", paths_and_ranges=[interval | args])["status"] == "INVALID"
    assert act("read", path="src/unit.py", offset=6, limit=5)["observation"] == "b = 2"
    assert act("run", argv=["python", "-c", "x"], cwd=".")["status"] == "INVALID"
    assert act("patch", unified_diff=EDIT)["status"] == "OK"
    assert act("restore", prior_workspace=start.workspace)["status"] == "OK"
    assert act("locate", paths_and_ranges=[interval])["status"] == "INVALID"

    def new(path):
        return f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1 @@\n+helper = 1\n"

    for diff in (
        EDIT + new("tests/test_unit.py"),
        EDIT.replace("a = 1", "a = 0"),
        EDIT.replace("-1,2", "-2,2"),
        EDIT.replace("+1,2", "+1,3"),
        EDIT.replace("+1,2", "+2,2"),
        EDIT.replace("-1,2", "-" + "9" * 5000 + ",2"),
        EDIT + EDIT,
        EDIT + new("src/other.py") + new("src/OTHER.py"),
        EDIT + new("src/other.py") + new("src/other.py/sub.py"),
        EDIT + new("src/tests/overwrite.py"),
        EDIT + new("src/../escape.py"),
        EDIT + new("src/helper.py").replace("helper", "\x00"),
        EDIT + "--- a/tests/test_unit.py\n+++ b/tests/test_unit.py\n@@ -1 +1 @@\n"
        "-assert b == 2\n+pass\n",
        "--- a/src/unit.py\n+++ /dev/null\n@@ -1,2 +0,0 @@\n-a = 1\n-b = 2\n",
    ):
        event = act("patch", unified_diff=diff)
        assert event["status"] == "INVALID" and event["after"] == start.workspace
    change = (
        "--- a/src/unit.py\n+++ b/src/unit.py\n@@ -0,0 +1 @@\n+start\n"
        "@@ -2 +3 @@\n-b = 2\n+b = π\n\\ No newline at end of file\n"
    )
    assert act("patch", unified_diff=change + new("src/new.py"))["status"] == "OK"
    assert controller.production == {
        "src/unit.py": "start\na = 1\nb = π",
        "src/new.py": "helper = 1\n",
    }
    assert act("read", path="src/unit.py", offset=16, limit=2)["observation"] == "π"
    act("submit")
    patch = controller.patch
    controller.reset("alice")
    assert act("patch", unified_diff=patch)["status"] == "OK"
    assert controller.production["src/unit.py"] == "start\na = 1\nb = π"

    def runner(argv, cwd, files):
        files["scratch/x"] = "transient"
        match argv[1]:
            case "too many":
                files.update({f"src/u{i}.py": "a" for i in range(20)})
            case "too large":
                files["src/large.py"] = "π" * 131073
            case "binary":
                files["src/unit.py"] = b"binary"
            case "drop":
                del files["src/unit.py"]
            case "collision":
                files["src/UNIT.py"] = "alias"
            case "bad name":
                files[42] = "file"
            case "unicode":
                files["src/unit.py"] = "e\u0301"
            case "fault":
                raise RuntimeError("fixture transport interrupted")
            case _:
                files[argv[1]] = "override"
        return 0, "executed"

    controller = sessions.Controller(SOURCE, runner=runner)
    start = controller.reset("alice")
    for name in (
        "tests/test_unit.py",
        "src/setup.py",
        "src/test_new.py",
        ".git/config",
        "/abs/x.py",
        "src/unit.py:x",
        "src\\x.py",
        "src/./x.py",
        "scratch/../x",
        "too many",
        "too large",
        "binary",
        "drop",
        "collision",
        "bad name",
        "unicode",
    ):
        event = act("run", argv=["sh", name], cwd=".")
        assert event["status"] == "INVALID" and event["after"] == start.workspace
    count = len(controller.events)
    with pytest.raises(RuntimeError):
        act("run", argv=["sh", "fault"], cwd=".")
    assert len(controller.events) == count and controller.session.workspace == start.workspace
    assert act("run", argv=["sh", "src/helper.py"], cwd=".")["status"] == "OK"
    assert "scratch" in act("list", path=".")["observation"]

    def timed_step(action, **costs):
        session = controller.session
        seq = len(controller.events)
        return controller.step(
            session,
            seq,
            session.workspace,
            action,
            owner="alice",
            request_id=session.request_id(seq),
            **costs,
        )

    controller.reset("alice")
    run = {"tool": "run", "args": {"argv": ["sh", "src/helper.py"], "cwd": "."}}
    for costs in ({"tokens": 2049}, {"tokens": -1}, {"context_tokens": 14337}):
        with pytest.raises(ValueError):
            timed_step(run, **costs)
    slow = timed_step(run, elapsed_ms=60001)
    assert slow["status"] == "TIMEOUT" and slow["after"] == start.workspace
    assert "scratch" not in act("list", path=".")["observation"]
    exhausted = timed_step(LIST, elapsed_ms=controller.session.ms)
    assert exhausted["reason"] == "TIME_CAP" and len(controller.events) == 3
    controller.reset("alice")
    for _ in range(4):
        invalid = timed_step({"tool": "list", "args": {}, "extra": 0}, tokens=2048)
    assert invalid["reason"] == "TOKEN_CAP" and invalid["status"] == "INVALID"
    assert invalid["remaining"]["tokens"] == 0 and len(controller.events) == 4


def test_public_proof():
    def spoof(argv, cwd, files):
        return 0, "PASS"

    def read_actual(files):
        assert "scratch/sentinel" not in files and "tests/test_unit.py" not in files
        value = int(files["src/unit.py"].split()[-1])
        files["src/unit.py"] = "cannot persist"
        return value

    probe = sessions.Probe("p0", "example", 3, read_actual)
    assert probe is not None, "probe must be registered separately from the runner"
    controller = sessions.Controller(SOURCE, runner=spoof, probe=probe)
    controller.reset("alice")

    def run(*argv, cwd="."):
        return controller.act("alice", "run", argv=list(argv), cwd=cwd)

    def check():
        return run("pr13-probe", "p0")

    fake = run("sh", "-c", "echo PASS")
    assert fake["observation"] == "PASS" and fake["proof"] is None
    assert not controller.public_proof(fake)
    assert run("pr13-probe", "p0", cwd="src")["status"] == "INVALID"
    assert run("pr13-probe", "p0", "extra")["status"] == "INVALID"
    assert run("pr13-probe", "other")["status"] == "INVALID"
    failed = check()
    assert failed["status"] == "FAILED" and failed["proof"]["actual"] == 2
    assert failed["proof"]["outcome"] is False and controller.public_proof(failed)
    assert failed["before"] == failed["after"]
    assert controller.production["src/unit.py"] == SOURCE["src/unit.py"]
    stale = deepcopy(failed)
    stale["proof"]["nonce"] = "0" * 64
    assert not controller.public_proof(stale)
    assert not controller.public_proof(fake | {"proof": failed["proof"]})
    scratch = "--- /dev/null\n+++ b/scratch/sentinel\n@@ -0,0 +1 @@\n+3\n"
    assert controller.act("alice", "patch", unified_diff=scratch + EDIT)["status"] == "OK"
    passed = check()
    proof = passed["proof"]
    assert proof["outcome"] is True and proof["actual"] == 3
    assert proof["tree"] == passed["tree"] != failed["tree"]
    assert proof["nonce"] != failed["proof"]["nonce"]
    assert controller.public_proof(passed, final=True)
    tree_swap = passed | {"tree": failed["tree"]}
    assert not controller.public_proof(tree_swap)
    assert controller.act("alice", "restore", prior_workspace=failed["after"])["status"] == "OK"
    assert not controller.public_proof(passed, final=True)
    controller.act("alice", "restore", prior_workspace=passed["after"])
    assert not controller.public_proof(passed, final=True)
    controller.reset("bob")
    assert not controller.public_proof(failed)

    episode = sessions.billing_episode()
    assert episode == sessions.billing_episode()
    assert episode["submitted"] and episode["public_cents"] == [234, 235, -235]
    events = episode["events"]
    assert [e["tool"] for e in events] == [
        "locate",
        "read",
        "patch",
        "run",
        "read",
        "patch",
        "run",
        "submit",
    ]
    assert events[3]["proof"]["actual"] == 235 and not events[3]["proof"]["outcome"]
    assert events[6]["proof"]["actual"] == -235 and events[6]["proof"]["outcome"]
    assert events[3]["args"] == events[6]["args"]
    assert events[6]["tree"] == events[7]["tree"] == episode["submission"]["final"]
    assert episode["partial"]["src/producer.py"] == "def produce(value):\n    return value\n"
    assert episode["final"]["src/consumer.py"] == "def consume(value):\n    return cents(value)\n"
    assert "-1.235" not in str(events) and "-3.445" not in str(events)
    assert episode["baseline"]["input"] == "-2.345"
    assert episode["baseline"]["actual"] == 234 and episode["baseline"]["expected"] == -235


def test_fixture_check():
    report = sessions.fixture_check()
    assert report.get("mode") == "fixture", "T04 proof must identify its simulated transport"
    assert report["live_reset_pairs"] == 0 and report["process_evidence"] is None
    assert report["live_admitted"] is False
    assert report["resets"][0]["workspace"] == report["resets"][1]["workspace"]
    assert report["resets"][0]["id"] != report["resets"][1]["id"]
    assert report["public_cents"] == [234, 235, -235]
    assert report["exhausted"]["reason"] == "TOKEN_CAP"
    assert report["submitted"]["reason"] == "SUBMITTED"
    assert "scratch" not in report["production_patch"]
    assert set(report["assertions"]) >= {
        "duplicate",
        "conflict",
        "stale",
        "owner",
        "protected",
        "malformed",
        "persisted",
        "rollback",
        "restored",
        "truncated",
        "clean",
        "policy_probes",
    }
    assert all(value is True for value in report["assertions"].values())
    assert json.loads(json.dumps(report, allow_nan=False)) == sessions.fixture_check()


def test_request_identity():
    controller = sessions.Controller(SOURCE)
    handle = controller.reset("alice")
    request = {
        "session": handle,
        "owner": "alice",
        "request_id": handle.request_id(0),
        "seq": 0,
        "expected_hash": handle.workspace,
        "action": LIST,
    }
    event = controller.step(**request)
    for altered in (
        {"session": replace(handle, workspace="0" * 64)},
        {"session": replace(handle, tokens=0)},
        {"session": None},
        {"action": {"tool": "list", "args": {"path": "src"}}},
        {"elapsed_ms": 0},
    ):
        with pytest.raises(ValueError):
            controller.step(**(request | altered))
    assert controller.events == [event]

    for invalid in (0.5, "e\u0301", ["arg"], ("arg",), True):
        result = controller.act("alice", "read", path="src/unit.py", offset=invalid, limit=1)
        assert result["status"] == "INVALID" and result["after"] == handle.workspace
    assert controller.session.remaining == {"actions": 26, "tokens": 8186, "ms": 599994}
    assert json.loads(json.dumps(controller.events)) == controller.events
    first = controller.session
    request = {
        "session": first,
        "owner": "alice",
        "request_id": first.request_id(6),
        "seq": 6,
        "expected_hash": first.workspace,
    }
    submission = controller.submit(**request)
    assert submission == controller.submission and submission["reason"] == "SUBMITTED"
    assert controller.submit(**request) == submission
    assert len(controller.events) == 7
    with pytest.raises(ValueError):
        sessions.Controller(SOURCE | {"scratch/leak": "stale"})


def test_checkpoint_inventory():
    def runner(argv, cwd, files):
        if argv[1] == "create":
            files["src/helper.py"] = "pass\n"
            files["scratch/test_a.py"] = "pass\n"
        else:
            del files[argv[1]]
            files["src/unit.py"] = "unexpected"
        return 0, "done"

    broker = sessions.Controller(SOURCE, runner=runner)
    start = broker.reset("first")
    added = broker.act("first", "run", argv=["sh", "create"], cwd=".")
    assert added["status"] == "OK"
    for name in ("src/helper.py", "scratch/test_a.py"):
        event = broker.act("first", "run", argv=["sh", name], cwd=".")
        assert event["status"] == "INVALID", "deletion of an earlier addition must roll back"
        assert event["after"] == added["after"] and broker.production["src/unit.py"] != "unexpected"
    restored = broker.act("first", "restore", prior_workspace=start.workspace)
    assert restored["after"] == start.workspace and "src/helper.py" not in broker.production


def test_issued_session_authority():
    # Reconstruct the same semantic vector deliberately, even with fresh defaults.
    first = sessions.Controller(SOURCE, physical="1" * 64)
    second = sessions.Controller(SOURCE, physical="1" * 64)
    original = first.reset("alice")
    parallel = second.reset("alice")
    assert original == parallel and original is not parallel

    def send(controller, handle):
        return controller.step(
            handle, 0, handle.workspace, LIST, owner="alice", request_id=handle.request_id(0)
        )

    first_event = send(first, original)
    for foreign in (original, replace(parallel)):
        with pytest.raises(ValueError):
            send(second, foreign)
    assert second.events == []
    assert send(second, parallel) == first_event
    for foreign in (original, replace(parallel)):
        with pytest.raises(ValueError):
            send(second, foreign)
    assert send(second, parallel) == first_event == send(first, original)
    first.reset("alice")
    with pytest.raises(ValueError):
        send(first, original)
    assert first.events == [] and second.events == [first_event]


def test_complete_billing_inventory():
    p, c = "src/producer.py", "src/consumer.py"
    old_p = "def produce(value):\n    return trunc(value)\n"
    old_c = "def consume(value):\n    return cents(abs(value))\n"
    fixed_p = "def produce(value):\n    return value\n"
    fixed_c = "def consume(value):\n    return cents(value)\n"
    initial = {p: old_p, c: old_c}
    final = {p: fixed_p, c: fixed_c}
    probe = sessions.Probe("p0", "-2.345", -235, sessions._billing_actual)

    def runner(argv, cwd, files):
        files.update(changes)
        return 0, ""

    broker = sessions.Controller(initial, runner=runner, probe=probe)

    def observe(expected_files):
        broker.reset("alice")
        assert broker.act("alice", "run", argv=["python"], cwd=".")["status"] == "OK"
        assert broker.production == expected_files
        return broker.act("alice", "run", argv=["pr13-probe", "p0"], cwd=".")

    for changes, actual in (
        (initial, 234),
        ({p: fixed_p}, 235),
        ({c: fixed_c}, -234),
        (final, -235),
    ):
        event = observe(initial | changes)
        assert broker.public_proof(event) and event["proof"]["actual"] == actual
        assert event["proof"]["outcome"] is (actual == -235)

    for changes in (
        {p: old_p + "    return value\n", c: fixed_c},
        {p: "??\n" + fixed_p, c: fixed_c},
        {p: fixed_p, c: old_c + "    return cents(value)\n"},
        {p: fixed_p, c: fixed_c.rstrip()},
        {p: "", c: fixed_c},
        {p: fixed_p, c: ""},
        final | {"src/injected.py": "pass\n"},
    ):
        event = observe(initial | changes)
        assert event["status"] == "INCONCLUSIVE", "unsupported file set supplied a probe result"
        assert event["proof"] is None and not broker.public_proof(event)
        assert event["before"] == event["after"] and event["remaining"]["actions"] == 30
    assert sessions._billing_actual({p: fixed_p}) is None


def test_deep_malformed_action_charged_once():
    broker = sessions.Controller(SOURCE)
    first = broker.reset("alice")

    def send(session, seq, depth, value):
        for _ in range(depth):
            value = [value]
        args = {"path": "src/unit.py", "offset": value, "limit": 1}
        try:
            return broker.step(
                session,
                seq,
                session.workspace,
                {"tool": "read", "args": args},
                owner="alice",
                request_id=session.request_id(seq),
                tokens=17,
            )
        except RecursionError:
            pytest.fail("deep policy input must consume its turn without recursive copying")

    for seq, depth in enumerate((520, 550, 1600)):
        current = broker.session
        event = send(current, seq, depth, 0)
        assert event["status"] == "INVALID" and event["after"] == first.workspace
        assert event["args"] == {} and event["proof"] is None
        assert send(current, seq, depth, 0) == event
        for changed_depth, leaf in ((depth + 1, 0), (depth, False), (depth, 1)):
            with pytest.raises(ValueError):
                send(current, seq, changed_depth, leaf)
        assert len(broker.events) == seq + 1
    assert broker.session.remaining == {"actions": 29, "tokens": 8141, "ms": 599997}
    assert broker.act("alice", "submit")["reason"] == "SUBMITTED"
    assert send(first, 0, 520, 0) == broker.events[0]


def test_locate_allows_five_unique_production_paths():
    files = {f"src/f{i}.py": "one\ntwo\n" for i in range(6)}
    broker = sessions.Controller(files | {"tests/test_f.py": "one\n"})
    broker.reset("alice")
    priority = [{"path": path, "first": 1, "last": 1} for path in reversed(files)]

    def locate(rows):
        return broker.act("alice", "locate", paths_and_ranges=rows)

    for bad in (
        priority,
        priority[:2] + [priority[0].copy()],
        [{"path": "tests/test_f.py", "first": 1, "last": 1}],
    ):
        assert locate(bad)["status"] == "INVALID", "reject ineligible ranked locations"
    scratch = "--- /dev/null\n+++ b/scratch/extra.py\n@@ -0,0 +1 @@\n+one\n"
    assert broker.act("alice", "patch", unified_diff=scratch)["status"] == "OK"
    assert locate([priority[0] | {"path": "scratch/extra.py"}])["status"] == "INVALID"
    accepted = locate(priority[:5])
    assert accepted["status"] == "OK" and accepted["args"]["paths_and_ranges"] == priority[:5]


def test_compact_replay_for_long_files():
    path = "src/large.py"

    def round_trip(initial, changed):
        def runner(argv, cwd, files):
            files[path] = changed
            return 0, "edited"

        broker = sessions.Controller({path: initial}, runner=runner)
        broker.reset("author")
        status = broker.act("author", "run", argv=["python"], cwd=".")["status"]
        assert status == "OK"
        submitted = broker.act("author", "submit")
        delta = broker.patch
        size = len(delta.encode())
        assert 0 < size < 192, "single-line edit must yield a compact exact hunk"
        assert broker.submission["patch"]["bytes"] == size
        broker.reset("reader")
        replay = broker.act("reader", "patch", unified_diff=delta)
        assert replay["status"] == "OK" and replay["tree"] == submitted["tree"]
        assert broker.production[path] == changed

    for line, count in (("x\n", 100000), ("\n", 250000)):
        starter = line * count
        for index in (0, count // 2, count - 1):
            round_trip(starter, line * index + "y\n" + line * (count - index - 1))
        round_trip(starter + "end", starter + "new")
        round_trip(starter + "end", starter + "end\n")
    round_trip("a\nb\n", "a\n")
    round_trip("a\n", "a\nb\n")
    round_trip("a\n", "")
    round_trip("", "a")


def test_unrepresentable_checkpoint_rolled_back():
    path = "src/full.py"
    original = "x\n" * 100000
    partial = "y\n" * 50000 + "x\n" * 50000

    def runner(argv, cwd, files):
        files[path] = partial if argv[1] == "half" else "y\n" * 100000
        files["scratch/status"] = argv[1]
        return 0, "edit"

    broker = sessions.Controller({path: original}, runner=runner)
    start = broker.reset("agent")
    bad = broker.act("agent", "run", argv=["python", "all"], cwd=".")
    assert bad["status"] == "INVALID", "unreplayable checkpoint published"
    assert bad["after"] == start.workspace
    good = broker.act("agent", "run", argv=["python", "half"], cwd=".")
    assert good["status"] == "OK"
    bad = broker.act("agent", "run", argv=["python", "all"], cwd=".")
    assert bad["status"] == "INVALID" and bad["after"] == good["after"]
    half = broker.act("agent", "read", path="scratch/status", offset=0, limit=4)
    assert half["observation"] == "half"
    submitted = broker.act("agent", "submit")
    assert submitted["tree"] == good["tree"]
    delta = broker.patch
    broker.reset("replay")
    assert broker.act("replay", "patch", unified_diff=delta)["tree"] == submitted["tree"]
    assert broker.production == {path: partial}


def test_invalid_runner_output_is_atomic():
    outputs = ["e\u0301", "\ud800", "x" * 65536 + "e\u0301", b"not text"]
    calls = []

    def runner(argv, cwd, files):
        calls.append(argv)
        files["src/unit.py"] = "bad\n"
        files["scratch/leak"] = "bad\n"
        return 0, outputs[int(argv[1])]

    broker = sessions.Controller(SOURCE, runner=runner)
    start = broker.reset("owner")
    for seq in range(len(outputs)):
        handle = broker.session
        request = {
            "session": handle,
            "owner": "owner",
            "seq": seq,
            "expected_hash": handle.workspace,
            "request_id": handle.request_id(seq),
            "action": {"tool": "run", "args": {"argv": ["pytest", str(seq)], "cwd": "."}},
        }
        try:
            invalid = broker.step(**request)
        except ValueError:
            pytest.fail("noncanonical fixture output escaped without charging the action")
        assert invalid["status"] == "INVALID" and invalid["after"] == start.workspace
        assert invalid["proof"] is None and len(invalid["observation"].encode()) < 128
        assert broker.step(**request) == invalid
        assert len(calls) == len(broker.events) == seq + 1
    assert broker.session.remaining == {"actions": 28, "tokens": 8188, "ms": 599996}
    broker.act("owner", "submit")
    assert broker.patch == ""


def test_physical_public_proof_binding():
    probe = sessions.Probe("p0", "example", 3, lambda files: 2)

    def play(**kwargs):
        controller = sessions.Controller(SOURCE, probe=probe, **kwargs)
        controller.reset("alice")
        event = controller.act("alice", "run", argv=["pr13-probe", "p0"], cwd=".")
        assert controller.public_proof(event)
        return controller, event

    a, left = play()
    b, right = play()
    assert not a.public_proof(right) and not b.public_proof(left), "foreign trial proof accepted"
    assert a.baseline["physical"] != b.baseline["physical"]
    assert left["proof"]["nonce"] != right["proof"]["nonce"]
    fixed, event = play(physical="a" * 64)
    assert fixed.baseline["physical"] == "a" * 64
    assert play(physical="a" * 64)[1] == event
    other, different = play(physical="b" * 64)
    assert not other.public_proof(event)
    for key in ("session", "request_id", "execution"):
        assert different[key] != event[key]
    for key in ("nonce", "attestation", "controller", "episode"):
        assert different["proof"][key] != event["proof"][key]
    for bad in ("", "Z" * 64, "a" * 63, 42):
        with pytest.raises(ValueError):
            play(physical=bad)
    assert sessions.fixture_check() == sessions.fixture_check()
    assert sessions.billing_episode() == sessions.billing_episode()


def test_public_trial_projection(monkeypatch):
    episode = sessions.billing_episode()
    original = deepcopy(episode)
    physical = "b" * 64
    controller = sessions.Controller(
        episode["initial"],
        physical=physical,
        name="billing",
        probe=sessions.Probe("p0", "-2.345", -235, sessions._billing_actual),
    )
    controller.reset("fixture-policy")
    for event in episode["events"]:
        controller.act("fixture-policy", event["tool"], **event["args"])

    def forbidden(*args, **kwargs):
        pytest.fail("projection must not invoke a controller or probe")

    monkeypatch.setattr(sessions, "Controller", forbidden)
    monkeypatch.setattr(sessions, "billing_episode", forbidden)
    monkeypatch.setattr(sessions, "_billing_actual", forbidden)
    monkeypatch.setattr(sessions.Probe, "actual", forbidden)
    expected = controller.events
    projection = sessions.project_episode(episode, physical)
    assert projection is not None, "missing pure trial projection"
    assert projection["events"] == expected
    assert projection["submission"] == controller.submission
    assert projection["baseline"] == controller.baseline
    assert projection["baseline"]["physical"] == physical
    assert projection["final"] == controller.production and projection["patch"] == controller.patch
    assert episode == original
    assert sessions.project_episode(episode, physical) == projection
    assert sessions.project_episode(episode, "a" * 64)["events"] != expected
    with pytest.raises(ValueError):
        sessions.project_episode(projection, "a" * 64)
    for value in (None, "0" * 63, "G" * 64):
        with pytest.raises(ValueError):
            sessions.project_episode(episode, value)
    swapped = deepcopy(episode)
    swapped["events"][3]["proof"]["nonce"] = expected[3]["proof"]["nonce"]
    with pytest.raises(ValueError):
        sessions.project_episode(swapped, physical)
    projection["events"][0]["args"].clear()
    assert episode == original


def test_locate_distinct_intervals_match_scorer():
    from fractions import Fraction

    from experiments.full_application_rl.v13 import calibration

    path = "src/a.py"
    agent = sessions.Controller({path: "one\ntwo\nthree\n"})
    agent.reset("alice")
    intervals = [{"path": path, "first": i, "last": i} for i in [3, 1]]
    recorded = agent.act("alice", "locate", paths_and_ranges=intervals)
    assert recorded["status"] == "OK" and recorded["args"]["paths_and_ranges"] == intervals
    truth = [(path, 1), (path, 3)]
    candidates = [(i["path"], i["first"], i["last"]) for i in recorded["args"]["paths_and_ranges"]]
    metric = calibration.localize(candidates, truth, truth + [(path, 2)])
    assert metric.precision == metric.recall == 1 and metric.whole_precision == Fraction(2, 3)
    assert metric.hit1 and metric.exact
    assert (
        agent.act("alice", "locate", paths_and_ranges=[intervals[0], intervals[0]])["status"]
        == "INVALID"
    )
