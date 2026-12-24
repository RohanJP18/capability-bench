"""Private reducer tests. No credentials, repository code execution or empirical votes."""

import copy
import importlib
import itertools
import json
from dataclasses import asdict, replace
from hashlib import sha256

import pytest

from experiments.full_application_rl.v13 import verification as parent
from experiments.full_application_rl.v13.local_generation import runtime, sources
from experiments.full_application_rl.v13.local_generation.oracle import frame
from experiments.full_application_rl.v13.local_generation.sources import encode

NAME = "experiments.full_application_rl.v13.local_generation_v2.verification"


@pytest.fixture
def v():
    if importlib.util.find_spec(NAME) is None:
        return None
    return importlib.import_module(NAME)


def digest(text):
    return sha256(text.encode()).hexdigest()


def key(domain, payload):
    return sha256(encode(["lg2", domain, payload])).hexdigest()


def verify(role, purpose, payload):
    assert type(payload) is bytes and purpose
    return "fixture-" + role


def snapshot(family, parents=()):
    tip = digest("revision" + family)[:40]
    dag = {tip: list(parents), **{p: [] for p in parents}}
    return sources.Source(
        dict(
            plan=dict(origin=family, revision=tip),
            oid=tip,
            graph=sources.key("ancestry", dag),
            parents=list(parents),
        ),
        {},
        dag,
    )


def frozen_sources(family):
    return [snapshot(family)]


_RECEIPTS = {}


def native(raw):
    return copy.deepcopy(_RECEIPTS[raw["request"]["nonce"]])


verify.native = native
verify.ancestry = frozen_sources


def _physical(req, workspace, production, nonce, failed):
    hashes = {k: digest(t) for k, t in workspace.items()}
    variant = sha256(encode(hashes)).hexdigest()
    request = dict(
        study=digest("study"),
        domain="native",
        source=req["source"],
        files=hashes,
        tree=req["tree"],
        variant=variant,
        mask=-1,
        repeat=req["repeat"],
        nonce=nonce,
        producer=req["producer"],
        marker=req["repeat"] == 0,
        suite=["tests/t.py"],
        selectors=req["suite"],
        production=sorted(production),
        donors=None,
        base=runtime.sandbox.BASE,
        wheels=runtime.WHEELS,
        edge=None,
        inputs=[],
        trace=False,
    )
    (node,) = req["suite"]
    reason = ["assertion", "tests/t.py", 1, "assert actual == expected"] if failed else None
    rows = [
        [node, "setup", "passed", None, False],
        [node, "call", "failed" if failed else "passed", reason, False],
        [node, "teardown", "passed", None, False],
    ]
    data = dict(
        nonce=nonce,
        nodes=[node],
        rows=rows,
        imports=sorted(production),
        code=int(failed),
        error=[],
        trace=None,
        before=variant,
        after=variant,
        uid=65534,
        shared=False,
        proxy=False,
        fresh=True,
        status=int(failed),
        size=600,
        teardown=True,
        ns=2000,
        cpu=1500,
        peak=8192,
    )
    return dict(request=request, request_id=key("native", request), data=data, wall=4000)


def files(n):
    return {"m.py": f"def f(x): return {n}\n", "tests/t.py": "assert True"}


def variant(label, n, witness):
    return dict(label=label, files=files(n), witness=witness, proof=digest("proof-" + label))


def seal(lock, opened):
    salt = digest("fixture comparison" + lock["task"])
    items = []
    for row in opened:
        tree = key("tree", [[k, "100644", digest(t)] for k, t in sorted(row["files"].items())])
        items.append([row["label"], sha256(encode(row)).hexdigest(), key("equality", [salt, tree])])
    return dict(task=lock["task"], profile=lock["program"], salt=salt, items=items)


def problem():
    pool = [frame(i) for i in range(7)]
    ids = [key("input", x) for x in pool]
    public = ids[:1]
    qual, challenge = parent.partition_cases(ids, public, [], seed=13, challenge_seed=14)
    spec = dict(
        requirements=digest("published"),
        invariant=digest("truth"),
        domain=digest("domain"),
        pool=pool,
        boundaries=[],
        public=public,
        seed=13,
        challenge_seed=14,
        preserve=[qual[-1], challenge[-1]],
        expected={i: frame(1) for i in ids},
        declared=[],
    )
    lock = dict(
        task=digest("task"),
        source=digest("source"),
        role="train",
        origin="B",
        ticket=digest("ticket"),
        producer=digest("producer"),
        environment=digest("env"),
        program=digest("driver"),
        production=["m.py"],
        suite=["tests/t.py::test_one"],
        spec=spec,
        peer=copy.deepcopy(spec),
    )
    lock["ticket"] = expected_ticket(lock)
    ordinary = [
        variant(label, 0 if label == "nop" else n, None if n < 2 else qual[0])
        for n, label in enumerate(
            [
                "reference",
                "alternate",
                "starter",
                "nop",
                "public_only",
                "boundary",
                "error",
                "shape",
                "overfit",
            ]
        )
    ]
    ordinary[3]["files"] = files(2)
    opened = [variant("unseen", 9, challenge[0]), variant("unseen_alternate", 10, None)]
    return lock, ordinary, seal(lock, opened), opened


class Runner:
    """Replay a fixture panel at the process boundary, including all physical attempts."""

    def __init__(self, lock, change=None):
        self.change = change
        self.physical = itertools.count(1)
        self.requests = []
        spec = lock["spec"]
        self.private = parent.partition_cases(
            list(spec["expected"]), spec["public"], [], seed=13, challenge_seed=14
        )
        self.wrong = {spec["public"][0], self.private[0][0], self.private[1][0]}

    def nonce(self):
        return f"{next(self.physical):032x}"

    def __call__(self, request, workspace):
        self.requests.append(request)
        assert "expected" not in str(request)
        label = request["label"]
        fails = self.wrong if label in {"starter", "nop", "noop"} else set()
        if label in {"public_only", "boundary", "error", "shape", "overfit"} or label.startswith(
            "mask"
        ):
            fails = {self.private[0][0]}
        if label == "unseen":
            fails = {self.private[1][0]}
        raw = dict(
            request=request,
            actor="fixture-runner",
            nonce=self.nonce(),
            startup=[self.nonce(), "compiled", "imported"],
            panels=[],
            native=[
                [self.nonce(), [[node, "fail" if fails else "pass"] for node in request["suite"]]]
                for _ in range(2)
            ],
        )
        for name, cases in request["panels"]:
            rows = [[self.nonce(), case, frame(0 if case in fails else 1)] for case, _ in cases]
            raw["panels"].append([name, self.nonce(), rows])
        if self.change:
            self.change(raw)
        production = [p for p in workspace if not p.startswith("tests/")]
        _RECEIPTS[request["nonce"]] = [
            _physical(request, workspace, production, token, labels[0][1] == "fail")
            for token, labels in raw["native"]
        ]
        return raw


def start(v, change=None, *, setup=None, actor=verify, seen=None):
    lock, ordinary, sealed, opened = setup or problem()
    run = Runner(lock, change)
    seen = set() if seen is None else seen
    result = v.controls(lock, ordinary, sealed, verify=actor, run=run, seen=seen)
    return result, run, opened, seen


def test_controls(v):
    assert callable(getattr(v, "controls", None))
    result, run, _, _ = start(v)
    assert result["status"] == "ordinary"
    assert len(run.requests) == 18
    assert [r["label"] for r in run.requests[::2]] == [
        "reference",
        "alternate",
        "starter",
        "nop",
        "public_only",
        "boundary",
        "error",
        "shape",
        "overfit",
    ]
    assert all(not r["parents"] for r in run.requests[:4])
    assert all(len(r["parents"]) == 4 for r in run.requests[4:])
    assert len(result["grades"]) == 18
    assert result["qualified"] is False


