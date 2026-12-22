import json
from pathlib import Path

import pytest

from experiments.capability_training.rollouts import harbor
from experiments.coding_rl_v2.package import tree_hash


@pytest.fixture
def task(tmp_path, monkeypatch):
    source = tmp_path / "task-1"
    for name in ("environment/app/worker.py", "tests/test.sh", "solution/app/worker.py"):
        path = source / name
        path.parent.mkdir(parents=True)
        path.write_bytes(name.encode())
    monkeypatch.setattr(harbor, "FROZEN", {source.name: tree_hash(source)})
    return source


def test_stage_separates_reference_and_preserves_literal_submission(task, tmp_path):
    root = tmp_path / "run"
    code = "raise RuntimeError('never import this')\r\n"
    evidence = harbor._stage(task, {"worker.py": code}, root)
    assert not (root / "task/solution").exists()
    assert not (root / "task/environment/tests").exists()
    assert (root / "task/environment/app/worker.py").read_bytes() == b"environment/app/worker.py"
    assert (root / "submission/worker.py").read_bytes() == code.encode()
    assert evidence["app"] == tree_hash(root / "submission")
    assert evidence["source"] == tree_hash(task)
    assert "network_mode: none" in (root / "task/environment/docker-compose.yaml").read_text()
    assert "never import" not in json.dumps(evidence)


@pytest.mark.parametrize("bad", ["worker.py:ads", "../worker.py", "Worker.py", "new.py", "/a.py"])
def test_reject_nonstarter_names(task, tmp_path, bad):
    result = harbor.run(task, {bad: "data"}, tmp_path / "run")
    assert result["reward"] is None and result["reason"] == "invalid_submission"


def test_fail_closed_drift_and_root_reuse(task, tmp_path):
    (task / "tests/test.sh").write_bytes(b"changed")
    root = tmp_path / "run"
    assert harbor.run(task, {}, root)["reason"] == "task_mismatch"
    assert harbor.run(task, {}, root)["reason"] == "root_exists"


def test_env_excludes_host_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("SystemRoot", str(tmp_path / "windows"))
    monkeypatch.setenv("OPENAI_API_KEY", "private-test-marker")
    monkeypatch.setenv("DOCKER_CONFIG", "private-test-marker")
    env = harbor._env(tmp_path)
    assert "private-test-marker" not in json.dumps(env)
    assert env["PYTHONPATH"] == str(tmp_path / "plugin")
    assert env["COMPOSE_DISABLE_ENV_FILE"] == "1"


def _trial(root: Path, score):
    trial = root / "jobs/replay/task__123"
    (trial / "artifacts/app").mkdir(parents=True)
    (trial / "artifacts/app/worker.py").write_bytes(b"candidate")
    (trial / "verifier").mkdir()
    (trial / "verifier/reward.txt").write_text(str(score))
    manifest = [dict(source="/app", destination="artifacts/app", status="ok")]
    (trial / "artifacts/manifest.json").write_text(json.dumps(manifest))
    stats = dict(n_completed_trials=1, n_errored_trials=0, n_retries=0)
    (trial.parent / "result.json").write_text(json.dumps(dict(stats=stats, n_total_trials=1)))
    data = dict(
        task_checksum=harbor.STAGED_CHECKSUM["task-1"],
        agent_info=dict(name="patch-replay", model_info=None),
        verifier_environment_mode="separate",
        exception_info=None,
        reward_valid=True,
        verifier_result=dict(rewards=dict(reward=score)),
    )
    (trial / "result.json").write_text(json.dumps(data))
    return trial, tree_hash(trial / "artifacts/app")


@pytest.mark.parametrize("score", [1, 0])
def test_binary_reward_requires_matching_artifact(tmp_path, score):
    trial, app = _trial(tmp_path, score)
    assert harbor._receipt(tmp_path, app, "task-1")["reward"] == score
    with pytest.raises(ValueError):
        harbor._receipt(tmp_path, app, "task-2")
    (trial / "artifacts/app/worker.py").write_bytes(b"starter")
    with pytest.raises(ValueError):
        harbor._receipt(tmp_path, app, "task-1")


@pytest.mark.parametrize(
    "change",
    [
        dict(reward_valid=False),
        dict(exception_info={"exception_type": "Timeout"}),
        dict(verifier_environment_mode="shared"),
        dict(agent_info=dict(name="oracle")),
        dict(verifier_result=dict(rewards=dict(reward=True))),
        dict(verifier_result=dict(rewards=dict(reward=0))),
    ],
)
def test_invalid_trial_is_unscored(tmp_path, change):
    trial, app = _trial(tmp_path, 1)
    raw = trial / "result.json"
    raw.write_text(json.dumps(json.loads(raw.read_bytes()) | change))
    with pytest.raises(ValueError):
        harbor._receipt(tmp_path, app, "task-1")
