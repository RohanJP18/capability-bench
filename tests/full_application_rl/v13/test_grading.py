"""P1 host comparator. All inputs are local, deterministic simulations."""

import json
from dataclasses import replace

import pytest

from experiments.full_application_rl.v13 import grading as g
from experiments.full_application_rl.v13 import verification as v
from experiments.full_application_rl.v13.records import canonical, content_id


def test_chunked_compatibility():
    table = g.chunked_comparison(preserve_errors=True)
    assert table == {
        "reference": [[[1], [2]], [], {"exception": "ValueError"}],
        "clamp": [[[1], [2]], [], []],
        "loop": [[[1], [2]], [], {"exception": "ValueError"}],
        "accepted": ["reference", "loop"],
    }
    assert g.chunked_comparison(preserve_errors=False) is None


def test_independent_panels():
    fixture = g.fixture_controls()
    assert fixture is not None
    lock, runs = fixture
    assert v.qualify(lock, runs) == "killed"
    assert len(runs) == 22
    assert lock.public == ("-2.345",)
    assert lock.qualification == ("-1.235", "2.00")
    assert lock.challenge == ("-3.445", "0.00")
    assert [x["value"] for x in lock.expected] == [-235, -124, 200, -345, 0]
    assert lock.expected == lock.expected_peer
    assert lock.expected[0] is not lock.expected_peer[0]
    assert len({p.authority for p in runs}) == len({p.startup for p in runs}) == 22
    assert v.qualify(replace(lock, expected_peer=lock.expected[::-1]), runs) == "hold"
    assert v.qualify(replace(lock, principals=lock.principals[:1] * 5), runs) == "hold"
    assert v.qualify(lock, runs[:14] + runs[16:]) == "hold"

    def alter(role, indices, repeats=(1, 2), **fields):
        changed = []
        for p in runs:
            if p.variant == lock.variants[role] and p.repeat in repeats:
                frames = [
                    {**lock.expected[i], "nonce": row["nonce"]} if i in indices else row
                    for i, row in enumerate(p.actual)
                ]
                p = replace(p, actual=tuple(frames), **fields)
            changed.append(p)
        return v.qualify(lock, tuple(changed))

    assert alter("unseen", range(5)) == "survivor"
    assert alter("boundary", range(5)) == "hold"  # equivalent wrong control
    assert alter("overfit", range(5)) == "hold"
    assert alter("mask1", range(5), repeats=(2,)) == "hold"
    assert alter("starter", [1]) == "hold"
    assert alter("starter", [3]) == "hold"
    assert alter("alternate", [], healthy=False) == "hold"
    assert alter("reference", [], native=((), ())) == "hold"


def test_qualification_from_empty_store():
    qualified = g.qualify_fixture()
    assert qualified is not None
    assert qualified.state == "qualified"
    assert qualified.identity == v.qualification_key(qualified.lock, qualified.controls)
    parents = tuple(run.startup for run in qualified.controls[:4])
    assert len(set(parents)) == 4
    assert all(run.parents == parents for run in qualified.controls[4:])

    def fault(role, **fields):
        seen = []

        def observe(lock, name, repeat, proofs, purpose):
            seen.append((name, repeat))
            run = g._observe(lock, name, repeat, proofs, purpose)
            return replace(run, **fields) if name == role and repeat == 2 else run

        result = g.qualify_fixture(observe=observe)
        assert result.identity is None
        return result.state, seen

    for role, fields in (("alternative", {"native": ((), ())}), ("reference", {"startup": ""})):
        state, calls = fault(role, **fields)
        assert state == "integrity"
        assert all(r in ("reference", "alternative") for r, _ in calls)
    assert fault("reference", healthy=False)[0] == "infrastructure"
    assert fault("boundary", actual=(), native=((), ()))[0] == "integrity"
    assert g.qualify_fixture(lock=replace(qualified.lock, seal=None)).identity is None
    assert g.qualify_fixture(lock=replace(qualified.lock, environment="stale")).identity is None
    assert g.compare(None, "unknown", (), "submitted")["terminal"] is None
    damaged = replace(qualified, controls=qualified.controls[:-1])
    assert g.compare(damaged, "unknown", (), "submitted")["status"] == "unqualified"


