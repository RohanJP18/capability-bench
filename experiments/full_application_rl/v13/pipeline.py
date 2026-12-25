"""P1 fixture workflow. No model or guest transport."""

import os
import sqlite3
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from . import benchmark, grading, ledger, operations, sessions
from .records import Blob, Receipt, blob_id, canonical, content_id, decode_strict, require_id


def _require(ok):
    if not ok:
        raise ValueError("P1 evidence mismatch")


def _same(actual, expected):
    _require(canonical(actual) == canonical(expected))


def _masks(ep):
    starter = ep["initial"]
    consumer_only = {**starter, "src/consumer.py": ep["final"]["src/consumer.py"]}
    return (starter, ep["partial"], consumer_only, ep["final"], ep["final"])


def _config(ep, code, mode="episode"):
    return ledger.Config(cap=0, source=ep["task"], tool=code, grade=code, concurrency=1, mode=mode)


def _grade_execution(boot, physical):
    return content_id("grade-execution", [boot, physical])


def schedule_job(queue, sample, job, operation, now, *, db):
    _require(type(queue) is operations.Scheduler)
    ticket = operations.Job(job.physical, operation, episode_until=job.until_ms)
    return db.dispatch_local(job, now, queue, ticket, sample)


def public_execution(study, boot, control):
    return content_id("public-trial", [study, boot, require_id(control)])


_CHECKS = (0, 1, 2, 4)


def _patch_blob(delta):
    raw = delta.encode()
    return {"sha": blob_id(raw), "bytes": len(raw), "class": "public", "media": "text/x-diff"}


def _control_input(ep, index, execution):
    files = _masks(ep)[index]
    patch = sessions._checked_delta(ep["initial"], files)
    submission = {
        "task": ep["task"],
        "initial": content_id("tree", ep["initial"]),
        "final": content_id("tree", files),
        "patch": _patch_blob(patch),
        "events": content_id("synthetic-control", [execution, index, ep["task"]]),
        "reason": "NO_SUBMIT" if index == 4 else "SUBMITTED",
    }
    return {"submission": submission, "patch": patch}


def _recordable(actual, expected):
    """Retain numerical disagreements, never arbitrary text or extra fields."""
    if type(actual) is not type(expected):
        return False
    if type(expected) is dict:
        return actual.keys() == expected.keys() and all(
            _recordable(actual[k], v) for k, v in expected.items()
        )
    if type(expected) is list:
        return len(actual) == len(expected) and all(
            _recordable(x, y) for x, y in zip(actual, expected, strict=True)
        )
    if type(expected) is int:
        return -(2**63) <= actual < 2**63
    return actual == expected


def _grade_input(ep, source, execution, expected, *, diagnostic=None):
    """Grade only bytes reconstructed from the locked starter and the submitted delta."""
    sub = source["submission"]
    _same(sub["task"], ep["task"])
    _same(sub["initial"], content_id("tree", ep["initial"]))
    _same(sub["patch"], _patch_blob(source["patch"]))
    files = ep["initial"].copy()
    if source["patch"]:
        sessions._apply(source["patch"], files)
    _same(content_id("tree", files), sub["final"])
    _require(sub["reason"] in ("SUBMITTED", "NO_SUBMIT", "TIME_CAP", "TOKEN_CAP", "ACTION_CAP"))

    def quarantine(cause, observed=None):
        if diagnostic is not None:
            diagnostic.update(execution=execution, expected=target, observed=observed)
        return grading.grade_failure(sub, source["patch"], execution, cause)

    target = grading.project_grade(expected, execution)
    _same(target["tree"], sub["final"])
    try:
        result = grading.billing_grade(files, sub["reason"] == "SUBMITTED", execution=execution)
    except (OSError, RuntimeError):
        return quarantine("infrastructure")
    except (TypeError, ValueError, KeyError, IndexError, AttributeError, ArithmeticError):
        return quarantine("integrity")
    if type(result) is dict and set(result) == {"terminal", "workspace", "status"}:
        if result["terminal"] is None and result["workspace"] is None:
            try:
                return quarantine(result["status"], result)
            except ValueError:
                return quarantine("integrity")
    if not _recordable(result, target):
        return quarantine("integrity")
    if result != target:
        return quarantine("integrity", result)
    return {**source, "grade": result}