def test_registrations_exact_scope(v):
    assert callable(getattr(v, "registrations", None))
    lock, variants, sealed, _ = problem()
    expected = v.registrations(lock, variants, sealed)
    assert len(expected) == 8 and expected[0] == ("curator", "behavior", expected_behavior(lock))
    assert expected[-1] == ("challenger", "seal", sealed)


def test_controls_label_only_disallowed(v):
    def missing(*args):
        return verify(*args)

    with pytest.raises(LookupError):
        start(v, actor=missing)


def test_controls_native_contradiction(v):
    def change(raw):
        if raw["request"]["label"] in ("starter", "nop"):
            for _, labels in raw["native"]:
                labels[0][1] = "pass"

    assert start(v, change)[0]["status"] == "quarantine"


@pytest.mark.parametrize(
    "kind",
    [
        "setup",
        "foreign",
        "import",
        "assertion",
        "missing",
        "teardown",
        "nonce",
        "files",
        "swapped",
        "panel",
        "different_repeat",
        "misbound",
        "code",
    ],
)
def test_controls_physical_f3(v, kind):
    def changed(raw):
        pair = native(raw)
        if raw["request"]["label"] != "starter":
            return pair
        data = pair[0]["data"]
        if kind == "setup":
            data["rows"][0][2] = "failed"
        elif kind == "foreign":
            data["nodes"][0] = "tests/t.py::other"
        elif kind == "import":
            data["imports"] = ["unrelated.py"]
        elif kind == "assertion":
            data["rows"][1][3][0] = "exception"
        elif kind == "missing":
            data["rows"].pop()
        elif kind == "teardown":
            data["teardown"] = False
        elif kind == "nonce":
            data["nonce"] = "0" * 32
        elif kind == "files":
            data["before"] = digest("different")
        elif kind == "swapped":
            pair.reverse()
        elif kind == "panel":
            data["rows"][1][3][2] = 14
        elif kind == "different_repeat" and raw["request"]["repeat"]:
            for side in pair:
                side["data"]["rows"][1][3][2] = 23
        elif kind == "misbound":
            pair[0]["request"]["producer"] = digest("not-registered")
            pair[0]["request_id"] = key("native", pair[0]["request"])
        elif kind == "code":
            data["status"] = 0
        return pair

    def actor(*args):
        return verify(*args)

    actor.native = changed
    result, _, _, _ = start(v, actor=actor)
    assert result["status"] == "quarantine"


@pytest.mark.parametrize(
    "problem_kind",
    [
        "nop999",
        "bool",
        "replay",
        "missing",
        "import",
        "drift",
        "native",
        "wrong",
        "startup",
        "hidden",
    ],
)
def test_controls_refuse(v, problem_kind):
    assert callable(getattr(v, "controls", None))

    def change(raw):
        label = raw["request"]["label"]
        if problem_kind == "nop999" and label == "nop":
            raw["panels"][0][2][0][2] = frame(999)
        if problem_kind == "bool" and label == "alternate":
            raw["panels"][0][2][0][2] = frame(True)
        if problem_kind == "replay":
            raw["nonce"] = "0" * 32
        if problem_kind == "missing":
            raw["panels"].pop()
        if problem_kind == "import":
            raw["startup"][-1] = "error"
        if problem_kind == "drift" and label == "boundary" and raw["request"]["repeat"] == 1:
            raw["panels"][1][2][0][2] = frame(8)
        if problem_kind == "native":
            raw["native"][1][1][0][1] = "fail"
        if problem_kind == "wrong" and label == "error":
            raw["panels"][1][2][0][2] = frame(1)
        if problem_kind == "startup":
            del raw["startup"]
        if problem_kind == "hidden" and label == "overfit":
            raw["panels"][2][2][-1][2] = frame(0)

    result, run, _, _ = start(v, change)
    assert result["status"] in {"quarantine", "reject", "hold"}
    if problem_kind in {"nop999", "drift", "replay"}:
        assert result["status"] == "quarantine"
    if problem_kind in {"bool", "replay", "missing", "import", "native", "startup"}:
        assert len(run.requests) <= 4


def test_controls_no_unsigned_or_nonindependent_approval(v):
    assert callable(getattr(v, "controls", None))
    with pytest.raises(LookupError):
        start(v, actor=None)
    with pytest.raises(ValueError):
        start(v, actor=lambda *_: "same-actor")
    setup = problem()
    setup[0]["peer"]["expected"][setup[0]["peer"]["public"][0]] = frame(True)
    result, run, _, _ = start(v, setup=setup)
    assert result["status"] == "quarantine" and not run.requests


def test_controls_no_duplicate_or_early_disclosure(v):
    assert callable(getattr(v, "controls", None))
    lock, ordinary, sealed, opened = problem()
    opened[1]["files"] = ordinary[1]["files"]
    result, run, _, _ = start(v, setup=(lock, ordinary, seal(lock, opened), opened))
    assert result["status"] == "quarantine" and not run.requests
    assert v.register([result], verify=verify)["assignments"] == []
    sealed["early"] = opened
    result, run, _, _ = start(v, setup=(lock, ordinary, sealed, opened))
    assert not run.requests and result["status"] == "quarantine"


def play(v, *, change=None, substitute=False):
    ordinary, run, opened, seen = start(v)
    register = v.register([ordinary], verify=verify)
    if substitute:
        opened[0]["files"] = files(405)
    run.change = change
    result = v.pair(ordinary, register, lambda task: opened, verify=verify, run=run, seen=seen)
    return register, result, run


def test_pair(v):
    assert callable(getattr(v, "pair", None))
    register, result, run = play(v)
    assert result["status"] == "rejected" and len(result["grades"]) == 4
    assert [req["label"] for req in run.requests[-4:]] == [
        "unseen",
        "unseen",
        "unseen_alternate",
        "unseen_alternate",
    ]
    summary = v.challenges(register, [result], verify=verify, exposed=[])
    assert summary["assigned"] == summary["resolved"] == summary["rejected"] == 1
    assert not summary["raw_gate"] and not summary["count_floor"]
    result["grades"][1]["panels"][0][2][0][2] = frame(True)
    with pytest.raises(ValueError):
        v.challenges(register, [result], verify=verify, exposed=[])


def altered_native(change):
    """Both native panels on both repeats agree on the same change."""

    def actor(*args):
        return verify(*args)

    def resolve(raw):
        receipts = native(raw)
        for receipt in receipts:
            change(raw["request"], receipt["data"])
        return receipts

    actor.ancestry = frozen_sources
    actor.native = resolve
    return actor


@pytest.mark.parametrize("label", ["unseen", "unseen_alternate"])
@pytest.mark.parametrize("field", ["line", "path", "imports", "diagnostic"])
def test_pair_replays_native_inventory(v, label, field):
    lock, variants, _, opened = problem()
    lock["production"].append("n.py")
    for row in variants + opened:
        row["files"]["n.py"] = "unchanged = 1"
    ordinary, run, opened, seen = start(v, setup=(lock, variants, seal(lock, opened), opened))
    registry = v.register([ordinary], verify=verify)

    def alternate_failure(raw):
        if raw["request"]["label"] == "unseen_alternate":
            raw["panels"][0][2][0][2] = frame(0)
            for _, labels in raw["native"]:
                labels[0][1] = "fail"

    if label == "unseen_alternate" and field != "imports":
        run.change = alternate_failure

    def change(request, data):
        if request["label"] != label:
            return
        reason = data["rows"][1][3]
        if field == "line":
            reason[2] += 1
        elif field == "path":
            reason[1] = "tests/other.py"
        elif field == "imports":
            data["imports"].remove("n.py")
        else:
            reason[3] = "different observed value"

    actor = altered_native(change)
    result = v.pair(ordinary, registry, lambda _: opened, verify=actor, run=run, seen=seen)
    summary = v.challenges(registry, [result], verify=actor, exposed=[])
    if field == "diagnostic":
        assert summary["resolved"] == 1
        assert result["status"] == ("rejected" if label == "unseen" else "false_rejection")
    else:
        assert result["status"] == "unknown"
        assert summary["assigned"] == 1
        assert summary["resolved"] == summary["rejected"] == summary["false_rejections"] == 0


