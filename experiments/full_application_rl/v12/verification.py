"""Trusted discovery workers emit observations only. All expectations stay on host."""

import json
import sqlite3
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from .generation import CONTRACTS, candidate, checks, compose, materialize, singles, tree
from .sandbox import InfrastructureError, batch, native
from .sources import REPOS, ROOT, dump, snapshot_id

WORKER = r"""
import sys, re, importlib, json, signal, resource, contextlib, io, traceback
from pathlib import Path
plan=json.loads(Path("jobs.json").read_text())
def probe():
    importlib.invalidate_caches()
    result={}
    for key,(module,expr) in plan["cases"].items():
        m=importlib.import_module(module)
        try:
            value=repr(eval(expr,{"m":m}))
            result[key]=re.sub(r"(<list_iterator object at )0x[0-9a-f]+>",r"\1ADDRESS>",
                               value)[:1024]
        except Exception as exc:
            result[key]="!"+type(exc).__name__
    return result
clean={name:Path(name).read_text() for name in plan["scope"]}
for job,edits in plan["edits"].items():
    text=clean.copy()
    for name,start,stop,lines in edits:
        content=text[name].splitlines(True)
        content[start:stop]=lines
        text[name]=''.join(content)
    for name,body in text.items():
        Path(name).write_text(body)
    pid=os.fork()
    if not pid:
        try:
            resource.setrlimit(resource.RLIMIT_AS,(256<<20,256<<20))
            signal.alarm(6)
            with contextlib.redirect_stdout(io.StringIO()):
                result=probe()
            print(json.dumps([job,result]),flush=True)
            os._exit(0)
        except BaseException:
            traceback.print_exc()
            os._exit(1)
    if os.waitpid(pid,0)[1]!=0:raise RuntimeError("worker failure "+job)
"""


def delta(orig, changed):
    edits = []
    for name, new in changed.items():
        a, b = orig[name].splitlines(True), new.splitlines(True)
        start = 0
        while start < min(len(a), len(b)) and a[start] == b[start]:
            start += 1
        i, j = len(a), len(b)
        while i > start and j > start and a[i - 1] == b[j - 1]:
            i -= 1
            j -= 1
        if start != i or start != j:
            edits.append((name, start, i, b[start:j]))
    return edits


def expected(repo):
    return {k: v[2] for k, v in checks(repo).items()}


def observe(repo, states):
    """Only caller-generated edits. Never route external submissions through this fast path."""
    base = tree(repo)
    plan = {
        "cases": {k: v[:2] for k, v in checks(repo).items()},
        "scope": sorted({p for files in states.values() for p in files}),
        "edits": {i: delta(base, files) for i, files in states.items()},
    }
    text = batch({**base, "jobs.json": dump(plan)}, WORKER, timeout=240)
    observations = dict(json.loads(line) for line in text.splitlines())
    if observations.keys() != states.keys():
        raise InfrastructureError("missing job result")
    for obs in observations.values():
        score(expected(repo), obs, True)
    return observations


def score(gold, observed, native_ok):
    if not gold or gold.keys() != observed.keys() or type(native_ok) is not bool:
        raise InfrastructureError("incomplete verifier")
    return int(observed == gold and native_ok)


def assess(gold, observed, functions):
    score(gold, observed, True)
    failed = sorted(k for k in gold if gold[k] != observed[k])
    passed = sorted(set(gold) - set(failed))
    visible = {}
    for key in functions:
        matches = [int(k.split("/")[1]) for k in failed if k.startswith(key + "/")]
        if len(matches) < 2:
            return None
        visible[key] = min(matches)
    hidden = [k for k in failed if k not in {f"{key}/{i}" for key, i in visible.items()}]
    if not passed or not hidden:
        return None
    return dict(failed=failed, visible=visible, fail_to_pass=hidden, pass_to_pass=passed)


def connect():
    ROOT.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(ROOT / "discovery.sqlite3", timeout=30)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute(
        "CREATE TABLE IF NOT EXISTS evidence (stage TEXT, id TEXT, "
        "body TEXT NOT NULL, PRIMARY KEY(stage,id))"
    )
    return db


def replace(db, stage, records):
    with db:
        db.execute("DELETE FROM evidence WHERE stage=?", (stage,))
        db.executemany(
            "INSERT INTO evidence VALUES (?,?,?)", ((stage, k, dump(v)) for k, v in records.items())
        )


def read(db, stage):
    return {
        k: json.loads(text)
        for k, text in db.execute(
            "SELECT id,body FROM evidence WHERE stage=? ORDER BY id", (stage,)
        )
    }


def repeated(repo, states):
    first = observe(repo, states)
    second = observe(repo, states)
    if first != second:
        raise InfrastructureError(f"{repo} nonreproducible observations")
    return first


