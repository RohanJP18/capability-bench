"""Bounded second screen for the feature chains missing from the local mirror set."""

import json
import shutil
import sqlite3
import subprocess
import time
from collections import Counter
from contextlib import closing
from itertools import pairwise

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    decode,
    digest,
    encode,
    h5_validation,
    h7_feature,
    key,
    need,
    require,
)
from tools.lg3_h7 import ROOT, STREAM
from tools.lg3_h_profile import project_history
from tools.lg3_h_report import _pool


def nominate(rows, census):
    selected = []
    for position, indices in enumerate(census["chains"]):
        chain = [rows[i - 1] for i in indices]
        origin = chain[0]["origin"]
        if origin not in census["missing"]:
            continue
        require(all(r["origin"] == origin for r in chain), "cross-source feature")
        common = sorted(set.intersection(*(set(r["test_paths"]) for r in chain)))
        state = "pending"
        if not all(a["fix"] == b["parent"] for a, b in pairwise(chain)):
            state = "non_contiguous"
        elif not common:
            state = "no_common_test"
        selected.append(
            dict(
                position=position,
                indices=indices,
                origin=origin,
                state=state,
                commits=[r["fix"] for r in chain],
                tests=common,
            )
        )
    prefixes = {
        tuple(r["indices"][:k])
        for r in selected
        if r["state"] == "pending"
        for k in range(3, len(r["indices"]))
    }
    for r in selected:
        if tuple(r["indices"]) in prefixes:
            r["state"] = "prefix"
    return selected


def classify(reference, starter):
    if reference["exit_code"] or not reference["passed"] or reference["failed"]:
        return "reference_failed"
    if reference["collected"] != starter["collected"] or reference["passed"] != sorted(
        starter["passed"] + starter["failed"]
    ):
        return "inventory"
    if starter["failed"] != starter["call_failures"] or starter["exit_code"] not in (0, 1):
        return "noncall_failure"
    if starter["failed"] and starter["exit_code"] == 1:
        return "witness"
    return "unchanged"


def execute(inputs, tests):
    started = time.monotonic_ns()
    result = sandbox.run(inputs, h5_validation._WORKER, args=tests, timeout=90)
    raw = json.loads(result.rsplit("H5OUTPUT", 1)[-1])
    return dict(raw, started=started, elapsed=time.monotonic_ns() - started)


def check(item):
    results = []
    state = "native_sequence"
    try:
        chain = h7_feature.materialize(item["origin"], item["commits"], native=item["tests"])
        before = chain["starter_files"]
        for step in chain["stages"]:
            after = step["reference_files"]
            suite = step["native_files"]
            entry = {"commit": step["commit"]}
            results.append(entry)
            reference = execute(after | suite, item["tests"])
            entry["reference"] = reference
            if reference["exit_code"] or not reference["passed"]:
                state = "reference_failed"
                break
            prior = execute(before | suite, item["tests"])
            entry["starter"] = prior
            result = classify(reference, prior)
            if result != "witness":
                state = result
                break
            before = after
    except (
        ValueError,
        Hold,
        KeyError,
        sandbox.InfrastructureError,
        OSError,
        subprocess.TimeoutExpired,
    ) as exc:
        state = "unavailable"
        results.append({"error": str(exc)[:200]})
    return dict(stages=results, state=state)


def run(output):
    rows, metadata = _pool(ROOT / "h-v5" / "pool1")
    census = decode((ROOT / "h-v7" / "discovery" / "private.json").read_bytes())
    require(metadata["stream"] == STREAM and census["source_digest"] == key("h7-input", rows))
    require(
        key("h7-scan", census)
        == "8c3340bfbe88e18b7cc202c02750a74d20ef9c0511630652b30792d09cec5dfa",
        "different mirror coverage",
    )
    queue = nominate(rows, census)
    edition = key(
        "h7-recovery", [queue, sandbox.image_id(), digest(h5_validation._WORKER.encode())]
    )
    output.mkdir(exist_ok=True, mode=0o700, parents=True)
    with closing(sqlite3.connect(output / "recovery.sqlite")) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY,edition TEXT,"
            "body BLOB,checksum TEXT)"
        )
        seen = {}
        for i, record_id, body, checksum in db.execute("SELECT * FROM records"):
            require(record_id == edition and digest(body) == checksum, "different recovery run")
            seen[i] = decode(body)
        for item in queue:
            pos = item["position"]
            if pos in seen:
                require(seen[pos]["nomination"] == item, "changed nomination")
                continue
            outcome = dict(state=item["state"], stages=[])
            if item["state"] == "pending":
                spec = next(s for s in sources.H_SOURCE_POOL if s["origin"] == item["origin"])
                need(shutil.disk_usage(output).free >= 500 << 20, "recovery scratch space")
                with project_history(spec, True):
                    outcome = check(item)
            record = dict(nomination=item, **outcome)
            body = encode(record)
            with db:
                db.execute(
                    "INSERT INTO records VALUES(?,?,?,?)", (pos, edition, body, digest(body))
                )
            print(pos, item["origin"], outcome["state"], flush=True)
            seen[pos] = record
        require(set(seen) == {r["position"] for r in queue})
    return dict(
        positions=len(queue),
        outcomes=dict(Counter(r["state"] for r in seen.values())),
        evidence=key("h7-observations", [seen[i] for i in sorted(seen)]),
        admitted=0,
    )


if __name__ == "__main__":
    print(json.dumps(run(ROOT / "h-v7" / "recovery"), indent=2))
