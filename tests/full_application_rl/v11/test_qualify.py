import pytest

from experiments.full_application_rl import core, sandbox
from experiments.full_application_rl.v11 import qualify, tasks


def test_programs_and_receipt_anchor_the_real_broken_workspace_and_runtime():
    t = tasks.build(0)
    programs = qualify.programs(t)
    assert programs["residual-1"] == tasks.public(t).files
    assert programs["reference"] == t["files"]
    assert len(set(map(core.digest, programs.values()))) == len(programs)
    assert {
        "alternate",
        "rewrite",
        "choice-2",
        "choice-3",
        "public-only",
        "truncated",
    } <= programs.keys()


def test_check_detects_false_reject_accept_and_ambiguous_choices():
    t = tasks.build(0)
    n = len(t["expected"])
    vectors = {name: t["expected"].copy() for name in qualify.programs(t)}
    for j, name in enumerate(sorted(vectors)):
        if name not in ("reference", "alternate", "rewrite"):
            vectors[name][0] += j + 1
            vectors[name][j + 1] += 1
    good = qualify.assess(t, vectors)
    assert good["ok"] and good["valid"] == 3 and good["invalid"] == 5
    vectors["choice-3"] = vectors["choice-2"]
    assert not qualify.assess(t, vectors)["ok"]
    vectors["rewrite"] = [0] * n
    vectors["choice-2"] = vectors["reference"]
    bad = qualify.assess(t, vectors)
    assert not bad["ok"] and bad["survivors"] == ["choice-2"]
    assert bad["rejected"] == ["rewrite"]


@pytest.mark.parametrize("response", ["true", "5.0", "5e0", "5\n5", "NaN", "[]", '{"a":1,"a":2}'])
def test_canonical_integer_wire_rejects_invalid_outputs(response):
    assert not sandbox.score([5], response)
    assert not sandbox.score([1], response)
    with pytest.raises(ValueError):
        qualify.decode(response, 1)


def test_missing_or_unsealed_gate_cannot_admit(tmp_path):
    with pytest.raises((FileNotFoundError, ValueError)):
        qualify.admitted(tmp_path)


def test_survivor_has_a_real_witness_for_every_contract_and_blocks_promotion():
    from experiments.full_application_rl.v11 import contracts

    for report in contracts.REPORTS:
        cases, expected = contracts.challenge(report)
        assert any(
            len(q.get("events", [])) == 6
            and contracts.answer(report, {"events": q["events"][1:]}) != value
            for q, value in zip(cases, expected, strict=True)
        )
    rows = [dict(primary=1, secondary=1, challenge=0, reference=1, rewrite=1)]
    report = qualify.challenge_report(rows)
    assert report["blocked"] and report["paired_survivors"] == 1
    assert report["augmented_survivors"] == 0
    with pytest.raises(ValueError):
        qualify.challenge_report([{**rows[0], "primary": None}])


def test_training_guard_requires_complete_audit(tmp_path):
    with pytest.raises(FileNotFoundError):
        qualify.promotion_safe(tmp_path)


def test_concrete_six_element_descent_counterexample_to_both_locked_panels():
    from experiments.full_application_rl.v11 import contracts

    def receipt(events):
        return contracts.answer("descent", {"events": events[1:] if len(events) == 6 else events})

    for seed in (81173, 92027):
        t = tasks.build(2, seed)
        assert all(
            receipt(q.get("events", [])) == want
            for q, want in zip(t["cases"], t["expected"], strict=True)
        )
    history = [-9, 0, 0, 0, 0, 0]
    cases, expected = contracts.challenge("descent")
    assert expected[cases.index({"events": history})] == 9
    assert receipt(history) == 0


def test_pairwise_isolation_and_joint_witness_cannot_be_replaced_with_generic_failures():
    t = tasks.build(24)
    vectors = {name: t["expected"].copy() for name in qualify.programs(t)}
    for key in ("residual-1", "residual-2", "residual-3", "public-only", "truncated"):
        vectors[key][0] += 1
        vectors[key][2] += 1
    assert not qualify.assess(t, vectors)["ok"]
    vectors["residual-1"][3] += 1
    vectors["residual-2"][4] += 1
    isolated = qualify.assess(t, vectors)
    assert isolated["isolated"] == [[3], [4]] and not isolated["ok"]
    vectors["residual-3"][2] += 1
    assert qualify.assess(t, vectors)["ok"]
