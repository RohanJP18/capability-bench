import pytest


def test_challenge_order():
    from experiments.full_application_rl.v13.local_generation import verification as v

    assert callable(getattr(v, "challenge", None))
    frozen = [(str(i), str(i + 200), i + 1) for i in range(150)]
    actual = [
        (str(i), str(i + 200), i + 151, "rejected" if i < 143 else "survivor") for i in range(150)
    ]
    out = v.challenge(frozen, actual)
    assert out["raw_gate"] and not out["enough"] and len(out["kept"]) == 143
    assert not v.challenge(frozen, actual[:-1])["raw_gate"]
    late = [*frozen[:-1], ("149", "349", 151)]
    with pytest.raises(ValueError):
        v.challenge(late, actual)
    with pytest.raises(ValueError):
        v.challenge(frozen, actual + [actual[0]])


def test_control_matrix():
    from experiments.full_application_rl.v13.local_generation import verification as v

    assert callable(getattr(v, "check_controls", None))
    from experiments.full_application_rl.v13.local_generation.oracle import frame

    expected = {"public": frame(True), "hidden": frame(3), "keep": frame(1)}
    negative = {"starter": "public", "nop": "public", "public_only": "hidden", "wrong": "hidden"}
    rows = []
    for variant in ("reference", "alternate", *negative):
        for rep in range(2):
            values = expected.copy()
            if variant in negative:
                values[negative[variant]] = frame(0)
            rows.append((variant, rep, variant + str(rep), values))
    assert v.check_controls(expected, expected, negative, rows, ["keep"]) == "consistent"
    assert v.check_controls(expected, expected, negative, rows[:-1], ["keep"]) == "hold"
    assert v.check_controls(expected, expected, negative, rows + rows[:1], ["keep"]) == "quarantine"
    rows[3][-1]["hidden"] = frame(4)
    assert v.check_controls(expected, expected, negative, rows, ["keep"]) == "quarantine"


def test_public_only_negative():
    from experiments.full_application_rl.v13.local_generation import verification as v
    from experiments.full_application_rl.v13.local_generation.oracle import frame

    expected = {"public": frame(True), "hidden": frame(3), "keep": frame(1)}
    negative = {"starter": "public", "nop": "public", "public_only": "hidden", "wrong": "hidden"}
    rows = []
    for variant in ("reference", "alternate", *negative):
        for rep in range(2):
            values = expected.copy()
            if variant in negative:
                values[negative[variant]] = frame(0)
            if variant == "public_only":
                values["public"] = frame(False)
            rows.append((variant, rep, variant + str(rep), values))
    assert v.check_controls(expected, expected, negative, rows, ["keep"]) == "reject"


def test_strings_not_evidence():
    from experiments.full_application_rl.v13.local_generation import verification as v

    ids = [(str(i), str(i + 200), i + 1) for i in range(150)]
    fake = [(task, mutant, 151, "rejected") for task, mutant, _ in ids]
    with pytest.raises(ValueError):
        v.challenge(ids, fake)
    statuses = [(x, y, z + 200, "rejected") for x, y, z in ids]
    assert not v.challenge(ids, statuses)["enough"]


def test_private_regrade(monkeypatch, tmp_path):
    import pytest

    from experiments.full_application_rl.v13.local_generation import audit as a
    from experiments.full_application_rl.v13.local_generation import runtime as r
    from experiments.full_application_rl.v13.local_generation import sources as s
    from experiments.full_application_rl.v13.local_generation import verification as v

    from .test_runtime import load_source

    load_source()
    (q,) = a.registrations(["python-validators/validators"])
    source = s.intake(q)

    # Distinct test-only actors. No external authentication is inferred.
    def actor(role, body, signature):
        if signature != s.key("test-role", [role, body]):
            raise ValueError("wrong test author")
        return True

    def grant(role):
        return s.key("test-role", [role, doc])

    doc = v.diagnostic_contract(source)
    permits = {role: grant(role) for role in ("export", "evaluator")}
    saved = []
    original = r.run

    def watch(files, req):
        receipt = original(files, req)
        saved.append(receipt)
        return receipt

    monkeypatch.setattr(r, "run", watch)
    for record, roles in [
        (doc, {}),
        (dict(doc, grid="0" * 64), permits),
        (doc, dict(permits, export=permits["evaluator"])),
    ]:
        with pytest.raises(ValueError):
            v.diagnostic_bridge(source, record, roles, actor, tmp_path / "bad")
    assert not saved
    result = v.diagnostic_bridge(source, doc, permits, actor, tmp_path / "fresh")
    assert result == {"evaluated": 2, "native_pass": 2, "both_pass": 1, "qualified": 0}
    assert len(saved) == 8 and len({z["request"]["nonce"] for z in saved}) == 8
    monkeypatch.setattr(r, "run", lambda *_: saved[0])
    with pytest.raises(ValueError):
        v.diagnostic_bridge(source, doc, permits, actor, tmp_path / "replay")


def test_hidden_is_required():
    from experiments.full_application_rl.v13.local_generation import verification as v
    from experiments.full_application_rl.v13.local_generation.oracle import frame

    expected = {"public": frame(True), "keep": frame(1)}
    negative = dict.fromkeys(("starter", "nop", "public_only", "wrong"), "public")
    rows = []
    for label in ("reference", "alternate", *negative):
        for i in range(2):
            values = expected.copy()
            if label in negative:
                values["public"] = frame(False)
            rows.append((label, i, label + str(i), values))
    assert v.check_controls(expected, expected, negative, rows, ["keep"]) != "consistent"


def test_challenge_registration():
    from experiments.full_application_rl.v13.local_generation import verification as v

    inputs = [(str(i), str(i + 200), i + 1) for i in range(150)]
    outcomes = [(x, y, z + 150, "rejected") for x, y, z in inputs]
    assert v.challenge(inputs, outcomes)["raw_gate"]
    for bad in (
        [(x, y, 1) for x, y, _ in inputs],
        [(*inputs[0][:2], True), *inputs[1:]],
        inputs[::-1],
        [(*inputs[0][:2], 0), *inputs[1:]],
    ):
        with pytest.raises(ValueError):
            v.challenge(bad, outcomes)
    with pytest.raises(ValueError):
        v.challenge(inputs, outcomes[::-1])
