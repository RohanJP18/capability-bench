import pytest

from experiments.full_application_rl.v13 import __main__ as cli


def test_execute_never_uses_discovery_as_authorization():
    assert cli.main(["execute", "--run", "fixture"]) == 2
    assert cli.main(["check", "--run", "../bad"]) != 0


def test_sealed_role_from_roster():
    with pytest.raises(ValueError):
        cli.cpu_scan(("python-attrs/attrs", "train"))
    with pytest.raises(ValueError):
        cli.cpu_scan(("pypa/packaging", "sealed"))


def test_partial_study_refuses_success():
    with pytest.raises(ValueError):
        cli.summarize([])
    with pytest.raises(ValueError):
        cli.compare_runs({"tree": "unknown"}, {"tree": "x"})


def test_scope_cannot_execute_external_calls():
    assert cli.main(["verify", "--run", "no-such-run"]) == 2
    assert cli.main(["execute", "--run", "no-such-run"]) == 2


def test_cpu_failure_retains_evidence_and_never_starts_docker(monkeypatch):
    def broken(*a):
        raise RuntimeError("capacity unavailable")

    monkeypatch.setattr(cli.benchmark, "measure", broken)
    monkeypatch.setattr(cli, "_docker", lambda *_: pytest.fail("unadmitted launch"))
    events = cli.collect(2, 512, 1, True)
    report = cli.summarize(events)
    assert report["status"] == "HOLD" and report["failures"][0]["phase"] == "cpu-discovery"
    assert report["source_families"] == 0


def test_first_run_retained_when_second_fails(monkeypatch):
    runs = iter(
        [
            (
                [
                    ({"source": {"origin": str(i), "commits": [str(i)]}}, {"peak_bytes": 40})
                    for i in range(10)
                ],
                {"admitted": 1, "wall_ns": 1},
            )
        ]
    )
    monkeypatch.setattr(cli.benchmark, "measure", lambda *_: next(runs))
    result = dict(cli.collect(2, 512, 1, False))
    assert result["failures"] and result["trials"][0]["wall_ns"] == 1
    assert len(result["partial_cpu"]) == 10


def test_projected_transfer_uses_own_lineage_exclusion():
    from experiments.full_application_rl.v13 import benchmark, mutation, partition

    name = "psf/requests"
    if not benchmark._path(name).is_dir():
        pytest.skip("discovery inputs missing")
    _, files = benchmark._source(name)
    unit = next(u for u in mutation.projections(files) if len(u["variants"]) >= 2)
    rows = [
        partition.Content(
            v["id"],
            name,
            "train",
            sources=(v["code"],),
            repairs=((v["code"], unit["code"]),),
            parents=(unit["id"],),
        )
        for v in unit["variants"][:2]
    ]
    result = cli.projection_diagnostics(rows, partition.cluster(rows))
    assert result["attempted"] == 2 and not result["exact"]
    assert result["status"] == "ungraded" and result["queries_with_proposal"] == 0
    for role in ("train", "sealed"):
        forged = [
            partition.Content(
                "s",
                "python-attrs/attrs",
                role,
                sources=("text",),
                repairs=(("def f(): return 1", "def f(): return 2"),),
            )
        ]
        with pytest.raises(ValueError):
            cli.projection_diagnostics(forged, partition.cluster(forged))


def test_replay_rejects_unbound_or_changed_docker_results():
    from experiments.full_application_rl.v13 import evidence, records

    snapshots = sorted(
        records.ROOT.glob("validation-[0-9]*"),
        key=lambda p: int(p.name.split("-")[-1]),
        reverse=True,
    ) + [records.ROOT / "review-a"]
    path = next((p for p in snapshots if (p / "manifest.json").is_file()), None)
    if path is None:
        pytest.skip("recorded discovery data absent")
    data = dict(evidence.read(path))
    if path.name.startswith("validation-"):
        import json

        baseline = json.loads((path / "report.json").read_bytes())
        cli.compare_runs(cli.summarize(list(data.items())), baseline)
        assert baseline["failures"] == []
        assert baseline["status"] == "HOLD" and not baseline["independent_qualified"]
        for n in (1, 2):
            data[f"docker-{n}"]["stateful"]["origin"] = "python-attrs/attrs"
        with pytest.raises(ValueError, match="stateful"):
            cli.summarize(list(data.items()))
        data = dict(evidence.read(path))
    output = cli._effects(data["docker-1"])
    assert output["transfer"]["results"] == sorted(
        output["transfer"]["results"], key=lambda x: x["task"]
    )
    with pytest.raises(ValueError):
        cli.summarize(list({**data, "docker-2": {}}.items()))
    for n in (1, 2):
        for d in data[f"docker-{n}"]["results"].values():
            d["answers"] = []
    with pytest.raises(ValueError):
        cli.summarize(list(data.items()))


def test_sealed_canary_never_serializes():
    roles = cli.roster()
    cpu = [dict(source=dict(origin=name, commits=[name]), role=role) for name, role in roles]
    cpu[-1]["sites"] = [{"answer": "test-only canary"}]
    with pytest.raises(ValueError, match="sealed"):
        cli.summarize([("cpu", cpu)])


def test_received_worker_answers_must_be_complete():
    from experiments.full_application_rl.v13 import mutation

    unit = dict(id="a", cases=[[], []], variants=[dict(id="x")])
    for status in (False, 2, "0"):
        row = dict(
            id="a", baseline=[[status, "ok"], [0, "ok"]], variants={"x": [[0, "x"], [0, "ok"]]}
        )
        with pytest.raises(ValueError):
            mutation.screen([unit], [row])


def test_nested_sealed_injection_or_relabelled_build():
    cpu = [dict(source=dict(origin=name, commits=[name]), role=role) for name, role in cli.roster()]
    cpu[-1]["source"]["unexpected"] = True
    with pytest.raises(ValueError, match="sealed"):
        cli.summarize([("cpu", cpu)])
    with pytest.raises(ValueError):
        cli.summarize(
            [("partial_cpu", cpu), ("failures", [{"phase": "cpu-discovery"}]), ("trials", [])]
        )


def test_failed_observation_does_not_bypass_replay(monkeypatch):
    attempts = [
        (
            "cpu/0/0",
            "observed",
            [
                {"role": "sealed"},
                {"origin": "pallets/click", "wall_ns": 1, "cpu_ns": 1, "peak_bytes": 1},
            ],
        )
    ]
    monkeypatch.setattr(cli.evidence, "inspect_attempts", lambda *a, **kw: attempts)
    monkeypatch.setattr(cli.benchmark, "measure", lambda *a, **kw: ([(dict(role="train"), {})], {}))
    data = {
        "configuration": cli._configuration(1, 512, 1, True),
        "trials": [],
        "partial_cpu": [],
        "failures": [
            {"phase": "cpu-discovery", "class": "RuntimeError", "reason": "discovery incomplete"}
        ],
    }
    with pytest.raises(ValueError):
        cli.replay_derivations(None, data)
    attempts[0] = ("cpu/0/0", "observed", [{"role": "train"}, attempts[0][-1][-1]])
    cli.replay_derivations(None, data)
    attempts.append(("cpu/0/1", "unknown", None))
    cli.replay_derivations(None, data)
    attempts.append(("cpu/0/3", "unknown", None))
    with pytest.raises(ValueError):
        cli.replay_derivations(None, data)


def test_failed_docker_rejects_invalid_completed_prefix():
    with pytest.raises(ValueError):
        cli.check_observations(
            dict(
                configuration={"docker": True},
                failures=[
                    {
                        "phase": "docker-discovery",
                        "class": "RuntimeError",
                        "reason": "Docker observation unavailable or inconsistent",
                    }
                ],
                cpu=[],
                **{"docker-1": {}, "docker-ns-1": 5},
            )
        )
    with pytest.raises(ValueError):
        cli.check_observations(
            dict(
                configuration={"docker": True},
                failures=[
                    {
                        "phase": "docker-discovery",
                        "class": "RuntimeError",
                        "reason": "Docker observation unavailable or inconsistent",
                    }
                ],
                cpu=[],
                **{"docker-2": {}, "docker-ns-2": 5},
            )
        )


def test_unknown_cpu_slot_cannot_hide_completed_corpus(monkeypatch):
    data = {
        "partial_cpu": [{"origin": x} for x, _ in cli.roster()],
        "trials": [],
        "configuration": cli._configuration(1, 512, 1, False),
        "failures": [
            {"phase": "cpu-discovery", "class": "TimeoutError", "reason": "discovery incomplete"}
        ],
    }
    monkeypatch.setattr(cli.evidence, "inspect_attempts", lambda *a, **kw: [])
    monkeypatch.setattr(
        cli.benchmark, "measure", lambda *a, **kw: ([(row, {}) for row in data["partial_cpu"]], {})
    )
    with pytest.raises(ValueError):
        cli.replay_derivations(None, data)


def test_insufficient_memory_preserves_refusal_without_started_work(monkeypatch):
    monkeypatch.setattr(cli.benchmark, "detect", lambda *_: dict(cpu=1, ram=256, disk=0))
    events = cli.collect(1, 256, 1, False)
    report = cli.summarize(events)
    assert report["status"] == "HOLD" and report["failures"]
    assert not report["cpu_trials"]


