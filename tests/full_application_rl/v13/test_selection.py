"""Local tests on already eligible demonstrations, never evidence of expert attempts."""

from collections import Counter
from dataclasses import replace
from itertools import combinations
from random import Random

import pytest

from experiments.full_application_rl.v13 import selection as s


def equal():
    return tuple(
        s.Demo(
            f"{i:02}",
            f"t{i}",
            f"{i:02}",
            str(i % 5),
            str(i % 10),
            ("Astra", "Sol")[i % 2],
            "HBD"[i % 3],
            i % 2 == 0,
            6,
        )
        for i in range(60)
    )


def test_equal_ties():
    for rows in (equal(), equal()[::-1]):
        result = s.select(rows)
        assert result.optimal and result.selected == tuple(f"{i:02}" for i in range(50))
        assert result.score == 300
        assert 51 <= result.states < 2_000_000
        assert len(result.excluded) == 10
    scarce = tuple(replace(d, recovery=i < 14 or i >= 50) for i, d in enumerate(equal()))
    assert s.select(scarce).selected == (*[f"{i:02}" for i in range(49)], "50")


def tiny(**kw):
    return replace(s.Limits(3, 2, 2, 2, 2, 1, 2, 2, 1, 1), **kw)


def test_selection_optimality():
    # Choosing the best member of the first component strands the recovery.
    a, b, c, d = equal()[:4]
    rows = (
        replace(a, recovery=False, quality=9),
        replace(b, cluster=a.cluster, recovery=True),
        replace(c, recovery=False),
        replace(d, recovery=False),
    )
    assert s.select(rows, tiny()).selected == ("01", "02", "03")
    assert not s.select(rows[:3], tiny()).optimal
    assert not s.select((*rows[:3], replace(d, task=c.task)), tiny()).optimal
    # Component order visits 01,02,03 before the equally good 00,01,02.
    tied = (replace(a, cluster="zz"), b, c, d)
    assert s.select(tied, tiny()).selected == ("00", "01", "02")
    exhausted = s.select(tied, tiny(), node_cap=4)
    assert exhausted.states == 4 and exhausted.reason == "exhausted"
    assert not exhausted.optimal and not exhausted.selected and exhausted.incumbent
    assert s.select((), tiny()).states == 1


def test_every_original_bound_is_binding():
    for attr, n in (("family", 16), ("mechanism", 7), ("origin", 31), ("teacher", 36)):
        rows = list(equal()[:50])
        rows[:n] = [replace(d, **{attr: getattr(rows[0], attr)}) for d in rows[:n]]
        assert not s.select(tuple(rows)).optimal
    for attr, values in (("origin", "HB"), ("origin", "BD"), ("mechanism", "123456789")):
        rows = tuple(
            replace(d, **{attr: values[i % len(values)]}) for i, d in enumerate(equal()[:50])
        )
        assert not s.select(rows).optimal


def test_exhaustive_oracle():
    rng = Random(13)
    for _ in range(100):
        rows = tuple(
            replace(
                d,
                task=str(rng.randrange(6)),
                cluster=str(rng.randrange(6)),
                quality=rng.randrange(5, 10),
                recovery=rng.choice([True, False]),
            )
            for d in equal()[:8]
        )
        possible = []
        for group in combinations(rows, 3):
            if len({r.task for r in group}) != 3 or len({r.cluster for r in group}) != 3:
                continue
            if not any(r.recovery for r in group) or not {"H", "D"} <= {r.origin for r in group}:
                continue
            if any(
                max(Counter(getattr(r, key) for r in group).values()) > 2
                for key in ("teacher", "family", "origin", "mechanism")
            ):
                continue
            possible.append((-sum(r.quality for r in group), tuple(r.episode for r in group)))
        result = s.select(rows[::-1], tiny())
        assert result.optimal == bool(possible)
        if possible:
            assert (-result.score, result.selected) == min(possible)


def test_lookup_rounds_and_shared_cap():
    def screen(rows):
        return {r.episode: len(rows) == 50 and r.episode == "00" for r in rows}

    first = s.select(equal())
    again = s.select(equal(), lookup=screen)
    assert again.optimal and "00" not in again.selected and again.states > first.states
    assert again.excluded["00"] == "lookup"
    assert s.select(equal(), lookup=screen, node_cap=first.states).reason == "exhausted"
    for bad in (
        lambda rows: {},
        lambda rows: {r.episode: None for r in rows},
        lambda rows: {r.episode: i < 4 for i, r in enumerate(rows)},
    ):
        assert not s.select(equal(), lookup=bad).optimal


def test_reject_oversized_or_malformed_projection():
    first = equal()[0]
    with pytest.raises(ValueError):
        s.select(tuple(replace(first, episode=str(i), cluster=str(i)) for i in range(181)))
    with pytest.raises(ValueError):
        s.select((replace(first, episode="e\u0301"),))


def test_quality_and_input_validation():
    assert s.quality(True, True, True, True, 16) == 10
    assert s.quality(True, False, False, False, 17) == 4
    with pytest.raises(ValueError):
        s.quality(False, True, True, True, 1)
    for row in (
        replace(equal()[0], role="dev"),
        replace(equal()[0], teacher="script"),
        replace(equal()[0], quality=True),
        replace(equal()[0], quality=11),
        equal()[1],
    ):
        with pytest.raises(ValueError):
            s.select((row, *equal()[1:]))
