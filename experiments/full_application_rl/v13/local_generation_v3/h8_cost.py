"""H8 timing policy, receipt replay and an offline historical discovery diagnostic.

For each pinned parent/revision pair, history contains case, slow and expert tree
digests, seed, changes {symbol: [old digest, new digest]} and environment (image,
hardware, cpu and harness digests plus clock). workloads contains source (upstream
or documented), evidence and generator digests, operation, count, invariants
{test: predicate digest} and cells {ID: {shape, size, input digest, output digest}}.

Execute requests in order. Return each actual request with a fresh nonce digest,
outcomes {test: pass|assertion} and cells {ID: {input, path, operations, warmup,
outputs, samples_ns}}. path is the separate untimed observed call path from the
public operation. warmup and five outputs are result digests. Bind actual setup,
isolation, provenance, input construction, count and observation to the job in
the supervisor. Only the operation belongs in the process CPU measurement.

nominate takes samples {profile: receipts}. Add controls {alternative, wrong}
(tree digests) and admission (new receipts) for profile. For E include staged
{requirements, witnesses} in controls. grade_requests and verdict also
take submission {phase, split, slot, task, presentation, draw, stage, tree, rule}.
Use the h8_trials slot's phase, split, id, task, arm and draw, final stage number,
submitted tree digest and profile rule. For E, bind the milestone environment to
key("h8/v1/environment", history["environment"]) and use final checks as invariants.
Persist raw records. A summary cannot substitute for evidence on any path.
"""

import ast
import json
import secrets
import time
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from statistics import median

from . import Hold, Reject, decode, digest, encode, h8_milestones, key, require, valid_id


def _record(row, fields):
    require(type(row) is dict and row.keys() == fields, "unexpected timing record")


def _name(value):
    return type(value) is str and bool(value.strip())


def _positive(value):
    return type(value) is int and value > 0


def _validate(history, w):
    _record(
        history, {"case", "parent", "revision", "slow", "expert", "seed", "changes", "environment"}
    )
    env = history["environment"]
    _record(env, {"image", "hardware", "cpu", "harness", "clock"})
    require(
        env["clock"] == "process_time_ns" and all(valid_id(env[k]) for k in env if k != "clock"),
        "invalid calibration environment",
    )
    parent, revision = history["parent"], history["revision"]
    require(
        all(
            type(pin) is str and len(pin) == 40 and all(c in "0123456789abcdef" for c in pin)
            for pin in (parent, revision)
        )
        and parent != revision,
        "missing historical change",
    )
    require(
        all(valid_id(history[k]) for k in ("case", "slow", "expert"))
        and history["slow"] != history["expert"]
        and type(history["seed"]) is int
        and 0 <= history["seed"] < 2**63,
        "invalid history",
    )
    changes = history["changes"]
    require(type(changes) is dict and changes and all(map(_name, changes)), "no changed symbols")
    for pair in changes.values():
        require(
            type(pair) is list
            and len(pair) == 2
            and all(map(valid_id, pair))
            and pair[0] != pair[1],
            "unchanged production symbol",
        )

    _record(w, {"source", "evidence", "generator", "operation", "count", "invariants", "cells"})
    require(
        w["source"] in ("upstream", "documented")
        and valid_id(w["evidence"])
        and valid_id(w["generator"])
        and _name(w["operation"])
        and _positive(w["count"]),
        "unsupported workload",
    )
    tests = w["invariants"]
    require(
        type(tests) is dict
        and all(map(_name, tests))
        and all(map(valid_id, tests.values()))
        and len(set(tests.values())) == len(tests) >= 2,
        "missing distinct correctness invariants",
    )
    cells = w["cells"]
    require(type(cells) is dict and all(map(_name, cells)), "invalid cells")
    shapes = defaultdict(set)
    inputs = set()
    for cell in cells.values():
        _record(cell, {"shape", "size", "input", "output"})
        shape, size = cell["shape"], cell["size"]
        require(
            _name(shape)
            and _positive(size)
            and size not in shapes[shape]
            and valid_id(cell["output"])
            and valid_id(cell["input"])
            and cell["input"] not in inputs,
            "invalid or repeated input cell",
        )
        shapes[shape].add(size)
        inputs.add(cell["input"])
    require(
        len(shapes) >= 2 and all(len(sizes) >= 2 for sizes in shapes.values()), "insufficient grid"
    )
    try:
        return key("h8/v1/workload", [history, w])
    except ValueError as exc:
        raise Reject("invalid workload encoding") from exc