class GradeQuarantined(ValueError):
    def __init__(self, key):
        self.key = require_id(key)
        super().__init__(f"fixture grade quarantined ({key})")


def _snapshot(db):
    """Copy the verified stream while the underlying object store is still open."""
    trace = ledger.trace(db)
    objects = {}
    for row in trace["events"]:
        if row[3] in ("LOCAL", "QUARANTINE", "CONFLICT"):
            receipt = row[4][0] if row[3] == "CONFLICT" else row[4]
            for ref in Receipt.read(receipt).artifacts:
                raw = _read(db.root / "objects" / ref.sha)
                ref.verify(raw)
                objects[ref.sha] = decode_strict(raw)
    _require(len(objects) == trace["audit"]["objects"])
    return {"study": db.study, "trace": trace, "objects": objects}


def _partial(db):
    """Salvage intact bytes for diagnosis only. Never issue an audit or pass."""
    rows, objects, damaged = [], {}, {}
    tip = ledger.IDLE
    complete = False
    try:
        # A normal stream has at most 42 events. Do not follow an arbitrary
        # broken tail or extract a receipt before checking its event link.
        cursor = db._db.execute("SELECT * FROM events ORDER BY seq LIMIT 129")
        for i, at, physical, action, body, chain in cursor:
            if i != len(rows) + 1 or i > 128 or type(body) is not str or len(body) > 65536:
                break
            value = ledger.json_to_map(body)
            if (
                type(at) is not int
                or at < 0
                or (rows and at < rows[-1][1])
                or chain != content_id("event", [db.study, i, tip, at, physical, action, value])
            ):
                break
            if not rows and (physical, action, value) != (None, "FREEZE", db.study):
                break
            receipt = None
            if action in ("LOCAL", "QUARANTINE", "CONFLICT"):
                receipt = Receipt.read(value[0] if action == "CONFLICT" else value)
                if (
                    receipt.study != db.study
                    or receipt.producer != db.config.tool
                    or len(receipt.artifacts) != 1
                ):
                    break
            rows.append([i, at, physical, action, value, chain])
            tip = chain
            if receipt is None:
                continue
            (ref,) = receipt.artifacts
            observed = None
            reason = "unreadable"
            try:
                raw = _read(db.root / "objects" / ref.sha)
                observed = blob_id(raw)
                reason = "corrupt"
                ref.verify(raw)
                objects[ref.sha] = decode_strict(raw)
                continue
            except FileNotFoundError:
                reason = "missing"
            except (OSError, ValueError, TypeError, RecursionError):
                pass
            damaged[ref.sha] = {"reason": reason, "observed": observed}
        else:
            complete = True
    except (
        sqlite3.Error,
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
    ):
        pass
    return {
        "study": db.study,
        "objects": objects,
        "trace": {"events": rows, "audit": None, "commits_ns": list(db.timings)},
        "partial": {
            "status": "UNTRUSTED",
            "tip": tip,
            "damaged": damaged,
            "chain_complete": complete,
        },
    }


class TrialInterrupted(ValueError):
    def __init__(self, key):
        self.key = require_id(key)
        super().__init__(f"fixture interrupted ({key})")


@contextmanager
def _stream(now, prefix, config, *, persist=True):
    """One non-nested ledger. A closed stream is present exactly once."""
    index = len(prefix)
    phase = "startup"
    current = {"study": None, "trace": None, "objects": {}}
    retained = None
    try:
        with TemporaryDirectory() as tmp, ledger.Ledger(Path(tmp), clock=lambda: now[0]) as db:
            study = db.freeze(config)
            phase = "running"
            try:
                yield db, study
                prefix.append(_snapshot(db))
                phase = "close"
            except (GradeQuarantined, TrialInterrupted) as exc:
                retained = exc
                raise
            except Exception:
                # Avoid arbitrary exception text, including paths and guest messages.
                try:
                    current = _snapshot(db)
                except Exception:
                    current = _partial(db)
                raise
    except (GradeQuarantined, TrialInterrupted):
        raise
    except Exception:
        if not persist:
            raise
        if retained is not None:
            raise retained from None
        key = _put(
            {
                "scope": "fixture",
                "subject": "T13",
                "status": "BLOCKED",
                "producer": config.tool,
                "prefix": prefix,
                "phase": phase,
                "stream_index": index,
                "mode": config.mode,
                **current,
            }
        )
        raise TrialInterrupted(key) from None


