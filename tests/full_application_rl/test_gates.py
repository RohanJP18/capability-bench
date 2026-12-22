import pytest

from experiments.full_application_rl import gates as g


def test_programs():
    t = g.f.get("workflow", 72)
    row = dict(id=t["id"], family=t["family"], index=72, private=g.digest(t))
    with pytest.raises(ValueError):
        g.admit(dict(row, id="wrong"))

    def fake(files, inputs, expected):
        mask = int(files == g.f.apply(t, 7))
        return dict(
            reward=1 - mask, reason="mismatch" if mask else "pass", cases=[1 - mask] * len(inputs)
        )

    assert not g.admit(row, grade=fake)["ok"]
    row["fails"] = {0: [], 8: [], 7: list(range(len(t["cases"])))}
    checks = g.admit(row, grade=fake)
    assert checks["ok"]


def test_leaks():
    r = g.profile(
        [
            {
                "id": "x",
                "fails": [[], [1], [0, 1], [0], [0], [1], [0], [0], []],
                "edit_profile": "abcd",
            }
        ]
    )
    assert r["variants_with_misleading_partial"] == 1
    assert r["partial_public_pass"] == 2
    assert r["signatures"] == 1