def test_partial_observation_rechecks_inputs_and_ordered_ledger(monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        _check_observed_prefix(Path(tmp), monkeypatch)


def _check_observed_prefix(tmp_path, monkeypatch):
    run = tmp_path / "partial"
    original = cli.roster()
    first = (dict(role="train"), dict(origin=original[0][0], cpu_ns=1, wall_ns=1, peak_bytes=1))
    data = {
        "configuration": cli._configuration(1, 512, 1, True),
        "trials": [],
        "partial_cpu": [],
        "failures": [
            {"phase": "cpu-discovery", "class": "TimeoutError", "reason": "discovery incomplete"}
        ],
    }
    with cli.evidence.Journal(run) as write:
        write("begin", "cpu/0/0", original[0])
        write("begin", "cpu/0/1", original[1])
        write("observed", "cpu/0/0", first)

    def repeat(_fn, items, *args):
        assert items == original[:1]
        return [first], {}

    monkeypatch.setattr(cli.benchmark, "measure", repeat)
    cli.replay_derivations(run, data)
    monkeypatch.setattr(cli, "roster", lambda: original[:1] + original[2:] + original[1:2])
    with pytest.raises(ValueError, match="attempt input drift"):
        cli.replay_derivations(run, data)


def test_docker_failure_cannot_rescore_full_snapshot_with_partial_sites():
    from experiments.full_application_rl.v13 import records

    paths = [p for p in records.ROOT.glob("validation-*") if (p / "manifest.json").is_file()]
    if not paths:
        pytest.skip("recorded discovery data absent")
    data = dict(cli.evidence.read(max(paths, key=lambda p: int(p.name.rsplit("-", 1)[-1]))))
    data["failures"] = [
        {
            "phase": "docker-discovery",
            "class": "RuntimeError",
            "reason": "Docker observation unavailable or inconsistent",
        }
    ]
    data["docker-1"]["results"].clear()
    data["cpu"][0]["sites"].clear()
    with pytest.raises(ValueError):
        cli.summarize(list(data.items()))
    data["trials"] = []
    with pytest.raises(ValueError):
        cli.replay_derivations(None, data)


def test_second_docker_disagreement_retains_quarantine(monkeypatch):
    import copy

    from experiments.full_application_rl.v12 import sandbox

    batch = dict(results={}, image=sandbox.BASE, stateful="first", coupled="ok", historical="ok")
    second = dict(batch, stateful="second")
    seq = iter([batch, second])
    monkeypatch.setattr(cli, "_docker", lambda *_: next(seq))
    monkeypatch.setattr(cli, "_effects", lambda *_: {})
    monkeypatch.setattr(cli, "_validate_fragment", lambda *_: None)
    monkeypatch.setattr(
        cli.benchmark,
        "measure",
        lambda *a: (
            [
                (
                    dict(role="sealed", source={"origin": str(i), "commits": [str(i)]}),
                    dict(peak_bytes=1),
                )
                for i in range(10)
            ],
            dict(admitted=1, wall_ns=1),
        ),
    )
    data = dict(cli.collect(1, 512, 1, True))
    assert data["failures"] and data.get("docker-quarantine") == second and "docker-2" not in data
    cli.check_observations(data)
    attempts = {
        "docker-2": second,
        **{"docker-2/" + k: second[k] for k in ("historical", "coupled", "stateful")},
    }
    cli._check_batch_attempt("docker-2", data, attempts, list(attempts)[1:])
    attempts["docker-2"] = batch
    with pytest.raises(ValueError):
        cli._check_batch_attempt("docker-2", data, attempts, list(attempts)[1:])
    for override in ({"docker-quarantine": copy.deepcopy(batch)}, {"failures": []}):
        with pytest.raises(ValueError):
            cli.check_observations({**data, **override})


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("seed", 99),
        ("git", "not-git"),
        ("platform", "other"),
        ("sqlite", "4.1.2"),
        ("python", "unregistered"),
        ("workers", True),
    ],
)
def test_producer_profile_requires_exact_frozen_versions(key, bad):
    import sqlite3
    import subprocess
    import sys

    cfg = dict(
        docker=True,
        seed=13,
        platform=sys.platform,
        git=subprocess.check_output(["git", "--version"]).decode().strip(),
        sqlite=sqlite3.sqlite_version,
        python=sys.version,
        workers=1,
        memory_mib=512,
        pairs=1,
    )
    cpu = [{"source": {"origin": "fixture"}}]
    trial = dict(
        cpu_tasks=[dict(origin="fixture", wall_ns=1, cpu_ns=1, peak_bytes=1)],
        peak_process_bytes=1,
        items=1,
        wall_ns=1,
        admitted=1,
        requested=1,
        host=dict(cpu=3, ram=2048, disk=2048),
        limit_mib=512,
        queue_cap=2,
        hash=cli.digest(cpu),
        scope="cpu-discovery",
    )
    data = dict(configuration=cfg, trials=[trial], cpu=cpu, failures=[])
    assert cli._schedule(data)[0] == [1]
    with pytest.raises(ValueError):
        cli._schedule(dict(data, configuration={**cfg, key: bad}))


def test_one_complete_lineage():
    from experiments.full_application_rl.v13 import pipeline as p

    assert hasattr(p, "billing_lineage"), "no receipt-backed workflow"
    r = p.billing_lineage()
    assert r["episode"]["public_cents"] == [234, 235, -235]
    assert [
        (g["mask"], g["observed_cents"], g["terminal"], g["workspace"]) for g in r["grades"]
    ] == [(0, 123, 0, 0), (1, 124, 0, 0), (2, -123, 0, 0), (3, -124, 1, 1), (3, -124, 0, 1)]
    assert {g["preserved_cents"] for g in r["grades"]} == {200}
    assert r["targets"] == [4, 5, 6, 7]
    assert r["test_before_edit"] is False and r["recovery"] is True
    assert len(r["trials"]) == 3
    assert len(set(t["semantic"] for t in r["trials"])) == 1
    assert len(set(t["trace"]["audit"]["tip"] for t in r["trials"])) == 3
    assert all(
        t["trace"]["audit"]["states"] == {"LOCAL": 10}
        and t["controls"]["trace"]["audit"]["states"] == {"LOCAL": 4}
        for t in r["trials"]
    )
    assert r["gate"]["production"] == "BLOCKED" and r["gate"]["model_draws"] == 0


def test_fail_closed_lineage():
    from copy import deepcopy

    from experiments.full_application_rl.v13 import pipeline as p

    assert hasattr(p, "validate_lineage"), "missing offline consistency checks"
    r = p.billing_lineage()
    p.validate_lineage(r)

    def change_case(key):
        if key == 0:
            bad["episode"]["initial"]["src/consumer.py"] += " "
        elif key == 1:
            bad["grades"].pop(1)
        elif key == 2:
            bad["trials"][0]["receipt_ids"][0] = bad["trials"][0]["receipt_ids"][1]
        elif key == 3:
            bad["episode"]["events"].pop()
        elif key == 4:
            bad["episode"]["events"][1]["args"]["canary"] = "secret-case"
        elif key == 5:
            bad["grades"][3]["runs"][1]["scope"] = "live"
        elif key == 6:
            bad["gate"]["model_draws"] = 1
        elif key == 7:
            bad["trials"][1] = bad["trials"][0]
        elif key == 8:
            bad["targets"] = [0, 1, 2, 3]
        elif key == 9:
            bad["trials"][2]["trace"]["events"].pop()
        elif key == 10:
            bad["grades"][0]["terminal"] = False

    for key in range(11):
        bad = deepcopy(r)
        change_case(key)
        with pytest.raises(ValueError):
            p.validate_lineage(bad)
    p.validate_lineage(r)


def test_proof_rejects_linked_subdirectory(tmp_path):
    from experiments.full_application_rl.v13 import pipeline as p

    # macOS may place the temporary root behind /var. Only resolve the test root.
    root = tmp_path.resolve(strict=True)
    real = root / "real"
    real.mkdir()
    link = root / "link"
    try:
        link.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("directory symlinks unavailable")
    with pytest.raises(ValueError, match="linked proof path"):
        p._write(link / "evidence.json", b"{}")
    assert not list(real.iterdir())


def test_receipt_dag(monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    assert hasattr(p, "PROOF"), "no fixture-only registration"
    with TemporaryDirectory() as d:
        monkeypatch.setattr(p, "PROOF", Path(d).resolve(strict=True))
        for args in [
            ["execute", "T01", "--study", "fixture"],
            ["acquire", "T01", "--study", "fixture"],
            ["verify", "T13", "--study", "fixture"],
            ["check", "T13", "--study", "production"],
            ["check", "T13", "--study", "fixture", "--docker"],
            ["check", "T13", "--study", "fixture", "--study", "fixture"],
            ["check", "T99", "--study", "fixture"],
            ["check", "T13"],
            ["check", "--study", "fixture"],
        ]:
            assert cli.main(args) == 2
        assert not list(Path(d).iterdir())
        assert cli.main(["check", "T13", "--study", "fixture"]) == 0
        anchor = p.pointer("T13")
        report = p.verify("T13", anchor)
        assert len(report["parents"]) == 4 and report["scope"] == "fixture"
        argv = ["verify", "T13", "--study", "fixture", "--lock", anchor]

        def forbidden(*args):
            raise AssertionError("verification dispatched a new run")

        for mod in [p.sessions, p.ledger, p.operations, p.grading]:
            monkeypatch.setattr(mod, "fixture_check", forbidden)
        monkeypatch.setattr(p, "billing_lineage", forbidden)
        assert cli.main(argv) == 0
        assert cli.main([*argv[:-1], "0" * 64]) == 1
        base = Path(d) / "objects"
        obj = base / (report["parents"][2] + ".json")
        before = obj.read_bytes()
        obj.write_bytes(before + b" ")
        assert cli.main(argv) == 1
        assert p.verify("T01", p.pointer("T01"))["subject"] == "T01"
        obj.unlink()
        assert cli.main(argv) == 2
        obj.write_bytes(before)
        assert cli.main(argv) == 0
        (Path(d) / "T13.json").write_bytes((Path(d) / "T04.json").read_bytes())
        assert cli.main(argv) == 1


def test_actual_host_and_unknown_fields(monkeypatch):
    from copy import deepcopy

    from experiments.full_application_rl.v13 import pipeline as p

    data = p.billing_lineage()
    for f in ("root", "trial", "trace"):
        bad = deepcopy(data)
        row = {"root": bad, "trial": bad["trials"][0], "trace": bad["trials"][0]["trace"]}[f]
        row["admin"] = "override"
        with pytest.raises(ValueError):
            p.validate_lineage(bad)
    assert hasattr(p, "host_sample")
    monkeypatch.setattr(p.benchmark, "detect", lambda path: dict(cpu=10, ram=8000, disk=20000))
    stats = p.host_sample()
    assert stats["fixture_workers"] == 1 and stats["projected_native_slots"] == 0
    monkeypatch.setattr(p.benchmark, "detect", lambda path: dict(cpu=8, ram=9216, disk=12288))
    assert p.host_sample()["projected_native_slots"] == 2
    monkeypatch.setattr(p.benchmark, "detect", lambda path: dict(cpu=2, ram=511, disk=900))
    with pytest.raises(RuntimeError):
        p.host_sample()


def test_reject_readdressed_metrics(monkeypatch):
    from copy import deepcopy
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    assert hasattr(p, "validate_metrics"), "missing raw counter checks"
    with TemporaryDirectory() as d:
        monkeypatch.setattr(p, "PROOF", Path(d).resolve(strict=True))
        root = p.check("T13")
        obj = p.verify("T13", root)
        for field in ("wall_ns", "peak_bytes", "chronology", "timer", "rss"):
            bad = deepcopy(obj)
            metrics = bad["metrics"]
            if field in ("wall_ns", "peak_bytes"):
                metrics[field] = 1
            elif field == "chronology":
                metrics.update(start="2001-01-01T00:00:00+00:00", end="2001-01-01T00:00:01+00:00")
                bad = p._build("T13", obj["parents"], obj["environment"], obj["payload"], metrics)
                assert bad["receipt_id"] != obj["receipt_id"]
            elif field == "timer":
                metrics["stop_ns"] = metrics["begin_ns"] + 1
                metrics["wall_ns"] = 1
            else:
                metrics["peak_samples"] = [1, 1]
                metrics["peak_bytes"] = 1
            with pytest.raises(ValueError):
                p.verify("T13", p._put(bad))


def test_grade_job_ids_and_semantic_replay():
    from experiments.full_application_rl.v13 import pipeline as p

    record = p.billing_lineage()
    assert all("observed_grades" in t for t in record["trials"]), "missing physical grades"
    ids = [
        v["authority"] for t in record["trials"] for g in t["observed_grades"] for v in g["runs"]
    ]
    assert len(set(ids)) == len(ids) == 30
    assert len({t["semantic"] for t in record["trials"]}) == 1
    assert len({t["receipt_ids"][-1] for t in record["trials"]}) == 3
    p.validate_lineage(record)
    record["trials"][0]["observed_grades"][4] = record["trials"][0]["observed_grades"][3]
    with pytest.raises(ValueError):
        p.validate_lineage(record)


def test_reject_orphaned_pregrade_event():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    assert hasattr(p, "schedule_job"), "missing post-episode gate"
    now = [0]
    with TemporaryDirectory() as d, p.ledger.Ledger(Path(d), clock=lambda: now[0]) as db:
        ep = p.sessions.billing_episode()
        db.freeze(p._config(ep, p.ledger.IDLE))
        quota = p.operations.Quota(0, 0, 1)
        queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
        sample = p.operations.Sample(quota, 51200, 0, 0, 0)
        event = db.claim(0, action="tool", task=ep["task"])
        with pytest.raises(ValueError):
            p.schedule_job(queue, sample, event, "tool", 0, db=db)
        assert not queue.occupied
        with pytest.raises(ValueError):
            db.commit_local(event, ep["events"][-2])
        assert db.audit()["objects"] == 0


def test_physical_public_projection():
    from experiments.full_application_rl.v13 import pipeline as p

    assert hasattr(p, "public_execution"), "unbound public trial"
    data = p.billing_lineage()
    trials = data["trials"]
    assert len({r for t in trials for r in t["receipt_ids"]}) == 42
    assert len({e["execution"] for t in trials for e in t["public"]["events"]}) == 24
    assert (
        len({e["proof"]["nonce"] for t in trials for e in t["public"]["events"] if e["proof"]}) == 6
    )
    assert len({t["semantic"] for t in trials}) == 1
    p.validate_lineage(data)
    trials[0]["public"]["events"][3] = trials[1]["public"]["events"][3]
    with pytest.raises(ValueError):
        p.validate_lineage(data)


def test_offset_clock_and_refused_admission():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    with TemporaryDirectory() as d, p.ledger.Ledger(Path(d), clock=lambda: 700000) as db:
        db.freeze()
        grant = p.operations.Quota(0, 0, 1)
        sample = p.operations.Sample(grant, 51200, 0, 0, 0)
        queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), grant)
        job = db.claim(1, action="control")
        try:
            lease = p.schedule_job(queue, sample, job, "boot", 700000, db=db)
        except (TypeError, ValueError):
            lease = None
        assert lease and lease.deadline == 730000
        assert queue.complete(lease, 700001)
        db.clock = lambda: 700001
        db.commit_local(job, {"ready": True})
        job = db.claim(2, action="control")
        busy = p.operations.Sample(grant, 51200, 0, 100, 0)
        with pytest.raises(ValueError):
            p.schedule_job(queue, busy, job, "boot", 700001, db=db)
        assert db.audit()["states"] == {"LOCAL": 1, "UNSENT": 1}
        assert queue.dispatch(700002, sample) is None


