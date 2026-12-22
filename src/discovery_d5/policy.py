"""ADR-025. Append-only authorization of a capped full inventory on the original ledger."""

import hashlib
import sqlite3
from contextlib import closing
from dataclasses import astuple
from pathlib import Path

from pydantic import Field

from capability_bench import readiness as r
from capability_bench.evaluation.campaign import Authorization, Campaign
from capability_bench.evaluation.recovery import Successor
from capability_bench.evaluation.result_store import now
from capability_bench.evaluation.scheduler import Limits, run_protocol
from capability_bench.randomness import digest

from .tasks import LAB, NAME, ROOT, STAGE, restore

HISTORY = "8d43a2eb8909acfb8224f105fb4c2f87d2c63c6626af4ff34e3ed4202f45a55c"
POLICY = "1226164f291b3aff442a3c37061d0975f41a42424bf53bf39104f94f9fa7da59"
MANIFEST = "4e323572cf68b63a8f43b487a72efc27f7761d950f4cd8a4953d87a88145c727"
OLD = r.INTERFERENCE
BASE = 660637500
BUDGET = 50_000_000_000
N = 1262
CORE = 718
CONFIRM = 24
MAX_UNIT = 55_720_000
TOTAL = 93 + N + 24 + CONFIRM
STAGE_CAP = BUDGET - BASE - CONFIRM * MAX_UNIT
WORST = 61_607_380_000
TABLES = (
    "policy",
    "resolutions",
    "stages",
    "calls",
    "stage_authorizations",
    "uncertainty_resolutions",
)


class DiscoveryLimits(Limits):
    budget: int = Field(ge=1, le=STAGE_CAP)


def stage_limits():
    return DiscoveryLimits(
        workers=1, concurrency=1, queue=1, rpm=1, tpm=10000, requests=N, budget=STAGE_CAP
    )


def authorization_v2(pricing):
    if digest(pricing) != POLICY:
        raise ValueError("D5 pricing changed")
    return Authorization(TOTAL, BUDGET, POLICY)


def source(root=ROOT):
    return digest(
        {
            p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for name in ["capability_bench", "discovery_d5"]
            for p in sorted((root / "src" / name).rglob("*.py"))
        }
    )


def prepare():
    b = restore(LAB / "inventory")
    pricing = r.Pricing.model_validate_json((r.HOME / "pricing-b2.json").read_bytes())
    authorization_v2(pricing)
    estimate = r.estimate(b, pricing)
    if (
        b.fingerprint != MANIFEST
        or estimate["maximum_requests"] != N
        or estimate["max_nanodollars"] != WORST
        or estimate["max_tokens_per_request"] > pricing.tpm
    ):
        raise ValueError("Unapproved workload")
    rev = source()
    protocol = run_protocol(NAME, MANIFEST, pricing.models, stage_limits(), rev, b, True)
    spec = Successor(
        STAGE, OLD, HISTORY, MANIFEST, rev, digest(protocol), POLICY, N, WORST, "owner"
    )
    return b, pricing, protocol, spec


def epoch(spec):
    return (
        2,
        STAGE,
        OLD,
        "supersede_unstarted",
        HISTORY,
        TOTAL,
        BUDGET,
        STAGE_CAP,
        CONFIRM,
        MAX_UNIT,
        CORE,
        spec.approval,
    )


def approvals(spec):
    registration = digest(["ADR-025-policy-register", epoch(spec)])
    return registration, digest(["ADR-025-launch", registration, spec.paid])


def prefix(db):
    records = []
    for name in TABLES:
        col = {"calls": "stage", "stages": "name", "stage_authorizations": "stage"}.get(name)
        where = " WHERE " + col + "!=?" if col else ""
        records.append(
            db.execute(
                "SELECT * FROM " + name + where + " ORDER BY rowid", (STAGE,) if col else ()
            ).fetchall()
        )
    if digest(records) != HISTORY:
        raise ValueError("Changed D4 history or halt")


def validate(db, spec, complete=False):
    prefix(db)
    if (
        spec.stage != STAGE
        or spec.history != HISTORY
        or spec.policy != POLICY
        or spec.max_n != N
        or spec.cap != WORST
        or spec.manifest != MANIFEST
    ):
        raise ValueError("Unexpected proposal")
    exists = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='policy_epochs'"
    ).fetchone()
    calls = db.execute("SELECT * FROM calls WHERE stage=? ORDER BY rowid", (STAGE,)).fetchall()
    stages = db.execute("SELECT * FROM stages WHERE name=?", (STAGE,)).fetchall()
    regs = db.execute("SELECT * FROM stage_authorizations WHERE stage=?", (STAGE,)).fetchall()
    if not exists:
        if calls or stages or regs:
            raise ValueError("Partial registration")
        return None
    if db.execute("SELECT * FROM policy_epochs").fetchall() != [(*epoch(spec), approvals(spec)[0])]:
        raise ValueError("Changed policy")
    if (
        len(regs) != 1
        or regs[0][:-1] != (*astuple(spec), spec.approval)
        or stages != [(STAGE, spec.protocol, int(complete))]
    ):
        raise ValueError("Invalid registration or completed stage")
    if (
        len(calls) > N
        or sum(c[4] for c in calls) > STAGE_CAP
        or any(c[2] != "ok" or c[4] != c[8] or not 0 <= c[4] <= c[3] or c[7] is None for c in calls)
    ):
        raise ValueError("Unresolved request or policy violation")
    return calls