def _jobs(history, w, scope, purpose, trees, profile=None, submission=None):
    jobs = []
    for ordinal in (1, 2):
        roles = list(trees)
        if (history["seed"] + ordinal) % 2:
            roles.reverse()
        if purpose != "profile":
            roles.insert(0, "health")
        for role in roles:
            jobs.append(
                dict(
                    workload=scope,
                    purpose=purpose,
                    role=role,
                    round=ordinal,
                    order=len(jobs) + 1,
                    tree=history["expert"] if role == "health" else trees[role],
                    environment=dict(history["environment"]),
                    isolated=True,
                    instrumented=False,
                    region="operation",
                    operations=w["count"],
                    rule=profile["rule"] if profile else None,
                    controls=profile["binding"] if profile else None,
                    proof=profile["proof"] if profile else None,
                    submission=dict(submission) if submission else None,
                )
            )
    return jobs


def requests(history, workloads):
    """Screen one historical change in two alternating, paired rounds."""
    scope = _validate(history, workloads)
    return _jobs(history, workloads, scope, "profile", {r: history[r] for r in ("slow", "expert")})


def _stable(samples):
    center = median(samples)
    require(10 * median([abs(t - center) for t in samples]) <= center, "noisy control samples")
    return center


def _agree(a, b):
    require(10 * max(a, b) <= 11 * min(a, b), "reference or control drift")


def _inspect(job, run, w, seen):
    _record(run, {"request", "nonce", "outcomes", "cells"})
    try:
        matches = encode(run["request"]) == encode(job)
    except ValueError as exc:
        raise Reject("invalid timing identity") from exc
    require(matches, "stale or substituted timing job")
    nonce = run["nonce"]
    require(valid_id(nonce) and nonce not in seen, "reused timing execution")
    seen.add(nonce)
    outcomes = run["outcomes"]
    _record(outcomes, w["invariants"].keys())
    require(all(v in ("pass", "assertion") for v in outcomes.values()), "invalid functional check")
    _record(run["cells"], w["cells"].keys())
    failures = {test for test, v in outcomes.items() if v == "assertion"}
    wrong = {}
    centers = {}
    for name, expected in sorted(w["cells"].items()):
        cell = run["cells"][name]
        _record(cell, {"input", "path", "operations", "warmup", "outputs", "samples_ns"})
        path = cell["path"]
        require(
            type(path) is list
            and path
            and all(map(_name, path))
            and path[0] == w["operation"]
            and cell["input"] == expected["input"]
            and _positive(cell["operations"])
            and cell["operations"] == w["count"],
            "unverified operation or input",
        )
        output = cell["warmup"]
        require(
            valid_id(output) and cell["outputs"] == [output] * 5, "inconsistent workload outputs"
        )
        if output != expected["output"]:
            wrong[name] = output
        times = cell["samples_ns"]
        require(
            type(times) is list and len(times) == 5 and all(map(_positive, times)), "bad samples"
        )
        centers[name] = median(times) if job["role"] == "submission" else _stable(times)
    return dict(failed=sorted(failures), wrong=wrong, medians=centers)


def _read(jobs, runs, w, seen):
    require(type(runs) is list and len(runs) == len(jobs), "incomplete timing rounds")
    by_role = defaultdict(list)
    for job, run in zip(jobs, runs, strict=True):
        result = _inspect(job, run, w, seen)
        by_role[job["role"]].append(result | {"cells": run["cells"]})
    for role, (first, second) in by_role.items():
        require(
            first["failed"] == second["failed"] and first["wrong"] == second["wrong"],
            "functional disagreement",
        )
        if role != "submission":
            for name, t in first["medians"].items():
                _agree(t, second["medians"][name])
    return by_role