def test_exclusive_action_deadlines():
    from experiments.full_application_rl.v13 import pipeline as p

    calls = []

    def runner(*_args):
        calls.append(1)
        return 0, "ok"

    ctl = p.sessions.Controller({"src/app.py": "pass\n"}, runner=runner)
    for tool, elapsed, allowed in (
        ("run", 59999, True),
        ("run", 60000, False),
        ("submit", 600000, False),
    ):
        start = ctl.reset("actor")
        event = ctl.step(
            start,
            0,
            start.workspace,
            {"tool": tool, "args": {"argv": ["python"], "cwd": "."} if tool == "run" else {}},
            owner="actor",
            request_id=start.request_id(0),
            elapsed_ms=elapsed,
        )
        assert (event["status"] == "OK") == allowed
        if tool == "submit":
            assert event["reason"] == "TIME_CAP"
        assert len(calls) == 1
    assert ctl.submission["reason"] == "TIME_CAP"


def test_received_dispatch_cannot_repeat():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    with TemporaryDirectory() as d, p.ledger.Ledger(Path(d), clock=lambda: 10) as db:
        db.freeze()
        quota = p.operations.Quota(0, 0, 1)
        sample = p.operations.Sample(quota, 51200, 0, 0, 0)
        queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
        other = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
        job = db.claim(3, action="tool")
        lease = p.schedule_job(queue, sample, job, "tool", 10, db=db)
        with pytest.raises(ValueError):
            p.schedule_job(other, sample, job, "tool", 10, db=db)
        assert other.dispatch(11, sample) is None
        assert queue.complete(lease, 11)
        db.clock = lambda: 11
        db.commit_local(job, {"once": 1})
        assert db.audit()["states"] == {"LOCAL": 1}


def test_no_orphaned_admission():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    host = p.operations.Host(8, 16384, 51200, 2)
    signer = p.ledger.FixtureSigner(b"r" * 32)
    with TemporaryDirectory() as d:
        src = Path(d)
        config = p.ledger.Config(concurrency=1)
        queue = p.operations.Scheduler(host, quota)
        with p.ledger.Ledger(src, clock=lambda: 0) as db:
            db.freeze(config)
            original = db.claim(0, action="tool", worker="A")
            handle = p.schedule_job(queue, sample, original, "tool", 0, db=db)
        with p.ledger.Ledger(src, clock=lambda: 45000, adjudicator=signer.verify) as db:
            db.freeze(config)
            with pytest.raises(ValueError):
                db.claim(0, action="tool", worker="B")
            with pytest.raises(ValueError):
                db.claim(2)
            assert db.audit()["states"] == {"RECLAIM_PENDING": 1}
            with pytest.raises(ValueError):
                db.confirm_cleanup(original, "0" * 64)
            queue.poll(45000)
            assert queue.reclaim(handle, 45000, verified=True)
            assert not queue.occupied
            db.clock = lambda: 45000
            db.confirm_cleanup(original, signer.sign(original, db.cleanup_request(original)))
            with pytest.raises(ValueError):
                db.claim(0, action="tool", worker="A")
            retry = db.claim(0, action="tool", worker="B")
            fresh = p.operations.Scheduler(host, quota)
            lease = p.schedule_job(fresh, sample, retry, "tool", 45000, db=db)
            assert fresh.complete(lease, 45000 + 1)
            db.clock = lambda: 45000 + 1
            db.commit_local(retry, {"replay": True})
            assert db.audit()["states"] == {"UNSENT": 1, "LOCAL": 1}


@pytest.mark.parametrize("scenario", ["ahead", "active", "future", "expired"])
def test_shared_admission_clock(scenario):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    grant = p.operations.Quota(0, 0, 1)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), grant)
    sample = p.operations.Sample(grant, 51200, 0, 0, 0)
    with TemporaryDirectory() as d, p.ledger.Ledger(Path(d), clock=lambda: 0) as db:
        db.freeze()
        job = db.claim(0, action="tool")
        if scenario == "ahead":
            with pytest.raises(ValueError):
                p.schedule_job(queue, sample, job, "tool", 44999, db=db)
            assert queue.occupied == 0
        handle = p.schedule_job(queue, sample, job, "tool", 0, db=db)
        if scenario == "active":
            with pytest.raises(ValueError):
                db.commit_local(job, {"ok": 1})
        assert queue.complete(handle, 1)
        if scenario == "future":
            with pytest.raises(ValueError):
                db.commit_local(job, {"ok": 1})
        if scenario == "expired":
            db.clock = lambda: 45000
            with pytest.raises(ValueError):
                db.commit_local(job, {"ok": 1})
            assert db.audit()["states"] == {"RECLAIM_PENDING": 1}
            return
        db.clock = lambda: 1
        assert db.commit_local(job, {"ok": 1}) == db.commit_local(job, {"ok": 1})
        assert db.audit()["states"] == {"LOCAL": 1}


@pytest.mark.parametrize("cause", ["damaged", "late", "valid"])
def test_early_restart_verifies_recovery(cause):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    grant = p.operations.Quota(0, 0, 1)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), grant)
    sample = p.operations.Sample(grant, 51200, 0, 0, 0)
    signer = p.ledger.FixtureSigner(b"s" * 32)
    with TemporaryDirectory() as d:
        with p.ledger.Ledger(Path(d), clock=lambda: 0) as db:
            db.freeze()
            rec = db.commit_local(db.claim(4, action="control"), {"ready": True})
            job = db.claim(0, action="tool", worker="A")
            old_handle = p.schedule_job(queue, sample, job, "tool", 0, db=db)
        with p.ledger.Ledger(Path(d), clock=lambda: 1, adjudicator=signer.verify) as db:
            db.freeze()
            with pytest.raises(ValueError):
                db.claim(0, action="tool", worker="B")
            assert queue.occupied
            assert queue.cancel_local(old_handle, 1)
            assert not queue.complete(old_handle, 1)
            assert queue.reclaim(old_handle, 1, verified=True)
            assert not queue.occupied
            assert not queue.retry(job.physical)
            req = db.cleanup_request(job)
            proof = signer.sign(job, req)
            if cause == "damaged":
                (Path(d) / "objects" / rec.artifacts[0].sha).write_bytes(b"{}")
            if cause == "late":
                db.clock = lambda: 15001
            if cause != "valid":
                with pytest.raises(ValueError):
                    db.confirm_cleanup(job, proof)
                with pytest.raises(ValueError):
                    db.claim(1)
            else:
                db.confirm_cleanup(job, proof)
                with pytest.raises(ValueError):
                    db.confirm_cleanup(job, proof)
                with pytest.raises(ValueError):
                    db.claim(0, action="tool", worker="A")
                assert db.claim(0, action="tool", worker="B").fence == 2


