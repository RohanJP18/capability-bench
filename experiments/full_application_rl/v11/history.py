"""Independent V11 audit of sealed V9 and V10 policy attempts. No policy inference."""

import hashlib
import inspect
import json
import sqlite3
import subprocess
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
from functools import cache
from pathlib import Path

from experiments.coding_rl_v2 import harness, package

from .. import core, evidence, replay, runtime, sandbox
from ..core import digest, raw
from ..generation import factory
from ..replay import require
from ..store import Ledger
from ..v9 import audit, trial
from ..v9 import evaluate as nine
from ..v10 import evaluate as ten
from ..v10 import reconstruct, sampler

ROOT = core.ROOT / "v11" / "history"

# Diagnostic only. Parse *inside the container*, never import student code on the host.
# Keep the original child, I/O, privilege drop, limits and strict comparison unchanged.
SYNTAX = """
for k,v in payload['files'].items():
    try:
        compile(v, k, 'exec')
    except (SyntaxError, ValueError, OverflowError, RecursionError):
        print(k, file=sys.stderr, flush=True)
"""
SUPERVISOR = runtime.SUPERVISOR.replace("def limit():", SYNTAX + "\ndef limit():")


@contextmanager
def archive(root):
    path = (root / "jobs.sqlite").resolve()
    wal = path.with_name(path.name + "-wal")

    def quiescent():
        require(not wal.exists() or wal.stat().st_size == 0, "nonempty WAL")

    quiescent()
    # Reuse only seal verification and reading. Ledger.__init__ would write.
    source = Ledger.__new__(Ledger)
    source.db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    with source:
        require(source.db.execute("pragma integrity_check").fetchone() == ("ok",), "sqlite")
        yield source
        quiescent()


@contextmanager
def store(root=ROOT):
    with Ledger(root) as ledger:
        db = ledger.db
        db.executescript("""
        CREATE TABLE IF NOT EXISTS states(
            id TEXT PRIMARY KEY, identity TEXT NOT NULL, task TEXT NOT NULL,
            files TEXT NOT NULL, priority INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS episodes(id TEXT PRIMARY KEY, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS controls(mask INTEGER PRIMARY KEY, data TEXT NOT NULL);
        """)
        with db:
            yield db


def states(task, record, turns, setup):
    """Every distinct transition, starting *after* any injected public events."""
    e = (
        sampler.begin(task, 0, setup, None)
        if setup
        else trial.Episode(factory.expose(task), 0, None, turns)
    )
    yield 0, e.files
    for i, event in enumerate(record["log"], 1):
        replay.advance(e, event)
        if event["status"] == "edited":
            yield i, e.files
    require(record["snapshot"] == digest(e.files), "final snapshot drift")


@cache
def comparator():
    return digest(
        [
            hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
            for m in (runtime, sandbox, harness, package)
        ]
        + [inspect.getsource(verdict)]
    )


def identity(task, files):
    return dict(
        version="history-1",
        task=task["id"],
        private=digest(task),
        snapshot=digest(files),
        panel=digest(task["cases"]),
        oracle=digest(task["expected"]),
        image=sandbox.IMAGE,
        flags=sandbox.flags(),
        supervisor=digest(SUPERVISOR),
        comparator=comparator(),
    )


def grade_id(db, task, files, priority=0):
    key = identity(task, files)
    name = digest(key)
    db.execute(
        """INSERT INTO states VALUES(?,?,?,?,?) ON CONFLICT(id)
           DO UPDATE SET priority=min(priority,excluded.priority)""",
        (name, raw(key), task["id"], raw(files), priority),
    )
    return name


def masks():
    t = factory.get("scheduling", 7)
    for mask in range(8):
        files = factory.apply(t, mask)
        lines = {}
        faults = []
        for name, good, bad, _ in t["edits"]:
            line = files[name].splitlines()[t["files"][name].splitlines().index(good)]
            lines[name] = line.strip()
            if line == bad:
                faults.append(name)
        yield dict(mask=mask, faults=faults, lines=lines)


def verdict(code, stdout, expected):
    reason = runtime.classify(code)
    if reason != "executed":
        return dict(
            exit=code, reason=reason, reward=None if reason == "infrastructure" else 0, cases=None
        )
    text = stdout.decode("utf8") if sandbox.valid(stdout) else ""
    passed = sandbox.score(expected, text)
    lines = text.removesuffix("\n").split("\n")
    cases = (
        [sandbox.score([answer], line) for answer, line in zip(expected, lines, strict=True)]
        if len(lines) == len(expected)
        else None
    )
    return dict(exit=code, reason="pass" if passed else "mismatch", reward=passed, cases=cases)


