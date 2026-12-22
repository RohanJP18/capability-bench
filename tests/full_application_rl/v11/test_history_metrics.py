"""Behavioral checks for denominators, episode histories and clustered contrasts."""

import pytest


def test_public_test_distinguishes_running_from_matching():
    from experiments.full_application_rl.v11.history_metrics import public_match

    tail = "\nExample output (other valid answers may exist):\n1"
    assert public_match("executed", "Public output:\n1\n" + tail, [1])
    assert not public_match("executed", "Public output:\ntrue\n" + tail, [1])
    assert public_match("candidate_exit", tail, [1]) is None


def test_replay_records_intermediate_repair_and_later_regression_without_changing_reward():
    from experiments.full_application_rl.v11.history_metrics import diagnose

    grades = {
        "start": dict(cases=[1, 0], reward=0, reason="mismatch", syntax_errors=[]),
        "fixed": dict(cases=[1, 1], reward=1, reason="pass", syntax_errors=[]),
        "wrong": dict(cases=[0, 1], reward=0, reason="mismatch", syntax_errors=[]),
    }
    events = [
        ("edited", "edit main.py 1 pass", "fixed", None),
        ("invalid", "edit main.py 1 pass", "fixed", "no change"),
        ("invalid", "edit main.py 1 pass", "fixed", "no change"),
        ("edited", "edit main.py 1 wrong", "wrong", None),
    ]
    row = dict(
        id="toy",
        panel="test",
        initial="start",
        starter="start",
        final="wrong",
        terminal="turn_limit",
        official={"reward": 0, "reason": "turn_limit"},
        submitted=False,
        changed=["main.py"],
        log=[
            dict(
                step=i,
                state=state,
                status=status,
                command=cmd,
                feedback=feedback,
                complete=True,
                observed="notice",
                after=state,
            )
            for i, (status, cmd, state, feedback) in enumerate(events, 1)
        ],
    )
    assert diagnose(row, grades, {})["official"]["reward"] == 0
    result = diagnose(row, grades, {})
    assert result["first_full"] == 1 and result["first_improvement"] == 1
    assert result["final_delta"]["regressions"] == 1
    assert result["final_delta"]["repairs"] == 1
    assert result["noops"] == 2 and result["repeat_error"] == 1
    assert result["after_invalid"] == 2 and result["next_valid"] == 1
    assert result["diagnostic"] == 0
    assert result["log"][1]["class"] == "no_change"
    assert result["log"][2]["repeat_error"]


def test_deadline_is_official_zero_but_unknown_for_unlimited_clock_bound():
    from experiments.full_application_rl.v11.history_metrics import bounds

    assert bounds([1] + [0] * 71) == [1 / 72, 1 / 72]
    assert bounds([1] + [0] * 51 + [None] * 20) == [1 / 72, 21 / 72]
    assert bounds([None]) == [0, 1]


def test_paired_summary_keeps_shared_base_and_repeated_seeds_in_one_task():
    from experiments.full_application_rl.v11.history_metrics import contrast

    def row(task, result):
        return dict(task=task, family=task.split("-")[0], diagnostic=result)

    base = [row("a-1", 0), row("a-2", 1), row("b-1", 0)]
    a = [row("a-1", 1), row("a-2", 0), row("b-1", 1)]
    b = [row("a-1", 0), row("a-2", 0), row("b-1", 1)]
    result = contrast([(a, base), (b, base)], "diagnostic")
    assert result["tasks"] == 3
    assert result["delta"] == 0.375
    assert result["seed_deltas"] == [0.5, 0.25]
    assert result["interval"] is not None
    with pytest.raises(ValueError, match="unpaired"):
        contrast([(a[:2], base)], "diagnostic")
    a[2]["diagnostic"] = None
    missing = contrast([(a, base)], "diagnostic")
    assert missing["interval"] is None and missing["delta"] is None
    assert missing["bounds"] == [0, 0.5]


def test_repeated_all_wrong_tasks_do_not_produce_false_precision():
    from experiments.full_application_rl.v11.history_metrics import contrast

    rows = [dict(task="one", family="a", diagnostic=0)]
    result = contrast([(rows, rows)], "diagnostic")
    assert result["interval"] is None
    assert result["delta"] == 0


def test_training_gate_uses_four_sealed_attempts_per_task_per_policy():
    from experiments.full_application_rl.v11.history_metrics import gate

    def row(i):
        return dict(
            id=f"v9/group-17-0-{i}",
            policy="sft-17",
            task="t",
            job="group-17-0",
            reward=int(i == 0),
            terminal="submitted",
            split="train",
            panel="sample",
        )

    rows = [row(i) for i in range(4)]
    mixed = gate(rows)
    assert mixed["complete"] == mixed["mixed"] == 1
    assert mixed["eligible_for_update"] == mixed["consumed"] == 0
    rows[-1]["terminal"] = "agent_deadline"
    clock = gate(rows)
    assert clock["complete"] == clock["mixed"] == 0
    with pytest.raises(ValueError, match="incomplete"):
        gate(rows[:3])
    rows[-1]["policy"] = "sft-43"
    with pytest.raises(ValueError, match="group"):
        gate(rows)


