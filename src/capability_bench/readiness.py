"""M7-A composition root. Offline by default. All data remains in one ignored root."""

import argparse
import asyncio
import hashlib
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from .analysis.readiness import analyze
from .design import CALIBRATION, D3_EVIDENCE, IDS, INTERFERENCE, ROOT, Recipe, compile_batch
from .evaluation import recovery
from .evaluation.adapters import Failure, Mock, Responses
from .evaluation.campaign import SMOKE_BUDGET, SMOKE_REQUESTS, Campaign, Pricing, authorization
from .evaluation.scheduler import Limits, evaluate, run_protocol
from .evaluation.transport import AuthorizedPost, access
from .randomness import canonical_json, digest

HOME = ROOT / "results" / "m7a-v1" / "private"
LIVE_STAGES = ("smoke", "screening", "followup", "planning_pilot", CALIBRATION, INTERFERENCE)
D3_NAME = "planning-calibration-d3-v1"
D4_NAME = "state-interference-d4-v1"
D4_HISTORY = "b4b71eec39e2a0b7c5cc2d818cd20cd3dde487095aed263ac09810c04650cbdf"
D4_MANIFEST = "b24dc8a44b3613211856f2b6f4f76e2651b678e45326852ed8bc48582a83adf8"
PREDECESSOR = "159e3f8b0bf53180e4e54d3b543c0019fc0843789b59bb195a4ccf850066ce3c"
SUCCESSORS = {
    CALIBRATION: (D3_NAME, recovery.PILOT, PREDECESSOR, (12, 6, 571195000, 31870, 6959, 1, 10000)),
    INTERFERENCE: (D4_NAME, CALIBRATION, D4_HISTORY, (8, 4, 430110000, 40972, 9234, 1, 10000)),
}


def stage_limits(pricing, requests=162, budget=8_000_000_000, repeats=1):
    return Limits(
        workers=1,
        concurrency=1,
        queue=1,
        requests=requests,
        budget=budget,
        rpm=pricing.rpm,
        tpm=pricing.tpm,
        repeats=repeats,
    )


def successor(batch, pricing, name, scope="owner"):
    stage = batch.recipe.stage
    if stage not in SUCCESSORS:
        raise ValueError("Unknown successor")
    expected, previous, history, bounds = SUCCESSORS[stage]
    e = estimate(batch, pricing)
    if (
        name != expected
        or (
            stage == INTERFERENCE
            and (batch.fingerprint != D4_MANIFEST or e["output_bound"] != 32768)
        )
        or (
            e["maximum_requests"],
            e["structural_units"],
            e["max_nanodollars"],
            e["input_bound"],
            e["max_tokens_per_request"],
            pricing.rpm,
            pricing.tpm,
        )
        != bounds
    ):
        raise ValueError("Calibration envelope drift")
    revision = source()
    protocol = run_protocol(
        name,
        batch.fingerprint,
        pricing.models,
        stage_limits(pricing),
        revision,
        batch,
        scope == "owner",
    )
    return recovery.Successor(
        stage,
        previous,
        history,
        batch.fingerprint,
        revision,
        digest(protocol),
        digest(pricing),
        e["maximum_requests"],
        e["max_nanodollars"],
        scope,
    )


def _stamp(path):
    stamps = []
    for suffix in ("", ".lease", "-journal", "-wal", "-shm"):
        item = Path(str(path) + suffix)
        if item.resolve() != item.absolute() or item.is_symlink():
            raise ValueError("Redirected evidence")
        if not item.exists() and suffix.startswith("-"):
            stamps.append(None)
            continue
        s = item.stat()
        if (
            not item.is_file()
            or s.st_nlink != 1
            or suffix == "-journal"
            or (suffix == "-wal" and s.st_size)
        ):
            raise ValueError("Require quiescent evidence")
        stamps.append((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns))
    return stamps


@contextmanager
def _reader_guard(path):
    """On the Windows evaluation host also exclude writable handles outside the CLI."""
    import sys

    if sys.platform != "win32":
        yield
        return
    import ctypes
    from ctypes import wintypes as w

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    open_file = kernel.CreateFileW
    open_file.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    open_file.restype = w.HANDLE
    kernel.CloseHandle.argtypes = [w.HANDLE]
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING. Deny writes and replacement.
    handle = open_file(str(path), 0x80000000, 1, None, 3, 0, None)
    if handle == w.HANDLE(-1).value:
        raise ValueError("Evidence unavailable for exclusive read")
    try:
        yield
    finally:
        kernel.CloseHandle(handle)