def test_busy_queue_is_not_an_orphan():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    quota = p.operations.Quota(0, 0, 1)
    host = p.operations.Host(8, 16384, 51200, 2)
    queue = p.operations.Scheduler(host, quota)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    now = [0]
    with TemporaryDirectory() as d, p.ledger.Ledger(Path(d), clock=lambda: now[0]) as db:
        db.freeze(p.ledger.Config(concurrency=4))
        first = db.claim(0, action="tool")
        refused = db.claim(1, action="tool")
        handle = p.schedule_job(queue, sample, first, "tool", 0, db=db)
        with pytest.raises(ValueError):
            p.schedule_job(queue, sample, refused, "tool", 0, db=db)
        assert queue.occupied and refused.physical not in queue.states()
        assert db.audit()["states"] == {"CLAIMED": 1, "UNSENT": 1}
        now[0] = 1
        assert queue.complete(handle, 1)
        db.commit_local(first, {"ok": True})
        now[0] = 45000
        retry = db.claim(1, action="tool", worker="other")
        assert retry.fence == 2
        assert db.claim(2).fence == 1
        assert not queue.occupied


@pytest.mark.parametrize(
    "first,second",
    [
        ("corrupt_blob", "stale_backup"),
        ("stale_backup", "corrupt_blob"),
        ("corrupt_blob", "lost_dependency"),
    ],
)
def test_single_collects_incidents(first, second):
    from dataclasses import replace
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    quota = p.operations.Quota(0, 0, 1)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    clean = p.operations.Sample(quota, 51200, 0, 0, 0)
    with TemporaryDirectory() as d, p.ledger.Ledger(Path(d), clock=lambda: 0) as db:
        db.freeze()
        requested = [db.claim(i, action="tool") for i in range(2)]
        for index, signal in enumerate([first, second]):
            with pytest.raises(ValueError):
                p.schedule_job(
                    queue,
                    replace(clean, incident=signal),
                    requested[index],
                    "tool",
                    0,
                    db=db,
                )
        with pytest.raises(ValueError):
            queue.resume(0, clean, {first})
        if "stale_backup" in (first, second):
            with pytest.raises(ValueError):
                queue.resume(0, clean, {first, second})
            with pytest.raises(ValueError):
                p.schedule_job(queue, clean, db.claim(2, action="tool"), "tool", 0, db=db)
        else:
            queue.resume(0, clean, {first, second})
            assert p.schedule_job(queue, clean, db.claim(2, action="tool"), "tool", 0, db=db)


def test_disjoint_replay_receipts():
    from experiments.full_application_rl.v13 import pipeline as p

    data = p.billing_lineage()
    trials = data["trials"]
    accepted = [
        (e[2], e[4])
        for t in trials
        for stream in (t, t["controls"])
        for e in stream["trace"]["events"]
        if e[3] == "LOCAL"
    ]
    assert len(accepted) == len({k for k, r in accepted}) == 42
    assert len({(r["study"], r["subject"], r["attempt"]) for _, r in accepted}) == 42
    assert len({t["semantic"] for t in trials}) == 1
    p.validate_lineage(data)
    trials.reverse()
    with pytest.raises(ValueError):
        p.validate_lineage(data)


def test_ambiguous_single_handoff(monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    quota = p.operations.Quota(0, 0, 1)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    single = queue.single

    def interrupted(*args):
        single(*args)
        raise RuntimeError("missing local acknowledgement")

    monkeypatch.setattr(queue, "single", interrupted)
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: 0) as db:
            db.freeze()
            job = db.claim(0, action="tool")
            with pytest.raises(RuntimeError):
                p.schedule_job(queue, sample, job, "tool", 0, db=db)
            assert queue.occupied and not queue.never_started(job.physical)
            with pytest.raises(ValueError):
                db.commit_local(job, {"ok": True})
        with p.ledger.Ledger(Path(tmp), clock=lambda: 1) as db:
            db.freeze()
            assert db.audit()["states"] == {"RECLAIM_PENDING": 1}
            with pytest.raises(ValueError):
                db.claim(0, action="tool", worker="other")


@pytest.mark.parametrize(
    "signal", ["stale_backup", "corrupt_blob", "quota", "lost_dependency", "host", "clock"]
)
def test_host_stop_survives_new_queue(signal):
    from dataclasses import replace
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    grant = p.operations.Quota(0, 0, 1)
    host = p.operations.Host(8, 16384, 51200, 2)
    queue = p.operations.Scheduler(host, grant)
    clean = p.operations.Sample(grant, 51200, 0, 0, 0)
    with TemporaryDirectory() as d:
        with p.ledger.Ledger(Path(d), clock=lambda: 10) as db:
            db.freeze()
            reserved = db.claim(1)
            db.reserve(reserved, 50)
            job = db.claim(0, action="tool")
            if signal in ("host", "clock"):
                lease = p.schedule_job(queue, clean, job, "tool", 10, db=db)
                assert queue.complete(lease, 10)
                db.commit_local(job, {"ok": True})
                if signal == "host":
                    queue.host_lost(10)
                else:
                    with pytest.raises(ValueError):
                        queue.poll(9)
            else:
                fault = (
                    replace(clean, quota=p.operations.Quota(0, 0, 2))
                    if signal == "quota"
                    else replace(clean, incident=signal)
                )
                with pytest.raises(ValueError):
                    p.schedule_job(queue, fault, job, "tool", 10, db=db)
            with pytest.raises(ValueError):
                db.send(reserved, 50)
            with pytest.raises(ValueError):
                db.claim(2)
            with pytest.raises(ValueError):
                db.claim(3, action="tool")
            assert db.audit()["handoffs"] == 0
        with p.ledger.Ledger(Path(d), clock=lambda: 11) as db:
            db.freeze()
            with pytest.raises(ValueError):
                db.claim(2)
            with pytest.raises(ValueError):
                db.claim(0, action="tool", worker="B")
            assert db.audit()["handoffs"] == 0


def test_denied_boot_runs_no_probe(monkeypatch):
    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    grades = [p.grading.billing_grade(files, i != 4) for i, files in enumerate(p._masks(ep))]
    calls = []

    def reject(*args, **kwargs):
        raise ValueError("queue refused")

    def counted(files):
        calls.append(files)
        return 0

    monkeypatch.setattr(p.sessions, "_billing_actual", counted)
    monkeypatch.setattr(p, "schedule_job", reject)
    with pytest.raises(ValueError, match="queue refused"):
        p._trial(ep, p.ledger.IDLE, grades, 0)
    assert calls == []


@pytest.mark.parametrize("action", ["control", "tool", "grade"])
def test_integrated_requires_scheduled_receipt(action):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    with TemporaryDirectory() as folder, p.ledger.Ledger(Path(folder), clock=lambda: 0) as db:
        db.freeze(p._config(ep, p.ledger.IDLE))
        job = db.claim(0, task=ep["task"], action=action)
        for payload in [{"owner": "other", "scope": "live"}, {"ok": 1}]:
            with pytest.raises(ValueError):
                db.commit_local(job, payload)
        assert db.audit()["objects"] == 0


def test_submission_grade_same_attempt():
    from experiments.full_application_rl.v13 import pipeline as p

    data = p.billing_lineage()
    for t in data["trials"]:
        claimed = [row[4] for row in t["trace"]["events"] if row[3] == "CLAIMED"]
        control, *tools = claimed[:9]
        attempt = tools[-1]
        actual = [r for r in claimed[9:] if r["draw"] == attempt["draw"]]
        assert len(actual) == 1 and control["seed"] == actual[0]["seed"] == attempt["seed"]
        assert len(claimed) == 10
        report = t["observed_grades"][3]
        assert report["terminal"] == 1 and report["tree"] == t["public"]["submission"]["final"]
        records = [e[4] for e in t["trace"]["events"] if e[3] == "LOCAL"]
        assert records[9]["parents"] == [t["receipt_ids"][8]]
        assert t["study"] != t["controls"]["study"]
        controls = [e[4] for e in t["controls"]["trace"]["events"] if e[3] == "LOCAL"]
        assert len(controls) == 4 and all(not rec["parents"] for rec in controls)
        assert report["execution"] == p._grade_execution(actual[0]["boot"], actual[0]["physical"])
    p.validate_lineage(data)


def test_cross_trial_grade_swap():
    from experiments.full_application_rl.v13 import pipeline as p

    data = p.billing_lineage()
    a, b = data["trials"][:2]
    assert a["observed_grades"][3]["tree"] == b["observed_grades"][3]["tree"]
    left, right = a["observed_grades"], b["observed_grades"]
    left[3], right[3] = right[3], left[3]
    with pytest.raises(ValueError):
        p.validate_lineage(data)
    left[3], right[3] = right[3], left[3]
    p.validate_lineage(data)
    a["controls"], b["controls"] = b["controls"], a["controls"]
    with pytest.raises(ValueError):
        p.validate_lineage(data)


@pytest.mark.parametrize("reason", ["TIME_CAP", "TOKEN_CAP", "ACTION_CAP"])
@pytest.mark.parametrize("correct", [True, False])
def test_grade_after_exhaustion_cap_receipt_and_replay(reason, correct):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    now = [0]
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: now[0]) as db:
            study = db.freeze(cfg)

            def start(action, operation, turn=0):
                job = db.claim(0, turn=turn, task=ep["task"], action=action)
                return job, p.schedule_job(queue, sample, job, operation, now[0], db=db)

            job, ticket = start("control", "boot")
            ctl = p.sessions.Controller(
                ep["initial"],
                name="billing",
                physical=p.public_execution(study, db.boot, job.physical),
                probe=p.sessions.Probe("p0", "-2.345", -235, p.sessions._billing_actual),
            )
            ctl.reset("fixture-policy")
            assert queue.complete(ticket, 0)
            receipt = db.commit_local(job, ctl.baseline)
            for i in range(32):
                job, ticket = start("tool", "tool", i)
                s = ctl.session
                if i < 7:
                    ev = ep["events"][i]
                    item = {"tool": ev["tool"], "args": ev["args"]}
                    if i == 5 and not correct:
                        item = {"tool": "list", "args": {"path": "."}}
                else:
                    item = {"tool": "list", "args": {"path": "."}}
                # Session budgets are simulated separately from wall-clock leases.
                ev = ctl.step(
                    s,
                    i,
                    s.workspace,
                    item,
                    owner=s.owner,
                    request_id=s.request_id(i),
                    tokens=min(s.tokens, 2048) if i >= 7 and reason == "TOKEN_CAP" else 1,
                    elapsed_ms=s.ms if i >= 7 and reason == "TIME_CAP" else 1,
                )
                source = {"submission": ctl.submission, "patch": ctl.patch}
                stored = dict(event=ev, **source) if ev["reason"] else ev
                now[0] += 1
                assert queue.complete(ticket, now[0])
                receipt = db.commit_local(job, stored, (receipt.id,))
                if ev["reason"]:
                    break
            assert ev["reason"] == source["submission"]["reason"] == reason
            if reason == "TIME_CAP":
                now[0] = 600000
                with pytest.raises(ValueError):
                    db.claim(0, action="tool", turn=31, task=ep["task"])
            grade, ticket = start("grade", "grade")
            assert ticket.deadline == now[0] + 180000 and grade.seed == job.seed
            normalized = p.grading.billing_grade(ctl.production, False)
            payload = p._grade_input(
                ep, source, p._grade_execution(grade.boot, grade.physical), normalized
            )
            assert payload["submission"] == ctl.submission
            assert (payload["grade"]["terminal"], payload["grade"]["workspace"]) == (
                0,
                int(correct),
            )
            now[0] += 1
            assert queue.complete(ticket, now[0])
            with pytest.raises(ValueError):
                db.commit_local(
                    grade, dict(payload, grade=dict(payload["grade"], scope="live")), (receipt.id,)
                )
            with pytest.raises(ValueError):
                db.commit_local(
                    grade,
                    dict(
                        payload,
                        grade={"terminal": None, "workspace": None, "status": "infrastructure"},
                    ),
                    (receipt.id,),
                )
            result = db.commit_local(grade, payload, (receipt.id,))
            terminal = db.audit()
        with p.ledger.Ledger(Path(tmp), clock=lambda: now[0]) as db:
            db.freeze(cfg)
            assert db.audit()["states"] == terminal["states"]
            assert db.commit_local(grade, payload, (receipt.id,)) == result


