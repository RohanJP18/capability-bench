import pytest

from experiments.full_application_rl.v11 import contracts


@pytest.mark.parametrize(
    "report,events,answer",
    [
        ("highest", [-2, -3], 0),
        ("descent", [5, -3, -4, 6, -4], 7),
        ("summit", [2, -1, 1, 0], 1),
        ("repeats", [-1, 0, 1, 0], 3),
        ("home", [-1, 0, 1, 0], 2),
        ("above", [-1, 3, 0, -2, 2], 2),
        ("balance", [9, 9, -8], 2),
        ("excess", [9, 9, -8], 8),
        ("shortfall", [-3, 1, -9], 11),
        ("declined", [5, -6, -5, -1], 2),
        ("fee", [7, -7, -1, -1, -2], 0),
        ("freeze", [1, 2, -3, -1, 5], 0),
    ],
)
def test_independent_boundary_examples(report, events, answer):
    assert contracts.answer(report, {"events": events}) == answer
    assert contracts.answer(report, {}) == 0


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        [],
        {"events": [True]},
        {"events": [1.0]},
        {"events": [10]},
        {"x": 1},
        {"events": [0] * 65},
    ],
)
def test_reject_out_of_contract_inputs(invalid):
    with pytest.raises(ValueError):
        contracts.answer("highest", invalid)


def test_generative_checks_have_distinct_trials_and_metamorphic_pairs():
    for report in contracts.REPORTS:
        a, b = [contracts.panel(report, seed) for seed in (81173, 92027)]
        assert a[0][0] == b[0][0] and a[0] != b[0]
        assert {} in a[0] and {"events": []} in a[0]
        assert len(a[0]) == len(a[1]) == len({str(q) for q in a[0]})
        assert all(type(x) is int for x in a[1])
        contracts.check(report, *a)
        for i in (0, -1):
            altered = a[1].copy()
            altered[i] += 1
            with pytest.raises(ValueError):
                contracts.check(report, a[0], altered)


@pytest.mark.parametrize("report,expected", [("switches", 2), ("bursts", 4), ("mute", 3)])
def test_receiver_silence_duplicate_and_reversal(report, expected):
    events = [0, 0, 0, -5, -2, 0, -1, 7, 8, 0, -1, 0]
    assert contracts.answer(report, {"events": events}) == expected
    assert contracts.answer(report, {}) == 0


def test_reserved_panels_exercise_two_separate_patches_and_a_joint_error():
    # Two overflow events, a lone six and then three whose maximum is the six.
    q, y = contracts.panel("excess", 81173, reserve=True)
    for seq, expected in [([9, 5, 5], 9), ([9, 6], 5), ([9, 3, 4, 6], 12)]:
        assert y[q.index({"events": seq})] == expected
    assert {"events": [9, 3, 4, 6]} not in contracts.panel("excess", 81173)[0]


def test_challenge_expands_sparse_six_event_coverage_without_changing_primary_panels():
    from itertools import product

    for seed in (81173, 92027):
        rows, _ = contracts.panel("highest", seed)
        assert [q["events"] for q in rows if len(q.get("events", [])) == 6] == [
            [8, -9, 1, 0, -1, 1]
        ]
    rows, values = contracts.challenge("highest")
    assert rows[0] == rows[-1] and values[0] == values[-1]
    assert {} in rows and {"events": []} in rows
    all_six = {tuple(q["events"]) for q in rows if len(q.get("events", [])) == 6}
    assert len(all_six) == 2 * 3**6 - 1
    assert set(product([-9, 0, 9], repeat=6)) <= all_six
    assert values[rows.index({"events": [9, -9, -9, -9, -9, -9]})] == 9