def single_controls(repo):
    rows = {r["id"]: r for r in singles() if r["repo"] == repo}
    states = {i: materialize(repo, r["edits"]) for i, r in rows.items()}
    states["reference"] = {}
    for key, c in CONTRACTS.items():
        if c.repo == repo:
            states["alternate:" + key] = materialize(repo, {key: c.alternate})
    observations = repeated(repo, states)
    gold = expected(repo)
    mismatch = {
        k: (v, observations["reference"][k])
        for k, v in gold.items()
        if observations["reference"][k] != v
    }
    if mismatch:
        raise ValueError((repo, "literal oracle mismatch", mismatch))
    failures = [k for k, o in observations.items() if k.startswith("alternate:") and o != gold]
    if failures:
        raise ValueError(("alternate", failures))
    results = {}
    for i, row in rows.items():
        result = assess(gold, observations[i], row["functions"])
        results[i] = {
            **row,
            **(result or {}),
            "status": "profiled" if result else "insufficient_witnesses",
        }
    for i, row in results.items():
        if row["status"] != "profiled":
            continue
        others = [
            j
            for j, other in results.items()
            if row["functions"] == other["functions"]
            and other["status"] == "profiled"
            and observations[j] != observations[i]
            and any(observations[j][k] != gold[k] for k in row["fail_to_pass"])
        ]
        if not others:
            row["status"] = "no_distinct_negative"
            continue
        row.update(
            status="qualified",
            negative=sorted(others)[0],
            alternate="alternate:" + row["functions"][0],
            repeats=2,
        )
    return repo, results, observations


def paired_controls(item):
    repo, rows = item
    states = {r["id"]: materialize(repo, r["edits"]) for r in rows}
    for r in rows:
        alt = {k: CONTRACTS[k].alternate for k in r["functions"]}
        r["alternate"] = "alternate:" + snapshot_id(alt)
        if r["alternate"] not in states:
            states[r["alternate"]] = materialize(repo, alt)
    obs = repeated(repo, states)
    gold = expected(repo)
    for r in rows:
        outcome = assess(gold, obs[r["id"]], r["functions"])
        r["status"] = "composition_failed"
        if outcome and obs[r["alternate"]] == gold and set(r["union"]) == set(outcome["failed"]):
            r.update(**outcome, status="qualified", negative=r["parents"], repeats=2)
    return repo, {r["id"]: r for r in rows}, obs


def historical(repo):
    path = REPOS[repo][3]
    parent = tree(repo, True)
    fixed = tree(repo)
    bad = native(repo, {**parent, path: fixed[path]}, batch)
    good = json.loads((ROOT / "baseline.json").read_text())[repo + "-fixed"]
    if (
        len(bad["failed"]) != 1
        or not set(bad["failed"]) <= set(good["passed"])
        or set(bad["passed"] + bad["failed"]) != set(good["passed"])
    ):
        raise InfrastructureError("historical regression failed to reproduce")
    return repo, dict(
        parent=REPOS[repo][1],
        fix=REPOS[repo][2],
        fail_to_pass=bad["failed"],
        pass_to_pass=bad["passed"],
    )


def qualify(limit=500):
    start = time.perf_counter()
    db = connect()
    rows = {}
    evidence = {}
    baseline = json.loads((ROOT / "baseline.json").read_text())
    for repo in REPOS:
        rec = baseline[repo + ("-fixed" if REPOS[repo][2] else "")]
        if rec["tree"] != snapshot_id(tree(repo)) or rec["code"] or rec["repeat"] < 2:
            raise InfrastructureError("invalid baseline")
    with ThreadPoolExecutor(2) as pool:
        for repo, entries, obs in pool.map(single_controls, REPOS):
            print(
                repo,
                "singles",
                sum(r["status"] == "qualified" for r in entries.values()),
                flush=True,
            )
            rows.update(entries)
            evidence.update({repo + "/" + k: v for k, v in obs.items()})
        groups = defaultdict(list)
        for a, b in compose([r for r in rows.values() if r["status"] == "qualified"], limit):
            r = candidate({**a["edits"], **b["edits"]}, (a["id"], b["id"]))
            r["union"] = sorted(set(a["failed"] + b["failed"]))
            groups[r["repo"]].append(r)
        for repo, entries, obs in pool.map(paired_controls, groups.items()):
            print(
                repo,
                "compounds",
                sum(r["status"] == "qualified" for r in entries.values()),
                flush=True,
            )
            rows.update(entries)
            evidence.update({repo + "/" + k: v for k, v in obs.items()})
        history = dict(pool.map(historical, ["more", "boltons"]))
    meta = dict(
        elapsed_seconds=time.perf_counter() - start,
        workers=2,
        candidates=len(rows),
        qualified=sum(r["status"] == "qualified" for r in rows.values()),
        checks=snapshot_id({k: checks(k) for k in REPOS}),
        manifest=snapshot_id(rows),
    )
    replace(db, "candidates", rows)
    replace(db, "observations", evidence)
    replace(db, "history", history)
    replace(db, "qualification", {"run": meta})
    db.close()
    print(meta, flush=True)


if __name__ == "__main__":
    qualify()