def _scores(result):
    return result["terminal"], result["workspace"]


def test_terminal_matrix():
    q = g.qualify_fixture()
    runs = g.policy_runs(q)
    tree = q.lock.variants["reference"]
    assert _scores(g.compare(q, tree, runs, "submitted")) == (1, 1)
    for terminal in ("no_submit", "exhausted"):
        draft = g.policy_runs(q, submitted=False)
        assert _scores(g.compare(q, tree, draft, terminal)) == (0, 1)
    for terminal in ("lost", "ambiguous_timeout", "unknown"):
        assert _scores(g.compare(q, tree, runs, terminal)) == (None, None)
    assert _scores(g.compare(None, tree, runs, "submitted")) == (None, None)
    assert _scores(g.compare(q, tree, q.controls[:2], "submitted")) == (None, None)
    assert _scores(g.compare(q, "stale", runs, "submitted")) == (None, None)
    assert _scores(g.compare(q, tree, runs[:1], "submitted")) == (None, None)
    first, second = runs
    frame = first.actual[0]
    for fields in [
        {"actual": first.actual + (frame,)},
        {"actual": ({**frame, "value": True}, *first.actual[1:])},
        {"actual": ({**frame, "nonce": "stale"}, *first.actual[1:])},
        {"actual": ({**frame, "value": 235}, *first.actual[1:])},
        {"actual": ({**frame, "kind": "str", "value": "x" * 65536}, *first.actual[1:])},
        {"actual": ({**frame, "reward": 1}, *first.actual[1:])},
        {"native": ((("test_whole", "skip"), ("test_fraction", "pass")),) * 2},
        {"authority": second.authority},
        {"startup": ""},
        {"scope": False},
        {"healthy": False},
        {"parents": ()},
        {"environment": "stale"},
        {"repeat": True},
    ]:
        bad = (replace(first, **fields), second)
        assert _scores(g.compare(q, tree, bad, "submitted")) == (None, None)
    bad_tree = content_id("tree", {"src/producer.py": "def broken("})
    failures = g.invalid_starts(q, bad_tree, "SyntaxError")
    result = g.compare(q, bad_tree, failures, "submitted")
    assert _scores(result) == (0, 0)
    assert result["status"] == "NOT_REACHED_PATCH_INVALID"
    assert _scores(g.compare(q, bad_tree, failures[:1], "submitted")) == (None, None)
    assert _scores(g.compare(q, bad_tree, failures[::-1], "submitted")) == (None, None)


def test_native_controller():
    q = g.qualify_fixture()
    tree = content_id("tree", {"src/billing.py": "independent formula"})
    runs = g.policy_runs(q, "alternative", tree=tree)
    ordinary = (("test_whole", "pass"), ("test_fraction", "pass"))
    assert runs[0].native == (ordinary, ordinary)
    assert _scores(g.compare(q, tree, runs, "submitted")) == (1, 1)
    wrong = (("test_whole", "pass"), ("test_fraction", "fail"))
    assert g.native_controller(lambda s: {"kind": "int", "value": 500}) == wrong
    assert g.native_controller(lambda s: {"kind": "int", "value": 0}) != ordinary
    for proxy in [(), ordinary[:1], wrong, (("test_whole", "skip"), ordinary[1])]:
        disputed = tuple(replace(p, native=(ordinary, proxy)) for p in runs)
        assert _scores(g.compare(q, tree, disputed, "submitted")) == (None, None)
    veto = tuple(replace(p, native=(wrong, wrong)) for p in runs)
    assert _scores(g.compare(q, tree, veto, "submitted")) == (None, None)
    regression = content_id("tree", {"src/billing.py": "fraction regression"})
    regressed = g.policy_runs(q, "native_regression", tree=regression)
    assert regressed[0].native == (wrong, wrong)
    result = g.compare(q, regression, regressed, "submitted")
    assert _scores(result) == (0, 0)
    assert result["regressions"] == ["test_fraction"]


