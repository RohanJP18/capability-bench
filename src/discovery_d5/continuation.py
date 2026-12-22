"""ADR-026. Restricted, separately authorized successor to the four-call D5 incident."""

import asyncio
import hashlib
import http.client
import json
import os
import sqlite3
import ssl
import time
from collections import deque
from contextlib import closing
from dataclasses import astuple, replace
from pathlib import Path
from typing import Literal

from capability_bench.evaluation.adapters import Failure, Responses
from capability_bench.evaluation.campaign import Campaign
from capability_bench.evaluation.recovery import Successor, backup_pair
from capability_bench.evaluation.result_store import encode, now
from capability_bench.evaluation.scheduler import run_protocol
from capability_bench.evaluation.transport import MAX_BODY, AuthorizedPost, unique
from capability_bench.randomness import digest

from . import policy as p
from . import reporting as rep
from .tasks import Recipe

NAME = "discovery-d5-v2"
STAGE = "discovery_d5_v2"
ARCHIVE = "e00a51ef6a70691f2cdd849a8e8de0c35f0c856426f92cd66d967e3142629a24"
ORIGINAL = "e511962b77440e78dfa03f1a60fe571095a1c101dd46358e049e9e632f7d1647"
CAMPAIGN = "2ff2e172253aedd1e2b344fc76684d8787c4c29f27d598646f1b0c6232aaa11b"
EXPERIMENT = "459b2f88fe2c49237ade430c51cc6c3c9d5651d9745dad6077bcf13a2b95262a"
SCHEMA = "7f61ae89e56d26f8adc9bc97a0b355d069b847ee3028957f16a279d625ba361a"
INCIDENT = "97873cb6c7b98f70fd08b4e03b6fe4e9b040a15ab8eaa28488a21d1f61f9c9aa"
ORDER = "691824afd6800a37034f14ca75f1a63f9ea2601c621f7f0813d699f4182ecb82"
INITIAL = 83_992_500
RETAIN = 48_135_000
COUNT = p.N - 4
CORE = p.CORE - 4
AVAILABLE = p.STAGE_CAP - INITIAL
WORST = 61_418_515_000
PHASES = ("send", "headers", "body")
TABLES = (*p.TABLES, "policy_epochs")
RULE = dict(
    transport=300,
    wrapper=315,
    timeout=330,
    consecutive=3,
    window=20,
    failures=4,
    seed=[False, False, False, True],
    eligible="transport_request_timeout",
)


class Limits(p.DiscoveryLimits):
    timeout: Literal[330] = 330


def tail_limits():
    return Limits(
        **(p.stage_limits().model_dump() | dict(timeout=330, budget=AVAILABLE, requests=COUNT))
    )


def require(ok, why):
    if not ok:
        raise ValueError(why)


def breaker(statuses):
    recent = deque(RULE["seed"], maxlen=20)
    recent.extend(statuses)
    return all(list(recent)[-3:]) or (len(recent) == 20 and sum(recent) >= 4)


def paths():
    home = p.r.HOME
    return home / "campaign.sqlite3", home / p.NAME / "live.sqlite3", home / NAME / "live.sqlite3"


def original():
    require(p.source(p.LAB / "after") == ARCHIVE, "D5 archive drift")
    changed = {"discovery_d5/" + name + ".py" for name in ("policy", "reporting", "cli")} | {
        "capability_bench/evaluation/" + name + ".py"
        for name in ("ledger", "scheduler", "campaign")
    }
    before = p.LAB / "after" / "src"
    for file in before.rglob("*.py"):
        rel = file.relative_to(before)
        if rel.as_posix() not in changed:
            require((p.ROOT / "src" / rel).read_bytes() == file.read_bytes(), "Scientific drift")
    require(not (p.r.HOME / p.r.D4_NAME / "live.sqlite3").exists(), "D4 overlap")
    batch, rates, _, spec = p.prepare()
    protocol = run_protocol(
        p.NAME, p.MANIFEST, rates.models, p.stage_limits(), ARCHIVE, batch, True
    )
    require(digest(protocol) == ORIGINAL, "v1 protocol drift")
    return batch, rates, protocol, replace(spec, source=ARCHIVE, protocol=ORIGINAL)


