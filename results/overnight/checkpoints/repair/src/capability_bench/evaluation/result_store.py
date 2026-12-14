"""Single local writer. All writes end before control returns to the caller."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from ..randomness import canonical_json, digest
from ..schemas import OracleResult, Protocol, RolloutJob, RolloutRecord, TaskSpec, ValidationReport

DDL = """
CREATE TABLE IF NOT EXISTS tasks(
 task_hash TEXT PRIMARY KEY NOT NULL, task_id TEXT NOT NULL UNIQUE,
 family TEXT NOT NULL, seed TEXT NOT NULL, canonical_json TEXT NOT NULL,
 validation_status TEXT NOT NULL CHECK(validation_status IN ('accepted','rejected','quarantined')),
 validation_json TEXT NOT NULL, oracle_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS experiments(
 experiment_id TEXT PRIMARY KEY NOT NULL, protocol_hash TEXT NOT NULL, protocol_json TEXT NOT NULL,
 provenance_json TEXT NOT NULL, started_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(
 rollout_id TEXT PRIMARY KEY NOT NULL, experiment_id TEXT NOT NULL REFERENCES experiments,
 task_hash TEXT NOT NULL REFERENCES tasks, model_config_hash TEXT NOT NULL,
 attempt_index INTEGER NOT NULL,
 job_json TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN
 ('running','completed','failed_infra','invalid_task')),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, retry_count INTEGER NOT NULL DEFAULT 0,
 UNIQUE(rollout_id,status));
CREATE INDEX IF NOT EXISTS by_status ON jobs(experiment_id,status);
CREATE INDEX IF NOT EXISTS by_model ON jobs(experiment_id,task_hash,model_config_hash);
CREATE TABLE IF NOT EXISTS results(
 rollout_id TEXT PRIMARY KEY NOT NULL, status TEXT NOT NULL,
 success INTEGER, reward INTEGER, prompt_json TEXT NOT NULL, response_json TEXT,
 diagnostics_json TEXT NOT NULL, reason TEXT NOT NULL, record_json TEXT NOT NULL,
 response_hash TEXT, ended_at TEXT NOT NULL, cost INTEGER NOT NULL CHECK(cost=0),
 FOREIGN KEY(rollout_id,status) REFERENCES jobs(rollout_id,status) DEFERRABLE INITIALLY DEFERRED,
 CHECK((status='completed' AND reward IS NOT NULL AND success IS NOT NULL
 AND reward IN (0,1) AND success=reward AND response_json IS NOT NULL)
 OR (status IN ('failed_infra','invalid_task') AND success IS NULL AND reward IS NULL)));
CREATE TABLE IF NOT EXISTS request_attempts(
 rollout_id TEXT NOT NULL REFERENCES jobs, turn_index INTEGER NOT NULL,
 physical_attempt_index INTEGER NOT NULL, started_at TEXT NOT NULL, ended_at TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('ok','failed_infra')),
 PRIMARY KEY(rollout_id,turn_index,physical_attempt_index));
