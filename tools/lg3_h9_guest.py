"""Separate H9 public solver and private pytest adapters. Only offline V12 runs project code."""

import ast
import inspect
import io
import json
import keyword
import os
import shutil
import signal
import stat
import subprocess
import tempfile
import time
import uuid
from pathlib import Path, PurePosixPath

from experiments.full_application_rl.v12 import sandbox, sources
from experiments.full_application_rl.v13.local_generation import sources as project
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    decode,
    digest,
    h7_trials,
    need,
    require,
    valid_id,
)
from experiments.full_application_rl.v13.local_generation_v3.h9_history import identity
from tools import lg3_h7_trials as h7
from tools import lg3_h8_guest as h8


def _production(path, roots):
    p = PurePosixPath(path)
    return (
        p.suffix == ".py"
        and (path in roots or project.production(path, roots))
        and not any(s in {"test", "tests", "testing"} or s.endswith("_tests") for s in p.parts)
        and not p.name.startswith(("test_", "conftest."))
        and not p.name.endswith("_test.py")
    )


def bindings(files, *, roots, overlay=None):
    """Hash all effective production bytes separately from the fixed private suite."""
    require(type(files) is dict and files and len(files) <= 20_000, "invalid guest tree")
    require(
        type(roots) is list
        and roots
        and all(project.safe(root) for root in roots)
        and len(set(roots)) == len(roots),
        "invalid production roots",
    )
    require(overlay is None or type(overlay) is dict, "invalid overlay")
    overlay = overlay or {}
    require(overlay.keys() <= files.keys(), "unknown overlay path")
    tree, suite = {}, {}
    seen = set()
    size = 0
    for path, raw in files.items():
        name = project.safe(path).casefold()
        require(
            name not in seen and name.partition("/")[0] != "_property",
            "unsafe guest path or collision",
        )
        seen.add(name)
        require(type(raw) is bytes, "invalid project bytes")
        if _production(path, roots):
            raw = overlay.get(path, raw)
            tree[path] = digest(raw)
        else:
            require(path not in overlay, "overlay outside production")
            suite[path] = digest(raw)
        size += len(raw)
    require(tree and suite and size <= 32 << 20, "incomplete or oversized guest tree")
    return dict(tree=identity("tree", tree), suite=identity("suite", suite))


def _imports(raw):
    """Normalize absolute imports for H8's line-oriented module lookup."""
    if b"import" not in raw:
        return b""
    try:
        tree = ast.parse(raw)
    except (SyntaxError, ValueError):
        # Invalid Python must reach pytest unchanged for collection diagnostics.
        return b""
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            modules.add(node.module)
    return b"\n".join(b"import " + name.encode() for name in sorted(modules))


def _dependencies(files):
    """Use the H8 import recipe and only pinned local wheel bytes, before any overlay."""
    try:
        python = {name: raw for name, raw in files.items() if name.endswith(".py")}
        deps = h8.support({name: _imports(raw) for name, raw in python.items()})
        if any(b"hypothesis" in raw or b"sortedcontainers" in raw for raw in python.values()):
            for pin in sources.PROPERTY_WHEELS.values():
                deps.update(h8.wheel_files(sources.ROOT / "upstream", pin))
        if any(b"typing_extensions" in raw for raw in python.values()):
            pin = h8.lg3_h_runtime.PINS["typing-extensions"]["sha256"]
            deps.update(h8.wheel_files(h8.CACHE.parent.parent / "h-v6/work/continuation", pin))
    except OSError as exc:
        raise Hold("missing or unreadable offline wheel") from exc
    return deps