def project(old):
    batch, rates, _, spec = old
    ids = [j[0] for j in p.r._jobs(*old)]
    require(ids[3] == INCIDENT and digest(ids[4:]) == ORDER, "Original identities changed")
    recipe = Recipe(stage=STAGE, design="full_inventory_v2")
    rows = [
        dict(row, original_jobs=ids[2 * i : 2 * i + 2])
        for i, row in enumerate(batch.manifest["rows"])
        if i >= 2
    ]
    manifest = batch.manifest | dict(
        version="inventory-d5-v2",
        recipe=vars(recipe),
        rows=rows,
        jobs=COUNT,
        parent=spec.manifest,
        original_protocol=ORIGINAL,
        remaining=ORDER,
        **RULE,
    )
    return replace(batch, recipe=recipe, tasks=batch.tasks[2:], manifest=manifest)


def compile_tail(recipe, tasks):
    compiled = project(original())
    require((recipe, tasks) == (compiled.recipe, compiled.tasks), "Tail drift")
    return compiled


def prepare():
    old = original()
    batch = project(old)
    rates = old[1]
    source = p.source()
    protocol = run_protocol(
        NAME, batch.fingerprint, rates.models, tail_limits(), source, batch, True
    )
    spec = Successor(
        STAGE,
        p.STAGE,
        digest([CAMPAIGN, EXPERIMENT, ORDER]),
        batch.fingerprint,
        source,
        digest(protocol),
        p.POLICY,
        COUNT,
        WORST,
        "owner",
    )
    plan = (batch, rates, protocol, spec)
    require(
        [j[2:] for j in p.r._jobs(*plan)] == [j[2:] for j in p.r._jobs(*old)][4:],
        "Provider request drift",
    )
    return plan


def approvals(spec):
    gate = digest(
        [
            "ADR-026-resolve-register",
            spec.approval,
            INCIDENT,
            RETAIN,
            ORDER,
            INITIAL,
            AVAILABLE,
            RULE,
        ]
    )
    return gate, digest(["ADR-026-continue", gate, spec.paid])


def tables(db, names):
    return [db.execute("SELECT * FROM " + t + " ORDER BY rowid").fetchall() for t in names]


def historical(db, registered=False):
    require(
        digest(db.execute("select type,name,sql from sqlite_master order by name").fetchall())
        == SCHEMA,
        "Schema drift",
    )
    data = []
    for table in TABLES:
        column = dict(
            calls="stage",
            stages="name",
            stage_authorizations="stage",
            uncertainty_resolutions="stage",
        ).get(table)
        if registered and column:
            values = (p.STAGE, STAGE) if table == "uncertainty_resolutions" else (STAGE,)
            sql = (
                "SELECT * FROM "
                + table
                + " WHERE "
                + column
                + " IS NULL OR "
                + column
                + " NOT IN ("
                + ",".join("?" * len(values))
                + ") ORDER BY rowid"
            )
            rows = db.execute(sql, values).fetchall()
        else:
            rows = tables(db, [table])[0]
        if table == "policy" and registered:
            # Reconstruct exactly the historical incident. Check the current halt separately.
            require(len(rows) == 1, "Invalid policy")
            rows = [(*rows[0][:-1], "uncertain")]
        data.append(rows)
    require(digest(data) == CAMPAIGN, "D5 financial history drift")


def check_original(db, path, calls):
    require(
        digest(tables(db, ("run", "jobs", "attempts", "results", "telemetry"))) == EXPERIMENT,
        "Experiment prefix drift",
    )
    root = Path(str(path) + ".artifacts")
    require(
        root.resolve() == root
        and {f.stem for f in root.iterdir()} == {json.loads(x[0])[0] for x in calls}
        and len(list(root.iterdir())) == 4,
        "Invalid artifacts",
    )
    obs = rep.observations(path, *original(), calls, strict=False, connection=db)
    require(
        [x["reward"] for x in obs] == [1, 1, 1, None]
        and obs[-1]["job"] == INCIDENT
        and obs[-1]["diagnostic"] == "request_timeout",
        "D5 incident mismatch",
    )
    return obs


def calls(db, stage=STAGE):
    return db.execute("SELECT * FROM calls WHERE stage=? ORDER BY rowid", (stage,)).fetchall()


