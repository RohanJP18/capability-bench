"""One fixed SQLAlchemy diagnostic. Only accept the independently replayed controls."""

import argparse
import json
from collections import Counter
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Reject,
    agent_runner,
    digest,
    h5_study,
    h5_validation,
    key,
    require,
)
from tools import lg3_h_attrs_diagnostic as diagnostic
from tools import lg3_h_sqlalchemy as sql
from tools import lg3_h_v5 as cli
from tools import lg3_h_wrapper_report as grading


def prepare(private, evidence):
    prepared = sql.prepare(private)
    item, (task, _, checks, _), _ = prepared
    controls = sql.verify(prepared, evidence, True)
    verified = controls["result"]
    require(
        verified["state"] == "verified_controls" and verified["tier"] == "advanced",
        "missing advanced proof",
    )
    public = h5_validation.public_task(task, item["request"], verified["tier"])
    plan = dict(
        scope="diagnostic",
        policy=h5_study.POLICY,
        draws=5,
        task_id=sql.TASK,
        limits=public["source"]["limits"],
        prompt=public["prompt"],
        controls=controls["receipts"],
        edition=verified["edition"],
        tree=h5_validation._tree_root(public["starter_files"], public["starter_modes"]),
        tests=h5_validation.suite_id(task, checks),
        protocol=[
            digest(Path(f).read_bytes())
            for f in (
                __file__,
                diagnostic.__file__,
                cli.__file__,
                grading.__file__,
                diagnostic.wrapper.__file__,
                agent_runner.__file__,
                grading._check_response.__code__.co_filename,
            )
        ],
    )
    return dict(plan, plan_id=key("sqlalchemy-diagnostic", plan)), task, public, checks


def run(private, evidence, root, action):
    plan, task, public, checks = prepare(private, evidence)
    if action == "launch":
        diagnostic.launch(public, plan, root)
    require(json.loads((root / "plan.json").read_bytes()) == plan, "plan mismatch")
    slots = grading.processes(root, plan)
    baseline = json.loads((evidence / "first/mask3.json").read_bytes())
    seen = {}
    attempts = []
    for draw, elapsed, reason in slots:
        folder = root / str(draw)
        grades = []
        if reason is None:
            try:
                files = cli._submission(task, public, folder / "source")
            except Reject:
                reason = "invalid_submission"
            else:
                grades = [
                    diagnostic.grade(task, checks, files, folder / label, seen, action == "replay")
                    for label in ("grade", "repeat")
                ]
                reason = grading.classify(baseline, grades)
        attempts.append(
            dict(
                draw=draw,
                elapsed_ns=elapsed,
                reason=reason,
                failures=[len(g["failed"]) for g in grades],
            )
        )
    report = dict(
        scope="diagnostic",
        admitted=0,
        production_authorized=False,
        plan=plan["plan_id"],
        edition=plan["edition"],
        draws=len(attempts),
        attempts=attempts,
        grades=len(seen),
        receipts=key("sqlalchemy-grades", seen),
        outcomes=dict(Counter(a["reason"] for a in attempts)),
    )
    if action == "replay":
        require(json.loads((root / "report.json").read_bytes()) == report, "different grade report")
    else:
        h5_study.save(root / "report.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("launch", "finish", "replay"))
    for name in ("private", "evidence", "root"):
        parser.add_argument(name, type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), sort_keys=True))
