"""Review gate and repeated execution. Never infer correctness from similarity to a reference."""

import json
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from . import experts as ex
from .generation import checks, tree
from .provision import database, execute, persist, seal
from .sandbox import NATIVE, InfrastructureError
from .sources import REPOS, ROOT, dump, snapshot_id
from .verification import read

REVIEWED = "ec2f78118438222b9b0132ccb1199bf1388e10758d4d8671483d6958d11ca9f4"


def reviewed(answers):
    if snapshot_id(answers) != REVIEWED:
        raise ValueError("unreviewed expert responses")


def compare(gold, obs, native, base):
    if (
        obs.keys() != gold.keys()
        or not gold
        or native["tests"] != base["tests"]
        or not base["tests"]
    ):
        raise ValueError("incomplete evidence")
    if native["code"] not in (0, 1) or set(native["passed"] + native["failed"]) != set(
        base["passed"]
    ):
        raise ValueError("missing execution")
    errors = sorted(k for k in gold if obs[k] != gold[k])
    ok = (
        not errors
        and not native["code"]
        and native["passed"] == base["passed"]
        and not native["failed"]
    )
    return dict(
        reward=int(ok),
        failed=errors,
        native_failed=native["failed"],
        n_pass=len(native["passed"]),
        inventory=snapshot_id(native["tests"]),
    )


CHECK = r"""
import json, subprocess,sys,importlib
def child(program,args=()):
    proc=subprocess.run([sys.executable,'-B','-c',program,*args],capture_output=True,timeout=22,check=True)
    return proc.stdout.decode()
observed=child(PROBE)
import os
os.environ["PYTEST_ADDOPTS"]="--log-file=/tmp/worker.log"
os.environ["MALLOC_ARENA_MAX"]="2"
result=child("import threading; threading.stack_size(1<<20)\n"+NATIVE,[SUITE])
assert result.count('V12RESULT')==1
print(json.dumps(dict(obs=json.loads(observed),native=json.loads(result.rsplit('V12RESULT',1)[-1]))))
"""
PROBE = r"""
import importlib,json,re
out={}
for key,(module,expr) in CASES.items():
    m=importlib.import_module(module)
    try:
        val=repr(eval(expr,{"m":m}))
        out[key]=re.sub(r"(<list_iterator object at )0x[0-9a-f]+>",r"\1ADDRESS>",val)[:1024]
    except Exception as err:out[key]="!"+type(err).__name__
print(json.dumps(out))
"""


def grade_pinned(repo, changes, extra=None, repeat=2):
    """Grade reviewed, pinned material only. Never pass raw submissions."""
    files = {**tree(repo), **changes}
    cases = {**checks(repo), **(extra or {})}
    gold = {k: v[2] for k, v in cases.items()}
    requests = {k: v[:2] for k, v in cases.items()}
    label = repo + ("-fixed" if REPOS[repo][2] else "")
    base = json.loads((ROOT / "baseline.json").read_text())[label]
    probe = "CASES=" + repr(requests) + "\n" + PROBE
    script = f"PROBE={probe!r}\nNATIVE={NATIVE!r}\nSUITE={REPOS[repo][3]!r}\n" + CHECK
    permit = seal(files, script)
    evidence = []
    durations = []
    for _ in range(repeat):
        start = time.monotonic()
        response = execute(files, script, permit=permit)
        durations.append(round(time.monotonic() - start, 4))
        verdict = compare(gold, response["obs"], response["native"], base)
        evidence.append(response)
    if len(set(map(snapshot_id, evidence))) != 1:
        raise InfrastructureError("nondeterminism")
    return dict(
        **verdict,
        durations=durations,
        observations=evidence[0],
        repeat_hashes=list(map(snapshot_id, evidence)),
        submission=snapshot_id(changes),
        seal=permit,
    )