def test_public_only_failure():
    q = g.qualify_fixture()
    tree = content_id("tree", {"src/billing.py": "fails public witness only"})
    runs = g.policy_runs(q, "public_only", tree=tree)
    for p in runs:
        assert p.actual[0]["value"] == 235
        assert [r["value"] for r in p.actual[1:]] == [-124, 200, -345, 0]
        assert p.native == (q.lock.inventory, q.lock.inventory)
    for terminal in ("submitted", "no_submit"):
        runs = g.policy_runs(q, "public_only", tree=tree, submitted=terminal == "submitted")
        result = g.compare(q, tree, runs, terminal)
        assert _scores(result) == (0, 0)
        assert result["mismatches"] == ["-2.345"]
        for i in (0, 1):
            missing = list(runs)
            missing[i] = replace(runs[i], actual=runs[i].actual[1:])
            assert _scores(g.compare(q, tree, tuple(missing), terminal)) == (None, None)
    good = g.policy_runs(q)
    assert _scores(g.compare(q, good[0].variant, good, "submitted")) == (1, 1)


def test_import_attribution():
    q = g.qualify_fixture()
    tree = content_id("tree", {"src/producer.py": "import fixture_not_shipped\n"})
    starts = g.invalid_starts(q, tree, "ModuleNotFoundError")
    result = g.compare(q, tree, starts, "submitted")
    assert _scores(result) == (0, 0)
    assert result["status"] == "NOT_REACHED_PATCH_INVALID"
    assert _scores(g.compare(None, tree, starts, "submitted")) == (None, None)
    for fields in [
        {"reference": ""},
        {"changed": False},
        {"changed": 1},
        {"unconditional": False},
        {"module": "already_installed"},
        {"missing_from_inventory": False},
        {"resolution_absent": False},
        {"site": ("src/producer.py", 2)},
        {"exception": "ImportError"},
    ]:
        damaged = (starts[0], replace(starts[1], **fields))
        assert _scores(g.compare(q, tree, damaged, "submitted")) == (None, None)
    other = content_id("tree", {"src/producer.py": 'print("ModuleNotFoundError")\n'})
    for error in ("SyntaxError", "ModuleNotFoundError"):
        spoof = g.invalid_starts(q, other, error)
        assert _scores(g.compare(q, other, spoof, "submitted")) == (None, None)
    assert _scores(g.compare(q, tree, ("ImportError",) * 2, "submitted")) == (None, None)
    runs = g.policy_runs(q)
    missing = tuple(replace(p, native=((), ())) for p in runs)
    assert _scores(g.compare(q, runs[0].variant, missing, "submitted")) == (None, None)
    unhealthy = tuple(replace(p, healthy=False) for p in runs)
    bad = g.compare(q, runs[0].variant, unhealthy, "submitted")
    assert _scores(bad) == (None, None)
    assert bad["status"] == "infrastructure"


def test_billing_grade():
    for mask, producer, consumer, public, private, score in (
        (0, "trunc(value)", "abs(value)", 234, 123, 0),
        (1, "value", "abs(value)", 235, 124, 0),
        (2, "trunc(value)", "value", -234, -123, 0),
        (3, "value", "value", -235, -124, 1),
    ):
        files = {
            "src/producer.py": f"def produce(value):\n    return {producer}\n",
            "src/consumer.py": f"def consume(value):\n    return cents({consumer})\n",
        }
        result = g.billing_grade(files, True)
        assert result
        assert _scores(result) == (score, score)
        assert result["tree"] == content_id("tree", files)
        assert result["mask"] == mask
        assert result["public_cents"] == public
        assert result["observed_cents"] == private
        assert result["preserved_cents"] == 200
        assert result["scope"] == "fixture"
        assert len(result["qualification"]) == 64
        assert len(result["runs"]) == 2
        assert len({r["authority"] for r in result["runs"]}) == 2
        for r in result["runs"]:
            assert r["variant"] == result["tree"]
            assert [f["value"] for f in r["actual"][:3]] == [public, private, 200]
            assert all(f["kind"] == "int" and type(f["value"]) is int for f in r["actual"])
        assert canonical(result) == canonical(g.billing_grade(files, True))
        assert _scores(g.billing_grade(files, False)) == (0, score)
    for bad in [
        {},
        {**files, "src/producer.py": "    return value"},
        {**files, "src/producer.py": files["src/producer.py"] + "raise RuntimeError()\n"},
        {**files, "tests/override.py": "pass"},
        {**files, "src/consumer.py": True},
        {**files, "src/consumer.py": files["src/consumer.py"] + " "},
    ]:
        assert _scores(g.billing_grade(bad, True)) == (None, None)
    assert _scores(g.billing_grade(files, 1)) == (None, None)


