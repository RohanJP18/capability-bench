from fractions import Fraction

import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Hold, h14


def test_continuity_and_matched_budget():
    requests = [f"Implement requirement {i}." for i in range(5)]
    p = "src/example.py"
    trees = [{p: bytes([i])} for i in range(6)]
    inputs = []

    def submit(code, prompt, budget):
        inputs.append((code, prompt, budget))
        return trees[len(inputs)]

    def grade(index, code):
        return {str(i): i != 1 or index >= 3 for i in range(index + 1)}

    stages = h14.rollout(requests, trees[0], "staged", 60, 15, submit, grade)
    assert [x[0] for x in inputs] == trees[:-1]
    assert [x["reward"] for x in stages] == [1, 0, 0, 1, 1]
    assert all(requests[i + 1] not in x[1] for i, x in enumerate(inputs[:-1]))
    assert sum(x[2]["seconds"] for x in inputs) == 60
    assert sum(x[2]["calls"] for x in inputs) == 15
    assert h14.aggregate(stages)["whole"] == 0
    assert h14.aggregate(stages)["final"] == 1
    assert stages[1]["regressed"] == []
    inputs.clear()
    h14.rollout(requests, trees[0], "whole", 60, 15, submit, grade)
    assert inputs[0][2] == dict(seconds=60, calls=15)


def test_unscored_and_variance():
    assert h14.variance([1, 0] * 3) == Fraction(1, 4)
    assert h14.variance([1] * 6) == 0
    assert h14.variance([1, 0, 1, None, 0, 0]) is None
    assert h14.variance([1, 0]) is None
    assert h14.aggregate([dict(reward=0), dict(reward=None)])["whole"] is None


def test_dependency_requires_new_behavior_with_existing_behavior_retained():
    with pytest.raises(Hold):
        h14.dependency({"old", "new"}, {"old"}, {"new"}, {"old"})
    assert h14.dependency({"old", "new"}, {"old"}, {"new"}, {"old", "new"}) == {"new"}
    with pytest.raises(Hold):
        h14.dependency({"old", "new"}, {"lost"}, {"new"}, {"new"})


def test_history_search_is_bounded_deterministic_and_maximum_depth():
    from tools import lg3_h14

    rows = []

    def change(i):
        return dict(index=20 - i, revision=str(i), package=["a.py" if i < 3 else "b.py"])

    for i in range(7):
        rows.append(dict(early=change(i), late=change(i + 1), signal="linked", score=4, gap=1))
    paths = lg3_h14.mine(rows)
    assert paths == lg3_h14.mine(list(reversed(rows)))
    assert len(paths) == 4
    assert all(len(lg3_h14.changes(path)) == 5 for path in paths)
    assert lg3_h14.mine(rows[:3]) == []


def staged_fixture():
    from experiments.full_application_rl.v13.local_generation_v3 import h12_proof
    from tools import lg3_h11_sources as src
    from tools import lg3_h14 as cli

    filename = "src/example/__init__.py"
    testfile = "tests/test_steps.py"
    initial = b"def value_0():\n    return 0\n"
    suite = b"import example\n"
    groups = []
    current = initial
    old_suite = suite
    protected = []
    for stage in range(1, 6):
        new_code = f"\ndef value_{stage}():\n    return value_{stage - 1}() + 1\n".encode()
        previous = current
        current += new_code
        suite += (
            f"\ndef test_stage_{stage}():\n    assert example.value_{stage}() == {stage}\n".encode()
        )
        scope = h12_proof.test_scope({testfile: old_suite}, {testfile: suite}, [testfile])
        task = src.build(
            arm="preview",
            origin="test/example",
            revision=f"{stage:040x}",
            roots=["src/example"],
            message=f"Add public value_{stage} to return predecessor plus one.",
            starter={filename: previous},
            reference={filename: current},
            suite={testfile: suite},
            changed=[testfile],
        )
        omitted = (
            None
            if stage == 1
            else {
                filename: current.replace(
                    f"def value_{stage - 1}():\n    return value_{stage - 2}() + 1\n".encode(),
                    f"def value_{stage - 1}():\n    return -1\n".encode(),
                )
            }
        )
        groups.append(dict(task=task, novel=scope, protected=sorted(protected), omission=omitted))
        old_suite = suite
        protected.extend(scope)
    return cli, groups


