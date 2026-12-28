"""Calibrate H7 arm D in fresh V12 workers or replay its private SQLite proof."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median

from experiments.full_application_rl.v13.local_generation_v3 import (
    decode,
    digest,
    encode,
    h5_discovery,
    h7_trials,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_performance as perf
from tools.lg3_h_report import _pool

ROOT = Path("results/full-application-rl/v13/local-generation-v3")
OUTPUT = ROOT / "h-v7" / "performance" / "v4-isolated"
STREAM = "7d6b53d04c14edba0844c4fbf45055242e5b5d9a0b6ec6b4a47bba97c4ea0335"
TASK = "16c96bbfc7a1a094dddbd77eadd0d1db84d649f7af6fc8b27321236089917424"


def plan():
    rows, meta = _pool(ROOT / "h-v5" / "pool1")
    row = rows[2031]
    require(
        meta["stream"] == STREAM and row["candidate_index"] == 2032 and row["task_id"] == TASK,
        "different history",
    )
    task = h5_discovery.hydrate(row)
    source = task["source"]
    require(
        source["parent_commit"] == row["parent"] and source["fix_commit"] == row["fix"],
        "invalid RRCache ancestry",
    )

    def package(tree):
        return {
            p: raw
            for p, raw in tree.items()
            if p.startswith("src/cachetools/") and p.endswith(".py")
        }

    starter = package(task["starter_files"])
    reference = package(task["reference_files"])
    require(starter.keys() == reference.keys() and len(starter) == 5, "changed source boundary")
    variants = perf.controls(starter, reference)
    args = [*source["acceptance_test_paths"], "test_h7_rr.py"]
    suite = {p: raw for p, raw in task["reference_files"].items() if p.startswith("tests/")}
    suite["test_h7_rr.py"] = perf.CHECKS
    manifest = dict(
        origin=row["origin"],
        stream=STREAM,
        candidate_index=2032,
        historical_task=TASK,
        source=source,
        args=args,
        tests_root=perf.tree(suite),
        image=perf.sandbox.image_id(),
        worker=digest(perf.WORKER.encode()),
        controls={k: perf.tree(v) for k, v in variants.items()},
        policy=[
            digest(Path(p).read_bytes()) for p in (__file__, perf.__file__, perf.sandbox.__file__)
        ],
        timeout=perf.TIMEOUT,
        pairs=perf.PAIRS,
        cells=list(perf.CELLS),
        seed=perf.SEED,
    )
    return dict(manifest=manifest, controls=variants, suite=suite, args=args)


def _proof(db, setup):
    config = db.execute("SELECT body FROM config").fetchall()
    require(config == [(encode(setup["manifest"]),)], "changed performance policy")
    runs = {}
    seen = set()
    for batch, role, body, checksum in db.execute("SELECT batch,role,body,checksum FROM runs"):
        require(digest(body) == checksum, "damaged control")
        row = decode(body)
        require(
            role in perf.CONTROLS
            and batch in (1, 2)
            and row["tree_root"] == perf.tree(setup["controls"][role])
            and row["run_id"] == key("h7-rr-run", {k: v for k, v in row.items() if k != "run_id"})
            and row["run_id"] not in seen
            and row["elapsed_ns"] > 0,
            "changed or repeated physical control",
        )
        seen.add(row["run_id"])
        runs[batch, role] = row
    need(len(runs) == 2 * len(perf.CONTROLS), "incomplete calibration")
    inventory = runs[1, "reference"]["native"]["collected"]
    need(
        all(not runs[b, "reference"]["native"]["failed"] for b in (1, 2)),
        "reference failed correctness checks",
    )
    need(
        all(any(n.startswith(p + "::") for n in inventory) for p in setup["args"]),
        "missing native suite",
    )
    budgets = perf.limits([runs[b, "reference"]["cells"] for b in (1, 2)])
    medians = {}
    for role, expected in perf.CONTROLS.items():
        medians[role] = []
        results = []
        for batch in (1, 2):
            row = runs[batch, role]
            result = perf.evaluate(row["native"], row["cells"], inventory, budgets)
            results.append(result)
            if expected == "wrong":
                need(
                    not all(result["checks"].values()) and result["cost"] == "na",
                    "wrong answer accepted",
                )
            else:
                need(
                    all(result["checks"].values())
                    and set(result["outcomes"].values()) == {expected},
                    f"{role} did not separate in every cell",
                )
                medians[role].append(
                    {c: median(perf.samples(r["samples_ns"])) for c, r in row["cells"].items()}
                )
        need(results[0] == results[1], "inconsistent controls")
    proof = key("h7-rr-proof", [setup["manifest"], sorted(seen)])
    prompt = perf.TICKET + "\n\n" + perf.cost_ticket(budgets)
    summary = dict(
        task_id=key("h7-rr-task", [proof, prompt]),
        proof=proof,
        origin=setup["manifest"]["origin"],
        candidate_index=setup["manifest"]["candidate_index"],
        executions=len(seen),
        states=perf.CONTROLS,
        limits_ns=budgets,
        medians_ns=medians,
        collected=len(inventory),
        pairs=perf.PAIRS,
        rounds=perf.ROUNDS,
        samples_per_cell=perf.RUNS,
        image=setup["manifest"]["image"],
    )
    return summary, inventory


def prepare(output=OUTPUT):
    """Reserve a fresh edition before dispatch. Never overwrite a prior attempt."""
    setup = plan()
    output = Path(output)
    output.mkdir(parents=True, mode=0o700, exist_ok=True)
    path = output / "proof.sqlite"
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE config(body BLOB NOT NULL);
            CREATE TABLE runs(batch INTEGER,role TEXT,body BLOB,checksum TEXT,
                              PRIMARY KEY(batch,role));
            CREATE TABLE admission(body BLOB NOT NULL);
        """)
        with db:
            db.execute("INSERT INTO config VALUES(?)", (encode(setup["manifest"]),))
        for batch in (1, 2):
            roles = list(perf.CONTROLS)
            for role in roles if batch == 1 else reversed(roles):
                row = perf.measure(setup, setup["controls"][role])
                raw = encode(row)
                with db:
                    db.execute("INSERT INTO runs VALUES(?,?,?,?)", (batch, role, raw, digest(raw)))
        summary, _ = _proof(db, setup)
        with db:
            db.execute("INSERT INTO admission VALUES(?)", (encode(summary),))
    with (output / "report.json").open("xb") as report:
        report.write(encode(summary))
    return summary


