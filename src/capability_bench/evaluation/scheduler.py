"""Single coordinator for legacy catalogs or checked M7-A manifests."""

import asyncio
import hashlib
import json
import random
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from pathlib import Path
from typing import Literal

from pydantic import Field

from ..families.commitments import Action, Episode, diagnose, observe, step
from ..families.constraints import parse_object
from ..probes import Ordered, verify
from ..randomness import digest
from ..schemas import Record
from .adapters import Failure, Mock, Model, Reply, request_body
from .ledger import Ledger
from .rate_limiter import Window
from .result_store import encode
from .validation import eligible


class ScopedDeadline(Failure):
    """Explicitly distinguish ADR-026 failure origins without trusting external strings."""

    def __init__(self, diagnostic):
        super().__init__()
        if diagnostic in (
            "transport_request_timeout",
            "transport_wrapper_timeout",
            "scheduler_timeout",
        ):
            self.diagnostic = diagnostic


class Limits(Record):
    workers: int = Field(default=5, ge=1, le=64)
    concurrency: int = Field(default=2, ge=1, le=64)
    queue: int = Field(default=16, ge=1, le=500)
    rpm: int = Field(default=60000, ge=1)
    tpm: int = Field(default=1000000000, ge=1)
    requests: int = Field(default=20000, ge=1, le=20000)
    budget: int = Field(default=0, ge=0, le=8000000000)
    retries: int = Field(default=0, ge=0, le=2)
    timeout: float = Field(default=120, gt=0, le=120, allow_inf_nan=False)
    repeats: int = Field(default=1, ge=1, le=20)
    mode: Literal["static", "interactive"] = "static"