def test_fixture_check():
    proof = g.fixture_check()
    assert set(proof) == {
        "test_chunked_compatibility",
        "test_independent_panels",
        "test_qualification_from_empty_store",
        "test_terminal_matrix",
        "test_native_controller",
        "test_public_only_failure",
        "test_import_attribution",
        "test_billing_grade",
    }
    assert json.loads(canonical(proof)) == proof == g.fixture_check()
    for assertion in proof.values():
        assert assertion["observed"] == assertion["expected"]
    controls = proof["test_independent_panels"]
    assert controls["observed"] == {"false_accepts": 0, "false_rejects": 0, "executions": 22}
    assert len(controls["evidence"]["runs"]) == 22
    assert controls["evidence"]["scope"] == "fixture"
    assert proof["test_public_only_failure"]["observed"]["submitted"] == [0, 0]
    assert proof["test_import_attribution"]["observed"]["absent"] == [0, 0]
    assert proof["test_import_attribution"]["observed"]["environment"] == [None, None]
    assert proof["test_billing_grade"]["observed"][3] == [-235, -124, 200, 1, 1]


def test_integrity_binding():
    def substitute(lock, role, repeat, parents, purpose):
        p = g._observe(lock, role, repeat, parents, purpose)
        if role == "alternative" and repeat == 1:
            return replace(p, startup="unrelated")
        return p

    assert g.qualify_fixture(observe=substitute).identity is None
    q = g.qualify_fixture()
    correct = g.policy_runs(q)
    controls = (*q.controls[:-1], replace(q.controls[-1], startup="stale"))
    forged = replace(q, controls=controls, identity=v.qualification_key(q.lock, controls))
    assert _scores(g.compare(forged, correct[0].variant, correct, "submitted")) == (None, None)
    for tree in (g._IMPORT_TREE, g._SYNTAX_TREE):
        with pytest.raises(ValueError):
            g.policy_runs(q, tree=tree)
        altered = tuple(replace(p, variant=tree) for p in correct)
        assert _scores(g.compare(q, tree, altered, "submitted")) == (None, None)
    first, second = correct
    for fields in [
        {"native": (list(first.native[0]), list(first.native[1]))},
        {"actual": list(first.actual)},
        {"expected": list(first.expected)},
    ]:
        incomplete = tuple(replace(p, **fields) for p in (first, second))
        assert _scores(g.compare(q, first.variant, incomplete, "submitted")) == (None, None)
    failures = g.invalid_starts(q, g._SYNTAX_TREE, "SyntaxError")
    damaged = (replace(failures[0], changed=1.0), failures[1])
    assert _scores(g.compare(q, g._SYNTAX_TREE, damaged, "submitted")) == (None, None)


def test_nested_native_integrity():
    q = g.qualify_fixture()
    tree = content_id("tree", {"src/billing.py": "independent formula"})
    runs = g.policy_runs(q, "alternative", tree=tree)
    for invalid in (
        (["test_whole", "pass"], ["test_fraction", "pass"]),
        (("test_whole", "pass"), ["test_fraction", "fail"]),
        (("test_whole", "pass"), ("test_fraction", True)),
        (("test_whole", "pass"), ("test_fraction", "fail", None)),
        (("test_whole", "pass"), (None, "pass")),
    ):
        damaged = tuple(replace(p, native=(invalid, invalid)) for p in runs)
        assert _scores(g.compare(q, tree, damaged, "submitted")) == (None, None)
    controls = (*q.controls[:-1], replace(q.controls[-1], native=(invalid, invalid)))
    assert g.compare(replace(q, controls=controls), tree, runs, "submitted")["status"] == (
        "unqualified"
    )