def _worker():
    """Sent as source to the pinned interpreter. Import pytest before exposing the project."""
    import json
    import os
    import re
    import resource
    import sys
    import tempfile
    import time
    import types

    import pytest

    os.environ["PYTHONPATH"] = "/work:/work/src:/work/_property:/deps"
    sys.path[:0] = ["/work", "/work/src", "/work/_property"]
    tests, reports, collection = [], [], []

    def missing(error):
        if type(error) is ModuleNotFoundError:
            return error.name or ""
        if type(error) is ImportError:
            match = re.match(r"cannot import name '([a-zA-Z]\w*)' from '([^']+)'", str(error))
            if match and error.name == match[2]:
                return f"{error.name}.{match[1]}"
        if type(error) is AttributeError and isinstance(error.obj, types.ModuleType):
            return f"{error.obj.__name__}.{error.name}"
        return ""

    class Recorder:
        def pytest_collection_finish(self, session):
            tests.extend(item.nodeid for item in session.items)

        def pytest_collectreport(self, report):
            if not report.passed:
                collection.append(f"{report.nodeid}: {report.longrepr}")

        def pytest_deselected(self, items):
            collection.extend(f"deselected: {item.nodeid}" for item in items)

        @pytest.hookimpl(hookwrapper=True, tryfirst=True)
        def pytest_runtest_makereport(self, item, call):
            result = yield
            rep = result.get_result()
            line, kind, detail, api = 0, "", "", ""
            if rep.failed and call.excinfo is not None:
                error = call.excinfo.value
                kind = type(error).__name__
                detail = str(error) or str(rep.longrepr)
                trace = call.excinfo.traceback
                frames = [entry.lineno + 1 for entry in trace if str(entry.path) == str(item.path)]
                if frames and str(trace[-1].path) == str(item.path):
                    line = frames[-1]
                    api = missing(error)
                elif frames and str(trace[-1].path).endswith("/unittest/case.py"):
                    line = frames[-1]
                if type(error) is not AssertionError and kind == "AssertionError":
                    kind = type(error).__module__ + "." + kind
            elif not rep.passed:
                detail = str(rep.longrepr)
            outcome = rep.outcome
            if hasattr(rep, "wasxfail"):
                # A declared expected failure is a skip, never a working target.
                # An unexpected pass cannot silently join the protected set.
                outcome = "skipped" if rep.skipped else "xpass"
                detail = f"xfail: {rep.wasxfail} {detail}"
            reports.append(
                dict(
                    node=rep.nodeid,
                    when=rep.when,
                    outcome=outcome,
                    line=line,
                    kind=kind,
                    detail=detail,
                    api=api,
                )
            )

    args = [
        "-q",
        "-c",
        "/dev/null",
        "--rootdir=/work",
        "-p",
        "no:cacheprovider",
        "--tb=short",
        "--disable-warnings",
        "-W",
        "default::DeprecationWarning",
        "--ignore=_property",
        *("--ignore=" + path for path in sys.argv[1:]),
        ".",
    ]
    # Capture both descriptors, including conftest diagnostics and direct writes.
    output = os.dup(1)
    with tempfile.TemporaryFile() as log:
        os.dup2(log.fileno(), 1)
        os.dup2(log.fileno(), 2)
        start = time.monotonic_ns()
        code = int(pytest.main(args, plugins=[Recorder()]))
        duration = time.monotonic_ns() - start
        sys.stdout.flush()
        sys.stderr.flush()
        log.seek(0)
        raw = log.read((4 << 20) + 1)
        if len(raw) > 4 << 20:
            raise RuntimeError("oversized pytest output")
    if code not in (0, 1) and not collection:
        collection.append(f"pytest exit {code}: " + raw[-1600:].decode(errors="replace"))
    packet = dict(
        code=code,
        tests=tests,
        reports=reports,
        collection=collection,
        log=raw.decode(),
        duration_ns=duration,
        rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    text = json.dumps(packet, sort_keys=True, separators=(",", ":"))
    if len(text) > 32 << 20:
        raise RuntimeError("oversized pytest record")
    with os.fdopen(output, "w") as stream:
        print(text, file=stream)


def _launch(files, image, workspace, exclusions, timeout, script):
    """Use V12 isolation with a local-only image policy, including when the image is absent."""
    name = "cap-h9-" + workspace
    try:
        _, raw = sandbox.call(
            "run",
            "-i",
            "--pull=never",
            *sandbox.options(name),
            "--env",
            "PYTHONPATH=/deps",
            "sha256:" + image,
            "python",
            "-B",
            "-P",
            "-c",
            script,
            *exclusions,
            data=sandbox.package(files),
            timeout=timeout,
        )
    except sandbox.InfrastructureError:
        sandbox.call("rm", "-f", name, check=False)
        raise
    require(len(raw) <= (32 << 20) + 1 and raw.endswith("\n"), "invalid guest output")
    return decode(raw[:-1].encode())


def _public_api(api, roots):
    module, sep, member = api.partition(".")
    return bool(
        sep
        and member
        and module in {PurePosixPath(root).stem for root in roots}
        and all(part.isidentifier() and not part.startswith("_") for part in api.split("."))
    )


def _outcomes(packet, roots):
    """Reduce complete, ordered pytest phases to one mutually exclusive status per node."""
    require(
        type(packet) is dict
        and packet.keys()
        == {"tests", "reports", "collection", "code", "log", "duration_ns", "rss_kib"}
        and type(packet["reports"]) is list
        and type(packet["tests"]) is list
        and all(type(node) is str and node for node in packet["tests"])
        and type(packet["collection"]) is list
        and all(type(reason) is str for reason in packet["collection"])
        and type(packet["code"]) is int
        and type(packet["log"]) is str,
        "invalid guest record",
    )
    tests = sorted(packet["tests"])
    phases = {node: [] for node in tests}
    require(len(phases) == len(tests), "duplicate collected test")
    for rep in packet["reports"]:
        require(
            type(rep) is dict
            and rep.keys() == {"node", "when", "outcome", "kind", "line", "detail", "api"}
            and all(type(v) is str for k, v in rep.items() if k != "line")
            and type(rep["line"]) is int
            and rep["node"] in phases
            and rep["outcome"] in ("passed", "failed", "skipped", "xpass")
            and (rep["outcome"] == "failed" or not (rep["line"] or rep["kind"] or rep["api"]))
            and (rep["outcome"] != "passed" or not rep["detail"]),
            "invalid pytest report",
        )
        phases[rep["node"]].append(rep)
    passed, failures, skips, errors, missing = [], {}, {}, {}, {}
    for node, reports in phases.items():
        order = [r["when"] for r in reports]
        if order == ["setup", "call", "teardown"]:
            valid = reports[0]["outcome"] == "passed"
        else:
            valid = order == ["setup", "teardown"] and reports[0]["outcome"] != "passed"
        if not valid:
            errors[node] = "incomplete or repeated pytest phases"
            continue
        bad = [r for r in reports if r["outcome"] != "passed"]
        if not bad:
            passed.append(node)
            continue
        rep = bad[0]
        kind, detail, api = rep["kind"], rep["detail"], rep["api"]
        if len(bad) == 1 and rep["outcome"] == "skipped" and rep["when"] != "teardown":
            skips[node] = detail
            continue
        if (
            len(bad) == 1
            and rep["when"] == "call"
            and rep["outcome"] == "failed"
            and rep["line"] > 0
            and detail
        ):
            if kind in ("ImportError", "ModuleNotFoundError", "AttributeError") and _public_api(
                api, roots
            ):
                missing[node] = api
            if node in missing or (kind == "AssertionError" and not api):
                failures[node] = {"line": rep["line"], "type": kind, "detail": detail}
                continue
        errors[node] = "\n".join(
            f"{r['when']} {r['outcome']} {r['kind']}: {r['detail']}" for r in bad
        )
    return dict(
        tests=tests,
        passed=passed,
        failed=sorted(failures),
        skipped=sorted(skips),
        errors=sorted(errors),
        failures=failures,
        missing_api=missing,
        skip_reasons=skips,
        error_reasons=errors,
    )


def run(
    files: dict[str, bytes],
    *,
    roots: list[str],
    overlay: dict[str, bytes] | None = None,
    timeout: int = 120,
    grade_key: str | None = None,
    round_number: int = 1,
) -> dict:
    """Run one private suite. Raw outcomes are diagnostic until verified as a pair."""
    require(type(timeout) is int and timeout > 0, "invalid guest timeout")
    require(type(round_number) is int and round_number in (1, 2), "invalid physical round")
    bound = bindings(files, roots=roots, overlay=overlay)
    deps = _dependencies(files)
    exclusions = h8.declared_exclusions(files)
    image_id = sandbox.image_id()
    image = image_id.removeprefix("sha256:")
    require(image_id.startswith("sha256:") and valid_id(image), "untrusted guest image")
    script = sandbox.LOAD + "\n" + inspect.getsource(_worker) + "\n_worker()"
    request = dict(
        **bound,
        roots=sorted(roots),
        suite_exclusions=exclusions,
        timeout=timeout,
        image=image,
        worker=digest(script.encode()),
        dependencies=identity("dependencies", {name: digest(raw) for name, raw in deps.items()}),
    )
    if grade_key is None:
        grade_key = identity("guest", request)
    require(valid_id(grade_key), "invalid grade key")
    execution = identity("execution", {"nonce": uuid.uuid4().hex})
    workspace = identity("workspace", {"execution": execution})
    start = time.monotonic_ns()
    packet = _launch(files | (overlay or {}) | deps, image, workspace, exclusions, timeout, script)
    elapsed = time.monotonic_ns() - start
    summary = _outcomes(packet, roots)
    row = dict(
        **request,
        **summary,
        grade_key=grade_key,
        round=round_number,
        execution_id=execution,
        workspace=workspace,
        started_ns=start,
        elapsed_ns=elapsed,
        code=packet["code"],
        collection=packet["collection"],
        duration_ns=packet["duration_ns"],
        rss_kib=packet["rss_kib"],
        log=packet["log"],
        log_digest=digest(packet["log"].encode()),
    )
    return dict(row, receipt=identity("receipt", row))


def run_pair(files: dict[str, bytes], *, roots: list[str], **options) -> list[dict]:
    """Never reuse a workspace, including when the input bytes are identical."""
    return [run(files, roots=roots, round_number=i, **options) for i in (1, 2)]


_PHYSICAL = {
    "execution_id",
    "workspace",
    "round",
    "started_ns",
    "elapsed_ns",
    "duration_ns",
    "rss_kib",
    "log",
    "log_digest",
    "receipt",
}
_FIXED = {"suite", "dependencies", "roots", "image", "worker", "timeout", "suite_exclusions"}
_INVENTORY = _FIXED | {
    "grade_key",
    "tree",
    "code",
    "tests",
    "passed",
    "skipped",
    "failed",
    "errors",
    "failures",
    "missing_api",
    "skip_reasons",
    "error_reasons",
    "collection",
}


def inventory(row: dict) -> dict:
    """Validate the receipt and strip physical measurements and IDs for replay comparison."""
    require(type(row) is dict and row.keys() == _PHYSICAL | _INVENTORY, "invalid guest schema")
    require(
        row["receipt"] == identity("receipt", {k: v for k, v in row.items() if k != "receipt"})
        and row["workspace"] == identity("workspace", {"execution": row["execution_id"]})
        and type(row["log"]) is str
        and row["log_digest"] == digest(row["log"].encode()),
        "invalid guest receipt",
    )
    require(
        all(
            valid_id(row[k])
            for k in (
                "image",
                "tree",
                "suite",
                "worker",
                "dependencies",
                "grade_key",
                "execution_id",
            )
        )
        and all(
            type(row[k]) is int and row[k] > 0
            for k in ("timeout", "started_ns", "elapsed_ns", "duration_ns", "rss_kib")
        )
        and row["duration_ns"] <= min(row["elapsed_ns"], row["timeout"] * 1_000_000_000)
        and type(row["round"]) is int
        and row["round"] in (1, 2)
        and type(row["code"]) is int
        and row["code"] == int(bool(row["failed"]))
        and row["errors"] == []
        and row["error_reasons"] == {}
        and row["collection"] == [],
        "invalid guest execution or collection",
    )
    for key in ("passed", "failed", "skipped", "tests", "roots", "suite_exclusions"):
        items = row[key]
        require(
            type(items) is list
            and all(type(n) is str and n for n in items)
            and items == sorted(set(items)),
            "invalid guest inventory",
        )
    require(
        row["roots"]
        and (row["passed"] or row["failed"])
        and row["tests"] == sorted(row["passed"] + row["failed"] + row["skipped"])
        and type(row["skip_reasons"]) is dict
        and row["skip_reasons"].keys() == set(row["skipped"])
        and all(type(reason) is str and reason for reason in row["skip_reasons"].values())
        and type(row["failures"]) is dict
        and row["failures"].keys() == set(row["failed"])
        and type(row["missing_api"]) is dict
        and row["missing_api"].keys() <= row["failures"].keys(),
        "incomplete guest inventory",
    )
    for node, problem in row["failures"].items():
        api = row["missing_api"].get(node)
        require(
            type(problem) is dict
            and problem.keys() == {"type", "line", "detail"}
            and type(problem["line"]) is int
            and problem["line"] > 0
            and type(problem["detail"]) is str
            and problem["detail"]
            and (
                (node not in row["missing_api"] and problem["type"] == "AssertionError")
                or (
                    type(api) is str
                    and _public_api(api, row["roots"])
                    and problem["type"] in ("ImportError", "ModuleNotFoundError", "AttributeError")
                )
            ),
            "invalid failure evidence",
        )
    return {key: row[key] for key in sorted(_INVENTORY)}


def verify_pair(rows, *, expected=None, targets=(), failures=(), missing_api=None) -> dict:
    """Default to a passing baseline. For controls, require exactly the named violations.

    Pass a verified inventory as expected to pin suite bytes, collected IDs, skips and runtime.
    Explicit missing_api maps test IDs to the precise absent public names allowed on that tree.
    """
    require(type(rows) in (list, tuple) and len(rows) == 2, "need two guest observations")
    first, second = map(inventory, rows)
    require(
        [row["round"] for row in rows] == [1, 2]
        and all(rows[0][k] != rows[1][k] for k in ("receipt", "execution_id", "workspace")),
        "need two fresh ordered guest observations",
    )
    require(first == second, "unstable guest observations")
    if expected is not None:
        require(
            type(expected) is dict
            and all(
                expected.get(k) == first[k] for k in _FIXED | {"tests", "skipped", "skip_reasons"}
            ),
            "changed suite, dependencies or inventory",
        )
    targets, failures = set(targets), set(failures)
    require(targets <= set(first["passed"] + first["failed"]), "missing or skipped target")
    require(not targets or failures <= targets, "failure outside target set")
    require(failures == set(first["failed"]), "unexpected failure set")
    require(
        first["missing_api"] == ({} if missing_api is None else missing_api),
        "unintended missing API",
    )
    return first


# Public solver boundary. No private test files, wheel files or grader callbacks enter here.
_SOLVER_SECONDS = 1800
_HARNESS = {
    "conftest.py",
    "pytest.py",
    "setup.py",
    "sitecustomize.py",
    "usercustomize.py",
    "noxfile.py",
    "toxfile.py",
}


def _public_source(files, roots):
    h7_trials.tree(files)
    require(
        type(roots) is list
        and roots
        and len(roots) == len(set(roots))
        and all(
            project.safe(root) and any(p.startswith(root + "/") for p in files) for root in roots
        ),
        "invalid solver roots",
    )
    for path in files:
        require(
            _production(project.safe(path), roots)
            and PurePosixPath(path).name.casefold() not in _HARNESS,
            "private or protected solver input",
        )


def _submission(workspace, original, roots):
    """Read only regular, single-link source files after the process group is gone."""
    result = {}
    size = 0

    def fail(error):
        raise error

    for directory, dirs, names, fd in os.fwalk(workspace, onerror=fail, follow_symlinks=False):
        prefix = Path(directory).relative_to(workspace)
        for part in dirs:
            path = (prefix / part).as_posix()
            require(
                stat.S_ISDIR(os.stat(part, dir_fd=fd, follow_symlinks=False).st_mode)
                and any(
                    root.startswith(path + "/") or path == root or path.startswith(root + "/")
                    for root in roots
                )
                and part.isidentifier()
                and not keyword.iskeyword(part)
                and part not in {"test", "tests", "testing", "__pycache__"}
                and not part.endswith("_tests"),
                "invalid solver directory",
            )
        for name in names:
            path = (prefix / name).as_posix()
            module = PurePosixPath(path).stem
            require(
                len(result) < 20_000
                and _production(project.safe(path), roots)
                and name.casefold() not in _HARNESS
                and (path in original or (module.isidentifier() and not keyword.iskeyword(module))),
                "invalid submission path",
            )
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            size += info.st_size
            require(
                stat.S_ISREG(info.st_mode)
                and info.st_nlink == 1
                and info.st_size <= 2 << 20
                and size <= 64 << 20,
                "linked or oversized submission",
            )
            flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
            with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as stream:
                raw = stream.read(info.st_size + 1)
                after = os.fstat(stream.fileno())
                require(
                    os.path.samestat(info, after)
                    and len(raw) == info.st_size == after.st_size
                    and after.st_nlink == 1
                    and info.st_ctime_ns == after.st_ctime_ns
                    and info.st_mtime_ns == after.st_mtime_ns,
                    "unstable submission",
                )
                result[path] = raw
    require(original.keys() <= result.keys(), "removed production file")
    h7_trials.tree(result)
    return result


def _command(command, workspace, prompt):
    prompt += (
        f"\n\nTime remaining in this attempt: {_SOLVER_SECONDS} seconds. "
        "Use only these source files. No external folders, history, or network. "
        "Do not install dependencies or execute repository code. Inspect as text. "
        "Edit production Python files or add new .py modules under the same package roots. "
        "Do not remove existing files or change tests, harnesses, or configuration."
    )
    return [
        command,
        "exec",
        "--ignore-user-config",
        "--model",
        h7_trials.POLICY["model"],
        "--effort",
        h7_trials.POLICY["effort"],
        "--ephemeral",
        *h7.permissions(),
        "-c",
        'approval_policy="never"',
        "--disable",
        "plugins",
        "--disable",
        "apps",
        "--disable",
        "memories",
        "--no-subagents",
        "--skip-git-repo-check",
        "--web-search",
        "disabled",
        "--cd",
        str(workspace),
        "--json",
        prompt,
    ]


def _event_fields(pairs):
    fields = dict(pairs)
    require(len(fields) == len(pairs), "duplicate solver event key")
    return fields


def _turn(raw, meta):
    """Record observed identities even if the one permitted turn fails to finish."""
    events = (json.loads(line, object_pairs_hook=_event_fields) for line in io.BytesIO(raw))
    first = next(events, {})
    require(first["type"] == "thread.started", "missing solver session")
    thread = first["thread_id"]
    require(type(thread) is str and thread.strip(), "missing solver thread")
    meta["session"] = identity("session", {"thread": thread})
    turn = next(events, {})
    require(turn["type"] == "turn.started", "missing solver turn")
    # Some CLI records emit no request ID. The only turn of the observed thread
    # identifies that physical request without inventing a provider identifier.
    request = turn.get("request_id", turn.get("turn_id"))
    if request is None:
        meta["request"] = identity("request", {"thread": thread, "turn": 1})
    else:
        require(type(request) is str and request.strip(), "missing request")
        meta["request"] = identity("request", {"id": request})
    for event in events:
        if event["type"] in ("item.started", "item.updated", "item.completed"):
            continue
        require(
            event["type"] == "turn.completed" and next(events, Ellipsis) is Ellipsis,
            "incomplete or repeated solver turn",
        )
        break
    else:
        raise ValueError("missing completion")
    for record in (first, turn, event):
        if (
            record.get("thread_id", thread) != thread
            or record.get("model", h7_trials.POLICY["model"]) != h7_trials.POLICY["model"]
            or any(
                key in record and record[key] != turn[key]
                for key in ("request_id", "turn_id")
                if key in turn
            )
        ):
            meta["integrity"] = False
            raise ValueError("solver identity mismatch")
    usage = event["usage"]
    counts = [usage["input_tokens"], usage["output_tokens"]]
    require(all(type(n) is int and n >= 0 for n in counts), "missing token counts")
    meta["tokens"] = sum(counts)


def _signal_group(pid, sig):
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        return False
    return True


def _dispatch(cmd, workspace, folder):
    env = {
        key: os.environ[key]
        for key in (
            "PATH",
            "HOME",
            "LANG",
            "LC_ALL",
            "USER",
            "LOGNAME",
            "TMPDIR",
            "SHELL",
            "CODEX_HOME",
        )
        if key in os.environ
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    events = folder / "events.jsonl"
    deadline_ns = _SOLVER_SECONDS * h7_trials.NS
    with events.open("xb") as out, (folder / "stderr.log").open("xb") as err:
        start = time.monotonic_ns()
        process = subprocess.Popen(
            cmd,
            cwd=workspace,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            env=env,
            start_new_session=True,
        )
        try:
            remaining = deadline_ns - (time.monotonic_ns() - start)
            code = process.wait(timeout=max(0, remaining) / h7_trials.NS)
        except subprocess.TimeoutExpired:
            _signal_group(process.pid, signal.SIGKILL)
            process.wait()
            code = None
        except BaseException:
            _signal_group(process.pid, signal.SIGKILL)
            process.wait()
            raise

        # Never read while a tool child can still change the workspace. Killing a
        # survivor or missing the deadline cannot produce a trustworthy submission.
        if _signal_group(process.pid, 0):
            _signal_group(process.pid, signal.SIGKILL)
            code = None
            for _ in range(100):
                if not _signal_group(process.pid, 0):
                    break
                time.sleep(0.01)
            else:
                raise ValueError("solver process group did not shut down")
        seal = None
        if code == 0:
            workspace.rename(workspace.with_name("sealed"))
            seal = time.monotonic_ns()
        stop = time.monotonic_ns()
    raw = events.read_bytes()
    meta = dict(
        process=identity("process", {"pid": process.pid}),
        workspace=identity("workspace", {"path": str(workspace)}),
        start_ns=start,
        stop_ns=stop,
        transcript=digest(raw),
        isolated=True,
        integrity=True,
        cost_micros=0,
    )
    try:
        _turn(raw, meta)
    except (ValueError, TypeError, KeyError, RecursionError, AttributeError):
        if code is not None:
            code = 1
    if code is None or (seal is not None and not start < seal <= start + deadline_ns):
        return meta | dict(terminal="infrastructure")
    if code != 0:
        return meta | dict(terminal="transport")
    terminal = "deadline" if seal == start + deadline_ns else "submitted"
    return meta | dict(seal_ns=seal, terminal=terminal)


def solve(
    files: dict[str, bytes], prompt: str, folder: Path, *, roots: list[str]
) -> tuple[dict[str, bytes], dict]:
    """Run one authorized public attempt. Return no source bytes on an unsealed attempt."""
    _public_source(files, roots)
    require(type(prompt) is str and prompt.strip() and "\0" not in prompt, "invalid solver prompt")
    command = shutil.which("codex")
    need(
        os.name == "posix" and command and shutil.disk_usage(folder.parent).free >= 128 << 20,
        "solver isolation, executable or disk unavailable",
    )
    version = subprocess.run(
        [command, "--version"], capture_output=True, text=True, check=True, timeout=20
    ).stdout.strip()
    need(version == "codex-cli 0.180.0", "unsupported solver version")
    folder.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(prefix="h9-agent-") as temp:
        workspace = Path(temp).resolve() / "source"
        need(
            not any((p / "AGENTS.md").exists() for p in workspace.parents),
            "solver would inherit contributor instructions",
        )
        workspace.mkdir(mode=0o700)
        h7.isolate(command, workspace)
        need(not any(workspace.iterdir()), "contaminated solver workspace")
        for path, data in files.items():
            target = workspace / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)
        meta = _dispatch(_command(command, workspace, prompt), workspace, folder)
        if meta["terminal"] not in ("submitted", "deadline"):
            return {}, meta
        try:
            return _submission(workspace.with_name("sealed"), files, roots), meta
        except ValueError:
            return {}, meta | dict(terminal="invalid", integrity=False)
        except OSError:
            return {}, meta | dict(terminal="infrastructure")
