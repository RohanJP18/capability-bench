"""Fixed shared campaign database. Only a single local coordinator owns a session."""

import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from pydantic import Field

from ..design import IDS
from ..randomness import digest
from ..schemas import Record
from . import recovery
from .adapters import Model, request_body
from .result_store import encode, now

SMOKE_REQUESTS = 2
SMOKE_BUDGET = 250_000_000


@dataclass(frozen=True)
class Permit:
    stage: str
    model: str
    body_sha256: bytes
    tokens: int
    cost: int


class Pricing(Record):
    models: tuple[Model, ...]
    verified: bool = False
    source: str = ""
    rpm: int = Field(ge=1, le=60000)
    tpm: int = Field(ge=1, le=1000000000)

    def validate_live(self):
        if (
            not self.verified
            or not self.source.strip()
            or tuple(m.name for m in self.models) != IDS
            or any(min(m.input_price, m.output_price) <= 0 for m in self.models)
        ):
            raise ValueError("Unverified pricing, model list or settings")


@dataclass(frozen=True)
class Authorization:
    requests: int
    budget: int
    binding: str


def authorization(pricing):
    pricing.validate_live()
    usd = os.getenv("CAPABILITY_BENCH_BUDGET_USD", "")
    count = os.getenv("CAPABILITY_BENCH_MAX_REQUESTS", "")
    key = os.getenv("CAPABILITY_BENCH_OPENAI_API_KEY", "")
    if (
        not key.isascii()
        or not key.isprintable()
        or any(c.isspace() for c in key)
        or os.getenv("CAPABILITY_BENCH_LIVE") != "1"
        or not key
        or not re.fullmatch(r"[0-9]{1,10}(?:[.][0-9]{1,9})?", usd)
        or not re.fullmatch("[0-9]{1,10}", count)
    ):
        raise ValueError("Live authorization missing or invalid")
    if usd == "50" and count == "1403":
        from discovery_d5.policy import authorization_v2

        return authorization_v2(pricing)
    n = min(int(count), 162)
    cap = min(int(Decimal(usd) * 10**9), 8_000_000_000)
    if min(n, cap) <= 0:
        raise ValueError("Non-positive limit")
    return Authorization(n, cap, digest(pricing))