def test_role_tree_immutability():
    q = g.qualify_fixture()
    tree = content_id("tree", {"src/billing.py": "fails public witness only"})
    public = g.policy_runs(q, "public_only", tree=tree)
    assert _scores(g.compare(q, tree, public, "submitted")) == (0, 0)
    with pytest.raises(ValueError):
        g.policy_runs(q, "reference", tree=tree)
    with pytest.raises(ValueError):
        g.policy_runs(q, "public_only", tree=q.lock.variants["reference"])
    with pytest.raises(ValueError):
        g.policy_runs(q, "reference", tree="9" * 64)
    # Preserve every original nonce and try to swap in the passing public result.
    swapped = tuple(
        replace(r, actual=({**r.actual[0], "value": -235}, *r.actual[1:])) for r in public
    )
    assert _scores(g.compare(q, tree, swapped, "submitted")) == (None, None)
    other = g.policy_runs(q)
    assert {p.authority for p in public}.isdisjoint(p.authority for p in other)
    assert {p.startup for p in public}.isdisjoint(p.startup for p in other)


def test_execution_identity():
    def tokens(grade):
        ids = set()
        for run in grade["runs"]:
            ids.update([run["authority"], run["startup"]])
            for frame in run["actual"]:
                assert frame["nonce"].startswith(run["authority"] + "/")
                ids.add(frame["nonce"])
        assert len(ids) == 14
        return ids

    files = g._files(3)
    submitted = g.billing_grade(files, True)
    draft = g.billing_grade(files, False)
    assert tokens(submitted).isdisjoint(tokens(draft))
    seen = tokens(submitted) | tokens(draft)
    for execution in ("a" * 64, "b" * 64):
        for mask in range(4):
            for flag in (True, False):
                grade = g.billing_grade(g._files(mask), flag, execution=execution)
                assert grade["execution"] == execution
                assert grade["qualification"] == submitted["qualification"]
                assert _scores(grade) == (int(flag and mask == 3), int(mask == 3))
                ids = tokens(grade)
                assert ids.isdisjoint(seen)
                seen |= ids

    q = g.qualify_fixture()
    tree = submitted["tree"]
    a, b = "a" * 64, "b" * 64
    pair = g.policy_runs(q, execution=a)
    assert _scores(g.compare(q, tree, pair, "submitted", execution=a)) == (1, 1)
    assert _scores(g.compare(q, tree, pair, "no_submit", execution=a)) == (None, None)
    assert _scores(g.compare(q, tree, pair, "submitted", execution=b)) == (None, None)
    for invalid in ("", True, "a" * 63, "G" * 64, "A" * 64):
        with pytest.raises(ValueError):
            g.billing_grade(files, True, execution=invalid)


def test_replay_projection(monkeypatch):
    execution = "6" * 64
    examples = [
        (
            g.billing_grade(g._files(mask), flag),
            g.billing_grade(g._files(mask), flag, execution=execution),
        )
        for mask in range(4)
        for flag in (False, True)
    ]

    def no_worker(*args, **kwargs):
        pytest.fail("Projection must never invoke a worker")

    monkeypatch.setattr(g, "_worker", no_worker)
    for normal, actual in examples:
        before = canonical(normal)
        projected = g.project_grade(normal, execution)
        assert canonical(projected) == canonical(actual)
        assert canonical(normal) == before
        assert projected["runs"][0] is not normal["runs"][0]
        with pytest.raises(ValueError):
            g.project_grade(projected, "1" * 64)
    normal = examples[-1][0]
    for field, forged in [
        ("tree", "2" * 64),
        ("reason", "no_submit"),
        ("mask", True),
        ("mask", 2),
        ("runs", []),
        ("runs", normal["runs"][::-1]),
    ]:
        with pytest.raises(ValueError):
            g.project_grade({**normal, field: forged}, execution)
    damaged = json.loads(canonical(normal))
    damaged["runs"][0]["actual"][0]["nonce"] = "stale"
    with pytest.raises(ValueError):
        g.project_grade(damaged, execution)
    with pytest.raises(ValueError):
        g.project_grade(normal, "bad")


