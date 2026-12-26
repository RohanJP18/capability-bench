"""Separate five-draw diagnostic for the two-file attrs repair. No pilot authority."""

import argparse
import json
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Reject,
    agent_runner,
    digest,
    encode,
    h5_study,
    h5_validation,
    key,
    require,
)
from tools import lg3_h_attrs as attrs
from tools import lg3_h_contracts as contracts
from tools import lg3_h_environment as environment
from tools import lg3_h_v5 as cli
from tools import lg3_h_wrapper as wrapper
from tools import lg3_h_wrapper_report as grading


def prepare(private, cache, evidence):
    controls = attrs.run(private, cache, evidence, True)
    result = controls["result"]
    require(
        result["state"] == "verified_controls" and result["tier"] == "advanced",
        "controls unavailable",
    )
    item = attrs.spec()
    task, _, checks, _ = h5_study.prepare(
        item, private, replace(contracts.PROTOCOL, design=attrs.design)
    )
    task = environment.support(task, cache)
    public = h5_validation.public_task(task, item["request"], result["tier"])
    plan = dict(
        scope="diagnostic",
        draws=5,
        policy=h5_study.POLICY,
        task_id=attrs.TASK,
        limits=public["source"]["limits"],
        prompt=public["prompt"],
        edition=result["edition"],
        controls=controls["receipts"],
        tests=h5_validation.suite_id(task, checks),
        tree=h5_validation._tree_root(public["starter_files"], public["starter_modes"]),
        protocol=[
            digest(Path(p).read_bytes())
            for p in (
                __file__,
                wrapper.__file__,
                grading.__file__,
                cli.__file__,
                agent_runner.__file__,
                h5_validation.__file__,
                grading._check_response.__code__.co_filename,
            )
        ],
    )
    return task, public, checks, dict(plan, plan_id=key("attrs-diagnostic", plan))


def launch(public, plan, root):
    cli.check_cli()
    root.mkdir(mode=0o700)
    h5_study.save(root / "plan.json", plan)
    with closing(sqlite3.connect(root / "jobs.sqlite")) as db:
        db.execute("CREATE TABLE jobs(draw INTEGER PRIMARY KEY,plan TEXT,body BLOB)")
        db.executemany(
            "INSERT INTO jobs VALUES(?,?,NULL)",
            [(k, plan["plan_id"]) for k in range(plan["draws"])],
        )
        db.commit()
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = [pool.submit(wrapper.launch, public, root, k) for k in range(plan["draws"])]
            for k, future in enumerate(futures):
                with db:
                    db.execute("UPDATE jobs SET body=? WHERE draw=?", (encode(future.result()), k))


def grade(task, checks, files, folder, seen, replay):
    inputs = task, {}, checks, {"grade": files}
    if not replay and not (folder / "grade.json").is_file():
        contracts.execute(inputs, folder)
    return contracts.read_controls({"task_id": task["task_id"]}, inputs, folder, seen)["grade"]


def run(private, cache, evidence, root, action):
    task, public, checks, plan = prepare(private, cache, evidence)
    if action == "launch":
        launch(public, plan, root)
    require(json.loads((root / "plan.json").read_bytes()) == plan, "different diagnostic")
    slots = grading.processes(root, plan)
    ref = json.loads((evidence / "first/mask3.json").read_bytes())
    seen = {}
    records = []
    for draw, elapsed, reason in slots:
        folder = root / str(draw)
        grades = []
        if not reason:
            try:
                files = cli._submission(task, public, folder / "source")
            except Reject:
                reason = "invalid_submission"
            else:
                grades = [
                    grade(task, checks, files, folder / label, seen, action == "replay")
                    for label in ("grade", "repeat")
                ]
                reason = grading.classify(ref, grades)
        records.append(
            dict(
                draw=draw,
                elapsed_ns=elapsed,
                reason=reason,
                failures=[len(g["failed"]) for g in grades],
            )
        )
    report = dict(
        scope="diagnostic",
        production_authorized=False,
        admitted=0,
        plan=plan["plan_id"],
        edition=plan["edition"],
        draws=len(records),
        grades=len(seen),
        receipts=key("attrs-grades", seen),
        attempts=records,
        outcomes=dict(Counter(r["reason"] for r in records)),
    )
    if action == "replay":
        require(json.loads((root / "report.json").read_bytes()) == report, "different grade report")
    else:
        h5_study.save(root / "report.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("launch", "finish", "replay"))
    for name in ("private", "cache", "evidence", "root"):
        parser.add_argument(name, type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