def test_inconclusive_grade_not_a_policy_failure(monkeypatch):
    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    execution = p.ledger.IDLE
    expected = p.grading.billing_grade(ep["final"], True)

    def unavailable(*a, **k):
        return {"terminal": None, "workspace": None, "status": "infrastructure"}

    monkeypatch.setattr(p.grading, "billing_grade", unavailable)
    out = p._grade_input(
        ep, {"submission": ep["submission"], "patch": ep["patch"]}, execution, expected
    )
    assert out["grade"] == unavailable()


def test_reject_unbound_episode_payload():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    with TemporaryDirectory() as tmp, p.ledger.Ledger(Path(tmp), clock=lambda: 0) as db:
        study = db.freeze(cfg)
        boot = db.claim(0, action="control", task=ep["task"])
        ticket = p.schedule_job(queue, sample, boot, "boot", 0, db=db)
        assert queue.complete(ticket, 0)
        public = p.sessions.project_episode(ep, p.public_execution(study, db.boot, boot.physical))
        ready = db.commit_local(boot, public["baseline"])
        grade = db.claim(1, action="grade", task=ep["task"])
        with pytest.raises(ValueError):
            p.schedule_job(queue, sample, grade, "grade", 0, db=db)
        assert not queue.occupied
        source = {"submission": public["submission"], "patch": public["patch"]}
        proper = p._grade_input(
            ep,
            source,
            p._grade_execution(grade.boot, grade.physical),
            p.grading.billing_grade(ep["final"], True),
        )
        for value, parents in [
            ({}, ()),
            ({"grade": {"scope": "live"}}, (ready.id,)),
            (proper, (ready.id,)),
            (proper, ()),
        ]:
            with pytest.raises(ValueError):
                db.commit_local(grade, value, parents)
        assert db.audit()["states"] == {"LOCAL": 1, "UNSENT": 1}


def test_public_draw_cannot_reuse_neighbor():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    observed = []
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: 0) as db:
            study = db.freeze(cfg)
            for draw in [0, 5]:

                def completed(action, operation, turn=0, draw=draw):
                    job = db.claim(draw, action=action, task=ep["task"], turn=turn)
                    ticket = p.schedule_job(queue, sample, job, operation, 0, db=db)
                    assert queue.complete(ticket, 0)
                    return job

                boot = completed("control", "boot")
                public = p.sessions.project_episode(
                    ep, p.public_execution(study, db.boot, boot.physical)
                )
                if observed:
                    with pytest.raises(ValueError):
                        db.commit_local(boot, observed[0]["baseline"])
                baseline = db.commit_local(boot, public["baseline"])
                parent = baseline
                for turn, event in enumerate(public["events"]):
                    tool = completed("tool", "tool", turn)
                    if observed:
                        with pytest.raises(ValueError):
                            db.commit_local(tool, observed[0]["events"][turn], (parent.id,))
                    value = (
                        event
                        if not event["reason"]
                        else {
                            "event": event,
                            "submission": public["submission"],
                            "patch": public["patch"],
                        }
                    )
                    parent = db.commit_local(tool, value, (parent.id,))
                grade = completed("grade", "grade")
                source = {"submission": public["submission"], "patch": public["patch"]}
                actual = p._grade_input(
                    ep,
                    source,
                    p._grade_execution(grade.boot, grade.physical),
                    p.grading.billing_grade(public["final"], True),
                )
                db.commit_local(grade, actual, (parent.id,))
                observed.append(public)
            assert (
                len({ev["proof"]["nonce"] for t in observed for ev in t["events"] if ev["proof"]})
                == 4
            )
            assert len({t["submission"]["events"] for t in observed}) == 2
        with p.ledger.Ledger(Path(tmp), clock=lambda: 0) as db:
            db.freeze(cfg)
            assert db.audit()["states"] == {"LOCAL": 20}
            assert db.audit()["objects"] == 20


@pytest.mark.parametrize(
    "bad",
    [
        {"tool": "list"},
        {"args": {}},
        {"tool": "submit", "args": {}, "extra": "private-sentinel"},
        {"tool": "list", "args": {"path": "."}, "extra": 1},
        {"tool": "list", "args": {"depth": [[[[[1]]]]]}},
    ],
)
def test_malformed_request_can_recover(bad):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: 0) as db:
            study = db.freeze(cfg)

            def start(action, operation, turn=0):
                job = db.claim(0, action=action, task=ep["task"], turn=turn)
                return job, p.schedule_job(queue, sample, job, operation, 0, db=db)

            boot, ticket = start("control", "boot")
            ctl = p.sessions.Controller(
                ep["initial"],
                physical=p.public_execution(study, db.boot, boot.physical),
                name="billing",
                probe=p.sessions.Probe("p0", "-2.345", -235, p.sessions._billing_actual),
            )
            ctl.reset("fixture-policy")
            assert queue.complete(ticket, 0)
            parent = db.commit_local(boot, ctl.baseline)
            for turn, action in enumerate(
                [bad, *[{"tool": e["tool"], "args": e["args"]} for e in ep["events"]]]
            ):
                job, ticket = start("tool", "tool", turn)
                state = ctl.session
                event = ctl.step(
                    state,
                    turn,
                    state.workspace,
                    action,
                    owner=state.owner,
                    request_id=state.request_id(turn),
                )
                assert queue.complete(ticket, 0)
                value = event
                if turn == 0:
                    assert event["status"] == "INVALID" and event["remaining"]["actions"] == 31
                    assert event["before"] == event[
                        "after"
                    ] and "private-sentinel" not in p.canonical(event)
                    with pytest.raises(ValueError):
                        db.commit_local(job, dict(event, **{"invalid_id": "0" * 64}), (parent.id,))
                if event["reason"]:
                    value = {"event": event, "submission": ctl.submission, "patch": ctl.patch}
                parent = db.commit_local(job, value, (parent.id,))
                if turn == 0:
                    assert len(event["invalid_id"]) == 64
            job, ticket = start("grade", "grade")
            source = {"submission": ctl.submission, "patch": ctl.patch}
            grade = p._grade_input(
                ep,
                source,
                p._grade_execution(job.boot, job.physical),
                p.grading.billing_grade(ep["final"], True),
            )
            assert grade["grade"]["terminal"] == 1 and queue.complete(ticket, 0)
            db.commit_local(job, grade, (parent.id,))
        with p.ledger.Ledger(Path(tmp), clock=lambda: 1) as db:
            db.freeze(cfg)
            assert db.audit()["states"] == {"LOCAL": 11}


def test_retry_binds_new_control_identity():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    host = p.operations.Host(8, 16384, 51200, 2)
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: 0) as db:
            study = db.freeze(cfg)
            first = db.claim(0, action="control", task=ep["task"], worker="A")
            foreign = p.sessions.project_episode(
                ep, p.public_execution(study, db.boot, first.physical)
            )
        with p.ledger.Ledger(Path(tmp), clock=lambda: 1) as db:
            db.freeze(cfg)
            retry = db.claim(0, action="control", task=ep["task"], worker="B")
            assert retry.seed == first.seed and retry.fence == 2
            queue = p.operations.Scheduler(host, quota)
            handle = p.schedule_job(queue, sample, retry, "boot", 1, db=db)
            assert queue.complete(handle, 1)
            for wrong in [
                foreign["baseline"],
                p.sessions.project_episode(ep, p.public_execution(study, db.boot, first.physical))[
                    "baseline"
                ],
            ]:
                with pytest.raises(ValueError):
                    db.commit_local(retry, wrong)
            public = p.sessions.project_episode(
                ep, p.public_execution(study, db.boot, retry.physical)
            )
            db.commit_local(retry, public["baseline"])
        with p.ledger.Ledger(Path(tmp), clock=lambda: 2) as db:
            db.freeze(cfg)
            assert db.audit()["states"] == {"LOCAL": 1, "UNSENT": 1}


def test_no_grade_before_input():
    from dataclasses import replace
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = replace(p._config(ep, p.ledger.IDLE), concurrency=2)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    now = [0]
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: now[0]) as db:
            study = db.freeze(cfg)
            early = db.claim(0, action="grade", task=ep["task"])
            with pytest.raises(ValueError):
                p.schedule_job(queue, sample, early, "grade", 0, db=db)
            assert not queue.occupied
            boot = db.claim(0, action="control", task=ep["task"])
            handle = p.schedule_job(queue, sample, boot, "boot", 0, db=db)
            assert queue.complete(handle, 0)
            first = db.claim(0, action="tool", turn=0, task=ep["task"])
            with pytest.raises(ValueError):
                p.schedule_job(queue, sample, first, "tool", 0, db=db)
            public = p.sessions.project_episode(
                ep, p.public_execution(study, db.boot, boot.physical)
            )
            parent = db.commit_local(boot, public["baseline"])
            for i, event in enumerate(public["events"]):
                job = db.claim(0, action="tool", turn=i, task=ep["task"], worker="B")
                handle = p.schedule_job(queue, sample, job, "tool", now[0], db=db)
                now[0] += 1
                assert queue.complete(handle, now[0])
                source = {"submission": public["submission"], "patch": public["patch"]}
                value = event if event["reason"] is None else dict(source, event=event)
                parent = db.commit_local(job, value, (parent.id,))
            norm = p.grading.billing_grade(ep["final"], True)
            payload = p._grade_input(
                ep, source, p._grade_execution(early.boot, early.physical), norm
            )
            with pytest.raises(ValueError):
                db.commit_local(early, payload, (parent.id,))
            grade = db.claim(0, action="grade", task=ep["task"], worker="B")
            slot = p.schedule_job(queue, sample, grade, "grade", now[0], db=db)
            assert queue.complete(slot, now[0])
            actual = p._grade_input(
                ep, source, p._grade_execution(grade.boot, grade.physical), norm
            )
            with pytest.raises(ValueError):
                db.commit_local(grade, actual, ())
            db.commit_local(grade, actual, (parent.id,))
            admit = [
                r
                for r in p.ledger.trace(db)["events"]
                if r[3] == "ADMITTED" and r[2] == grade.physical
            ]
            assert admit[0][4]["parents"] == [parent.id]
        with p.ledger.Ledger(Path(tmp), clock=lambda: 10) as db:
            db.freeze(cfg)
            assert db.audit()["states"] == {"LOCAL": 10, "UNSENT": 2}