def add(db, version, cfg, task, record, vote, policy_hash, setup=None, late=None):
    frames = dict(states(task, record, cfg["turns"], setup))
    starter = grade_id(db, task, factory.apply(task, 7))
    first = grade_id(db, task, frames[0])
    final = grade_id(db, task, frames[max(frames)])
    current = first
    log = []
    for i, event in enumerate(record["log"], 1):
        if i in frames:
            current = grade_id(db, task, frames[i], 1)
        # Source records remain authoritative for public observations and completions.
        log.append(
            dict(
                step=i,
                state=current,
                status=event["status"],
                command=event["action"],
                feedback=event["output"] if event["status"] == "invalid" else None,
                observed=digest(event["output"]),
                complete=event["complete"],
                tokens=event["generated"],
                before=event["before"],
                after=event["after"],
            )
        )
    require(current == final, "lost transition")
    row = dict(
        id=version + "/" + record["id"],
        version=version,
        job=cfg["job"],
        policy=cfg["policy"],
        policy_hash=policy_hash,
        panel=cfg.get("panel", cfg.get("phase")),
        rng=cfg["rng"],
        turns=cfg["turns"],
        grammar=cfg["grammar"],
        seconds=cfg["seconds"],
        task=task["id"],
        split=task["split"],
        family=task["family"],
        starter=starter,
        initial=first,
        final=final,
        terminal=record["reason"],
        official=vote,
        submitted=record["submitted"],
        log=log,
        tokens=record["tokens"],
        trace=digest(record),
        setup=digest(setup) if setup else None,
        late_tokens=late["generated"] if late else 0,
        snapshot=record["snapshot"],
        changed=sorted(k for k in frames[0] if frames[0][k] != frames[max(frames)][k]),
    )
    db.execute("INSERT OR IGNORE INTO episodes VALUES (?,?)", (row["id"], raw(row)))
    require(
        db.execute("SELECT data FROM episodes WHERE id=?", (row["id"],)).fetchone() == (raw(row),),
        "episode drift",
    )


def training(db, src, policies):
    roster = src.get("roster")["rl"]
    require(len(roster) == 6, "sampling roster")
    for seed in (17, 29, 43):
        policy = f"sft-{seed}"
        for j, meta in enumerate(roster):
            job = f"group-{seed}-{j}"
            group = src.get(job)
            t = factory.get(meta["family"], meta["index"])
            rows = group["group"]
            require(
                group["private"] == meta["private"] == digest(t)
                and t["split"] == "train"
                and len(rows) == 4,
                "group mismatch",
            )
            rng = 430000 + seed * 1000 + 32 * j
            evidence.config(
                src,
                job,
                dict(
                    task=t["id"],
                    sha=policies[policy],
                    rng=rng,
                    lock=src.get("training-lock")["lock"],
                ),
            )
            cfg = dict(
                job=job,
                policy=policy,
                phase="sample",
                rng=rng,
                turns=12,
                grammar=False,
                seconds=300,
            )
            for i, row in enumerate(rows):
                require(
                    row["id"] == f"{job}-{i}" and row["policy"] == policies[policy],
                    "training identity",
                )
                slots = [sum(len(r["log"]) > k for r in rows[:i]) for k in range(len(row["log"]))]
                audit.check_training_row(t, row, rng, slots, None)
                vote = row.get("grade", dict(reason=row["reason"], reward=row["reward"]))
                add(db, "v9", cfg, t, row, vote, policies[policy])


def stage(db, version):
    root = core.ROOT / version
    with archive(root) as src:
        seals = dict(src.db.execute("SELECT name,seal FROM runs ORDER BY name"))
        require(
            digest(seals) == json.loads((root / "analysis.json").read_bytes())["ledger"],
            "source ledger mismatch",
        )
        lock = src.get("eval-lock")
        require(lock == json.loads((root / "evaluation-lock.json").read_bytes()), "lock drift")
        if version == "v9":
            training(db, src, lock["policies"])
        results = []
        for cfg in lock["jobs"]:
            job = cfg["job"]
            evidence.config(src, job, dict(lock=digest(lock), job=cfg))
            data = src.get(job)
            results.append(digest(data))
            setups = {}
            if version == "v10":
                tasks = ten.checked_tasks(cfg, lock["tasks"])
                if cfg["panel"] == "challenge":
                    setups = {k: src.get("setup-" + k) for k in cfg["ids"]}
                    require(
                        all(digest(v) == lock["setups"][k] for k, v in setups.items()),
                        "challenge setup drift",
                    )
                episodes = reconstruct.rebuild(cfg, tasks, setups, src.get, data)
            else:
                tasks = nine.tasks(cfg)
                episodes = audit.rebuild(src, cfg, data, tasks, None)
            late = reconstruct.late_by_task(cfg, data["late"])
            for t, e, row in zip(tasks, episodes, data["rows"], strict=True):
                record, vote = row["trial"], row["verdict"]
                require(
                    row["task"] == t["id"]
                    and lock["tasks"][t["id"]] == digest(t)
                    and row["link"] == digest([record, vote]),
                    "evaluation link",
                )
                audit.outcome(t, e, vote, None)
                add(
                    db,
                    version,
                    cfg,
                    t,
                    record,
                    vote,
                    lock["policies"][cfg["policy"]],
                    setups.get(t["id"]),
                    late.get(t["id"]),
                )
        proof = (
            dict(jobs=len(results))
            if version == "v9"
            else dict(batches=len(results), lock=digest(lock))
        )
        require(
            src.get("evaluation-complete") == dict(**proof, results=digest(results)),
            "evaluation seal",
        )


