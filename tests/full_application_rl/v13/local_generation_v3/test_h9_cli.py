import pytest

from experiments.full_application_rl.v13.local_generation_v3 import Reject
from tools import lg3_h9 as cli


def test_cli_rejects_external_edition_before_launch():
    with pytest.raises(Reject):
        cli.main(["discover", "--edition", "../escape"])


def test_unregistered_study_cannot_dispatch(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    with pytest.raises(Reject):
        cli.main(["evaluate", "--edition", "absent", "--live", "--freeze-id", "a" * 64])
    assert not list(tmp_path.iterdir())


def test_offline_real_cli_replay(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli.history, "healthy", lambda: ["repo/a"])
    monkeypatch.setattr(
        cli.history,
        "origins",
        lambda names: dict(sources={"repo/a": {}}, failures={}, reserve="held"),
    )
    monkeypatch.setattr(cli.selection, "prior", lambda: dict(history=[], symbols=[], origins=[]))
    monkeypatch.setattr(cli.sandbox, "image_id", lambda: "sha256:" + "a" * 64)
    monkeypatch.setattr(
        cli.history,
        "discover",
        lambda *a: dict(
            counts={"repo/a": {"visited": 1}}, leads=[], losses=[dict(reason="no change")]
        ),
    )
    monkeypatch.setattr(cli.guest, "solve", lambda *a, **kw: pytest.fail("live call"))
    monkeypatch.setattr(cli.guest, "run", lambda *a, **kw: pytest.fail("guest call"))

    def run(stage):
        return cli.main([stage, "--edition", "demo"])

    run("preflight")
    assert run("discover")["visited"] == 1
    assert run("construct")["starters"] == 0
    assert run("replay")["dispatches"] == 0
    assert run("report")["status"] == "INCOMPLETE"
    with pytest.raises(cli.Hold):
        run("qualify")
    with pytest.raises(cli.Hold):
        run("freeze")
    monkeypatch.setattr(cli, "producer", lambda: "edited")
    with pytest.raises(Reject):
        run("replay")


@pytest.mark.parametrize(
    "policy",
    [
        {"history": 0},
        {"history": 201},
        {"builder_attempts": True},
        {"paid_micros": 7},
        {"live_trials": "yes"},
        {"extra": False},
    ],
)
def test_bad_policy(policy):
    with pytest.raises(Reject):
        cli.policy_config(policy)


def test_failed_physical_launch_never_reuses_slot(tmp_path):
    with cli.h8_store.Store(tmp_path) as db:
        actor = cli.Campaign(db, dict(policy=cli.DEFAULTS))
        with pytest.raises(OSError):
            actor.effect("solver", "one", {}, lambda: (_ for _ in ()).throw(OSError()))
        with pytest.raises(cli.Hold):
            actor.effect("solver", "one", {}, lambda: pytest.fail("retry"))
        with pytest.raises(Reject):
            actor.effect("solver", "one", {"changed": 1}, lambda: pytest.fail("retry"))
        actor.replay = True
        with pytest.raises(cli.Hold):
            actor.effect("solver", "two", {}, lambda: pytest.fail("replay launch"))


def test_unauthorized_builder_cannot_consume_attempt(tmp_path):
    raw = {"src/lib.py": b"def f(): pass"}
    pack = dict(starter=raw)
    task = dict(
        id="a" * 64,
        view=cli.identity("view", [cli.tasks.tree(raw), "try"]),
        ticket=dict(prompt="try"),
    )
    with cli.h8_store.Store(tmp_path) as db:
        actor = cli.Campaign(
            db,
            dict(
                id="edition",
                policy=cli.DEFAULTS | dict(builder_attempts=1),
                profile={},
                created_ns=cli.time.time_ns(),
            ),
        )
        with pytest.raises(cli.Hold):
            actor.solve(task["id"], task, pack, ["src"], builder=True)
        assert not list(db.entries("builder"))


def test_exhaustive_thirty_draw_campaign_zero_dispatch_replay(tmp_path, monkeypatch):
    import copy

    from . import test_h9_trials as samples

    roster, config = samples.inputs()
    source = {"src/m.py": b"def convert(x): return 4\n"}
    reference = {"src/m.py": b"def convert(x): return 1\n"}
    blind = {"src/m.py": b"def convert(x): return 2\n"}
    submission = {"src/m.py": b"def convert(x): return 3\n"}
    suite = {"tests/test_m.py": b"def test_api(): assert True\n"}
    bindings = cli.guest.bindings(source | suite, roots=["src"])
    changes = {}
    leads = []
    for i, t in enumerate(roster):
        t.update(
            starter=bindings["tree"],
            suite=bindings["suite"],
            reference=cli.tasks.tree(reference),
            blind=cli.tasks.tree(blind),
        )
        changes[t["id"]] = str(i)
        leads.append(dict(id=str(i), roots=["src"]))
    freeze = cli.trials.schedule(roster, config)
    with cli.h8_store.Store(tmp_path) as db:
        for i, t in enumerate(roster):
            db.perform("draft", str(i), {}, lambda t=t: dict(task=t))
            db.perform(
                "builder",
                t["id"],
                {},
                lambda: dict(output={k: db.put(v) for k, v in blind.items()}),
            )
        plan = dict(
            id=config["edition"],
            policy=cli.DEFAULTS | dict(live_trials=True),
            created_ns=cli.time.time_ns(),
            image="sha256:" + roster[0]["image"],
        )
        actor = cli.Campaign(db, plan, live=True)
        monkeypatch.setattr(
            actor, "pack", lambda row: dict(reference=reference, reference_suite=suite)
        )
        requests = {}
        for slot in freeze["assignments"]:
            draw = samples.draw(slot)
            draw["submission"] = cli.tasks.tree(submission)
            for i, req in enumerate(
                cli.trials.grade_requests(draw) + cli.trials.reproduction_requests(draw)
            ):
                failure = slot["round"] != 1 and i < 2
                requests[(req["grade_key"], req["round"])] = samples.physical(
                    req, draw["stop_ns"] + i * 100, failure
                )["guest"]
        calls = []

        def fake_solve(slot_id, *args):
            slot = next(s for s in freeze["assignments"] if s["id"] == slot_id)
            calls.append(slot_id)
            draw = samples.draw(slot)
            del draw["slot"]
            record = actor.effect(
                "solver",
                slot_id,
                {},
                lambda: dict(metadata=draw, output={p: db.put(v) for p, v in submission.items()}),
            )
            return {p: db.get(h) for p, h in record["output"].items()}, record["metadata"]

        def fake_guest(files, *, grade_key, round_number, roots):
            return copy.deepcopy(requests[grade_key, round_number])

        monkeypatch.setattr(actor, "solve", fake_solve)
        monkeypatch.setattr(cli.guest, "run", fake_guest)
        ledger = actor.measure(freeze, dict(changes=changes), dict(leads=leads))
        assert len(set(calls)) == 30
        assert len(list(db.entries("guest"))) == 100
        actor.replay = True
        monkeypatch.setattr(cli.guest, "run", lambda *a, **kw: pytest.fail("dispatch on replay"))
        assert ledger == actor.measure(freeze, dict(changes=changes), dict(leads=leads))
        sealed = actor.audits(ledger)
        result = cli.trials.replay(sealed, rebuild=lambda: (roster, config), mode="synthetic")
        assert result["status"] == "PASS" and result["S"] == 10
        assert (
            cli.trials.replay(sealed, rebuild=lambda: (roster, config), mode="live")["status"]
            == "INVALID"
        )


def test_failure_replays_without_relaunch_or_false_difficulty(tmp_path, monkeypatch):
    def fail(*args, **kw):
        raise cli.sandbox.InfrastructureError("fixture unavailable")

    monkeypatch.setattr(cli.guest, "run", fail)
    with cli.h8_store.Store(tmp_path) as db:
        actor = cli.Campaign(db, dict(policy=cli.DEFAULTS, id="run", created_ns=cli.time.time_ns()))
        files = {"src/mod.py": b"pass", "tests/test_m.py": b"pass"}
        for replay in (False, True):
            actor.replay = replay
            with pytest.raises(cli.Reject, match="guest infrastructure"):
                actor.execution(files, ["src"], "e" * 64, 1)
        assert actor.used == 1
        assert (
            cli.fetch(db, "guest", next(db.entries("guest"))["slot"])["unavailable"]
            == "InfrastructureError"
        )


def test_candidate_migration_cannot_inherit_review(tmp_path):
    with cli.h8_store.Store(tmp_path) as db:
        actor = cli.Campaign(db, dict(policy=cli.DEFAULTS, id="edition"))
        for task in ("a", "b"):
            with pytest.raises(cli.Hold, match="independent"):
                actor.review("construction", task, "evidence")
        assert len(list(db.entries("review-request"))) == 2
        assert not list(db.entries("review"))


def test_missing_evidence_is_fail_closed_on_replay(tmp_path):
    with cli.h8_store.Store(tmp_path) as db:
        actor = cli.Campaign(db, dict(policy=cli.DEFAULTS, id="demo"), replay=True)
        with pytest.raises(cli.Hold):
            actor.construct(dict(leads=[dict(id="x")]))
        db.perform("trial", "1", {}, lambda: dict(value=1))
        with db.conn:
            db.conn.execute("update jobs set result=? where kind='trial'", (b'{"value":2}',))
        with pytest.raises(Reject):
            cli.fetch(db, "trial", "1")


def _sample():
    """Small invented API. Never enter these files in a development roster."""
    initial = {
        "library/__init__.py": b"""
def baseline():
    return True

def reverse(values):
    return []

def order(values):
    return values
"""
    }
    final = {
        "library/__init__.py": b'''
def baseline():
    return True

def reverse(values):
    """Return a new list of the elements in reverse order."""
    return values[::-1]

def order(values):
    """Return all values sorted in ascending order, retaining repeated entries."""
    return sorted(values or [])
'''
    }
    initial_suite = {
        "tests/test_rank.py": b"""from library import baseline, reverse, order

def test_prior():
    assert baseline()
"""
    }
    final_suite = {
        "tests/test_rank.py": initial_suite["tests/test_rank.py"]
        + b"""
def test_reverse():
    assert reverse([7,6,3]) == [3,6,7]

def test_order():
    assert order([5,2,5]) == [2,5,5]

def test_combined():
    assert order(reverse([2,3,2])) == [2,2,3]
"""
    }
    fields = cli.history.classify(initial | initial_suite, final | final_suite, ["library"])
    row = dict(
        id="d" * 64,
        roots=["library"],
        changes=list(final | final_suite),
        family="sample",
        origin="sample",
        lineage="sample",
        **fields,
    )
    pack = dict(
        starter=initial,
        reference=final,
        starter_suite=initial_suite,
        reference_suite=final_suite,
        docs={},
        licenses=[],
        trees=[],
    )
    return row, pack


def test_public_evidence_and_controls_connect():
    row, pack = _sample()
    targets = cli.tasks.nomination(pack, row)
    ticket = cli.tasks.compile_ticket(
        pack["starter"], pack["reference"], pack["reference_suite"], targets
    )
    combined = ticket["observations"]["tests/test_rank.py::test_combined"]
    assert cli.controls.classify(combined)["primary"] == "Numerical or ordering boundaries"
    assert "[2,3,2]" not in ticket["prompt"]


def test_private_reconstruction_with_physical_grades(tmp_path, monkeypatch):
    import os

    if os.environ.get("H9_GUEST_TESTS") != "1":
        pytest.skip("requires local offline V12 Docker")
    row, pack = _sample()
    with cli.h8_store.Store(tmp_path) as db:
        policy = cli.DEFAULTS | dict(builder_attempts=0)
        plan = dict(
            id="e" * 64,
            policy=policy,
            image=cli.sandbox.image_id(),
            profile=cli.h5_study.POLICY,
            created_ns=cli.time.time_ns(),
        )
        actor = cli.Campaign(db, plan)
        monkeypatch.setattr(actor, "pack", lambda row: pack)
        summary = actor.construct(dict(leads=[row]))
        assert summary["admitted"] == [row["id"]], summary
        with pytest.raises(cli.Hold, match="live authorization"):
            actor.qualify_one(row)
        assert cli.fetch(db, "cheap", row["id"])["primary"] == "Numerical or ordering boundaries"
        assert len(list(db.entries("guest"))) >= 14
        assert not list(db.entries("builder"))
        # Only the test adapter supplies this invented independent solution and review.
        blind = {
            "library/__init__.py": pack["reference"]["library/__init__.py"].replace(
                b"values[::-1]", b"list(reversed(values))"
            )
        }
        monkeypatch.setattr(
            actor,
            "solve",
            lambda *args, **kw: (blind, dict(terminal="submitted", session="synthetic")),
        )
        with pytest.raises(cli.Hold, match="independent construction"):
            actor.qualify_one(row)
        review = {"verdict": "accept", "reviewer": "fixture"}
        monkeypatch.setattr(actor, "review", lambda *a: (review, "a" * 64))
        with pytest.raises(Reject, match="fairness"):
            actor.qualify_one(row)
        review["clause_implication"] = "accept"
        verified = actor.qualify_one(row)
        assert verified["blind"] == cli.tasks.tree(blind)
        assert len(verified["controls"]) >= 6
        actor.replay = True
        monkeypatch.setattr(cli.guest, "run", lambda *a, **kw: pytest.fail("replay dispatch"))
        assert verified == actor.qualify_one(row)
        assert summary == actor.construct(dict(leads=[row]))


def test_cli_independent_scans_reverse_order_resume_and_stale_evidence(tmp_path, monkeypatch):
    """Only source I/O, prior private data and the image lookup are simulated."""
    names = ["root/a", "other/b"]
    pins = {
        name: dict(family=name, roots=["lib"], revision=x * 40)
        for name, x in zip(names, "ab", strict=True)
    }
    blobs = {
        "e" * 40: b"def parse(x): return int(x)\ndef show(x): return str(x)\n",
        "f" * 40: (
            b"def test_read(): assert parse('2') == 2\n"
            b"def test_show(): assert show(2) == '2'\n"
            b"def test_joint(): assert parse(show(2)) == 2\n"
        ),
    }

    def source_log(path, *args):
        assert "--first-parent" in args and "-200" in args
        return (
            f"\0CHANGE{pins[path]['revision']} {'d' * 40}\0\n"
            f":000000 100644 {'0' * 40} {'e' * 40} A\0lib/mod.py\0"
            f":000000 100644 {'0' * 40} {'f' * 40} A\0tests/test_mod.py\0"
        ).encode()

    monkeypatch.setattr(cli, "ROOT", tmp_path / "studies")
    monkeypatch.setattr(cli.history, "healthy", lambda: names.copy())
    monkeypatch.setattr(
        cli.history,
        "origins",
        lambda ns: dict(sources={k: pins[k] for k in ns}, failures={}, reserve="held"),
    )
    monkeypatch.setattr(cli.history.h8_sources, "catalog", lambda: {k: k for k in names})
    monkeypatch.setattr(cli.history, "repo", lambda name: name)
    monkeypatch.setattr(cli.history, "_git", source_log)
    monkeypatch.setattr(cli.history, "_objects", lambda path, ids, kind: {i: blobs[i] for i in ids})
    monkeypatch.setattr(cli.selection, "prior", lambda: dict(history=[], origins=[], symbols=[]))
    monkeypatch.setattr(cli.sandbox, "image_id", lambda: "sha256:" + "a" * 64)
    monkeypatch.setattr(cli.guest, "solve", lambda *a, **kw: pytest.fail("unexpected solver"))
    monkeypatch.setattr(cli.guest, "run", lambda *a, **kw: pytest.fail("unexpected guest"))
    results = []
    for edition in ("first", "second"):
        args = ["--edition", edition]
        cli.main(["preflight", *args])
        cli.main(["discover", *args])
        cli.main(["discover", *args])
        with cli.h8_store.Store(cli.ROOT / edition) as db:
            scan = cli.fetch(db, "scan")
            assert len(scan["leads"]) == 2
            assert len(list(db.entries("scan"))) == 1
            results.append(cli.identity("counts", scan))
        assert cli.main(["replay", *args])["dispatches"] == 0
        names.reverse()
    assert results[0] == results[1]
    blobs["e" * 40] = b"def parse(x): return int(x)\n"
    with pytest.raises(Reject, match="discovery replay drift"):
        cli.main(["replay", "--edition", "first"])


def test_preflight_no_storage_blocks_registration(tmp_path, monkeypatch):
    from types import SimpleNamespace

    with cli.h8_store.Store(tmp_path) as db:
        monkeypatch.setattr(cli.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
        monkeypatch.setattr(cli.history, "origins", lambda _: pytest.fail("unexpected read"))
        with pytest.raises(cli.Hold, match="disk reservation"):
            cli.preflight(db, {}, ["root/a"], [])
        assert not list(db.entries("registration"))


def test_existing_h8_entry_still_refuses_the_assertion_route():
    from tools import lg3_h8

    with pytest.raises(cli.Hold, match="missing assertion control protocol"):
        lg3_h8.construction_contract({"method": "assertion"})