@pytest.mark.parametrize(
    "bad,error",
    [("def broken(", "SyntaxError"), ("import fixture_not_shipped\n", "ModuleNotFoundError")],
)
def test_precollection_in_complete_workspace(bad, error):
    from copy import deepcopy
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: 0) as db:
            study = db.freeze(cfg)

            def start(action, operation, turn=0):
                job = db.claim(0, action=action, task=ep["task"], turn=turn)
                return job, p.schedule_job(queue, sample, job, operation, 0, db=db)

            boot, ticket = start("control", "boot")
            ctl = p.sessions.Controller(
                ep["initial"],
                physical=p.public_execution(study, db.boot, boot.physical),
                name="billing",
                probe=p.sessions.Probe("p0", "-2.345", -235, p.sessions._billing_actual),
            )
            ctl.reset("fixture-policy")
            assert queue.complete(ticket, 0)
            parent = db.commit_local(boot, ctl.baseline)
            wanted = {**ep["initial"], "src/producer.py": bad}
            patch = p.sessions._checked_delta(ep["initial"], wanted)
            for turn, (tool, kwargs) in enumerate(
                [("patch", {"unified_diff": patch}), ("submit", {})]
            ):
                job, ticket = start("tool", "tool", turn)
                event = ctl.act("fixture-policy", tool, **kwargs)
                assert event["status"] == "OK"
                source = {"submission": ctl.submission, "patch": ctl.patch}
                record = event if not turn else dict(source, event=event)
                assert queue.complete(ticket, 0)
                parent = db.commit_local(job, record, (parent.id,))
            assert ctl.production == wanted
            job, ticket = start("grade", "grade")
            value = p._grade_input(
                ep,
                source,
                p._grade_execution(job.boot, job.physical),
                p.grading.billing_grade(wanted, True),
            )
            grade = value["grade"]
            assert (grade["terminal"], grade["workspace"]) == (0, 0)
            assert grade["status"] == "NOT_REACHED_PATCH_INVALID"
            assert len(grade["runs"]) == 2 and {r["exception"] for r in grade["runs"]} == {error}
            assert len({r[x] for r in grade["runs"] for x in ["startup", "reference"]}) == 4
            assert queue.complete(ticket, 0)
            for field in [
                "reference",
                "startup",
                "exception",
                "site",
                "changed",
                "resolution_absent",
            ]:
                wrong = deepcopy(value)
                wrong["grade"]["runs"][0][field] = None
                with pytest.raises(ValueError):
                    db.commit_local(job, wrong, (parent.id,))
            result = db.commit_local(job, value, (parent.id,))
        with p.ledger.Ledger(Path(tmp), clock=lambda: 1) as db:
            db.freeze(cfg)
            assert db.audit()["states"] == {"LOCAL": 4}
            assert db.commit_local(job, value, (parent.id,)) == result


@pytest.mark.parametrize("refused", [True, False])
def test_refused_work_does_not_start_clock(refused):
    from dataclasses import replace
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = replace(p._config(ep, p.ledger.IDLE), concurrency=2)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    host = p.operations.Host(8, 16384, 51200, 2)
    now = [0]
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: now[0]) as db:
            db.freeze(cfg)
            queue = p.operations.Scheduler(host, quota)
            if refused:
                for action in ["grade", "tool"]:
                    early = db.claim(0, action=action, task=ep["task"])
                    with pytest.raises(ValueError):
                        p.schedule_job(queue, sample, early, action, 0, db=db)
                assert db.audit()["states"] == {"UNSENT": 2}
        now[0] = 610000
        with p.ledger.Ledger(Path(tmp), clock=lambda: now[0]) as db:
            study = db.freeze(cfg)
            queue = p.operations.Scheduler(host, quota)
            boot = db.claim(0, action="control", task=ep["task"])
            slot = p.schedule_job(queue, sample, boot, "boot", now[0], db=db)
            public = p.sessions.project_episode(
                ep, p.public_execution(study, db.boot, boot.physical)
            )
            now[0] += 100
            assert queue.complete(slot, now[0])
            parent = db.commit_local(boot, public["baseline"])
            for i, event in enumerate(public["events"]):
                job = db.claim(0, action="tool", turn=i, task=ep["task"], worker="B")
                slot = p.schedule_job(queue, sample, job, "tool", now[0], db=db)
                now[0] += 24000
                assert queue.complete(slot, now[0])
                source = {"submission": public["submission"], "patch": public["patch"]}
                value = event if event["reason"] is None else dict(source, event=event)
                parent = db.commit_local(job, value, (parent.id,))
            assert now[0] == 802100
            grade = db.claim(0, action="grade", task=ep["task"], worker="B")
            now[0] += 5000
            slot = p.schedule_job(queue, sample, grade, "grade", now[0], db=db)
            assert slot.deadline == 987100
            for _ in range(17):
                now[0] += 10000
                assert queue.heartbeat(slot, now[0])
                grade = db.heartbeat(grade)
            now[0] = 987099
            assert queue.complete(slot, now[0])
            payload = p._grade_input(
                ep,
                source,
                p._grade_execution(grade.boot, grade.physical),
                p.grading.billing_grade(ep["final"], True),
            )
            db.commit_local(grade, payload, (parent.id,))
        with p.ledger.Ledger(Path(tmp), clock=lambda: 987101) as db:
            db.freeze(cfg)
            assert db.audit()["states"]["LOCAL"] == 10


def test_factual_proof_labels():
    from experiments.full_application_rl.v13 import pipeline as p

    queue = p._assertions("T12", p.operations.fixture_check())
    assert queue["fixture.distinct_dispatch_ids"]["observed"] == 8
    assert "test_fair_dispatch" not in queue
    workflow = p._assertions("T13", p.billing_lineage())
    assert workflow["fixture.model_draw_count"]["observed"] == 0
    assert "test_fail_closed_lineage" not in workflow
    proof = p._assertions("T01", p.ledger.fixture_check())
    assert proof["fixture.default_scope"]["observed"] == "fixture"
    assert "test_proof_cannot_dispatch" not in proof


def test_real_grade_retry_inherits_launch_deadline():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    signer = p.ledger.FixtureSigner(b"v" * 32)
    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE, "controls")
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    host = p.operations.Host(8, 16384, 51200, 2)
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: 0) as db:
            db.freeze(cfg)
            a = db.claim(0, action="grade", task=ep["task"], worker="A")
            queue = p.operations.Scheduler(host, quota)
            db.clock = lambda: 5000
            held = p.schedule_job(queue, sample, a, "grade", 5000, db=db)
            assert held.deadline == 185000
        with p.ledger.Ledger(Path(tmp), clock=lambda: 10000, adjudicator=signer.verify) as db:
            db.freeze(cfg)
            assert queue.cancel_local(held, 10000)
            assert queue.reclaim(held, 10000, verified=True)
            db.confirm_cleanup(a, signer.sign(a, db.cleanup_request(a)))
            second = db.claim(0, action="grade", task=ep["task"], worker="B")
            assert second.until_ms == 185000
            fresh = p.operations.Scheduler(host, quota)
            retry = p.schedule_job(fresh, sample, second, "grade", 10000, db=db)
            assert retry.deadline == held.deadline
            assert db.audit()["states"] == {"UNSENT": 1, "CLAIMED": 1}


def test_reserved_grade_index():
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE, "controls")
    with TemporaryDirectory() as tmp, p.ledger.Ledger(Path(tmp), clock=lambda: 0) as db:
        db.freeze(cfg)
        before = db.audit()
        for index in (3, 8, 13, 4093):
            with pytest.raises(ValueError):
                db.claim(index, action="grade", task=ep["task"])
        assert db.audit() == before
        quota = p.operations.Quota(0, 0, 1)
        sample = p.operations.Sample(quota, 51200, 0, 0, 0)
        queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
        for index in (0, 1, 2, 4):
            job = db.claim(index + 10, action="grade", task=ep["task"])
            handle = p.schedule_job(queue, sample, job, "grade", 0, db=db)
            execution = p._grade_execution(job.boot, job.physical)
            source = p._control_input(ep, index, execution)
            grade = p.grading.billing_grade(p._masks(ep)[index], index != 4)
            value = p._grade_input(ep, source, execution, grade)
            assert queue.complete(handle, 0)
            assert db.commit_local(job, value).state == "ACCEPT"
        assert db.audit()["states"] == {"LOCAL": 4}