def test_controls_public_auth_scope(v):
    import json

    events = {}

    def actor(role, purpose, payload):
        events[role, purpose] = json.loads(payload)
        return verify(role, purpose, payload)

    actor.native = native
    ordinary, _, _, _ = start(v, actor=actor)
    approval = events["generator", "candidate"]
    assert approval == [
        ordinary["task"],
        ordinary["lock"]["source"],
        "B",
        {"m.py": files(2)["m.py"]},
    ]
    assert "tests/t.py" not in str(events["alternative", "repair"])


def test_challenges_refuse_fabricated_or_reused_ordinary(v):
    ordinary, _, _, _ = start(v)
    ordinary["grades"][0]["panels"][0][2][0][2] = frame(False)
    with pytest.raises(ValueError):
        v.register([ordinary], verify=verify)


def test_controls_scope_replayed_approvals(v):
    result, _, _, _ = start(v)

    def actor(*args):
        pytest.fail("expected per-task approval")

    def scoped(task):
        assert task == result["task"]
        return verify

    actor.for_task = scoped
    assert v._ordinary(result, actor, set()) == "fixture-grader"


def test_sweeps_strict_control_link(v, tmp_path):
    args, bundles, run, seen = training(v, tmp_path)
    row = args[0][0]
    row["failures"] = [[frame(1), frame("invented failure")]]
    plan = v.register_sweep(*args, verify=verify)
    before = len(run.requests)
    with pytest.raises(ValueError):
        v.sweep(plan, *args, verify=verify, bundles=bundles, run=run, seen=seen)
    assert len(run.requests) == before


def test_lookup_requires_declared_exceptions(v):
    row = record("invalid")
    row["failures"] = [[frame(0), ["exception", "unknown.NotDeclared"]]]
    with pytest.raises(ValueError):
        v.project(row)


def test_sweeps_selected_rejects_one_pass(v):
    results = [
        [digest("task"), rule, "pass" if rule == "nearest" else "fail"]
        for rule in ("longest", "first", "last", "shortest", "nearest", "noop")
    ]
    for comparison in (True, False):
        summary = v.sweep_counts([digest("task")], results, selected=True, comparison=comparison)
        assert not summary["gate"] and len(summary["solved"]) == 1


def _cohort_fixture(v):
    """Synthetic lane records for assignment only. None are repository executions."""
    from experiments.full_application_rl.v13.partition import cells

    slots = [f"org/repo{i}" for i in range(10)]
    names = [
        "arithmetic",
        "argument",
        "boundaries",
        "error",
        "grouping",
        "iteration",
        "lifecycle",
        "mapping",
        "ordering",
        "sentinel",
    ]
    rows = []
    bundles = {}
    ratings_by_task = {}
    physical = itertools.count(1)
    seen = set()

    def mask_witness(raw):
        if raw["request"]["label"].startswith("mask"):
            raw["panels"][1][2][0][2] = frame(0)

    for family, origin, count in cells(slots):
        role = "train" if family in slots[:5] else "dev" if family in slots[5:8] else "sealed"
        for _ in range(count):
            i = len(rows)
            row = record(f"sample{i}", family=family, role=role, origin=origin)
            task = row["task"]
            lock, variants, _, opened = problem()
            lock.update(task=task, origin=origin, role=role)
            lock["ticket"] = expected_ticket(lock)
            if origin == "D":
                lock["production"].append("n.py")
            for n, variant_row in enumerate([*variants, *opened]):
                number = 2 if n == 3 else n
                for path in lock["production"]:
                    code = f"def run{i}(x): return x.v{number}item{i}{path[0]}tag{number}\n"
                    variant_row["files"][path] = code
            if origin == "D":
                subset = []
                for mask, path in enumerate(lock["production"], 1):
                    unit = variant("mask" + str(mask), 0, variants[2]["witness"])
                    unit["files"] = variants[2]["files"] | {path: variants[0]["files"][path]}
                    subset.append(unit)
                variants[-1:-1] = subset
            run = Runner(lock, mask_witness)
            run.physical = physical
            result = v.controls(
                lock, variants, seal(lock, opened), verify=verify, run=run, seen=seen
            )
            assert result["status"] == "ordinary" and not result["qualified"]
            public = lock["production"]
            row.update(
                starter={p: variants[2]["files"][p] for p in public},
                repair={p: variants[0]["files"][p] for p in public},
                ticket_id=lock["ticket"],
                bundle=key("bundle", result),
                behavior=result["behavior"],
                failures=[
                    [x, frame(0)]
                    for x in sorted(lock["spec"]["pool"], key=lambda x: key("input", x))
                    if key("input", x) in run.wrong
                ],
            )
            rows.append(row)
            bundles[task] = result
            rating = ratings(task, family, i, names if i == 0 else [])
            for rater in ("first", "second"):
                rating[rater].update(
                    stateful=digest(task + "state"),
                    feature=digest(task + "feature") if origin == "H" else None,
                )
            ratings_by_task[task] = rating
    rows.sort(key=lambda r: r["task"])
    cohort = dict(
        slots=slots,
        ranks={slots[8]: 1, slots[9]: 2, slots[5]: 3},
        prior=[],
        ratings=[ratings_by_task[r["task"]] for r in rows],
        prompts={r["task"]: "clear" for r in rows},
        detector=detector_rows(),
    )
    return rows, cohort, bundles.__getitem__, run, seen


def test_sweeps_selected_full_fixture(v, tmp_path):
    rows, cohort, bundles, run, seen = _cohort_fixture(v)
    args = (rows, ancestry(rows), [digest("open"), digest("evaluation")], tmp_path)
    plan = v.register_sweep(*args, verify=verify)
    original = v.sweep(plan, *args, verify=verify, bundles=bundles, run=run, seen=seen)
    assert original["gate"] and not original["solved"]
    selection = original, cohort
    second = v.register_sweep(*args, selection=selection, verify=verify, bundles=bundles)
    assert second["selection"]["status"] == "ACCEPT"
    assert second["selection"]["counts"] == dict(
        H=45,
        B=45,
        D=60,
        stateful=150,
        feature=45,
        mechanisms=150,
        effective_numerator=22500,
        effective_denominator=150,
        novel=30,
        capabilities=10,
    )
    assert len(second["jobs"]) == 1440
    assert second["graph"] == plan["graph"] and second["index_root"] != plan["index_root"]
    final = v.sweep(
        second, *args, verify=verify, bundles=bundles, run=run, seen=seen, selection=selection
    )
    assert final["primary"]["queries"] == 150 and final["comparison"]["queries"] == 90
    assert final["gate"] and len(final["grades"]) == 480
    assert not ({r["nonce"] for r in original["grades"]} & {r["nonce"] for r in final["grades"]})
    targets = {j["id"] for j in second["jobs"] if j["rule"] == "noop"}

    def change(request, data):
        if request["purpose"] in targets:
            if len(data["imports"]) > 1:
                data["imports"].remove("n.py")
            else:
                data["rows"][1][3][2] += 1

    drift = v.sweep(
        second,
        *args,
        verify=altered_native(change),
        bundles=bundles,
        run=v.replay(final),
        seen=set(),
        selection=selection,
    )
    assert not drift["gate"]
    for mode in ("primary", "comparison"):
        assert drift[mode]["unresolved"] == sorted(second["queries"][mode])


