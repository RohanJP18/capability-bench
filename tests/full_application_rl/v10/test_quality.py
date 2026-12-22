"""Admission and read-only reconstruction with the Docker process boundary simulated."""

import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from experiments.full_application_rl import core, runtime, sandbox
from experiments.full_application_rl.generation import factory
from experiments.full_application_rl.store import Ledger
from experiments.full_application_rl.v10 import quality


@pytest.mark.parametrize(
    ("family", "i"),
    [("pipeline", 0), ("quota", -1), ("parcel", 12), ("quota", True), ("..runtime", 1)],
)
def test_reject_unknown_task(family, i):
    with pytest.raises(ValueError):
        quality.get(family, i)


def _build(family, index, seed):
    files = {f"{family}_{j}.py": "value = 0\n" for j in range(9)}
    files["worker.py"] = f"variant = {index}\n"
    edits = [(f"{family}_{j}.py", "value = 0", "value = 1", "value = 2") for j in range(3)]
    cases = [*range(11), seed]
    return dict(
        files=files,
        edits=edits,
        cases=cases,
        expected=cases.copy(),
        ticket=f"Example {family} {index}",
        semantic={family: index},
    )


@pytest.fixture
def generators(monkeypatch):
    for family in ("parcel", "quota"):
        monkeypatch.setitem(
            sys.modules,
            f"{quality.__package__}.{family}",
            SimpleNamespace(build=lambda index, *, seed, f=family: _build(f, index, seed)),
        )


def test_test_only_projection_and_fresh_private_seed(generators):
    t = quality.get("parcel", 11)
    assert t["id"] == "parcel-011" and t["split"] == "test"
    assert t["cases"][-1] == 8191
    fresh = quality.get("parcel", 11, seed=17239)
    assert fresh["cases"][-1] == 17239
    v = factory.expose(t)
    assert v == factory.expose(fresh)
    assert v.inputs == v.outputs == [0]
    assert v.files["parcel_0.py"] == "value = 1\n"


def test_reject_repeated_case(generators):
    with pytest.raises(ValueError):
        quality.get("quota", 0, seed=10)


@pytest.mark.parametrize("defect", ["public", "reuse", "duplicate", "old"])
def test_reject_leakage_or_reuse(generators, monkeypatch, defect):
    def broken(index, *, seed):
        if defect == "duplicate":
            return _build("parcel", index, seed)
        if defect == "old":
            task = factory.get("pipeline", index, seed=seed)
            return {k: task[k] for k in _build("quota", index, seed)}
        task = _build("quota", index, 8191 if defect == "reuse" else seed)
        if defect == "public":
            task["ticket"] += str(seed)
        return task

    monkeypatch.setattr(sys.modules[f"{quality.__package__}.quota"], "build", broken)
    with pytest.raises(ValueError, match="duplicate|changed|reused"):
        quality._panels()


def test_reject_private_projection(generators, monkeypatch):
    def leak(task):
        return core.Public(task["ticket"], factory.apply(task, 7), task["cases"], task["expected"])

    monkeypatch.setattr(factory, "expose", leak)
    with pytest.raises(ValueError, match="projection"):
        quality._panels()


def _stdout(files, data):
    """Case zero counts all faults, cases 1-3 witness one fault each."""
    bad = [value == "value = 1\n" for key, value in sorted(files.items()) if key != "worker.py"]
    rows = [int(n) for n in data.splitlines()]
    rows[0] = sum(bad)
    for i in (1, 2, 3):
        if bad[i - 1]:
            rows[i] = -1
    return "".join(f"{r}\n" for r in rows)


def _docker(code, payload, timeout=60):
    if code == factory.CONTROLS:
        text = "".join(
            json.dumps(_stdout(files, item["stdin"])) + "\n"
            for item in payload
            for files in item["programs"]
        )
    elif code == runtime.SUPERVISOR:
        text = _stdout(payload["files"], payload["data"])
    else:
        raise ValueError("unexpected control")
    return subprocess.CompletedProcess([], 0, text.encode(), b"")


@pytest.fixture
def isolated(tmp_path, generators, monkeypatch):
    monkeypatch.setattr(quality, "ROOT", tmp_path)
    monkeypatch.setattr(sandbox, "ROOT", tmp_path)
    monkeypatch.setattr(sandbox, "launch", _docker)
    monkeypatch.setattr(runtime, "launch", _docker)
    return tmp_path / "admission"


def test_admit_both_seeds_reconstruct_offline_and_resume(isolated, monkeypatch):
    summary = quality.run()
    assert summary["tasks"] == 24 and summary["controls"] == 432
    assert len(summary["mutants"]) == 9 and set(summary["mutants"].values()) == {48}
    assert len(summary["wire"]["detected"]) == 5
    db = isolated / "jobs.sqlite"
    before = db.read_bytes()
    monkeypatch.setattr(sandbox, "launch", None)
    monkeypatch.setattr(runtime, "launch", None)
    rows = quality.verify()
    assert db.read_bytes() == before
    assert len(rows) == 24
    assert rows["quota-011"]["fails"] == [
        [],
        [0, 1],
        [0, 2],
        [0, 1, 2],
        [0, 3],
        [0, 1, 3],
        [0, 2, 3],
        [0, 1, 2, 3],
        [],
    ]
    task = quality.get("parcel", 0)
    assert rows["parcel-000"]["private"] == core.digest(task)
    assert rows["parcel-000"]["public"] == core.digest(vars(factory.expose(task)))
    assert quality.run() == summary


@pytest.mark.parametrize("change", ["key", "cases", "wire", "aggregate", "excess"])
def test_reject_resealed_evidence_change(isolated, change):
    quality.run()
    name = "admission" if change == "aggregate" else "admit-parcel-000-17239"
    with Ledger(isolated) as db:
        row = db.get(name)
        if change == "excess":
            db.start("surplus", {})
            db.finish("surplus", {})
        elif change == "aggregate":
            row["controls"] -= 1
        elif change == "wire":
            row["wire"][8] = row["wire"][7]
        elif change == "cases":
            # The verdict remains zero but an isolated witness changes.
            row["grades"][1]["cases"][1] = 1
        else:
            row["grades"][2]["key"] = row["grades"][3]["key"]
        config = db.db.execute("SELECT config FROM runs WHERE name=?", (name,)).fetchone()[0]
        result = core.raw(row)
        with db.db:
            db.db.execute(
                "UPDATE runs SET result=?, seal=? WHERE name=?",
                (result, core.digest([name, config, result]), name),
            )
    with pytest.raises(ValueError):
        quality.verify()


def test_infrastructure_is_not_an_admissible_defect(isolated, monkeypatch):
    monkeypatch.setattr(runtime, "launch", lambda *args: subprocess.CompletedProcess([], 125))
    with pytest.raises(ValueError):
        quality.run()
    with Ledger(isolated) as db:
        assert db.get("admission") is None
        assert db.get("admit-parcel-000-8191")["grades"][1]["reward"] is None