def _measure(history, rows):
    medians = {}
    cells = {}
    paths = {}
    pairs = []
    for name in sorted(rows["expert"][0]["cells"]):
        values = {role: [run["medians"][name] for run in rows[role]] for role in ("expert", "slow")}
        reached = history["changes"].keys() & set(rows["expert"][0]["cells"][name]["path"])
        for role in values:
            for run in rows[role]:
                reached.intersection_update(run["cells"][name]["path"])
        require(reached, "historical workload missed the optimization")
        paths[name] = sorted(reached)
        for slow, expert in zip(values["slow"], values["expert"], strict=True):
            require(2 * slow >= 3 * expert, "insufficient measured advantage")
            pairs.append([slow, expert])
        medians[name] = values
        expert = max(values["expert"])
        cells[name] = dict(expert_ns=expert, limit_ns=(10 * expert + 8) // 9)
    speed = min(pairs, key=lambda p: (Fraction(*p), p))
    return dict(cells=cells, medians=medians, speed=speed, paths=paths)


def _nominate(history, w, runs, seen):
    jobs = requests(history, w)
    rows = _read(jobs, runs, w, seen)
    for pair in rows.values():
        require(not pair[0]["failed"] and not pair[0]["wrong"], "incorrect historical version")
    measured = _measure(history, rows)
    scope = jobs[0]["workload"]
    return dict(workload=scope, rule=key("h8/v1/cost-rule", [scope, measured]), **measured)


def nominate(history, workloads, samples):
    """Measured bottleneck only. The weakest cell/round pair supplies rank.speed."""
    _record(samples, {"profile"})
    return _nominate(history, workloads, samples["profile"], set())


def _admission(history, w, runs, controls, seen):
    result = _nominate(history, w, runs, seen)
    require(type(controls) is dict, "missing controls")
    combined = "staged" in controls
    _record(controls, {"alternative", "wrong", "staged"} if combined else {"alternative", "wrong"})
    trees = {r: history[r] for r in ("slow", "expert")} | {
        r: controls[r] for r in ("alternative", "wrong")
    }
    require(all(map(valid_id, trees.values())) and len(set(trees.values())) == 4, "copied control")
    result.update(presentation="D", starter=history["slow"], stages=1)
    plan = None
    endpoints = []
    if combined:
        staged = controls["staged"]
        _record(staged, {"requirements", "witnesses"})
        evidence = staged["witnesses"]
        plan = h8_milestones.schedule(staged["requirements"], evidence)
        require(
            evidence["starter"] not in trees.values()
            and evidence["case"] == history["case"]
            and evidence["environment"] == key("h8/v1/environment", history["environment"])
            and evidence["reference"] == trees["expert"]
            and evidence["alternative"] == trees["alternative"]
            and plan["stages"][-1]["checks"] == w["invariants"],
            "staged feature mismatch",
        )
        endpoints = sorted(evidence["endpoints"], key=lambda run: run["nonce"])
        for run in evidence["runs"] + endpoints:
            require(run["nonce"] not in seen, "reused staged control")
            seen.add(run["nonce"])
        result.update(presentation="E", starter=evidence["starter"], stages=len(plan["stages"]))
    # Physical evidence changes on a fresh run. Keep it out of logical identities.
    result["binding"] = key("h8/v1/timing-controls", [trees, plan])
    result["proof"] = key("h8/v1/profiling", [runs, endpoints])
    jobs = _jobs(history, w, result["workload"], "admission", trees, result)
    return result, jobs


def admission_requests(history, workloads, samples, controls):
    """Bind fresh expert, alternative, historical slow and fast incorrect runs."""
    _record(samples, {"profile"})
    return _admission(history, workloads, samples["profile"], controls, set())[1]


def _timing(samples, limit):
    if sum(t <= limit for t in samples) >= 4:
        return "pass"
    if sum(10 * t > 11 * limit for t in samples) >= 4:
        return "slow"
    return "unstable"


def _grade(rows, limits):
    rounds = []
    for run in rows:
        correct = not run["failed"] and not run["wrong"]
        timing = {
            c: _timing(run["cells"][c]["samples_ns"], v["limit_ns"]) for c, v in limits.items()
        }
        ratios = (
            {c: 1_000_000 * v["expert_ns"] // run["medians"][c] for c, v in limits.items()}
            if correct
            else {}
        )
        decision = "wrong"
        if correct:
            statuses = set(timing.values())
            decision = (
                "unstable" if "unstable" in statuses else "slow" if "slow" in statuses else "pass"
            )
        rounds.append(
            dict(
                decision=decision,
                timing=timing,
                relative_ppm=ratios,
                failed=run["failed"],
                wrong=run["wrong"],
                medians=run["medians"],
            )
        )
    a, b = rounds
    require(
        a["decision"] == b["decision"] and (a["decision"] == "wrong" or a["timing"] == b["timing"]),
        "independent grades disagree",
    )
    return dict(
        decision=a["decision"],
        rounds=rounds,
        minimum_ppm=min((t for r in rounds for t in r["relative_ppm"].values()), default=None),
    )


def _health(rows, result):
    for run in rows["health"]:
        require(not run["wrong"] and not run["failed"], "reference failed")
        for name, cell in result["cells"].items():
            require(
                set(result["paths"][name]) <= set(run["cells"][name]["path"]),
                "reference missed historical path",
            )
            _agree(run["medians"][name], cell["expert_ns"])
            require(
                _timing(run["cells"][name]["samples_ns"], cell["limit_ns"]) == "pass",
                "reference missed frozen limit",
            )


def _profile(history, w, samples, seen):
    _record(samples, {"profile", "controls", "admission"})
    result, jobs = _admission(history, w, samples["profile"], samples["controls"], seen)
    rows = _read(jobs, samples["admission"], w, seen)
    _health(rows, result)
    measured = _measure(history, rows)
    require(measured["paths"] == result["paths"], "admission path changed")
    for cell, readings in measured["medians"].items():
        for role, pair in readings.items():
            combined = pair + result["medians"][cell][role]
            _agree(min(combined), max(combined))
    decisions = {}
    for role, expected in {
        "expert": "pass",
        "alternative": "pass",
        "slow": "slow",
        "wrong": "wrong",
    }.items():
        grade = _grade(rows[role], result["cells"])
        require(grade["decision"] == expected, "unexpected admission verdict")
        if role == "wrong":
            require(
                all(set(r["timing"].values()) == {"pass"} for r in grade["rounds"]),
                "incorrect control must be fast",
            )
        decisions[role] = grade["decision"]
    return result | {"decisions": decisions, "proof": key("h8/v1/admission", samples["admission"])}


def profile(history, workloads, samples):
    """Recompute the measured target and replay both fresh admission rounds."""
    return _profile(history, workloads, samples, set())


def _grading(history, w, samples, submission, seen):
    result = _profile(history, w, samples, seen)
    _record(
        submission,
        {"phase", "split", "slot", "task", "presentation", "draw", "stage", "tree", "rule"},
    )
    pilot = submission["phase"] == "pilot"
    require(
        (
            pilot
            and submission["split"] == "development"
            or submission["phase"] == submission["split"]
            and submission["split"] in ("calibration", "confirmation")
        )
        and valid_id(submission["slot"])
        and _name(submission["task"])
        and valid_id(submission["tree"])
        and _positive(submission["draw"])
        and submission["draw"] <= (3 if pilot else 5)
        and _positive(submission["stage"])
        and submission["stage"] == result["stages"]
        and submission["presentation"] == result["presentation"]
        and submission["rule"] == result["rule"],
        "invalid final submission",
    )
    jobs = _jobs(
        history,
        w,
        result["workload"],
        "grade",
        {"submission": submission["tree"]},
        result,
        submission,
    )
    return result, jobs


def grade_requests(history, workloads, samples, submission):
    """Enumerate two independent final grades with fresh reference health checks."""
    return _grading(history, workloads, samples, submission, set())[1]


def verdict(history, workloads, samples, submission, receipts):
    """Return pass, slow, wrong or unstable. Reject inconsistent or missing evidence."""
    seen = set()
    result, jobs = _grading(history, workloads, samples, submission, seen)
    rows = _read(jobs, receipts, workloads, seen)
    _health(rows, result)
    return _grade(rows["submission"], result["cells"])


# Development only. Historical exposures and a shared CPU never earn panel credit.
COST_DEV = (
    Path(__file__).resolve().parents[4]
    / "results/full-application-rl/v13/local-generation-v3/h-v8/cost-dev"
)


def _coverage_scan(rows, origin, coverage, limit):
    """Screen every historical row against the operation, excluding setup calls."""
    require(coverage and all(coverage.values()), "missing workload coverage")
    paths = [set(path) for path in coverage.values()]
    hits, losses = [], Counter()
    for row in rows:
        if "rejection" in row:
            losses["unreconstructed"] += 1
        elif row["origin"] != origin:
            losses["no_workload"] += 1
        else:
            functions = set(row["analysis"].get("functions", []))
            overlap = [len(path & functions) for path in paths]
            if min(overlap):
                hits.append((-sum(overlap), row["candidate_index"], row))
            else:
                losses["not_covered"] += 1
    if len(hits) > limit:
        losses["limit"] = len(hits) - limit
    return [row for _, _, row in sorted(hits)[:limit]], dict(losses)


def _changed_symbols(before, after):
    """Only shared callable identities with actual syntax changes can be timed."""
    from .h5_discovery import _functions

    require(before.keys() == after.keys(), "production layout changed")
    changes = {}
    for path in sorted(before):
        if before[path] == after[path]:
            continue
        a, b = _functions(before[path]), _functions(after[path])
        for symbol in sorted(a.keys() & b.keys()):
            versions = [digest(ast.dump(side[symbol]).encode()) for side in (a, b)]
            if versions[0] != versions[1]:
                changes[path + ":" + symbol] = versions
    return changes


def _native_checks(native, suite):
    _record(native, {"exit_code", "collected", "passed", "failed", "call_failures"})
    checks = native["collected"]
    require(
        type(checks) is list
        and len(checks) >= 2
        and all(map(_name, checks))
        and checks == sorted(set(checks)) == native["passed"]
        and type(native["exit_code"]) is int
        and native["exit_code"] == 0
        and native["failed"] == native["call_failures"] == []
        and {n.split("::", 1)[0] for n in checks} == set(suite),
        "native correctness or inventory failed",
    )
    return checks


# This program is sent only to sandbox.run. The H7 sampler already times the
# operation and verifies its contract against an independent mapping. Use the
# clock calls to delimit a separate coverage run, never to adjust timed results.
_PROBE = r"""
import os
native = dict(exit_code=int(code), **{k: sorted(v) for k,v in vars(events).items()})
hardware = [os.uname().machine, os.uname().release, sys.version]
with open('/proc/cpuinfo') as f:
    hardware += [s.strip() for s in f if s.startswith(('model name', 'CPU part'))][:1]
cpu = [os.cpu_count(), len(os.sched_getaffinity(0))]
if os.path.isfile('/sys/fs/cgroup/cpu.max'):
    with open('/sys/fs/cgroup/cpu.max') as f:
        cpu.append(f.read().strip())

def trace(frame,event,arg):
    global clocks
    if frame.f_code is sample.__code__ and arg is process_time_ns and event == 'c_call':
        clocks += 1
        if clocks == 1:
            path.append(frame.f_code.co_qualname)
    if clocks == 1 and event == 'call':
        code = frame.f_code
        if code.co_filename.startswith('/work/'):
            symbol = code.co_filename[6:] + ':' + code.co_qualname
            if symbol not in calls:
                path.append(symbol)
            calls[symbol] = calls.get(symbol,0) + 1

rows = {}
if code == 0:
    for name,shape,size in cells:
        path,calls,clocks = [],{},0
        samples = []
        for j in range(1 if coverage else 6):
            if sys.getprofile() is not None or sys.gettrace() is not None:
                raise RuntimeError("instrumented guest")
            if coverage:
                sys.setprofile(trace)
            try:
                start = process_time_ns()
                elapsed,ok = sample(size,shape,seed+j)
                total = process_time_ns()-start
                samples.append(dict(seed=seed+j, operation_ns=elapsed, total_ns=total, valid=ok))
            except Exception as exc:
                samples.append(dict(seed=seed+j,error=type(exc).__name__))
                break
            finally:
                if coverage:
                    sys.setprofile(None)
        rows[name] = dict(path=path,calls=calls,clocks=clocks,samples=samples)
print("H8COST"+json.dumps(dict(nonce=os.urandom(32).hex(), hardware=hardware,cpu=cpu,
    native=native,correctness_ns=correctness_ns,cells=rows)))
"""


def _worker(perf, coverage):
    from . import h5_validation

    # Only the reviewed in-repo Python sources are executable. Never load
    # Python from the historical database or a caller-provided workload.
    native, marker, _ = h5_validation._WORKER.partition("print('H5OUTPUT'")
    sampler, split, _ = perf._WORKLOAD.partition("\nrows = {}")
    require(marker and split and sampler in perf.WORKER, "unrecognized historical harness")
    grid = [[f"{s}_{n}", s, n] for s in perf.SHAPES for n in perf.SIZES]
    require([row[0] for row in grid] == list(perf.CELLS), "changed historical grid")
    return (
        "import time\nstart_native=time.process_time_ns()\n"
        + native
        + "\ncorrectness_ns=time.process_time_ns()-start_native\n"
        + sampler
        + f"\ncoverage, cells, seed, pairs = {coverage!r}, {grid!r}, {perf.SEED}, {perf.PAIRS}\n"
        + _PROBE
    )


def _historical_pair(row, extra):
    from ..local_generation import sources
    from . import h5_discovery

    task = h5_discovery.hydrate(row)
    source = task["source"]
    require(
        source["parent_commit"] == row["parent"]
        and source["fix_commit"] == row["fix"]
        and source["pinned_revision"] == row["revision"]
        and source["source_id"] == row["source_id"],
        "ancestry mismatch",
    )
    roots = source["roots"]
    suite = source["acceptance_test_paths"]
    require(
        not source["omitted_registered_test_paths"]
        and not extra.keys() & task["reference_files"].keys(),
        "incomplete historical suite",
    )

    def production(files):
        return {p: b for p, b in files.items() if sources.production(p, roots)}

    trees = {
        role: production(task[field])
        for role, field in (("slow", "starter_files"), ("expert", "reference_files"))
    }
    # H5 starters restore edited blobs onto a fix. Check the complete projected
    # production tree against the real parent, including all unedited modules.
    _, parent = sources.read_tree(sources.repo(row["origin"]), row["parent"])
    require(trees["slow"] == production(parent), "different historical parent")
    selected = sources.subset(task["reference_files"], roots, suite)
    tests = {p: b for p, b in selected.items() if p not in trees["expert"]}
    tests.update(task["test_support_files"])
    tests.update(extra)
    require(not tests.keys() & trees["expert"].keys(), "suite overlaps production")
    changes = _changed_symbols(trees["slow"], trees["expert"])
    require(changes, "no shared changed callable")
    return trees, tests, [*suite, *extra], changes


class _Loss(Exception):
    """Observed candidate rejection. Ledger errors must propagate separately."""


def _dispatch(files, worker, args, timeout):
    from ...v12 import sandbox

    start = time.monotonic_ns()
    try:
        output = sandbox.run(files, worker, args=args, timeout=timeout)
        require(output.count("H8COST") == 1 and len(output) <= 8 << 20, "invalid diagnostic output")
        raw = json.loads(output.split("H8COST")[1])
    except sandbox.InfrastructureError:
        raw = {"error": "V12 execution unavailable"}
    except (ValueError, IndexError):
        raw = {"error": "invalid guest output"}
    return dict(elapsed_ns=time.monotonic_ns() - start, raw=raw)


def _observation(raw, args, cells, seed, coverage):
    if type(raw) is dict and raw.keys() == {"error"}:
        raise _Loss(raw["error"])
    try:
        _record(raw, {"nonce", "native", "hardware", "cpu", "correctness_ns", "cells"})
        checks = _native_checks(raw["native"], args)
        require(
            valid_id(raw["nonce"])
            and _positive(raw["correctness_ns"])
            and type(raw["hardware"]) is list
            and raw["hardware"]
            and type(raw["cpu"]) is list
            and raw["cpu"],
            "incomplete timing environment",
        )
        _record(raw["cells"], set(cells))
        for cell in raw["cells"].values():
            _record(cell, {"path", "calls", "clocks", "samples"})
            path, calls = cell["path"], cell["calls"]
            require(
                type(cell["clocks"]) is int and cell["clocks"] == (2 if coverage else 0),
                "invalid operation clock",
            )
            if coverage:
                require(
                    type(path) is list
                    and len(path) > 1
                    and path[0] == "sample"
                    and all(map(_name, path))
                    and type(calls) is dict
                    and len(calls) == len(path) - 1
                    and set(path[1:]) == calls.keys()
                    and all(map(_positive, calls.values())),
                    "invalid operation trace",
                )
            else:
                require(path == [] and calls == {}, "instrumented timing run")
            samples = cell["samples"]
            require(
                type(samples) is list and len(samples) == (1 if coverage else 6), "workload raised"
            )
            for i, s in enumerate(samples):
                _record(s, {"seed", "operation_ns", "total_ns", "valid"})
                require(
                    s["valid"] is True
                    and type(s["seed"]) is int
                    and s["seed"] == seed + i
                    and _positive(s["operation_ns"])
                    and _positive(s["total_ns"])
                    and s["total_ns"] >= s["operation_ns"],
                    "incorrect workload output",
                )
    except Reject as exc:
        raise _Loss(str(exc)) from exc
    return checks


def _workload(perf, proof, checks, tests):
    generator = digest(perf._WORKLOAD.encode())
    # The documented oracle accepts different legal eviction orders. Bind the
    # invariant it actually checked, not order-dependent output bytes.
    return dict(
        source="documented",
        evidence=proof,
        operation="sample",
        generator=generator,
        count=perf.PAIRS,
        invariants={n: key("h8/v1/native", [tests, n]) for n in checks},
        cells={
            f"{s}_{n}": dict(
                shape=s,
                size=n,
                input=key("h8/v1/inputs", [generator, s, n, perf.PAIRS, perf.SEED, 6]),
                output=key("h8/v1/invariant", [generator, True]),
            )
            for s in perf.SHAPES
            for n in perf.SIZES
        },
    )


def _receipt(job, raw, trace, workloads):
    cells = {}
    for name, cell in raw["cells"].items():
        warmup, *measured = cell["samples"]

        def result(sample):
            return key("h8/v1/invariant", [workloads["generator"], sample["valid"]])

        cells[name] = dict(
            path=trace["cells"][name]["path"],
            input=workloads["cells"][name]["input"],
            operations=workloads["count"],
            warmup=result(warmup),
            outputs=list(map(result, measured)),
            samples_ns=[s["operation_ns"] for s in measured],
        )
    return dict(
        request=job,
        nonce=raw["nonce"],
        cells=cells,
        outcomes=dict.fromkeys(raw["native"]["passed"], "pass"),
    )


def _measure_pair(row, extra, context, observe, record, result):
    from .h8_controls import tree_id

    perf, environment, proof = context
    try:
        trees, tests, args, changes = _historical_pair(row, extra)
    except (ValueError, Hold, StopIteration, OSError, SyntaxError, RecursionError) as exc:
        raise _Loss("historical restoration or suite unavailable") from exc
    traces = {}
    prefix = str(row["candidate_index"])
    for role, tree in trees.items():
        raw, checks = observe(prefix + "/coverage/" + role, tree | tests, args, True)
        traces[role] = raw
    if traces["slow"]["native"] != traces["expert"]["native"]:
        raise _Loss("historical test inventory changed")
    for name in perf.CELLS:
        if not (
            changes.keys()
            & set(traces["slow"]["cells"][name]["path"])
            & set(traces["expert"]["cells"][name]["path"])
        ):
            raise _Loss("changed callable outside timed operation")
    history = dict(
        case=row["task_id"],
        parent=row["parent"],
        revision=row["fix"],
        changes=changes,
        seed=perf.SEED,
        environment=environment,
        slow=tree_id(trees["slow"]),
        expert=tree_id(trees["expert"]),
    )
    workloads = _workload(perf, proof, checks, tree_id(tests))
    runs = []
    result.update(medians_ns={"slow": [], "expert": []}, correctness_ns={"slow": [], "expert": []})
    for job in requests(history, workloads):
        role = job["role"]
        raw, current = observe(
            prefix + "/timing/" + str(job["order"]), trees[role] | tests, args, False, job
        )
        if current != checks:
            raise _Loss("timed inventory changed")
        receipt = _receipt(job, raw, traces[role], workloads)
        runs.append(receipt)
        result["medians_ns"][role].append(
            {c: median(v["samples_ns"]) for c, v in receipt["cells"].items()}
        )
        result["correctness_ns"][role].append(raw["correctness_ns"])
    data = dict(history=history, workloads=workloads, samples=dict(profile=runs))
    record("profile", prefix, dict(task=row["task_id"]), lambda: data)
    result["profile_id"] = key("h8/v1/diagnostic-profile", data)
    try:
        proposal = nominate(**data)
    except Reject as exc:
        raise _Loss(str(exc)) from exc
    result.update(state="nominated", speed=proposal["speed"], cells=proposal["cells"])


def _diagnostic(run_id, limit, record):
    from tools import lg3_h7_performance as prior
    from tools.lg3_h_report import _pool

    from ...v12 import sandbox
    from . import h7_performance as perf
    from .h8_controls import tree_id

    # H7's own verifier authenticates its prior workload, not our candidate list.
    setup, summary, inventory = prior._load(prior.OUTPUT)
    rows, meta = _pool(prior.ROOT / "h-v5" / "pool1")
    manifest = setup["manifest"]
    require(
        meta["stream"] == manifest["stream"] == prior.STREAM
        and manifest["worker"] == digest(perf.WORKER.encode()),
        "different historical cohort",
    )
    origin = manifest["origin"]
    workers = {mode: _worker(perf, mode) for mode in (True, False)}
    harness = key(
        "h8/v1/runtime-harness", [workers[True], workers[False], sandbox.options("guest")]
    )
    plan = dict(
        run_id=run_id,
        limit=limit,
        origin=origin,
        proof=summary["proof"],
        stream=meta["stream"],
        harness=harness,
        image=manifest["image"],
        seed=perf.SEED,
        cells=list(perf.CELLS),
    )
    record(
        "plan",
        "history",
        plan,
        lambda: dict(
            documentation=perf.TICKET,
            generator=perf._WORKLOAD,
            coverage=workers[True],
            measurement=workers[False],
        ),
    )
    seen = set()
    environment = {}

    def observe(slot, files, args, coverage, job=None):
        worker = workers[coverage]
        request = dict(
            tree=tree_id(files),
            args=args,
            worker=digest(worker.encode()),
            image=manifest["image"],
            timeout=perf.TIMEOUT,
            job=job,
        )

        def dispatch():
            require(sandbox.image_id() == manifest["image"], "changed V12 image")
            return _dispatch(files, worker, args, perf.TIMEOUT)

        observation = record("guest", slot, request, dispatch)
        _record(observation, {"raw", "elapsed_ns"})
        require(_positive(observation["elapsed_ns"]), "missing guest duration")
        raw = observation["raw"]
        checks = _observation(raw, args, perf.CELLS, perf.SEED, coverage)
        require(raw["nonce"] not in seen, "reused guest")
        seen.add(raw["nonce"])
        current = dict(
            image=manifest["image"].removeprefix("sha256:"),
            hardware=key("h8/v1/host", raw["hardware"]),
            cpu=key("h8/v1/cpu", [sandbox.options("guest"), raw["cpu"]]),
            harness=harness,
            clock="process_time_ns",
        )
        if environment and environment != current:
            raise _Loss("timing environment changed")
        environment.update(current)
        return raw, checks

    report = dict(
        run_id=run_id,
        origin=origin,
        pool=len(rows),
        pairs=[],
        admitted=0,
        exclusive=False,
        restrictions=[
            "previously exposed workload",
            "exclusive CPU unverified",
            "no H8 admission controls",
        ],
    )
    try:
        initial, checks = observe(
            "workload", setup["controls"]["reference"] | setup["suite"], setup["args"], True
        )
        if checks != inventory:
            raise _Loss("historical workload inventory changed")
    except _Loss as exc:
        return report | dict(losses={str(exc): len(rows)})
    paths = {c: v["path"][1:] for c, v in initial["cells"].items()}
    selected, report["losses"] = _coverage_scan(rows, origin, paths, limit)
    extra = {
        p: setup["suite"][p]
        for p in setup["args"]
        if p not in manifest["source"]["acceptance_test_paths"]
    }
    for row in selected:
        pair = {k: row[k] for k in ("candidate_index", "task_id", "parent", "fix")}
        pair["covered"] = sorted(set(row["analysis"]["functions"]) & set().union(*paths.values()))
        try:
            _measure_pair(row, extra, (perf, environment, summary["proof"]), observe, record, pair)
        except _Loss as exc:
            pair.update(state="rejected", reason=str(exc))
        report["pairs"].append(pair)
    return report


def discover_runtime(*, limit=3, replay=None):
    """From the repo root call discover_runtime(limit=3), or replay with the returned run_id.

    An exposed H7 workload selects covered H5 edits automatically. A nomination
    is a historical measurement only. No alternative, control or trial is admitted.
    Each run has a private H8 Store under COST_DEV. The guest jobs hold raw observations,
    and profile jobs hold the exact inputs for nominate. Replay never dispatches.
    """
    from ...v12 import sandbox
    from .h8_store import Store

    require(_positive(limit) and (replay is None or valid_id(replay)), "invalid diagnostic request")
    run_id = replay or secrets.token_hex(32)
    folder = COST_DEV / run_id
    require(not COST_DEV.is_symlink() and not folder.is_symlink(), "redirected diagnostic")
    if replay is None:
        image = sandbox.image_id()
        require(image.startswith("sha256:") and valid_id(image[7:]), "invalid offline image")
        _, local = sandbox.call("image", "inspect", "--format", "{{.Id}}", image)
        require(local.strip() == image, "missing local V12 image")
        folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    else:
        path = folder / "study.sqlite3"
        require(
            path.is_file() and not path.is_symlink() and not (folder / "artifacts").is_symlink(),
            "missing diagnostic",
        )
    with Store(folder) as db:
        if replay is not None:
            db.replay()
            plan = db.read("plan", "history")
            require(plan and plan["state"] == "complete", "missing plan")
            limit = plan["request"]["limit"]
        visited = set()

        def record(kind, slot, request, produce):
            visited.add((kind, slot))
            if replay is None:
                result = db.perform(
                    kind, slot, request, lambda: dict(blob=db.put(encode(produce())))
                )
            else:
                entry = db.read(kind, slot)
                require(
                    entry
                    and entry["state"] == "complete"
                    and encode(entry["request"]) == encode(request),
                    "changed diagnostic request",
                )
                result = entry["result"]
            raw = db.get(result["blob"])
            if replay is not None and kind != "guest":
                require(raw == encode(produce()), "derived evidence differs from raw observations")
            return decode(raw)

        report = _diagnostic(run_id, limit, record)
        record("report", "decision", dict(run_id=run_id), lambda: report)
        require(db.replay() == len(visited), "diagnostic drift")
        return report
