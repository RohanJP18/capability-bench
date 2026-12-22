"""ADR-021 to ADR-023. Explicit decisions only, no implicit migrations."""

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import astuple, dataclass
from pathlib import Path

from ..randomness import digest
from .result_store import encode, now

PILOT = "planning_pilot"
DECISION = "accept_maximum_liability_close_incomplete"
RETAINED = 53_760_000


def evidence(db, successors=()):
    """Canonical history excludes later pilot rows and the mutable halt flag."""
    policy = db.execute("SELECT binding,max_n,cap FROM policy").fetchall()
    later = {PILOT, *successors}
    stages = [r for r in db.execute("SELECT * FROM stages ORDER BY name") if r[0] not in later]
    calls = [r for r in db.execute("SELECT * FROM calls ORDER BY id") if r[1] not in later]
    bad = [row for row in calls if row[2] != "ok"]
    if (
        len(policy) != 1
        or policy[0][1:] != (162, 8_000_000_000)
        or [(s, d) for s, _, d in stages] != [("followup", 0), ("screening", 1), ("smoke", 1)]
        or [sum(r[1] == stage for r in calls) for stage, _, _ in stages] != [31, 36, 2]
        or len(calls) != 69
        or sum(r[4] for r in calls) != 385_000_000
        or len(bad) != 1
        or bad[0][1:5] != ("followup", "uncertain", RETAINED, RETAINED)
        or bad[0][-1] is not None
        or json.loads(bad[0][0])[1:] != [0, 0]
    ):
        raise ValueError("Unexpected D.1 history")
    return bad[0][0], stages[0][1], digest([policy, stages, calls])


def decision(db, pilot, scope="simulation", successors=()):
    """Bind a recorded operator decision to one inventory, scope and snapshot."""
    return digest([scope, DECISION, *evidence(db, successors), RETAINED, pilot])


def has_resolution(db):
    return bool(
        db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='resolutions'"
        ).fetchone()
    )


def check(db, scope, manifest=None, successors=()):
    if not has_resolution(db):
        raise ValueError("D.1 resolution required")
    rows = db.execute("""SELECT call_id,stage_hash,history,retained,decision,scope,pilot,approval
                       FROM resolutions""").fetchall()
    if len(rows) != 1:
        raise ValueError("Missing or ambiguous resolution")
    pilot = rows[0][-2]
    if (manifest is not None and pilot != manifest) or rows[0] != (
        *evidence(db, successors),
        RETAINED,
        DECISION,
        scope,
        pilot,
        decision(db, pilot, scope, successors),
    ):
        raise ValueError("Resolution mismatch")
    return json.loads(rows[0][0])[0]


def rehearse(path, pilot, approval):
    """Only explicitly named disposable databases. No owner/live writer in this release."""
    if (
        path.name != "campaign.copy.sqlite3"
        or path.resolve() != path.absolute()
        or path.stat().st_nlink != 1
        or len(pilot) != 64
    ):
        raise ValueError("Disposable copy required")
    with closing(sqlite3.connect(str(path) + ".lease", timeout=0)) as lease:
        lease.execute("BEGIN EXCLUSIVE")
        with (
            closing(
                sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=0)
            ) as db,
            db,
        ):
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            if (
                has_resolution(db)
                or db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or db.execute("SELECT halt FROM policy").fetchall() != [("uncertain",)]
                or db.execute("SELECT count(*) FROM stages").fetchone() != (3,)
                or db.execute("SELECT count(*) FROM calls").fetchone() != (69,)
                or decision(db, pilot) != approval
            ):
                raise ValueError("Stale or unauthorized recovery")
            original = evidence(db)
            db.execute("""CREATE TABLE resolutions(
                call_id TEXT PRIMARY KEY,stage_hash TEXT,history TEXT,retained INTEGER,
                decision TEXT,scope TEXT,pilot TEXT,approval TEXT,created TEXT)""")
            db.execute(
                "INSERT INTO resolutions VALUES(?,?,?,?,?,?,?,?,?)",
                (*original, RETAINED, DECISION, "simulation", pilot, approval, now()),
            )
            for op in ("UPDATE", "DELETE"):
                db.execute(f"""CREATE TRIGGER prevent_resolution_{op} BEFORE {op} ON resolutions
                               BEGIN SELECT RAISE(ABORT,'Immutable resolution'); END""")
            if db.execute("UPDATE policy SET halt=NULL WHERE halt='uncertain'").rowcount != 1:
                raise ValueError("Unexpected halt")
            check(db, "simulation", pilot)
            if evidence(db) != original:
                raise ValueError("History changed")