def owner_record(spec):
    gate = approvals(spec)[0]
    return (
        encode((INCIDENT, 0, 0)),
        p.STAGE,
        INCIDENT,
        spec.approval,
        CAMPAIGN,
        EXPERIMENT,
        ARCHIVE,
        spec.source,
        RETAIN,
        ORDER,
        COUNT,
        WORST,
        "owner_close_incomplete_d5_v1",
        "owner",
        gate,
    )


def resolution_rows(db, stage):
    return db.execute(
        "SELECT * FROM uncertainty_resolutions WHERE stage=? ORDER BY rowid", (stage,)
    ).fetchall()


def insert_record(db, record):
    db.execute(
        "INSERT INTO uncertainty_resolutions VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (*record, now()),
    )


def release(db, halt=None):
    require(
        db.execute("UPDATE policy SET halt=? WHERE halt='uncertain'", (halt,)).rowcount == 1,
        "Unexpected campaign halt",
    )


def binding(db, spec):
    historical(db, True)
    auth = db.execute("select * from stage_authorizations where stage=?", (STAGE,)).fetchall()
    owner = resolution_rows(db, p.STAGE)
    require(
        len(owner) == len(auth) == 1
        and owner[0][:-1] == owner_record(spec)
        and auth[0][:-1] == (*astuple(spec), spec.approval),
        "Incorrect resolution or stage",
    )
    stage = db.execute("SELECT fingerprint,done FROM stages WHERE name=?", (STAGE,)).fetchone()
    require(stage and stage[0] == spec.protocol, "Incorrect v2 protocol")
    return stage[1]


def verify_pair(db, exp, path):
    historical(db)
    check_original(exp, path, calls(db, p.STAGE))


