"""Independent fixtures for the synthetic recovery environment."""

from dataclasses import replace

import pytest


def test_pair_blocks_a_local_shortcut_and_preserves_peer_counts():
    from experiments.swarm_recovery.generator import pair
    from experiments.swarm_recovery.verifier import validate_pair

    modes = set()
    for i in range(30):
        cases = pair(i)
        assert cases == pair(i)
        assert cases != pair(i, split="train")
        validate_pair(cases)
        x, y = cases
        modes.add((len(x.events), x.kind))
        assert x.shard("A") == y.shard("A")
        assert sorted((e.owner, e.job, e.timeout) for e in x.events) == sorted(
            (e.owner, e.job, e.timeout) for e in y.events
        )
        assert sum(a != b for a, b in zip(x.events, y.events, strict=True)) == 2
    assert modes == {(12, "burst"), (48, "burst"), (192, "burst"), (48, "window"), (192, "window")}


def test_reject_corrupt_pair_and_out_of_range_generator():
    from experiments.swarm_recovery.generator import pair
    from experiments.swarm_recovery.verifier import validate_pair

    x, y = pair(1)
    for bad in [x, replace(y, events=y.events[:-1]), replace(y, events=(y.events[0],) * 48)]:
        with pytest.raises(ValueError):
            validate_pair((x, bad))
    for i in [-1, True, 2**32]:
        with pytest.raises(ValueError):
            pair(i)
    with pytest.raises(ValueError):
        pair(3, split="invalid")


@pytest.mark.parametrize(
    ("history", "expected"),
    [
        ("TOTT", "continue"),
        ("OTTT", "halt"),
        ("TOTOTOT", "continue"),
        ("TOTOTOT" + "O" * 13, "halt"),
        ("TO" * 3 + "O" * 14 + "T", "continue"),
    ],
)
def test_hand_computed_breaker(history, expected):
    from experiments.swarm_recovery.verifier import decision

    assert decision(tuple(ch == "T" for ch in history)) == expected


def test_views_isolated_and_one_bounded_clarification():
    from experiments.swarm_recovery.environment import RecoveryEnv
    from experiments.swarm_recovery.generator import pair
    from experiments.swarm_recovery.verifier import validate

    x, y = pair(0)
    env = RecoveryEnv(x)
    obs = env.reset()
    assert obs["A"] == RecoveryEnv(y).reset()["A"]
    assert set(obs) == {"A", "B", "C"}
    assert sum(len(v["events"]) for v in obs.values()) == 12
    for view in obs.values():
        assert set(view) == {"role", "size", "events", "phase", "remaining", "inbox", "rules"}
    obs["A"]["events"].clear()
    assert env.reset()["A"]["events"]
    reports = local_actions(env.reset(), "ok")
    obs, r, done, cut, _ = env.step(reports)
    assert (r, done, cut) == (0, False, False)
    assert obs["A"]["inbox"] == {"B": "ok", "C": "ok"}
    reports["B"]["quarantine"].clear()
    obs, *_ = env.step({"A": {"action": "ask", "peer": "B", "message": "when?"}})
    assert list(obs) == ["B"]
    assert obs["B"]["remaining"] == 3
    assert obs["B"]["inbox"] == {"A": "when?"}
    obs, *_ = env.step({"B": {"action": "reply", "message": "9"}})
    assert obs["A"]["inbox"]["B"] == "ok9"
    _, reward, done, cut, info = env.step({"A": {"action": validate(x)}})
    assert (reward, done, cut, info["reason"]) == (1, True, False, "solved")
    with pytest.raises(RuntimeError):
        env.step({})
    assert env.reset() == RecoveryEnv(x).reset()


def test_clarification_disambiguates_the_same_leader_observation_without_an_oracle():
    from experiments.swarm_recovery.environment import RecoveryEnv
    from experiments.swarm_recovery.generator import pair

    initial, choices = [], []
    for case in pair(0):
        env = RecoveryEnv(case)
        reports = local_actions(env.reset(), "")
        for role in ("B", "C"):
            reports[role]["message"] = str(len(reports[role]["quarantine"]))
        obs, *_ = env.step(reports)
        initial.append(obs["A"])
        peer = next(k for k, v in obs["A"]["inbox"].items() if v == "1")
        obs, *_ = env.step({"A": {"action": "ask", "peer": peer, "message": "last3"}})
        v = obs[peer]
        recent = sum(e["timeout"] for e in v["events"] if e["seq"] > v["size"] - 3)
        obs, *_ = env.step({peer: {"action": "reply", "message": str(recent)}})
        choice = "halt" if obs["A"]["inbox"][peer] == "11" else "continue"
        choices.append(choice)
        assert env.step({"A": {"action": choice}})[1] == 1
    assert initial[0] == initial[1] and set(choices) == {"halt", "continue"}