@pytest.mark.parametrize("mode", ["episode", "controls"])
def test_null_grade_is_terminal(mode, monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        _null_grade_roundtrip(mode, Path(tmp), monkeypatch)


@pytest.mark.parametrize("mode", ["episode", "controls"])
def test_accepted_grade_then_failure(mode, monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as tmp:
        _null_grade_roundtrip(mode, Path(tmp), monkeypatch, success_first=True)


def _null_grade_roundtrip(mode, tmp_path, monkeypatch, success_first=False):
    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE, mode)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    queue = p.operations.Scheduler(p.operations.Host(8, 16384, 51200, 2), quota)
    parents = ()
    with p.ledger.Ledger(tmp_path, clock=lambda: 0) as db:
        study = db.freeze(cfg)
        if mode == "episode":
            boot = db.claim(0, action="control", task=ep["task"])
            slot = p.schedule_job(queue, sample, boot, "boot", 0, db=db)
            public = p.sessions.project_episode(
                ep, p.public_execution(study, boot.boot, boot.physical)
            )
            assert queue.complete(slot, 0)
            parents = (db.commit_local(boot, public["baseline"]).id,)
            source = {"submission": public["submission"], "patch": public["patch"]}
            for i, event in enumerate(public["events"]):
                job = db.claim(0, turn=i, action="tool", task=ep["task"])
                slot = p.schedule_job(queue, sample, job, "tool", 0, db=db)
                assert queue.complete(slot, 0)
                value = event if event["reason"] is None else dict(source, event=event)
                parents = (db.commit_local(job, value, parents).id,)
        grade = db.claim(0, action="grade", task=ep["task"])
        handle = p.schedule_job(queue, sample, grade, "grade", 0, db=db)
        execution = p._grade_execution(grade.boot, grade.physical)
        if mode == "controls":
            source = p._control_input(ep, 0, execution)
        expected = p.grading.billing_grade(ep["final" if mode == "episode" else "initial"], True)
        normal = p._grade_input(ep, source, execution, expected)
        with monkeypatch.context() as m:
            m.setattr(p.grading, "billing_grade", lambda *a, **k: p.grading._null("infrastructure"))
            refused = p._grade_input(ep, source, execution, expected)
            other = p._grade_input(ep, source, p.ledger.IDLE, expected)
        assert queue.complete(handle, 0)
        for invalid in (
            other,
            dict(refused, grade=p.grading._null("correct")),
            dict(refused, patch="different"),
        ):
            with pytest.raises(ValueError):
                db.commit_local(grade, invalid, parents)
        if success_first:
            accepted = db.commit_local(grade, normal, parents)
            assert accepted.state == "ACCEPT"
            with pytest.raises(ValueError, match="quarantined"):
                db.commit_local(grade, refused, parents)
            for value in (normal, refused):
                with pytest.raises(ValueError):
                    db.commit_local(grade, value, parents)
            assert db.audit()["states"]["QUARANTINE"] == 1
        else:
            result = db.commit_local(grade, refused, parents)
            assert (result.state, result.reason, result.parents) == (
                "QUARANTINE",
                "infrastructure",
                parents,
            )
            assert db.commit_local(grade, refused, parents) == result
            assert refused["grade"] == p.grading._null("infrastructure")
            observation = p.decode_strict(
                (tmp_path / "objects" / result.artifacts[0].sha).read_bytes()
            )
            assert observation == refused
            previous = set((tmp_path / "objects").iterdir())
            changed = dict(refused, grade=p.grading._null("integrity"))
            with pytest.raises(ValueError):
                db.commit_local(grade, changed, parents)
            assert set((tmp_path / "objects").iterdir()) == previous
            assert observation["failure"]["execution"] == execution
            with pytest.raises(ValueError):
                db.commit_local(grade, normal, parents)
            assert db.audit()["states"] == (
                {"LOCAL": 9, "QUARANTINE": 1} if parents else {"QUARANTINE": 1}
            )
    if success_first:
        with p.ledger.Ledger(tmp_path, clock=lambda: 45001) as reopened:
            reopened.freeze(cfg)
            with pytest.raises(ValueError):
                reopened.commit_local(grade, normal, parents)
            with pytest.raises(ValueError):
                reopened._parents((accepted.id,))
            trace = p.ledger.trace(reopened)
            assert trace["audit"]["states"]["QUARANTINE"] == 1
            (dispute,) = [r[4] for r in trace["events"] if r[3] == "CONFLICT"]
            assert dispute[1] == [accepted.id]
            other = p.Receipt.read(dispute[0])
            assert other.state == "QUARANTINE" and other.parents == parents
            assert (
                p.decode_strict((tmp_path / "objects" / other.artifacts[0].sha).read_bytes())
                == refused
            )
        return
    with p.ledger.Ledger(tmp_path, clock=lambda: 45001) as db:
        db.freeze(cfg)
        assert db.commit_local(grade, refused, parents) == result
        with pytest.raises(ValueError):
            db.commit_local(grade, normal, parents)
        with pytest.raises(ValueError):
            db.claim(0, action="grade", task=ep["task"], worker="B")
        with pytest.raises(ValueError):
            db._parents((result.id,))
        assert db.claim(1, action="grade" if mode == "controls" else "control", task=ep["task"])
        assert db.audit()["states"]["QUARANTINE"] == 1
        (dispute,) = [r[4] for r in p.ledger.trace(db)["events"] if r[3] == "CONFLICT"]
        assert dispute[1] == [result.id]
        assert p.Receipt.read(dispute[0]).state == "ACCEPT"


@pytest.mark.parametrize("at", [1, 3, 6, 8, 15])
def test_trial_retains_failure(at, monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    original = p.grading.billing_grade
    calls = []

    def injected(files, submitted, *, execution=None):
        if execution is not None:
            calls.append(execution)
            if len(calls) == at:
                return p.grading._null("infrastructure")
        return original(files, submitted, execution=execution)

    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(p, "PROOF", Path(tmp).resolve(strict=True))
        monkeypatch.setattr(p.grading, "billing_grade", injected)
        with pytest.raises(ValueError, match="quarantined") as err:
            p.billing_lineage()
        assert len(calls) == at
        key = err.value.key
        raw = p._read(p._object(key))
        assert p.blob_id(raw) == key
        failure = p.decode_strict(raw)
        assert failure["scope"] == "fixture" and failure["subject"] == "T13"
        _check_prefix(p, failure, calls)
        trace = failure["trace"]
        assert trace["audit"]["states"]["QUARANTINE"] == 1
        terminal = trace["events"][-1]
        assert terminal[3] == "QUARANTINE"
        receipt = p.Receipt.read(terminal[4])
        assert receipt.state == "QUARANTINE" and receipt.reason == "infrastructure"
        assert bool(receipt.parents) == (at % 5 == 1)
        assert len(failure["objects"]) == trace["audit"]["objects"]
        for sha, obj in failure["objects"].items():
            assert p.blob_id(p.canonical(obj).encode()) == sha
        payload = failure["objects"][receipt.artifacts[0].sha]
        assert payload["failure"]["execution"] == calls[-1]
        assert payload["grade"] == p.grading._null("infrastructure")
        assert not (p.PROOF / "T13.json").exists()
        with pytest.raises(ValueError):
            p.verify("T13", key)


def _check_prefix(p, failure, calls):
    observed = []
    seen = set()
    streams = [*failure["prefix"], failure]
    assert len(streams) == (len(calls) - 1) // 5 * 2 + (1 if len(calls) % 5 == 1 else 2)
    for i, stream in enumerate(streams):
        trace = stream["trace"]
        rows = trace["events"]
        assert p.ledger.validate_trace(stream["study"], rows) == trace["audit"]["tip"]
        assert len(stream["objects"]) == trace["audit"]["objects"]
        if stream is not failure:
            assert trace["audit"]["states"] == {"LOCAL": 4 if i % 2 else 10}
        prior = ()
        for j in range(2, len(rows), 4):
            job = rows[j][4]
            entry = rows[j + 3]
            assert entry[2] == job["physical"]
            receipt = p.Receipt.read(entry[4])
            assert receipt.id not in seen and receipt.parents == prior
            assert (receipt.subject, receipt.study) == (job["job"], stream["study"])
            seen.add(receipt.id)
            prior = () if i % 2 else (receipt.id,)
            if entry is not rows[-1] or stream is not failure:
                assert receipt.state == "ACCEPT"
            else:
                assert receipt.state == "QUARANTINE"
            (blob,) = receipt.artifacts
            payload = stream["objects"][blob.sha]
            blob.verify(p.canonical(payload).encode())
            if job["action"] == "grade":
                execution = p._grade_execution(job["boot"], job["physical"])
                assert payload.get("failure", payload["grade"])["execution"] == execution
                observed.append(execution)
    assert observed == calls
    assert len(seen) == len(calls) + 9 * ((len(calls) + 4) // 5)


@pytest.mark.parametrize("at", [1, 6, 8, 15])
@pytest.mark.parametrize("fault", ["terminal", "repeat", "exception", "malformed"])
def test_trial_retains_mismatch(at, fault, monkeypatch):
    from copy import deepcopy
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    original = p.grading.billing_grade
    calls = []
    sample = {}

    def inject(files, submitted, *, execution=None):
        value = original(files, submitted, execution=execution)
        if execution is None:
            return value
        calls.append(execution)
        if len(calls) == at:
            sample["expected"] = deepcopy(value)
            if fault == "terminal":
                value["terminal"] = 1 - value["terminal"]
            elif fault == "repeat":
                value["runs"][1]["actual"][0]["value"] += 1
            elif fault == "malformed":
                return {"unexpected": "never-relay"}
            else:
                raise OSError("never-relay")
            sample["observed"] = deepcopy(value)
        return value

    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(p, "PROOF", Path(tmp).resolve(strict=True))
        monkeypatch.setattr(p.grading, "billing_grade", inject)
        with pytest.raises(ValueError, match="quarantined") as err:
            p.billing_lineage()
        assert len(calls) == at
        raw = p._read(p._object(err.value.key))
        assert b"never-relay" not in raw
        failure = p.decode_strict(raw)
        _check_prefix(p, failure, calls)
        diagnostic = failure["diagnostic"]
        assert diagnostic["execution"] == calls[-1]
        assert diagnostic["expected"] == sample["expected"]
        if "observed" in sample:
            assert diagnostic["observed"] == sample["observed"]
        else:
            assert diagnostic["observed"] is None
        cause = "infrastructure" if fault == "exception" else "integrity"
        assert failure["trace"]["events"][-1][4]["reason"] == cause
        assert not (p.PROOF / "T13.json").exists()


@pytest.mark.parametrize(
    "operation, trigger, prior", [("boot", 2, 14), ("tool", 11, 17), ("grade", 8, 25)]
)
def test_trial_retains_interruption(operation, trigger, prior, monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    calls = []
    original = p.schedule_job

    def interrupted(queue, sample, job, op, now, *, db):
        ticket = original(queue, sample, job, op, now, db=db)
        if op == operation:
            calls.append(job.physical)
            if len(calls) == trigger:
                raise RuntimeError("never-relay")
        return ticket

    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(p, "PROOF", Path(tmp).resolve(strict=True))
        monkeypatch.setattr(p, "schedule_job", interrupted)
        with pytest.raises(ValueError, match="interrupted") as err:
            p.billing_lineage()
        assert len(calls) == trigger
        raw = p._read(p._object(err.value.key))
        assert b"never-relay" not in raw
        failure = p.decode_strict(raw)
        streams = [*failure["prefix"], failure]
        assert len({k for s in streams for k in s["objects"]}) == prior
        assert failure["trace"]["events"][-1][2:4] == [calls[-1], "ADMITTED"]
        assert failure["trace"]["audit"]["states"]["CLAIMED"] == 1
        for s in streams:
            assert (
                p.ledger.validate_trace(s["study"], s["trace"]["events"])
                == s["trace"]["audit"]["tip"]
            )
        assert failure["status"] == "BLOCKED"
        with pytest.raises(ValueError):
            p.verify("T13", err.value.key)


@pytest.mark.parametrize("at", range(1, 7))
@pytest.mark.parametrize("method", ["__enter__", "freeze", "__exit__"])
def test_failure_between_studies(at, method, monkeypatch):
    import sqlite3
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    calls = []
    orig = getattr(p.ledger.Ledger, method)

    def broken(db, *args, **kwargs):
        calls.append(db)
        if len(calls) == at:
            if method == "__exit__":
                orig(db, *args, **kwargs)
            raise sqlite3.OperationalError("do-not-print")
        return orig(db, *args, **kwargs)

    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(p, "PROOF", Path(tmp).resolve(strict=True))
        monkeypatch.setattr(p.ledger.Ledger, method, broken)
        with pytest.raises(Exception) as stopped:
            p.billing_lineage()
        assert isinstance(stopped.value, p.TrialInterrupted)
        assert len(calls) == at
        raw = p._read(p._object(stopped.value.key))
        assert b"do-not-print" not in raw
        report = p.decode_strict(raw)
        assert report["status"] == "BLOCKED"
        assert report["phase"] == ("close" if method == "__exit__" else "startup")
        assert report["stream_index"] == at - 1
        assert report["trace"] is None and not report["objects"]
        streams = report["prefix"]
        assert len(streams) == at - int(method != "__exit__")
        seen = set()
        for i, stream in enumerate(streams):
            trace = stream["trace"]
            assert (
                p.ledger.validate_trace(stream["study"], trace["events"]) == trace["audit"]["tip"]
            )
            assert len(stream["objects"]) == (4 if i % 2 else 10)
            for row in trace["events"]:
                if row[3] == "LOCAL":
                    receipt = p.Receipt.read(row[4])
                    assert receipt.id not in seen
                    seen.add(receipt.id)
                    (blob,) = receipt.artifacts
                    blob.verify(p.canonical(stream["objects"][blob.sha]).encode())
        assert not (p.PROOF / "T13.json").exists()


@pytest.mark.parametrize("stream", range(6))
@pytest.mark.parametrize("damage", ["missing", "corrupt"])
def test_partial_evidence_after_object_loss(stream, damage, monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    original = p.schedule_job
    saved = {}

    def probe(queue, sample, job, op, now, *, db):
        ticket = original(queue, sample, job, op, now, db=db)
        position = (job.draw // 5) * 2 + int(db.config.mode == "controls")
        if op == "grade" and position == stream and (not stream % 2 or job.draw % 5 == 2):
            observed = p._snapshot(db)
            key = next(iter(observed["objects"]))
            saved.update(snapshot=observed, key=key)
            artifact = db.root / "objects" / key
            if damage == "missing":
                artifact.unlink()
            else:
                artifact.write_bytes(b"untrusted-do-not-copy")
            raise RuntimeError("interrupted")
        return ticket

    with TemporaryDirectory() as tmp:
        monkeypatch.setattr(p, "PROOF", Path(tmp).resolve(strict=True))
        monkeypatch.setattr(p, "schedule_job", probe)
        with pytest.raises(p.TrialInterrupted) as err:
            p.billing_lineage()
        raw = p._read(p._object(err.value.key))
        assert b"untrusted-do-not-copy" not in raw
        report = p.decode_strict(raw)
        assert report["status"] == "BLOCKED" and len(report["prefix"]) == stream
        trace = report["trace"]
        assert trace is not None
        assert trace["audit"] is None
        partial = report["partial"]
        assert partial["status"] == "UNTRUSTED"
        assert p.ledger.validate_trace(report["study"], trace["events"]) == partial["tip"]
        before = saved["snapshot"]
        previous = before["trace"]["events"]
        assert trace["events"][: len(previous)] == previous
        assert report["objects"] == {
            k: v for k, v in before["objects"].items() if k != saved["key"]
        }
        assert partial["damaged"] == {
            saved["key"]: {
                "reason": damage,
                "observed": None if damage == "missing" else p.blob_id(b"untrusted-do-not-copy"),
            }
        }
        with pytest.raises(ValueError):
            p.verify("T13", err.value.key)
        assert not (p.PROOF / "T13.json").exists()


@pytest.mark.parametrize(
    "count,late", [(0, False), (5, False), (5, True), (7, False), (14, True), (14, False)]
)
def test_broker_time_cap(count, late):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    ep = p.sessions.billing_episode()
    cfg = p._config(ep, p.ledger.IDLE)
    quota = p.operations.Quota(0, 0, 1)
    sample = p.operations.Sample(quota, 51200, 0, 0, 0)
    host = p.operations.Host(8, 16384, 51200, 2)
    signer = p.ledger.FixtureSigner(b"z" * 32)
    now = [100]
    with TemporaryDirectory() as tmp:
        with p.ledger.Ledger(Path(tmp), clock=lambda: now[0], adjudicator=signer.verify) as db:
            study = db.freeze(cfg)
            queue = p.operations.Scheduler(host, quota)
            boot = db.claim(0, action="control", task=ep["task"])
            slot = p.schedule_job(queue, sample, boot, "boot", now[0], db=db)
            ctl = p.sessions.Controller(
                ep["initial"],
                name="billing",
                physical=p.public_execution(study, db.boot, boot.physical),
                probe=p.sessions.Probe("p0", "-2.345", -235, p.sessions._billing_actual),
            )
            ctl.reset("fixture-policy")
            assert queue.complete(slot, now[0])
            parent = db.commit_local(boot, ctl.baseline)
            for i in range(count + int(late)):
                if i == count:
                    now[0] = 560100
                job = db.claim(0, action="tool", turn=i, task=ep["task"])
                handle = p.schedule_job(queue, sample, job, "tool", now[0], db=db)
                state = ctl.session
                item = {"tool": "list", "args": {"path": "."}}
                if i < 7:
                    ev = ep["events"][i]
                    item = {"tool": ev["tool"], "args": ev["args"]}
                if i == count and count != 5:
                    item = {"tool": "submit", "args": {}}
                event = ctl.step(
                    state,
                    i,
                    state.workspace,
                    item,
                    owner=state.owner,
                    request_id=state.request_id(i),
                    elapsed_ms=40000,
                    tokens=1,
                )
                for _ in range(3):
                    now[0] += 10000
                    assert queue.heartbeat(handle, now[0])
                    job = db.heartbeat(job)
                now[0] += 10000
                if i == count:
                    if count == 5:
                        assert ctl.production == ep["final"]
                    assert not queue.complete(handle, now[0])
                    with pytest.raises(ValueError):
                        db.commit_local(
                            job,
                            dict(event=event, submission=ctl.submission, patch=ctl.patch),
                            (parent.id,),
                        )
                    with pytest.raises(ValueError):
                        db.claim(0, action="grade", task=ep["task"])
                    assert queue.reclaim(handle, now[0], verified=True)
                    db.confirm_cleanup(job, signer.sign(job, db.cleanup_request(job)))
                else:
                    assert queue.complete(handle, now[0])
                    parent = db.commit_local(job, event, (parent.id,))
            now[0] = 600100
            with pytest.raises(ValueError):
                db.claim(0, action="tool", turn=count, task=ep["task"])
        with p.ledger.Ledger(Path(tmp), clock=lambda: now[0], adjudicator=signer.verify) as db:
            db.freeze(cfg)
            assert callable(getattr(db, "grade_source", None)), (
                "time cap needs a durable submission"
            )
            grade = db.claim(0, action="grade", task=ep["task"])
            with pytest.raises(ValueError):
                db.grade_source(grade)
            queue = p.operations.Scheduler(host, quota)
            ticket = p.schedule_job(queue, sample, grade, "grade", now[0], db=db)
            source = db.grade_source(grade)
            assert source["submission"]["reason"] == "TIME_CAP"
            assert source["submission"]["events"] == p.content_id(
                "fixture.events", ctl.events[:count]
            )
            files = ep["initial" if not count else "partial" if count == 5 else "final"]
            assert source["submission"]["final"] == p.content_id("tree", files)
            expected = p.grading.billing_grade(files, False)
            value = p._grade_input(
                ep, source, p._grade_execution(grade.boot, grade.physical), expected
            )
            assert (value["grade"]["terminal"], value["grade"]["workspace"]) == (0, int(count >= 7))
            assert queue.complete(ticket, now[0])
            with pytest.raises(ValueError):
                db.commit_local(
                    grade,
                    dict(value, submission=dict(source["submission"], reason="SUBMITTED")),
                    (parent.id,),
                )
            result = db.commit_local(grade, value, (parent.id,))
        with p.ledger.Ledger(Path(tmp), clock=lambda: now[0] + 1, adjudicator=signer.verify) as db:
            db.freeze(cfg)
            assert db.commit_local(grade, value, (parent.id,)) == result
            assert db.audit()["states"]["LOCAL"] == count + 2
            assert sum(
                r[3] == "CLAIMED" and r[4]["action"] == "tool" for r in p.ledger.trace(db)["events"]
            ) == count + int(late)


def test_runtime_bound_producer(monkeypatch):
    from pathlib import Path
    from tempfile import TemporaryDirectory

    from experiments.full_application_rl.v13 import pipeline as p

    with TemporaryDirectory() as d:
        monkeypatch.setattr(p, "PROOF", Path(d).resolve(strict=True))
        original = p._inputs()
        expected = p.content_id("producer", original)
        root = p.check("T13")
        report = p.verify("T13", root)
        for name in p.STAGES:
            item = p.verify(name, p.pointer(name))
            assert item["producer"] == item["receipt"]["producer"] == expected
        payload = report["payload"]
        assert payload["code"] == expected
        rows = [stream for trial in payload["trials"] for stream in (trial, trial["controls"])]
        receipts = [e[4] for s in rows for e in s["trace"]["events"] if e[3] == "LOCAL"]
        assert len(receipts) == 42 and {r["producer"] for r in receipts} == {expected}
        for key in ("sqlite", "platform", "python"):
            changed = dict(original, **{key: "different"})
            with pytest.raises(ValueError):
                p._build("T13", report["parents"], changed, payload, report["metrics"])
        with monkeypatch.context() as m:
            m.setattr(p.sqlite3, "sqlite_version", "different")
            mutated = p._inputs()
            assert mutated["files"] == original["files"]
            with pytest.raises(ValueError):
                p.verify("T13", root)
            with pytest.raises(ValueError):
                p.validate_lineage(payload)
            alternative = p.billing_lineage()
            p.validate_lineage(alternative)
            assert alternative["code"] == p.content_id("producer", mutated) != expected
            for first, second in zip(payload["trials"], alternative["trials"], strict=True):
                assert first["study"] != second["study"]
                assert first["controls"]["study"] != second["controls"]["study"]
        assert p.verify("T13", root) == report