def _record(db, job, payload, parents=(), *, prefix, diagnostic):
    receipt = db.commit_local(job, payload, parents)
    if receipt.state == "QUARANTINE":
        key = _put(
            {
                "scope": "fixture",
                "subject": "T13",
                "status": "QUARANTINE",
                "producer": db.config.tool,
                "receipt": receipt.id,
                "prefix": prefix,
                "diagnostic": diagnostic,
                **_snapshot(db),
            }
        )
        raise GradeQuarantined(key)
    _require(receipt.state == "ACCEPT")
    return receipt


def _control_trial(ep, code, grades, ordinal, host, sample, prefix):
    """No control grade or synthetic submission can be a parent of the policy grade."""
    now = [0]
    queue = operations.Scheduler(host, sample.quota)
    ids = []
    records = []
    with _stream(now, prefix, _config(ep, code, "controls")) as (db, study):
        for index in _CHECKS:
            job = db.claim(ordinal * 5 + index, task=ep["task"], action="grade")
            ticket = schedule_job(queue, sample, job, "grade", now[0], db=db)
            execution = _grade_execution(job.boot, job.physical)
            diagnostic = {}
            value = _grade_input(
                ep,
                _control_input(ep, index, execution),
                execution,
                grades[index],
                diagnostic=diagnostic,
            )
            now[0] += 1
            _require(queue.complete(ticket, now[0]))
            ids.append(_record(db, job, value, prefix=prefix, diagnostic=diagnostic).id)
            records.append(value)
    return dict(study=study, trace=prefix[-1]["trace"], records=records), ids


def _trial(ep, code, grades, ordinal, prefix=None):
    """Execute public actions serially under a real ledger and simulated clock."""
    retained = prefix
    if prefix is None:
        prefix = []
    # Two physical slots are the admission minimum. Run one workflow at a time.
    host = operations.Host(8, 16384, 51200, 2)
    sample = operations.Sample(operations.Quota(0, 0, 1), 51200, 0, 0, 0)
    queue = operations.Scheduler(host, sample.quota)
    receipts = []
    now = [0]
    with _stream(now, prefix, _config(ep, code), persist=retained is not None) as (db, study):
        diagnostic = {}

        def perform(action, operation, draw, turn, call):
            # Reserve a disjoint set of five fixture draw IDs per replay.
            job = db.claim(5 * ordinal + draw, task=ep["task"], turn=turn, action=action)
            lease = schedule_job(queue, sample, job, operation, now[0], db=db)
            if action == "control":
                value = call(job)
            elif action == "grade":
                value = call(_grade_execution(job.boot, job.physical))
            else:
                value = call()
            now[0] += 1
            _require(queue.complete(lease, now[0]))
            parents = (receipts[-1].id,) if receipts else ()
            stored = value
            if action == "tool" and value["reason"] is not None:
                stored = {"event": value, "submission": ctl.submission, "patch": ctl.patch}
            receipts.append(_record(db, job, stored, parents, prefix=prefix, diagnostic=diagnostic))
            return value

        ctl = projected = None

        def start(job):
            nonlocal ctl, projected
            physical = public_execution(study, job.boot, job.physical)
            projected = sessions.project_episode(ep, physical)
            ctl = sessions.Controller(
                ep["initial"],
                physical=physical,
                name="billing",
                probe=sessions.Probe("p0", "-2.345", -235, sessions._billing_actual),
            )
            ctl.reset("fixture-policy")
            return ctl.baseline

        _same(perform("control", "boot", 0, 0, start), projected["baseline"])

        def step():
            return ctl.act("fixture-policy", event["tool"], **event["args"])

        for i, event in enumerate(projected["events"]):
            _same(perform("tool", "tool", 0, i, step), event)
            if i == 3:
                _same(ctl.production, ep["partial"])
                _require(ctl.public_proof(event))
            if i == 6:
                _require(ctl.public_proof(event, final=True))
        _same(ctl.submission, projected["submission"])
        _same(ctl.production, ep["final"])
        _same(ctl.patch, ep["patch"])
        source = {"submission": ctl.submission, "patch": ctl.patch}
        _same(source["submission"]["reason"], "SUBMITTED")
        _same(source["submission"]["events"], content_id("fixture.events", ctl.events))

        def grade(execution):
            return _grade_input(ep, source, execution, grades[3], diagnostic=diagnostic)

        measured = perform("grade", "grade", 0, 0, grade)
    controls, control_ids = _control_trial(ep, code, grades, ordinal, host, sample, prefix)
    observed = [r["grade"] for r in controls["records"]]
    observed.insert(3, measured["grade"])
    return dict(
        study=study,
        controls=controls,
        trace=prefix[-2]["trace"],
        receipt_ids=[r.id for r in receipts] + control_ids,
        public={
            **projected,
            "baseline": ctl.baseline,
            "events": ctl.events,
            "submission": ctl.submission,
            "patch": ctl.patch,
            "final": ctl.production,
        },
        observed_grades=observed,
        semantic=content_id("billing-replay", [study, ep, grades]),
    )


