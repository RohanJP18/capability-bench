"""Supplemental features. No host imports from the pinned histories."""

import copy
import json
import os

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, Reject, h7_trials, key
from experiments.full_application_rl.v13.local_generation_v3 import h7_extra as extra
from tools import lg3_h7_extra as cli


def test_lineage_and_gap_exclusion():
    graph = {"c": ("t", ["b"]), "b": ("t", ["a", "d"]), "a": ("t", ["z"])}
    assert extra.lineage(graph, "a", "c") == ["b", "c"]
    for other in ("x", "c"):
        with pytest.raises(Reject):
            extra.lineage(graph, other, "c")
    with pytest.raises(Reject):
        extra.lineage({"c": ("t", ["b"]), "b": ("t", ["c"])}, "a", "c")
    old = b"unrelated\nfoo\nbar\nbaz\n"
    new = old.replace(b"bar", b"next")
    frozen = old.replace(b"unrelated", b"original")
    assert extra.project(frozen, old, new) == frozen.replace(b"bar", b"next")
    with pytest.raises(Reject):
        extra.project(frozen.replace(b"bar", b"bad"), old, new)
    with pytest.raises(Reject):
        extra.project(frozen * 2, old, new)


def test_roster_three_authentic_positions_and_distinct_objectives():
    assert {r.origin for r in extra.DESIGNS} == {
        "brean/python-pathfinding",
        "msiemens/tinydb",
        "omnilib/aiosqlite",
    }
    assert len(set(r.mechanism for r in extra.DESIGNS)) == len(extra.DESIGNS)
    seen = set()
    for spec in extra.DESIGNS:
        assert len(spec.commits) == len(spec.steps) == len(spec.checks) == 3
        assert all(commit not in seen for commit in spec.commits)
        seen.update(spec.commits)
        assert all("test_" not in step and ".py" not in step for step in spec.steps)


def test_starter_does_not_leak_future_sources_or_native_cases():
    raw = {
        "src/pkg/a.py": b"x",
        "src/pkg/tests/test_a.py": b"private",
        "src/pkg/conftest.py": b"hidden",
        "docs/conf.py": b"irrelevant",
    }
    assert extra.public(raw, ["src/pkg"]) == {"src/pkg/a.py": b"x"}
    with pytest.raises(Reject):
        extra.public({"src/pkg/../a.py": b"x"}, ["src/pkg"])


def fixture():
    stages = []
    for i in range(1, 4):
        roles = extra.roles(i)
        targets = [[f"tests/test_native.py::test_{j}"] for j in range(1, i + 1)]
        controls = {role: str(j) * 64 for j, role in enumerate(roles)}
        stages.append(dict(targets=targets, controls=controls, tests_root="f" * 64))
    manifest = dict(stages=stages, origin="example/db")
    tid = key("h7-extra", manifest)
    proofs = []
    for batch in range(2):
        proof = []
        for i, stage in enumerate(stages, 1):
            rows = {}
            for role, root in stage["controls"].items():
                nodes = extra.independent(i) + [target[0] for target in stage["targets"]]
                missing = {"starter": 1, "previous": i, "omit_1": 1, "omit_2": 2}.get(role)
                failed = []
                if missing:
                    failed = [extra.witness(missing), stage["targets"][missing - 1][0]]
                    if role == "starter":
                        failed.extend([extra.witness(2), extra.witness(3)])
                    if i == 3:
                        failed.append(extra.JOINT)
                if role == "shortcut":
                    failed = [extra.JOINT]
                run = dict(
                    task_id=tid,
                    stage=i,
                    tests_root=stage["tests_root"],
                    tree_root=root,
                    collected=sorted(nodes),
                    passed=sorted(set(nodes) - set(failed)),
                    failed=sorted(failed),
                    call_failures=sorted(failed),
                    exit_code=int(bool(failed)),
                    output="",
                    elapsed_ns=10,
                    started_ns=1000 * batch + 100 * i + len(rows),
                )
                run["run_id"] = key("h7-extra-run", run)
                rows[role] = run
            proof.append(rows)
        proofs.append(proof)
    return manifest, proofs


