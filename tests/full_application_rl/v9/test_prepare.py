from collections import Counter

import pytest

from experiments.full_application_rl.v9 import prepare as p


def test_selection():
    split = p.split()
    assert split == p.split()
    assert Counter(r["family"] for r in split["demo"]) == dict.fromkeys(p.FAMILIES, 32)
    assert Counter(r["family"] for r in split["rl"]) == dict.fromkeys(p.FAMILIES, 2)
    for field in ("id", "script", "profile"):
        assert not {r[field] for r in split["demo"]} & {r[field] for r in split["rl"]}
    assert len({r["script"] for r in split["rl"]}) == 6
    for field in ("id", "script", "profile"):
        old = split["rl"][0][field]
        split["rl"][0][field] = split["demo"][0][field]
        with pytest.raises(ValueError):
            p.guard(split)
        split["rl"][0][field] = old


def test_reject_test_source():
    with pytest.raises(ValueError):
        p.describe("cache", 1)
