"""Synthetic projections exercising the G4 algorithms, not policy trajectories."""

from collections import Counter
from dataclasses import replace
from fractions import Fraction
from itertools import permutations

import pytest

from experiments.full_application_rl.v13 import calibration as c
from experiments.full_application_rl.v13.records import roster

from .test_coupling import multiplication, simulated_run
from .test_verification import fixture as control_fixture

DEVELOPMENT = tuple(f for f, role in roster() if role == "dev")
TRAINING = tuple(f for f, role in roster() if role == "train")
SEALED = tuple(f for f, role in roster() if role == "sealed")
POLICY_LOCKS = c.PolicyLocks()


def tasks(train=False):
    return tuple(
        c.Task(
            f"id-{i}" if train else f"dev-{i}",
            TRAINING[i % 5] if train else DEVELOPMENT[i % 3],
            str(i % (12 if train else 4)),
            f"tree{i}" if train else f"dev-tree{i}",
            "train" if train else "development",
        )
        for i in range(90 if train else 30)
    )


def registration(
    study,
    kind="development",
    seed=13,
    policies=POLICY_LOCKS,
    *,
    development=None,
    training=None,
    census=None,
):
    # Independent synthetic C06 release held by the controller. A real
    # supervisor would check signer privileges and the immutable source lock.
    hidden = tuple(
        c.Task(f"private-id-{i}", SEALED[i % 2], "protected", f"private-tree-{i}", "sealed")
        for i in range(30)
    )
    records = tuple(
        c.member(t)
        for t in (
            *(tasks(True) if training is None else training),
            *(tasks() if development is None else development),
            *hidden,
        )
    )
    return c.StudyRegistration(
        study,
        kind,
        seed,
        policies,
        records,
        c.assignment_key(records),
        "supervisor",
        "signature",
        census.decision_lock if census else None,
    )


def scheduled(
    study,
    selected,
    kind="development",
    seed=13,
    *,
    policies=POLICY_LOCKS,
    census=None,
    registered=None,
):
    rec = registered or registration(study, kind, seed, policies, census=census)
    return c.schedule(
        study, selected, kind, seed, policies=policies, registry={study: rec}.get, census=census
    )


def grade(cell, success=2):
    return c.Draw(
        cell.seed,
        "req" + cell.seed,
        int(cell.draw < success),
        submitted="tree-" + cell.seed,
        first_edit=1,
        actions=4,
        tokens=512,
        elapsed_ms=5000,
        nanodollars=0 if cell.policy == "Qwen" else 1700,
    )


def trajectory(seed, initial, tools, trees, probes=()):
    before = initial
    result = []
    for i, (tool, after) in enumerate(zip(tools, trees, strict=True)):
        test = next(
            (
                p
                for p in probes
                if p.ordinal == i and p.policy and p.authenticated and p.episode == seed
            ),
            None,
        )
        observation = f"result-{seed}-{i}"
        audit = None
        if test and not test.passed and before != initial:
            # Synthetic controller audit independent of the Draw.prefixes rows.
            executed = () if before == "unrelated" else ((1, "a"),)
            audit = c.FailureSlice(
                f"slice-{seed}-{i}",
                observation,
                "executed" if executed else "no_dependency_edit",
                executed,
            )
        result.append(
            c.Step(seed, i, tool, f"action-{seed}-{i}", observation, before, after, test, audit)
        )
        before = after
    return tuple(result)


def result(value):
    return c.result_key({"kind": "str", "value": value})


def with_results(proof):
    # The real supervisor resolves typed observations independently of the policy.
    outcomes = {(proof.initial, "p"): result("starter")}
    for g in proof.grades:
        for name, passed in g.public:
            outcomes[g.tree, name] = result("pass" if passed else "starter")
    for p in proof.draw.probes:
        if p.authenticated and p.policy and p.episode == proof.draw.seed:
            outcomes[p.tree, p.probe] = result("pass" if p.passed else "starter")
            for f in proof.draw.prefixes:
                if (f.ordinal, f.probe) == (p.ordinal, p.probe):
                    outcomes[proof.initial, p.probe] = f.starter
                    outcomes[p.tree, p.probe] = f.actual
    return replace(
        proof,
        qualification=proof.grades[0].qualification,
        results=tuple(
            c.Observation(name, tree, result("pass"), value)
            for (tree, name), value in outcomes.items()
        ),
    )


def controller(cells, rows):
    """Synthetic authenticated registry boundary for local conformance only."""
    index = {cell.seed: cell for cell in cells}
    records = {}
    for row in rows:
        if row.reward is None:
            continue
        cell = index[row.seed]
        tree = row.submitted or cell.task.tree
        terminal = "submitted" if row.submitted else "exhausted"
        tools = ["read", "patch", "run", "submit"] if row.submitted else ["read"]
        for probe in row.probes:
            if probe.ordinal < len(tools):
                tools[probe.ordinal] = "run"
        sid = "submission-" + row.seed
        grades = tuple(
            c.Grade(
                "invocation-" + row.seed + str(i),
                i,
                sid,
                cell.task.task,
                tree,
                "qualified-" + cell.task.task,
                row.reward,
                row.reward,
                (("p", bool(row.submitted)),),
            )
            for i in (1, 2)
        )
        records[row.seed] = c.Terminal(
            cell.contract,
            row,
            cell.task.tree,
            tree,
            terminal,
            sid,
            tuple(tools),
            (128,) * len(tools),
            (("p", False),),
            grades,
            trajectory(
                row.seed,
                cell.task.tree,
                tools,
                tuple(
                    tree if row.first_edit is not None and i >= row.first_edit else cell.task.tree
                    for i in range(len(tools))
                ),
                row.probes,
            ),
        )
    return {k: with_results(v) for k, v in records.items()}


def observed(cells, rows):
    return c.summarize(cells, rows, verified=controller(cells, rows))


def test_scored_draw_requires_a_continuous_trace():
    cells = scheduled("census", tasks(True), "census")
    rows = [grade(d, 2 if d.policy == "Astra" else 3) for d in cells]
    teacher = next(i for i, d in enumerate(cells) if d.policy == "Astra" and d.draw == 0)
    target = rows[teacher]
    probe = c.Probe("p", target.seed, 2, target.submitted, True, True, True, True, True)
    rows[teacher] = replace(target, probes=(probe,))
    registry = controller(cells, rows)
    original = registry[target.seed]
    false_trace = tuple(
        replace(s, before=original.initial, after=original.initial) for s in original.trace
    )
    with pytest.raises(ValueError):
        c.summarize(
            cells, rows, verified={**registry, target.seed: replace(original, trace=false_trace)}
        )
    with pytest.raises(ValueError):
        c.summarize(cells, rows, verified={**registry, target.seed: replace(original, trace=())})
    forged = replace(original.trace[2], probe=None)
    with pytest.raises(ValueError):
        c.summarize(
            cells,
            rows,
            verified={
                **registry,
                target.seed: replace(
                    original, trace=(*original.trace[:2], forged, original.trace[3])
                ),
            },
        )
    assert c.sft_targets(c.summarize(cells, rows, verified=registry)) == (cells[teacher].task.task,)


def test_starter_trees_must_not_repeat():
    roster = tasks()
    with pytest.raises(ValueError):
        scheduled("study", tuple(replace(t, tree="same") for t in roster))
    for n in (1, 3):
        with pytest.raises(ValueError):
            scheduled("study", (replace(roster[0], tree=roster[n].tree), *roster[1:]))


def test_authenticated_terminal_and_grade_binding():
    cells = scheduled("study", tasks())
    d = cells[0]
    row = grade(d)
    registry = controller(cells, [row])
    proof = registry[d.seed]

    def check(item, auth):
        return c.summarize(cells, [item], verified={item.seed: auth})

    for bad in (
        replace(proof, initial="other"),
        replace(proof, contract="stale"),
        replace(proof, tree="other"),
        replace(proof, tools=("read", "patch", "script", "submit")),
        replace(proof, tools=("submit",)),
        replace(proof, grades=proof.grades[:1]),
        replace(proof, generated=(0,) * 4),
        replace(proof, grades=(proof.grades[0], proof.grades[0])),
        replace(proof, grades=tuple(replace(g, reward=0) for g in proof.grades)),
    ):
        with pytest.raises(ValueError):
            check(row, bad)
    for bad in (
        replace(row, submitted=d.task.tree),
        replace(row, submitted=None),
        replace(row, first_edit=None),
        replace(row, tokens=0),
        replace(row, elapsed_ms=0),
        replace(row, actions=0),
        replace(row, nanodollars=0),
    ):
        with pytest.raises(ValueError):
            check(bad, controller(cells, [bad])[bad.seed])
    for bad_probe in (
        c.Probe("p", row.seed, 0, d.task.tree, True, True, True, True),
        c.Probe("p", row.seed, 2, row.submitted, False, True, True, False),
        c.Probe("p", row.seed, 9, row.submitted, False, True, True, True),
    ):
        invalid = replace(row, probes=(bad_probe,))
        with pytest.raises(ValueError):
            check(invalid, controller(cells, [invalid])[invalid.seed])
    for bad in (
        replace(proof.trace[1], before="stale"),
        replace(proof.trace[1], tool="read"),
        replace(proof.trace[1], ordinal=True),
        replace(proof.trace[1], episode="foreign"),
        replace(proof.trace[1], after=proof.initial),
        replace(proof.trace[1], action=""),
        ("x", "y", "z"),
    ):
        with pytest.raises(ValueError):
            check(row, replace(proof, trace=(proof.trace[0], bad, *proof.trace[2:])))
    assert check(row, proof).by_task[d.task.task, d.policy, d.arm].successes == 1


def profile(success=None):
    cells = scheduled("study", tasks())
    if success is None:
        success = {"Astra": 4, "Sol": 3, "Qwen": 2}
    return observed(cells, tuple(grade(d, success[d.policy]) for d in cells))


def test_unverified_null_outcome_cannot_report_probe_metrics():
    cells = scheduled("study", tasks())
    cell = cells[0]
    row = replace(
        grade(cell),
        reward=None,
        reason="infrastructure",
        diagnostics=("ghost",),
        probes=(
            c.Probe("ghost", cell.seed, 0, cell.task.tree, False, True, True, True),
            c.Probe("ghost", cell.seed, 2, grade(cell).submitted, True, True, True, True, True),
        ),
    )
    stats = c.summarize(cells, [row]).by_task[cell.task.task, cell.policy, cell.arm]
    assert stats.attempted == 1 and stats.completed == 0 and stats.reasons["infrastructure"] == 1
    assert not any(
        (stats.pre_fail, stats.final_pass, stats.compliant, stats.diagnostics, stats.median_ms)
    )


def test_equal_workspaces_cannot_manufacture_a_gap():
    cells = scheduled("study", tasks())
    successes = {"Astra": 4, "Sol": 3, "Qwen": 2}
    rows = [replace(grade(d, successes[d.policy]), submitted="same-" + d.task.task) for d in cells]
    with pytest.raises(ValueError):
        observed(cells, rows)
    negatives = [replace(r, reward=0) for r in rows]
    proofs = controller(cells, negatives)
    key = negatives[-1].seed
    last = proofs[key]
    proofs[key] = replace(
        last, grades=tuple(replace(g, public=(("p", False),)) for g in last.grades)
    )
    with pytest.raises(ValueError):
        c.summarize(cells, negatives, verified=proofs)


def test_no_submit_and_submit_share_semantics_not_terminal_reward():
    cells = scheduled("study", tasks())
    first = grade(cells[0])
    abandoned = replace(grade(cells[1]), submitted=None, reward=0, actions=3, tokens=384)
    rows = (first, abandoned)
    proofs = controller(cells, rows)
    p = proofs[abandoned.seed]
    proofs[abandoned.seed] = replace(
        p,
        tree=first.submitted,
        terminal="no_submit",
        tools=("read", "patch", "run"),
        generated=(128,) * 3,
        trace=trajectory(
            abandoned.seed,
            p.initial,
            ("read", "patch", "run"),
            (p.initial, first.submitted, first.submitted),
        ),
        grades=tuple(
            replace(g, tree=first.submitted, semantic=1, public=(("p", True),)) for g in p.grades
        ),
    )
    proofs[abandoned.seed] = with_results(proofs[abandoned.seed])
    profile = c.summarize(cells, rows, verified=proofs)
    assert profile.by_task[cells[0].task.task, cells[0].policy, "main"].successes == 1
    assert profile.by_task[cells[1].task.task, cells[1].policy, "main"].successes == 0