@pytest.mark.parametrize(
    "loss",
    [
        "missing",
        "wrong",
        "duplicate",
        "coverage",
        "stage",
        "setup",
        "native",
        "independent",
        "shortcut",
        "legacy",
    ],
)
def test_proof_rejects_incomplete_receipts_and_mutations(loss):
    manifest, proofs = fixture()
    assert extra.verify(manifest, proofs)["verification_passes"] == 2
    runs = proofs[1][-1]
    row = runs["previous"]
    if loss == "missing":
        del runs["alternative"]
    elif loss == "duplicate":
        runs.update(copy.deepcopy(proofs[0][-1]))
    elif loss == "wrong":
        row["tree_root"] = "b" * 64
    elif loss == "coverage":
        row["passed"].pop()
    elif loss == "stage":
        row["stage"] = 1
    elif loss == "setup":
        row["call_failures"] = []
    elif loss == "shortcut":
        runs["shortcut"] = runs["alternative"]
    else:
        name = {
            "native": manifest["stages"][-1]["targets"][-1][0],
            "independent": extra.witness(3),
            "legacy": extra.LEGACY,
        }[loss]
        for batch in proofs:
            rec = batch[-1]["previous"]
            if name in rec["passed"]:
                rec["passed"].remove(name)
                rec["failed"].append(name)
            else:
                rec["failed"].remove(name)
                rec["passed"].append(name)
            rec["passed"].sort()
            rec["failed"].sort()
            rec["call_failures"] = rec["failed"]
            rec.pop("run_id")
            rec["run_id"] = key("h7-extra-run", rec)
    with pytest.raises((Reject, Hold)):
        extra.verify(manifest, proofs)


def test_no_case_without_verified_admission(tmp_path):
    with pytest.raises(Hold):
        cli.cases(tmp_path)


def test_public_grader_rejects_different_arm_or_changed_boundary(monkeypatch):
    manifest, proofs = fixture()
    plan = dict(
        manifest=manifest,
        starter={"pkg/a.py": b"original"},
        steps=["a", "b", "c"],
        mechanism="demo",
    )
    case = cli.make_case(plan, proofs)
    assert isinstance(case, h7_trials.Case)
    assert h7_trials.manifest(case, "C", 1, "smoke")["steps"] == plan["steps"]
    monkeypatch.setattr(cli, "execute", lambda *a: pytest.fail("unexpected V12 call"))
    for stage, files, arm in [
        (1, case.files, "B"),
        (2, case.files, "E"),
        (4, case.files, "C"),
        (1, {"tests/test_bad.py": b"bad"}, "C"),
    ]:
        with pytest.raises(Reject):
            case.grade(stage, files, arm)


def test_unhandled_worker_errors_and_call_time_setup_do_not_qualify():
    for label in ("PytestUnhandledThreadExceptionWarning", "ModuleNotFoundError", "SyntaxError"):
        manifest, proofs = fixture()
        rec = proofs[0][0]["reference"]
        rec["output"] = label
        rec.pop("run_id")
        rec["run_id"] = key("h7-extra-run", rec)
        with pytest.raises(Hold, match="environment|thread"):
            extra.verify(manifest, proofs)


def test_receipt_hash_commits_to_every_physical_observation():
    manifest, proofs = fixture()
    first = extra.verify(manifest, proofs)
    row = proofs[0][0]["alternative"]
    row["elapsed_ns"] += 1
    row.pop("run_id")
    row["run_id"] = key("h7-extra-run", row)
    assert first["receipts"] != extra.verify(manifest, proofs)["receipts"]


def test_admitted_case_maps_only_its_verified_inventory(monkeypatch):
    manifest, proofs = fixture()
    plan = dict(
        manifest=manifest, starter={"pkg/a.py": b"source"}, steps=["a", "b", "c"], mechanism="demo"
    )
    case = cli.make_case(plan, proofs)
    obs = proofs[0][1]["reference"]
    monkeypatch.setattr(cli, "execute", lambda *a: obs)
    grade = case.grade(2, case.files, "C")
    assert set(grade["checks"]) == set(obs["passed"])
    assert grade["cost"] == "na"
    monkeypatch.setattr(cli, "execute", lambda *a: proofs[0][0]["reference"])
    with pytest.raises(Hold, match="coverage"):
        case.grade(2, case.files, "C")


def test_joint_acceptance_must_detect_every_terminal_omission():
    manifest, proofs = fixture()
    for batch in proofs:
        run = batch[-1]["omit_1"]
        for name in ("failed", "call_failures"):
            run[name].remove(extra.JOINT)
        run["passed"] = sorted([*run["passed"], extra.JOINT])
        run.pop("run_id")
        run["run_id"] = key("h7-extra-run", run)
    with pytest.raises(Hold, match="combined"):
        extra.verify(manifest, proofs)


