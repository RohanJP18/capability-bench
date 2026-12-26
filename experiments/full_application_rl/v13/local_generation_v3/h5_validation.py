"""Execute H development controls in V12. Never expose grader trees to solvers."""

import json
import time
from pathlib import Path, PurePosixPath

from ...v12 import sandbox
from . import Hold, digest, key, need, require
from .assembly import _expected_limits
from .source_tasks import _tree_root

BLIND = "test_h5_blind.py"
STAGE = "test_h5_stage.py"


def catalog():
    return json.loads(Path(__file__).with_name("h5_catalog.json").read_bytes())


def public_task(task, request, tier):
    src = task["source"]
    require(tier in ("core", "advanced") and request.strip() and request != task["prompt"])

    def visible(name):
        path = PurePosixPath(name)
        return (
            any(name.startswith(root + "/") for root in src["roots"])
            and path.suffix in (".py", ".pyi")
            and not path.name.startswith("test_")
            and not path.name.endswith("_test.py")
            and not set(path.parts) & {"test", "tests", "testing", "__pycache__"}
            and name not in src["acceptance_test_paths"]
        )

    files = {p: v for p, v in task["starter_files"].items() if visible(p)}
    allowed = src["production_paths"]
    require(set(allowed) <= files.keys(), "incomplete working set")
    limits = _expected_limits(tier)
    prompt = (
        f"Project {src['origin']} on Python 3.12\n\n{request}\n\n"
        f"Edit only {', '.join(allowed)}. Preserve existing behavior outside this request. "
        "Automated checks include the upstream suite and additional contract cases. "
        "Use only the supplied source snapshot. No network or external dependencies. "
        f"Finish within {limits['seconds']} seconds."
    )
    return dict(
        task_id=task["task_id"],
        prompt=prompt,
        starter_files=files,
        starter_modes={p: task["starter_modes"][p] for p in files},
        source=dict(
            origin=src["origin"], production_paths=allowed, limits=limits, complexity_tier=tier
        ),
    )


def overlay(task, edits):
    require(
        type(edits) is dict
        and edits.keys() <= set(task["source"]["production_paths"])
        and all(type(b) is bytes and len(b) <= 2 << 20 for b in edits.values()),
        "disallowed change",
    )
    return {**task["starter_files"], **edits}


def mask_files(task, design):
    units = design["units"]
    names = [p for unit in units for p in unit]
    require(
        1 <= len(units) <= 3
        and all(units)
        and set(names) == set(task["source"]["production_paths"])
    )
    if "partials" in design:
        require(len(units) == 2 and len(design["partials"]) == 2)
        return [
            task["starter_files"],
            *[overlay(task, p) for p in design["partials"]],
            task["reference_files"],
        ]
    require(len(set(names)) == len(names), "overlapping file masks")
    return [
        overlay(
            task,
            {
                p: task["reference_files"][p]
                for i, unit in enumerate(units)
                if mask & (1 << i)
                for p in unit
            },
        )
        for mask in range(1 << len(units))
    ]


def behavior_digest(run):
    return key(
        "h5-observation", {k: v for k, v in run.items() if k not in ("elapsed_ns", "run_id")}
    )


def suite(task, blind, stage=""):
    checks = {BLIND: blind}
    if stage:
        checks[STAGE] = stage.encode()
    require(not checks.keys() & task["starter_files"].keys() and blind)
    return checks


def suite_id(task, checks):
    paths = task["source"]["acceptance_test_paths"]
    return key(
        "h5-suite",
        [
            paths,
            {n: digest(v) for n, v in {**checks, **task["test_support_files"]}.items()},
            task["source"]["starter_root"],
            sandbox.image_id(),
            digest(_WORKER.encode()),
        ],
    )


_WORKER = """
import importlib, contextlib, io, json, sys
sys.path[:0]=['/work/src','/work','/work/_property']
importlib.invalidate_caches()
import pytest
class Events:
    def __init__(self):
        self.collected=[]; self.passed=[]; self.failed=[]; self.call_failures=[]
    def pytest_collection_finish(self,session):
        self.collected=[i.nodeid for i in session.items]
    def pytest_runtest_logreport(self,report):
        if report.failed:
            self.failed.append(report.nodeid)
            if report.when=='call': self.call_failures.append(report.nodeid)
        elif report.when=='call' and report.passed:
            self.passed.append(report.nodeid)
events=Events()
log=io.StringIO()
with contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
    code=pytest.main(['-q','--tb=short','-p','no:cacheprovider',*sys.argv[1:]],plugins=[events])
print('H5OUTPUT'+json.dumps(dict(exit_code=int(code),output=log.getvalue()[-6000:],
      **{k:sorted(v) for k,v in vars(events).items()})))
"""


def execute(task, files, checks):
    """All variants including agent submissions use the same restricted container."""
    source = task["source"]
    require(
        files == overlay(task, {p: files[p] for p in source["production_paths"]}), "changed tree"
    )
    tests = source["acceptance_test_paths"]
    inputs = {**files, **task["test_support_files"], **checks}
    if any(p.startswith("tests/property/") for p in tests):
        from ...v12.sources import deps

        baseline = deps().keys()
        extra = {
            p.replace("deps/", "_property/", 1): data
            for p, data in deps(property_tests=True).items()
            if p not in baseline
        }
        require(not extra.keys() & inputs.keys())
        inputs.update(extra)
    root = _tree_root(files, task["starter_modes"])
    tests_root = suite_id(task, checks)
    started = time.monotonic_ns()
    try:
        raw = sandbox.run(inputs, _WORKER, args=[*tests, *checks], timeout=180)
        result = json.loads(raw.rsplit("H5OUTPUT", 1)[1])
    except (sandbox.InfrastructureError, IndexError, ValueError) as exc:
        raise Hold("V12 runner unavailable or incomplete") from exc
    elapsed = time.monotonic_ns() - started
    code = result["exit_code"]
    need(code in (0, 1), "test collection or execution failed")
    return dict(
        result,
        task_id=task["task_id"],
        tree_root=root,
        tests_root=tests_root,
        elapsed_ns=elapsed,
        state="passed" if code == 0 else "failed",
        run_id=key("h5-run", [task["task_id"], root, tests_root, started, elapsed]),
    )