def _load(output):
    setup = plan()
    path = Path(output) / "proof.sqlite"
    need(path.is_file() and not path.is_symlink(), "missing proof")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        summary, inventory = _proof(db, setup)
        require(
            db.execute("SELECT body FROM admission").fetchall() == [(encode(summary),)],
            "changed admission",
        )
    require((path.parent / "report.json").read_bytes() == encode(summary), "changed export")
    return setup, summary, inventory


def replay(output=OUTPUT):
    """Recompute the decision from source and physical receipts. No Docker dispatch."""
    return _load(output)[1]


def public(output=OUTPUT):
    setup, summary, _ = _load(output)
    return dict(
        task_id=summary["task_id"],
        files=setup["controls"]["starter"],
        prompt=perf.TICKET + "\n\n" + perf.cost_ticket(summary["limits_ns"]),
    )


def _grade(setup, summary, inventory, files):
    raw = perf.measure(setup, files)
    result = perf.evaluate(raw["native"], raw["cells"], inventory, summary["limits_ns"])
    times = {
        c: median(perf.samples(v["samples_ns"]))
        for c, v in raw["cells"].items()
        if result["cost"] != "na"
    }
    ratios = {c: int(4_000_000 * t // summary["limits_ns"][c]) for c, t in times.items()}
    return dict(raw, **result, task_id=summary["task_id"], expert_ratio_ppm=ratios)


def grade(output, files):
    """Return a fresh private receipt. The trial ledger persists submission receipts."""
    return _grade(*_load(output), files)


def case(output=OUTPUT):
    """The single-ticket D adapter for the shared two-grade trial harness."""
    setup, summary, inventory = _load(output)

    def run(stage, files, arm):
        require(stage == 1 and arm == "D", "RRCache optimization only")
        return _grade(setup, summary, inventory, files)

    return h7_trials.Case(
        summary["origin"],
        summary["task_id"],
        "random replacement",
        setup["controls"]["starter"],
        [perf.TICKET],
        run,
        cost=perf.cost_ticket(summary["limits_ns"]),
        grader_id=summary["proof"],
        kind="performance",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    print(json.dumps((replay if args.replay else prepare)(args.output), indent=2, sort_keys=True))