def recovery_episode(cells, cell, actual, initial, reason="graded"):
    prefix = c.Prefix(
        2, "p", result(actual), result(initial), ("a",), 4, ("b",), ("a",), True, True
    )
    fail = c.Probe("p", cell.seed, 2, "partial", False, True, True, True)
    ok = c.Probe("p", cell.seed, 5, "final", True, True, True, True, True)
    row = replace(
        grade(cell), submitted="final", probes=(fail, ok), prefixes=(prefix,), actions=7, tokens=896
    )
    tools = ("read", "patch", "run", "read", "patch", "run", "submit")
    trace = trajectory(
        row.seed,
        cell.task.tree,
        tools,
        (cell.task.tree, "partial", "partial", "partial", "final", "final", "final"),
        row.probes,
    )
    proof = replace(
        controller(cells, [row])[row.seed],
        trace=trace,
        tools=tools,
        surviving=((1, "a"), (4, "b")),
        generated=(128,) * 7,
    )
    replay = c.Replay(
        "A" + row.seed,
        row.seed,
        row.request,
        "final",
        tools,
        proof.surviving,
        row.probes,
        proof.grade_key,
        row.prefixes,
        trace,
        proof.submission,
    )
    if reason == "infrastructure":
        row = replace(row, reward=None, reason=reason)
        return row, replace(proof, draw=row, grades=()), ()
    if reason == "failed":
        row = replace(row, reward=0)
        return (
            row,
            replace(
                proof,
                draw=row,
                grades=tuple(replace(g, reward=0, semantic=0) for g in proof.grades),
            ),
            (),
        )
    return row, proof, (replay, replace(replay, authority="B" + row.seed))


@pytest.mark.parametrize("reason", ["graded", "infrastructure", "failed"])
def test_conflicting_actual_or_starter_identity_is_quarantined_in_both_orders(reason):
    cells = scheduled("study", tasks())

    def score(pair):
        return c.recovery_yield(
            (r for r, _, _ in pair),
            cells=cells,
            verified={r.seed: p for r, p, _ in pair},
            replays={r.seed: rs for r, _, rs in pair},
        )

    a = recovery_episode(cells, cells[0], "wrong0", "starter0", reason)
    b = recovery_episode(cells, cells[1], "wrong0", "starter0", reason)
    assert score((a, b)).natural == (2 if reason == "graded" else 0)
    for actual, initial in (("wrong1", "starter0"), ("wrong0", "starter1")):
        bad = recovery_episode(cells, cells[1], actual, initial, reason)
        for pair in ((a, bad), (bad, a)):
            with pytest.raises(ValueError):
                score(pair)


def test_result_identities_preserve_type_and_record_order():
    flag = {"kind": "bool", "value": True}
    integer = {"kind": "int", "value": 1}
    assert c.result_key(flag) != c.result_key(integer)
    with pytest.raises(ValueError):
        c.result_key({"kind": "bool", "value": 1})

    def record(keys):
        return c.result_key({"kind": "record", "value": {k: flag for k in keys}})

    assert record("ab") != record("ba")


def test_interrupted_prefix_is_bound_to_graded_observations():
    cells = scheduled("study", tasks())
    first, accepted, _ = recovery_episode(cells, cells[0], "wrong", "starter")
    other, partial, _ = recovery_episode(cells, cells[1], "wrong", "starter", "infrastructure")

    def check(other_proof):
        for rows in ((first, other_proof.draw), (other_proof.draw, first)):
            with pytest.raises(ValueError):
                c.summarize(cells, rows, verified={first.seed: accepted, other.seed: other_proof})

    assert (
        c.summarize(
            cells, [first, other], verified={first.seed: accepted, other.seed: partial}
        ).complete
        is False
    )
    check(replace(partial, qualification="foreign"))
    check(replace(partial, results=()))
    check(replace(partial, results=(*partial.results, partial.results[0])))
    check(
        replace(
            partial,
            draw=replace(other, prefixes=(replace(other.prefixes[0], actual=result("other")),)),
        )
    )
    check(
        replace(partial, results=(replace(partial.results[0], actual="raw"), *partial.results[1:]))
    )
    check(recovery_episode(cells, cells[1], "other", "starter", "infrastructure")[1])


def test_two_matching_replays_cannot_substitute_an_original_action():
    cells = scheduled("study", tasks())
    cell = cells[0]
    prefix = c.Prefix(
        2, "p", result("wrong"), result("starter"), ("a",), 4, ("b",), ("a",), True, True
    )
    fail = c.Probe("p", cell.seed, 2, "partial", False, True, True, True, False)
    ok = c.Probe("p", cell.seed, 5, "final", True, True, True, True, True)
    row = replace(
        grade(cell),
        submitted="final",
        first_edit=1,
        probes=(fail, ok),
        prefixes=(prefix,),
        actions=7,
        tokens=896,
    )
    proof = controller(cells, [row])[cell.seed]
    tools = ("read", "patch", "run", "read", "patch", "run", "submit")
    original = replace(proof, tools=(*tools[:4], "read", *tools[5:]), generated=(128,) * 7)
    replay = c.Replay(
        "first",
        cell.seed,
        row.request,
        "final",
        tools,
        ((1, "a"), (4, "b")),
        row.probes,
        "unrelated",
        row.prefixes,
    )

    def natural(terminal, r):
        profile = c.summarize(
            cells,
            [row],
            verified={row.seed: terminal},
            replays={row.seed: (r, replace(r, authority="second"))},
        )
        return profile.by_task[cell.task.task, cell.policy, "main"].recovery.natural

    with pytest.raises(ValueError):
        natural(original, replay)
    trace = trajectory(
        row.seed,
        cell.task.tree,
        tools,
        (cell.task.tree, "partial", "partial", "partial", "final", "final", "final"),
        row.probes,
    )
    good = replace(original, tools=tools, trace=trace, surviving=replay.surviving)
    bound = replace(replay, trace=trace, grade=good.grade_key, submission=good.submission)
    assert natural(good, bound) == 1

    def direct(proof, **kw):
        return c.recovery_yield(
            (proof.draw,),
            verified={row.seed: proof},
            replays={row.seed: (bound, replace(bound, authority="second"))},
            **kw,
        )

    assert not direct(good).natural
    assert direct(good, cells=cells).natural == 1
    incomplete = direct(good, cells=cells)
    assert incomplete.unresolved == 449 and incomplete.fraction is None
    for bad in (
        replace(good, baseline=(("p", True),)),
        replace(good, draw=replace(row, elapsed_ms=600001)),
        replace(good, draw=replace(row, tokens=9000), generated=(1200,) * 6 + (1800,)),
        replace(good, contract="foreign"),
    ):
        with pytest.raises(ValueError):
            direct(bad, cells=cells)
    with pytest.raises(ValueError):
        direct(good, cells=cells[:1])
    with pytest.raises(ValueError):
        natural(good, replace(bound, trace=(replace(trace[0], ordinal=False), *trace[1:])))
    other = grade(cells[1])
    terminal = controller(cells, [other])[other.seed]
    with pytest.raises(ValueError):
        c.summarize(
            cells,
            [row, other],
            verified={row.seed: good, other.seed: terminal},
            replays={row.seed: (bound, replace(bound, authority=terminal.submission))},
        )
    with pytest.raises(ValueError):
        natural(original, bound)
    for bad in (
        replace(bound, grade="unrelated"),
        replace(bound, submission="foreign"),
        replace(bound, trace=(replace(trace[0], after="wrong"), *trace[1:])),
        replace(bound, trace=(replace(trace[0], action="changed"), *trace[1:])),
        replace(bound, tools=original.tools),
    ):
        with pytest.raises(ValueError):
            natural(good, bad)
    wrong = (replace(trace[0], after="wrong"), *trace[1:])
    with pytest.raises(ValueError):
        natural(replace(good, trace=wrong), replace(bound, trace=wrong))


def test_development_rank_is_derived_from_locked_roster():
    from experiments.full_application_rl.v13.records import roster

    order = tuple(f for f, role in roster() if role == "dev")
    assert order[-1] == "jmespath/jmespath.py"
    items = tuple(replace(t, family=order[i % 3], family_rank=None) for i, t in enumerate(tasks()))
    cells = scheduled("study", items)
    assert {cell.task.family_rank for cell in cells} == {0, 1, 2}
    assert all(cell.task.family_rank == order.index(cell.task.family) for cell in cells)
    assert cells == scheduled(
        "study", tuple(replace(t, family_rank=i % 3) for i, t in enumerate(items))
    )
    with pytest.raises(ValueError):
        scheduled("study", tuple(replace(t, family_rank=2 - i % 3) for i, t in enumerate(items)))
    with pytest.raises(ValueError):
        scheduled(
            "study",
            tuple(replace(t, family="unfrozen") if t.family == order[1] else t for t in items),
        )


def test_relabelled_sealed_training_does_not_create_a_single_draw():
    assert SEALED[0] == "python-attrs/attrs"
    leaked = tuple(
        replace(t, family=SEALED[0]) if t.family == TRAINING[0] else t for t in tasks(True)
    )
    for kind, selected in (("census", leaked), ("replication", leaked[:1])):
        with pytest.raises(ValueError):
            c.schedule("private", selected, kind)


@pytest.mark.parametrize("kind", ("development", "budget", "census", "replication"))
def test_no_unregistered_draws(kind):
    cohort = tasks(kind in ("census", "replication"))
    with pytest.raises(ValueError):
        c.schedule("unsigned", cohort, kind)


@pytest.mark.parametrize("kind", ("development", "budget", "census"))
def test_registration_covers_order_source_identity_and_role(kind):
    records = registration("study", kind)
    original = tasks(kind == "census")
    assert scheduled("study", original, kind, registered=records)
    first = original[0]
    for altered in (
        original[::-1],
        (replace(first, tree="private-tree-1"), *original[1:]),
        (replace(first, task="private-id-2"), *original[1:]),
        (replace(first, role="sealed"), *original[1:]),
        (replace(first, mechanism="other"), *original[1:]),
        (replace(first, family_rank=1), *original[1:]),
        tuple(replace(t, family=SEALED[0]) if t.family == first.family else t for t in original),
        (
            replace(first, tree=original[1].tree),
            replace(original[1], tree=first.tree),
            *original[2:],
        ),
        original[:-1],
    ):
        with pytest.raises(ValueError):
            scheduled("study", altered, kind, registered=records)
    for bad in (
        replace(records, study="wrong"),
        replace(records, kind="foreign"),
        replace(records, signature=""),
        replace(records, signer=""),
        replace(records, order_seed=2),
        replace(records, policies=c.PolicyLocks(Qwen="other")),
        replace(records, assignment="forged"),
        replace(records, members=records.members[::-1]),
        replace(records, members=records.members[:-1]),
    ):
        with pytest.raises(ValueError):
            scheduled("study", original, kind, registered=bad)
    # Even independently presented manifests may not give a sealed task or
    # starter a second role or claim a role different from its source lock.
    hidden = records.members[-1]
    for changed in (
        replace(hidden, role="train"),
        replace(hidden, family=TRAINING[1]),
        replace(hidden, task=records.members[0].task),
        replace(hidden, tree=records.members[0].tree),
    ):
        members = (*records.members[:-1], changed)
        invalid = replace(records, members=members, assignment=c.assignment_key(members))
        with pytest.raises(ValueError):
            scheduled("study", original, kind, registered=invalid)


def test_replication_requires_exact_census_eligible_subset():
    training = tasks(True)
    cells = scheduled("census", training, "census")
    eligible = training[:1]
    rows = [grade(d, 3 if d.task.task == eligible[0].task else 0) for d in cells]
    census = observed(cells, rows)
    reg = registration("replica", "replication", census=census)
    result = scheduled("replica", eligible, "replication", registered=reg, census=census)
    assert len(result) == 8
    assert all(cell.task.family_rank == 0 for cell in result)
    assert "private-id-" not in repr(result)
    assert "private-tree-" not in repr(result)
    invalid = (
        training,
        training[1:2],
        (replace(eligible[0], tree="private-tree-1"),),
        (replace(eligible[0], family=SEALED[0]),),
        (),
    )
    for changed in invalid:
        with pytest.raises(ValueError):
            scheduled("replica", changed, "replication", registered=reg, census=census)
    for parent in (None, observed(cells, rows[:-1]), observed(cells, [grade(d, 3) for d in cells])):
        with pytest.raises(ValueError):
            scheduled("replica", eligible, "replication", registered=reg, census=parent)
    # Re-hashing a modified decision with the same raw-receipt lock cannot
    # change which tasks the supervisor has authorised for replication.
    new = observed(cells, [grade(d, 3) for d in cells])
    new = replace(new, lock=census.lock)
    new = replace(
        new,
        decision_lock=c._decision_lock(
            new.study,
            new.kind,
            new.tasks,
            new.complete,
            new.by_task,
            new.lock,
            new.requests,
            new.policies,
            new.consistency,
            new.membership,
        ),
    )
    with pytest.raises(ValueError):
        scheduled("replica", training, "replication", registered=reg, census=new)
    for bad in (
        replace(reg, parent="foreign"),
        registration("replica", "replication", census=census, development=tasks()[::-1]),
    ):
        with pytest.raises(ValueError):
            scheduled("replica", eligible, "replication", registered=bad, census=census)
    with pytest.raises(ValueError):
        c.summarize(result[::-1], ())
    with pytest.raises(ValueError):
        c.summarize(
            (
                replace(result[0], membership=replace(result[0].membership, assignment="forged")),
                *result[1:],
            ),
            (),
        )


