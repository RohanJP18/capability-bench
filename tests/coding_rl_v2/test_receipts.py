import json

import pytest

from experiments.coding_rl_v2 import protocol as p


def mock_trial(folder, model=p.MODEL, opts=None, call="a"):
    def put(name, obj):
        path = folder / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(obj))

    put("config.json", dict(retry=dict(max_retries=0), n_samples=1))
    put(
        "result.json",
        dict(
            id="job",
            finished_at="end",
            n_total_trials=1,
            stats=dict(n_completed_trials=1, n_retries=0, n_errored_trials=0),
        ),
    )
    a = dict(name="codex", model_name=p.MODEL, kwargs=opts or dict(reasoning_effort="high"))
    config = dict(
        job_id="job",
        agent=a,
        source_trial=None,
        extra_instructions=[],
        extra_instruction_paths=[],
        timeout_multiplier=1,
        agent_timeout_multiplier=None,
        verifier_timeout_multiplier=None,
        environment=dict(type="modal"),
    )
    put(
        "trial/result.json",
        dict(
            id="test",
            config=config,
            started_at="start",
            finished_at="end",
            task_checksum="task",
            verifier_environment_mode="separate",
            exception_info=None,
            reward_valid=True,
            verifier_result=dict(rewards=dict(reward=1.0)),
            agent_result=dict(cost_usd=0.1),
            agent_info=dict(name="codex", model_info=dict(name="gpt-6.1-sol", provider="openai")),
        ),
    )
    put(
        "trial/agent/trajectory.json",
        dict(
            agent=dict(model_name=model),
            steps=[
                dict(
                    source="agent",
                    message="list",
                    tool_calls=[dict(tool_call_id=call, function_name="list", arguments={})],
                )
            ],
        ),
    )


def test_normalization(tmp_path):
    mock_trial(tmp_path)
    row = p.read_job(tmp_path)[0]
    mock_trial(tmp_path, call="b")
    assert p.read_job(tmp_path)[0]["trace"] == row["trace"]
    mock_trial(tmp_path, model="other")
    with pytest.raises(ValueError):
        p.read_job(tmp_path)
    mock_trial(tmp_path, opts=dict(reasoning_effort="high", foo=True))
    with pytest.raises(ValueError):
        p.read_job(tmp_path)
