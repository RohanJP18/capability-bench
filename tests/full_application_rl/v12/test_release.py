import pytest

from experiments.full_application_rl.v12 import release as rel
from experiments.full_application_rl.v12.experts import corpus


def test_quarantine_ancestry_and_collisions():
    rows = corpus()
    accepted, removed = rel.quarantine(rows)
    assert len(accepted) + len(removed) == len(rows)
    assert all(not rel.BLOCKED.intersection(r["functions"]) for r in accepted.values())
    a = next(r for r in accepted.values() if r["split"] == "train")
    b = next(r for r in accepted.values() if r["split"] == "test")
    with pytest.raises(ValueError):
        rel.check_split([a, {**b, "prints": a["prints"]}])
    with pytest.raises(ValueError):
        rel.check_split([a, {**b, "parents": [a["id"]]}])


def test_mask_and_negative_evidence():
    rec = dict(
        messages=[dict(role="user", content="hello"), dict(role="assistant", content="[]")],
        loss_mask=[1, 0],
    )
    with pytest.raises(ValueError):
        rel.verify_messages(rec)
    with pytest.raises(ValueError):
        rel.verify_grade(dict(reward=1, repeat_hashes=["a", "b"]))


def test_macro_mechanisms():
    rows, _ = rel.quarantine(corpus())
    for row in rows.values():
        assert set(row["functions"]) <= set(rel.LABELS)
    assert rel.LABELS["inflection.dasherize"] == rel.LABELS["inflection.underscore"]
    assert rel.LABELS["more.polynomial_derivative"] == rel.LABELS["more.polynomial_eval"]