def test_schedule_freezes_source_and_protocol_before_draws():
    roster = tasks()
    cells = scheduled("study", roster)
    draws = list(map(grade, cells))
    for altered in (
        tuple(replace(t, tree="changed" + t.tree) for t in roster),
        (replace(roster[0], mechanism="changed"), *roster[1:]),
    ):
        with pytest.raises(ValueError):
            scheduled("study", altered)
        new = scheduled("study", altered, registered=registration("study", development=altered))
        with pytest.raises(ValueError):
            c.summarize(new, draws)
        assert not {d.seed for d in new} & {d.seed for d in cells}
    budget = scheduled("study", roster, "budget")
    excluded = next(t for t in roster if t.task not in {cell.task.task for cell in budget})
    changed = tuple(replace(t, tree="other") if t == excluded else t for t in roster)
    with pytest.raises(ValueError):
        scheduled("study", changed, "budget")
    assert (
        scheduled(
            "study",
            changed,
            "budget",
            registered=registration("study", "budget", development=changed),
        )[0].seed
        != budget[0].seed
    )
    shifted = scheduled("study", roster, seed=14)
    with pytest.raises(ValueError):
        c.summarize(shifted, draws)
    policy = c.PolicyLocks("new-astra", "sol", "qwen")
    with pytest.raises(ValueError):
        c.summarize(scheduled("study", roster, policies=policy), draws)
    with pytest.raises(ValueError):
        c.summarize((replace(cells[0], contract="other"), *cells[1:]), draws)


def test_zero_work_cannot_create_a_positive_gap():
    cells = scheduled("study", tasks())
    limits = {"Astra": 4, "Sol": 3, "Qwen": 2}
    rows = [
        c.Draw(
            d.seed,
            d.seed,
            int(d.draw < limits[d.policy]),
            actions=0,
            tokens=0,
            elapsed_ms=0,
            nanodollars=0,
        )
        for d in cells
    ]
    report = c.summarize(cells, rows)
    assert not report.complete and c.feedback(report).mode == "incomplete"
    assert not c.summarize(cells, list(map(grade, cells))).complete


def test_unverified_training_starter_cannot_be_its_own_repair():
    cells = scheduled("study", tasks(True), "census")
    rows = []
    for d in cells:
        row = grade(d, 2 if d.policy == "Astra" else 3)
        if d.policy == "Astra" and d.draw == 0:
            proof = c.Probe("p", d.seed, 2, d.task.tree, True, True, True, True, True)
            row = replace(row, actions=4, first_edit=1, submitted=d.task.tree, probes=(proof,))
        rows.append(row)
    assert not c.sft_targets(c.summarize(cells, rows))


def test_paired_draws():
    cells = scheduled("study", tasks())
    assert len({d.seed for d in cells}) == 450
    with pytest.raises(ValueError):
        scheduled("study", tasks()[::-1])
    assert cells == scheduled("study", tasks())
    assert cells[0].task == cells[1].task == cells[2].task
    assert cells[1].policy == cells[3].policy
    assert {d.limits for d in cells} == {c.Limits(32, 8192, 600)}
    draws = [grade(d) for d in cells]
    report = observed(cells, draws)
    item = report.by_task[cells[0].task.task, cells[0].policy, "main"]
    assert item.rates == {1: Fraction(2, 5), 3: Fraction(9, 10), 5: 1}
    assert report.complete and report.pairs["Astra", "Qwen"] == (0, 30, 0)
    assert report.macro["Astra", 1] == Fraction(2, 5)
    incomplete = observed(cells, draws[1:])
    item = incomplete.by_task[cells[0].task.task, cells[0].policy, "main"]
    assert not incomplete.complete and incomplete.macro == {} and not item.rates
    assert item.lower[1] == Fraction(1, 5) and item.upper[1] == Fraction(2, 5)
    assert item.observed == Fraction(1, 4) and item.missing == 1 and item.completed == 4
    assert c.feedback(incomplete).mode == "incomplete"
    for bad in (
        draws[1],
        replace(draws[0], request=draws[1].request),
        replace(draws[0], cached=True),
        replace(draws[0], reward=True),
    ):
        with pytest.raises(ValueError):
            c.summarize(cells, [bad, *draws[1:]])
    with pytest.raises(ValueError):
        c.summarize(cells[:-1], draws[:-1])


def test_premature_or_submitted_timeout_is_not_exhaustion():
    cells = scheduled("study", tasks())
    d = cells[0]
    for row in (
        replace(grade(d, 0), reason="policy_timeout"),
        replace(grade(d, 0), reason="policy_timeout", elapsed_ms=600000),
        replace(grade(d, 0), reason="policy_error"),
        replace(
            grade(d, 0),
            reason="policy_timeout",
            actions=1,
            first_edit=None,
            tokens=128,
            submitted=None,
        ),
        replace(grade(d, 0), actions=1, first_edit=None, tokens=128, submitted=None),
    ):
        with pytest.raises(ValueError):
            observed(cells, [row])


def test_missing_grade_is_not_policy_failure():
    cells = scheduled("study", tasks())
    key = (cells[0].task.task, cells[0].policy, "main")
    for value, reason, missing in ((None, "infrastructure", 1), (0, "policy_timeout", 0)):
        draws = [
            c.Draw(
                cells[0].seed,
                "id",
                value,
                reason,
                actions=1,
                tokens=128,
                elapsed_ms=600000,
                nanodollars=17,
            ),
            *map(grade, cells[1:]),
        ]
        item = observed(cells, draws).by_task[key]
        assert item.missing == missing and item.reasons[reason] == 1
    with pytest.raises(ValueError):
        c.summarize(cells, [c.Draw(cells[0].seed, "id", 0, "infrastructure")])


def test_arm_and_profile_keys():
    diagnostics = scheduled("budget", tasks(), "budget")
    assert len({d.seed for d in diagnostics}) == 108
    assert set(Counter(d.arm for d in diagnostics).values()) == {18}
    assert len({d.task for d in diagnostics}) == 6
    assert {d.limits.seconds for d in diagnostics} == {300, 600, 1200}
    for role in ("sealed", "train"):
        with pytest.raises(ValueError):
            scheduled("study", tuple(replace(t, role=role) for t in tasks()))
    census = scheduled("census", tasks(True), "census")
    assert Counter(d.policy for d in census) == {"Qwen": 720, "Astra": 270}
    with pytest.raises(ValueError):
        c.feedback(c.summarize(census, list(map(grade, census))))
    with pytest.raises(ValueError):
        c.feedback(c.summarize(diagnostics, list(map(grade, diagnostics))))


def test_unmeasured_and_untyped_protocol_fields():
    cells = scheduled("study", tasks())
    for bad in (replace(grade(cells[0]), elapsed_ms=600001), replace(grade(cells[0]), resumed=0)):
        with pytest.raises(ValueError):
            c.summarize(cells, (bad,))
    with pytest.raises(ValueError):
        c.summarize((replace(cells[0], draw=False), *cells[1:]), ())
    with pytest.raises(ValueError):
        c.localize((), {("a", 0)}, {("a", 0)})
    with pytest.raises(ValueError):
        allocate(profile(), (*sites(), replace(sites()[0], spans=(("../x.py", 1, 0, 1, 1),))))


def test_signal_and_adaptation():
    assert c.ceiling(60, 60)
    assert c.feedback(profile(dict.fromkeys(c.POLICIES, 4))).mode == "saturation"
    assert c.feedback(profile({"Astra": 1, "Sol": 1, "Qwen": 0})).mode == "ambiguity"
    assert c.feedback(profile(dict.fromkeys(c.POLICIES, 3))).mode == "insufficient"
    decision = c.feedback(profile())
    assert decision.mode == "targeted" and decision.mechanisms == ("0", "1", "2")
    assert decision.gaps["1"] == Fraction(2, 5)
    assert c.rl_range(3, 5)
    for bad in (1, 0, 7, 8):
        assert not c.rl_range(3, bad) and not c.rl_range(bad, 3)


def green(source):
    if source.startswith("chain"):
        order = source.split("_")[1]
        files = {
            f"{order[0]}.py": "def scale(n):\n    return n * 10\n",
            f"{order[1]}.py": (
                f"from {order[0]} import scale\ndef price(x):\n    return scale(x) * 10\n"
            ),
        }
        if len(order) == 3:
            files[f"{order[2]}.py"] = (
                f"from {order[1]} import price\ndef bill(x):\n    return price(x) * 10\n"
            )
        files["marker.py"] = f"source={source!r}\n"
        return files
    if source.startswith("twin"):
        return {
            "a.py": "def check(v): return "
            + ("v<1 and v<=2" if source == "twin0" else "v<=1 and v<2")
            + "\n",
            "b.py": "x=1\n",
        }
    index = int(source.removeprefix("src"))
    return {
        f"{p}.py": "\n" * (index % 20)
        + f"def check(v): return v<{1000 + index * 3 + i}\n"
        + f"def scale(w): return w*1+{2000 + index * 3 + i}\n"
        for i, p in enumerate("abc")
    }