def billing_lineage():
    episode = sessions.billing_episode()
    code = content_id("producer", _inputs())
    # Semantic comparison vectors. Only separately invoked job records are observations.
    grades = [
        grading._declared_grade(grading._lock(), mask, i != 4)
        for i, mask in enumerate((0, 1, 2, 3, 3))
    ]
    trials = []
    prefix = []
    for ordinal in range(3):
        trial = _trial(episode, code, grades, ordinal, prefix)
        trials.append(trial)
    _require(len({t["semantic"] for t in trials}) == 1)
    events = episode["events"]
    failed, passed = events[3], events[6]
    return {
        "episode": episode,
        "grades": grades,
        "trials": trials,
        "code": code,
        "targets": [e["seq"] for e in events if e["seq"] > failed["seq"]],
        "test_before_edit": any(e["tool"] == "run" for e in events[:2]),
        "recovery": failed["proof"]["outcome"] is False
        and passed["proof"]["outcome"] is True
        and passed["tree"] == episode["submission"]["final"]
        and grades[3]["terminal"] == 1,
        "gate": {
            "production": "BLOCKED",
            "model_draws": 0,
            "eligible_tasks": 0,
            "scope": "fixture",
            "blockers": [
                "live-host",
                "source-rights",
                "independent-controls",
                "calibration",
                "training",
            ],
        },
    }


# Fixed, closed-world fixture vectors. Also check the business assertions and
# reconstruct volatile executions independently. These hashes confer no trust.
GOLDEN = {
    "T04": "2cd68fd4805502aebf77ec218b57f20a33b7edeaad22a54b403fce93fb074dda",
    "T05": "e26b3c7cdb6bd37869386f51c4e06d4d0a91a3bcee12c48693059ec03adc9f64",
    "T12": "7d59d6c44b7d2996cbb8c9961b1d3834f858db56f9c056c3e5c0e293c3df623f",
    "public": "7bfa6e5dc3cff8cd12d252fd829ab5b55efe98707cdabcb72515f6ed7c7737a0",
    "private": "bce63f93b858d43bbbcbebe32c7f90b8a7b74d41687b2f79681d1a0c88bf62a7",
}


def _validate_trial(trial, ep, grades, code, ordinal):
    _same(
        sorted(trial),
        ["controls", "observed_grades", "public", "receipt_ids", "semantic", "study", "trace"],
    )
    _same(sorted(trial["controls"]), ["records", "study", "trace"])
    _require(len(trial["observed_grades"]) == 5 and len(trial["controls"]["records"]) == 4)
    boots = set()
    ids = []
    for mode in ("episode", "controls"):
        boot, part = _validate_stream(trial, ep, grades, code, ordinal, mode)
        boots.add(boot)
        ids.extend(part)
    _same(ids, trial["receipt_ids"])
    _same(trial["semantic"], content_id("billing-replay", [trial["study"], ep, grades]))
    _require(len(boots) == 2)
    return boots


