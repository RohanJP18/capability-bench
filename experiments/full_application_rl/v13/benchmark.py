"""Admission and ordered, bounded local CPU work. No provider calls."""

import ctypes
import hashlib
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, deque
from dataclasses import asdict
from time import perf_counter_ns, process_time_ns

from . import capabilities, coupling, graph, history, mutation
from .records import LOCK, ROOT, digest, package_root, path_role, roster, snapshot

MiB = 1024**2


def detect(path):
    if os.name == "nt":

        class Memory(ctypes.Structure):
            _fields_ = [
                ("size", ctypes.c_uint32),
                ("load", ctypes.c_uint32),
                ("total", ctypes.c_uint64),
                ("free", ctypes.c_uint64),
                ("rest", ctypes.c_uint64 * 5),
            ]

        info = Memory()
        info.size = ctypes.sizeof(info)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
            raise OSError("memory probe failed")
        free = info.free
    else:
        try:
            page_size = os.sysconf("SC_PAGE_SIZE")
            available_pages = os.sysconf("SC_AVPHYS_PAGES")
        except (ValueError, OSError):
            if sys.platform != "darwin":
                raise
            output = subprocess.check_output(["vm_stat"], text=True, timeout=5)
            match = re.search(r"page size of (\d+) bytes", output)
            if match is None:
                raise OSError("memory probe failed") from None
            page_size = int(match.group(1))
            available_pages = 0
            for label in ("Pages free", "Pages inactive", "Pages speculative"):
                match = re.search(r"^" + re.escape(label) + r":\s+(\d+)\.", output, re.MULTILINE)
                if match is None:
                    raise OSError("memory probe failed") from None
                available_pages += int(match.group(1))
        free = page_size * available_pages
    cpu = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    return dict(cpu=cpu, ram=free // MiB, disk=shutil.disk_usage(path).free // MiB)


def capacity(cpu, ram, disk, workers, memory, *, production=False):
    """Inputs in MiB. Missing resources never create a fictitious single worker."""
    if (
        any(type(x) is not int or x < 0 for x in (cpu, ram, disk, workers, memory))
        or not 1 <= workers <= 8
        or memory < 512
    ):
        raise ValueError("invalid resource limit")
    if production:
        limit = min(workers, cpu - 2, (ram - 4096) // max(memory, 2560), (disk - 10240) // 1024)
        return limit if limit >= 2 else 0
    return max(0, min(workers, cpu - 1, (ram - 512) // memory, (disk - 1024) // 256))


def bounded(executor, fn, items, width):
    if type(width) is not int or not 1 <= width <= 8:
        raise ValueError("worker width")
    source = iter(items)
    queue = deque()
    try:
        while True:
            while len(queue) < 2 * width:
                try:
                    item = next(source)
                except StopIteration:
                    break
                queue.append(executor.submit(fn, item))
            if not queue:
                return
            yield queue.popleft().result(timeout=180)
    finally:
        for future in queue:
            future.cancel()


def _limit(mib):
    # Applied inside each analysis subprocess, never to the user's Python session.
    if os.name != "nt":
        import resource

        limit = mib * MiB
        if sys.platform == "darwin":

            class TimeValue(ctypes.Structure):
                _fields_ = [("seconds", ctypes.c_int), ("microseconds", ctypes.c_int)]

            class TaskInfo(ctypes.Structure):
                _fields_ = [
                    ("virtual_size", ctypes.c_uint64),
                    ("resident_size", ctypes.c_uint64),
                    ("resident_size_max", ctypes.c_uint64),
                    ("user_time", TimeValue),
                    ("system_time", TimeValue),
                    ("policy", ctypes.c_int),
                    ("suspend_count", ctypes.c_int),
                ]

            lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
            task = ctypes.c_uint32.in_dll(lib, "mach_task_self_").value
            info = TaskInfo()
            count = ctypes.c_uint32(ctypes.sizeof(info) // ctypes.sizeof(ctypes.c_int))
            status = lib.task_info(task, 20, ctypes.byref(info), ctypes.byref(count))
            if status != 0 or info.virtual_size == 0:
                raise OSError("process memory probe failed")
            limit += info.virtual_size
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        return
    from ctypes import wintypes as w

    class Limits(ctypes.Structure):
        _fields_ = [
            ("times", ctypes.c_int64 * 2),
            ("flags", w.DWORD),
            ("minmax", ctypes.c_size_t * 2),
            ("count", w.DWORD),
            ("affinity", ctypes.c_size_t),
            ("priority", w.DWORD),
            ("class_", w.DWORD),
            ("io", ctypes.c_uint64 * 6),
            ("process_memory", ctypes.c_size_t),
            ("rest", ctypes.c_size_t * 3),
        ]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = w.HANDLE
    k.GetCurrentProcess.restype = w.HANDLE
    job = w.HANDLE(k.CreateJobObjectW(None, None))
    limits = Limits()
    limits.flags = 0x100
    limits.process_memory = mib * MiB
    if not (
        job
        and k.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
        and k.AssignProcessToJobObject(job, w.HANDLE(k.GetCurrentProcess()))
    ):
        raise ctypes.WinError(ctypes.get_last_error())


def peak_bytes():
    if os.name == "nt":

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_uint32),
                ("faults", ctypes.c_uint32),
                ("peak", ctypes.c_size_t),
                ("other", ctypes.c_size_t * 7),
            ]

        c = Counters()
        c.cb = ctypes.sizeof(c)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(c), c.cb):
            raise OSError("RSS unavailable")
        return c.peak
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )


def measure(fn, items, root, workers, memory=512, write=None, trial_id=0, *, deadline=180):
    host = detect(root)
    width = capacity(**host, workers=workers, memory=memory)
    if not width:
        raise RuntimeError("capacity unavailable")
    start = perf_counter_ns()
    if deadline <= 0 or deadline > 180:
        raise ValueError("invalid deadline")
    values = []
    submissions = iter(enumerate(items))
    pending = deque()
    # Pool.terminate stops active children, unlike cancellation of running futures.
    ctx = multiprocessing.get_context("spawn")
    pool = ctx.Pool(width, initializer=_limit, initargs=(memory,))
    try:
        while True:
            while len(pending) < 2 * width:
                pair = next(submissions, None)
                if pair is None:
                    break
                i, item = pair
                key = f"cpu/{trial_id}/{i}"
                if write:
                    write("begin", key, item)
                pending.append((key, perf_counter_ns(), pool.apply_async(fn, (item,))))
            if not pending:
                break
            key, started, future = pending.popleft()
            try:
                result = future.get(timeout=max(0, deadline - (perf_counter_ns() - started) / 1e9))
            except multiprocessing.TimeoutError as exc:
                raise TimeoutError("analysis worker deadline") from exc
            if write:
                write("observed", key, result)
            values.append(result)
        pool.close()
    except BaseException:
        pool.terminate()
        raise
    finally:
        pool.join()
    took = perf_counter_ns() - start
    return values, dict(
        host=host,
        requested=workers,
        admitted=width,
        limit_mib=memory,
        queue_cap=2 * width,
        wall_ns=took,
        items=len(values),
        scope="cpu-discovery",
    )


def _path(name):
    return ROOT / "inputs" / (name.replace("/", "--") + ".git")


def _source(origin):
    return snapshot(_path(origin), LOCK[origin])


def localization_control(files, sites):
    """Known-edit diagnostic on source statements. No policy predictions."""
    import ast
    from fractions import Fraction

    from .calibration import localize

    def lines(path, src):
        # Static proxy includes argument continuations and excludes standalone strings.
        nodes = list(ast.walk(ast.parse(src)))
        docs = {
            item.value
            for item in nodes
            if isinstance(item, ast.Expr)
            and isinstance(item.value, ast.Constant)
            and type(item.value.value) is str
        }
        return {
            (path, node.lineno)
            for node in nodes
            if isinstance(node, (ast.expr, ast.stmt))
            and node not in docs
            and not (isinstance(node, ast.Expr) and node.value in docs)
        }

    by_file = {}
    totals = Counter()
    n = 0
    unavailable = []
    for site in sites:
        edit = site["edit"]
        path, line = edit["path"], edit["line"]
        if path not in by_file:
            by_file[path] = lines(path, files[path])
        executable = by_file[path]
        if "start" in edit:
            # Localize in the task starter. A replacement can remove physical lines.
            if site.get("reason") == "invalid":
                unavailable.append([path, line])
                continue
            if any(c in edit[k] for c in ("\n", "\r") for k in ("before", "after")):
                executable = lines(path, mutation.apply(files, edit)[path])
        last = line + max(0, len(edit.get("after", "").splitlines()) - 1)
        changed_lines = range(line, last + 1)
        if edit.get("op") == "argument":
            # A separated swap retains all untouched operands and whitespace.
            changed_lines = [
                line + i
                for i, (old, new) in enumerate(
                    zip(edit["before"].splitlines(), edit["after"].splitlines(), strict=True)
                )
                if old != new
            ]
        truth = [(path, i) for i in changed_lines if (path, i) in executable]
        if not truth:
            unavailable.append([path, line])
            continue
        score = localize([(path, i, i) for _, i in truth], truth, executable)
        totals.update(
            dict(
                oracle_precision=score.precision,
                oracle_recall=score.recall,
                whole_precision=score.whole_precision,
                whole_recall=score.whole_recall,
            )
        )
        n += 1
    return dict(
        attempted=len(sites),
        localized=n,
        unavailable=unavailable,
        **{k: str(Fraction(v, n)) for k, v in totals.items()},
    )


def _slice_inverse(starter, markers):
    found = [(path, *match) for path, group in markers.items() for match in group]
    if len(found) != 1:
        return len(found), None, None
    path, start, end, token = found[0]
    text = starter[path]
    location = [path, text.count("\n", 0, start) + 1]
    return 1, location, {**starter, path: text[:start] + token + text[end:]}


def starters_with_markers(files, proposals, tree):
    """Evaluate a public constant-guard probe. Reuse unchanged file observations."""
    known = {}
    original_slices = {}
    for path, text in sorted(files.items()):
        if path_role(path) != "production":
            continue
        if matches := mutation.slice_markers(text):
            original_slices[path] = matches
        try:
            lines = mutation.constant_guard_lines(text)
        except (SyntaxError, ValueError, RecursionError):
            known[path] = None
        else:
            if lines:
                known[path] = lines
    starters = []
    for p in proposals:
        path = p["path"]
        try:
            changed, parsed = mutation.apply_tree(files, p)
            markers = {**known, path: mutation._guard_locations(parsed)}
            found = (
                None
                if None in markers.values()
                else [[name, n] for name, lines in sorted(markers.items()) for n in lines]
            )
        except (SyntaxError, ValueError, RecursionError):
            starters.append(dict(edit=p, reason="invalid"))
            continue
        overlay = hashlib.sha256(changed[path].encode()).hexdigest()
        count, location, repaired = _slice_inverse(
            changed, {**original_slices, path: mutation.slice_markers(changed[path])}
        )
        probe = dict(matches=count, location=location, restored=repaired == files)
        starters.append(
            dict(
                edit=p, starter=digest([tree, path, overlay]), marker_lines=found, slice_probe=probe
            )
        )
    return starters


def cpu_scan(args):
    origin, role = args
    if (origin, role) not in roster():
        raise ValueError("roster mismatch")
    begin = perf_counter_ns()
    cpu = process_time_ns()
    source, files = _source(origin)
    event = {"source": source, "role": role}
    if role != "sealed":
        root = package_root(files)
        if any(path_role(path) == "production" and not path.startswith(root) for path in files):
            raise ValueError("unregistered production file outside package")
        event["package_root"] = root
        g = graph.analyze(files)
        nodes = {x["name"]: x["path"] for x in g["definitions"]}
        units = coupling.sites(files)
        locations = {s.symbol for s in units}
        edges = [
            e
            for e in g["edges"]
            if {e["caller"], e["callee"]} <= locations and nodes[e["caller"]] != nodes[e["callee"]]
        ]
        proposals, projections = mutation.inventory(files)
        starters = starters_with_markers(files, proposals, source["tree"])
        hints = Counter(
            h
            for p, text in files.items()
            if p.startswith(root) and path_role(p) == "production" and p not in g["parse_errors"]
            for h in capabilities.hints(text)
        )
        event.update(
            graph=g,
            sites=starters,
            projected_input=digest(projections),
            location_control=localization_control(files, starters),
            dependency_sites=[asdict(s) for s in units],
            candidate_edges=edges,
            hints=dict(hints),
            history=history.scan(_path(origin), LOCK[origin]),
        )
    return event, dict(
        origin=origin,
        peak_bytes=peak_bytes(),
        cpu_ns=process_time_ns() - cpu,
        wall_ns=perf_counter_ns() - begin,
    )