class Campaign:
    """Serialize counters and unique physical reservations in one FULL WAL transaction."""

    def _validate_limits(self, auth, create):
        if not (0 < auth.requests <= 162 and 0 < auth.budget <= 8_000_000_000):
            raise ValueError("Invalid campaign limits")

    def _validate_policy(self, db, auth):
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='policy_epochs'").fetchone():
            raise ValueError("Versioned campaign requires its approved policy")
        if db.execute("SELECT binding,max_n,cap FROM policy").fetchall() != [
            (auth.binding, auth.requests, auth.budget)
        ]:
            raise ValueError("Campaign policy changed")

    def __init__(self, path: Path, auth: Authorization, *, create=False):
        self._validate_limits(auth, create)
        if create:
            path.touch(exist_ok=False)
        self.scope = "simulation" if path.name == "campaign.copy.sqlite3" else "owner"
        self.lock = sqlite3.connect(str(path) + ".lease", timeout=0)
        self.experiment_lock = None
        self.continuation = None
        self.excluded = ()
        self.db = None
        try:
            self.lock.execute("BEGIN EXCLUSIVE")
            db = self.db = sqlite3.connect(
                path.resolve().as_uri() + "?mode=rw", uri=True, check_same_thread=False
            )
            import threading

            self.mutex = threading.Lock()
            if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise ValueError("WAL unavailable")
            db.execute("PRAGMA synchronous=FULL")
            if create:
                db.executescript("""BEGIN;
                CREATE TABLE policy(binding TEXT, max_n INTEGER, cap INTEGER, halt TEXT);
                CREATE TABLE stages(name TEXT PRIMARY KEY, fingerprint TEXT, done INTEGER);
                CREATE TABLE calls(id TEXT PRIMARY KEY,stage TEXT,status TEXT,reserved INTEGER,
                    accounted INTEGER,tokens INTEGER,started TEXT,ended TEXT,actual INTEGER);""")
                db.execute(
                    "INSERT INTO policy VALUES(?,?,?,NULL)",
                    (auth.binding, auth.requests, auth.budget),
                )
                db.commit()
            self._validate_policy(db, auth)
            self.auth = auth
            self.successor = None
            self.allowed = {}
            self.permits: dict[tuple, Permit] = {}
            self._dispatch = ContextVar("campaign_attempt", default=None)
            with db:
                if db.execute("SELECT 1 FROM calls WHERE status='pending'").fetchone():
                    db.execute("UPDATE calls SET status='uncertain' WHERE status='pending'")
                    db.execute("UPDATE policy SET halt='uncertain'")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.db is not None:
            self.db.close()
        if self.experiment_lock is not None:
            self.experiment_lock.close()
        self.lock.close()

    def state(self):
        return self.db.execute("""SELECT count(*),coalesce(sum(accounted),0),
            (SELECT halt FROM policy) FROM calls""").fetchone()

    def authorize_successor(self, spec, approval):
        if spec.scope != self.scope or spec.paid != approval or spec.policy != self.auth.binding:
            raise ValueError("Successor execution not approved")
        recovery.validate_chain(self.db, spec)
        self.successor = spec

    def authorize_continuation(self, plan, path, approval):
        if (
            plan.scope != self.scope
            or self.auth.binding != plan.spec.policy
            or self.experiment_lock is not None
        ):
            raise ValueError("Continuation scope mismatch")
        self.experiment_lock = sqlite3.connect(str(path) + ".lease", timeout=0)
        self.experiment_lock.execute("BEGIN EXCLUSIVE")
        with closing(recovery.readonly(path)) as db:
            event, pending, n, excluded = plan.inspect(self.db, db, path)
        if pending or approval != event.paid:
            raise ValueError("Continuation not separately authorized")
        self.experiment_path = path
        self.successor = plan.spec
        self.continuation = plan
        self.excluded = excluded
        self.acknowledged = tuple(encode((k, 0, 0)) for k in excluded)
        self.events = recovery.acknowledgments(self.db, plan.spec.stage)
        self.resumed_at = n
        self.continuation_approval = approval

    def checked_calls(self):
        if not self.continuation:
            return recovery.validate_chain(self.db, self.successor)
        if recovery.acknowledgments(self.db, self.successor.stage) != self.events:
            raise ValueError("Changed recovery decisions")
        return recovery.validate_chain(self.db, self.successor, exclusions=self.acknowledged)

    def check_prior(self, stage, manifest=None):
        if self.successor:
            if (stage, manifest) != (self.successor.stage, self.successor.manifest):
                raise ValueError("Wrong successor")
            self.checked_calls()
            return
        if stage == recovery.PILOT:
            recovery.check(self.db, self.scope, manifest)
        elif recovery.has_resolution(self.db):
            raise ValueError("Historical stages sealed")
        prior = {
            "smoke": None,
            "screening": "smoke",
            "confirmation": "screening",
            "followup": "screening",
            recovery.PILOT: "screening",
        }[stage]
        if prior and self.db.execute(
            "SELECT done FROM stages WHERE name=?", (prior,)
        ).fetchone() != (1,):
            raise ValueError("Prior stage not complete")

    def start(self, stage, fingerprint, *, manifest=None, planned=(), protocol=None):
        with self.mutex, self.db as db:
            if stage == recovery.PILOT and not manifest:
                raise ValueError("Missing pilot manifest")
            self.check_prior(stage, manifest)
            if self.successor:
                spec = self.successor
                plan = protocol["plan"]
                if (
                    digest(protocol) != fingerprint
                    or protocol["manifest"] != manifest
                    or digest(plan) != manifest
                    or plan["repeats"] != 1
                    or plan["order"] != "alternate-model-v1"
                ):
                    raise ValueError("Changed protocol")
                expected = [
                    digest(dict(protocol=fingerprint, model=m, attempt=0, **row))
                    for i, row in enumerate(plan["rows"])
                    for m in protocol["models"][:: 1 if i % 2 == 0 else -1]
                ]
                if len(planned) != len(expected):
                    raise ValueError("Incomplete protocol")
                allowed = {}
                for i, (task, model, descriptor) in enumerate(planned):
                    prompt = task.prompt_bytes().decode()
                    if (
                        digest(descriptor) != expected[i]
                        or model != descriptor["model"]
                        or hashlib.sha256(prompt.encode()).hexdigest() != descriptor["prompt"]
                    ):
                        raise ValueError("Unapproved task or model")
                    size = len(prompt.encode()) + 1024
                    body = hashlib.sha256(request_body(prompt, model)).digest()
                    allowed[(digest(descriptor), 0, 0)] = (
                        size + model.output,
                        model.reserve(size),
                        (model.name, body),
                    )
                if (
                    fingerprint != spec.protocol
                    or len(allowed) != spec.max_n
                    or sum(v[1] for v in allowed.values()) != spec.cap
                ):
                    raise ValueError("Successor workload mismatch")
                self.allowed = allowed
                self.check_prefix()
            self.manifest = manifest
            db.execute("INSERT OR IGNORE INTO stages VALUES(?,?,0)", (stage, fingerprint))
            if db.execute("SELECT fingerprint FROM stages WHERE name=?", (stage,)).fetchone() != (
                fingerprint,
            ):
                raise ValueError("Stage changed")
            self.stage = stage

    def check_prefix(self):
        rows = self.checked_calls()
        actual = {r[0]: (r[5], r[3]) for r in rows}
        expected = {encode(k): v[:2] for k, v in list(self.allowed.items())[: len(rows)]}
        if actual != expected:
            raise ValueError("Unexpected previous physical jobs")
        return len(rows)

    def complete(self):
        with self.mutex, self.db as db:
            if self.successor:
                db.execute("BEGIN IMMEDIATE")
                if self.check_prefix() != self.successor.max_n:
                    raise ValueError("Incomplete successor")
            elif self.stage == recovery.PILOT:
                recovery.check(db, self.scope, self.manifest)
                if db.execute(
                    "SELECT count(*),sum(status='ok') FROM calls WHERE stage=?", (self.stage,)
                ).fetchone() != (12, 12):
                    raise ValueError("Pilot incomplete")
            elif db.execute("SELECT 1 FROM calls WHERE status!='ok'").fetchone():
                raise ValueError("Campaign not clean")
            if self.state()[2]:
                raise ValueError("Campaign not clean")
            if self.continuation:
                with closing(recovery.readonly(self.experiment_path)) as experiment:
                    event, pending, n, _ = self.continuation.inspect(
                        db, experiment, self.experiment_path
                    )
                if pending or n != self.successor.max_n or event.paid != self.continuation_approval:
                    raise ValueError("Cannot seal incomplete continuation")
            excluded = self.continuation or (
                getattr(self, "fault_tolerant", False) and self.excluded
            )
            db.execute("UPDATE stages SET done=? WHERE name=?", (2 if excluded else 1, self.stage))

    def _group_fits(self, index, used):
        return True

    def reserve(self, identity, tokens, cost, binding=None):
        if type(cost) is not int or cost <= 0 or tokens <= 0:
            raise ValueError("Missing conservative charge")
        with self.mutex, self.db as db:
            db.execute("BEGIN IMMEDIATE")
            n, used, halt = self.state()
            if halt:
                return False
            if db.execute("SELECT done FROM stages WHERE name=?", (self.stage,)).fetchone() != (0,):
                raise ValueError("Closed stage")
            if db.execute("SELECT 1 FROM calls WHERE id=?", (encode(identity),)).fetchone():
                raise ValueError("Duplicate physical identity")
            if n >= self.auth.requests or used + cost > self.auth.budget:
                db.execute("UPDATE policy SET halt='exhausted'")
                return False
            if self.successor:
                if self.continuation and (identity[0] in self.excluded or binding is None):
                    raise ValueError("Excluded or unbound request")
                i = self.check_prefix()
                if i >= self.successor.max_n:
                    db.execute("UPDATE policy SET halt='stage_exhausted'")
                    return False
                if list(self.allowed)[i] != identity or self.allowed[identity] != (
                    tokens,
                    cost,
                    binding,
                ):
                    raise ValueError("Unauthorized successor request")
                if not self._group_fits(i, used):
                    return False
            if self.stage == recovery.PILOT:
                old_job = recovery.check(db, self.scope, self.manifest)
                count, held = db.execute(
                    "SELECT count(*),coalesce(sum(accounted),0) FROM calls WHERE stage=?",
                    (self.stage,),
                ).fetchone()
                if identity[0] == old_job or tuple(identity[1:]) != (0, 0):
                    raise ValueError("Historical request or retry forbidden")
                if count >= 12 or held + cost > 556_380_000:
                    db.execute("UPDATE policy SET halt='pilot_exhausted'")
                    return False
            if self.stage == "smoke":
                count, exposure = db.execute(
                    "SELECT count(*),coalesce(sum(accounted),0) FROM calls WHERE stage='smoke'"
                ).fetchone()
                if count >= SMOKE_REQUESTS or exposure + cost > SMOKE_BUDGET:
                    db.execute("UPDATE policy SET halt='smoke_exhausted'")
                    return False
            db.execute(
                "INSERT INTO calls VALUES(?,?,'pending',?,?,?,?,NULL,NULL)",
                (encode(identity), self.stage, cost, cost, tokens, now()),
            )
            # Publish only after committing the durable hold, still under the mutex.
            if binding is not None:
                name, fingerprint = binding
                permit = Permit(self.stage, name, fingerprint, tokens, cost)
                db.commit()
                self.permits[identity] = permit
            return True

    @contextmanager
    def dispatch(self, identity, model):
        """Carry physical identity through the provider-neutral async client interface."""
        token = self._dispatch.set((identity, self.stage, model))
        try:
            yield
        finally:
            self._dispatch.reset(token)

    def consume(self, body, pricing):
        current = self._dispatch.get()
        if current is None:
            return False
        identity, stage, name = current
        with self.mutex:
            permit = self.permits.pop(identity, None)
            if (
                permit is None
                or self.state()[2]
                or digest(pricing) != self.auth.binding
                or permit.stage != stage
                or stage != self.stage
                or permit.model != name
                or type(body) is not bytes
                or hashlib.sha256(body).digest() != permit.body_sha256
            ):
                return False
            request = json.loads(body)
            tokens, cost = permit.tokens, permit.cost
            model = next((m for m in pricing.models if m.name == name), None)
            return (
                model is not None
                and request.get("model") == name
                and set(request)
                == {"input", "model", "reasoning", "max_output_tokens", "store", "service_tier"}
                and request["reasoning"] == {"effort": model.effort}
                and request["store"] is False
                and request["service_tier"] == "default"
                and request.get("max_output_tokens") == model.output
                and len(request["input"].encode()) + 1024 + model.output == tokens
                and cost == model.reserve(tokens - model.output)
            )

    def settle(self, identity, status, actual):
        with self.mutex, self.db as db:
            db.execute("BEGIN IMMEDIATE")
            self.permits.pop(identity, None)
            row = db.execute(
                "SELECT reserved FROM calls WHERE id=? AND status='pending'", (encode(identity),)
            ).fetchone()
            if not row or (actual is not None and (type(actual) is not int or actual < 0)):
                raise ValueError("Invalid settlement")
            if actual is not None and actual > row[0]:
                status = "overrun"
            if status == "ok" and actual is None:
                status = "uncertain"
            charge = actual if status == "ok" else max(row[0], actual or 0)
            db.execute(
                "UPDATE calls SET status=?,accounted=?,ended=?,actual=? WHERE id=?",
                (status, charge, now(), actual, encode(identity)),
            )
            if status != "ok":
                db.execute("UPDATE policy SET halt=?", (status,))
            return status

    def recover(self):
        with self.mutex, self.db as db:
            self.permits.clear()
            if db.execute("SELECT 1 FROM calls WHERE status='pending'").fetchone():
                db.execute("UPDATE calls SET status='uncertain' WHERE status='pending'")
                db.execute("UPDATE policy SET halt='uncertain'")

    def recent(self):
        from datetime import UTC, datetime, timedelta

        since = (datetime.now(UTC) - timedelta(seconds=60)).isoformat()
        return self.db.execute("SELECT tokens FROM calls WHERE ended>=?", (since,)).fetchall()