def test_pair_order_before_open(v):
    registry = []
    seen = set()
    for i in range(2):
        lock, variants, _, opened = problem()
        lock["task"] = digest(str(i))
        lock["ticket"] = expected_ticket(lock)
        for row in opened:
            row["files"] = files(100 * i + int(row["label"] == "unseen") + 50)
        run = Runner(lock)
        run.physical = itertools.count(i * 10000 + 1)
        registry.append(
            v.controls(lock, variants, seal(lock, opened), verify=verify, run=run, seen=seen)
        )
    registered = v.register(registry, verify=verify)
    with pytest.raises(ValueError):
        v.pair(
            registry[1],
            registered,
            lambda _: pytest.fail("out of order"),
            verify=verify,
            run=run,
            seen=seen,
        )


def test_controls_missing_receipt_intent(v):
    lock, variants, sealed, _ = problem()
    result = v.controls(lock, variants, sealed, verify=verify, run=lambda *_: None, seen=set())
    assert result["status"] == "hold"
    assert result["grades"][0]["request"]["label"] == "reference"
    assert result["grades"][0]["missing"] == "receipt"


def test_detector_rejects_relabelled_copies(v, tmp_path):
    rows = detector_rows()
    for dst, source in zip(rows[-1][1:], rows[-2][1:], strict=True):
        dst["starter"], dst["repair"] = source["starter"], source["repair"]
    with pytest.raises(ValueError):
        v.detector(rows, tmp_path, verify=verify)


def test_lookup_graph_requires_unique_role_and_signatures(v, tmp_path):
    row = record("known")

    def shared(*args):
        return "same-actor"

    shared.ancestry = frozen_sources
    with pytest.raises(ValueError):
        v.graph(
            [row],
            ancestry([row]),
            [digest("a"), digest("b")],
            tmp_path,
            verify=shared,
        )


def record(name, *, family=None, role="train", source=None, repair=None, origin="H"):
    family = family or "org/" + name
    return dict(
        task=digest("task" + name),
        family=family,
        role=role,
        origin=origin,
        prior=False,
        disposition="eligible",
        starter={"m.py": source or "def f(x):\n    return x+1\n"},
        repair={"m.py": repair or "def f(x):\n    return x+2\n"},
        ticket="Fault " + name,
        ticket_id=digest("ticket" + name),
        behavior=digest("behavior" + name),
        issue=digest("issue" + name) if origin == "H" else None,
        healthy_tree=digest("tree" + name)[:40],
        parents=[],
        fingerprints=[],
        failures=[[frame(0), frame(False)]],
        bundle=digest("bundle" + name),
        revision=digest("revision" + family)[:40],
    )


def ancestry(rows):
    return {r["family"]: [r["revision"]] for r in rows}


def build(v, path, rows, revisions=None, actor=verify):
    roots = [digest("open"), digest("evaluation")]
    return v.graph(
        sorted(rows, key=lambda r: r["task"]),
        ancestry(rows) if revisions is None else revisions,
        roots,
        path,
        verify=actor,
    )


@pytest.mark.parametrize("lane", ["graph", "detector"])
@pytest.mark.parametrize(
    "bad",
    [
        "ticket",
        "escaped",
        "unicode",
        "hunk",
        "unicode_hunk",
        "total",
        "total_escaped",
        "extra",
        "failure",
        "parents",
        "fingerprints",
        "path",
        "source",
        "origin",
        "ancestry",
    ],
)
def test_lookup_r12_no_dispatch(v, tmp_path, monkeypatch, lane, bad):
    def forbidden(*args, **kwargs):
        pytest.fail("actor, projection or worker reached before ingress refusal")

    monkeypatch.setattr(v, "_actor", forbidden)
    monkeypatch.setattr(v, "_bounded", forbidden)
    monkeypatch.setattr(v, "_scope", forbidden)
    pairs = detector_rows()
    rows = [r for _, a, b in pairs for r in (a, b)]
    row = rows[-1]
    if bad == "total":
        for r in rows:
            r["ticket"] = "t" * 21_000
    elif bad == "total_escaped":
        for r in rows:
            r["ticket"] = "🥶" * 1750
    elif bad == "hunk" or bad == "unicode_hunk":
        left, right = ("a" * 22_000, "b" * 22_000) if bad == "hunk" else ("é" * 4000, "è" * 4000)
        row["starter"]["m.py"] = f"def f(): return '{left}'"
        row["repair"]["m.py"] = f"def f(): return '{right}'"
    elif bad == "failure":
        row["failures"] = [[["bool", 1], frame("wrong")]]
    elif bad == "path":
        row["starter"]["../x.py"] = row["repair"]["../x.py"] = "x = 1"
    elif bad == "source":
        row["repair"]["m.py"] = None
    elif bad == "parents" or bad == "fingerprints":
        row[bad] = [digest(str(n)) for n in range(1000)]
    elif bad == "ancestry":
        row["revision"] = "f" * 41
    elif bad == "origin":
        row["origin"] = "X"
    elif bad == "extra":
        row["undocumented"] = []
    else:
        row["ticket"] = {"ticket": "t" * 65536, "escaped": '"' * 33000, "unicode": "🎈" * 5500}[bad]
    with pytest.raises(ValueError):
        if lane == "graph":
            build(v, tmp_path, rows)
        else:
            v.detector(pairs, tmp_path, verify=verify)


def test_lookup_r12_exact_edge(v, tmp_path, monkeypatch):
    row = record("edge", source="v = 1\n", repair="v = 2\n")
    raw = replace(v.project(row), revisions=(digest("placeholder"),))
    size = len(json.dumps(asdict(raw), sort_keys=True, separators=(",", ":")))
    row["ticket"] += "x" * (65536 - size)
    events = []

    def actor(role, purpose, payload):
        events.append((role, purpose, json.loads(payload)))
        return verify(role, purpose, payload)

    actor.ancestry = frozen_sources
    result = build(v, tmp_path, [row], actor=actor)
    assert result["counts"]["total"] == 65536
    assert [(r, p) for r, p, _ in events] == [
        ("evaluation", "inventory"),
        ("training", "projection"),
        ("evaluation", "graph"),
    ]
    assert events[0][2][-1] == [key("row", row)]
    assert result["mapping"][0][1] == key("projection", events[1][2])
    assert result == events[2][2]

    def forbidden(*args, **kwargs):
        pytest.fail("oversized mandatory bytes reached costly work")

    monkeypatch.setattr(v, "_actor", forbidden)
    monkeypatch.setattr(v, "_bounded", forbidden)
    row["ticket"] += "x"
    with pytest.raises(ValueError, match="graph budget: row"):
        build(v, tmp_path, [row])


def test_lookup_r12_affected_only(v, tmp_path, monkeypatch):
    small = record("large")
    expected = v.project(small)
    lib = "unused = '" + "x" * 110_000 + "'\n"
    for field in ("starter", "repair"):
        small[field]["other.py"] = lib
        small[field]["m.py"] = lib + small[field]["m.py"]

    def forbidden(*args, **kwargs):
        pytest.fail("host cannot parse graph source")

    monkeypatch.setattr(v, "_scope", forbidden)
    assert v.project(small).repairs == expected.repairs
    assert build(v, tmp_path, [small])["counts"]["total"] < 2048
    pairs = detector_rows()
    for field in ("starter", "repair"):
        pairs[0][1][field]["other.py"] = lib
    assert v.detector(pairs, tmp_path, verify=verify)["detected"] == 100


