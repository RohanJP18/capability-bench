"""Separate contract diagnostic for the retired query task. Never a pilot seat."""

import argparse
from collections import Counter
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    encode,
    h5_calibration,
    h5_validation,
    key,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h5_study as study
from experiments.full_application_rl.v13.local_generation_v3.assembly import _expected_limits
from tools.lg3_h_v5 import _CLARIFICATIONS, _json, check_cli, dispatch


def summarize(plan, attempts):
    rows, missing = h5_calibration._verified_rows(plan, attempts)
    return dict(
        phase="review",
        plan_id=plan["plan_id"],
        attempts=rows,
        missing=missing,
        outcomes=dict(Counter(row["reason"] for row in rows)),
        valid=sum(r["score"] is not None for r in rows),
    )


def prepare(private, folder):
    spec = next(s for s in h5_validation.catalog() if s["candidate_index"] == 2067)
    spec["request"] += "\n\n" + _CLARIFICATIONS[spec["origin"]]
    inputs = study.prepare(spec, private)
    task, _, checks, _ = inputs
    editions, seen = [], set()
    for name in ("review-a", "review-b"):
        path = folder / name
        if not path.exists():
            study.validate(spec, private, path)
        result = study._replay(spec, path, inputs)
        require(encode(result) == encode(_json(path / "validation.json")))
        proof = result["proof"]
        for c in [*proof["masks"], proof["alternative"], *proof["shortcuts"]]:
            require(c["run_id"] not in seen, "duplicate control")
            seen.add(c["run_id"])
        editions.append(result["edition"])
    require(encode(editions[0]) == encode(editions[1]), "different review editions")
    edition = editions[0]
    tid = edition["task_id"]
    plan_id = key("h6-review", [edition["edition_id"], study.POLICY, 5])
    slots = []
    for draw in range(1, 6):
        slot = dict(
            phase="review",
            plan_id=plan_id,
            task_id=tid,
            edition_id=edition["edition_id"],
            tier=edition["tier"],
            limits=_expected_limits(edition["tier"]),
            performance=False,
            draw=draw,
        )
        slots.append(dict(slot, slot_id=key("h5-slot", slot)))
    solver = h5_validation.public_task(task, spec["request"], edition["tier"])
    require(solver["prompt"] == edition["prompt"])
    reference = _json(folder / "review-a" / "mask3.json")
    return dict(plan_id=plan_id, policy=study.POLICY, pilot=None, slots=slots), {
        tid: (task, solver, checks, reference, None)
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    check_cli()
    args.folder.mkdir(parents=True, exist_ok=True)
    plan, packages = prepare(args.private, args.folder)
    result = dispatch(plan, packages, args.folder / "review", 5, summarize=summarize)
    print(result["outcomes"])