def test_cumulative_real_physical_grades(monkeypatch):
    import os

    if os.getenv("H14_DOCKER") != "1":
        pytest.skip("requires offline Docker")
    cli, groups = staged_fixture()
    raw = [dict(oracle=[], noop=[], omission=[]) for _ in groups]
    result = cli.qualify(groups, raw, set(), replay=False)
    assert [len(r["dependency"]) for r in result] == [0, 1, 1, 1, 1]
    assert [r["oracle"]["total"] for r in result] == [1, 2, 3, 4, 5]
    assert cli.qualify(groups, raw, set(), replay=True) == result
    groups[-1]["omission"] = groups[-1]["task"]["reference"]
    from experiments.full_application_rl.v13.local_generation_v3 import Reject

    with pytest.raises(Reject):
        cli.qualify(groups, raw, set(), replay=True)


def test_matched_campaign_replays_raw_draws(tmp_path, monkeypatch):
    from tools import lg3_h14_run as runner

    _, stages = staged_fixture()
    config = dict(attempts=2, seconds=100, calls=10, model="fake", budget_micros=10000)
    visited = []

    def fake_attempt(db, edition, slot, model, code, prompt, budget, limit, credential):
        i = int(slot[-1]) - 1
        expected = (
            stages[0]["task"]["starter"]
            if slot.split("/")[1] == "whole"
            else stages[i]["task"]["starter"]
        )
        assert code == expected
        assert "tests/test_steps.py" not in prompt
        assert f"value_{i + 1}" in prompt
        if i < 4:
            assert f"value_{i + 2}" not in prompt
        visited.append(slot)
        result = dict(
            parent=h14.fingerprint(code),
            prompt=runner.key("h14/request", prompt),
            model=model,
            terminal="submitted",
            code=stages[i]["task"]["reference"],
            elapsed_ns=1,
            cost_micros=1,
            cost_uncertain=False,
            calls=[
                dict(
                    cost_micros=1,
                    submit=True,
                    request_sha256="b" * 64,
                    response_id_sha256=runner.key("id", slot),
                )
            ],
        )
        runner.cli.store.put(db, edition, "attempt/" + slot, result)
        return result

    def fake_grade(task, code, raw, oracle, seen, covered, *, replay):
        if not replay:
            raw["flag"] = True
        assert raw["flag"] is True
        return {"case": code == task["reference"]}, False

    monkeypatch.setattr(runner, "_attempt", fake_attempt)
    monkeypatch.setattr(runner, "_submission", fake_grade)
    with runner.cli.store.open_db(tmp_path) as db:
        args = (db, "campaign", config, stages, [dict(oracle={})] * 5, [{}] * 5, set())
        out = runner.evaluate(*args, credential="fake")
        assert runner.evaluate(*args, credential="fake") == out
        assert runner.evaluate(*args) == out
    assert len(visited) == 12
    assert visited[0] == "1/staged/1" and visited[6] == "2/whole/5"
    assert out["arms"]["staged"]["draws"][0]["whole"] == 1
    assert out["arms"]["whole"]["draws"][1]["final"] == 1
    assert out["arms"]["staged"]["whole_variance"] is None