def test_lookup_r12_aggregate_edge(v):
    row = record("aggregate", source="v = 1\n", repair="v = 2\n")
    item = replace(v.project(row), revisions=(digest("lineage"),))
    size = len(json.dumps(asdict(item), sort_keys=True, separators=(",", ":")))
    row["ticket"] += "a" * (65536 - size)
    rows = [row | dict(task=digest(str(i))) for i in range(128)]
    v._admit(rows)
    with pytest.raises(ValueError, match="graph budget: total"):
        v._admit(rows + [record("extra")])


def test_lookup_r12_scope_overflow(v, tmp_path):
    # Tiny changed line but the enclosing function, unlike an unrelated file, is mandatory.
    code = "def f():\n    text = '" + "x" * 25000 + "'\n    return 1\n"
    row = record("enclosed", source=code, repair=code.replace("return 1", "return 2"))
    with pytest.raises(ValueError, match="graph budget: row"):
        build(v, tmp_path, [row])


def test_lookup_r12_transport_before_allocation(v, monkeypatch):
    payload = ["project", [{"raw": ['"🚂\\' * 5000] * 3, "keep": False}]]
    wire = encode(payload)
    monkeypatch.setattr(v, "_WIRE", len(wire))
    assert v._packet(payload) == wire
    monkeypatch.setattr(v, "_WIRE", len(wire) - 1)
    original = v.encode

    def bounded(value):
        if value is payload:
            pytest.fail("assembled the full transport before charging it")
        return original(value)

    monkeypatch.setattr(v, "encode", bounded)
    with pytest.raises(LookupError):
        v._packet(payload)


@pytest.mark.parametrize("lane", ["graph", "detector"])
def test_lookup_r12_transport_before_hunks(v, tmp_path, monkeypatch, lane):
    pairs = detector_rows()
    rows = [r for _, a, b in pairs for r in (a, b)]
    shared = "# " + "🚂" * 2000
    for row in rows:
        row["starter"]["other.py"] = row["repair"]["other.py"] = shared
    monkeypatch.setattr(v, "_WIRE", 2 << 20)

    def forbidden(*args):
        pytest.fail("raw transport exceeds worker capacity before file comparison")

    monkeypatch.setattr(v, "_hunks", forbidden)
    monkeypatch.setattr(v, "_actor", forbidden)
    with pytest.raises(LookupError):
        if lane == "graph":
            build(v, tmp_path, rows)
        else:
            v.detector(pairs, tmp_path, verify=verify)


@pytest.mark.parametrize("failure", ["crash", "timeout", "eof", "hold"])
def test_lookup_r12_pipe_cleanup(v, tmp_path, monkeypatch, failure):
    state = []

    class Pipe:
        def close(self):
            state.append("closed")

        def poll(self, seconds):
            assert 0 < seconds <= 180
            return failure != "timeout"

        def send_bytes(self, blob):
            assert json.loads(blob)[0] == "graph"

        def recv_bytes(self, maxlength):
            assert 0 < maxlength <= 512 << 20
            if failure == "eof":
                raise EOFError
            return encode(["hold" if failure == "hold" else "ok", []])

    child = Pipe()

    class Process:
        exitcode = 9 if failure == "crash" else 0

        def __init__(self, target, args):
            assert target is v._graph_child and args == (child,)

        def start(self):
            state.append("start")

        def join(self, *args):
            state.append("join")

        def is_alive(self):
            return failure in ("timeout", "eof")

        def kill(self):
            state.append("kill")

    class Context:
        @staticmethod
        def Pipe(duplex):
            assert duplex
            return Pipe(), child

    Context.Process = Process
    monkeypatch.setattr(v.multiprocessing, "get_context", lambda _: Context())
    with pytest.raises(TimeoutError if failure == "timeout" else LookupError):
        build(v, tmp_path, [record("pipe")])
    assert state.count("closed") == 2 and "join" in state
    assert ("kill" in state) == (failure in ("timeout", "eof"))


def test_lookup_r12_limit_before_read(v, monkeypatch):
    events = []

    class Child:
        def recv_bytes(self, maxlength):
            assert events == [512] and 0 < maxlength <= 512 << 20
            events.append("read")
            return encode(["unsupported", []])

        def send_bytes(self, message):
            events.append(json.loads(message)[0])

        def close(self):
            events.append("close")

    monkeypatch.setattr(v.benchmark, "_limit", events.append)
    v._graph_child(Child())
    assert events == [512, "read", "refuse", "close"]

    def unavailable(memory):
        assert memory == 512
        raise OSError("missing process limit")

    events.clear()
    monkeypatch.setattr(v.benchmark, "_limit", unavailable)
    v._graph_child(Child())
    assert events == ["hold", "close"]


def test_lookup(v):
    assert callable(getattr(v, "project", None))
    before = "a = 1\n"
    change = "other = 124\n"
    for a, b in ((before, before + change), (before + change, before)):
        row = record("edit", source=a, repair=b)
        content = v.project(row)
        assert content.repairs == (
            (("" if a == before else change), ("" if b == before else change)),
        )
        assert content.sources == (() if a == before else (change,))
    start = "def café(x):\n    @wrap\n    def inner(x):\n        return x+1\n    return inner(x)\n"
    content = v.project(record("nest", source=start, repair=start.replace("+1", "+2")))
    assert content.sources == ("@wrap\ndef inner(x):\n    return x+1\n",)
    row = record(
        "shift", source="def f(x): return x<29", repair="def f(x): return x<30", origin="B"
    )
    other = row | dict(
        task=digest("other"),
        behavior=digest("other behavior"),
        starter={"m.py": "def f(x): return x<31"},
    )
    assert len(set(v.project(row).parents) & set(v.project(other).parents)) >= 2


def test_lookup_ancestry(v, tmp_path):
    assert callable(getattr(v, "graph", None))
    a = record("first")
    b = record("second", source="def g(x): return x.upper()", repair="def g(x): return x.lower()")
    e = record(
        "bridge",
        role="sealed",
        source="def rev(x): return x[:1]",
        repair="def rev(x): return x[-1:]",
    )
    rows = [a, b, e]
    reg = ancestry(rows)
    for bad in ({}, reg | {a["family"]: []}, reg | {b["family"]: [digest("bogus")[:40]]}):
        with pytest.raises(ValueError):
            build(v, tmp_path, rows, bad)
    original = build(v, tmp_path, [a, b])
    assert all(m[-1] for m in original["mapping"])
    reg[e["family"]] = sorted(r["revision"] for r in rows)

    def actor(*args):
        return verify(*args)

    actor.ancestry = lambda f: [
        snapshot(f, [a["revision"], b["revision"]] if f == e["family"] else [])
    ]
    bridged = build(v, tmp_path, rows, reg, actor)
    assert all(m[4] and not m[-1] for m in bridged["mapping"])
    assert len({m[2] for m in bridged["mapping"]}) == 1
    assert bridged["counts"]["ancestry"] == 5
    assert len(bridged["evidence"]["shared"]) == 2
    old = {m[0]: m[1] for m in original["mapping"]}
    assert all(old[m[0]] == m[1] for m in bridged["mapping"] if m[0] in old)
    with pytest.raises(ValueError):
        build(v, tmp_path, rows, ancestry(rows), actor)
    with pytest.raises(ValueError):
        build(v, tmp_path, [a, b | dict(family=a["family"], role="dev", revision=a["revision"])])


def test_lookup_transitive_prior_and_duplicate_roles(v, tmp_path):
    assert callable(getattr(v, "graph", None))
    a = record("first")
    copied = record("copy", source="def g(y): return y+42", repair="def g(y): return y+53")
    legacy = record(
        "prior",
        role="legacy",
        source="def ct(items): return items.count(1)",
        repair="def ct(items): return len(items)",
    )
    legacy.update(prior=True, parents=[copied["task"]])
    rows = [a, copied, legacy]
    answer = build(v, tmp_path, rows)
    assert all(m[4] and not m[-1] for m in answer["mapping"])
    assert len({m[3] for m in answer["mapping"]}) == 1
    with pytest.raises(ValueError):
        v.graph(rows * 1366, {}, [], tmp_path, verify=verify)