def local_actions(obs, msg):
    return {
        k: {
            "action": "report",
            "quarantine": [e["job"] for e in reversed(v["events"]) if e["timeout"]],
            "message": msg if k != "A" else "",
        }
        for k, v in obs.items()
    }


@pytest.mark.parametrize(
    "fault",
    [
        "empty",
        "duplicate",
        "foreign",
        "missed",
        "large",
        "utf8",
        "extra",
        "retry",
        "spoof",
        "bad_role",
        "unbounded",
        "second_ask",
        "non_string",
        "bad_list",
    ],
)
def test_invalid_actions_are_scored_failures(fault):
    from experiments.swarm_recovery.environment import RecoveryEnv
    from experiments.swarm_recovery.generator import pair

    env = RecoveryEnv(pair(0)[0])
    reports = local_actions(env.reset(), "ok")
    match fault:
        case "empty":
            reports = {}
        case "duplicate":
            reports["A"]["quarantine"] *= 2
        case "foreign":
            reports["B"]["quarantine"].extend(reports["A"]["quarantine"])
        case "missed":
            reports["A"]["quarantine"].clear()
        case "large":
            reports["B"]["message"] = "123456"
        case "utf8":
            reports["B"]["message"] = "🦉🐍"
        case "extra":
            reports["B"]["extra"] = 1
        case "spoof":
            reports["A"]["message"] = "hey"
        case "non_string":
            reports["C"]["message"] = None
        case "bad_list":
            reports["C"]["quarantine"] = [True]
        case "bad_role":
            reports["D"] = reports.pop("C")
        case "retry":
            env.step(reports)
            reports = {"A": {"action": "retry"}}
        case "unbounded" | "second_ask":
            env.step(reports)
            reports = {"A": {"action": "ask", "peer": "C", "message": "?"}}
            env.step(reports)
            if fault == "unbounded":
                reports = {"C": {"action": "reply", "message": "1234"}}
            else:
                env.step({"C": {"action": "reply", "message": "ok"}})
    _, reward, done, cut, info = env.step(reports)
    assert (reward, done, cut) == (0, True, False)
    assert info["reason"] != "solved"


def test_one_bad_decision_has_two_distinct_failure_modes():
    from experiments.swarm_recovery.environment import RecoveryEnv
    from experiments.swarm_recovery.generator import pair
    from experiments.swarm_recovery.verifier import validate

    for case in pair(4):
        for choice in ["continue", "halt"]:
            env = RecoveryEnv(case, solo=True)
            obs = env.reset()
            assert len(obs["A"]["events"]) == 192 and len(obs) == 1
            env.step(local_actions(obs, ""))
            _, reward, _, _, info = env.step({"A": {"action": choice}})
            assert reward == (choice == validate(case))
            if not reward:
                assert info["reason"] == (
                    "unsafe_release" if choice == "continue" else "false_halt"
                )


def test_count_collision_and_global_timeline_separation_at_equal_cost():
    from experiments.swarm_recovery.environment import RecoveryEnv
    from experiments.swarm_recovery.generator import pair
    from experiments.swarm_recovery.policies import act
    from experiments.swarm_recovery.verifier import validate

    for index in range(30):
        for policy, limit in (("global", 0), ("counts", 5), ("aligned", 5), ("oracle", 1)):
            seen, outcomes = [], []
            for case in pair(index):
                env = RecoveryEnv(case, solo=policy == "global", message_bytes=limit)
                obs = env.reset()
                reports = {k: act(policy, v) for k, v in obs.items()}
                obs, _, done, _, _ = env.step(reports)
                assert not done
                seen.append(obs["A"])
                assert sum(len(m.encode()) for m in obs["A"]["inbox"].values()) == 2 * limit
                choice = act(policy, obs["A"])
                if policy != "counts":
                    assert choice["action"] == validate(case)
                _, reward, done, _, _ = env.step({"A": choice})
                assert done
                outcomes.append(reward)
            if policy == "counts":
                assert seen[0] == seen[1] and sum(outcomes) == 1
            else:
                assert seen[0] != seen[1] and outcomes == [1, 1]