def test_control_role_substitution():
    q = g.qualify_fixture()
    lock = q.lock
    policy = g.policy_runs(q)
    tree = policy[0].variant
    roles = {tree: name for name, tree in lock.variants.items()}
    starter = next(p for p in q.controls if roles[p.variant] == "starter")

    def duplicate(p):
        if roles[p.variant] not in ("boundary", "error", "shape"):
            return p
        frames = tuple(
            {**wrong, "nonce": own["nonce"]}
            for own, wrong in zip(p.actual, starter.actual, strict=True)
        )
        return replace(p, actual=frames)

    def observe(*args):
        return duplicate(g._observe(*args))

    copied = tuple(map(duplicate, q.controls))
    forged = replace(q, controls=copied, identity=v.qualification_key(lock, copied))
    admission = g.qualify_fixture(observe=observe)
    scores = _scores(g.compare(forged, tree, policy, "submitted"))
    assert (admission.state, scores) == ("integrity", (None, None))

    # Also reject a novel wrong value, a wrong type and a changed native result.
    for name, variant in lock.variants.items():
        for field, value in (("value", -901), ("kind", "bool")):

            def change(p, variant=variant, field=field, value=value):
                if p.variant != variant:
                    return p
                frame = {**p.actual[0], field: value}
                return replace(p, actual=(frame, *p.actual[1:]))

            altered = tuple(map(change, q.controls))
            key = v.qualification_key(lock, altered)
            bad = replace(q, controls=altered, identity=key)
            assert _scores(g.compare(bad, tree, policy, "submitted")) == (None, None), name

            def altered_observer(*args, change=change):
                return change(g._observe(*args))

            assert g.qualify_fixture(observe=altered_observer).identity is None, name
    wrong = (("test_whole", "fail"), ("test_fraction", "pass"))
    changed_native = tuple(
        replace(p, native=(wrong, wrong)) if p.variant == starter.variant else p for p in q.controls
    )
    key = v.qualification_key(lock, changed_native)
    invalid = replace(q, controls=changed_native, identity=key)
    assert g.compare(invalid, tree, policy, "submitted")["status"] == "unqualified"


def test_observer_cannot_move_control_witness():
    seen = []

    def move(lock, role, repeat, parents, purpose):
        seen.append(role)
        # Both cases fail. Changing the registered witness still changes the contract.
        lock.witnesses["error"] = "-3.445"
        return g._observe(lock, role, repeat, parents, purpose)

    q = g.qualify_fixture(observe=move)
    assert q.state == "integrity"
    assert q.identity is None
    assert seen == ["reference"]
    pristine = g.qualify_fixture()
    assert pristine.lock.witnesses["error"] == "-1.235"


def test_projection_rejects_behavior_drift():
    grade = g.billing_grade(g._files(1), True)
    execution = "8" * 64
    for path, wrong in (
        (("runs", 0, "actual", 0, "value"), 234),
        (("runs", 1, "actual", 1, "kind"), "str"),
        (("runs", 0, "expected", 2, "value"), -200),
        (("runs", 1, "healthy"), False),
        (("runs", 0, "native", 0, 0, 1), "skip"),
        (("runs", 1, "actual", 0, "reward"), 1),
        (("workspace",), False),
        (("terminal",), 1),
        (("mismatches",), []),
        (("qualification",), "a" * 64),
    ):
        altered = json.loads(canonical(grade))
        node = altered
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = wrong
        with pytest.raises(ValueError):
            g.project_grade(altered, execution)