def register(approval):
    spec = prepare()[-1]
    require(approval == approvals(spec)[0], "Wrong recovery approval")
    campaign, old, new = paths()
    backup = campaign.parent / "adr026-backup"
    require(not new.parent.exists() and not backup.exists(), "Existing recovery evidence")
    # Take both existing leases in campaign then experiment order.
    stamp = p.r._stamp(campaign)
    lease = Path(str(campaign) + ".lease")
    with closing(sqlite3.connect(lease.as_uri() + "?mode=rw", uri=True, timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        with p.r._snapshot(old) as exp:
            with (
                p.r._reader_guard(campaign),
                closing(
                    sqlite3.connect(campaign.as_uri() + "?mode=ro&immutable=1", uri=True)
                ) as db,
            ):
                verify_pair(db, exp, old)
                backup_pair(db, exp, old, backup)
                with (
                    closing(
                        sqlite3.connect(
                            (backup / "campaign.sqlite3").as_uri() + "?mode=ro&immutable=1",
                            uri=True,
                        )
                    ) as bc,
                    closing(
                        sqlite3.connect(
                            (backup / "live.sqlite3").as_uri() + "?mode=ro&immutable=1", uri=True
                        )
                    ) as be,
                ):
                    verify_pair(bc, be, backup / "live.sqlite3")
            require(
                stamp == p.r._stamp(campaign) and spec == prepare()[-1],
                "Evidence or source changed",
            )
            with closing(
                sqlite3.connect(campaign.as_uri() + "?mode=rw", uri=True, timeout=0)
            ) as db:
                db.execute("PRAGMA synchronous=FULL")
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    require(
                        db.execute("pragma integrity_check").fetchall() == [("ok",)]
                        and not db.execute("pragma foreign_key_check").fetchall(),
                        "Bad DB",
                    )
                    verify_pair(db, exp, old)
                    insert_record(db, owner_record(spec))
                    db.execute(
                        "INSERT INTO stage_authorizations VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (*astuple(spec), spec.approval, now()),
                    )
                    db.execute("INSERT INTO stages VALUES(?,?,0)", (STAGE, spec.protocol))
                    release(db)
                    require(binding(db, spec) == 0 and not calls(db), "Registration drift")
    return review()


def timeout_record(spec, jobs, rows, index, exp, root):
    call = rows[index]
    key, _, body, _, tokens, fee = jobs[index]
    require(
        call[:6] == (encode((key, 0, 0)), STAGE, "uncertain", fee, fee, tokens) and call[8] is None,
        "Not a retained uncertain request",
    )
    item = exp.execute("SELECT * FROM results WHERE job=?", (key,)).fetchone()
    attempt = exp.execute("SELECT * FROM attempts WHERE job=?", (key,)).fetchone()
    require(
        item
        and item[1:4] == ("uncertain", None, "uncertain")
        and attempt
        and attempt[5:10] == ("uncertain", fee, fee, tokens, None),
        "Invalid timeout evidence",
    )
    artifact = root / (key + ".json")
    require(artifact.resolve() == artifact and artifact.stat().st_nlink == 1, "Redirected evidence")
    raw = artifact.read_bytes()
    (event,) = json.loads(raw)
    require(
        hashlib.sha256(raw).hexdigest() == item[4]
        and event["failure_code"] == RULE["eligible"]
        and event["body_sha256"] == body
        and event["transport_phase"] in PHASES
        and set(event) == {"prompt", "body_sha256", "failure_code", "transport_phase"}
        and hashlib.sha256(event["prompt"].encode()).hexdigest()
        == json.loads(jobs[index][1])["prompt"],
        "Missing terminal evidence",
    )
    suffix = jobs[index + 1 :]
    record = (
        call[0],
        STAGE,
        key,
        spec.approval,
        digest(rows[: index + 1]),
        digest([attempt, item]),
        ARCHIVE,
        spec.source,
        fee,
        digest([j[0] for j in suffix]),
        len(suffix),
        sum(j[-1] for j in suffix),
        "worker_returned_exclusion",
        "policy",
    )
    return (*record, digest(["ADR-026-event", approvals(spec)[1], record]))


def validate_tail(db, exp, path, plan, *, allow_halt=False):
    spec = plan[-1]
    done = binding(db, spec)
    rows = calls(db)
    records = resolution_rows(db, STAGE)
    halt = db.execute("select halt from policy").fetchone()[0]
    require(not halt or allow_halt, "Unresolved campaign or breaker")
    require(len(rows) <= COUNT and sum(x[4] for x in rows) <= AVAILABLE, "D5 cap")
    if exp is None:
        require(not (rows or records or done or halt), "Missing experiment")
        return []
    obs = rep.observations(path, *plan, rows, strict=False, connection=exp)
    local = exp.execute("select halted from run").fetchone()[0]
    require(not local or (local == "uncertain" and records) or allow_halt, "Unresolved experiment")
    jobs = p.r._jobs(*plan)
    root = Path(str(path) + ".artifacts")
    require(
        root.resolve() == root
        and {f.name for f in root.iterdir()} == {j[0] + ".json" for j in jobs[: len(rows)]},
        "Artifact set",
    )
    events = []
    errors = []
    for i, row in enumerate(rows):
        if row[2] == "ok":
            require(
                obs[i]["reward"] is not None and row[8] == row[4] and 0 <= row[4] <= row[3],
                "Bad settlement",
            )
            errors.append(False)
        elif row[2] == "uncertain" and len(events) < len(records):
            event = timeout_record(spec, jobs, rows, i, exp, root)
            require(event == records[len(events)][:-1], "Altered exclusion")
            events.append(event)
            errors.append(True)
            if breaker(errors):
                require(i == len(rows) - 1 and halt == "breaker" and allow_halt, "Open circuit")
        else:
            require(
                allow_halt and halt and i == len(rows) - 1 and obs[i]["reward"] is None,
                "Unresolved attempt",
            )
    require(len(events) == len(records), "Extra exclusions")
    if done:
        require(len(rows) == COUNT and not halt and done == (2 if events else 1), "Bad closure")
    return obs


def review():
    plan = prepare()
    spec = plan[-1]
    gate, paid = approvals(spec)
    campaign, old, new = paths()
    with p.r._snapshot(campaign) as db, p.r._snapshot(old) as exp:
        registered = bool(resolution_rows(db, p.STAGE))
        if not registered:
            verify_pair(db, exp, old)
            require(not new.parent.exists(), "Unexpected successor evidence")
        else:
            check_original(exp, old, calls(db, p.STAGE))
            if new.exists():
                with p.r._snapshot(new) as dest:
                    validate_tail(db, dest, new, plan, allow_halt=True)
            else:
                validate_tail(db, None, new, plan)
        n, used, halt = db.execute(
            "select count(*),sum(accounted),(select halt from policy) from calls"
        ).fetchone()
        return dict(
            registered=registered,
            halt=halt,
            attempts=n,
            exposure=used,
            remaining=COUNT - (n - 97),
            protected=p.CONFIRM * p.MAX_UNIT,
            order=ORDER,
            source=spec.source,
            manifest=spec.manifest,
            protocol=spec.protocol,
            gate_a=gate,
            gate_b=paid,
            available=p.BUDGET - p.CONFIRM * p.MAX_UNIT - used,
            completed=binding(db, spec) if registered else 0,
        )


class TailCampaign(p.DiscoveryCampaign):
    """One ordered paid prefix. All other stages retain their original hard stop."""

    fault_tolerant = True

    def __init__(self, auth, plan, paid):
        self.plan = plan
        self.spec = plan[-1]
        require(paid == approvals(self.spec)[1] and plan == prepare(), "Wrong continuation grant")
        self.jobs = p.r._jobs(*plan)
        self.returned = None
        self.budget_stop = False
        self.sealed = []
        self.verified = False
        p.r._stamp(paths()[0])
        Campaign.__init__(self, paths()[0], auth)
        self.successor = self.spec

    def _validate_policy(self, db, auth):
        require(binding(db, self.spec) == 0 and not self.state()[2], "Stage unavailable")
        require(
            not db.execute("SELECT 1 FROM calls WHERE status='pending'").fetchone(), "Interrupted"
        )

    def verify_start(self, resume):
        _, old, new = paths()
        require(not self.verified and new.exists() == resume, "Wrong launch mode")
        with p.r._snapshot(old) as exp:
            check_original(exp, old, calls(self.db, p.STAGE))
        if resume:
            with p.r._snapshot(new) as exp:
                validate_tail(self.db, exp, new, self.plan)
        else:
            require(not new.parent.exists(), "Unexpected successor")
            validate_tail(self.db, None, new, self.plan)
        self.sealed = resolution_rows(self.db, STAGE)
        self.excluded = tuple(x[2] for x in self.sealed)
        self.verified = True
        batch, prices, protocol, spec = self.plan
        self.start(
            STAGE,
            spec.protocol,
            manifest=spec.manifest,
            planned=list(batch.jobs(prices.models, protocol)),
            protocol=protocol,
        )
        i = self.check_prefix()
        require(i < COUNT and self.can_schedule(i), "Nothing dispatchable")
        return i

    def checked_calls(self):
        require(
            self.verified and self.successor == self.spec and binding(self.db, self.spec) == 0,
            "No verified prefix",
        )
        rows = calls(self.db)
        require(
            resolution_rows(self.db, STAGE) == self.sealed
            and tuple(json.loads(x[0])[0] for x in rows if x[2] == "uncertain") == self.excluded,
            "Unacknowledged exclusion",
        )
        require(
            len(rows) <= COUNT
            and sum(x[4] for x in rows) <= AVAILABLE
            and all(
                x[7]
                and (
                    (x[2] == "ok" and x[4] == x[8] and 0 <= x[4] <= x[3])
                    or (x[2] == "uncertain" and x[4] == x[3] and x[8] is None)
                )
                for x in rows
            ),
            "Invalid paid prefix",
        )
        return rows

    def check_prefix(self):
        rows = self.checked_calls()
        for i, row in enumerate(rows):
            key, _, _, _, tokens, fee = self.jobs[i]
            require(
                (row[0], row[3], row[5]) == (encode((key, 0, 0)), fee, tokens), "Changed job order"
            )
        return len(rows)

    def _group_fits(self, index, used):
        end = CORE if index < CORE else CORE + 4 * ((index - CORE) // 4 + 1)
        fits = (
            index < end <= COUNT
            and used + sum(x[-1] for x in self.jobs[index:end]) <= p.BUDGET - p.CONFIRM * p.MAX_UNIT
        )
        if not fits:
            self.budget_stop = True
        return fits

    def can_schedule(self, index):
        with self.mutex:
            count, used, halt = self.state()
            return not halt and (
                index < count - 97 or index == count - 97 and self._group_fits(index, used)
            )

    def worker_returned(self, body, phase):
        identity, stage, model = self._dispatch.get()
        require(
            stage == STAGE
            and phase in PHASES
            and self.returned is None
            and self.allowed[identity][2] == (model, hashlib.sha256(body).digest()),
            "Unbound timeout",
        )
        self.returned = (identity, phase)

    def worker_phase(self, identity):
        if self.returned and self.returned[0] == identity:
            return self.returned[1]
        return None

    def isolate(self, exp, root, key):
        with self.mutex, self.db as db:
            db.execute("BEGIN IMMEDIATE")
            require(
                self.worker_phase((key, 0, 0))
                and self.state()[2] == "uncertain"
                and binding(db, self.spec) == 0
                and resolution_rows(db, STAGE) == self.sealed,
                "Invalid timeout",
            )
            rows = calls(db)
            i = len(rows) - 1
            require(self.jobs[i][0] == key and key not in self.excluded, "Wrong timeout identity")
            record = timeout_record(self.spec, self.jobs, rows, i, exp, root)
            insert_record(db, record)
            stop = breaker([row[2] == "uncertain" for row in rows[-20:]])
            release(db, "breaker" if stop else None)
            validate_tail(db, exp, paths()[2], self.plan, allow_halt=stop)
            self.sealed = resolution_rows(db, STAGE)
            self.excluded = tuple(x[2] for x in self.sealed)
            self.returned = None
            return stop


class WorkerDeadline(TimeoutError):
    """Synchronous POST expired. Only the wrapper can attest worker completion."""

    def __init__(self, phase):
        super().__init__()
        self.phase = phase


def post_bytes(body):
    key = os.getenv("CAPABILITY_BENCH_OPENAI_API_KEY", "")
    if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
        raise Failure("auth")
    deadline = time.monotonic() + RULE["transport"]
    conn = http.client.HTTPSConnection(
        "api.openai.com", timeout=10, context=ssl.create_default_context()
    )
    phase = "connection_timeout"
    try:
        conn.connect()
        phase = "send"
        sock = conn.sock

        def remaining():
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            if sock.fileno() >= 0:
                sock.settimeout(left)

        if time.monotonic() >= deadline:
            raise TimeoutError
        remaining()
        conn.request(
            "POST",
            "/v1/responses",
            body,
            {
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
                "Accept-Encoding": "identity",
            },
        )
        phase = "headers"
        remaining()
        response = conn.getresponse()
        if response.status != 200:
            return response.status, {}
        if response.length is not None and response.length > MAX_BODY:
            raise Failure(diagnostic="response_too_large")
        buf = bytearray()
        phase = "body"
        while len(buf) <= MAX_BODY:
            if time.monotonic() >= deadline:
                raise TimeoutError
            remaining()
            part = response.read1(min(65536, MAX_BODY + 1 - len(buf)))
            if time.monotonic() >= deadline:
                raise TimeoutError
            if not part:
                break
            buf.extend(part)
        if len(buf) > MAX_BODY:
            raise Failure(diagnostic="response_too_large")
        if response.length:
            raise Failure(diagnostic="connection_lost")
        if key.encode() in buf:
            raise Failure()
        data = json.loads(buf, object_pairs_hook=unique)
        if not isinstance(data, dict) or key in json.dumps(data, ensure_ascii=False):
            raise Failure(diagnostic="malformed_provider_response")
        return 200, data
    except Failure:
        raise
    except TimeoutError:
        if phase == "connection_timeout":
            raise Failure(diagnostic=phase) from None
        raise WorkerDeadline(phase) from None
    except ssl.SSLError:
        raise Failure(diagnostic="tls_failure") from None
    except (OSError, http.client.HTTPException):
        raise Failure(diagnostic="connection_lost") from None
    except (ValueError, RecursionError):
        raise Failure(diagnostic="malformed_provider_response") from None
    except Exception:
        raise Failure() from None
    finally:
        conn.close()


class TailPost(AuthorizedPost):
    """Dedicated ADR-026 POST. Legacy transport and metadata are byte-pinned by ADR-024."""

    async def __call__(self, url, body):
        from capability_bench.evaluation.campaign import authorization
        from capability_bench.evaluation.scheduler import ScopedDeadline

        if (
            not isinstance(self.campaign, TailCampaign)
            or self.campaign.scope != "owner"
            or url != Responses.endpoint
            or authorization(self.pricing) != self.campaign.auth
            or not self.campaign.consume(body, self.pricing)
        ):
            raise Failure("auth")
        try:
            return await asyncio.wait_for(asyncio.to_thread(post_bytes, body), RULE["wrapper"])
        except WorkerDeadline as exc:
            # Only delivered after local worker unwound, including connection close.
            self.campaign.worker_returned(body, exc.phase)
            raise ScopedDeadline("transport_request_timeout") from None
        except TimeoutError:
            raise ScopedDeadline("transport_wrapper_timeout") from None