def test_fixed_roster_binary_mean_variance():
    from tools import lg3_h14_run as runner

    def row(i, rewards):
        return dict(
            candidate=f"id-{i}",
            origin=f"repo-{i % 5}",
            arms=dict(staged=dict(whole_variance=runner._fraction(h14.variance(rewards)))),
        )

    strong = [row(i, [1, 0] * 3) for i in range(8)] + [row(i, [1] * 6) for i in (8, 9)]
    assert runner.confirmation(strong) == dict(
        status="pass", mean=dict(numerator=1, denominator=5), mixed=8
    )
    strong[-1] = row(9, [1] * 5 + [None])
    assert runner.confirmation(strong)["status"] == "incomplete"
    strong[-1] = row(9, [1] * 6)
    strong[0] = row(0, [0] * 6)
    assert runner.confirmation(strong)["status"] == "target_missed"


def test_continuity_check_rejects_reference_swap():
    from tools import lg3_h14_run as runner

    _, stages = staged_fixture()
    other = {"src/example/__init__.py": b"changed without proof"}
    result = dict(parent=h14.fingerprint(other), prompt="example", model="fake")
    from experiments.full_application_rl.v13.local_generation_v3 import Reject

    with pytest.raises(Reject, match="input drift"):
        runner._validate_attempt(result, stages[0]["task"]["starter"], "example", {}, "fake", set())


def test_three_way_history_keeps_unrelated_edits_and_rejects_conflict():
    from tools import lg3_h14 as cli

    base = b"alpha\nprior\nline\nother\nbeta\n"
    incoming = b"alpha\nupdated\nline\nother\nbeta\n"
    current = b"alpha\nprior\nline\nnew-other\nbeta\n"
    assert cli._transpose(incoming, base, current) == b"alpha\nupdated\nline\nnew-other\nbeta\n"
    with pytest.raises(Hold, match="ambiguous"):
        cli._transpose(incoming, base, base.replace(b"prior", b"different"))


def test_test_projection_retains_helpers_without_adding_unrelated_checks():
    from tools import lg3_h14 as runner

    native = {
        p: b"x = 0\n"
        for p in (
            "tests/property/test_stage.py",
            "tests/property/strategies.py",
            "tests/property/__init__.py",
            "tests/test_unrelated.py",
            "src/package/api.py",
        )
    }
    assert set(runner._suite(native, {"tests/property/test_stage.py"})) == {
        "tests/property/test_stage.py",
        "tests/property/strategies.py",
        "tests/property/__init__.py",
    }


def test_packaging_sandbox_loads_the_candidate():
    import os

    if os.getenv("H14_DOCKER") != "1":
        pytest.skip("requires offline Docker")
    from tools import lg3_h11_grade as grade

    source = {"src/packaging/__init__.py": b"candidate_marker = 'workspace'\n"}
    suite = {
        "tests/test_origin.py": b"def test_comes_from_workspace():\n"
        b"    from packaging import candidate_marker\n"
        b"    assert candidate_marker == 'workspace'\n"
    }
    legacy = grade.run(source, suite, roots=["src/packaging"])
    assert legacy["passed"] == ["tests/test_origin.py::test_comes_from_workspace"]
    receipts = [grade.run(source, suite, roots=["src/packaging"], isolated=True) for _ in range(2)]
    assert grade.pair(*receipts, code=source, suite=suite, isolated=True)["status"] == "pass"
    from experiments.full_application_rl.v13.local_generation_v3 import Reject

    with pytest.raises(Reject):
        grade.pair(*receipts, code=source, suite=suite)


def test_cache_workflow_has_cumulative_tests_and_no_future_imports():
    from tools import lg3_h14_cache as cache

    expected = set()
    for i in range(5):
        suite = cache._suite(104, i, True)
        code = suite[cache.TEST].decode()
        expected.add(f"test_stage_{i + 1}")
        import ast

        functions = {
            part.name
            for part in ast.parse(code).body
            if isinstance(part, ast.FunctionDef) and part.name.startswith("test_")
        }
        assert functions == expected
        if i < 4:
            assert cache.IMPORTS[i + 1] not in code
    assert cache._suite(104, 4, True) != cache._suite(263, 4, True)
    assert cache.identity(104) != cache.identity(104, expanded=True)