def stream(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        yield db.execute("SELECT hash FROM manifest").fetchone()[0]
        yield from eligible(db)


class Writer:
    """Bound the executor queue with credits and await every durable acknowledgement."""

    def __init__(self, pool, limit, metrics):
        self.pool = pool
        self.credits = asyncio.Semaphore(limit)
        self.metrics = metrics
        self.depth = 0

    async def call(self, fn, *args):
        async with self.credits:
            self.depth += 1
            self.metrics["writer_peak"] = max(self.depth, self.metrics["writer_peak"])
            start = time.perf_counter()
            try:
                return await asyncio.get_running_loop().run_in_executor(self.pool, fn, *args)
            finally:
                self.depth -= 1
                self.metrics["writer_wait_s"] += time.perf_counter() - start


def interactive_prompt(data, s):
    return encode(
        {
            "instructions": "Allocate one resource to each project in "
            "order using eligibility, no reuse. All attempts count. Completion "
            "is automatic. Return one JSON object with name allocate and string "
            "resource, or name observe, finish or undo_last. Undo is LIFO when "
            "enabled. Invalid actions leave assignments unchanged.",
            "observation": observe(data, s),
        }
    )


class Engine:
    def __init__(self, writer, db, client, limits, window, sleep, jitter, metrics):
        self.w, self.db, self.client = writer, db, client
        self.limits, self.window = limits, window
        self.sleep, self.jitter = sleep, jitter
        self.slots = asyncio.Semaphore(limits.concurrency)
        self.stop = False
        self.metrics = metrics
        self.active = 0

    async def request(self, key, turn, prompt, model):
        size = len(prompt.encode()) + 1024
        if size > 64000:
            raise Failure("input_limit")
        tokens = size + model.output
        campaign = self.db.campaign
        scoped = getattr(campaign, "fault_tolerant", False)
        binding = None
        if campaign:
            binding = (model.name, hashlib.sha256(request_body(prompt, model)).digest())
        for i in range(self.limits.retries + 1):
            identity = (key, turn, i)
            async with self.slots:
                async with self.window.lock:
                    if self.stop:
                        raise Failure("halted")
                    await self.window.wait(tokens)
                    if self.stop or not await self.w.call(
                        self.db.admit, identity, tokens, model.reserve(size), binding
                    ):
                        self.stop = True
                        raise Failure("halted")
                    if self.stop:
                        await self.w.call(self.db.reconcile, identity, "cancelled", None, 0, 0)
                        raise Failure("halted")
                    self.window.record(tokens)
                start = time.perf_counter()
                self.active += 1
                self.metrics["active_peak"] = max(self.metrics["active_peak"], self.active)
                reply = actual = None
                delay = 0
                detail = None
                try:
                    async with asyncio.timeout(self.limits.timeout):
                        scope = (
                            campaign.dispatch(identity, model.name) if campaign else nullcontext()
                        )
                        with scope:
                            reply = await self.client.generate(prompt, model)
                    if not isinstance(reply, Reply):
                        reply = None
                        raise Failure()
                    if reply.model != model.name:
                        raise Failure("identity")
                    actual = reply.inputs * model.input_price + reply.outputs * model.output_price
                    if reply.inputs > size or reply.outputs > model.output:
                        raise Failure("overrun")
                    status = "ok"
                except Failure as exc:
                    status = (
                        exc.kind
                        if exc.kind in ("auth", "unsupported", "safe_retry", "identity", "overrun")
                        else "uncertain"
                    )
                    delay = exc.delay
                    detail = exc.diagnostic
                except TimeoutError:
                    status = "uncertain"
                    detail = "scheduler_timeout" if scoped else "request_timeout"
                except Exception:
                    status = "uncertain"
                finally:
                    self.active -= 1
                isolated = (
                    scoped
                    and status == "uncertain"
                    and detail == "transport_request_timeout"
                    and campaign.worker_phase(identity) is not None
                )
                if status != "ok" and (scoped or status != "safe_retry") and not isolated:
                    self.stop = True
                status = await self.w.call(
                    self.db.reconcile, identity, status, reply, actual, time.perf_counter() - start
                )
            if status == "ok":
                return reply
            if status != "safe_retry" or i == self.limits.retries:
                if (
                    scoped
                    and status == "uncertain"
                    and detail
                    in (
                        "transport_request_timeout",
                        "transport_wrapper_timeout",
                        "scheduler_timeout",
                    )
                ):
                    raise ScopedDeadline(detail)
                raise Failure(status, diagnostic=detail)
            pause = max(delay, min(30, 2**i + self.jitter()))
            if not 0 <= pause <= 30:
                raise Failure("retry_delay")
            await self.sleep(pause)
        raise AssertionError

    async def run_one(self, t, model, descriptor):
        key = digest(descriptor)
        if not await self.w.call(self.db.reserve, key, descriptor):
            self.metrics["skipped"] += 1
            return
        start = time.perf_counter()
        events = []
        s = Episode()
        reward = None
        try:
            interactive = self.limits.mode == "interactive"
            while True:
                if interactive:
                    prompt = interactive_prompt(t.data, s)
                else:
                    prompt = t.prompt_bytes().decode()
                if not events and "position" in descriptor:
                    if hashlib.sha256(prompt.encode()).hexdigest() != descriptor["prompt"]:
                        raise ValueError("Changed public projection")
                event = {"prompt": prompt}
                if self.db.campaign:
                    event["body_sha256"] = hashlib.sha256(request_body(prompt, model)).hexdigest()
                events.append(event)
                reply = await self.request(key, len(events) - 1, prompt, model)
                event["response"] = reply
                if reply.finish == "refusal":
                    status, reason, reward = "completed", "refusal", 0
                    break
                if reply.finish == "length":
                    status, reason, reward = "completed", "truncated", 0
                    break
                if not interactive:
                    verify_start = time.perf_counter()
                    if getattr(self.db.campaign, "discovery_v2", False):
                        from discovery_d5.tasks import grade

                        result = grade(t, reply.text)
                    else:
                        result = verify(t.data, reply.text)
                    event["verify_s"] = time.perf_counter() - verify_start
                    event["verification"] = result
                    reward = result.reward
                    reason = (
                        "success"
                        if reward
                        else ("format" if not result.format_valid else ",".join(result.violations))
                    )
                    if "order" in result.violations and not {
                        "missing",
                        "extra",
                        "format",
                    }.intersection(result.violations):
                        reason = (
                            "json_order" if len(result.violations) == 1 else "order_and_constraints"
                        )
                    elif reason == "value":
                        reason = "state_mismatch"
                    status = "completed"
                    break
                try:
                    action = Action.model_validate(parse_object(reply.text))
                except (ValueError, RecursionError):
                    action = Action(name="allocate")
                    event["malformed"] = True
                s = step(t.data, s, action)
                if not s.terminal and len(s.stack) < len(t.data.graph.projects):
                    g = t.data.graph
                    event["local_dead_end"] = not bool(
                        set(dict(g.eligibility)[g.projects[len(s.stack)]]) - set(s.stack)
                    )
                elif s.terminal == "blocked":
                    event["local_dead_end"] = True
                event["error"] = s.error
                if s.terminal:
                    verify_start = time.perf_counter()
                    replay, diagnostic = diagnose(t.data, s.history)
                    event["diagnostic"] = diagnostic
                    if replay != s:
                        raise ValueError("Transition mismatch")
                    if s.terminal == "success":
                        plan = dict(zip(t.data.graph.projects, s.stack, strict=True))
                        if not verify(t.data, json.dumps(plan)).reward:
                            raise ValueError("Final verification failed")
                    event["verify_s"] = time.perf_counter() - verify_start
                    status, reason, reward = "completed", s.terminal, int(s.terminal == "success")
                    break
        except Failure as exc:
            status = (
                "uncertain" if exc.kind in ("uncertain", "identity", "overrun") else "failed_infra"
            )
            reason = exc.kind
            if events:
                events[-1]["failure_code"] = exc.diagnostic
                if getattr(self.db.campaign, "fault_tolerant", False):
                    phase = self.db.campaign.worker_phase((key, 0, 0))
                    if phase:
                        events[-1]["transport_phase"] = phase
        except (sqlite3.Error, OSError):
            raise
        except Exception as exc:
            status, reason, reward = "invalid_task", type(exc).__name__, None
            self.stop = True
        if descriptor.get("variant") == "smoke" and reward != 1:
            self.stop = True
        await self.w.call(
            self.db.finish, key, status, reward, reason, events, time.perf_counter() - start
        )
        self.metrics["finalized"] += 1
        if getattr(self.db.campaign, "fault_tolerant", False):
            if status == "uncertain" and not self.stop:
                self.stop = await self.w.call(self.db.acknowledge_timeout, key)
            elif status != "completed":
                self.stop = True


def run_protocol(experiment, manifest, models, limits, source, batch, live):
    protocol = dict(
        experiment=experiment,
        manifest=manifest,
        models=models,
        limits=limits,
        source=source,
        stage="mock",
        version="scheduler-1",
        grader="quality-v2",
    )
    if batch:
        protocol.update(
            plan=batch.manifest,
            version="scheduler-m7a",
            stage=batch.recipe.stage if live else "mock",
            target=batch.recipe.stage,
        )
    return protocol


async def evaluate(
    catalog: Path,
    path: Path,
    models: tuple[Model, ...],
    limits: Limits,
    *,
    client=None,
    sleep=asyncio.sleep,
    jitter=random.random,
    window=None,
    source="development",
    experiment="mock-v1",
    batch=None,
    campaign=None,
):
    if window and (window.rpm != limits.rpm or window.tpm != limits.tpm):
        raise ValueError("Quota mismatch")
    if not models or len(set(models)) != len(models):
        raise ValueError("Distinct models required")
    expanded = getattr(campaign, "discovery_v2", False)
    if expanded:
        from discovery_d5.continuation import TailCampaign, tail_limits
        from discovery_d5.policy import DiscoveryCampaign, stage_limits

        expected = tail_limits() if isinstance(campaign, TailCampaign) else stage_limits()
        if not isinstance(campaign, DiscoveryCampaign) or limits != expected:
            raise ValueError("Unapproved campaign extension")
    if (
        not expanded
        and any(not m.name.startswith("mock-") for m in models)
        and (
            (limits.requests > 162 and (campaign or not isinstance(client, Mock)))
            or not limits.budget
            or client is None
        )
    ):
        raise ValueError("Invalid simulation budget")
    start = time.perf_counter()
    metrics = dict(
        writer_peak=0, writer_wait_s=0.0, active_peak=0, pending_peak=0, skipped=0, finalized=0
    )
    pending = asyncio.Queue(maxsize=limits.queue)
    loop = asyncio.get_running_loop()
    if campaign and (
        not batch
        or limits.workers != 1
        or limits.concurrency != 1
        or limits.retries
        or client is None
    ):
        raise ValueError("Campaign requires serialized manifest execution")
    if batch:
        if expanded and isinstance(campaign, TailCampaign):
            from discovery_d5.continuation import compile_tail as compile_batch
        elif expanded:
            from discovery_d5.tasks import compile_inventory as compile_batch
        else:
            from ..design import compile_batch

        checked = await asyncio.to_thread(compile_batch, batch.recipe, batch.tasks)
        if (
            checked != batch
            or batch.manifest["mode"] != limits.mode
            or (limits.repeats != batch.manifest["repeats"])
        ):
            raise ValueError("Manifest mismatch")
    source_iter = stream(catalog) if not batch else iter(())
    with ThreadPoolExecutor(1) as reader, ThreadPoolExecutor(1) as pool:

        async def fetch():
            return await loop.run_in_executor(reader, next, source_iter, None)

        w = Writer(pool, limits.queue, metrics)
        db = None
        try:
            manifest = batch.fingerprint if batch else await fetch()
            planned = []
            continuation = getattr(campaign, "continuation", None)
            if continuation:
                if source != continuation.revision:
                    raise ValueError("Unapproved continuation source")
                metrics.update(
                    continuation_source=source,
                    scope=continuation.scope,
                    continuation_approval=campaign.continuation_approval,
                    excluded=list(campaign.excluded),
                )
                # Retain the scientific descriptor. Telemetry records the executing revision.
                source = continuation.spec.source
            protocol = run_protocol(
                experiment,
                manifest,
                models,
                limits,
                source,
                batch,
                bool(continuation) or campaign and getattr(campaign, "scope", None) != "simulation",
            )
            if batch:
                planned = list(batch.jobs(models, protocol))
                ids = {digest(desc) for _, _, desc in planned}
                if (
                    len(ids) != batch.manifest["jobs"]
                    or len(ids) != len(planned)
                    or len(ids) > limits.requests
                ):
                    raise ValueError("Planned workload mismatch")
                if campaign:
                    if getattr(campaign, "successor", None):
                        campaign.start(
                            batch.recipe.stage,
                            digest(protocol),
                            manifest=manifest,
                            planned=planned,
                            protocol=protocol,
                        )
                    elif batch.recipe.stage == "planning_pilot":
                        campaign.start(batch.recipe.stage, digest(protocol), manifest=manifest)
                    else:
                        campaign.start(batch.recipe.stage, digest(protocol))
            if continuation:
                metrics["skipped"] = campaign.resumed_at
                planned = planned[campaign.resumed_at :]
            opening = asyncio.create_task(w.call(Ledger, path, protocol, campaign))
            try:
                db = await asyncio.shield(opening)
            except asyncio.CancelledError:
                db = await opening
                raise
            engine = Engine(
                w,
                db,
                client or Mock(),
                limits,
                window or Window(limits.rpm, limits.tpm),
                sleep,
                jitter,
                metrics,
            )
            engine.stop = bool((await w.call(db.state))[2])
            recent = await w.call(db.recent)

            async def produce():
                for item in planned:
                    if engine.stop:
                        break
                    await pending.put(item)
                    metrics["pending_peak"] = max(metrics["pending_peak"], pending.qsize())
                while not batch and not engine.stop and (t := await fetch()) is not None:
                    if limits.mode == "interactive" and not isinstance(t.data, Ordered):
                        continue
                    for i in range(limits.repeats):
                        for m in models:
                            if engine.stop:
                                break
                            desc = dict(
                                protocol=digest(protocol),
                                task=t.task_hash,
                                prompt=hashlib.sha256(t.prompt_bytes()).hexdigest(),
                                model=m,
                                attempt=i,
                                cell=t.config.id,
                                family=t.data.kind,
                                lineage=t.lineage_id,
                            )
                            await pending.put((t, m, desc))
                            metrics["pending_peak"] = max(metrics["pending_peak"], pending.qsize())
                for _ in range(limits.workers):
                    await pending.put(None)

            async def worker():
                while (item := await pending.get()) is not None:
                    if expanded and not engine.stop:
                        index = metrics["finalized"] + metrics["skipped"]
                        if not await w.call(campaign.can_schedule, index):
                            engine.stop = True
                    if not engine.stop:
                        await engine.run_one(*item)

            for (tokens,) in recent:
                engine.window.record(tokens)
            async with asyncio.TaskGroup() as group:
                group.create_task(produce())
                for _ in range(limits.workers):
                    group.create_task(worker())
            if batch:
                metrics["planned"] = batch.manifest["jobs"]
                metrics["unexecuted"] = (
                    metrics["planned"] - metrics["skipped"] - metrics["finalized"]
                )
            metrics["state"] = await w.call(db.state)
            metrics["elapsed_s"] = time.perf_counter() - start
            await w.call(db.stats, metrics)
            return metrics
        finally:
            if db:
                try:
                    await w.call(db.recover)
                finally:
                    await w.call(db.close)
            if not batch:
                await loop.run_in_executor(reader, source_iter.close)
