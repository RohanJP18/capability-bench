"""Independent replay of generator-owned code only. Never import a submitted workspace."""

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from . import engine as e
from . import harness, pipeline
from .package import check_files, export, save, tree_hash

TRACE = """
import sys,runpy,json,os
calls=set()
def trace(frame,event,arg):
    if event!='call' or not frame.f_back:
        return
    a,b=frame.f_back.f_code,frame.f_code
    x,y=os.path.basename(a.co_filename),os.path.basename(b.co_filename)
    if x!=y and x in files and y in files:
        calls.add((x,a.co_name,y,b.co_name))
files=set(os.listdir('.'))
sys.setprofile(trace)
runpy.run_path('worker.py',run_name='__main__')
sys.setprofile(None)
print(json.dumps(sorted(calls)),file=sys.stderr)
"""


def encode(batch):
    return b"".join(
        json.dumps(r, allow_nan=False, separators=(",", ":")).encode() + b"\n" for r in batch
    )


def run(files, inputs, trace=False):
    check_files(files)
    if len(inputs) > 16 * 1024**2:
        raise ValueError("invalid workload")
    with TemporaryDirectory() as directory:
        for name, text in files.items():
            save(Path(directory) / name, text)
        flags = ["-c", TRACE] if trace else ["worker.py"]
        t = time.perf_counter()
        proc = subprocess.run(
            [sys.executable, "-E", "-s", "-B", *flags],
            input=inputs,
            capture_output=True,
            check=True,
            cwd=directory,
            timeout=harness.DEADLINE,
            env={
                k: v
                for k, v in os.environ.items()
                if k.upper() in {"SYSTEMROOT", "TEMP", "TMP", "LANG", "WINDIR", "PATH"}
            },
        )
        elapsed = time.perf_counter() - t
    out = proc.stdout.replace(b"\r\n", b"\n")
    return (
        out,
        dict(elapsed=elapsed, output_bytes=len(out), output_sha256=hashlib.sha256(out).hexdigest()),
        json.loads(proc.stderr) if trace else [],
    )


def failures(batch, answers, check):
    result = []
    for i, (request, answer) in enumerate(zip(batch, answers, strict=True)):
        try:
            check(request, answer)
        except AssertionError:
            result.append(i)
    return result


def verify(row, stress=True):
    if not __debug__:
        raise ValueError("assertions required")
    job = row["job"]
    task = pipeline.materialize(row)
    judge = {}
    exec(task["judge"], judge)
    check = judge["check"]
    mutations = e.module(job).mutation_report(seed=job["seed"])
    if job["level"] != 3 or job["variant"] != 0 or not mutations or not all(mutations.values()):
        raise ValueError("mutation review required for this version")
    report = dict(version=row["result"]["version"], mutants=mutations)
    sample, answers = re.findall(r"```jsonl?\n(.+?)\n```", task["instruction"], re.S)
    queries = [json.loads(s) for s in sample.splitlines()]
    harness.assess(queries, answers.encode(), check)
    sample_out, _, _ = run(task["reference"], encode(queries))
    harness.assess(queries, sample_out, check)
    report["public_examples"] = len(queries)
    for large in [False, True] if stress else [False]:
        batch = judge["cases"](large)
        inputs = encode(batch)
        info = dict(
            requests=len(batch),
            input_bytes=len(inputs),
            input_sha256=hashlib.sha256(inputs).hexdigest(),
            rows={k: sum(len(q[k]) for q in batch) for k in batch[0]},
        )
        outputs = []
        for view in ("reference", "alternative"):
            out, info[view], _ = run(task[view], inputs)
            before = time.perf_counter()
            harness.assess(batch, out, check)
            info[view]["check_s"] = time.perf_counter() - before
            outputs.append([json.loads(line) for line in out.splitlines()])
        valid, alt = outputs
        info["different_valid"] = sum(a != b for a, b in zip(valid, alt, strict=True))
        report["stress" if large else "functional"] = info
        if large:
            continue
        out, _, edges = run(task["reference"], inputs, True)
        if [json.loads(s) for s in out.splitlines()] != valid or not edges:
            raise ValueError("unstable functional run")
        report["cross_module_calls"] = edges
        out, info["starter"], _ = run(task["starter"], inputs)
        starter = [json.loads(line) for line in out.splitlines()]
        failed = failures(batch, starter, check)
        audit = row["result"]["audit"]
        if not failed or failed != audit["masks"]["7"]:
            raise ValueError("starter failure mismatch")
        case = audit["coupled"][0] if "coupled" in audit else audit["coupling"]["case"]
        if case not in failed:
            raise ValueError("failed to reproduce interaction")
        report["failed_example"] = dict(
            case=case,
            input=batch[case],
            starter=starter[case],
            reference=valid[case],
            alternative=alt[case],
        )
        controlled = valid.copy()
        controlled[case] = starter[case]
        only = failures(batch, controlled, check)
        if only != [case]:
            raise ValueError("single-response check was not isolated")
        try:
            harness.assess(batch, encode(controlled), check)
        except harness.Wrong as exc:
            if str(exc) != f"request {case + 1} semantic assertion":
                raise
            report["single_bad_response_grade"] = 0
        else:
            raise ValueError("single false negative")
        report["fairness"] = dict(case=case, failures=only, all_other_responses=len(batch) - 1)
    return report


def validate(root, rows):
    if [r["name"] for r in rows] != ["task-1", "task-2"]:
        raise ValueError("ordered pair required")
    selected = pipeline.selection(root)
    for frozen, row in zip(rows, selected, strict=True):
        name = frozen["name"]
        task = pipeline.materialize(row)
        family = row["job"]["family"]
        with TemporaryDirectory() as work:
            ref = export(Path(work) / "ref", family, task)
            alt = export(Path(work) / "alt", family, task, alternate=True)
        if (
            row["result"] != frozen["result"]
            or row["job"] != frozen["job"]
            or ref != frozen["tree"]
            or alt != frozen["alternate"]
            or frozen["title"] != task["title"]
            or frozen["decision"] != "selected"
            or tree_hash(root / "release/tasks" / name) != frozen["tree"]
            or tree_hash(root / "controls" / name) != frozen["alternate"]
        ):
            raise ValueError("frozen task drift")
    return selected


def review(root):
    rows = pipeline.read(root / "frozen.json")
    qc = {r["name"]: verify(job) for r, job in zip(rows, validate(root, rows), strict=True)}
    pipeline.write(root / "qc.json", qc)
    return qc