def sites():
    return tuple(
        c.Site(
            DEVELOPMENT[i // 20],
            f"src{i}",
            c.digest(green(f"src{i}")),
            (("a.py", i % 20 + 1, 22, i % 20 + 1, 23),),
            ("boundary",),
            str(i % 4),
        )
        for i in range(60)
    )


def authority(report, pool, prior=(), exposed=()):
    # Synthetic immutable signer registry. No live signatures or source credit.
    signed = c.SiteRegistry(
        report.study,
        report.lock,
        tuple(sorted(set((s.family, s.source, s.tree) for s in pool))),
        tuple(sorted(s.registration for s in pool)),
        "reviewer",
        "signature",
        tuple(sorted((s, ("locked/check.py::algorithm",)) for s in {item.source for item in pool})),
        exposed,
        c.prior_key(prior),
        2,
    )
    return {report.study: signed}.get


def allocate(report, pool, *, exposed=(), prior=(), **kw):
    return c.allocate(report, pool, registry=authority(report, pool, prior, exposed), **kw)


def test_site_requires_registered_operators_and_ordered_spans():
    first = sites()[0]
    for spans, ops in (
        (first.spans * 3, ("unknown",) * 3),
        (first.spans * 3, ("guard",) * 3),
        (first.spans, ("unknown",)),
        ((("a.py", 2, 1, 2, 4), ("a.py", 2, 3, 2, 5)), ("guard",) * 2),
        ((("a.py", 3, 1, 3, 4), ("a.py", 2, 3, 2, 5)), ("guard",) * 2),
    ):
        bad = replace(first, spans=spans, operators=ops)
        assert not c._valid_site(bad)
    with pytest.raises(ValueError):
        c.allocate(profile(), sites())
    report = profile()
    resolve = authority(report, sites())
    for field, val in (("source", "other"), ("tree", "other"), ("mechanism", "other")):
        with pytest.raises(ValueError):
            c.allocate(report, (replace(first, **{field: val}), *sites()[1:]), registry=resolve)
    signed = resolve(report.study)
    with pytest.raises(ValueError):
        c.allocate(report, (replace(first, invariants=("forged",)), *sites()[1:]), registry=resolve)
    with pytest.raises(ValueError):
        allocate(report, (replace(first, source="src1"), *sites()[1:]))
    with pytest.raises(ValueError):
        allocate(report, (replace(first, tree=tasks()[0].tree), *sites()[1:]))
    for invalid in (
        replace(signed, signature=""),
        replace(signed, lock="wrong"),
        replace(signed, sources=signed.sources[:-1]),
        replace(signed, sites=signed.sites[:-1]),
    ):
        with pytest.raises(ValueError):
            c.allocate(report, sites(), registry={report.study: invalid}.get)


def unit_pool(n, order=None):
    if n == 1:
        return sites()
    order = order or "pqr"[:n]
    pool = []
    for site in sites():
        name = f"chain{n}_{order}_{site.source}"
        files = green(name)
        spans = []
        for letter in order:
            path = f"{letter}.py"
            lines = files[path].splitlines()
            start = lines[-1].index("10")
            spans.append((path, len(lines), start, len(lines), start + 2))
        pool.append(
            replace(
                site,
                source=name,
                tree=c.digest(files),
                spans=tuple(spans),
                operators=("unit:1",) * n,
            )
        )
    return tuple(pool)


def test_guard_preserves_a_real_predicate_and_rejects_constant_tail():
    for tail in ("y", "True"):
        files = {"a.py": f"if x and {tail}: pass\n"}
        site = replace(
            sites()[0],
            tree=c.digest(files),
            spans=(("a.py", 1, 3, 1, 9 + len(tail)),),
            operators=("guard",),
        )
        assert c._valid_site(site)
        if tail == "True":
            with pytest.raises(ValueError):
                c._reconstruct(site, tuple(files.items()))
        else:
            changed, _ = c._reconstruct(site, tuple(files.items()))
            assert changed == {"a.py": "if y: pass\n"}


@pytest.mark.parametrize("bound", ["5", "10", "n", "0x10"])
def test_slice_directions_bound_before_dispatch(bound):
    files = {"a.py": f"def take(data,n): return data[:{bound}]\n"}
    pos = files["a.py"].index("[:") + 2
    site = replace(
        sites()[0],
        tree=c.digest(files),
        spans=(("a.py", 1, pos, 1, pos + len(bound)),),
        operators=("slice:+1",),
    )
    reverse = replace(site, operators=("slice:-1",))
    assert site.key != reverse.key and site.registration != reverse.registration
    for item, delta in ((site, 1), (reverse, -1)):
        assert c._valid_site(item)
        if not bound.isdecimal():
            with pytest.raises(ValueError):
                c._reconstruct(item, tuple(files.items()))
            continue
        result, _ = c._reconstruct(item, tuple(files.items()))
        assert result["a.py"] == files["a.py"].replace(f":{bound}]", f":{int(bound) + delta}]")


@pytest.mark.parametrize("marker", ["def take(x): return x[:(n+1)]", "if False: pass"])
def test_markers_checked_across_all_production_files(marker, monkeypatch):
    old = green
    for path in ("tests/test_native.py", "locked/check.py", "unchanged.py"):
        monkeypatch.setitem(
            globals(), "green", lambda source, path=path: {**old(source), path: marker}
        )
        plan = allocate(profile(), sites())
        rows, registry = controlled(replace(plan, slots=plan.slots[:1]))
        # Only the inventory digest is available to B. Ambiguous paths are
        # conservatively screened even if a native inventory would exclude them.
        if path != "tests/test_native.py":
            with pytest.raises(ValueError, match="publicly marked"):
                c.compare(plan, rows, qualified=registry)
        else:
            assert c.compare(plan, rows, qualified=registry).unique == 1


def test_dependency_slice_markers_cannot_enter_blind_admission():
    files = {
        "a.py": "def split(data: str): return data[:5],data[5:]\n",
        "b.py": "def scale(n): return n * 10\n",
    }
    first = files["a.py"].index("5")
    second = files["b.py"].index("10")
    site = replace(
        sites()[0],
        tree=c.digest(files),
        spans=(("a.py", 1, first, 1, first + 1), ("b.py", 1, second, 1, second + 2)),
        operators=("slice:+1", "unit:1"),
    )
    assert any(u.after == "(5+1)" for u in c.coupling.sites(files))
    with pytest.raises(ValueError):
        c._reconstruct(site, tuple(files.items()))
    assert not c._valid_site(site)


@pytest.mark.parametrize(
    "order", ["".join(p) for names in ("az", "amz") for p in permutations(names)]
)
def test_dependency_masks_follow_executed_path_not_file_names(order):
    pool = unit_pool(len(order), order)
    plan = allocate(profile(), pool)
    first = plan.slots[0]
    expected = tuple(f"{ch}.py" for ch in order)
    assert tuple(span[0] for span in first.site.spans) == expected
    rows, registry = controlled(replace(plan, slots=(first,)))
    ev = registry[first.site.key]
    assert tuple(unit.path for unit in ev.dependency.registration.units) == expected
    assert c.qualify(ev.lock, ev.panels) == "killed"
    for mask in range(1, (1 << len(order)) - 1):
        restored = dict(ev.binding.reference_files)
        for i, path in enumerate(expected):
            if not mask & (1 << i):
                restored[path] = restored[path].replace("* 10", "* 1")
        assert ev.lock.variants[f"mask{mask}"] == c.digest(restored)
    assert c.compare(plan, rows, qualified=registry).unique == 1
    reg = ev.dependency.registration
    reversed_path = replace(ev.dependency, registration=replace(reg, units=reg.units[::-1]))
    with pytest.raises(ValueError):
        c.compare(plan, rows, qualified={first.site.key: replace(ev, dependency=reversed_path)})
    a, b, *rest = first.site.spans
    for alias in (a[0], a[0].upper()):
        assert not c._valid_site(replace(first.site, spans=(a, (alias, *b[1:]), *rest)))


def test_no_bare_ambiguous_substitutions():
    assert not c._valid_site(replace(sites()[0], operators=("slice",)))
    assert not c._valid_site(replace(unit_pool(2)[0], operators=("unit", "unit")))


@pytest.mark.parametrize("n", [2, 3])
def test_missing_dependency_matrix_cannot_be_admitted(n):
    plan = allocate(profile(), unit_pool(n))
    rows, registry = controlled(plan)
    key = rows[0].slot.site.key
    ev = registry[key]
    dep = ev.dependency
    for bad in (
        None,
        replace(dep, runs=dep.runs[:-1]),
        replace(dep, registration=replace(dep.registration, flows=())),
        replace(dep, registration=replace(dep.registration, native=())),
        replace(dep, observations=(replace(dep.observations[0], actual=-1), *dep.observations[1:])),
    ):
        with pytest.raises(ValueError):
            c.compare(plan, rows[:1], qualified={key: replace(ev, dependency=bad)})
    # An unrelated label remains internally valid under C05 alone.
    wrong = c.digest("unrelated")
    before = ev.lock.variants["mask1"]
    lock = replace(ev.lock, variants=dict(ev.lock.variants, mask1=wrong))
    panels = tuple(replace(p, variant=wrong) if p.variant == before else p for p in ev.panels)
    assert c.qualify(lock, panels) == "killed"
    forged = replace(
        ev,
        lock=lock,
        panels=panels,
        binding=replace(ev.binding, control=c.qualification_key(lock, panels)),
    )
    with pytest.raises(ValueError, match="registered mask"):
        c.compare(plan, (replace(rows[0], qualification=forged.key),), qualified={key: forged})


def test_registered_operator_domains():
    assert c._valid_site(unit_pool(2)[0])
    assert not c._valid_site(replace(sites()[0], operators=("unit",)))
    assert not c._valid_site(replace(unit_pool(2)[0], operators=("argument", "guard")))


def test_two_units_in_one_file_are_not_a_dependency():
    assert not c._valid_site(
        replace(
            sites()[0],
            spans=(("a.py", 1, 0, 1, 1), ("a.py", 2, 0, 2, 1)),
            operators=("boundary", "guard"),
        )
    )


@pytest.mark.parametrize(("units", "masks"), [(1, 0), (2, 2), (3, 6)])
def test_exact_site_controls(units, masks):
    plan = allocate(profile(), unit_pool(units))
    rows, registry = controlled(plan)
    first = rows[0]
    site = first.slot.site
    ev = registry[site.key]
    assert ev.lock.units == units and ev.lock.dependency is (units > 1)
    assert sum(k.startswith("mask") for k in ev.lock.variants) == masks
    assert c.compare(plan, rows, qualified=registry).complete
    for wrong in {1, 2, 3} - {units}:
        other, invalid = controlled(plan, override=wrong)
        with pytest.raises(ValueError):
            c.compare(plan, other, qualified=invalid)
    p = ev.binding
    for bad in (
        None,
        replace(p, starter="stale"),
        replace(p, registration="stale"),
        replace(p, units=()),
        replace(p, origin="D" if units == 1 else "B"),
        replace(p, control="other"),
        replace(p, units=((("other.py", 1, 0, 1, 1), "guard"), *p.units[1:])),
    ):
        with pytest.raises(ValueError):
            c.compare(plan, rows[:1], qualified={site.key: replace(ev, binding=bad)})


def test_registered_native_and_test_paths_are_ineligible():
    for path in ("tests/test_fix.py", "test_fix.py", "tools/go.py", "docs/go.py"):
        assert not c._valid_site(replace(sites()[0], spans=((path, 1, 0, 1, 1),)))
    report = profile()
    registry = authority(report, sites())(report.study)
    for native in ((), tuple((s, ("a.py::test_one",)) for s, _ in registry.native)):
        with pytest.raises(ValueError):
            c.allocate(
                report, sites(), registry={report.study: replace(registry, native=native)}.get
            )


def test_site_pool_respects_registered_search_caps():
    report = profile()
    first = sites()[0]
    extras = tuple(replace(first, spans=(("a.py", i, 0, i, 1),)) for i in range(2, 66))
    assert len(allocate(report, (*sites(), *extras[:-1])).slots) == 60
    with pytest.raises(ValueError):
        allocate(report, (*sites(), *extras))
    # Different spans with the same byte start still share the substitution budget.
    substitutions = tuple(replace(first, spans=(("a.py", 1, 22, 1, i),)) for i in range(24, 28))
    with pytest.raises(ValueError):
        allocate(report, (*sites(), *substitutions))


def test_equal_budget():
    report = profile()
    plan = allocate(report, sites())
    assert len(plan.slots) == 60 and plan == allocate(report, sites()[::-1])
    assert len({s.caps for s in plan.slots}) == 1
    assert Counter(s.site.mechanism for s in plan.slots if s.arm == "targeted") == dict.fromkeys(
        "012", 10
    )
    assert Counter(s.site.family for s in plan.slots) == dict.fromkeys(DEVELOPMENT, 20)
    for slot in plan.slots:
        if slot.arm == "targeted":
            assert (
                int(slot.site.mechanism) == (DEVELOPMENT.index(slot.site.family) + slot.index) % 3
            )
    for arm in ("targeted", "uniform"):
        assert len({s.site.key for s in plan.slots if s.arm == arm}) == 30
    with pytest.raises(ValueError):
        allocate(
            report, tuple(s for s in sites() if s.family != DEVELOPMENT[2] or s.mechanism != "0")
        )
    with pytest.raises(ValueError):
        allocate(report, (*sites(), replace(sites()[0], role="sealed")))
    with pytest.raises(ValueError):
        allocate(report, (*sites(), sites()[0]))


@pytest.mark.parametrize(
    ("stage", "reason"),
    (("C06", "transfer_solved"), ("C03", "unchanged_behavior"), ("C05", "failed_reference")),
)
def test_unsupported_exclusion_cannot_complete_with_no_predecessors(stage, reason):
    plan = allocate(profile(), sites())
    spent = c.Spent(1, 2, 0)
    exclusions = {
        s.site.key: c.Exclusion(
            plan.study, s.site.key, s.site.key, stage, reason, "witness-" + s.site.key, spent
        )
        for s in plan.slots
    }
    rows = tuple(
        c.Receipt(s, s.site.key, None, spent, rejection=exclusions[s.site.key].key)
        for s in plan.slots
    )
    with pytest.raises(ValueError):
        c.compare(plan, rows, rejected=exclusions)


def test_bare_candidates_and_untrusted_exclusions_cannot_complete():
    plan = allocate(profile(), sites())
    for spent in (c.Spent(0, 0, 0), c.Spent(1, 2, 0)):
        raw = tuple(c.Receipt(s, s.site.key, None, spent) for s in plan.slots)
        with pytest.raises(ValueError):
            c.compare(plan, raw)
    valid, registry = controlled(plan)
    parent = valid[0].slot.site.key
    key = next(
        s.site.key
        for s in plan.slots
        if s.site.key != parent and s.site.family == valid[0].slot.site.family
    )
    spent = replace(spent, start_ms=registry[key].spent.start_ms)
    decision = c.Exclusion(
        plan.study,
        key,
        key,
        "C03",
        "duplicate_starter",
        "witness" + key,
        spent,
        registry[parent].binding.starter,
        registry[key].binding.reference_files,
    )
    rows = tuple(
        c.Receipt(s, s.site.key, None, spent, rejection=decision.key) if s.site.key == key else r
        for r, s in zip(valid, plan.slots, strict=True)
    )
    del registry[key]
    with pytest.raises(ValueError):
        c.compare(plan, rows, rejected={key: decision}, qualified=registry)
    # A genuine duplicate converges from two different green files by one registered edit each.
    report = profile()
    mechanisms = c.feedback(report).mechanisms
    pool = []
    for i, family in enumerate(DEVELOPMENT):
        for j, m in enumerate(mechanisms):
            for k in range(3 + int(i == j)):
                site = next(
                    s
                    for s in sites()
                    if s.family == family
                    and s.mechanism == m
                    and s not in pool
                    and s.source not in ("src0", "src1")
                )
                if i == j == 0 and k < 2:
                    source = f"twin{k}"
                    files = green(source)
                    pos = files["a.py"].index("<" + str(k + 1))
                    site = replace(
                        site,
                        source=source,
                        tree=c.digest(files),
                        spans=(("a.py", 1, pos, 1, pos + 1),),
                    )
                pool.append(site)
    plan = allocate(report, pool)
    valid, registry = controlled(plan)
    parent, key = dict.fromkeys(s.site.key for s in plan.slots if s.site.source.startswith("twin"))
    duplicate = registry.pop(key)
    assert registry[parent].binding.starter == duplicate.binding.starter
    spent = replace(spent, start_ms=duplicate.spent.start_ms)
    decision = c.Exclusion(
        plan.study,
        key,
        key,
        "C03",
        "duplicate_starter",
        "proof",
        spent,
        duplicate.binding.starter,
        duplicate.binding.reference_files,
    )
    rows = tuple(
        c.Receipt(r.slot, key, None, spent, rejection=decision.key) if r.slot.site.key == key else r
        for r in valid
    )
    result = c.compare(plan, rows, rejected={key: decision}, qualified=registry)
    assert result.complete and result.unique == len(registry)
    with pytest.raises(ValueError):
        c.compare(plan, rows, qualified=registry)
    for bad in (
        replace(decision, reason="timeout"),
        replace(decision, reference_files=()),
        replace(decision, reference_files=registry[parent].binding.reference_files),
        replace(decision, study="other"),
        replace(decision, candidate="other"),
        replace(decision, witness=""),
        replace(decision, starter="unverified"),
        replace(decision, spent=c.Spent(0, 0, 0)),
        replace(decision, spent=replace(spent, start_ms=0)),
    ):
        with pytest.raises(ValueError):
            c.compare(
                plan,
                tuple(
                    replace(r, rejection=bad.key, spent=bad.spent) if r.slot.site.key == key else r
                    for r in rows
                ),
                rejected={key: bad},
                qualified=registry,
            )


def test_one_control_cannot_qualify_or_create_two_outcomes_per_site():
    plan = allocate(profile(), sites())
    single = c.Spent(2, 2, 0, 1, (c.Evaluation(1, (1,) * 4, 5),) * 2, 512)
    bogus = tuple(c.Receipt(s, s.arm + s.site.key, s.arm + s.site.key, single) for s in plan.slots)
    assert len({r.slot.site.key for r in bogus}) < 60
    with pytest.raises(ValueError):
        c.compare(plan, bogus)
    with pytest.raises(ValueError):
        c.compare(plan, bogus[:1])


def site_controls(site, n, survive, starter):
    lock, panels = control_fixture(site.key, survive=survive)
    variants = dict(lock.variants, reference=site.tree, starter=starter)
    witnesses = dict(lock.witnesses)
    for role in ("mask1", "mask2"):
        del variants[role], witnesses[role]
    controls = [replace(p, variant=site.tree) for p in panels[:2]] + [
        replace(p, variant=starter) if p.variant == lock.variants["starter"] else p
        for p in panels[2:14]
    ]
    for i in range(1, 2**n - 1):
        role = f"mask{i}"
        variant = lock.task + role
        variants[role] = variant
        witnesses[role] = lock.witnesses["mask1"]
        for p in panels[14:16]:
            authority = variant + str(p.repeat)
            actual = tuple(
                dict(value, nonce=authority + "/" + case)
                for value, case in zip(p.actual, p.cases, strict=True)
            )
            controls.append(
                replace(
                    p,
                    variant=variant,
                    authority=authority,
                    actual=actual,
                    startup=authority + "startup",
                )
            )
    controls.extend(panels[18:])
    return replace(lock, units=n, dependency=n > 1, variants=variants, witnesses=witnesses), tuple(
        controls
    )


def content(task, family, identity):
    before = f"x='before_{identity}'"
    after = f"x='after_{identity}'"
    return c.partition.Content(
        task, family, "development", sources=(before,), repairs=((before, after),)
    )


def evaluation(p, start):
    names = ("public", "native", "proxy", "qualification", "challenge")
    stages = tuple(
        c.Stage(
            name,
            p.authority,
            60000 if name == "public" else 180000,
            tuple(f"{p.authority}/{name}/{i}" for i in range(2 if name == "proxy" else 1)),
            start + (0, 60000, 240000, 420000, 600000)[names.index(name)],
        )
        for name in names
    )
    return c.Evaluation(60000, (180000,) * 4, 960000, p.authority, stages)


def matrix(files, paths):
    """Project two executions with path-ordered identities independent of file names."""
    mod = c.coupling
    selected = {u.path: u for u in mod.sites(files) if u.after == "1"}
    units = tuple(selected[path] for path in paths)
    cases = tuple(mod.Case(c.digest(files), "projection:" + c.digest("fixture"), x) for x in (1, 2))
    executions = []
    for case in cases:
        calls = []
        for i, (producer, consumer) in enumerate(zip(units[:-1], units[1:], strict=True)):
            token = c.digest([case.key, i])
            value = case.value * 10 ** (i + 1)
            calls.append(
                dict(
                    caller=consumer.symbol,
                    callee=producer.symbol,
                    line=3,
                    column=11,
                    producer=producer.key,
                    consumer=consumer.key,
                    produced=value,
                    consumed=value,
                    token=token,
                    source=token,
                    same=True,
                    **multiplication(i),
                    producer_lines=[2 + i],
                    consumer_lines=[3],
                )
            )
        executions.append(mod.Execution(case.key, ["trace", case.value], tuple(calls)))
    executions = tuple(executions)
    flows = tuple(
        mod.Flow(
            c.digest(files),
            case.test,
            c.digest(case.value),
            call["caller"],
            call["callee"],
            call["line"],
            call["column"],
            call["producer"],
            call["consumer"],
            call["token"],
            call["source"],
            call["produced"],
            call["consumed"],
            execution.receipt,
        )
        for case, execution in zip(cases, executions, strict=True)
        for call in execution.calls
    )
    ep = mod.Endpoint(c.digest(3), 3 * 10 ** len(units), c.digest(0), 0)
    reg = mod.PathRegistration(
        files, units, flows, ep, cases, executions, ("locked/check.py::algorithm",)
    )
    variants = mod.interventions(
        files, units, flows, cases=cases, executions=executions, native=reg.native
    )
    runs = tuple(simulated_run(mod, v, units, 3 * 10 ** v.mask.bit_count()) for v in variants)
    obs = tuple(
        mod.Observation(
            v.mask, v.tree, ep.witness, r.raw[0][0], ep.preserve, 0, v.path, mod.panel_id(r.raw)
        )
        for v, r in zip(variants, runs, strict=True)
    )
    return c.Dependency(reg, obs, runs)


def graded_matrix(lock, panels, dep):
    ep = dep.registration.endpoint
    variants = dict(lock.variants)
    for obs in dep.observations[1:-1]:
        variants[f"mask{obs.mask}"] = obs.tree
    role = {tree: key for key, tree in lock.variants.items()}
    results = {obs.tree: obs.actual for obs in dep.observations}
    seal = replace(
        lock.seal,
        witness=ep.witness,
        invalid_approval=replace(lock.seal.invalid_approval, witness=ep.witness),
    )
    expected = (*lock.expected[:3], dict(kind="int", value=ep.expected), lock.expected[4])
    lock = replace(
        lock,
        variants=variants,
        expected=expected,
        expected_peer=expected,
        exceptions=(),
        exceptions_peer=(),
        witnesses=dict.fromkeys(lock.witnesses, ep.witness),
        seal=seal,
        challenge=(ep.witness, ep.preserve),
    )
    output = []
    for p in panels:
        tree = variants[role[p.variant]]
        value = results.get(tree, ep.expected if p.actual[3]["kind"] == "exception" else 0)
        actual = (
            *p.actual[:3],
            dict(nonce=p.authority + "/" + ep.witness, kind="int", value=value),
            dict(nonce=p.authority + "/" + ep.preserve, kind="int", value=0),
        )
        output.append(
            replace(
                p,
                variant=tree,
                cases=(*p.cases[:3], ep.witness, ep.preserve),
                actual=actual,
                expected=expected,
            )
        )
    return lock, tuple(output)


def controlled(plan, *, known=(), survive=False, override=None, boundary="<="):
    rows = []
    registry = {}
    for s in plan.slots:
        key = s.site.key
        units = tuple(zip(s.site.spans, s.site.operators, strict=True))
        reference = green(s.site.source)
        starter = dict(reference)
        repairs = []
        for span, operator in units:
            path = span[0]
            starter[path] = (
                starter[path].replace("* 10", "* 1")
                if operator == "unit:1"
                else starter[path]
                .replace("<=", "TEMP")
                .replace("<", boundary)
                .replace("TEMP", "<=")
            )
            repairs.append((starter[path], reference[path]))
        lock, panels = site_controls(s.site, override or len(units), survive, c.digest(starter))
        dep = None
        if len(units) > 1 and override is None:
            dep = matrix(reference, (span[0] for span, _ in units))
            lock, panels = graded_matrix(lock, panels, dep)
        cluster = key
        item = c.partition.Content(
            lock.task,
            s.site.family,
            "development",
            sources=tuple(pair[0] for pair in repairs),
            repairs=tuple(repairs),
            parents=("old",) if key in known else (),
        )
        start = registry[key].spent.start_ms if key in registry else len(registry) * 24000000
        checks = tuple(evaluation(p, start + 780000 * i) for i, p in enumerate(panels))
        spent = c.Spent(
            100, 780000 * len(panels), 0, len(lock.variants), checks, 256 * 1024, start_ms=start
        )
        binding = c.ControlBinding(
            s.site.registration,
            "D" if len(units) > 1 else "B",
            units,
            lock.variants["starter"],
            c.qualification_key(lock, panels),
            tuple(sorted(reference.items())),
            c.content_key(
                s.site.registration, lock.variants["starter"], s.site.tree, cluster, item
            ),
        )
        evidence = c.Qualification(
            plan.study,
            key,
            cluster,
            lock,
            panels,
            spent,
            binding,
            item,
            dep,
        )
        registry[key] = evidence
        rows.append(c.Receipt(s, lock.task, cluster, spent, qualification=evidence.key))
    return tuple(rows), registry


def rejected_survivor(rows, registry, key, retired):
    failed = replace(
        retired,
        cluster=None,
        binding=replace(
            retired.binding,
            content_key=c.content_key(
                retired.binding.registration,
                retired.binding.starter,
                retired.lock.variants["reference"],
                None,
                retired.content,
            ),
        ),
    )
    decision = c.Exclusion(
        failed.study,
        key,
        failed.lock.task,
        "C05",
        "surviving_control",
        failed.key,
        failed.spent,
        failed.binding.starter,
    )
    changed = tuple(
        replace(r, cluster=None, qualification=None, rejection=decision.key)
        if r.slot.site.key == key
        else r
        for r in rows
    )
    return changed, {**registry, key: failed}, {key: decision}


def test_surviving_control_retires_one_site_and_preserves_the_measured_work():
    plan = allocate(profile(), sites())
    rows, registry = controlled(plan)
    _, retired = controlled(plan, survive=True)
    key = next(k for k in registry if sum(r.slot.site.key == k for r in rows) == 2)
    before = c.compare(plan, rows, qualified=registry)
    mixed, evidence, excluded = rejected_survivor(rows, registry, key, retired[key])
    report = c.compare(plan, mixed, qualified=evidence, rejected=excluded)
    assert report.complete and report.attempted == 30 and report.unique == before.unique - 1
    assert report.novel == {"targeted": 29, "uniform": 29}
    assert report.costs == before.costs and report.physical_costs == before.physical_costs
    # A terminal C05 refusal cannot be required to generate a C06 novelty projection.
    terminal = replace(
        evidence[key], content=None, binding=replace(evidence[key].binding, content_key=None)
    )
    assert (
        c.compare(plan, mixed, qualified={**evidence, key: terminal}, rejected=excluded) == report
    )
    for bad in (registry[key], replace(evidence[key], panels=evidence[key].panels[:-1])):
        with pytest.raises(ValueError):
            c.compare(plan, mixed, qualified={**evidence, key: bad}, rejected=excluded)
    with pytest.raises(ValueError):
        c.compare(plan, mixed, qualified=evidence)
    with pytest.raises(ValueError):
        c.compare(plan, mixed, rejected=excluded)
    history = allocate(profile(), sites(), exposed=(retired[key].lock.variants["alternate"],))
    fresh, registry = controlled(history)
    _, retired = controlled(history, survive=True)
    mixed, evidence, excluded = rejected_survivor(fresh, registry, key, retired[key])
    with pytest.raises(ValueError, match="challenge"):
        c.compare(history, mixed, qualified=evidence, rejected=excluded)


def test_ordered_qualification_identity():
    from experiments.full_application_rl.v13 import verification

    lock, panels = control_fixture("order")
    item = {"kind": "int", "value": 1}

    def result(order):
        value = {"kind": "record", "value": {k: item for k in order}}
        nested = {"kind": "list", "value": [value]}
        panel = replace(panels[0], expected=(nested, *panels[0].expected[1:]))
        return c.Qualification("s", "k", "g", lock, (panel, *panels[1:]))

    a, b = result("ab"), result("ba")
    assert a.key != b.key
    assert a.key == verification.qualification_key(lock, a.panels)
    assert b.key == verification.qualification_key(lock, b.panels)


def test_verify_full_c05_matrix_and_tied_site_resolution():
    plan = allocate(profile(), sites())
    rows, registry = controlled(plan)
    first = rows[0]
    key = first.slot.site.key
    ev = registry[key]
    with pytest.raises(ValueError):
        c.compare(plan, rows)
    for invalid in (
        replace(ev, study="foreign"),
        replace(ev, site="foreign"),
        replace(ev, panels=ev.panels[:-2]),
        replace(ev, panels=ev.panels[::-1]),
        replace(ev, panels=(ev.panels[0],) * len(ev.panels)),
    ):
        with pytest.raises(ValueError):
            c.compare(plan, (replace(first, qualification=invalid.key),), qualified={key: invalid})
    with pytest.raises(ValueError):
        c.compare(plan, (replace(first, cluster=None, qualification=None),), qualified=registry)
    survivors, failed = controlled(plan, survive=True)
    with pytest.raises(ValueError):
        c.compare(plan, survivors[:1], qualified=failed)
    repeated = next(
        i for i, row in enumerate(rows) if row.slot.site.key in {p.slot.site.key for p in rows[:i]}
    )
    r = rows[repeated]
    for bad in (
        replace(r, cluster="other"),
        replace(r, candidate="other"),
        replace(r, qualification="other"),
        replace(r, cluster=None, qualification=None),
    ):
        with pytest.raises(ValueError):
            c.compare(plan, (*rows[:repeated], bad), qualified=registry)
    unrelated = rows[1]
    with pytest.raises(ValueError):
        c.compare(
            plan,
            (
                first,
                replace(unrelated, candidate=first.candidate, cluster=None, qualification=None),
            ),
            qualified=registry,
        )


@pytest.mark.parametrize(("role", "field"), (("unseen", "invalid"), ("alternate", "valid")))
def test_sealed_variants_cannot_cross_sites_or_history(role, field):
    report = profile()
    plan = allocate(report, sites())
    rows, registry = controlled(plan)
    first, second = list(registry.values())[:2]
    old = second.lock.variants[role]
    collision = first.lock.variants[role]
    seal = second.lock.seal
    approval = field + "_approval"
    seal = replace(
        seal, **{field: collision, approval: replace(getattr(seal, approval), variant=collision)}
    )
    lock = replace(second.lock, seal=seal, variants={**second.lock.variants, role: collision})
    panels = tuple(replace(p, variant=collision) if p.variant == old else p for p in second.panels)
    assert c.qualify(lock, panels) == "killed"
    key = c.qualification_key(lock, panels)
    registry[second.site] = replace(
        second, lock=lock, panels=panels, binding=replace(second.binding, control=key)
    )
    rows = tuple(
        replace(r, qualification=key) if r.slot.site.key == second.site else r for r in rows
    )
    with pytest.raises(ValueError):
        c.compare(plan, rows, qualified=registry)
    history = allocate(report, sites(), exposed=(collision,))
    fresh, registry = controlled(history)
    with pytest.raises(ValueError):
        c.compare(history, fresh, qualified=registry)


def test_prior_is_not_visible_to_generation():
    prior = (replace(content("other", "family", "canary"), role="sealed", issue="private-string"),)
    plan = allocate(profile(), sites(), prior=prior)
    assert "private-string" not in repr(plan) and "canary" not in repr(plan)
    rows, registry = controlled(plan)
    with pytest.raises(ValueError):
        c.compare(plan, rows, qualified=registry)
    with pytest.raises(ValueError):
        c.compare(plan, rows, qualified=registry, prior=(replace(prior[0], issue="other"),))
    assert c.compare(plan, rows, qualified=registry, prior=prior).complete


@pytest.mark.parametrize("bad", ["+", "!="])
def test_registered_boundary_must_flip_strictness_only(bad):
    plan = allocate(profile(), sites())
    rows, registry = controlled(plan, boundary=bad)
    with pytest.raises(ValueError):
        c.compare(plan, rows[:1], qualified=registry)


def test_common_unchanged_function_is_not_a_novelty_edge(monkeypatch):
    old = green
    monkeypatch.setitem(
        globals(),
        "green",
        lambda source: {k: v + "def timer(): return 1\n" for k, v in old(source).items()},
    )
    plan = allocate(profile(), sites())
    rows, registry = controlled(plan)
    assert c.compare(plan, rows, qualified=registry).unique == len(registry)


def test_prior_changed_clone_survives_unrelated_file_differences():
    report = profile()
    _, reg = controlled(allocate(report, sites()))
    first = next(iter(reg.values()))
    before, fixed = first.content.repairs[0]

    def sibling(source):
        return source.split("def scale(")[0] + "def unrelated(): return 222\n"

    old = replace(
        first.content,
        task="prior",
        sources=(sibling(before),),
        repairs=((sibling(before), sibling(fixed)),),
    )
    plan = allocate(report, sites(), prior=(old,))
    rows, registry = controlled(plan)
    assert c.compare(plan, rows, qualified=registry, prior=(old,)).unique == len(registry) - 1


def test_empty_or_substituted_content_cannot_supply_novelty():
    plan = allocate(profile(), sites())
    rows, registry = controlled(plan)
    first, other = list(registry.values())[:2]
    original = first.content
    for bad in (
        replace(original, sources=("",), repairs=(("", ""),)),
        replace(original, sources=other.content.sources, repairs=other.content.repairs),
        replace(original, sources=other.content.sources),
        replace(original, repairs=other.content.repairs),
        replace(original, repairs=((original.sources[0], original.sources[0]),)),
        replace(original, parents=("other",)),
    ):
        with pytest.raises(ValueError):
            c.compare(plan, rows[:1], qualified={first.site: replace(first, content=bad)})
        if bad.sources != original.sources or bad.repairs != original.repairs:
            signed = replace(
                first.binding,
                content_key=c.content_key(
                    first.binding.registration,
                    first.binding.starter,
                    first.lock.variants["reference"],
                    first.cluster,
                    bad,
                ),
            )
            with pytest.raises(ValueError):
                c.compare(
                    plan,
                    rows[:1],
                    qualified={first.site: replace(first, content=bad, binding=signed)},
                )
    # Another well-formed AST edit at the same byte span still has the wrong tree.
    before, fixed = original.repairs[0]
    stale = before.replace("<=", ">")
    changed = replace(original, sources=(stale,), repairs=((stale, fixed),))
    signed = replace(
        first.binding,
        content_key=c.content_key(
            first.binding.registration,
            first.binding.starter,
            first.lock.variants["reference"],
            first.cluster,
            changed,
        ),
    )
    with pytest.raises(ValueError, match="graded starter"):
        c.compare(
            plan, rows[:1], qualified={first.site: replace(first, content=changed, binding=signed)}
        )


def test_joint_graph_defeats_clone_and_transitive_bridge():
    from experiments.full_application_rl.v13 import partition as p

    _, preview = controlled(allocate(profile(), sites()))
    old = replace(next(iter(preview.values())).content, task="old")
    clone = replace(old, task="other")
    assert p.cluster([old]).components["old"] != p.cluster([old, clone]).components["other"]
    with pytest.raises(ValueError):
        allocate(profile(), sites(), prior=(p.cluster([old]).components["old"],))
    plan = allocate(profile(), sites(), prior=(old,))
    rows, registry = controlled(plan)
    keys = tuple(dict.fromkeys(r.slot.site.key for r in rows))[:3]
    current = [registry[k].content for k in keys]
    a, b, d = current
    changed = (
        replace(a, sources=old.sources, repairs=old.repairs),
        replace(b, parents=(a.task,)),
        replace(d, parents=(b.task,)),
    )
    for k, content in zip(keys, changed, strict=True):
        ev = registry[k]
        binding = replace(
            ev.binding,
            content_key=c.content_key(
                ev.binding.registration,
                ev.binding.starter,
                ev.lock.variants["reference"],
                ev.cluster,
                content,
            ),
        )
        registry[k] = replace(ev, content=content, binding=binding)
    result = c.compare(plan, rows, qualified=registry, prior=(old,))
    assert result.unique == len(registry) - 3 and result.complete


def test_pair_receipts_and_stop_without_replenishment():
    prior = (content("old", DEVELOPMENT[0], "old"),)
    plan = allocate(profile(), sites(), prior=prior)
    shared = sorted(
        {s.site.key for s in plan.slots if s.arm == "targeted"}
        & {s.site.key for s in plan.slots if s.arm == "uniform"}
    )
    receipts, registry = controlled(plan, known=shared[:3])

    def compare(rows):
        return c.compare(plan, rows, qualified=registry, prior=prior)

    result = compare(receipts)
    assert (
        result.complete
        and result.attempted == 30
        and result.novel == {"targeted": 27, "uniform": 27}
    )
    assert result.overlap > 0 and result.difference == 0
    assert result.unique == 60 - len(shared) - 3
    assert not compare(receipts[:-1]).complete
    missing = replace(
        receipts[3], candidate=None, cluster=None, missing="no_result", qualification=None
    )
    partial = {key: ev for key, ev in registry.items() if key != missing.slot.site.key}
    assert c.compare(plan, (*receipts[:3], missing), qualified=partial, prior=prior).attempted == 2
    with pytest.raises(ValueError):
        c.compare(plan, (*receipts[:3], missing, *receipts[4:]), qualified=partial, prior=prior)
    for wrong in (
        replace(receipts[0], slot=plan.slots[1]),
        replace(receipts[0], spent=c.Spent(1, 2, 0, variants=16)),
    ):
        with pytest.raises(ValueError):
            compare((wrong,))
    assert plan == allocate(profile(), sites(), prior=prior)


@pytest.mark.parametrize("invalid", [True, 1.0])
@pytest.mark.parametrize("source", ["truth", "executable"])
def test_localization_validates_raw_points_before_deduplication(source, invalid):
    valid = ("mod.py", 1)
    alias = ("mod.py", invalid)
    for raw in ([alias], [valid, alias], [alias, valid]):
        truth, executable = (raw, [valid]) if source == "truth" else ([valid], raw)
        with pytest.raises(ValueError):
            c.localize([("mod.py", 1, 1)], iter(truth), iter(executable))
    assert c.localize([("mod.py", 1, 1)], [valid, valid], [valid]).precision == 1


def test_observable_workflow():
    predicted = (("a", 2, 3), ("a", 3, 3), ("b", 2, 2))
    truth = {("a", 2), ("b", 1)}
    executable = {(p, i) for p in ("a", "b") for i in range(1, 6)}
    report = c.localize(predicted, truth, executable)
    assert (report.precision, report.recall) == (Fraction(1, 3), Fraction(1, 2))
    assert (report.whole_precision, report.whole_recall) == (Fraction(1, 5), 1)
    assert report.hit1 and not report.exact
    late = c.localize(predicted, truth, executable, before_edit=False)
    assert late.precision == late.recall == late.whole_recall == 0 and not late.hit1
    assert c.insertion_anchor(4, {1, 3, 6}) == 3
    assert c.insertion_anchor(1, {2, 3}) == 2
    with pytest.raises(ValueError):
        c.insertion_anchor(4, set())


def test_test_backed_teacher():
    cells = scheduled("census", tasks(True), "census")
    draws = []
    for cell in cells:
        row = grade(cell, 2 if cell.policy == "Astra" else 3)
        task = cell.task.task
        if cell.policy == "Astra" and task in ("id-1", "id-2", "id-3", "id-4"):
            if cell.draw == (2 if task == "id-3" else 0):
                proof = c.Probe(
                    "p",
                    cell.seed,
                    2,
                    "final",
                    True,
                    True,
                    True,
                    starter_failed=True,
                    unchanged_since=True,
                )
                if task == "id-4":
                    proof = replace(proof, policy=False)
                pre = (
                    c.Probe(
                        "p",
                        cell.seed,
                        0,
                        cell.task.tree,
                        False,
                        True,
                        True,
                        starter_failed=True,
                        unchanged_since=True,
                    ),
                )
                row = replace(
                    row,
                    submitted="final",
                    first_edit=1,
                    actions=4,
                    probes=(*pre, proof) if task == "id-2" else (proof,),
                )
        draws.append(row)
    report = observed(cells, draws)
    assert c.sft_targets(report) == ("id-1", "id-2")
    assert report.by_task["id-2", "Astra", "main"].compliant == 1
    assert report.by_task["id-1", "Astra", "main"].compliant == 0
    assert not c.sft_targets(observed(cells, draws[1:]))


@pytest.mark.parametrize("after_reset", [False, True])
def test_restore_is_a_recovery_lineage_boundary(after_reset):
    cells = scheduled("study", tasks())
    cell = cells[0]
    starter = cell.task.tree
    prefix = c.Prefix(
        2, "p", result("different"), result("starter"), ("a",), 4, ("b",), ("a",), True, True
    )
    if not after_reset:
        prefix = replace(prefix, actual=prefix.starter)
    tools = ("patch", "restore", "run", "read", "patch", "run", "submit")
    failed = c.Probe("p", cell.seed, 2, starter, False, True, True, True)
    if after_reset:
        # The new edit is unrelated. Only "a" is claimed in the prefix,
        # but its authenticated index identifies the patch before restore.
        prefix = replace(prefix, ordinal=3, executed_edits=())
        tools = ("patch", "restore", "patch", "run", "patch", "run", "submit")
        failed = replace(failed, ordinal=3, tree="unrelated")
    passed = c.Probe("p", cell.seed, 5, "final", True, True, True, True, True)
    row = replace(
        grade(cell),
        submitted="final",
        first_edit=0,
        probes=(failed, passed),
        prefixes=(prefix,),
        actions=7,
        tokens=896,
    )
    trace = trajectory(
        cell.seed,
        starter,
        tools,
        ("partial", starter, failed.tree, failed.tree, "final", "final", "final"),
        row.probes,
    )
    proof = replace(
        controller(cells, [row])[cell.seed],
        trace=trace,
        tools=tools,
        surviving=((0, "a"), (4, "b")),
        generated=(128,) * 7,
    )
    replay = c.Replay(
        "first",
        cell.seed,
        row.request,
        "final",
        tools,
        proof.surviving,
        row.probes,
        proof.grade_key,
        row.prefixes,
        trace,
        proof.submission,
    )
    report = c.recovery_yield(
        [row],
        cells=cells,
        verified={cell.seed: proof},
        replays={cell.seed: (replay, replace(replay, authority="other"))},
    )
    assert report.eligible == report.natural == 0
    if after_reset:
        stale = replace(trace[3].failure, executed=((0, "a"),), finding="executed")
        broken = (*trace[:3], replace(trace[3], failure=stale), *trace[4:])
        with pytest.raises(ValueError):
            c.recovery_yield([row], cells=cells, verified={cell.seed: replace(proof, trace=broken)})


@pytest.mark.parametrize("status", ["failed", "infrastructure", "abandoned"])
def test_losing_edited_failure_cannot_be_dropped_from_recovery(status):
    cells = scheduled("study", tasks())
    win, success, replays = recovery_episode(cells, cells[0], "wrong", "starter")
    cell = next(x for x in cells if x.task != cells[0].task)
    lost, proof, _ = recovery_episode(
        cells, cell, "wrong", "starter", "failed" if status == "abandoned" else status
    )
    if status == "abandoned":
        lost = replace(lost, submitted=None, actions=3, tokens=384, probes=lost.probes[:1])
        proof = replace(
            proof,
            draw=lost,
            terminal="no_submit",
            tree="partial",
            trace=proof.trace[:3],
            tools=proof.tools[:3],
            generated=proof.generated[:3],
            surviving=((1, "a"),),
            results=tuple(r for r in proof.results if r.tree != "final"),
            grades=tuple(replace(g, tree="partial", public=(("p", False),)) for g in proof.grades),
        )

    def score(failed, terminal, *, complete, reverse=False, summary=False):
        others = (
            tuple(grade(d) for d in cells if d.seed not in {win.seed, failed.seed})
            if complete
            else ()
        )
        verified = {**controller(cells, others), win.seed: success, failed.seed: terminal}
        rows = (win, failed, *others)
        rows = rows[::-1] if reverse else rows
        if summary:
            return c.summarize(cells, rows, verified=verified, replays={win.seed: replays})
        return c.recovery_yield(rows, cells=cells, verified=verified, replays={win.seed: replays})

    full = score(lost, proof, complete=True)
    assert full.eligible == 2 and full.natural == 1
    assert full.fraction == (None if status == "infrastructure" else Fraction(1, 2))
    absent = replace(lost, prefixes=())
    emptied = replace(lost, prefixes=(replace(lost.prefixes[0], executed_edits=()),))
    for row in (absent, emptied):
        for reverse in (False, True):
            for complete in (True, False):
                with pytest.raises(ValueError):
                    score(row, replace(proof, draw=row), complete=complete, reverse=reverse)
            with pytest.raises(ValueError):
                score(row, replace(proof, draw=row), complete=False, reverse=reverse, summary=True)


def test_each_edited_failure_requires_coverage_even_if_probe_and_tree_repeat():
    cells = scheduled("study", tasks())
    row, proof, _ = recovery_episode(cells, cells[0], "wrong", "starter", "failed")
    first, ok = row.probes
    second = replace(first, ordinal=3)
    first_failure = row.prefixes[0]
    other_failure = replace(first_failure, ordinal=3)
    repeated = replace(row, probes=(first, second, ok), prefixes=(first_failure, other_failure))
    tools = (*proof.tools[:3], "run", *proof.tools[4:])
    trace = trajectory(
        row.seed, proof.initial, tools, tuple(step.after for step in proof.trace), repeated.probes
    )
    extended = replace(proof, draw=repeated, tools=tools, trace=trace)

    def score(prefixes):
        attempt = replace(repeated, prefixes=prefixes)
        return c.recovery_yield(
            [attempt], cells=cells, verified={row.seed: replace(extended, draw=attempt)}
        )

    assert score(repeated.prefixes).eligible == 1
    assert score(repeated.prefixes[::-1]).eligible == 1
    for incomplete in ((first_failure,), (other_failure,), (first_failure, first_failure)):
        with pytest.raises(ValueError):
            score(incomplete)


def test_dynamic_slice_is_mandatory_and_bound_to_the_failed_probe():
    cells = scheduled("study", tasks())
    row, proof, _ = recovery_episode(cells, cells[0], "wrong", "starter", "failed")
    step = proof.trace[2]
    audit = step.failure
    for bad in (
        None,
        replace(audit, receipt=""),
        replace(audit, receipt=proof.submission),
        replace(audit, observation="foreign"),
        replace(audit, finding="no_dependency_edit"),
        replace(audit, executed=()),
        replace(audit, executed=((True, "a"),)),
        replace(audit, executed=((0, "a"),)),
        replace(audit, executed=((4, "a"),)),
        replace(audit, executed=((1, "b"),)),
        replace(audit, executed=((1, "a"), (1, "a"))),
    ):
        trace = (*proof.trace[:2], replace(step, failure=bad), *proof.trace[3:])
        with pytest.raises(ValueError):
            c.recovery_yield([row], cells=cells, verified={row.seed: replace(proof, trace=trace)})
    # Removing both the failed prefix and its corresponding audit is also invalid.
    absent = replace(row, prefixes=())
    trace = (*proof.trace[:2], replace(step, failure=None), *proof.trace[3:])
    with pytest.raises(ValueError):
        c.recovery_yield(
            [absent], cells=cells, verified={row.seed: replace(proof, draw=absent, trace=trace)}
        )


def test_missing_recovery_preserves_authenticated_denominator_only():
    cells = scheduled("study", tasks())
    cell = cells[0]
    prefix = c.Prefix(
        2, "p", result("different"), result("starter"), ("a",), 4, ("b",), ("a",), True, True
    )
    failed = c.Probe("p", cell.seed, 2, "partial", False, True, True, True)
    row = replace(grade(cell), submitted="partial", probes=(failed,), prefixes=(prefix,))
    proof = controller(cells, [row])[cell.seed]
    lost = replace(row, reward=None, reason="infrastructure")
    verified = {cell.seed: replace(proof, draw=lost, grades=())}
    direct = c.recovery_yield([lost], cells=cells, verified=verified)
    summary = c.summarize(cells, [lost], verified=verified).by_task[
        cell.task.task, cell.policy, cell.arm
    ]
    assert direct.eligible == summary.recovery.eligible == 1
    assert not direct.natural and direct.fraction is None and summary.recovery.fraction is None
    assert summary.completed == 0 and not summary.compliant
    assert direct.unresolved == 450 and summary.recovery.unresolved == 5
    negative = replace(row, reward=0)
    terminal = controller(cells, [negative])[cell.seed]
    terminal = replace(
        terminal, grades=tuple(replace(g, public=(("p", False),)) for g in terminal.grades)
    )
    incomplete = c.recovery_yield((negative,), cells=cells, verified={negative.seed: terminal})
    assert incomplete.eligible == 1 and incomplete.unresolved == 449 and incomplete.fraction is None
    complete = (negative, *map(grade, cells[1:]))
    proofs = controller(cells, complete)
    proofs[negative.seed] = terminal
    full = c.recovery_yield(complete, cells=cells, verified=proofs)
    assert full.eligible == 1 and full.unresolved == 0 and full.fraction == 0
    unknown = c.recovery_yield([lost], cells=cells)
    assert unknown.eligible == 0 and unknown.unresolved == 450 and unknown.fraction is None
    with pytest.raises(ValueError):
        c.recovery_yield([lost], cells=cells, verified={cell.seed: proof})


def test_recovery_yield():
    assert c.recovery_yield(()).fraction is None
    regressed = c.Probe("regression", "e", 2, "broken", False, True, True, False)
    abandoned = c.Draw(
        "e",
        "r",
        0,
        first_edit=1,
        actions=3,
        probes=(regressed,),
        prefixes=(
            c.Prefix(
                2, "regression", result("wrong"), result("right"), ("a",), 3, (), (), False, False
            ),
        ),
    )
    assert c.recovery_yield((abandoned,)).eligible == 1
    assert c.recovery_yield((abandoned,)).fraction == 0
    cells = scheduled("study", tasks())
    cell = cells[0]
    prefix = c.Prefix(
        2, "p", result("wrong"), result("starter"), ("a",), 4, ("b",), ("a",), True, True
    )
    passing = c.Probe(
        "p", cell.seed, 5, "final", True, True, True, starter_failed=True, unchanged_since=True
    )
    failing = c.Probe(
        "p", cell.seed, 2, "partial", False, True, True, starter_failed=True, unchanged_since=True
    )
    row = c.Draw(
        cell.seed,
        "r",
        1,
        submitted="final",
        first_edit=1,
        probes=(failing, passing),
        prefixes=(prefix,),
        actions=7,
        elapsed_ms=5000,
        tokens=896,
        nanodollars=1700,
    )
    trace = trajectory(
        row.seed,
        cell.task.tree,
        ("read", "patch", "run", "read", "patch", "run", "submit"),
        (cell.task.tree, "partial", "partial", "partial", "final", "final", "final"),
        row.probes,
    )
    original = c.Terminal(
        cell.contract,
        row,
        cell.task.tree,
        "final",
        "submitted",
        "submission",
        ("read", "patch", "run", "read", "patch", "run", "submit"),
        (128,) * 7,
        (("p", False),),
        tuple(
            c.Grade(
                "g" + str(i),
                i,
                "submission",
                cell.task.task,
                "final",
                "qualification",
                1,
                1,
                (("p", True),),
            )
            for i in (1, 2)
        ),
        trace,
        ((1, "a"), (4, "b")),
    )
    original = with_results(original)
    replay = c.Replay(
        "first",
        cell.seed,
        "r",
        "final",
        ("read", "patch", "run", "read", "patch", "run", "submit"),
        ((1, "a"), (4, "b")),
        (failing, passing),
        original.grade_key,
        (prefix,),
        trace,
        original.submission,
    )
    second = replace(replay, authority="second")

    def recover(item, other=second):
        return c.recovery_yield(
            (item,),
            cells=cells,
            replays={cell.seed: (replay, other)},
            verified={cell.seed: replace(original, draw=item)},
        )

    assert not c.recovery_yield((row,)).natural
    assert not c.recovery_yield((row,), replays={cell.seed: (replay, second)}).natural
    for count in (None, 1, 5, 6, 33):
        with pytest.raises(ValueError):
            recover(replace(row, actions=count))
    assert recover(row).natural == 1
    # Non-graded terminal failures cannot supply verified recovery credit.
    for bad in (replace(row, reason="infrastructure"), replace(row, reason="policy_error")):
        with pytest.raises(ValueError):
            recover(bad)
    contradictory = (replace(failing, tree="final"), passing)
    both = tuple(replace(r, probes=contradictory) for r in (replay, second))
    with pytest.raises(ValueError):
        c.recovery_yield((replace(row, probes=contradictory),), replays={cell.seed: both})
    altered = replace(row, prefixes=(replace(prefix, actual="different"),))
    with pytest.raises(ValueError):
        recover(altered)
    for bad in (
        replace(second, tree="stale"),
        replace(second, request="foreign"),
        replay,
        replace(second, surviving=((1, "a"),)),
        replace(second, grade=""),
    ):
        with pytest.raises(ValueError):
            recover(row, bad)
    for bad in (
        replace(replay, surviving=((1, "a"),)),
        replace(replay, surviving=((1, "a"), (3, "b"))),
        replace(replay, tools=(*replay.tools[:-1], "read")),
        replace(replay, tools=(*replay.tools[:3], "restore", *replay.tools[4:])),
    ):
        with pytest.raises(ValueError):
            c.recovery_yield(
                (row,),
                cells=cells,
                replays={cell.seed: (bad, replace(bad, authority="alt"))},
                verified={cell.seed: original},
            )
    partial = c.Probe("p", cell.seed, 5, "final", True, True, True)
    with pytest.raises(ValueError):
        recover(replace(row, probes=(failing, partial)))
    assert recover(replace(row, resumed=True)).resumed == 1
    assert c.recovery_yield((replace(row, reward=0, submitted=None),)).fraction == 0
    for bad in (
        replace(prefix, reverted_failure=False),
        replace(prefix, retained=()),
        replace(prefix, restored=True),
        replace(prefix, new_edits=("a",)),
    ):
        badrow = replace(row, prefixes=(bad,))
        changed = replace(replay, prefixes=(bad,))
        assert (
            c.recovery_yield(
                (badrow,),
                cells=cells,
                replays={cell.seed: (changed, replace(changed, authority="alt"))},
                verified={cell.seed: replace(original, draw=badrow)},
            ).natural
            == 0
        )
    for bad in (replace(prefix, actual=prefix.starter), replace(prefix, executed_edits=())):
        assert c.recovery_yield((replace(row, prefixes=(bad,)),)).fraction is None


def test_contradictory_proof_and_cross_group_replay():
    cells = scheduled("study", tasks())

    def episode(cell, tree):
        prefix = c.Prefix(
            2, "p", result("wrong"), result("starter"), ("a",), 4, ("b",), ("a",), True, True
        )
        fail = c.Probe("p", cell.seed, 2, tree, False, True, True, True, False)
        ok = c.Probe("p", cell.seed, 5, "final", True, True, True, True, True)
        row = replace(
            grade(cell),
            submitted="final",
            first_edit=1,
            probes=(fail, ok),
            prefixes=(prefix,),
            actions=7,
        )
        a = c.Replay(
            "first",
            cell.seed,
            row.request,
            "final",
            ("read", "patch", "run", "read", "patch", "run", "submit"),
            ((1, "a"), (4, "b")),
            row.probes,
            "grade",
            row.prefixes,
        )
        return row, (a, replace(a, authority="second"))

    a, ar = episode(cells[0], "partial")
    b, br = episode(cells[1], "other")
    duplicates = {a.seed: ar, b.seed: br}
    with pytest.raises(ValueError):
        c.summarize(cells, (a, b), replays=duplicates)
    with pytest.raises(ValueError):
        c.recovery_yield((a, b), replays=duplicates)


def test_rl_requires_independent_replication():
    train = tuple(replace(t, mechanism=str(i % 12)) for i, t in enumerate(tasks(True)))
    first = scheduled("first", train, "census")
    census = observed(first, [grade(d, 3) for d in first])
    replicate = scheduled("second", train, "replication", census=census)
    second = observed(replicate, [grade(d, 5) for d in replicate])
    with pytest.raises(ValueError):
        scheduled(
            "again", train, "replication", policies=c.PolicyLocks(Qwen="other"), census=census
        )
    conflicting = [grade(d, 5) for d in replicate]
    task = replicate[0].task.task
    earlier = next(d for d in first if d.task.task == task and d.draw == 4)
    conflicting[0] = replace(conflicting[0], submitted=grade(earlier).submitted)
    with pytest.raises(ValueError):
        c.rl_targets(census, observed(replicate, conflicting))
    result = c.rl_targets(census, second)
    assert result.meets_floors and result.fraction == 1 and len(result.tasks) == 90
    assert census.by_task["id-0", "Qwen", "main"].interval == c.binomial_interval(3, 8)
    failures = observed(replicate, [grade(d, 1) for d in replicate])
    assert not c.rl_targets(census, failures).tasks
    reused = [grade(d, 4) for d in replicate]
    reused[0] = replace(reused[0], request="req" + first[0].seed)
    with pytest.raises(ValueError):
        c.rl_targets(census, observed(replicate, reused))
    assert c.binomial_interval(0, 8)[0] == 0
    assert 0.369 < c.binomial_interval(0, 8)[1] < 0.370
    assert 0.630 < c.binomial_interval(8, 8)[0] < 0.631


def test_saturation_is_diagnostic_only_and_no_shadow():
    saturated = profile(dict.fromkeys(c.POLICIES, 5))
    with pytest.raises(ValueError):
        allocate(saturated, sites())
    three = tuple(replace(s, invariants=("first", "second")) for s in unit_pool(3))
    plan = allocate(saturated, three)
    assert len(plan.slots) == 30 and {s.arm for s in plan.slots} == {"saturation"}
    rows, registry = controlled(plan)
    assert not c.compare(plan, rows, qualified=registry).complete
    with pytest.raises(ValueError):
        allocate(profile(dict.fromkeys(c.POLICIES, 2)), three)


def test_measurements_require_bound_invocations():
    plan = allocate(profile(), sites())
    rows, registry = controlled(plan)
    i = next(
        i
        for i, row in enumerate(rows)
        if row.slot.site.key in {prev.slot.site.key for prev in rows[:i]}
    )
    r = rows[i]
    spent = r.spent
    for bad in (
        replace(
            spent,
            cpu_ms=0,
            wall_ms=0,
            evaluations=tuple(replace(e, guest_ms=0) for e in spent.evaluations),
        ),
        replace(spent, cpu_ms=spent.cpu_ms + 1),
        replace(spent, wall_ms=1),
    ):
        with pytest.raises(ValueError):
            c.compare(plan, (*rows[:i], replace(r, spent=bad), *rows[i + 1 :]), qualified=registry)
    cost = c.compare(plan, rows, qualified=registry)
    assert cost.physical_costs["cpu_ms"] == spent.cpu_ms * (60 - cost.overlap)


def test_unattainable_wall_times_and_stage_order():
    plan = allocate(profile(), sites())
    rows, registry = controlled(plan)
    compressed = tuple(replace(r, spent=replace(r.spent, wall_ms=180000)) for r in rows)
    bad = {k: replace(ev, spent=replace(ev.spent, wall_ms=180000)) for k, ev in registry.items()}
    with pytest.raises(ValueError):
        c.compare(plan, compressed, qualified=bad)
    first = rows[0]
    ev = registry[first.slot.site.key]

    def reject(items):
        spent = replace(first.spent, evaluations=items)
        with pytest.raises(ValueError):
            c.compare(
                plan, (replace(first, spent=spent),), qualified={ev.site: replace(ev, spent=spent)}
            )

    checks = first.spent.evaluations

    def shift(evaluation, start):
        return replace(
            evaluation,
            stages=tuple(
                replace(stage, start_ms=stage.start_ms - evaluation.stages[0].start_ms + start)
                for stage in evaluation.stages
            ),
        )

    for i in (1, 2, 4, -1):
        changed = list(checks)
        changed[i] = shift(checks[i], checks[0].stages[0].start_ms)
        reject(tuple(changed))
    # Even when all prerequisites hold, two simultaneous proxy gangs exceed W=2.
    changed = list(checks)
    changed[6] = shift(checks[6], checks[4].stages[0].start_ms)
    reject(tuple(changed))
    second = next(i for i, r in enumerate(rows) if r.slot.site.key != ev.site)
    r = rows[second]
    key = r.slot.site.key
    compressed = replace(
        r.spent,
        start_ms=0,
        evaluations=tuple(
            shift(e, e.stages[0].start_ms - r.spent.start_ms) for e in r.spent.evaluations
        ),
    )
    with pytest.raises(ValueError, match="capacity"):
        c.compare(
            plan,
            (*rows[:second], replace(r, spent=compressed)),
            qualified={**registry, key: replace(registry[key], spent=compressed)},
        )


def test_proxy_requires_two_authenticated_guest_slots():
    plan = allocate(profile(), sites())
    rows, registry = controlled(plan)
    first = rows[0]
    ev = registry[first.slot.site.key]
    check = first.spent.evaluations[0]

    def reject(bad):
        spent = replace(first.spent, evaluations=(bad, *first.spent.evaluations[1:]))
        with pytest.raises(ValueError):
            c.compare(
                plan,
                [replace(first, spent=spent)],
                qualified={first.slot.site.key: replace(ev, spent=spent)},
            )

    reject(replace(check, guest_ms=780000))
    reject(replace(check, stages=()))
    proxy = next(s for s in check.stages if s.name == "proxy")
    for bad in (
        replace(proxy, guests=proxy.guests[:1]),
        replace(proxy, guests=proxy.guests[:1] * 2),
        replace(proxy, elapsed_ms=1),
        replace(proxy, authority="foreign"),
    ):
        reject(replace(check, stages=tuple(bad if s == proxy else s for s in check.stages)))


def test_control_caps_and_unmeasured_results():
    plan = allocate(profile(), sites())
    rows, registry = controlled(plan)
    spent = rows[0].spent
    evaluation = spent.evaluations[0]
    result = c.compare(plan, rows, qualified=registry)
    assert result.complete and result.unique == 60 - result.overlap
    assert result.by_family["targeted", DEVELOPMENT[1]] == 10
    for malformed in (
        replace(rows[0].slot, index=False),
        replace(rows[0].slot, caps=replace(rows[0].slot.caps, proposals=True)),
    ):
        with pytest.raises(ValueError):
            c.compare(plan, (replace(rows[0], slot=malformed),), qualified=registry)
    key = rows[0].slot.site.key
    for impossible in (
        replace(spent, cpu_ms=0),
        replace(spent, wall_ms=1),
        replace(spent, evaluations=(replace(evaluation, guest_ms=0), *spent.evaluations[1:])),
    ):
        with pytest.raises(ValueError):
            c.compare(
                plan,
                (replace(rows[0], spent=impossible),),
                qualified={key: replace(registry[key], spent=impossible)},
            )
    for bad in (
        c.Spent(1, 2, 0),
        replace(spent, model_calls=1),
        replace(spent, delta_bytes=256 * 1024 + 1),
        replace(spent, variants=1, evaluations=spent.evaluations[:2]),
        replace(spent, evaluations=spent.evaluations[:-1]),
        replace(spent, evaluations=spent.evaluations[::-1]),
        replace(spent, evaluations=(replace(evaluation, guest_ms=960001), *spent.evaluations[1:])),
    ):
        with pytest.raises(ValueError):
            c.compare(plan, (replace(rows[0], spent=bad),), qualified=registry)
    unknown = replace(rows[0], spent=replace(spent, nanodollars=None))
    key = unknown.slot.site.key
    with pytest.raises(ValueError):
        c.compare(plan, (unknown, *rows[1:]), qualified=registry)
    unknown_rows = tuple(
        replace(r, spent=unknown.spent) if r.slot.site.key == key else r for r in rows
    )
    unknown_cost = {**registry, key: replace(registry[key], spent=unknown.spent)}
    assert not c.compare(plan, unknown_rows, qualified=unknown_cost).complete
    with pytest.raises(ValueError):
        c.compare(
            plan,
            (rows[0], replace(rows[1], candidate=rows[0].candidate, cluster="conflict")),
            qualified=registry,
        )
    altered = replace(plan, prior=(rows[0].cluster,))
    with pytest.raises(ValueError):
        c.compare(altered, rows, qualified=registry)


def test_rehashed_profile_cannot_replace_the_scheduled_roster():
    original = profile()
    for changed in (
        original.tasks[::-1],
        (replace(original.tasks[0], tree="private-tree-2"), *original.tasks[1:]),
    ):
        p = replace(original, tasks=changed)
        modified = replace(
            p,
            decision_lock=c._decision_lock(
                p.study,
                p.kind,
                p.tasks,
                p.complete,
                p.by_task,
                p.lock,
                p.requests,
                p.policies,
                p.consistency,
                p.membership,
            ),
        )
        with pytest.raises(ValueError):
            c.feedback(modified)


def test_refuse_rebound_and_partial_profiles():
    genuine = profile()
    tampered = replace(genuine, tasks=genuine.tasks[:2])
    with pytest.raises(ValueError):
        c.feedback(tampered)
    fake = replace(genuine, study="other")
    with pytest.raises(ValueError):
        allocate(fake, sites())
    modified = replace(
        genuine, by_task={k: replace(s, successes=5) for k, s in genuine.by_task.items()}
    )
    with pytest.raises(ValueError):
        c.feedback(modified)


def test_missing_public_and_foreign_proof():
    cells = scheduled("census", tasks(True), "census")
    target = next(d for d in cells if d.policy == "Astra")
    proof = c.Probe(
        "p", target.seed, 2, "final", True, True, True, starter_failed=True, unchanged_since=True
    )
    for invalid in (
        replace(proof, episode="foreign"),
        replace(proof, tree="old"),
        replace(proof, authenticated=False),
        replace(proof, unchanged_since=False),
        replace(proof, starter_failed=False),
    ):
        draws = [
            replace(grade(d), submitted="final", first_edit=1, actions=4, probes=(invalid,))
            if d == target
            else grade(d)
            for d in cells
        ]
        if invalid.starter_failed is False or invalid.tree == "old" or invalid.episode == "foreign":
            with pytest.raises(ValueError):
                observed(cells, draws)
        else:
            assert c.sft_targets(observed(cells, draws)) == ()
