"""H11 private physical grades. Only V12's networkless guest runs repository Python.

Receipts detect substitutions and support deterministic replay. The private caller
retains the originals and checks freshness across tasks. There is no signing key
here and the in-process pytest observer is not an adversarial trust boundary.
"""

import dis
import hashlib
import inspect
import json
import os
import sys
import time
import types

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v12.sources import PROPERTY_WHEELS, WHEELS
from experiments.full_application_rl.v13.local_generation.sources import safe
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    digest,
    key,
    need,
    require,
    valid_id,
)


def _path(name):
    try:
        safe(name)
        require(name.isprintable(), "unsafe grade path")
    except ValueError:
        raise Reject("unsafe grade path") from None


def _manifest(files):
    require(type(files) is dict, "invalid grade files")
    hashes = {}
    for name, content in files.items():
        _path(name)
        hashes[name] = digest(content)
    return hashes


def tree(files):
    """Content identity, including every path and the exact bytes of each file."""
    return key("h11-tree", _manifest(files))


def _inputs(code, suite, roots):
    source, checks = _manifest(code), _manifest(suite)
    require(type(roots) is list and roots, "missing production roots")
    for root in roots:
        _path(root)
    require(len(set(roots)) == len(roots), "duplicate production root")
    require(not source.keys() & checks.keys(), "test collision")
    files = source | checks
    for name in files:
        parent = name
        while "/" in parent:
            parent = parent.rsplit("/", 1)[0]
            require(parent not in files, "file and directory collision")
        require(not name.endswith((".pyc", ".pyo")), "unbound bytecode")
    for name in source:
        require(any(name == r or name.startswith(r + "/") for r in roots), "production scope")
        require(
            name.rsplit("/", 1)[-1] not in ("conftest.py", "sitecustomize.py", "usercustomize.py"),
            "runner interference",
        )
    tests = []
    for name in checks:
        base = name.rsplit("/", 1)[-1]
        if base.endswith(".py") and (base.startswith("test") or base.endswith("_test.py")):
            tests.append(name)
    need(tests, "no native tests")
    need(source, "no production files")
    return dict(code=source, suite=checks, tests=sorted(tests), roots=roots.copy())