@dataclass(frozen=True)
class Successor:
    stage: str
    predecessor: str
    history: str
    manifest: str
    source: str
    protocol: str
    policy: str
    max_n: int
    cap: int
    scope: str

    @property
    def approval(self):
        return digest(["ADR-022-v1", *astuple(self)])

    @property
    def paid(self):
        return digest(["execute-v1", self.approval])


def registrations(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='stage_authorizations'"
    ).fetchone():
        return []
    return db.execute("SELECT * FROM stage_authorizations ORDER BY rowid").fetchall()


def validate_chain(db, spec, *, new=False, exclusions=(), reviewing=False):
    """Recompute each closed prefix, including earlier authorizations and timestamps."""
    events = registrations(db)
    if not new and (not events or events[-1][:-1] != (*astuple(spec), spec.approval)):
        raise ValueError("Successor not registered or binding changed")
    policy = db.execute("SELECT * FROM policy").fetchall()
    if policy != [(spec.policy, 162, 8_000_000_000, "uncertain" if reviewing else None)]:
        raise ValueError("Policy drift or campaign halt")
    # ADR-022 history predates the incident. Normalize only the in-memory projection.
    policy = [(*policy[0][:3], None)]
    resolutions = db.execute("SELECT * FROM resolutions").fetchall()
    if len(resolutions) != 1:
        raise ValueError("Expected exactly one historical resolution")
    stages = db.execute("SELECT * FROM stages ORDER BY name").fetchall()
    calls = db.execute("SELECT * FROM calls ORDER BY id").fetchall()
    names = {row[0] for row in events}
    base = {"smoke", "screening", "followup", PILOT}
    if (
        names & base
        or {r[0] for r in stages} != base | names
        or any(r[1] not in base | names for r in calls)
        or len(calls) > 162
        or sum(r[4] for r in calls) > 8_000_000_000
    ):
        raise ValueError("Unexpected campaign partition")
    # A disposable copy preserves the original owner's resolution verbatim.
    check(db, "owner" if spec.scope == "owner" else resolutions[0][5], successors=names)
    prior = PILOT
    included = base.copy()
    sealed_events = []
    if (
        not any(r[0] == PILOT and r[2] == 1 for r in stages)
        or sum(r[1] == PILOT and r[2] == "ok" for r in calls) != 12
    ):
        raise ValueError("Pilot incomplete")
    for i, row in enumerate(events + ([(*astuple(spec), spec.approval, None)] if new else [])):
        s = Successor(*row[:-2])
        prefix = [
            policy,
            resolutions,
            [r for r in stages if r[0] in included],
            [r for r in calls if r[1] in included],
        ]
        if i:
            prefix.append(events[:i])
            if sealed_events:
                prefix.append(sealed_events)
        if (
            s.predecessor != prior
            or s.stage in included
            or s.scope != spec.scope
            or s.policy != spec.policy
            or s.history != digest(prefix)
            or s.approval != row[-2]
            or s.max_n <= 0
            or s.cap <= 0
            or len(prefix[3]) + s.max_n > 162
            or sum(r[4] for r in prefix[3]) + s.cap > 8_000_000_000
        ):
            raise ValueError("Stale predecessor or unauthorized limits")
        if i == len(events):
            return []
        closed = new or i < len(events) - 1
        current = [r for r in calls if r[1] == s.stage]
        accepted = exclusions if not closed else ()
        state = int(closed)
        if closed and (records := acknowledgments(db, s.stage)):
            accepted = set()
            for record in records:
                incident = Resolution(*record[:-2])
                if (
                    incident.approval != record[-2]
                    or incident.stage_authorization != s.approval
                    or incident.original_source != s.source
                    or incident.scope != s.scope
                    or incident.call_id != encode((incident.job, 0, 0))
                    or not any(
                        row[0] == incident.call_id and row[3] == incident.retained
                        for row in current
                    )
                ):
                    raise ValueError("Invalid prior exclusion")
                accepted.add(incident.call_id)
            sealed_events.extend(records)
            state = 2
        if (s.stage, s.protocol, state) not in stages:
            raise ValueError("Unexpected stage state or protocol")
        if (
            len(current) > s.max_n
            or (closed and len(current) != s.max_n)
            or sum(r[3] for r in current) > s.cap
            or any(
                (r[2] != "uncertain" or r[8] is not None or r[3] != r[4])
                if r[0] in accepted
                else (r[2] != "ok" or r[8] != r[4] or not 0 <= r[4] <= r[3])
                for r in current
            )
        ):
            raise ValueError("Unsettled or invalid successor history")
        included.add(s.stage)
        prior = s.stage
    return current