@cache
def task_for(name):
    family, index = name.split("-")
    build = ten.quality.get if family in ten.quality.FAMILIES else factory.get
    return build(family, int(index))


def grade(item):
    key, name, serialized = item
    task = task_for(name)
    files = json.loads(serialized)
    core.validate(files)
    require(key == digest(identity(task, files)), "grade identity")
    payload = dict(files=files, data="".join(raw(q) + "\n" for q in task["cases"]))
    start = time.perf_counter()
    try:
        run = sandbox.launch(SUPERVISOR, payload)
    except (OSError, subprocess.SubprocessError) as exc:
        return dict(
            reward=None,
            reason="infrastructure",
            error=type(exc).__name__,
            elapsed=time.perf_counter() - start,
            syntax_errors=None,
            cases=None,
        )
    result = verdict(run.returncode, run.stdout, task["expected"])
    errors = run.stderr.decode("utf8", "replace").splitlines()
    result.update(
        elapsed=time.perf_counter() - start,
        syntax_errors=sorted(files.keys() & set(errors)) if result["reward"] is not None else None,
        output=hashlib.sha256(run.stdout).hexdigest(),
    )
    if name == "scheduling-007" and result["cases"]:
        result["actual"] = [json.loads(x) for x in run.stdout.decode().splitlines()]
    return result


def run(workers=3):
    require(1 <= workers <= 3, "worker budget")
    sandbox.ROOT = ROOT
    with store() as db:
        t = task_for("scheduling-007")
        for row in masks():
            row["state"] = grade_id(db, t, factory.apply(t, row["mask"]))
            db.execute("INSERT OR IGNORE INTO controls VALUES (?,?)", (row["mask"], raw(row)))
            require(
                db.execute("SELECT data FROM controls WHERE mask=?", (row["mask"],)).fetchone()
                == (raw(row),),
                "control drift",
            )
        for version in ("v9", "v10"):
            stage(db, version)
        require(db.execute("SELECT count(*) FROM episodes").fetchone()[0] == 529, "coverage")
    # Deterministic regrades may resume; interrupted claims are separately visible.
    with Ledger(ROOT) as out, ThreadPoolExecutor(max_workers=workers) as pool:
        db = out.db
        pending = db.execute(
            """SELECT id,task,files FROM states s WHERE NOT EXISTS
               (SELECT 1 FROM runs WHERE name='grade-'||s.id AND result IS NOT NULL)
               ORDER BY priority,rowid"""
        )
        jobs = {}
        count = 0
        start = time.perf_counter()
        print("Unique states", db.execute("SELECT count(*) FROM states").fetchone()[0], flush=True)
        while True:
            for key, name, files in pending.fetchmany(workers - len(jobs)):
                job = "grade-" + key
                if db.execute("SELECT 1 FROM runs WHERE name=?", (job,)).fetchone():
                    with db:
                        db.execute(
                            "UPDATE runs SET name=? WHERE name=? AND result IS NULL",
                            (f"interrupted-{time.time_ns()}-{key}", job),
                        )
                out.start(job, dict(id=key, task=name))
                jobs[pool.submit(grade, (key, name, files))] = job
            if not jobs:
                break
            done, _ = wait(jobs, return_when=FIRST_COMPLETED)
            for finished in done:
                result = finished.result()
                out.finish(jobs.pop(finished), result)
                count += 1
                if result["reward"] is None:
                    print("infrastructure failure", result, flush=True)
                if count % 50 == 0 or count <= 3:
                    print(count, round(time.perf_counter() - start, 2), "s", flush=True)
        print("Complete", count, round(time.perf_counter() - start, 2), "s", flush=True)


if __name__ == "__main__":
    run()
