"""Unscored development runs on one newly recovered async wrapper repair."""

import argparse
import shutil
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    agent_runner,
    digest,
    encode,
    h5_discovery,
    h5_study,
    h5_validation,
    key,
    require,
)
from tools import lg3_h_native as native
from tools import lg3_h_runtime as runtime
from tools import lg3_h_v5 as cli
from tools.lg3_h_report import _pool

INDEX = 4419
TICKET = (
    "Two async wrappers can share a reader/writer lock. Closing one wrapper currently "
    "interferes with other users. Fix ownership and shutdown for both the SQLite and soft "
    "implementations, including AsyncReadWriteLock and AsyncSoftReadWriteLock. Preserve "
    "the public API, timeouts, context-manager behavior, cross-task exclusion and ordinary "
    "synchronous "
    "semantics.\n\nAcquisitions through different wrappers by the same task may nest. "
    "Closing either wrapper should end all and only its own levels, regardless of which "
    "wrapper entered first. A competing writer must remain excluded until the last "
    "remaining reader or writer is done. Preserve holds through other wrappers and "
    "synchronous readers of the same singleton. Release through a wrapper with no level "
    "when the task holds via a different wrapper must raise RuntimeError containing "
    '"through this wrapper". Forced release through an unused wrapper must leave the '
    "others "
    "alone.\n\nRespect a synchronous close or forced release of the shared backend. The next "
    "read after a forced release must actually reacquire. A stale release must raise "
    'RuntimeError containing "not held by this task". Repeated close and cleanup after the '
    "backend has ended should be "
    "safe.\n\nRefuse new acquisitions as soon as close starts, even if close later fails. "
    'Closed SQLite locks must raise sqlite3.ProgrammingError containing "closed database" '
    'and closed soft locks must raise RuntimeError containing "has been closed". Keep '
    "another live wrapper usable during shutdown. Settle operations already in flight, "
    "including when cancellation arrives during close. Do not leak a hold, leave waiters "
    "stuck or hide backend errors. Keep these guarantees for owned locks and shared "
    "singletons where applicable."
)


def prepare(pool, cache):
    rows, manifest = _pool(pool)
    row = next(r for r in rows if r["candidate_index"] == INDEX)
    require(row["origin"] == "tox-dev/filelock" and len(row["production_paths"]) == 4)
    task = h5_discovery.hydrate(row)
    public = h5_validation.public_task(task, TICKET, "advanced")
    public["prompt"] = public["prompt"].replace(
        "the upstream suite and additional contract cases", "the upstream suite"
    )
    task, identity = runtime.prepare_task(row, task, cache)
    plan = dict(
        scope="diagnostic",
        index=INDEX,
        task_id=task["task_id"],
        environment=identity,
        profile=manifest["stream"],
        policy=h5_study.POLICY,
        draws=5,
        prompt=public["prompt"],
        limits=public["source"]["limits"],
        tree=h5_validation._tree_root(public["starter_files"], public["starter_modes"]),
        tests=h5_validation.suite_id(task, {}),
        protocol=[
            digest(Path(p).read_bytes())
            for p in (
                __file__,
                native.__file__,
                runtime.__file__,
                agent_runner.__file__,
                cli.__file__,
            )
        ],
    )
    return task, public, dict(plan, plan_id=key("h-wrapper", plan))


def launch(public, root, draw):
    dest = root / str(draw)
    dest.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="wrapper-agent-") as tmp:
        workspace = Path(tmp).resolve() / "source"
        result = agent_runner.run_source_codex_diagnostic(
            public, str(workspace), policy=h5_study.POLICY
        )
        h5_study.save(dest / "process.json", result)
        for field in ("events_path", "stderr_path", "response_path"):
            p = Path(result[field])
            if p.is_file():
                shutil.copyfile(p, dest / p.name)
        shutil.copytree(workspace, dest / "source", symlinks=True)
    return result


def run(pool, cache, root):
    cli.check_cli()
    task, public, plan = prepare(pool, cache)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    h5_study.save(root / "plan.json", plan)
    with closing(sqlite3.connect(root / "jobs.sqlite")) as db:
        db.execute("CREATE TABLE jobs(draw INTEGER PRIMARY KEY,plan TEXT,body BLOB)")
        db.executemany(
            "INSERT INTO jobs VALUES(?,?,NULL)", [(i, plan["plan_id"]) for i in range(5)]
        )
        db.commit()
        with ThreadPoolExecutor(max_workers=5) as pool:
            jobs = {i: pool.submit(launch, public, root, i) for i in range(5)}
            for draw, job in jobs.items():
                result = job.result()
                with db:
                    db.execute("UPDATE jobs SET body=? WHERE draw=?", (encode(result), draw))
                print(draw, result["exit_code"], result["elapsed_ns"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pool", "cache", "root"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