def register(path, spec, approval):
    """Explicit local transaction only. Never called by readiness or paid launch."""
    expected = {"owner": "campaign.sqlite3", "simulation": "campaign.copy.sqlite3"}
    if (
        expected.get(spec.scope) != path.name
        or path.resolve() != path.absolute()
        or path.stat().st_nlink != 1
        or spec.approval != approval
    ):
        raise ValueError("Invalid path or successor approval")
    with closing(sqlite3.connect(str(path) + ".lease", timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=0)) as db, db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Campaign integrity failed")
            validate_chain(db, spec, new=True)
            db.execute("""CREATE TABLE IF NOT EXISTS stage_authorizations(
                stage TEXT PRIMARY KEY, predecessor TEXT,history TEXT,manifest TEXT,
                source TEXT,protocol TEXT,policy TEXT,max_n INTEGER,cap INTEGER,
                scope TEXT,approval TEXT,created TEXT)""")
            for op in ("UPDATE", "DELETE"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS prevent_authorization_{op}
                    BEFORE {op} ON stage_authorizations
                    BEGIN SELECT RAISE(ABORT,'Immutable authorization'); END""")
            db.execute(
                "INSERT INTO stage_authorizations VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (*astuple(spec), approval, now()),
            )
            db.execute("INSERT INTO stages VALUES(?,?,0)", (spec.stage, spec.protocol))
            validate_chain(db, spec)


# ADR-023. All digests are independent of SQLite page layout.
def hist(db, stage, n):
    prior = [
        db.execute("SELECT * FROM policy").fetchall(),
        db.execute("SELECT * FROM resolutions").fetchall(),
        db.execute("SELECT * FROM stages ORDER BY name").fetchall(),
        db.execute("SELECT * FROM stage_authorizations ORDER BY rowid").fetchall(),
        db.execute("SELECT * FROM calls WHERE stage!=? ORDER BY id", (stage,)).fetchall(),
    ]
    if len(prior[0]) != 1:
        raise ValueError("Missing campaign policy")
    # Hash the policy as it stood at the incident. validate_chain checks its live halt.
    prior[0] = [(*prior[0][0][:3], "uncertain")]
    return digest(
        [
            prior,
            db.execute(
                "SELECT * FROM calls WHERE stage=? ORDER BY rowid LIMIT ?", (stage, n)
            ).fetchall(),
        ]
    )


def experiment_digest(run, records, n):
    return digest([run[:2], records[:n]])


@dataclass(frozen=True)
class Resolution:
    call_id: str
    stage: str
    job: str
    stage_authorization: str
    history_digest: str
    experiment_digest: str
    original_source: str
    continuation_source: str
    retained: int
    remaining_digest: str
    remaining_count: int
    remaining_cap: int
    decision: str
    scope: str

    @property
    def approval(self):
        return digest(["ADR-023-v1", *astuple(self)])

    @property
    def paid(self):
        return digest(["continue-only-v1", self.approval])


def acknowledgments(db, stage):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='uncertainty_resolutions'"
    ).fetchone():
        return []
    return db.execute(
        "SELECT * FROM uncertainty_resolutions WHERE stage=? ORDER BY rowid", (stage,)
    ).fetchall()


@dataclass(frozen=True)
class Continuation:
    spec: Successor
    revision: str
    scope: str
    jobs: tuple
    anchor_count: int
    original_history: str
    original_experiment: str

    def inspect(self, db, experiment, path):
        """Cross-check the serial prefix before proposing or consuming any approval."""
        for conn in (db, experiment):
            if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Integrity check failed")
        spec = self.spec
        runs = experiment.execute("SELECT * FROM run").fetchall()
        if len(runs) != 1 or digest(json.loads(runs[0][0])) != spec.protocol:
            raise ValueError("Experiment protocol drift")
        run = runs[0]
        calls = db.execute(
            "SELECT * FROM calls WHERE stage=? ORDER BY rowid", (spec.stage,)
        ).fetchall()
        n = len(calls)
        if not self.anchor_count <= n <= spec.max_n or run[2:] != (
            n,
            sum(x[4] for x in calls),
            "uncertain",
        ):
            raise ValueError("Experiment counters or historical halt mismatch")
        jobs = experiment.execute("SELECT * FROM jobs ORDER BY rowid").fetchall()
        attempts = experiment.execute("SELECT * FROM attempts ORDER BY rowid").fetchall()
        results = experiment.execute("SELECT * FROM results ORDER BY rowid").fetchall()
        # A crash before admission leaves only the next descriptor, with no physical attempt.
        if (
            len(jobs) == n + 1
            and n < len(self.jobs)
            and jobs[-1][:2] == self.jobs[n][:2]
            and jobs[-1][2] in ("ready", "running")
        ):
            jobs.pop()
        if (len(jobs), len(attempts), len(results)) != (n, n, n):
            raise ValueError("Incomplete cross-ledger evidence")
        records = list(zip(jobs, attempts, results, strict=True))
        if (
            hist(db, spec.stage, self.anchor_count) != self.original_history
            or experiment_digest(run, records, self.anchor_count) != self.original_experiment
        ):
            raise ValueError("Original evidence changed")
        root = path.with_name(path.name + ".artifacts")
        if root.resolve() != root.absolute() or {p.name for p in root.iterdir()} != {
            j[0] + ".json" for j in jobs
        }:
            raise ValueError("Artifact inventory changed")
        if len(self.jobs) != spec.max_n or len(set(j[0] for j in self.jobs)) != spec.max_n:
            raise ValueError("Duplicate continuation job")
        for job in self.jobs[n:]:
            if db.execute("SELECT 1 FROM calls WHERE id=?", (encode((job[0], 0, 0)),)).fetchone():
                raise ValueError("Attempted continuation identity")
        decisions = []
        stored = acknowledgments(db, spec.stage)
        for i, (job, a, res) in enumerate(records):
            key, descriptor, body, model, tokens, cost = self.jobs[i]
            call = calls[i]
            identity = (key, 0, 0)
            if (
                job[:2] != (key, descriptor)
                or a[:3] != identity
                or res[:2] != (key, job[2])
                or call[0] != encode(identity)
                or call[3] != cost
                or call[5] != tokens
                or a[5:9] != (call[2], cost, call[4], tokens)
            ):
                raise ValueError("Identity or charge mismatch")
            artifact = root / (key + ".json")
            if artifact.resolve() != artifact.absolute() or artifact.stat().st_nlink != 1:
                raise ValueError("Require regular artifact")
            raw = artifact.read_bytes()
            if hashlib.sha256(raw).hexdigest() != res[4]:
                raise ValueError("Artifact drift")
            events = json.loads(raw)
            if (
                len(events) != 1
                or events[0].get("body_sha256") != body
                or hashlib.sha256(events[0]["prompt"].encode()).hexdigest()
                != json.loads(descriptor)["prompt"]
            ):
                raise ValueError("Request drift")
            reply = events[0].get("response")
            if call[2] == "ok":
                m = json.loads(descriptor)["model"]
                if (
                    job[2] != "completed"
                    or res[2] not in (0, 1)
                    or not reply
                    or a[9] != encode(reply)
                    or reply["model"] != model
                    or call[4]
                    != reply["inputs"] * m["input_price"] + reply["outputs"] * m["output_price"]
                ):
                    raise ValueError("Successful observation drift")
                continue
            if (
                call[2] != "uncertain"
                or job[2] != "uncertain"
                or res[2] is not None
                or res[3] != "uncertain"
                or a[9] is not None
                or reply is not None
            ):
                raise ValueError("Only terminal uncertain requests may be isolated")
            tail = self.jobs[i + 1 :]
            decisions.append(
                Resolution(
                    call[0],
                    spec.stage,
                    key,
                    spec.approval,
                    digest([hist(db, spec.stage, i + 1), stored[: len(decisions)]]),
                    experiment_digest(run, records, i + 1),
                    spec.source,
                    self.revision,
                    cost,
                    digest(tail),
                    len(tail),
                    sum(j[-1] for j in tail),
                    "retain_full_exclude_permanently",
                    self.scope,
                )
            )
        if (
            (self.scope == "owner" and spec.scope != "owner")
            or not decisions
            or any(
                row[:-1] != (*astuple(r), r.approval)
                for row, r in zip(stored, decisions, strict=False)
            )
        ):
            raise ValueError("Invalid resolution chain")
        pending = len(decisions) - len(stored)
        if pending not in (0, 1) or (pending and calls[-1][0] != decisions[-1].call_id):
            raise ValueError("Ambiguous recovery history")
        ids = tuple(d.call_id for d in decisions)
        validate_chain(db, spec, exclusions=ids, reviewing=bool(pending))
        tail = self.jobs[n:]
        used = db.execute("SELECT count(*),sum(accounted) FROM calls").fetchone()
        if (
            used[0] + len(tail) > 162
            or used[1] + sum(j[-1] for j in tail) > 8_000_000_000
            or sum(x[3] for x in calls) + sum(j[-1] for j in tail) != spec.cap
        ):
            raise ValueError("Remaining workload does not fit")
        return decisions[-1], bool(pending), n, tuple(d.job for d in decisions)


def readonly(path):
    if path.resolve() != path.absolute() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("Require regular evidence file")
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0)


def backup_pair(db, experiment, path, backup):
    import shutil

    backup.mkdir(parents=True, exist_ok=False)
    for conn, name in ((db, "campaign.sqlite3"), (experiment, "live.sqlite3")):
        with closing(sqlite3.connect(backup / name)) as target:
            conn.backup(target)
            if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Invalid backup")
    shutil.copytree(Path(str(path) + ".artifacts"), backup / "live.sqlite3.artifacts")


def acknowledge(campaign, path, plan, approval, backup):
    """Only a separately approved transaction may change the campaign. Experiment is read-only."""
    expected = {"simulation": "campaign.copy.sqlite3", "owner": "campaign.sqlite3"}
    if (
        campaign.name != expected.get(plan.scope)
        or campaign.resolve() != campaign.absolute()
        or campaign.stat().st_nlink != 1
        or path.resolve() != path.absolute()
        or backup.resolve() != backup.absolute()
    ):
        raise ValueError("Recovery scope mismatch")
    with (
        closing(sqlite3.connect(str(campaign) + ".lease", timeout=0)) as lock,
        closing(sqlite3.connect(str(path) + ".lease", timeout=0)) as exp_lock,
    ):
        lock.execute("BEGIN EXCLUSIVE")
        exp_lock.execute("BEGIN EXCLUSIVE")
        with (
            closing(readonly(path)) as exp,
            closing(
                sqlite3.connect(campaign.resolve().as_uri() + "?mode=rw", uri=True, timeout=0)
            ) as db,
        ):
            exp.execute("BEGIN")
            event, pending, _, _ = plan.inspect(db, exp, path)
            if not pending or event.approval != approval:
                raise ValueError("Missing, repeated or stale resolution approval")
            backup_pair(db, exp, path, backup)
            with (
                closing(readonly(backup / "campaign.sqlite3")) as bc,
                closing(readonly(backup / "live.sqlite3")) as be,
            ):
                if plan.inspect(bc, be, backup / "live.sqlite3")[0] != event:
                    raise ValueError("Backup diverged")
            db.execute("PRAGMA synchronous=FULL")
            with db:
                db.execute("BEGIN IMMEDIATE")
                if plan.inspect(db, exp, path)[:2] != (event, True):
                    raise ValueError("Changed incident")
                db.execute("""CREATE TABLE IF NOT EXISTS uncertainty_resolutions(
                    call_id TEXT PRIMARY KEY, stage TEXT NOT NULL, job TEXT NOT NULL,
                    stage_authorization TEXT NOT NULL,history_digest TEXT NOT NULL,
                    experiment_digest TEXT NOT NULL,original_source TEXT NOT NULL,
                    continuation_source TEXT NOT NULL,retained INTEGER NOT NULL,
                    remaining_digest TEXT NOT NULL,remaining_count INTEGER NOT NULL,
                    remaining_cap INTEGER NOT NULL,decision TEXT NOT NULL,
                    scope TEXT NOT NULL,approval TEXT NOT NULL,created TEXT NOT NULL,
                    UNIQUE(stage,job))""")
                for op in ("UPDATE", "DELETE"):
                    db.execute(f"""CREATE TRIGGER IF NOT EXISTS protect_uncertainty_{op}
                        BEFORE {op} ON uncertainty_resolutions
                        BEGIN SELECT RAISE(ABORT,'Immutable uncertainty'); END""")
                db.execute(
                    "INSERT INTO uncertainty_resolutions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (*astuple(event), event.approval, now()),
                )
                if db.execute("UPDATE policy SET halt=NULL WHERE halt='uncertain'").rowcount != 1:
                    raise ValueError("Unexpected halt")
                if plan.inspect(db, exp, path)[:2] != (event, False):
                    raise ValueError("Resolution failed validation")
            return event
