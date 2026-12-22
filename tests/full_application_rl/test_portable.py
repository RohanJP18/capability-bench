"""No application code runs in the host process."""

import ast
import inspect
import json
import sys
import tomllib

import pytest

from experiments.coding_rl_v2.package import IMAGE, tree_hash
from experiments.full_application_rl import portable, sandbox
from experiments.full_application_rl.generation import factory as f


def files(path):
    return {file.name: file.read_bytes().decode() for file in path.iterdir()}


@pytest.mark.parametrize("family", f.SPLITS)
@pytest.mark.parametrize("index", [0, f.COUNT - 1])
def test_public_private_separation_and_identity(tmp_path, family, index):
    task = f.get(family, index)
    root = tmp_path / "task"
    identity = portable.export(task, root)
    assert identity == tree_hash(root) == portable.export(task, tmp_path / "copy")
    config = tomllib.loads((root / "task.toml").read_text())
    assert config["schema_version"] == "1.4"
    assert config["artifacts"] == ["/app"]
    assert config["verifier"]["environment_mode"] == "separate"
    assert (root / "instruction.md").read_bytes().startswith(f.expose(task).ticket.encode())
    context = root / "environment"
    assert {p.name for p in context.iterdir()} == {"app", "Dockerfile", "docker-compose.yaml"}
    assert IMAGE in (context / "Dockerfile").read_text()
    assert "network_mode: none" in (context / "docker-compose.yaml").read_text()
    assert files(context / "app") == f.apply(task, 7)
    assert files(root / "solution/app") == f.apply(task, 0)
    assert json.loads((root / "tests/fixtures.json").read_bytes()) == {
        "cases": task["cases"],
        "expected": task["expected"],
    }
    with pytest.raises(FileExistsError):
        portable.export(task, root)


def test_no_partial_export_for_invalid_fixtures(tmp_path):
    task = f.get("cache", 1)
    root = tmp_path / "bad"
    task["expected"].pop()
    with pytest.raises(ValueError):
        portable.export(task, root)
    assert not root.exists()


def test_stage_preserves_task_across_submissions(tmp_path):
    t = f.get("inventory", 0)
    source = tmp_path / "original"
    original = portable.export(t, source)
    ids = []
    for label, mask in (("nop", 7), ("ref", 0), ("alt", 8)):
        root = tmp_path / label
        root.mkdir()
        info = portable.stage(t, source, root, mask)
        assert info["source"] == original == tree_hash(source)
        assert info["staged"] == tree_hash(root / "task")
        assert not (root / "task/solution").exists()
        assert files(root / "task/environment/app") == f.apply(t, 7)
        assert files(root / "submission") == {
            k: v for k, v in f.apply(t, mask).items() if v != f.apply(t, 7)[k]
        }
        ids.append(info["staged"])
    assert len(set(ids)) == 1


def test_receipt_rejects_checksum_or_artifact_drift(tmp_path):
    job = tmp_path / "jobs/replay"
    trial = job / "unique"
    (trial / "artifacts/app").mkdir(parents=True)
    (trial / "verifier").mkdir()
    (trial / "artifacts/manifest.json").write_text(
        json.dumps([dict(source="/app", destination="artifacts/app", status="ok")])
    )
    (trial / "artifacts/app/worker.py").write_text("# replay")
    app = tree_hash(trial / "artifacts/app")
    (trial / "verifier/reward.txt").write_text("1\n")
    (trial / "verifier/test-stdout.txt").write_text("application-verdict pass\n")
    (job / "result.json").write_text(
        json.dumps(
            dict(
                n_total_trials=1, stats=dict(n_completed_trials=1, n_errored_trials=0, n_retries=0)
            )
        )
    )
    (trial / "result.json").write_text(
        json.dumps(
            dict(
                agent_info=dict(name="patch-replay", model_info=None),
                verifier_environment_mode="separate",
                exception_info=None,
                reward_valid=True,
                task_checksum="ck",
                verifier_result={"rewards": {"reward": 1}},
            )
        )
    )
    assert portable.receipt(tmp_path, app, "ck")["reward"] == 1
    with pytest.raises(ValueError):
        portable.receipt(tmp_path, app, "changed")
    (trial / "verifier/reward.txt").write_text("0\n")
    with pytest.raises(ValueError):
        portable.receipt(tmp_path, app, "ck")
    (trial / "verifier/reward.txt").write_text("1\n")
    (trial / "artifacts/app/worker.py").write_text("# changed")
    with pytest.raises(ValueError):
        portable.receipt(tmp_path, app, "ck")


def test_cli_reproduces_one_midrange_configuration(tmp_path, monkeypatch, capsys):
    target = tmp_path / "portable"
    monkeypatch.setattr(sys, "argv", ["portable", "export", "pipeline", "92", str(target)])
    portable.main()
    assert capsys.readouterr().out.strip() == tree_hash(target)
    assert files(target / "environment/app") == f.expose(f.get("pipeline", 92)).files


def test_staged_application_drift_aborts_before_replay(tmp_path):
    t = f.get("inventory", 0)
    source = tmp_path / "original"
    portable.export(t, source)
    (source / "environment/app/worker.py").write_text("# stale")
    with pytest.raises(ValueError, match="starter drift"):
        portable.stage(t, source, tmp_path / "trial", 0)


def test_grade_semantics_travel_intact_and_require_only_stdlib(tmp_path):
    target = tmp_path / "cache"
    portable.export(f.get("cache", 93), target)
    # Parse the trusted check script, never load generated application modules on the host.
    check = ast.parse((target / "tests/check.py").read_bytes())
    for node in ast.walk(check):
        if isinstance(node, ast.Import):
            assert all(alias.name in sys.stdlib_module_names for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module in sys.stdlib_module_names
    exported = {fn.name: ast.dump(fn) for fn in check.body if isinstance(fn, ast.FunctionDef)}
    for fn in (sandbox.raw, sandbox.finite, sandbox.strict, sandbox.score):
        assert exported[fn.__name__] == ast.dump(ast.parse(inspect.getsource(fn)).body[0])
    expected = [{"a": 1}, [True]]
    assert sandbox.score(expected, '{"a":1}\n[true]\n') == 1
    for malformed in [
        '{"a":1}\n',
        '{"a":1}\n[1]',
        '{"a":0,"a":1}\n[true]',
        '{"a":NaN}\n[true]',
        '{"a":1}\n[true]\n[]',
        '{"a":1.0}\n[true]',
    ]:
        assert sandbox.score(expected, malformed) == 0