def _validate_stream(trial, ep, grades, code, ordinal, mode):
    controls = mode == "controls"
    stream = trial["controls"] if controls else trial
    count = 4 if controls else 10
    cfg = _config(ep, code, mode)
    study = content_id("study", [cfg.wire(), []])
    _same(stream["study"], study)
    trace = stream["trace"]
    _same(sorted(trace), ["audit", "commits_ns", "events"])
    rows = trace["events"]
    tip = ledger.validate_trace(study, rows)
    _same(
        trace["audit"],
        dict(
            balances=[0, 0, 0],
            sends=0,
            handoffs=0,
            states={"LOCAL": count},
            events=2 + 4 * count,
            tip=tip,
            objects=count,
        ),
    )
    _require(len(rows) == 2 + 4 * count and rows[1][3] == "BOOT")
    boot = rows[1][4]
    ledger._boot(boot)
    _same(rows[0][1:5], [0, None, "FREEZE", study])
    _same(rows[1][1:5], [0, None, "BOOT", boot])
    if not controls:
        public = sessions.project_episode(ep, public_execution(study, boot, rows[2][2]))
        _same(trial["public"], public)
    ids = []
    for i in range(count):
        if controls:
            action, index, turn = "grade", _CHECKS[i], 0
            draw = ordinal * 5 + index
        else:
            action, index, turn = (
                ("control", None, 0)
                if i == 0
                else ("tool", None, i - 1)
                if i <= 8
                else ("grade", 3, 0)
            )
            draw = ordinal * 5
        block = [study, "main", ep["task"], content_id("policy", cfg.model), draw]
        job = content_id("job", [*block, turn, action])
        phys = content_id("physical", [job, 1])
        expected = dict(
            study=study,
            job=job,
            physical=phys,
            fence=1,
            boot=boot,
            worker="fixture",
            epoch=1,
            expires_ms=45000 + i,
            until_ms=600001 if action == "tool" else cfg.expires,
            draw=draw,
            task=ep["task"],
            turn=turn,
            action=action,
            seed=content_id("seed", [*block, cfg.seed]),
        )
        _same(rows[2 + i * 4][1:5], [i, phys, "CLAIMED", expected])
        admission = i if controls else {"at_ms": i, "parents": ids[-1:]}
        _same(rows[3 + i * 4][1:5], [i, phys, "ADMITTED", admission])
        _same(rows[4 + i * 4][1:5], [i + 1, phys, "COMPLETED", i + 1])
        if action == "grade":
            execution = _grade_execution(boot, phys)
            source = (
                _control_input(ep, index, execution)
                if controls
                else {"submission": public["submission"], "patch": public["patch"]}
            )
            result = grading.project_grade(grades[index], execution)
            _same(result["tree"], source["submission"]["final"])
            _same(trial["observed_grades"][index], result)
            raw = {**source, "grade": result}
            if controls:
                _same(stream["records"][i], raw)
        elif action == "control":
            raw = public["baseline"]
        else:
            raw = public["events"][turn]
            if i == 8:
                raw = {"event": raw, "submission": public["submission"], "patch": public["patch"]}
        artifact = Blob.of(canonical(raw).encode())
        receipt = Receipt(
            "C01",
            study,
            job,
            () if controls else tuple(ids[-1:]),
            code,
            study,
            (artifact,),
            "ACCEPT",
            "OK",
            "controller",
            1,
        )
        _same(rows[5 + i * 4][1:5], [i + 1, phys, "LOCAL", receipt.wire()])
        ids.append(receipt.id)
    _require(len(trace["commits_ns"]) == 1 + 6 * count)
    for t in trace["commits_ns"]:
        ledger._int(t)
    return boot, ids