@contextmanager
def _snapshot(path):
    """Take the coordinator lease on its existing lock file. Never open the ledger writable."""
    before = _stamp(path)
    lease = Path(str(path) + ".lease")
    with closing(sqlite3.connect(lease.as_uri() + "?mode=rw", uri=True, timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        if _stamp(path) != before:
            raise ValueError("Evidence changed during admission")
        with (
            _reader_guard(path),
            closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db,
        ):
            if (
                db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or db.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise ValueError("Inconsistent evidence")
            yield db
        if _stamp(path) != before:
            raise ValueError("Evidence changed during inspection")


def inspect_successor(spec):
    path = HOME / "campaign.sqlite3"
    with _snapshot(path) as db:
        registered = any(r[0] == spec.stage for r in recovery.registrations(db))
        rows = recovery.validate_chain(db, spec, new=not registered)
        if spec.stage == INTERFERENCE:
            count, cost = db.execute(
                "SELECT count(*),sum(accounted) FROM calls WHERE stage!=?", (INTERFERENCE,)
            ).fetchone()
            if (count, cost) != (93, 660637500) or count + spec.max_n + 24 > 162:
                raise ValueError("Predecessor or confirmation reserve drift")
        return dict(
            registered=registered,
            prior_dispatches=len(rows),
            successor_approval=spec.approval,
            approval=spec.paid,
            protocol=spec.protocol,
            predecessor=spec.history,
            dispatchable_stage=registered,
        )


class Incomplete(ValueError):
    def __init__(self, report):
        from .evaluation.adapters import DIAGNOSTICS

        super().__init__("Stage incomplete or smoke failed. Inspect results")
        self.summary = dict(
            status="incomplete",
            physical=report["physical"],
            halted=bool(report["halt"]),
            automatic_retry_allowed=False,
            diagnostics=sorted(set(report["diagnostics"]) & DIAGNOSTICS),
            next_action="Inspect persisted results and campaign before any further request",
            **{
                k: sum(row["counts"][k] for row in report["models"].values())
                for k in ("planned", "scored", "successful", "excluded", "unexecuted")
            },
        )


def approval(batch, auth):
    parts = [batch.fingerprint, auth.binding, auth.requests, auth.budget]
    if batch.recipe.stage == "planning_pilot":
        parts.append(source())
    return digest(parts)


def pilot_ready(batch, pricing):
    """Advisory snapshot only. Launch repeats checks under the campaign lease."""
    from .evaluation import recovery

    path = HOME / "campaign.sqlite3"
    if (
        not path.exists()
        or path.resolve() != path.absolute()
        or Path(str(path) + "-journal").exists()
        or Path(str(path) + "-wal").exists()
        and Path(str(path) + "-wal").stat().st_size
    ):
        return False
    with closing(sqlite3.connect(path.resolve().as_uri() + "?immutable=1&mode=ro", uri=True)) as db:
        if db.execute("SELECT * FROM policy").fetchall() != [
            (digest(pricing), 162, 8_000_000_000, None)
        ]:
            return False
        if not recovery.has_resolution(db):
            return False
        recovery.check(db, "owner", batch.fingerprint)
        return not db.execute("SELECT 1 FROM stages WHERE name=?", (recovery.PILOT,)).fetchone()


def source():
    src = ROOT / "src" / "capability_bench"
    return digest(
        {
            p.relative_to(src).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in src.rglob("*.py")
        }
    )


def directory(name):
    if not re.fullmatch("[a-z][a-z0-9_-]{0,39}", name):
        raise ValueError("Invalid experiment name")
    path = HOME / name
    if path.resolve() != path.absolute():
        raise ValueError("Redirected local path")
    return path


def freeze(name, recipe, against=None):
    if recipe.stage == INTERFERENCE and (name != D4_NAME or against is not None):
        raise ValueError("Wrong interference experiment")
    if recipe.stage == CALIBRATION:
        evidence = ROOT / "results" / "m7d3-v1" / "proposal_private.json"
        if name != D3_NAME or hashlib.sha256(evidence.read_bytes()).hexdigest() != D3_EVIDENCE:
            raise ValueError("Wrong inventory or selection evidence")
    batch = compile_batch(recipe)
    if recipe.stage == INTERFERENCE and batch.fingerprint != D4_MANIFEST:
        raise ValueError("Wrong interference manifest")
    if recipe.stage == "confirmation":
        from .design import pattern, require_disjoint
        from .generation import candidates, load

        if not against:
            raise ValueError("Confirmation requires screening manifest")
        other = restore(against)
        if other.recipe.stage != "screening":
            raise ValueError("Expected screening comparator")
        require_disjoint(batch, [other])
        exposed = {
            pattern(t.data)
            for config in ("screen", "confirmation")
            for _, _, t in candidates(load(ROOT / f"configs/{config}.yaml"))
            if t
        }
        if exposed & {r["structure"] for r in batch.manifest["rows"]}:
            raise ValueError("Published structural overlap")
    path = directory(name)
    path.mkdir(parents=True, exist_ok=False)
    raw = canonical_json(batch.manifest)
    with closing(sqlite3.connect(path / "inventory.sqlite3")) as db, db:
        db.execute("CREATE TABLE frozen(hash TEXT PRIMARY KEY,manifest BLOB,source TEXT)")
        db.execute("INSERT INTO frozen VALUES(?,?,?)", (batch.fingerprint, raw, source()))
        db.execute("CREATE TABLE tasks(position INTEGER PRIMARY KEY,task BLOB)")
        db.executemany(
            "INSERT INTO tasks VALUES(?,?)",
            ((i, canonical_json(t)) for i, t in enumerate(batch.tasks)),
        )
    (path / "manifest.json").write_bytes(raw)
    return batch


def restore(name):
    return _restore_revision(name, source())


def _restore_revision(name, expected_source):
    path = directory(name)
    with closing(
        sqlite3.connect((path / "inventory.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        h, raw, revision = db.execute("SELECT * FROM frozen").fetchone()
        recipe = Recipe.model_validate(json.loads(raw)["recipe"])
        frozen = None
        if recipe.stage in SUCCESSORS:
            from .probes import Probe

            frozen = [
                Probe.model_validate_json(r[0])
                for r in db.execute("SELECT task FROM tasks ORDER BY position")
            ]
        batch = compile_batch(recipe, frozen)
        if (
            revision != expected_source
            or batch.fingerprint != h
            or raw != canonical_json(batch.manifest)
            or raw != (path / "manifest.json").read_bytes()
            or list(db.execute("SELECT position,task FROM tasks ORDER BY position"))
            != [(i, canonical_json(t)) for i, t in enumerate(batch.tasks)]
        ):
            raise ValueError("Frozen evidence mismatch. Use a new version")
        return batch


def estimate(batch, pricing):
    models = pricing.models
    if tuple(m.name for m in models) != IDS:
        raise ValueError("Model mismatch")
    jobs = list(batch.jobs(models, {"plan": batch.manifest}))
    if len({digest(d) for _, _, d in jobs}) != batch.manifest["jobs"]:
        raise ValueError("Workload mismatch")
    requests = bound = inputs = 0
    by_model = {}
    for _, m, d in jobs:
        turns = d["features"]["action_cap"] if batch.manifest["mode"] == "interactive" else 1
        size = 64000 if turns > 1 else d["prompt_bytes"] + 1024
        if size > 64000:
            raise ValueError("Oversize prompt")
        requests += turns
        inputs += size * turns
        bound = max(bound, size + m.output)
        row = by_model.setdefault(m.name, dict(inputs=0, outputs=0))
        row["inputs"] += size * turns
        row["outputs"] += m.output * turns
    try:
        pricing.validate_live()
    except ValueError:
        cost = None
    else:
        cost = sum(
            by_model[m.name]["inputs"] * m.input_price
            + by_model[m.name]["outputs"] * m.output_price
            for m in models
        )
    return dict(
        hash=batch.fingerprint,
        stage=batch.recipe.stage,
        jobs=len(jobs),
        maximum_requests=requests,
        max_tokens_per_request=bound,
        input_bound=inputs,
        output_bound=4096 * requests,
        by_model=by_model,
        max_nanodollars=cost,
        structural_units=len({d["lineage"] for _, _, d in jobs}),
    )


class Empty(Mock):
    """Deterministic empty output for a planned model slot, never provider evidence."""

    async def generate(self, prompt, model):
        from .evaluation.adapters import Reply

        return Reply(text="", model=model.name, inputs=0, outputs=0)


async def simulate(name, pricing, client=None):
    batch = restore(name)
    return await evaluate(
        None,
        directory(name) / "simulation.sqlite3",
        pricing.models,
        Limits(
            mode=batch.manifest["mode"],
            repeats=batch.manifest["repeats"],
            budget=8000000000,
            requests=estimate(batch, pricing)["maximum_requests"],
        ),
        batch=batch,
        client=client or Empty(),
        experiment=name,
        source=source(),
    )


def approve(args, expected):
    if args.approve != expected or not args.execute:
        raise ValueError("Explicit --execute and matching --approve digest required")


def check_stage(summary, smoke):
    for m in summary["models"].values():
        c = m["counts"]
        if c["scored"] != c["planned"] or (smoke and c["successful"] != c["planned"]):
            return False
    return not summary["halt"]


async def launch(args, pricing):
    batch = restore(args.name)
    stage = batch.recipe.stage
    if stage not in LIVE_STAGES or (args.operation != "resume" and stage != args.operation):
        raise ValueError("Stage unavailable")
    auth = authorization(pricing)
    spec = successor(batch, pricing, args.name) if stage in SUCCESSORS else None
    approve(args, spec.paid if spec else approval(batch, auth))
    if stage == INTERFERENCE and (auth.requests != 162 or auth.budget != 8_000_000_000):
        raise ValueError("Unexpected campaign ceilings")
    if spec and not inspect_successor(spec)["registered"]:
        raise ValueError("Separate registration required")
    path = directory(args.name) / "live.sqlite3"
    if path.exists() != (args.operation == "resume"):
        raise ValueError("Use resume only for an existing run")
    envelope = estimate(batch, pricing)
    if stage == "planning_pilot":
        if args.operation != "resume" and not pilot_ready(batch, pricing):
            raise ValueError("Campaign resolution required")
        if (
            args.name != "planning-pilot-d2-v1"
            or envelope["maximum_requests"] != 12
            or envelope["structural_units"] != 6
            or envelope["max_nanodollars"] != 556380000
            or envelope["input_bound"] != 25944
            or pricing.rpm != 1
            or pricing.tpm != 10000
        ):
            raise ValueError("Unexpected pilot protocol")
    if stage == "followup" and (
        envelope["maximum_requests"] != 32
        or envelope["structural_units"] != 4
        or envelope["max_tokens_per_request"] > 10000
    ):
        raise ValueError("Unexpected H3 workload")
    if stage == "smoke" and (
        envelope["maximum_requests"] > SMOKE_REQUESTS or envelope["max_nanodollars"] > SMOKE_BUDGET
    ):
        raise ValueError("Smoke envelope exceeds stage limit")
    with closing(Campaign(HOME / "campaign.sqlite3", auth)) as shared:
        if spec:
            shared.authorize_successor(spec, args.approve)
            protocol = run_protocol(
                args.name,
                batch.fingerprint,
                pricing.models,
                stage_limits(pricing),
                spec.source,
                batch,
                True,
            )
            shared.start(
                stage,
                spec.protocol,
                manifest=batch.fingerprint,
                protocol=protocol,
                planned=list(batch.jobs(pricing.models, protocol)),
            )
            settled = shared.check_prefix()
            if not path.exists() and settled:
                raise ValueError("Missing experiment ledger")
        shared.check_prior(stage, batch.fingerprint)
        n, used, halt = shared.state()
        if halt or envelope["max_tokens_per_request"] > pricing.tpm:
            raise ValueError("Campaign stopped or quota insufficient")
        if not (HOME / "access.json").exists() or json.loads(
            (HOME / "access.json").read_bytes()
        ) != {"binding": auth.binding, "models": list(IDS)}:
            raise ValueError("Verify model access first")
        if path.exists():
            previous = analyze(path)
            if previous["halt"] or previous["manifest"] != batch.fingerprint:
                raise ValueError("Unsafe restart")
            if any(
                row["counts"]["excluded"]
                or (stage == "smoke" and row["counts"]["scored"] != row["counts"]["successful"])
                for row in previous["models"].values()
            ):
                raise ValueError("Prior outcomes require review")
            if spec:
                with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                    attempts = {
                        canonical_json([job, turn, index]).decode(): cost
                        for job, turn, index, cost in db.execute(
                            "SELECT job,turn,physical,cost FROM attempts WHERE status='ok'"
                        )
                    }
                    calls = {r[0]: r[4] for r in recovery.validate_chain(shared.db, spec)}
                    if (
                        attempts != calls
                        or sum(calls.values()) != previous["accounted_nanodollars"]
                        or digest(json.loads(db.execute("SELECT protocol FROM run").fetchone()[0]))
                        != spec.protocol
                    ):
                        raise ValueError("Attempt identity or cost drift")
            if spec and (
                previous["physical"] != settled
                or sum(m["counts"]["scored"] for m in previous["models"].values()) != settled
            ):
                raise ValueError("Inconsistent experiment and campaign")
            n -= previous["physical"]
            used -= previous["accounted_nanodollars"]
        if n + envelope["maximum_requests"] > auth.requests or (
            used + envelope["max_nanodollars"] > auth.budget
        ):
            raise ValueError("Full planned workload cannot fit")
        limits = stage_limits(pricing, auth.requests, auth.budget, batch.manifest["repeats"])
        # Receipt records earlier approval. Recheck both IDs in this launch process.
        await access()
        stats = await evaluate(
            None,
            path,
            pricing.models,
            limits,
            client=Responses(AuthorizedPost(shared, pricing)),
            batch=batch,
            campaign=shared,
            experiment=args.name,
            source=source(),
        )
        report = analyze(path)
        if not check_stage(report, stage == "smoke"):
            raise Incomplete(report)
        shared.complete()
        return {"campaign": shared.state(), "stats": stats}


RECOVERY_ROOT = ROOT / "results" / "m7d3-recovery-v1"
ORIGINAL_SOURCE = "fe94a34b0a492470a2c2bf79d6a3eef8f129d33e98eef57c28e1cab690d6d6cc"
ORIGINAL_PROTOCOL = "531027ce2b86e72ed3bd44132036c09806b3cf994974746d313ee8a9b8175d96"
RECOVERY_FILES = {
    "readiness.py",
    "evaluation/recovery.py",
    "evaluation/campaign.py",
    "evaluation/ledger.py",
    "evaluation/scheduler.py",
    "analysis/readiness.py",
}


def _jobs(batch, pricing, protocol, spec):
    from .evaluation.adapters import request_body

    jobs = []
    for task, model, desc in batch.jobs(pricing.models, protocol):
        raw = task.prompt_bytes()
        size = len(raw) + 1024
        jobs.append(
            (
                digest(desc),
                canonical_json(desc).decode(),
                hashlib.sha256(request_body(raw.decode(), model)).hexdigest(),
                model.name,
                size + model.output,
                model.reserve(size),
            )
        )
    if len(set(j[0] for j in jobs)) != spec.max_n or sum(j[-1] for j in jobs) != spec.cap:
        raise ValueError("Unexpected workload")
    return tuple(jobs)


def interference_incident(pricing):
    """Review only. Derive the anchor at the first uncertain job, then verify the whole prefix."""
    batch = restore(D4_NAME)
    spec = successor(batch, pricing, D4_NAME)
    protocol = run_protocol(
        D4_NAME, batch.fingerprint, pricing.models, stage_limits(pricing), spec.source, batch, True
    )
    jobs = _jobs(batch, pricing, protocol, spec)
    path = directory(D4_NAME) / "live.sqlite3"
    with _snapshot(HOME / "campaign.sqlite3") as db, _snapshot(path) as exp:
        calls = db.execute(
            "SELECT status FROM calls WHERE stage=? ORDER BY rowid", (spec.stage,)
        ).fetchall()
        n = calls.index(("uncertain",)) + 1
        records = list(
            zip(
                *(
                    exp.execute(f"SELECT * FROM {t} ORDER BY rowid LIMIT ?", (n,)).fetchall()
                    for t in ("jobs", "attempts", "results")
                ),
                strict=True,
            )
        )
        run = exp.execute("SELECT * FROM run").fetchone()
        if not run or len(records) != n:
            raise ValueError("Missing incident evidence")
        plan = recovery.Continuation(
            spec,
            spec.source,
            "owner",
            jobs,
            n,
            recovery.hist(db, spec.stage, n),
            recovery.experiment_digest(run, records, n),
        )
        event, pending, count, excluded = plan.inspect(db, exp, path)
        return dict(
            stage=spec.stage,
            pending=pending,
            recorded_attempts=count,
            excluded=excluded,
            job=event.job,
            retained=event.retained,
            remaining=[j[0] for j in jobs[count:]],
            remaining_cap=event.remaining_cap,
            original_history=plan.original_history,
            original_experiment=plan.original_experiment,
            review_only=True,
            automatic_retry_allowed=False,
        )


def continuation_plan(name, pricing, scope="owner"):
    """Reproduce the exact frozen experiment without relabeling the execution software."""
    from dataclasses import replace

    if name != D3_NAME:
        raise ValueError("Unreviewed experiment")

    def files(base):
        return {
            p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in base.rglob("*.py")
        }

    old = files(RECOVERY_ROOT / "before" / "src" / "capability_bench")
    current = files(ROOT / "src" / "capability_bench")
    # ADR-024 pins this exact additive compiler revision. Never exempt design.py.
    scientific = old.copy()
    if (old.get("design.py"), current.get("design.py")) == (
        "efd61c9a5d9524d4403596a3309ace773aa85f3bfaa6e4bb3b60e15eb017dfe6",
        "35c1bc41a6b8a19c0208e32309f2259f1da4d50c3f43ba5aec6bf5569111c437",
    ):
        scientific["design.py"] = current["design.py"]
    if (
        digest(old) != ORIGINAL_SOURCE
        or old.keys() != current.keys()
        or any(scientific[k] != current[k] for k in old.keys() - RECOVERY_FILES)
    ):
        raise ValueError("Frozen implementation or scientific code drift")
    batch = _restore_revision(name, ORIGINAL_SOURCE)
    protocol = run_protocol(
        name, batch.fingerprint, pricing.models, stage_limits(pricing), ORIGINAL_SOURCE, batch, True
    )
    if digest(protocol) != ORIGINAL_PROTOCOL:
        raise ValueError("Unreviewed protocol")
    spec = replace(
        successor(batch, pricing, name), source=ORIGINAL_SOURCE, protocol=ORIGINAL_PROTOCOL
    )
    jobs = _jobs(batch, pricing, protocol, spec)
    plan = recovery.Continuation(
        spec,
        digest(current),
        scope,
        tuple(jobs),
        4,
        "9e1e78b63388837c4e5a3f7749fbb12207216bdf3255694231d8ad855e252840",
        "7f7f6f4a5debf8925b0de5aaf387acda20d180c07e17bdf2a622ae97cdc2dc48",
    )
    return batch, plan


def review_incident(campaign, path, plan):
    """Advisory immutable snapshot. Writers repeat validation with both leases."""

    def snapshot(p):
        if (
            p.resolve() != p.absolute()
            or p.stat().st_nlink != 1
            or Path(str(p) + "-journal").exists()
            or any(f.stat().st_size for f in p.parent.glob(p.name + "-wal"))
        ):
            raise ValueError("Require quiescent local evidence")
        return sqlite3.connect(p.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)

    with closing(snapshot(campaign)) as db, closing(snapshot(path)) as exp:
        event, pending, n, excluded = plan.inspect(db, exp, path)
        count, exposure, halt = db.execute(
            "SELECT count(*),sum(accounted),(SELECT halt FROM policy) FROM calls"
        ).fetchone()
        tail = plan.jobs[n:]
        return dict(
            pending=pending,
            stage=plan.spec.stage,
            scope=plan.scope,
            physical=count,
            exposure=exposure,
            halt=halt,
            recorded_attempts=n,
            uncertain=excluded,
            source=plan.revision,
            original_source=plan.spec.source,
            protocol=plan.spec.protocol,
            manifest=plan.spec.manifest,
            job=event.job,
            retained=event.retained,
            recovery_approval=event.approval,
            continuation_approval=event.paid,
            remaining_count=len(tail),
            remaining_cap=sum(j[-1] for j in tail),
            remaining=[
                dict(
                    job=j[0],
                    model=j[3],
                    cell=json.loads(j[1])["cell"],
                    body_sha256=j[2],
                    reserved=j[-1],
                )
                for j in tail
            ],
        )


async def continue_stage(campaign, path, batch, plan, pricing, approval, *, mock=None, window=None):
    from .evaluation.campaign import Authorization

    if plan.scope not in ("simulation", "owner") or source() != plan.revision:
        raise ValueError("Continuation code changed")
    if plan.scope == "simulation":
        if mock is None or campaign.name != "campaign.copy.sqlite3":
            raise ValueError("Simulation requires a copy and fixture")
        auth = Authorization(162, 8_000_000_000, digest(pricing))
    else:
        if (
            mock is not None
            or window is not None
            or campaign != HOME / "campaign.sqlite3"
            or path != directory(D3_NAME) / "live.sqlite3"
            or plan.scope != "owner"
        ):
            raise ValueError("Invalid owner scope")
        auth = authorization(pricing)
        if json.loads((HOME / "access.json").read_bytes()) != {
            "binding": auth.binding,
            "models": list(IDS),
        }:
            raise ValueError("Check access receipt")
    with closing(Campaign(campaign, auth)) as shared:
        shared.authorize_continuation(plan, path, approval)
        if shared.resumed_at < plan.spec.max_n and plan.scope == "owner":
            await access()
        stats = await evaluate(
            None,
            path,
            pricing.models,
            stage_limits(pricing),
            client=mock if mock is not None else Responses(AuthorizedPost(shared, pricing)),
            batch=batch,
            campaign=shared,
            experiment=D3_NAME,
            source=source(),
            window=window,
        )
        report = analyze(path, acknowledged=shared.excluded)
        scored = sum(m["counts"]["scored"] for m in report["models"].values())
        if (
            report["halt"]
            or shared.state()[2]
            or report["unresolved"]
            or scored + len(shared.excluded) != plan.spec.max_n
        ):
            raise Incomplete(report)
        shared.complete()
        return dict(
            campaign=shared.state(),
            stats=stats,
            scope=plan.scope,
            scored=scored,
            excluded=shared.excluded,
            finished_with_exclusions=True,
        )


def recovery_command(args, pricing):
    from uuid import uuid4

    if args.name == D4_NAME:
        if args.operation != "recovery-review" or args.execute:
            raise ValueError("A D.4 incident requires separate owner review")
        return interference_incident(pricing)
    batch, plan = continuation_plan(args.name, pricing)
    campaign = HOME / "campaign.sqlite3"
    path = directory(args.name) / "live.sqlite3"
    report = review_incident(campaign, path, plan)
    if args.operation == "recovery-review":
        return report
    if args.operation == "resolve-uncertainty":
        approve(args, report["recovery_approval"])
        backup = RECOVERY_ROOT / "evidence" / ("owner-backup-" + uuid4().hex)
        recovery.acknowledge(campaign, path, plan, args.approve, backup)
        return review_incident(campaign, path, plan) | dict(backup=str(backup))
    approve(args, report["continuation_approval"])
    if report["pending"]:
        raise ValueError("Unresolved incident")
    return asyncio.run(continue_stage(campaign, path, batch, plan, pricing, args.approve))


def dispatch(args):
    operation = args.operation
    path = directory(args.name)
    if operation == "analyze":
        if args.live_results and args.name == D3_NAME:
            with closing(recovery.readonly(HOME / "campaign.sqlite3")) as db:
                rows = recovery.acknowledgments(db, CALIBRATION)
                sealed = db.execute(
                    "SELECT done FROM stages WHERE name=?", (CALIBRATION,)
                ).fetchone() == (2,)
            return analyze(path / "live.sqlite3", acknowledged=[r[2] for r in rows], sealed=sealed)
        return analyze(path / ("live.sqlite3" if args.live_results else "simulation.sqlite3"))
    pricing = Pricing.model_validate_json(args.pricing.read_bytes())
    if operation in ("recovery-review", "resolve-uncertainty", "continue-remaining"):
        return recovery_command(args, pricing)
    if operation == "freeze":
        return estimate(
            freeze(
                args.name,
                Recipe(master=args.master, design=args.design, stage=args.stage),
                args.against,
            ),
            pricing,
        )
    if operation == "register":
        spec = successor(restore(args.name), pricing, args.name)
        approve(args, spec.approval)
        if inspect_successor(spec)["registered"]:
            raise ValueError("Already registered")
        recovery.register(HOME / "campaign.sqlite3", spec, args.approve)
        return inspect_successor(spec)
    if operation == "simulate":
        return asyncio.run(simulate(args.name, pricing))
    if operation in ("readiness", "dry-run"):
        batch = restore(args.name)
        result = estimate(batch, pricing)
        result.update(
            pricing_verified=result["max_nanodollars"] is not None,
            quota_fits=result["max_tokens_per_request"] <= pricing.tpm,
            within_request_ceiling=result["maximum_requests"] <= 162,
            dispatchable_stage=batch.recipe.stage in LIVE_STAGES,
            campaign_initialized=(HOME / "campaign.sqlite3").is_file(),
            access_recorded=(HOME / "access.json").is_file(),
            source=source(),
        )
        if batch.recipe.stage in SUCCESSORS:
            result.update(
                inspect_successor(successor(batch, pricing, args.name)),
                authorization=False,
                authorization_checked=False,
            )
            return result
        if batch.recipe.stage == "planning_pilot":
            result["resolved_for_new_pilot"] = pilot_ready(batch, pricing)
            result["dispatchable_stage"] = result["resolved_for_new_pilot"]
        try:
            auth = authorization(pricing)
        except ValueError:
            result["authorization"] = False
        else:
            result.update(
                authorization=True,
                request_ceiling=auth.requests,
                budget_nanodollars=auth.budget,
                policy=auth.binding,
                approval=approval(batch, auth),
            )
        return result
    if operation in ("init", "access"):
        auth = authorization(pricing)
        approve(args, auth.binding)
        if operation == "init":
            with closing(Campaign(HOME / "campaign.sqlite3", auth, create=True)) as shared:
                return {"campaign": shared.state()}
        if (HOME / "access.json").exists():
            raise ValueError("Existing access record")
        asyncio.run(access())
        receipt = {"binding": auth.binding, "models": list(IDS)}
        with (HOME / "access.json").open("x", encoding="utf8") as f:
            json.dump(receipt, f)
        return receipt
    return asyncio.run(launch(args, pricing))


def main(argv):
    parser = argparse.ArgumentParser(prog="capability_bench.cli m7a")
    parser.add_argument(
        "operation",
        choices=(
            "freeze",
            "readiness",
            "dry-run",
            "simulate",
            "analyze",
            "init",
            "access",
            "smoke",
            "screening",
            "followup",
            "planning_pilot",
            CALIBRATION,
            INTERFERENCE,
            "register",
            "recovery-review",
            "resolve-uncertainty",
            "continue-remaining",
            "resume",
        ),
    )
    parser.add_argument("name")
    parser.add_argument("--pricing", type=Path, default=ROOT / "configs/m7a.json")
    parser.add_argument("--master", type=int)
    parser.add_argument("--stage", default="development")
    parser.add_argument("--design", default="screen")
    parser.add_argument("--against")
    parser.add_argument("--approve")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--live-results", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = dispatch(args)
    except Incomplete as exc:
        parser.exit(2, json.dumps(exc.summary, sort_keys=True) + "\n")
    except Failure as exc:
        parser.exit(
            2, json.dumps({"diagnostic": exc.diagnostic, "automatic_retry_allowed": False}) + "\n"
        )
    except (ValueError, OSError, sqlite3.Error, TimeoutError, ExceptionGroup) as exc:
        # Never print untrusted values from exception messages.
        parser.exit(
            2, f"Rejected {args.operation} ({type(exc).__name__}). Check gates and files.\n"
        )
    print(json.dumps(result, sort_keys=True))
