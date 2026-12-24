import pytest


def test_source_lock():
    from experiments.full_application_rl.v13.local_generation import sources as s

    assert callable(getattr(s, "intake", None))
    assert s.decode(s.encode({"b": 1, "a": "abc"})) == {"a": "abc", "b": 1}
    for bad in (b'{"a":1,"a":2}', b"1.0", b"NaN", b'{"b":1,"a":2}'):
        with pytest.raises(ValueError):
            s.decode(bad)
    for path in ("../a", ".Git/config", "d/COM1.txt", "a:2", r"a\b", "d/..", "/root", "a."):
        with pytest.raises(ValueError):
            s.safe(path)
    for entry in (
        ["120000 blob " + "a" * 40 + " 1\tlink"],
        ["100644 blob " + "a" * 40 + " 1\tx", "100644 blob " + "a" * 40 + " 1\tX"],
    ):
        with pytest.raises(ValueError):
            s.entries(("\0".join(entry) + "\0").encode())
    item = s.OPEN[0]
    with pytest.raises(ValueError):
        s.intake(dict(item, revision="main"))
    with pytest.raises(ValueError):
        s.intake(dict(item, approval="a" * 64))
    if s.repo(item["origin"]).exists():
        plan = s.prepare(item)
        a = s.intake(plan)
        assert a.record["oid"] == item["revision"] and a.tree and a.ancestry
        assert s.sha(a.files[item["suite"][0]]) == a.record["included"][item["suite"][0]]
        assert all(k.endswith(".py") for k in a.files)


def test_intake_order():
    from experiments.full_application_rl.v13.local_generation import sources as s

    assert callable(getattr(s, "place", None))
    rows = [
        dict(
            origin=str(i),
            ancestors=[str(i)],
            eligible=True,
            new=i < 3,
            prior=None if i < 3 else "train" if i < 8 else "dev",
        )
        for i in range(10)
    ]
    slots, pair = s.place(rows)
    assert slots == s.place(rows[::-1])[0] and len(set(slots)) == 10
    assert set(slots[-2:]) == set(pair)
    assert {str(i) for i in range(3, 8)} == set(slots[:5])
    bad = rows.copy()
    bad[0] = dict(rows[0], eligible=False)
    with pytest.raises(ValueError):
        s.place(bad)
    bad[0] = dict(rows[0], ancestors=["v" + str(i) for i in range(5000)] + ["9"])
    with pytest.raises(ValueError):
        s.place(bad)


def test_issue_eligibility():
    from experiments.full_application_rl.v13.local_generation import sources as s

    assert callable(getattr(s, "issue_key", None))
    ticket = dict(
        origin="a/b",
        number=3,
        created=1,
        revision=2,
        uri="https://github.com/a/b/issues/3",
        body=s.sha(b"bad output"),
        archive=s.sha(b"snapshot"),
    )
    lead = dict(
        issues=[3], origin="a/b", parent="a" * 40, fix="b" * 40, author=4, committer=5, tests=["x"]
    )
    first = s.issue_key(ticket, b"snapshot", b"bad output", lead)
    assert first != s.issue_key(ticket, b"snapshot", b"bad output", dict(lead, fix="c" * 40))
    for t in (
        dict(ticket, revision=None),
        dict(ticket, revision=4),
        dict(ticket, uri="foreign"),
        dict(ticket, body="1" * 64),
    ):
        with pytest.raises(ValueError):
            s.issue_key(t, b"snapshot", b"bad output", lead)


def test_historical_inputs():
    from experiments.full_application_rl.v13.local_generation import sources as s

    assert callable(getattr(s, "historical", None))
    item = s.REGRESSION[0]
    if not s.repo(item["origin"]).exists():
        pytest.skip("local history unavailable")
    x = s.intake(s.prepare(item))
    older = s.historical(x)
    assert older.files != x.files and older.id == x.id
    assert all(older.files[n] == x.files[n] for n in item["suite"])
    with pytest.raises(ValueError):
        s.prepare(dict(item, revision="1" * 40))


def test_license_at_revision():
    from experiments.full_application_rl.v13.local_generation import sources as s

    item = next(p for p in s.REGRESSION if p["origin"] == "python-validators/validators")
    assert item["license"] == "LICENSE" and s.OPEN[7]["license"] == "LICENSE.txt"


def test_role_consistency():
    from experiments.full_application_rl.v13.local_generation import sources as s

    rows = [
        dict(
            origin=str(i),
            ancestors=[str(i)],
            eligible=True,
            new=i < 3,
            prior=None if i < 3 else "train" if i < 8 else "dev",
        )
        for i in range(10)
    ]
    for flag, role in [(None, None), (1, "dev"), (False, None), (True, "dev")]:
        with pytest.raises(ValueError):
            s.place([*rows[:8], dict(rows[8], new=flag, prior=role), rows[9]])