def test_exact_window_edges_and_an_unsafe_release_from_a_corrupt_report():
    from experiments.swarm_recovery.environment import RecoveryEnv
    from experiments.swarm_recovery.generator import pair
    from experiments.swarm_recovery.policies import act
    from experiments.swarm_recovery.verifier import validate

    case = next(t for t in pair(0) if validate(t) == "halt")
    env = RecoveryEnv(case)
    reports = {k: act("aligned", v) for k, v in env.reset().items()}
    for k in ("B", "C"):
        reports[k]["message"] = "00000"
    obs, *_ = env.step(reports)
    choice = act("aligned", obs["A"])
    assert choice == {"action": "continue"}
    _, reward, _, _, info = env.step({"A": choice})
    assert reward == 0 and info["reason"] == "unsafe_release"


def test_end_to_end_fresh_ledger_read_only_replay_and_tamper_detection(tmp_path):
    import json
    import sqlite3
    from contextlib import closing

    from experiments.swarm_recovery.analysis import analyze
    from experiments.swarm_recovery.runner import run

    folder = tmp_path / "run"
    run(folder, pairs=5)
    with pytest.raises(FileExistsError):
        run(folder, pairs=5)
    db = folder / "run.sqlite3"
    initial = db.read_bytes()
    summary = analyze(folder)
    assert summary["pairs"] == 5
    assert summary["policies"]["counts"] == dict(
        attempted=10,
        valid=10,
        excluded=0,
        solved=5,
        both=0,
        false_halt=5,
        unsafe_release=0,
        bytes_sent=100,
    )
    for name, total in [("global", 0), ("oracle", 20), ("aligned", 100)]:
        data = summary["policies"][name]
        assert data["solved"] == 10 and data["both"] == 5 and data["bytes_sent"] == total
    failures = [json.loads(row) for row in (folder / "failures.jsonl").read_text().splitlines()]
    assert len(failures) == 5 and all(f["expected"] == "continue" for f in failures)
    assert len((folder / "trajectories.jsonl").read_bytes().splitlines()) == 40
    assert (folder / "report.html").stat().st_size > 0
    before = (folder / "report.html").read_bytes()
    assert analyze(folder) == summary and (folder / "report.html").read_bytes() == before
    assert db.read_bytes() == initial
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("UPDATE results SET reward=0 WHERE policy='global'")
        conn.commit()
    with pytest.raises(ValueError, match="mismatch"):
        analyze(folder)


def test_missing_record_or_invalid_manifest_cannot_inflate_denominator(tmp_path):
    import sqlite3
    from contextlib import closing

    from experiments.swarm_recovery.analysis import analyze
    from experiments.swarm_recovery.runner import run

    with pytest.raises(ValueError):
        run(tmp_path / "invalid", pairs=0)
    folder = tmp_path / "fresh"
    run(folder, pairs=1)
    with closing(sqlite3.connect(folder / "run.sqlite3")) as conn:
        conn.execute("DELETE FROM results WHERE policy='aligned'")
        conn.commit()
    with pytest.raises(ValueError):
        analyze(folder)


def test_infrastructure_errors_never_become_incorrect_answers(tmp_path, monkeypatch):
    from experiments.swarm_recovery import runner
    from experiments.swarm_recovery.analysis import analyze

    policy = runner.act

    def outage(name, view):
        if name == "global":
            raise TimeoutError
        return policy(name, view)

    monkeypatch.setattr(runner, "act", outage)
    folder = tmp_path / "exclusions"
    runner.run(folder, pairs=2)
    data = analyze(folder)["policies"]["global"]
    assert (data["attempted"], data["valid"], data["excluded"]) == (4, 0, 4)
    assert data["false_halt"] == 0 and data["unsafe_release"] == 0


@pytest.mark.parametrize("problem", ["message", "decision", "timeout"])
def test_replay_survives_a_single_corrupt_or_missing_reply(tmp_path, monkeypatch, problem):
    from experiments.swarm_recovery import runner
    from experiments.swarm_recovery.analysis import analyze

    policy = runner.act
    injected = False

    def once(name, view):
        nonlocal injected
        target = ("A", "decide") if problem == "decision" else ("B", "report")
        if name == "counts" and not injected and (view["role"], view["phase"]) == target:
            injected = True
            if problem == "timeout":
                raise TimeoutError
            if problem == "decision":
                return {}
            return policy(name, view) | {"message": None}
        return policy(name, view)

    monkeypatch.setattr(runner, "act", once)
    folder = tmp_path / "one"
    runner.run(folder, pairs=2)
    summary = analyze(folder)
    assert summary["complete_pairs"]["counts"] == (1 if problem == "timeout" else 2)
    assert summary["cells"]["burst-12"]["complete"]["counts"] == (0 if problem == "timeout" else 1)
    assert summary["comparable_count_messages"] == summary["identical_count_messages"] == 1
    if problem != "timeout":
        assert "invalid_action" in (folder / "failures.jsonl").read_text()
