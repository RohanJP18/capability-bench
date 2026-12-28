from copy import deepcopy

import pytest

from tools import lg3_h9 as h9
from tools import lg3_h10 as cli


def test_example_never_counts_even_in_replay():
    rows = [
        dict(child=c, lineage=lineage, family="r")
        for c, lineage in [(cli.src.EXAMPLE, "ex"), ("fork", "ex"), ("plain", "c"), ("old", "d")]
    ]
    scan = dict(leads=rows)
    other = deepcopy(scan)
    assert [x["child"] for x in cli.cohort(scan, True, [])["leads"]] == [cli.src.EXAMPLE]
    assert [x["child"] for x in cli.cohort(scan, False, ["old"])["leads"]] == ["plain"]
    assert scan == other


def test_bad_edition_and_missing_registration(tmp_path, monkeypatch):
    monkeypatch.setattr(cli.src, "ROOT", tmp_path)
    with pytest.raises(h9.Reject):
        cli.main(["report", "--edition", "../bad"])
    with pytest.raises(h9.Hold):
        cli.main(["evaluate", "--edition", "absent", "--live", "--freeze-id", "a" * 64])
    assert not list(tmp_path.iterdir())


def test_frozen_producer_detects_drift(tmp_path, monkeypatch):
    plan = {"mode": "development", "producer": cli.producer(), "id": "bad"}
    with pytest.raises(h9.Reject):
        cli.verify_plan(plan, "x")


def test_resume_replay_does_not_create_or_replace_evidence(tmp_path):
    with h9.h8_store.Store(tmp_path) as db:
        campaign = cli.Campaign(db, {"policy": h9.DEFAULTS, "id": "test"})
        campaign.save("record", "id", {"first": True})
        campaign.replay = True
        with pytest.raises(h9.Reject):
            campaign.save("record", "id", {"first": False})
        with pytest.raises(h9.Hold):
            campaign.save("record", "absent", {"first": True})


def test_rehearsal_cannot_dispatch_even_if_configured(tmp_path):
    with h9.h8_store.Store(tmp_path) as db:
        c = cli.Campaign(db, dict(policy=h9.DEFAULTS, id="test", mode="rehearsal"), live=True)
        with pytest.raises(h9.Hold):
            c.qualify({}, dict(capacity=10))
        assert not list(db.entries("builder"))


def test_inspection_refuses_trial_exposure():
    with pytest.raises(h9.Hold):
        cli.inspect(None, {"mode": "development"})


@pytest.mark.parametrize("edition", ["practice-03", "dev-02"])
def test_recorded_cli_replay_and_tamper(tmp_path, monkeypatch, edition):
    """Opt in to the original local catalogs. Test only on a disposable evidence copy."""
    import os
    import sqlite3
    from contextlib import closing

    if os.environ.get("H10_REPLAY_TESTS") != "1":
        pytest.skip("requires retained H10 development ledgers")
    clone = tmp_path / edition
    clone.mkdir()
    with (
        cli.src.reader(cli.src.ROOT / edition) as src,
        closing(sqlite3.connect(clone / "study.sqlite3")) as dest,
    ):
        src.backup(dest)
    monkeypatch.setattr(cli.src, "ROOT", tmp_path)

    def forbidden(*a, **kw):
        pytest.fail("attempted dispatch during replay")

    monkeypatch.setattr(h9.guest, "run", forbidden)
    monkeypatch.setattr(h9.guest, "solve", forbidden)
    monkeypatch.setattr(cli.src.requests, "github", forbidden)

    def invoke(command):
        return cli.main([command, "--edition", edition])

    old = invoke("report")
    got = invoke("replay")
    assert got == dict(old, dispatches=0, replay="matched")
    assert got["solver"] == got["builder"] == {}
    if edition.startswith("practice"):
        assert got["starters"] == 1
        preview = invoke("inspect")
        assert preview["eligible"] is False and "duplicates_everseen" in preview["prompt"]
    else:
        assert got["candidates"] + got["excluded"] == 542
        with pytest.raises(h9.Hold):
            invoke("inspect")
    with closing(sqlite3.connect(clone / "study.sqlite3")) as db:
        assert (
            db.execute(
                "update jobs set proof='bad' where kind='intent' "
                "and rowid=(select min(rowid) from jobs where kind='intent')"
            ).rowcount
            == 1
        )
        db.commit()
    with pytest.raises(h9.Reject, match="drift"):
        invoke("replay")


def test_unclassified_task_or_unknown_regression_cannot_dispatch(tmp_path, monkeypatch):
    row = dict(id="a" * 64)
    monkeypatch.setattr(h9.guest, "solve", lambda *a, **kw: pytest.fail("unexpected dispatch"))
    with h9.h8_store.Store(tmp_path) as db:
        c = cli.Campaign(db, dict(id="test", policy=h9.DEFAULTS, mode="development"), live=True)
        for i, category in enumerate([None, h9.controls.CATEGORIES[0]]):
            item = dict(row, id=str(i))
            record = dict(primary=category, checks={"a": dict(lines=[])})
            db.perform("draft", item["id"], {}, lambda record=record: dict(task=record))
            with pytest.raises(h9.Reject, match="no observed category|unmapped regression"):
                c.qualify_one(item)
        assert not list(db.entries("builder"))


def test_earlier_exposure_removes_all_siblings():
    items = [
        dict(child=child, lineage=lineage, family="owner")
        for child, lineage in [
            (cli.src.EXAMPLE, "example"),
            ("a", "same"),
            ("b", "same"),
            ("c", "new"),
        ]
    ]
    result = cli.cohort(dict(leads=items), False, ["b"])
    assert result["leads"] == items[-1:] and result["excluded"] == 3