def inspect(path, spec):
    with r._snapshot(path) as db:
        closed = db.execute("SELECT done FROM stages WHERE name=?", (STAGE,)).fetchone() == (1,)
        calls = validate(db, spec, closed)
        if closed and len(calls) != N:
            raise ValueError("Incomplete closure")
        return dict(
            registered=calls is not None,
            completed=closed,
            attempted=len(calls or []),
            exposure=BASE + sum(c[4] for c in calls or []),
        )


def register(path, spec, approval, backup):
    if (
        approval != approvals(spec)[0]
        or spec != prepare()[-1]
        or path.resolve() != path
        or path.name != "campaign.sqlite3"
    ):
        raise ValueError("Policy approval mismatch")
    if (path.parent / r.D4_NAME / "live.sqlite3").exists() or (path.parent / NAME).exists():
        raise ValueError("Existing experiment")
    if inspect(path, spec)["registered"]:
        raise ValueError("Already registered")
    with closing(
        sqlite3.connect(Path(str(path) + ".lease").as_uri() + "?mode=rw", uri=True, timeout=0)
    ) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        before = r._stamp(path)
        with (
            r._reader_guard(path),
            closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db,
        ):
            if validate(db, spec) is not None:
                raise ValueError("Changed during registration")
            backup.touch(exist_ok=False)
            with closing(sqlite3.connect(backup)) as dst:
                db.backup(dst)
                if (
                    dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                    or validate(dst, spec) is not None
                ):
                    raise ValueError("Invalid policy backup")
        if before != r._stamp(path):
            raise ValueError("Evidence changed")
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=0)) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            if validate(db, spec) is not None or db.execute(
                "PRAGMA integrity_check"
            ).fetchall() != [("ok",)]:
                raise ValueError("Historical mismatch")
            db.execute("""CREATE TABLE policy_epochs(
                version INTEGER PRIMARY KEY, stage TEXT UNIQUE, supersedes TEXT, decision TEXT,
                history TEXT, requests INTEGER, budget INTEGER, dispatch_cap INTEGER,
                confirmation_calls INTEGER, max_unit INTEGER, core_calls INTEGER,
                stage_digest TEXT, approval TEXT)""")
            db.execute(
                "INSERT INTO policy_epochs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (*epoch(spec), approval),
            )
            for action in ("INSERT", "DELETE", "UPDATE"):
                db.execute(f"""CREATE TRIGGER seal_epoch_{action} BEFORE {action} ON policy_epochs
                               BEGIN SELECT RAISE(ABORT,'Sealed policy'); END""")
            db.execute(
                "INSERT INTO stage_authorizations VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (*astuple(spec), spec.approval, now()),
            )
            db.execute("INSERT INTO stages VALUES(?,?,0)", (STAGE, spec.protocol))
            if validate(db, spec) != []:
                raise ValueError("Dirty activation")
    return inspect(path, spec)


class DiscoveryCampaign(Campaign):
    """Use Campaign.reserve, .consume, .settle and .complete unchanged except group checks."""

    discovery_v2 = True

    def __init__(self, path, auth, spec, paid):
        if (
            paid != approvals(spec)[1]
            or spec != prepare()[-1]
            or path.name != "campaign.sqlite3"
            or path.resolve() != path
        ):
            raise ValueError("Invalid paid authorization")
        self.spec = spec
        self.budget_stop = False
        super().__init__(path, auth)
        self.successor = spec

    def _validate_limits(self, auth, create):
        if create or auth != Authorization(TOTAL, BUDGET, POLICY):
            raise ValueError("D5 auth limits")

    def _validate_policy(self, db, auth):
        if validate(db, self.spec) is None:
            raise ValueError("Registration required")

    def checked_calls(self):
        if self.successor != self.spec:
            raise ValueError("Invalid binding")
        rows = validate(self.db, self.spec)
        if rows is None:
            raise ValueError("Missing authorization")
        return rows

    def can_schedule(self, index):
        with self.mutex:
            count, used, halt = self.state()
            if index < count - 93:
                return True  # existing evidence, skip via Ledger.reserve
            return not halt and index == count - 93 and self._group_fits(index, used)

    def _group_fits(self, index, used):
        # Check remaining members of this paired group inside the reservation transaction.
        end = CORE if index < CORE else CORE + 4 * ((index - CORE) // 4 + 1)
        group = list(self.allowed.values())[index:end]
        fits = (
            bool(group)
            and end <= N
            and used + sum(cost for _, cost, _ in group) <= BUDGET - CONFIRM * MAX_UNIT
        )
        if not fits:
            self.budget_stop = True
        return fits