def test_missing_coverage_fails_and_official_output_is_preserved(tmp_path):
    from experiments.full_application_rl.generation import factory
    from experiments.full_application_rl.store import Ledger
    from experiments.full_application_rl.v11.history import grade_id, store
    from experiments.full_application_rl.v11.history_metrics import load

    t = factory.get("pipeline", 0)
    with store(tmp_path) as db:
        key = grade_id(db, t, t["files"])
    with Ledger(tmp_path) as out:
        with pytest.raises(ValueError, match="missing"):
            load(out)
        job = "grade-" + key
        out.start(job, dict(id=key, task=t["id"]))
        out.finish(
            job,
            dict(reward=None, reason="infrastructure", cases=None, syntax_errors=None, elapsed=1),
        )
        states = load(out)
        assert states[key]["reward"] is None
        with out.db:
            out.db.execute("UPDATE states SET files='{}'")
        with pytest.raises(ValueError, match="identity"):
            load(out)


def test_dev_contrasts_hold_other_factor_constant_and_separate_base():
    from experiments.full_application_rl.v11.history_metrics import developmental

    rows = [
        dict(
            panel="dev",
            family="inventory",
            policy=policy,
            task="a",
            grammar=grammar,
            turns=turns,
            diagnostic=int(grammar and turns == 24 and policy != "base"),
        )
        for policy in ("base", "sft-17", "sft-29", "sft-43")
        for grammar in (False, True)
        for turns in (12, 24)
    ]
    result = developmental(rows, "diagnostic")
    assert result["sft_mask_at_24"]["delta"] == 1
    assert result["sft_mask_at_12"]["delta"] == 0
    assert result["base_mask_at_24"]["delta"] == 0
    assert result["sft_horizon_masked"]["delta"] == 1
    assert result["sft_horizon_free"]["delta"] == 0


def test_budget_and_no_submission_are_counted_even_with_diagnostic_failure():
    from experiments.full_application_rl.v11.history_metrics import summarize_terminals

    rows = [
        dict(submitted=False, terminal="agent_deadline", reward=0, diagnostic=None),
        dict(submitted=False, terminal="turn_limit", reward=0, diagnostic=0),
        dict(submitted=True, terminal="submitted", reward=None, diagnostic=1),
    ]
    result = summarize_terminals(rows)
    assert result["clock"] == result["budget"] == result["grader_failed"] == 1
    assert result["validly_graded"] == result["passed"] == 0
    assert result["diagnostic_missing"] == 1
    assert result["clock_unknown_bounds"] == [0, 2 / 3]
    assert result["bounds"] == [0, 1 / 3]


def test_slow_training_batch_has_unknown_discarded_tokens():
    from experiments.full_application_rl.v11.history_metrics import diagnose

    grades = {"same": dict(cases=[0], reward=0, reason="mismatch", syntax_errors=[])}
    row = dict(
        panel="sample",
        initial="same",
        starter="same",
        final="same",
        terminal="agent_deadline",
        official={"reward": 0, "reason": "agent_deadline"},
        submitted=False,
        changed=[],
        log=[],
        late_tokens=0,
    )
    assert diagnose(row, grades, {})["late_tokens"] is None
    row["terminal"] = "turn_limit"
    assert diagnose(row, grades, {})["late_tokens"] == 0


def test_cost_aggregation_rejects_duplicate_policy_attempts(tmp_path, monkeypatch):
    import json

    from experiments.full_application_rl import core
    from experiments.full_application_rl.store import Ledger
    from experiments.full_application_rl.v11.history_metrics import evidence

    monkeypatch.setattr(core, "ROOT", tmp_path)
    root = tmp_path / "v10"
    with Ledger(root) as ledger:
        ledger.start("eval-lock", {})
        ledger.finish("eval-lock", {"jobs": [{"job": "a"}, {"job": "b"}]})
        for key in ("a", "b"):
            ledger.start(key, {})
            ledger.finish(
                key,
                dict(
                    rows=[dict(task="parcel-000", trial=dict(id="duplicate", tokens=99, log=[]))],
                    stats=[],
                    late=[],
                    peak=1,
                    seconds=1,
                ),
            )
    (root / "analysis.json").write_text(json.dumps(dict(ledger="", elapsed=0, training=[])))
    with pytest.raises(ValueError, match="duplicate"):
        evidence("v10")
