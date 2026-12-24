"""Frozen discovery campaign for paired public-only script and no-change baseline."""

import ast
import json
import time
import uuid
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from .generation import checks, materialize, task_view, tree
from .sandbox import InfrastructureError, batch, native, public_tree
from .sources import REPOS, ROOT, dump, snapshot_id
from .verification import connect, expected, observe, read, replace, score

POLICY = Path(__file__).with_name("policy_worker.py")
BUDGET = 16


def validate_submission(scope, files):
    if set(files) != set(scope) or not scope:
        raise ValueError("scope violation")
    for text in files.values():
        if not isinstance(text, str) or len(text.encode()) > 600000:
            raise ValueError("oversize source")
        try:
            ast.parse(text)
        except (SyntaxError, RecursionError) as exc:
            raise ValueError("invalid submission") from exc


def select(rows, n):
    # All singletons first, then seed-ordered training pairs and a diagnostic held-out sample.
    def key(r):
        return snapshot_id(["v12-policy-1", r["id"]])

    singles = sorted((r for r in rows if len(r["functions"]) == 1), key=key)
    train = sorted((r for r in rows if len(r["functions"]) > 1 and r["split"] == "train"), key=key)
    other = sorted((r for r in rows if len(r["functions"]) > 1 and r["split"] != "train"), key=key)
    return (singles + other[:8] + train + other[8:])[:n]


def summarize(ids, attempts):
    pairs = defaultdict(dict)
    for a in attempts:
        k, p = a["task"], a["policy"]
        if p not in ("nop", "search") or k not in ids or p in pairs[k]:
            raise ValueError("unexpected attempt")
        if a["status"] == "graded":
            if a["reward"] not in (0, 1):
                raise ValueError("missing reward")
            pairs[k][p] = a["reward"]
        else:
            pairs[k][p] = None
    diffs = [
        v["search"] - v["nop"] for v in pairs.values() if len(v) == 2 and None not in v.values()
    ]
    return dict(
        selected=len(ids),
        completed=len(diffs),
        incomplete=len(ids) - len(diffs),
        wins=diffs.count(1),
        ties=diffs.count(0),
        losses=diffs.count(-1),
        mean_paired_delta=sum(diffs) / len(diffs) if diffs and len(diffs) == len(ids) else None,
    )


def start_tree(row):
    repo = row["repo"]
    files = tree(repo, row["origin"] == "historical")
    return public_tree({**files, **materialize(repo, row["edits"])})


def replay(row, events):
    """Rebuild observed edits without executing code from a trajectory on the host."""
    initial = start_tree(row)
    current = {p: initial[p].splitlines(True) for p in row["files"]}
    last = None
    for event in events:
        action = event["action"]
        args = event["arguments"]
        if action == "edit":
            p, i = args["path"], args["line"] - 1
            if p not in current or i < 0 or i >= len(current[p]) or "\n" in args["replacement"]:
                raise ValueError("bad action")
            last = p, i, current[p][i]
            current[p][i] = args["replacement"] + "\n"
        elif action == "restore":
            if last is None or last[:2] != (args["path"], args["line"] - 1):
                raise ValueError("invalid restore")
            p, i, original = last
            current[p][i] = original
            last = None
        elif action not in ("test", "read", "submit"):
            raise ValueError("unknown action")
    return {p: "".join(v) for p, v in current.items()}


def perform(row):
    start = time.perf_counter()
    prompt = task_view(row)
    files = start_tree(row)
    files["public.json"] = dump({"task": prompt, "budget": BUDGET})
    try:
        response = json.loads(batch(files, POLICY.read_text(encoding="utf8"), timeout=90))
        validate_submission(row["files"], response["files"])
        if replay(row, response["events"]) != response["files"]:
            raise ValueError("replay diverged")
        return {
            "status": "collected",
            "events": response["events"],
            "submission": snapshot_id(response["files"]),
            "seconds": time.perf_counter() - start,
        }
    except (InfrastructureError, ValueError, KeyError) as exc:
        return {
            "status": "infrastructure",
            "events": [],
            "error": type(exc).__name__,
            "seconds": time.perf_counter() - start,
        }


def bounded(executor, fn, rows):
    iterator = iter(rows)
    pending = {}
    while True:
        while len(pending) < 2:
            row = next(iterator, None)
            if row is None:
                break
            pending[executor.submit(fn, row)] = row
        if not pending:
            break
        for future in wait(pending, return_when=FIRST_COMPLETED).done:
            yield pending.pop(future), future.result()