def validate_lineage(data):
    try:
        code = content_id("producer", _inputs())
        _same(
            sorted(data),
            sorted(
                [
                    "code",
                    "episode",
                    "grades",
                    "trials",
                    "targets",
                    "test_before_edit",
                    "recovery",
                    "gate",
                ]
            ),
        )
        _same(data["code"], code)
        ep, grades = data["episode"], data["grades"]
        _same(content_id("golden", ep), GOLDEN["public"])
        _same(content_id("golden", grades), GOLDEN["private"])
        _same(ep["public_cents"], [234, 235, -235])
        _same([v["observed_cents"] for v in grades], [123, 124, -123, -124, -124])
        _same([v["preserved_cents"] for v in grades], [200] * 5)
        _same([[v["terminal"], v["workspace"]] for v in grades], [[0, 0]] * 3 + [[1, 1], [0, 1]])
        _same([v["tree"] for v in grades], [content_id("tree", f) for f in _masks(ep)])
        _require(all(run["task"] == ep["task"] for g in grades for run in g["runs"]))
        _same(
            ep["events"][0]["args"]["paths_and_ranges"],
            [{"path": p, "first": 2, "last": 2} for p in ("src/producer.py", "src/consumer.py")],
        )
        _same(data["targets"], [4, 5, 6, 7])
        _require(data["test_before_edit"] is False and data["recovery"] is True)
        _same(
            data["gate"],
            {
                "production": "BLOCKED",
                "model_draws": 0,
                "eligible_tasks": 0,
                "scope": "fixture",
                "blockers": [
                    "live-host",
                    "source-rights",
                    "independent-controls",
                    "calibration",
                    "training",
                ],
            },
        )
        _require(len(data["trials"]) == 3)
        _require(len({r for t in data["trials"] for r in t["receipt_ids"]}) == 42)
        events = [e for t in data["trials"] for e in t["public"]["events"]]
        _require(len({e["execution"] for e in events}) == 24)
        _require(len({e["proof"]["nonce"] for e in events if e["proof"]}) == 6)
        for field in ("authority", "startup"):
            ids = [
                run[field]
                for t in data["trials"]
                for g in t["observed_grades"]
                for run in g["runs"]
            ]
            _require(len(ids) == len(set(ids)) == 30)
        _require(
            len(
                set().union(
                    *(_validate_trial(t, ep, grades, code, i) for i, t in enumerate(data["trials"]))
                )
            )
            == 6
        )
        local = [
            (p, event)
            for t in data["trials"]
            for stream in (t, t["controls"])
            for _, _, p, kind, event, _ in stream["trace"]["events"]
            if kind == "LOCAL"
        ]
        _require(len(local) == len({p for p, _ in local}) == 42)
        _require(len({(r["study"], r["subject"], r["attempt"]) for _, r in local}) == 42)
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("malformed lineage") from exc


PROOF = Path("results/full-application-rl/v13/fixture/proof")
STAGES = {"T01": "C01", "T12": "C12", "T04": "C04", "T05": "C05", "T13": "I"}


def _object(key):
    return PROOF / "objects" / (require_id(key) + ".json")


def _safe(path):
    for node in [path, *path.parents]:
        if node.is_symlink() or node.is_junction():
            raise ValueError("linked proof path")


def _read(path):
    _safe(path)
    if path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("oversized proof")
    return path.read_bytes()


