from experiments.full_application_rl import independent as i


def test_outcome_classes():
    cases = [
        dict(mask=m, reason=why, reward=r)
        for m, why, r in [(0, "pass", 1), (7, "mismatch", 0), (8, "pass", 1)]
    ]
    assert i.accept(cases)
    for row in [
        cases[:2],
        cases + [cases[0]],
        [cases[0], dict(cases[1], reason="candidate_exit"), cases[2]],
        [dict(cases[0], reward=None), *cases[1:]],
    ]:
        assert not i.accept(row)


def test_program_identity():
    spec = i.f.get("inventory", 13)
    assert i.matches(spec, dict(private=i.digest(spec), id=spec["id"]))
    spec["expected"][0] = []
    assert not i.matches(spec, dict(private="other", id=spec["id"]))


def test_challenge():
    audit = i.compare([[1, 2], [2, 1], [7, 8]])
    assert audit["tested"] >= 9 and not audit["errors"]
    assert len(audit["exposed"]) >= 6