def campaign(size=145):
    db = connect()
    rows = read(db, "partition")
    diversity = read(db, "diversity")["report"]
    if (
        snapshot_id(rows) != diversity["hash"]
        or diversity["input"] != read(db, "qualification")["run"]["manifest"]
    ):
        raise ValueError("partition provenance")
    if snapshot_id({k: checks(k) for k in REPOS}) != read(db, "qualification")["run"]["checks"]:
        raise ValueError("stale verifier")
    chosen = select(list(rows.values()), size)
    ids = [r["id"] for r in chosen]
    if not ids:
        raise ValueError("empty protocol")
    config = dict(
        partition=diversity["hash"],
        ids=ids,
        policies=["nop", "search"],
        budget=BUDGET,
        policy=snapshot_id(POLICY.read_text(encoding="utf8")),
        workers=2,
        grade="all behavior outputs and native regression sample",
        track="scripted_discovery",
    )
    protocol = snapshot_id(config)
    stage = "runs/" + protocol
    if not read(db, "protocol/" + protocol):
        replace(db, "protocol/" + protocol, {"frozen": config})
    (ROOT / "protocol.json").write_text(dump({**config, "id": protocol}))
    done = read(db, stage)
    print("frozen", protocol, len(chosen), "resume", len(done), flush=True)
    with ThreadPoolExecutor(2) as pool:
        for row, res in bounded(pool, perform, [r for r in chosen if r["id"] not in done]):
            i = row["id"]
            done[i] = dict(res, physical_id=uuid.uuid4().hex, task=i, protocol=protocol)
            with db:
                db.execute("INSERT INTO evidence VALUES (?,?,?)", (stage, i, dump(done[i])))
            if len(done) % 10 == 0 or res["status"] != "collected":
                print("collected", len(done), res["status"], res.get("error", ""), flush=True)
    grade_campaign(db, protocol, chosen, done)
    db.close()


def native_gate(item):
    repo, files = item
    base = tree(repo)
    output = native(repo, {**base, **files}, batch)
    reference = json.loads((ROOT / "baseline.json").read_text())[
        repo + ("-fixed" if REPOS[repo][2] else "")
    ]
    return {
        "pass": output["code"] == 0
        and output["passed"] == reference["passed"]
        and output["tests"] == reference["tests"],
        "failed": output["failed"],
        "count": len(output["passed"]),
        "evidence": snapshot_id(output),
    }


def grade_campaign(db, protocol, chosen, done):
    # The no-op is deterministic. Execute its actual source in the same grading protocol.
    groups = defaultdict(dict)
    for row in chosen:
        task = row["id"]
        repo = row["repo"]
        runrow = done[task]
        groups[repo][task + "/nop"] = materialize(repo, row["edits"])
        if runrow["status"] == "collected":
            files = replay(row, runrow["events"])
            if snapshot_id(files) != runrow["submission"]:
                raise ValueError("edited log")
            groups[repo][task + "/search"] = files
    observations = {}
    with ThreadPoolExecutor(2) as pool:
        for result in pool.map(lambda x: observe(*x), groups.items()):
            observations.update(result)
    requests = {}
    native_keys = {}
    attempts = {}
    for r in chosen:
        t, repo = r["id"], r["repo"]
        for policy in ("nop", "search"):
            key = t + "/" + policy
            script = policy == "search"
            record = dict(
                id=key,
                protocol=protocol,
                task=t,
                repo=repo,
                functions=r["functions"],
                split=r["split"],
                policy=policy,
                author="scripted",
                prompt=dump(task_view(r)),
                events=done[t]["events"] if script else [],
                status="infrastructure",
                reward=None,
            )
            attempts[key] = record
            if key not in observations:
                continue
            obs = observations[key]
            gold = expected(repo)
            record.update(
                status="graded", failed=sorted(k for k in gold if obs[k] != gold[k]), reward=0
            )
            if score(gold, obs, True):
                files = groups[repo][key]
                digest = snapshot_id([repo, {k: v for k, v in files.items() if v != tree(repo)[k]}])
                requests[digest] = (repo, files)
                native_keys[key] = digest
    with ThreadPoolExecutor(2) as pool:
        gates = dict(zip(requests, pool.map(native_gate, requests.values()), strict=True))
    for key, control in native_keys.items():
        a = attempts[key]
        a.update(native=control, reward=int(gates[control]["pass"]))
    ids = [r["id"] for r in chosen]
    stats = summarize(ids, list(attempts.values()))
    bysplit = {}
    for split in ("train", "development", "test"):
        subset = [r["id"] for r in chosen if r["split"] == split]
        bysplit[split] = summarize(subset, [a for a in attempts.values() if a["split"] == split])
    feedback = Counter(
        f
        for a in attempts.values()
        if a["policy"] == "search" and a["split"] == "train" and a["reward"] == 0
        for f in a["functions"]
    )
    report = dict(
        protocol=protocol,
        summary=stats,
        splits=bysplit,
        failed_training_task_membership=feedback,
        unique_native_checks=len(gates),
        seconds=sum(d["seconds"] for d in done.values()),
    )
    for stage, data in [
        ("grades", observations),
        ("native", gates),
        ("attempts", attempts),
        ("evaluation", {"result": report}),
    ]:
        replace(db, stage + "/" + protocol, data)
    (ROOT / "evaluation.json").write_text(dump(report))
    print(dump(report), flush=True)


if __name__ == "__main__":
    campaign()