PRAGMA user_version=1;
"""


def now() -> str:
    return datetime.now(UTC).isoformat()


def encode(value) -> str:
    return canonical_json(value).decode()


class SQLiteResultStore:
    def __init__(self, path: Path, *, readonly: bool = False):
        if not readonly:
            path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(
            path.resolve().as_uri() + ("?mode=ro" if readonly else "?mode=rwc"), uri=True, timeout=5
        )
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version != 1 and (
                readonly or version or self.db.execute("SELECT 1 FROM sqlite_master").fetchone()
            ):
                raise ValueError("Unsupported database schema")
            if not readonly:
                if self.db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                    raise RuntimeError("WAL unavailable")
                self.db.execute("PRAGMA synchronous=FULL")
                if not version:
                    self.db.executescript("BEGIN;" + DDL + "COMMIT;")
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def put_task(
        self,
        task: TaskSpec,
        oracle: OracleResult,
        report: ValidationReport,
        protocol: Protocol,
        provenance: dict,
    ):
        identity = (
            task.task_hash,
            task.task_id,
            task.family,
            str(task.seed),
            encode(task),
            report.status,
            encode(report),
        )
        exp = (
            protocol.config.experiment_id,
            digest(protocol),
            encode(protocol),
            encode(provenance),
        )
        with self.db:
            self.db.execute(
                "INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(task_hash) DO NOTHING",
                (*identity, encode(oracle)),
            )
            row = self.db.execute(
                "SELECT * FROM tasks WHERE task_hash=?", (task.task_hash,)
            ).fetchone()
            previous = OracleResult.model_validate_json(row[-1])
            if row[:-1] != identity or previous.model_dump(
                exclude={"elapsed_s"}
            ) != oracle.model_dump(exclude={"elapsed_s"}):
                raise ValueError("Immutable task conflict")
            self.db.execute(
                "INSERT INTO experiments VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING", (*exp, now())
            )
            saved = self.db.execute(
                "SELECT * FROM experiments WHERE experiment_id=?", (exp[0],)
            ).fetchone()
            if saved[:-1] != exp:
                raise ValueError("Immutable experiment conflict")

    def reserve_job(self, job: RolloutJob) -> bool:
        stamp = now()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute(
                """SELECT j.job_json,j.status,r.status FROM jobs j
               LEFT JOIN results r USING(rollout_id) WHERE j.rollout_id=?""",
                (job.rollout_id,),
            ).fetchone()
            if row:
                if row[0] != encode(job):
                    raise ValueError("Conflicting job identity")
                if row[1:] == ("completed", "completed"):
                    return False
                raise RuntimeError(f"Unfinished or conflicting job {job.rollout_id}: {row[1:]}")
            saved = self.db.execute(
                """SELECT t.validation_status,e.protocol_hash FROM tasks t, experiments e
                 WHERE t.task_hash=? AND e.experiment_id=?""",
                (job.task_hash, job.experiment_id),
            ).fetchone()
            if saved != ("accepted", job.protocol_hash):
                raise ValueError("Task or protocol not accepted")
            self.db.execute(
                "INSERT INTO jobs VALUES(?,?,?,?,?,?,'running',?,?,0)",
                (
                    job.rollout_id,
                    job.experiment_id,
                    job.task_hash,
                    digest(job.model),
                    job.attempt_index,
                    encode(job),
                    stamp,
                    stamp,
                ),
            )
            return True

    def finalize_result(self, record: RolloutRecord):
        req = record.request
        key = record.rollout_id
        score = record.verification.reward if record.verification else None
        response = record.response
        with self.db:
            self.db.execute(
                "INSERT INTO request_attempts VALUES(?,?,?,?,?,?)",
                (key, req.turn, req.physical_index, req.started, req.ended, req.status),
            )
            self.db.execute(
                "INSERT INTO results VALUES(?,?,?,?,?,?,?,?,?,?,?,0)",
                (
                    key,
                    record.status,
                    score,
                    score,
                    encode(record.prompt),
                    encode(response) if response else None,
                    encode(record.verification),
                    record.reason,
                    encode(record),
                    digest(response) if response else None,
                    record.ended,
                ),
            )
            changed = self.db.execute(
                "UPDATE jobs SET status=?,updated_at=? WHERE rollout_id=? AND status='running'",
                (record.status, record.ended, key),
            )
            if changed.rowcount != 1:
                raise RuntimeError("Missing running job")

    def iter_scores(self, experiment_id: str):
        if not self.db.execute(
            "SELECT 1 FROM experiments WHERE experiment_id=?", (experiment_id,)
        ).fetchone():
            raise ValueError("Unknown experiment")
        yield from self.db.execute(
            """SELECT j.status,r.reward,coalesce(r.reason,'unfinished')
            FROM jobs j LEFT JOIN results r USING(rollout_id) WHERE experiment_id=?""",
            (experiment_id,),
        )