def _write(path, raw, *, mutable=False):
    _safe(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = path.with_name(".stage-" + uuid.uuid4().hex)
    with stage.open("xb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    if mutable:
        os.replace(stage, path)
    else:
        try:
            os.link(stage, path)
        except FileExistsError:
            _require(_read(path) == raw)
        finally:
            stage.unlink()
    _require(_read(path) == raw)


def _put(value):
    raw = canonical(value).encode()
    key = blob_id(raw)
    _write(_object(key), raw)
    return key


def pointer(name):
    _require(name in STAGES)
    record = decode_strict(_read(PROOF / (name + ".json")))
    key = require_id(record["object"])
    _same(record, {"scope": "fixture", "subject": name, "object": key})
    return key


def _inputs():
    return ledger.fixture_inputs()


def _before(name):
    _require(name in STAGES)
    return list(STAGES)[: list(STAGES).index(name)]


def _assertions(name, data):
    checks = {}

    def check(test, expected, observed):
        _same(observed, expected)
        checks[test] = {"expected": expected, "observed": observed}

    if name in GOLDEN:
        _same(content_id("golden", data), GOLDEN[name])
    if name == "T01":
        ledger.validate_fixture(data)
        check("test_unknown_after_send", [[100, 40, 50], [100, 60, 0]], data["balances"])
        check("test_fence_and_grant", [1, 12], [data["winners"], data["denied"].count("denied")])
        check("test_reserve_send_cut", 60, sum(map(len, data["crash_cuts"].values())))
        check("fixture.default_scope", "fixture", ledger.Config().scope)
    elif name == "T12":
        a, q = data["admission"], data["queue"]
        check(
            "test_resource_admission", [4, 8, False], [a["workers"], q["prepared"], q["overflow"]]
        )
        check("test_crash_cutpoints", 110, sum(map(len, data["chaos"].values())))
        check("test_capacity_evidence", ["BLOCKED", "BLOCKED"], [data["live"], data["restore"]])
        check("fixture.distinct_dispatch_ids", 8, len(set(q["dispatch"])))
        events = tuple(operations.Result(**v) for v in data["simulated_costs"])
        _same(operations.reconcile(events, tuple(str(i) for i in range(150))), data["cost"])
    elif name == "T04":
        check("test_public_transition", [234, 235, -235], data["public_cents"])
        check("test_public_proof", [False, True], [p["outcome"] for p in data["policy_proofs"]])
        check("test_fixture_boundaries", [True] * 15, list(data["assertions"].values()))
        check("test_fixture_check", [False, 0], [data["live_admitted"], data["live_reset_pairs"]])
    elif name == "T05":
        for name_, values in data.items():
            check(name_, values["expected"], values["observed"])
    else:
        validate_lineage(data)
        check(
            "test_one_complete_lineage",
            [3, 8, 14],
            [
                len(data["trials"]),
                len(data["episode"]["events"]),
                len(data["trials"][0]["receipt_ids"]),
            ],
        )
        check("fixture.model_draw_count", 0, data["gate"]["model_draws"])
    return checks


def _admission(host):
    _same(sorted(host), ["cpu", "disk", "ram"])
    width = benchmark.capacity(**host, workers=1, memory=512)
    if not width:
        raise RuntimeError("insufficient local fixture capacity")
    slots = benchmark.capacity(**host, workers=8, memory=2560, production=True)
    return {
        "detected": host,
        "fixture_workers": width,
        "projected_native_slots": slots,
        "live_admitted": False,
    }


def host_sample():
    """Real local counters before starting work. A projection never permits guests."""
    return _admission(benchmark.detect(Path.cwd()))


def validate_metrics(name, metrics, data):
    _same(
        sorted(metrics),
        [
            "begin_ns",
            "end",
            "host",
            "peak_bytes",
            "peak_samples",
            "source",
            "start",
            "stop_ns",
            "wall_ns",
        ],
    )
    _same(metrics["source"], "unattested-local-process")
    _same(metrics["host"], _admission(metrics["host"]["detected"]))
    times = [datetime.fromisoformat(metrics[k]) for k in ("start", "end")]
    _require(all(t.tzinfo == UTC for t in times) and times[0] <= times[1])
    for k in ("wall_ns", "begin_ns", "stop_ns", "peak_bytes"):
        ledger._int(metrics[k], 1)
    _same(metrics["wall_ns"], metrics["stop_ns"] - metrics["begin_ns"])
    first, last = metrics["peak_samples"]
    ledger._int(first, 4096)
    ledger._int(last, first)
    _same(metrics["peak_bytes"], last)
    if name == "T13":
        commits = [
            v
            for t in data["trials"]
            for stream in (t, t["controls"])
            for v in stream["trace"]["commits_ns"]
        ]
    elif name == "T01":
        samples = data["snapshots"] + [
            row for cases in data["crash_cuts"].values() for row in cases
        ]
        commits = [v for row in samples for v in row["commits_ns"]]
    else:
        commits = []
    _require(sum(commits) <= metrics["wall_ns"])


def _build(name, parents, env, data, metrics):
    _same(len(parents), len(_before(name)))
    _require(len(set(parents)) == len(parents))
    for p in parents:
        require_id(p)
    validate_metrics(name, metrics, data)
    # Only a report describing the actual locked runtime may be issued.
    _same(env, _inputs())
    inputs = content_id("fixture-inputs", env)
    code = content_id("producer", env)
    study = content_id("fixture-study", [inputs, "P1"])
    checks = _assertions(name, data)
    receipt = Receipt(
        STAGES[name],
        study,
        content_id("subject", name),
        tuple(parents),
        code,
        inputs,
        (Blob.of(canonical(data).encode()), Blob.of(canonical(metrics).encode())),
        "ACCEPT",
        "OK",
        "controller",
        1,
    )
    return dict(
        schema="pr13.1.proof",
        scope="fixture",
        phase="P1",
        subject=name,
        producer=code,
        environment=env,
        inputs=inputs,
        parents=parents,
        metrics=metrics,
        status="ACCEPT",
        reason="OK",
        production="BLOCKED",
        assertions=checks,
        receipt=receipt.wire(),
        receipt_id=receipt.id,
        payload=data,
    )


def verify(name, key):
    """Resolve every immutable parent under an external root. No fixture execution."""
    env = _inputs()
    expected = {}
    ended = {}

    def visit(stage, address):
        if stage in expected:
            _same(expected[stage], address)
            return None
        raw = _read(_object(address))
        _require(blob_id(raw) == address)
        obj = decode_strict(raw)
        stages = _before(stage)
        _require(type(obj) is dict and "parents" in obj)
        parents = obj["parents"]
        _require(type(parents) is list and len(stages) == len(parents))
        for prev, parent in zip(stages, parents, strict=True):
            visit(prev, parent)
        rebuilt = _build(stage, parents, env, obj["payload"], obj["metrics"])
        _same(obj, rebuilt)
        for prev in stages:
            _require(ended[prev] <= datetime.fromisoformat(obj["metrics"]["start"]))
        ended[stage] = datetime.fromisoformat(obj["metrics"]["end"])
        expected[stage] = address
        return obj

    report = visit(name, key)
    _same(_inputs(), env)
    return report


def check(name):
    """Reuse prior admitted fixture parents or build a missing prefix from scratch."""
    actions = {
        "T01": ledger.fixture_check,
        "T12": operations.fixture_check,
        "T04": sessions.fixture_check,
        "T05": grading.fixture_check,
        "T13": billing_lineage,
    }
    env = _inputs()
    parents = []
    for stage in [*_before(name), name]:
        if stage != name and (PROOF / (stage + ".json")).exists():
            old = pointer(stage)
            raw = _read(_object(old))
            _same(blob_id(raw), old)
            prior = decode_strict(raw)
            if prior["environment"] == env and prior["parents"] == parents:
                verify(stage, old)
                parents.append(old)
                continue
        host = host_sample()
        first = benchmark.peak_bytes()
        start = datetime.now(UTC)
        t = time.perf_counter_ns()
        payload = actions[stage]()
        stop = time.perf_counter_ns()
        last = benchmark.peak_bytes()
        stats = {
            "source": "unattested-local-process",
            "begin_ns": t,
            "stop_ns": stop,
            "peak_samples": [first, last],
            "host": host,
            "start": start.isoformat(),
            "end": datetime.now(UTC).isoformat(),
            "wall_ns": stop - t,
            "peak_bytes": last,
        }
        _same(_inputs(), env)
        obj = _build(stage, parents, env, payload, stats)
        key = _put(obj)
        verify(stage, key)
        ptr = {"scope": "fixture", "subject": stage, "object": key}
        _write(PROOF / (stage + ".json"), canonical(ptr).encode(), mutable=True)
        parents.append(key)
    return parents[-1]


def command(argv):
    if (
        len(argv) not in (4, 6)
        or argv[0] not in ("check", "verify")
        or argv[1] not in STAGES
        or argv[2:4] != ["--study", "fixture"]
        or len(argv) == 6
        and (argv[0] != "verify" or argv[4] != "--lock")
    ):
        return 2
    name = argv[1]
    try:
        if argv[0] == "check":
            key = check(name)
        else:
            key = pointer(name)
            if len(argv) == 6:
                _same(key, require_id(argv[5]))
            report = verify(name, key)
            _put(
                {
                    "operation": "verify",
                    "scope": "fixture",
                    "subject": name,
                    "root": key,
                    "receipt": report["receipt_id"],
                    "producer": report["producer"],
                    "production": "BLOCKED",
                }
            )
        print(
            canonical({"scope": "fixture", "subject": name, "lock": key, "production": "BLOCKED"})
        )
        return 0
    except (GradeQuarantined, TrialInterrupted) as err:
        print(str(err), file=sys.stderr)
        return 1
    except FileNotFoundError:
        print("missing fixture evidence", file=sys.stderr)
        return 2
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RuntimeError,
        OSError,
        sqlite3.Error,
    ) as exc:
        print(f"fixture proof refused ({type(exc).__name__})", file=sys.stderr)
        return 1