def demonstrations():
    plans = json.loads((ex.OUT / "expert_protocol.json").read_text())
    answers = [
        json.loads((ex.OUT / "answers" / f"{i}.json").read_text())
        for i in range(len(plans["groups"]))
    ]
    reviewed(answers)
    rows = ex.corpus()
    if ex.select(rows) != [g["tickets"] for g in plans["groups"]]:
        raise ValueError("task assignment drift")
    for group, actions in zip(plans["groups"], answers, strict=True):
        index = group["group"]
        payload = json.loads((ex.OUT / "public" / f"{index}.json").read_text())
        if snapshot_id(payload) != group["digest"] or payload["instructions"] != ex.RULES:
            raise ValueError("packet")
        for k, public, act in zip(group["tickets"], payload["tickets"], actions, strict=True):
            r = rows[k]
            if r["split"] != "train" or public != ex.packet(r):
                raise ValueError("public replay")
            yield dict(
                task=k,
                repo=r["repo"],
                expert=f"v12e{index}",
                prompt=public,
                action=act,
                protocol=snapshot_id(plans),
                functions=r["functions"],
                origin=r["origin"],
                edits=ex.apply(r, act),
            )


def execute_expert(rec):
    raw = {**rec}
    changes = raw.pop("edits")
    grade = grade_pinned(rec["repo"], changes)
    return dict(**raw, **grade)


def collect():
    db = database()
    already = read(db, "expert_v1")
    work = [r for r in demonstrations() if r["task"] not in already]
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(0, len(work), 2):
            jobs = [(r, pool.submit(execute_expert, r)) for r in work[i : i + 2]]
            for r, job in jobs:
                try:
                    grade = job.result()
                except Exception as exc:
                    persist(
                        db,
                        "infra",
                        uuid.uuid4().hex,
                        dict(task=r["task"], reason=type(exc).__name__),
                    )
                    raise
                persist(db, "expert_v1", r["task"], grade)
            if i % 10 == 0:
                print(i + len(jobs), round(time.monotonic() - start, 2), flush=True)
    summary = dict(
        jobs=len(work),
        seconds=time.monotonic() - start,
        rewards=Counter(r["reward"] for r in read(db, "expert_v1").values()),
    )
    persist(db, "expert_timing", uuid.uuid4().hex, summary)
    print(dump(summary))
    db.close()


if __name__ == "__main__":
    collect()

EDGE_REVIEW = "e7b4847b00ef8e4091f578e9a3ba34536d5e5b6c4d832fe8b551003ee462cdf4"


def edge_demos(db):
    plan = json.loads((ex.OUT / "edge_expert_protocol.json").read_text())
    answers = [json.loads((ex.OUT / "answers" / f"{n}.json").read_text()) for n in (10, 11, 12)]
    if snapshot_id(answers) != EDGE_REVIEW:
        raise ValueError("edge response drift")
    edges = read(db, "edges")
    native = read(db, "edge_native")
    for record, batch, edits in zip(plan["groups"], ex.edge_batches(), answers, strict=True):
        i = record["group"]
        payload = json.loads((ex.OUT / "public" / f"{i}.json").read_text())
        if snapshot_id(payload) != record["digest"] or payload["instructions"] != ex.RULES:
            raise ValueError("packet")
        for row, prompt, action in zip(batch, payload["tickets"], edits, strict=True):
            k = row["id"]
            if k not in edges or any(
                k + "/" + variant not in native for variant in ("reference", "alternate")
            ):
                continue
            if snapshot_id(prompt) != snapshot_id(ex.edge_packet(row)) or snapshot_id(
                row
            ) != snapshot_id(edges[k]["task"]):
                raise ValueError("content drift")
            yield dict(
                task=k,
                repo=row["repo"],
                expert=f"v12e{i}",
                prompt=prompt,
                action=action,
                protocol=snapshot_id(plan),
                functions=row["functions"],
                origin=row["origin"],
                edits=ex.apply(row, action),
            )


def edge_collect():
    db = database()
    done = read(db, "expert_v1")
    jobs = [x for x in edge_demos(db) if x["task"] not in done]
    edges = read(db, "edges")
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(0, len(jobs), 2):
            pending = []
            for x in jobs[i : i + 2]:
                changes = x.pop("edits")
                pending.append(
                    (
                        x,
                        pool.submit(
                            grade_pinned, x["repo"], changes, edges[x["task"]]["task"]["cases"]
                        ),
                    )
                )
            for x, future in pending:
                grade = future.result()
                persist(db, "expert_v1", x["task"], dict(**x, **grade))
                print(x["task"][:8], grade["reward"], grade["native_failed"][:2], flush=True)
    db.close()