# These helpers are copied verbatim into the V12 job. No task is imported by the host.
def _intact(manifest):
    for path, expected in manifest.items():
        if os.path.realpath(path) != os.path.abspath(path) or not os.path.isfile(path):
            return False
        with open(path, "rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                return False
    return True


def _surface(code):
    """Record module and class members without evaluating properties or __getattr__."""
    api = set()
    loaded = False
    for module in list(sys.modules.values()):
        if type(module) is not types.ModuleType:
            continue
        data = vars(module)
        file = data.get("__file__")
        name = data.get("__name__")
        if type(file) is not str or os.path.relpath(file) not in code or not name:
            continue
        loaded = True
        for attr, value in list(data.items()):
            if type(attr) is not str or not attr.isidentifier() or attr.startswith("__"):
                continue
            api.add(f"{name}.{attr}")
            if issubclass(type(value), type) and value.__module__ == name:
                for member in vars(value):
                    if member.isidentifier() and not member.startswith("__"):
                        api.add(f"{name}.{value.__qualname__}.{member}")
    return loaded, sorted(api)


def _diagnose(exc, suite, code):
    """Keep just the failing private site and a narrow kind, never the message or locals."""
    unknown = dict(type="unclassified", path="", line=0, api="")
    tb = exc.__traceback__
    site = None
    expecting = False
    while tb:
        path = os.path.relpath(tb.tb_frame.f_code.co_filename)
        module = tb.tb_frame.f_globals.get("__name__")
        if path in suite and path.endswith(".py") and not path.endswith("conftest.py"):
            site = (path, tb)
        elif site and module in ("_pytest.raises", "_pytest.python_api"):
            expecting = True
        elif site and (path in code or module not in ("unittest.case", "_pytest.outcomes")):
            # A production assertion or a library error is not a failing test assertion.
            site = None
        tb = tb.tb_next
    if not site:
        return unknown
    path, tb = site
    detail = dict(path=path, line=tb.tb_lineno, api="")
    if type(exc) is AssertionError:
        return dict(type="AssertionError", **detail)
    if (
        expecting
        and type(exc) is sys.modules["pytest"].fail.Exception
        and str(exc).startswith("DID NOT RAISE ")
    ):
        return dict(type="DidNotRaise", **detail)
    if type(exc) is AttributeError and exc.name and exc.name.isidentifier():
        # A user-created exception with a matching message is insufficient.
        for op in dis.get_instructions(tb.tb_frame.f_code):
            if op.offset == tb.tb_lasti and op.opname in ("LOAD_ATTR", "LOAD_METHOD"):
                if op.argval != exc.name:
                    return unknown
                obj = exc.obj
                if type(obj) is types.ModuleType:
                    prefix = obj.__name__
                    owner = obj
                else:
                    cls = obj if issubclass(type(obj), type) else type(obj)
                    prefix = f"{cls.__module__}.{cls.__qualname__}"
                    owner = sys.modules.get(cls.__module__)
                file = vars(owner).get("__file__") if type(owner) is types.ModuleType else None
                if type(file) is not str or os.path.relpath(file) not in code:
                    return unknown
                detail["api"] = f"{prefix}.{exc.name}"
                return dict(type="AttributeError", **detail)
    return unknown


class _Events:
    def __init__(self, suite, code):
        self.suite = suite
        self.code = code
        self.collected = []
        self.seen = []
        self.phases = {}
        self.issues = {}
        self.problem = ""

    def pytest_itemcollected(self, item):
        self.seen.append(item.nodeid)

    def pytest_collectreport(self, report):
        if not report.passed:
            self.problem = "collection"

    def pytest_collection_finish(self, session):
        self.collected = [item.nodeid for item in session.items]
        if sorted(self.seen) != sorted(self.collected):
            self.problem = "interference"

    def pytest_runtest_makereport(self, item, call):
        report = yield
        if report.nodeid != item.nodeid or call.when != report.when:
            self.problem = "interference"
        elif report.failed:
            if call.when != "call":
                self.problem = call.when
            elif call.excinfo is not None:
                error = call.excinfo.value
                self.issues[item.nodeid] = _diagnose(error, self.suite, self.code)
                if isinstance(error, (ImportError, TimeoutError, MemoryError, SystemExit)):
                    self.problem = "runtime"
            else:
                self.problem = "runtime"
        elif report.passed and (call.excinfo is not None or hasattr(report, "wasxfail")):
            self.problem = "runtime"
        return report

    def pytest_runtest_logreport(self, report):
        self.phases.setdefault(report.nodeid, []).append((report.when, report.outcome))

    def result(self, exit_code):
        passed, failed, skipped = [], [], []
        for node, phases in self.phases.items():
            if phases == [("setup", "skipped"), ("teardown", "passed")]:
                skipped.append(node)
            elif (
                len(phases) == 3
                and phases[0] == ("setup", "passed")
                and phases[1][0] == "call"
                and phases[2] == ("teardown", "passed")
            ):
                dest = {"passed": passed, "failed": failed, "skipped": skipped}
                dest[phases[1][1]].append(node)
            elif not self.problem:
                self.problem = "runtime"
        if not self.problem and list(self.phases) != self.collected:
            self.problem = "runtime"
        return dict(
            exit_code=int(exit_code),
            problem=self.problem,
            collected=self.collected,
            passed=passed,
            failed=failed,
            skipped=skipped,
            issues=self.issues,
        )


def _guest(request):
    # V12 has already extracted the allowlisted input into a fresh /tmp/work.
    import importlib

    import pytest

    worker = os.urandom(32).hex()
    manifest = request["code"] | request["suite"]
    events = _Events(request["suite"], request["code"])
    pytest.hookimpl(wrapper=True, tryfirst=True)(_Events.pytest_runtest_makereport)
    dirs = [os.path.abspath(os.path.dirname(root)) for root in request["roots"]]
    sys.path[:0] = list(dict.fromkeys([*dirs, os.getcwd()]))
    importlib.invalidate_caches()
    args = ["-q", "-p", "no:cacheprovider", "--tb=no", "--disable-warnings", "--rootdir=."]
    args.extend("./" + path for path in request["tests"])
    if not _intact(manifest):
        events.problem = "interference"
        code = 3
    else:
        code = pytest.main(args, plugins=[events])
    if not _intact(manifest):
        events.problem = "interference"
    loaded, api = _surface(request["code"])
    if not events.problem and not loaded:
        events.problem = "runtime"
    return dict(challenge=request["challenge"], worker=worker, api=api, **events.result(code))


# Import dependencies before exposing the input on sys.path. Keep stdout exclusively
# for the structured receipt, including when test code prints a purported result.
_SCRIPT = (
    """
sys.path[:] = [p for p in sys.path if p and not p.startswith('/tmp/work')]
import dis, hashlib, json, types
request, = sys.argv[1:]
sys.argv[1:] = []
out = os.dup(1)
with open(os.devnull, 'wb') as sink:
    os.dup2(sink.fileno(), 1)
    os.dup2(sink.fileno(), 2)
"""
    + "\n".join(inspect.getsource(obj) for obj in (_intact, _surface, _diagnose, _Events, _guest))
    + """
with os.fdopen(out, "w") as report:
    json.dump(_guest(request), report, allow_nan=False)
"""
)
_RUNTIME = key("h11-runtime", [sandbox.BASE, WHEELS, PROPERTY_WHEELS, digest(_SCRIPT.encode())])

# Pytest may import a dependency with the same name as the task before exposing
# the project path. H14 grades in a fresh process with those imports removed.
_ISOLATED_SCRIPT = _SCRIPT.replace(
    "    importlib.invalidate_caches()",
    """    package_names = {os.path.basename(root).removesuffix(".py") for root in request["roots"]}
    for module_name in list(sys.modules):
        if module_name.split(".", 1)[0] in package_names:
            del sys.modules[module_name]
    importlib.invalidate_caches()
    if "packaging" in package_names:
        importlib.import_module("packaging")""",
    1,
)
_ISOLATED_RUNTIME = key(
    "h14-runtime", [sandbox.BASE, WHEELS, PROPERTY_WHEELS, digest(_ISOLATED_SCRIPT.encode())]
)

_OBSERVATION = {"collected", "passed", "failed", "skipped", "issues", "exit_code", "problem", "api"}
_RECEIPT = _OBSERVATION | {
    "execution_id",
    "challenge",
    "worker",
    "tree",
    "suite",
    "roots",
    "runtime",
    "elapsed_ns",
}
_PROBLEMS = {"collection", "runtime", "setup", "teardown", "timeout", "empty"}


def _seal(domain, body):
    try:
        return key(domain, body)
    except (ValueError, RecursionError):
        raise Reject("invalid grade encoding") from None


def _unique(names):
    return (
        type(names) is list
        and all(type(n) is str and n.isprintable() and n for n in names)
        and len(set(names)) == len(names)
    )


def _validate(record, inputs, suite, *, runtime=_RUNTIME):
    require(type(record) is dict and record.keys() == _RECEIPT, "invalid receipt")
    require(
        record["execution_id"]
        == _seal("h11-execution", {k: v for k, v in record.items() if k != "execution_id"}),
        "receipt drift",
    )
    require(valid_id(record["challenge"]) and valid_id(record["worker"]), "physical IDs")
    require(
        record["roots"] == inputs["roots"]
        and record["runtime"] == runtime
        and record["tree"] == key("h11-tree", inputs["code"])
        and record["suite"] == key("h11-tree", inputs["suite"]),
        "input drift",
    )
    require(type(record["elapsed_ns"]) is int and record["elapsed_ns"] > 0, "elapsed time")
    require(type(record["exit_code"]) is int and type(record["problem"]) is str, "exit evidence")
    require(record["problem"] != "interference", "grade interference")
    require(record["problem"] in _PROBLEMS | {""}, "unexpected problem")
    require(
        all(_unique(record[k]) for k in ("collected", "passed", "failed", "skipped", "api")),
        "duplicate or invalid inventory",
    )
    tests = set(inputs["tests"])
    for node in record["collected"]:
        path, _, case = node.partition("::")
        require(path in tests and case, "unbound test")
    issues = record["issues"]
    require(type(issues) is dict, "missing diagnostics")
    line_counts = {}
    for issue in issues.values():
        require(
            type(issue) is dict and issue.keys() == {"type", "line", "path", "api"},
            "invalid diagnostics",
        )
        kind, path, line, api = (issue[k] for k in ("type", "path", "line", "api"))
        require(type(line) is int and type(path) is str and type(api) is str, "bad issue site")
        if kind == "unclassified":
            require(not path and not line and not api, "bad diagnostic")
            continue
        if path in suite and path not in line_counts:
            line_counts[path] = len(suite[path].splitlines())
        require(
            kind in ("AssertionError", "DidNotRaise", "AttributeError")
            and path in suite
            and path.endswith(".py")
            and not path.endswith("conftest.py")
            and 1 <= line <= line_counts[path],
            "unbound failure",
        )
        require(
            (kind == "AttributeError") == bool(api)
            and (not api or all(part.isidentifier() for part in api.split("."))),
            "API identity",
        )
    if not record["problem"] and record["exit_code"] in (0, 1):
        all_nodes = record["passed"] + record["failed"] + record["skipped"]
        require(sorted(all_nodes) == sorted(record["collected"]), "result partition drift")
        require(record["exit_code"] == int(bool(record["failed"])), "exit code drift")
        require(issues.keys() <= set(record["failed"]), "extra failure")


def _object(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate guest fields")
    return data


def run(code, suite, *, roots, isolated=False):
    """One fresh BuildKit dispatch. There is no retry, host fallback or output forwarding."""
    inputs = _inputs(code, suite, roots)
    challenge = os.urandom(32).hex()
    request = dict(challenge=challenge, **inputs)
    start = time.monotonic_ns()
    script, runtime = (_ISOLATED_SCRIPT, _ISOLATED_RUNTIME) if isolated else (_SCRIPT, _RUNTIME)
    try:
        raw = sandbox.batch(code | suite, script, (request,), timeout=180, property_tests=True)
        elapsed = time.monotonic_ns() - start
    except (sandbox.InfrastructureError, OSError, ValueError):
        raise Hold("sandbox unavailable or timed out") from None
    need(type(raw) is str and raw, "missing guest report")
    try:
        payload = json.loads(raw, object_pairs_hook=_object)
    except Reject:
        raise
    except (ValueError, RecursionError):
        raise Hold("incomplete guest report") from None
    require(
        type(payload) is dict and payload.keys() == _OBSERVATION | {"challenge", "worker"},
        "unexpected guest report",
    )
    require(payload["challenge"] == challenge, "stale guest result")
    record = dict(
        **payload,
        elapsed_ns=elapsed,
        roots=inputs["roots"],
        runtime=runtime,
        tree=key("h11-tree", inputs["code"]),
        suite=key("h11-tree", inputs["suite"]),
    )
    record["execution_id"] = _seal("h11-execution", record)
    _validate(record, inputs, suite, runtime=runtime)
    return record


def _reference(ref, first, ids):
    counts = {"passed", "failed", "skipped", "total", "elapsed_ns"}
    fields = {
        "role",
        "status",
        "failed_nodes",
        "witness_nodes",
        "skipped_nodes",
        "collected",
        "api",
        "tree",
        "suite",
        "roots",
        "runtime",
        "pair_id",
    }
    require(
        type(ref) is dict
        and ref.keys() == fields | counts | ids.keys()
        and all(type(ref[k]) is int for k in counts)
        and ref["elapsed_ns"] > 0
        and ref["pair_id"] == _seal("h11-pair", {k: v for k, v in ref.items() if k != "pair_id"}),
        "invalid oracle receipt",
    )
    require(
        ref["role"] == "oracle"
        and ref["status"] == "pass"
        and ref["failed"] == 0
        and ref["failed_nodes"] == ref["witness_nodes"] == [],
        "missing passing oracle",
    )
    require(
        all(ref[k] == first[k] for k in ("suite", "runtime", "roots", "collected")),
        "oracle inventory drift",
    )
    require(ref["skipped_nodes"] == first["skipped"], "oracle skips drift")
    require(valid_id(ref["tree"]), "invalid oracle tree")
    if ref["tree"] == first["tree"]:
        require(not first["failed"] and first["api"] == ref["api"], "oracle result drift")
    require(
        ref["total"] == len(first["collected"])
        and ref["skipped"] == len(first["skipped"])
        and ref["passed"] == len(first["collected"]) - len(first["skipped"])
        and ref["passed"] > 0
        and _unique(ref["api"]),
        "inconsistent oracle",
    )
    for name, values in ids.items():
        prior = ref[name]
        require(
            _unique(prior)
            and len(prior) == 2
            and all(valid_id(x) for x in prior)
            and not set(prior).intersection(values),
            "reused oracle execution",
        )


def pair(first, second, *, code, suite, reference=None, role="oracle", isolated=False):
    """Recheck two physical receipts without new execution. Return private details."""
    require(role in ("oracle", "noop", "submission"), "unknown grade role")
    require((role == "oracle") == (reference is None), "oracle required only for other roles")
    require(type(first) is dict, "invalid grade")
    inputs = _inputs(code, suite, first.get("roots"))
    runtime = _ISOLATED_RUNTIME if isolated else _RUNTIME
    for record in (first, second):
        _validate(record, inputs, suite, runtime=runtime)
    ids = {k + "s": [first[k], second[k]] for k in ("execution_id", "worker", "challenge")}
    require(all(a != b for a, b in ids.values()), "reused physical execution")
    for record in (first, second):
        need(not record["problem"], "unscored pytest " + record["problem"])
        need(record["exit_code"] in (0, 1), "incomplete test run")
        need(record["collected"] and (record["passed"] or record["failed"]), "no active tests")
    require(all(first[k] == second[k] for k in _OBSERVATION), "inconsistent physical grades")
    failed = first["failed"]
    if role == "oracle":
        need(not failed, "oracle failed")
    else:
        _reference(reference, first, ids)
        if role == "noop":
            need(failed, "noop passed")
    witnesses = []
    if failed:
        issues = first["issues"]
        need(issues.keys() == set(failed), "missing failure evidence")
        known = set(reference["api"]) - set(first["api"])
        for node in failed:
            issue = issues[node]
            if issue["type"] in ("AssertionError", "DidNotRaise") or (
                issue["type"] == "AttributeError" and issue["api"] in known
            ):
                witnesses.append(node)
        need(witnesses, "no behavioral failure witness")
    result = dict(
        role=role,
        status="fail" if failed else "pass",
        passed=len(first["passed"]),
        failed=len(failed),
        skipped=len(first["skipped"]),
        total=len(first["collected"]),
        failed_nodes=failed.copy(),
        witness_nodes=witnesses,
        skipped_nodes=first["skipped"].copy(),
        collected=first["collected"].copy(),
        api=first["api"].copy(),
        tree=first["tree"],
        suite=first["suite"],
        roots=first["roots"].copy(),
        runtime=runtime,
        elapsed_ns=first["elapsed_ns"] + second["elapsed_ns"],
        **ids,
    )
    result["pair_id"] = _seal("h11-pair", result)
    return result