def test_lookup_signed_dag(v, tmp_path):
    row = record("deep")
    family = row["family"]
    parent = digest("real parent")[:40]
    source = snapshot(family, [parent])

    def actor(*args):
        return verify(*args)

    with pytest.raises(LookupError):
        build(v, tmp_path, [row], actor=actor)
    actor.ancestry = lambda _: [source]
    with pytest.raises(ValueError):
        build(v, tmp_path, [row], actor=actor)
    reg = {family: sorted(source.ancestry)}
    assert build(v, tmp_path, [row], reg, actor)["counts"]["ancestry"] == 2
    source.ancestry.pop(parent)
    with pytest.raises(ValueError):
        build(v, tmp_path, [row], reg, actor)
    actor.ancestry = lambda _: [snapshot("org/other")]
    with pytest.raises(ValueError):
        build(v, tmp_path, [row], reg, actor)


def test_sweeps_rebuild_ancestry(v, tmp_path):
    args, bundles, run, seen = training(v, tmp_path)
    plan = v.register_sweep(*args, verify=verify)

    def actor(*args):
        return verify(*args)

    actor.ancestry = lambda f: [snapshot(f, [digest("prior")[:40]])]
    actor.native = native
    with pytest.raises(ValueError):
        v.sweep(plan, *args, verify=actor, bundles=bundles, run=run, seen=seen)
    with pytest.raises(ValueError):
        v.register_sweep(*args, verify=actor, selection=({}, {}), bundles=bundles)


def test_lookup_reject_false_frame(v):
    assert callable(getattr(v, "project", None))
    with pytest.raises(ValueError):
        v.project(record("bad") | dict(failures=[[frame(0), ["int", True]]]))


def detector_rows():
    labels = [
        x for x in ("exact", "renamed", "reordered", "paraphrased", "nested") for _ in range(20)
    ]
    labels += ["distinct"] * 100
    rows = []
    for index, label in enumerate(labels):
        start = f"def left(x): return x + {index}\n"
        end = f"def left(x): return x + {index + 1}\n"
        a = record(f"left{index}", source=start, repair=end)
        if label == "renamed":
            start, end = (text.replace("left", "bar").replace("x", "y") for text in (start, end))
        if label == "nested":
            start, end = ("def wrap():\n    " + text for text in (start, end))
        if label == "reordered":
            a["starter"]["m.py"] += "def helper(): return 10\n"
            a["repair"]["m.py"] += "def helper(): return 10\n"
            start, end = ("def helper(): return 10\n" + text for text in (start, end))
        if label == "distinct":
            start, end = f"def word(s): return s[:{index}]", f"def word(s): return s[-{index}:]"
        b = record(f"right{index}", source=start, repair=end)
        if label == "paraphrased":
            a["ticket"] = f"Accept above the threshold {index}"
            b["ticket"] = f"Allow over the limit {index}"
        rows.append([label, a, b])
    return rows


def test_detector(v, tmp_path):
    assert callable(getattr(v, "detector", None))
    rows = detector_rows()
    result = v.detector(rows, tmp_path, verify=verify)
    assert result["detected"] == 100 and result["alerts"] == 0 and result["gate"]
    assert len(result["controls"]) == 200
    for row in rows[-11:]:
        row[-1]["parents"] = [row[1]["task"]]
    assert not v.detector(rows, tmp_path, verify=verify)["gate"]
    rows[-1][-1]["parents"] = []
    assert v.detector(rows, tmp_path, verify=verify)["gate"]
    with pytest.raises(ValueError):
        v.detector(rows[1:], tmp_path, verify=verify)


def test_baselines(v):
    assert callable(getattr(v, "baselines", None))
    row = record("issue", source="def check(y): return 'raven'", repair="def check(y): return y")
    assert v.baselines(row, "clear", verify=verify)["blind"]
    named = v.baselines(row | dict(ticket="Call check(y)"), "clear", verify=verify)
    assert named["names"]["hit1"] and not named["blind"]
    literal = v.baselines(row | dict(ticket="Unexpected raven"), "clear", verify=verify)
    assert literal["literals"]["hit1"] and not literal["blind"]
    assert not v.baselines(row, "hint", verify=verify)["blind"]
    marked = record(
        "foo",
        source="def tick(x):\n    if False: return x\n",
        repair="def tick(x):\n    if x>0: return x\n",
    )
    assert v.baselines(marked, "clear", verify=verify)["guards"]


def ratings(task, family, n, names=()):
    rating = dict(
        canonical=[digest(str(n)), digest("operation"), digest("failure")],
        distinguish=digest(task + "witness"),
        trace=digest(task + "trace"),
        capabilities=[
            [name, digest(task + name), digest(task + "trace" + name), frame(0), frame(1)]
            for name in names
        ],
        stateful=None,
        feature=None,
    )
    return dict(task=task, family=family, first=rating, second=copy.deepcopy(rating))


def test_mechanisms(v):
    assert callable(getattr(v, "mechanisms", None))
    pair = ["first", "second"]
    labels = [
        "arithmetic",
        "argument",
        "boundaries",
        "error",
        "grouping",
        "iteration",
        "lifecycle",
        "mapping",
        "ordering",
        "sentinel",
    ]
    rows = [ratings(digest(str(i)), "first", i, labels if i == 0 else ()) for i in range(5)]
    tags = v.mechanisms(rows, [], pair, verify=verify)
    assert sum(x["new"] for x in tags.values()) == 5
    assert tags[rows[0]["task"]]["capabilities"] == labels
    prior = [r["mechanism"] for r in tags.values()]
    assert not any(r["new"] for r in v.mechanisms(rows, prior, pair, verify=verify).values())
    rows.append(ratings(digest("retired"), "third", 0))
    assert sum(x["new"] for x in v.mechanisms(rows, [], pair, verify=verify).values()) == 4
    rows[0]["second"]["canonical"][0] = digest("mismatch")
    with pytest.raises(ValueError):
        v.mechanisms(rows, [], pair, verify=verify)
    with pytest.raises(ValueError):
        v.mechanisms(rows[1:], [], pair, verify=lambda *_: "same")
    assert v.concentration([str(i) for i in range(19)]) == (361, 19, False)
    assert v.concentration([str(i) for i in range(20)]) == (400, 20, True)


def test_mechanisms_scope_signed_ratings_and_witnesses(v):
    rows = [ratings(digest(str(n)), "train", n) for n in (1, 2)]
    pair = ["first", "second"]
    events = []

    def actor(role, purpose, payload):
        assert (role, purpose, payload) == ("curator", "codebook", encode([[], pair]))
        return verify(role, purpose, payload)

    def scoped(task):
        def resolve(role, purpose, payload):
            events.append((task, role, purpose, payload))
            return verify(role, purpose, payload)

        return resolve

    actor.for_task = scoped
    tags = v.mechanisms(rows, [], pair, verify=actor)
    expected = []
    for row in rows:
        task = row["task"]
        rating = row["first"]
        scope = encode([task, row["family"], rating])
        proof = encode([task, tags[task]["mechanism"], rating])
        expected.extend(
            [
                (task, "rater1", "codebook", scope),
                (task, "rater2", "codebook", scope),
                (task, "runner", "witnesses", proof),
            ]
        )
    assert events == expected