def test_native_binding_uses_real_stage_inventories_and_submission_tree(monkeypatch):
    manifest, proofs = fixture()
    plan = dict(
        manifest=manifest, starter={"pkg/a.py": b"x"}, steps=["a", "b", "c"], mechanism="demo"
    )
    case = cli.make_case(plan, proofs)
    binding = case.native_binding
    assert isinstance(binding, h7_trials.NativeBinding)
    assert binding.domain == "h7-extra-run" and binding.task_id == case.task_id
    refs = [stage["reference"] for stage in proofs[0]]
    assert all(binding.task_id == r["task_id"] for r in refs)
    assert binding.inventories == [r["collected"] for r in refs]
    assert binding.suites == [r["tests_root"] for r in refs]
    submitted = {"pkg/a.py": b"changed"}
    assert binding.root(submitted) == h7_trials.tree(submitted) != binding.root(case.files)

    def observe(plan, stage, files):
        run = dict(refs[stage - 1], tree_root=h7_trials.tree(files))
        del run["run_id"]
        run["run_id"] = key("h7-extra-run", run)
        return run

    monkeypatch.setattr(cli, "execute", observe)
    for stage, arm in [(1, "C"), (2, "C"), (3, "C"), (3, "B")]:
        grade = case.grade(stage, submitted, arm)
        binding.verify(stage, submitted, grade)
        with pytest.raises(Reject):
            binding.verify(stage, case.files, grade)
        grade["checks"][extra.LEGACY] = False
        with pytest.raises(Reject):
            binding.verify(stage, submitted, grade)


@pytest.mark.skipif(os.environ.get("H7_EXTRA_V12") != "1", reason="requires the local V12 image")
def test_async_cleanup_allows_loop_owned_executor():
    probe = b"""import asyncio, unittest

class Pool(unittest.IsolatedAsyncioTestCase):
    async def test_executor(self):
        self.assertEqual(await asyncio.to_thread(int, '9'), 9)
"""
    raw = cli.sandbox.run(
        {"conftest.py": cli.DRAIN, "test_pool.py": probe},
        cli.WORKER,
        args=[*cli.s4.FLAGS, "test_pool.py"],
        timeout=cli.TIMEOUT,
    )
    run = json.loads(raw.rsplit("H5OUTPUT", 1)[1])
    assert run["exit_code"] == 0, run["output"]
    assert run["passed"] == ["test_pool.py::Pool::test_executor"]


@pytest.mark.parametrize("role", ["omit_1", "omit_2", "starter", "shortcut"])
def test_omission_must_isolate_the_intended_independent_step(role):
    manifest, proofs = fixture()
    for batch in proofs:
        run = batch[-1][role]
        passing, failing = run["passed"], run["failed"]
        if role == "starter":
            passing, failing = failing, passing
        passing.remove(extra.witness(3))
        failing.append(extra.witness(3))
        passing.sort()
        failing.sort()
        run["call_failures"] = list(run["failed"])
        run.pop("run_id")
        run["run_id"] = key("h7-extra-run", run)
    with pytest.raises(Hold, match="isolation"):
        extra.verify(manifest, proofs)


@pytest.mark.skipif(os.environ.get("H7_EXTRA_REPLAY") != "1", reason="requires archived controls")
def test_real_adapter_binds_every_archived_control(monkeypatch):
    admitted = {case.task_id: case for case in cli.cases()}
    assert {case.origin for case in admitted.values()} == {d.origin for d in extra.DESIGNS}
    with cli._open(cli.ROOT / "final" / "controls.sqlite") as db:
        for plan in cli._plans():
            tid = key("h7-extra", plan["manifest"])
            if tid not in admitted:
                continue
            case = admitted.pop(tid)
            for proof in cli._read_proofs(db, plan):
                for stage, roles in enumerate(proof, 1):
                    for role, run in roles.items():
                        files = plan["stages"][stage - 1]["controls"][role]
                        monkeypatch.setattr(cli, "execute", lambda *args, obs=run: obs)
                        grade = case.grade(stage, files, "C")
                        case.native_binding.verify(stage, files, grade)
                        if stage == 3:
                            assert case.grade(stage, files, "B") == grade
                        positive = role in ("upstream", "reference", "alternative")
                        assert all(grade["checks"].values()) == positive
    assert not admitted
