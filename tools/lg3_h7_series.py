"""Offline chain controls and read-only H7 trial case access. No solver execution."""

import argparse
import json
import sqlite3
import time
from collections import Counter
from contextlib import closing
from functools import partial
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    decode,
    digest,
    encode,
    h7_feature,
    h7_series,
    h7_trials,
    need,
    require,
)
from tools.lg3_h7 import STREAM
from tools.lg3_h7_feature import create_tables, run_controls
from tools.lg3_h_report import _pool

ROOT = Path("results/full-application-rl/v13/local-generation-v3")
DISCOVERY = ROOT / "h-v7/discovery/private.json"
DATABASE = ROOT / "h-v7/series/proof.sqlite"
PROJECTION = ROOT / "h-v7/projection/scan.json"
LINKED_DATABASE = DATABASE.parent / "linked/proof.sqlite"


def inputs():
    rows, metadata = _pool(ROOT / "h-v5/pool1")
    require(metadata["stream"] == STREAM, "unknown profile stream")
    return rows, decode(DISCOVERY.read_bytes())


def _prove(db, plan):
    task_id = plan["public"]["task_id"]
    attempt = db.execute(
        "INSERT INTO attempts(task_id,manifest,started_ns) VALUES(?,?,?)",
        (task_id, encode(plan["manifest"]), time.time_ns()),
    ).lastrowid
    db.commit()

    def record(batch, stage, role, run):
        with db:
            db.execute(
                "INSERT INTO runs VALUES(?,?,?,?,?,?)",
                (attempt, batch, stage, role, run["run_id"], encode(run)),
            )

    proofs = [run_controls(plan, partial(record, batch)) for batch in (1, 2)]
    h7_series.verify(plan, proofs)
    body = encode(proofs)
    with db:
        db.execute("INSERT INTO admissions VALUES(?,?,?,?)", (task_id, attempt, body, digest(body)))


def _registered(db):
    return {
        task: decode(raw)["indices"]
        for task, raw in db.execute(
            "SELECT a.task_id,t.manifest FROM admissions a JOIN attempts t ON a.attempt=t.attempt"
        )
    }


def _load(db, queue):
    """Never dispatch an obsolete edition or a result missing its original receipts."""
    registered = _registered(db)
    rows = {r["indices"]: r for r in queue if r["status"] == "nominated"}
    require(len(registered) == db.execute("SELECT count(*) FROM admissions").fetchone()[0])
    claimed = set()
    for task, indices in sorted(registered.items(), key=lambda pair: pair[1]):
        ids = tuple(indices)
        require(ids in rows and ids not in claimed, "unregistered or duplicate admission")
        claimed.add(ids)
        plan = h7_series.prepare(rows[ids])
        require(plan["public"]["task_id"] == task, "changed series edition")
        yield plan, h7_feature.read_admission(db, task)


def _queue(linked):
    rows, census = inputs()
    if linked:
        return h7_series.linked_queue(rows, census, PROJECTION.read_bytes())
    return h7_series.queue(rows, census)


def _cases(database, linked):
    need(database.is_file(), "missing series ledger")
    queue = _queue(linked)
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return [h7_series.case(plan, proofs) for plan, proofs in _load(db, queue)]


def linked_cases() -> list[h7_trials.Case]:
    """Only the separately proved single-module nominations."""
    return _cases(LINKED_DATABASE, True)


def cases(*, include_linked=True) -> list[h7_trials.Case]:
    """Preserve the original series order and append verified linked cases."""
    result = _cases(DATABASE, False)
    if include_linked and LINKED_DATABASE.is_file():
        result.extend(linked_cases())
    return result


def batch(*, replay=False, only=None, linked=False):
    queue = _queue(linked)
    database = LINKED_DATABASE if linked else DATABASE
    chosen = [r for r in queue if r["status"] == "nominated"]
    require(only is None or only in {r["indices"][0] for r in chosen}, "unknown nomination")
    if replay:
        need(database.is_file(), "no controls to replay")
        connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    else:
        database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        connection = sqlite3.connect(database)
    with closing(connection) as db:
        executed = 0
        if not replay:
            create_tables(db)
            db.execute("CREATE TABLE IF NOT EXISTS holds (indices BLOB, reason TEXT, ts INTEGER)")
            done = {tuple(ids) for ids in _registered(db).values()}
            for item in chosen:
                ids = item["indices"]
                if ids in done or (only is not None and ids[0] != only):
                    continue
                try:
                    plan = h7_series.prepare(item)
                    _prove(db, plan)
                    executed += 1
                except (Hold, OSError, ValueError) as exc:
                    with db:
                        db.execute(
                            "INSERT INTO holds VALUES(?,?,?)",
                            (
                                encode(list(ids)),
                                type(exc).__name__ + ": " + str(exc)[:240],
                                time.time_ns(),
                            ),
                        )
        summaries = []
        admitted = set()
        for plan, proofs in _load(db, queue):
            summaries.append(h7_series.verify(plan, proofs))
            admitted.add(tuple(plan["manifest"]["indices"]))
        holds = [
            (tuple(decode(ids)), reason)
            for ids, reason in db.execute("SELECT indices,reason FROM holds ORDER BY rowid")
        ]
        dispositions = Counter(row["status"] for row in queue if row["status"] != "nominated")
        for item in chosen:
            ids = item["indices"]
            state = (
                "admitted" if ids in admitted else "held" if ids in dict(holds) else "unverified"
            )
            dispositions[state] += 1
        return dict(
            chains=len(queue),
            dispositions=dict(dispositions),
            new_admissions=executed,
            series=summaries,
            holds=len(holds),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--linked", action="store_true", help="use the linked projection ledger")
    parser.add_argument("--only", type=int, help="restrict fresh controls to one starting index")
    args = parser.parse_args()
    print(json.dumps(batch(**vars(args)), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