def test_mechanisms_balancing(v):
    assert callable(getattr(v, "balance", None))
    from experiments.full_application_rl.v13.partition import Candidate, cells

    family = [f"org/repo{i}" for i in range(10)]
    names = [
        "arithmetic",
        "argument",
        "boundaries",
        "error",
        "grouping",
        "iteration",
        "lifecycle",
        "mapping",
        "ordering",
        "sentinel",
    ]

    def cohort(n):
        result = []
        for f, mode, count in cells(family):
            for _ in range(count):
                i = len(result)
                result.append(
                    Candidate(
                        digest(f"t{i}"),
                        f,
                        mode,
                        digest(f"c{i}"),
                        digest(f"m{i}"),
                        True,
                        mode == "H",
                        f in family[8:],
                        tuple(names[:n]),
                    )
                )
        return result

    with pytest.raises(ValueError):
        v.balance(cohort(10), family, family[:2])
    assert v.balance(cohort(9), family, family[8:]).status == "HOLD"
    result = v.balance(cohort(10), family, family[8:])
    assert result.status == "ACCEPT" and len(set(result.selected)) == 150


def training(v, path):
    rows = []
    bundles = {}
    seen = set()
    for i in range(2):
        lock, variants, sealed, opened = problem()
        name = f"t{i}"
        lock["task"] = sealed["task"] = digest("task" + name)
        sealed = seal(lock, opened)
        lock["ticket"] = expected_ticket(lock)
        run = Runner(lock)
        run.physical = itertools.count(1 + 10000 * i)
        ordinary = v.controls(lock, variants, sealed, verify=verify, run=run, seen=seen)
        row = record(
            name, family="org/both", source=files(2)["m.py"], repair=files(0)["m.py"], origin="B"
        )
        row.update(
            ticket_id=lock["ticket"],
            bundle=key("bundle", ordinary),
            behavior=ordinary["behavior"],
            failures=[
                [x, frame(0)]
                for x in sorted(lock["spec"]["pool"], key=lambda x: key("input", x))
                if key("input", x) in run.wrong
            ],
        )
        bundles[row["task"]] = ordinary
        rows.append(row)
    rows.sort(key=lambda r: r["task"])
    run.physical = itertools.count(100000)
    args = (rows, ancestry(rows), [digest("open"), digest("evaluation")], path)
    return args, bundles.__getitem__, run, seen


def test_sweeps(v, tmp_path):
    assert callable(getattr(v, "register_sweep", None))
    args, bundles, run, seen = training(v, tmp_path)
    plan = v.register_sweep(*args, verify=verify)
    assert len(plan["jobs"]) == 4 * 6
    assert all(not job["donors"] for job in plan["jobs"] if job["mode"] == "primary")
    assert all(len(job["donors"]) == 1 for job in plan["jobs"] if job["mode"] == "comparison")
    for keyname in ("queries", "index", "graph"):
        bad = plan | {keyname: []}
        with pytest.raises(ValueError):
            v.sweep(bad, *args, verify=verify, bundles=bundles, run=run, seen=seen)
    original = v.sweep(plan, *args, verify=verify, bundles=bundles, run=run, seen=seen)
    assert original["primary"]["solved"] == [] and original["gate"]
    assert original["comparison"]["solved"] == [row["task"] for row in args[0]]
    assert len(original["grades"]) == 28 and len(original["outcomes"]) == 24
    assert original["solved"] == original["comparison"]["solved"]
    with pytest.raises(ValueError):
        v.sweep(plan, *args, verify=verify, bundles=bundles, run=run, seen=seen)
    replay = v.sweep(
        plan, *args, verify=verify, bundles=bundles, run=v.replay(original), seen=set()
    )
    assert replay == original
    incomplete = v.sweep(
        plan, *args, verify=verify, bundles=bundles, run=lambda *_: None, seen=set()
    )
    assert not incomplete["gate"] and incomplete["primary"]["unresolved"]


def test_sweeps_replay_native_inventory(v, tmp_path):
    args, bundles, run, seen = training(v, tmp_path)
    plan = v.register_sweep(*args, verify=verify)
    altered = {}
    for job in plan["jobs"]:
        if job["rule"] == "noop":
            altered[job["id"]] = job["mode"]

    def change(request, data):
        mode = altered.get(request["purpose"])
        if mode == "primary":
            data["rows"][1][3][2] += 1
        elif mode == "comparison":
            data["rows"][1][3][1] = "tests/elsewhere.py"

    actor = altered_native(change)
    result = v.sweep(plan, *args, verify=actor, bundles=bundles, run=run, seen=seen)
    assert not result["gate"]
    assert {dict(result["outcomes"])[job] for job in altered} == {"unknown"}
    for mode in ("primary", "comparison"):
        assert result[mode]["unresolved"] == sorted(plan["queries"][mode])
    assert result == v.sweep(
        plan, *args, verify=actor, bundles=bundles, run=v.replay(result), seen=set()
    )


def test_sweeps_bridge(v, tmp_path):
    assert callable(getattr(v, "register_sweep", None))
    args, bundles, run, seen = training(v, tmp_path)
    local = v.register_sweep(*args, verify=verify)
    extra = record(
        "private",
        role="sealed",
        source="def g(x): return sorted(x)",
        repair="def g(x): return list(x)",
    )
    extra["parents"] = [row["task"] for row in args[0]]
    rows = sorted([extra, *args[0]], key=lambda row: row["task"])
    global_args = (rows, ancestry(rows), args[2], tmp_path)
    plan = v.register_sweep(*global_args, verify=verify)
    assert plan["index"] == [] and len(plan["queries"]["comparison"]) == 2
    assert len(plan["jobs"]) == 30
    assert not any(job["donors"] for job in plan["jobs"])
    with pytest.raises(ValueError):
        v.sweep(local, *global_args, verify=verify, bundles=bundles, run=run, seen=seen)


def test_sweeps_rates_and_selected(v):
    assert callable(getattr(v, "sweep_counts", None))
    candidates = [digest(str(i)) for i in range(20)]

    def rate(n):
        return v.sweep_counts(
            candidates,
            [
                [task, rule, "pass" if i < n else "fail"]
                for i, task in enumerate(candidates)
                for rule in ("longest", "first", "last", "shortest", "nearest", "noop")
            ],
        )

    assert rate(1)["gate"] and not rate(2)["gate"]
    with pytest.raises(ValueError):
        v.sweep_counts(candidates, [[candidates[0], "nearest", "pass"]])
    registered = []
    mapping = []
    for i in range(152):
        row = record(f"row{i}", role="train" if i < 90 else "dev")
        registered.append(row)
        mapping.append(
            [
                row["task"],
                digest(f"p{i}"),
                digest(f"l{i}"),
                digest(f"c{i}"),
                [],
                row["role"],
                i < 90,
            ]
        )
    selected = [r["task"] for r in registered[:150]]
    shape = dict(graph=digest("fixture"), mapping=mapping)
    plan = v.queries(registered, shape, selected)
    assert set(plan["primary"]) == set(selected)
    assert len(plan["comparison"]) == 90 and set(plan["comparison"]) <= set(selected)
    with pytest.raises(ValueError):
        v.queries(registered, shape, selected[:-1])
    with pytest.raises(ValueError):
        v.queries(registered, shape, [r["task"] for r in registered[-150:]])


def test_baselines_module_abstention(v, tmp_path):
    assert callable(getattr(v, "register_sweep", None))
    item = record("module", source="x = 1\n", repair="x = 1\ny = 2\n")
    rows = [item]
    plan = v.register_sweep(
        rows, ancestry(rows), [digest("1"), digest("2")], tmp_path, verify=verify
    )
    assert plan["unsupported"] == [item["task"]]
    assert len(plan["jobs"]) == 12


def test_sweeps_no_reselection(v, tmp_path):
    assert callable(getattr(v, "assignment", None))
    args, bundles, run, seen = training(v, tmp_path)
    plan = v.register_sweep(*args, verify=verify)
    result = v.sweep(plan, *args, verify=verify, bundles=bundles, run=run, seen=seen)
    slots = ["org/both"] + [f"org/repo{i}" for i in range(9)]
    cohort = dict(
        slots=slots,
        ranks={slots[8]: 1, slots[9]: 2, slots[5]: 3},
        prior=[],
        ratings=[ratings(r["task"], r["family"], i) for i, r in enumerate(args[0])],
        prompts={r["task"]: "clear" for r in args[0]},
        detector=detector_rows(),
    )
    for ranks in (
        {slots[0]: 1, slots[1]: 2, slots[5]: 3},
        {slots[8]: 1, slots[9]: 2, slots[1]: 3},
        {slots[9]: 1, slots[8]: 2, slots[5]: 3},
    ):
        with pytest.raises(ValueError):
            v.assignment(*args, result, cohort | dict(ranks=ranks), verify=verify, bundles=bundles)
    selection = v.assignment(*args, result, cohort, verify=verify, bundles=bundles)
    assert selection["status"] == "HOLD" and not selection["selected"]
    assert selection["eligible"] == []
    next_plan = v.register_sweep(*args, verify=verify, bundles=bundles, selection=(result, cohort))
    assert next_plan["purpose"] == "selected" and next_plan["jobs"] == []
    result["solved"] = []
    with pytest.raises(ValueError):
        v.assignment(*args, result, cohort, verify=verify, bundles=bundles)


def expected_behavior(lock):
    spec = lock["spec"]
    inputs = {key("input", x): x for x in spec["pool"]}
    return [
        lock["source"],
        spec["requirements"],
        [inputs[t] for t in spec["public"]],
        [spec["expected"][t] for t in spec["public"]],
        spec["declared"],
        spec["domain"],
        spec["invariant"],
        [inputs[t] for t in spec["preserve"]],
    ]


def expected_ticket(lock):
    behavior = expected_behavior(lock)
    spec = lock["spec"]
    return key(
        "ticket",
        [
            key("behavior", behavior),
            lock["task"],
            spec["public"][0],
            key("failure", frame(0)),
            key("preservation", [[x, frame(1)] for x in behavior[-1]]),
            key("clean", frame(1)),
            key("expectation", frame(1)),
        ],
    )


def test_controls_behavior_ticket_and_nonces(v):
    setup = problem()
    lock = setup[0]
    events = []

    def actor(role, purpose, payload):
        events.append((role, purpose, payload))
        return verify(role, purpose, payload)

    actor.native = native
    ordinary, run, _, seen = start(v, setup=setup, actor=actor)
    assert events[0] == ("curator", "behavior", encode(expected_behavior(lock)))
    assert ordinary["behavior"] == key("behavior", expected_behavior(lock))
    assert ordinary["lock"]["ticket"] == expected_ticket(lock)
    assert all(req["nonce"] in seen for req in run.requests)
    lock["ticket"] = digest("changed")
    assert start(v, setup=setup)[0]["status"] == "quarantine"


def test_controls_reject_runner_grading_own_proposal(v):
    def actor(role, purpose, payload):
        return "fixture-runner" if role == "generator" else verify(role, purpose, payload)

    actor.native = native
    result, _, _, _ = start(v, actor=actor)
    assert result["status"] == "quarantine"


def test_pair_open_once_and_reject_declared_case_ambiguity(v):
    ordinary, run, opened, seen = start(v)
    registry = v.register([ordinary], verify=verify)
    v.pair(ordinary, registry, lambda _: opened, verify=verify, run=run, seen=seen)
    with pytest.raises(ValueError):
        v.pair(
            ordinary,
            registry,
            lambda _: pytest.fail("second open"),
            verify=verify,
            run=run,
            seen=seen,
        )
    setup = problem()
    lock, variants, _, opened = setup
    opened[0]["witness"] = variants[2]["witness"]
    sealed = seal(lock, opened)
    ordinary, run, _, seen = start(v, setup=(lock, variants, sealed, opened))
    register = v.register([ordinary], verify=verify)
    result = v.pair(ordinary, register, lambda _: opened, verify=verify, run=run, seen=seen)
    assert result["status"] == "unknown" and len(run.requests) == 18


def test_controls_dependency_subsets(v):
    lock, variants, _, opened = problem()
    lock.update(origin="D", production=["m.py", "n.py"])
    for index, row in enumerate([*variants, *opened]):
        row["files"]["n.py"] = f"def g(): return {index if index != 3 else 2}"
    masks = []
    for mask in (1, 2):
        row = variant("mask" + str(mask), 0, variants[2]["witness"])
        row["files"] = dict(variants[2]["files"])
        path = lock["production"][mask - 1]
        row["files"][path] = variants[0]["files"][path]
        masks.append(row)
    variants[-1:-1] = masks

    def change(raw):
        if raw["request"]["label"].startswith("mask"):
            raw["panels"][1][2][0][2] = frame(0)

    setup = (lock, variants, seal(lock, opened), opened)
    result, run, _, _ = start(v, change, setup=setup)
    assert result["status"] == "ordinary" and len(run.requests) == 22
    variants[-3], variants[-2] = variants[-2], variants[-3]
    variants[-3]["label"], variants[-2]["label"] = "mask1", "mask2"
    assert start(v, change, setup=setup)[0]["status"] == "quarantine"


@pytest.mark.parametrize("case", ["invalid", "unknown", "survivor", "false", "nonce", "late"])
def test_pair_invalid_or_failed_assignments(v, case):
    assert callable(getattr(v, "pair", None))

    def change(raw):
        if case == "invalid":
            raw["native"][1][1][0][1] = "error"
        if case == "unknown":
            raw["startup"][1] = "crashed"
        if case == "nonce":
            raw["startup"][0] = f"{1:032x}"
        if case == "survivor" and raw["request"]["label"] == "unseen":
            raw["panels"][2][2][0][2] = frame(1)
            for _, labels in raw["native"]:
                labels[0][1] = "pass"
        if case == "false" and raw["request"]["label"] == "unseen_alternate":
            raw["panels"][0][2][0][2] = frame(0)
            for _, labels in raw["native"]:
                labels[0][1] = "fail"

    register, result, run = play(v, change=change, substitute=case == "late")
    if case == "late":
        assert len(run.requests) == 18
    summary = v.challenges(register, [result], verify=verify, exposed=[])
    assert summary["assigned"] == 1 and summary["rejected"] == 0
    assert summary["resolved"] == int(case in ("survivor", "false"))
    assert summary["false_rejections"] == int(case == "false")
    assert summary["survivors"] == int(case == "survivor")
    assert summary["retired"] == [result["task"]]


def test_pair_no_opening_without_registration(v):
    assert callable(getattr(v, "pair", None))
    ordinary, run, _, seen = start(v)
    register = v.register([ordinary], verify=verify)
    register["assignments"][0]["ordinal"] = 0
    with pytest.raises(ValueError):
        v.pair(
            ordinary,
            register,
            lambda _: pytest.fail("early opening"),
            verify=verify,
            run=run,
            seen=seen,
        )


def test_challenges(v):
    assert callable(getattr(v, "challenge_counts", None))

    def count(n):
        return v.challenge_counts(
            [(digest(str(i)), "rejected" if i < n else "survivor") for i in range(150)]
        )

    assert not count(142)["raw_gate"]
    assert count(143)["raw_gate"] and not count(143)["count_floor"]
    assert count(150)["count_floor"]
    register, result, _ = play(v)
    missing = v.challenges(register, [], verify=verify, exposed=[])
    assert missing["assigned"] == 1 and missing["resolved"] == 0
    exposed = v.challenges(
        register, [result], verify=verify, exposed=[register["assignments"][0]["mutant"]]
    )
    assert exposed["resolved"] == 0 and exposed["rejected"] == 0
    result["ordinal"] -= 1
    with pytest.raises(ValueError):
        v.challenges(register, [result], verify=verify, exposed=[])
