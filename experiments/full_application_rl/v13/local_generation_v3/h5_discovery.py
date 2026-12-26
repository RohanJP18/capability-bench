"""Private H history profiles. Static signals are hypotheses, never tier evidence."""

import ast
import json
import warnings
from collections import Counter, defaultdict
from itertools import batched

from ..history import _objects
from ..local_generation import generators, sources
from . import digest, key, need, require
from .source_tasks import build_history_task

# Exact ordered export from run 51910699222. Changing the cohort requires a new study.
INDEX_SHA256 = "eba18bd7c2418c1c5cf4adcd90a25c59adeaa6f681614042639d13a395912248"


def load_index(path):
    require(path.stat().st_size <= 32 << 20, "oversized discovery index")
    raw = path.read_bytes()
    require(digest(raw) == INDEX_SHA256, "different discovery cohort or order")
    result = defaultdict(list)
    for i, line in enumerate(raw.splitlines(), 1):
        row = json.loads(line)
        require(row["candidate_index"] == i)
        result[row["origin"]].append(row)
    require(set(result) == {s["origin"] for s in sources.H_SOURCE_POOL})
    return result


def _functions(raw):
    if len(raw) > 2 << 20:
        raise ValueError("module analysis limit")
    out = {}

    def visit(scope, prefix):
        for node in scope.body:
            if isinstance(node, ast.ClassDef):
                visit(node, prefix + node.name + ".")
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + node.name
                if name in out:
                    name += "#" + str(node.lineno)
                out[name] = node

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        visit(ast.parse(raw), "")
    return out


def analyze(before, after):
    """Compare function bodies and signatures. Do not import the project."""
    require(before.keys() == after.keys() and 1 <= len(before) <= 8)
    changes, names, calls, signals = set(), defaultdict(set), set(), set()
    try:
        for path in sorted(before):
            left, right = _functions(before[path]), _functions(after[path])
            for name in sorted(left.keys() | right.keys()):
                if name in left and name in right and ast.dump(left[name]) == ast.dump(right[name]):
                    continue
                ident = path + ":" + name
                changes.add(ident)
                names[name.split(".")[-1]].add(ident)
                for fn in (left.get(name), right.get(name)):
                    if fn is None:
                        continue
                    for item in ast.walk(fn):
                        if isinstance(item, (ast.Compare, ast.Slice)):
                            signals.add("boundary")
                        if isinstance(item, (ast.For, ast.While, ast.comprehension, ast.AsyncFor)):
                            signals.add("iteration")
                        if isinstance(item, (ast.Subscript, ast.Attribute)) and isinstance(
                            item.ctx, (ast.Store, ast.Del)
                        ):
                            signals.add("state_write")
                        if isinstance(item, ast.Call):
                            if isinstance(item.func, ast.Name):
                                calls.add((ident, item.func.id))
                            elif isinstance(item.func, ast.Attribute):
                                calls.add((ident, item.func.attr))
    except (SyntaxError, ValueError, RecursionError, UnicodeError, LookupError):
        return dict(function_count=None, reason="unparsed_module", demonstrated=[])
    edges = sorted(
        [caller, next(iter(names[name]))]
        for caller, name in calls
        if len(names[name]) == 1 and caller not in names[name]
    )
    return dict(
        function_count=len(changes),
        functions=sorted(changes),
        possible_calls=edges,
        signals=sorted(signals),
        demonstrated=[],
    )


def related(rows):
    by_commit = {(r["origin"], r["fix"]): r for r in rows if "fix" in r}
    return sorted(
        [p["fix"], r["fix"]]
        for r in by_commit.values()
        if (p := by_commit.get((r["origin"], r["parent"]))) and set(p["issues"]) & set(r["issues"])
    )


def _match(source, rows):
    """Rejoin protected commit identities without disclosing titles in exports."""
    leads = generators.history_leads(source, max_production_files=8)["leads"]
    p = sources.repo(source.record["plan"]["origin"])
    by_signature = defaultdict(list)
    for group in batched(leads, 128):
        commits = _objects(p, [lead["fix"] for lead in group], "commit")
        for lead in group:
            msg = commits[lead["fix"]].partition(b"\n\n")[2].decode(errors="replace").strip()
            by_signature[
                (
                    tuple(sorted(e["path"] for e in lead["production"])),
                    tuple(sorted(e["path"] for e in lead["tests"])),
                    msg,
                )
            ].append(lead)
    for row in rows:
        if "rejection" in row:
            continue
        msg = (
            row["prompt"]
            .split("Upstream repair request:\n", 1)[1]
            .rsplit("\n\nThe upstream tests", 1)[0]
        )
        group = by_signature[tuple(row["production_paths"]), tuple(row["test_paths"]), msg]
        need(group, "unresolved history identity")
        if len(group) > 1:
            restored = {r["fix"]: r for r in generators.restore(source, group)}
            matches = []
            for lead in group:
                from . import Hold

                try:
                    task = build_history_task(source, lead, restored[lead["fix"]])
                except Hold:
                    continue
                if task["task_id"] == row["task_id"]:
                    matches.append(lead)
            need(len(matches) == 1, "ambiguous history identity")
            group = matches
        yield row, group[0]


def profile(spec, rows, fingerprints):
    source = sources._read(spec)
    repo = sources.repo(spec["origin"])
    output = [r for r in rows if "rejection" in r]
    for group in batched(_match(source, rows), 8):
        edits = [edit for _, lead in group for edit in lead["production"]]
        ids = sorted({e[side] for e in edits for side in ("before", "after")})
        try:
            blobs = _objects(repo, ids, "blob")
        except ValueError:
            blobs = {}
        for row, lead in group:
            if not blobs:
                batch = _objects(
                    repo,
                    sorted({e[side] for e in lead["production"] for side in ("before", "after")}),
                    "blob",
                )
            else:
                batch = blobs
            old, new = (
                {e["path"]: batch[e[side]] for e in lead["production"]}
                for side in ("before", "after")
            )
            exact, shape = fingerprints(dict(source=row, starter_files=old, reference_files=new))
            output.append(
                dict(
                    {k: v for k, v in row.items() if k not in ("prompt", "seconds")},
                    revision=spec["revision"],
                    source_id=source.id,
                    fix=lead["fix"],
                    parent=lead["parent"],
                    issues=lead["issues"],
                    exact_edit=exact,
                    shape=shape,
                    analysis=analyze(old, new),
                )
            )
    need(len(output) == len(rows))
    return sorted(output, key=lambda r: r["candidate_index"])


def hydrate(row):
    """Full independent restoration is mandatory before creating an edition."""
    spec = next(s for s in sources.H_SOURCE_POOL if s["origin"] == row["origin"])
    source = sources._read(spec)
    lead = next(
        candidate
        for candidate in generators.history_leads(source, max_production_files=8)["leads"]
        if candidate["fix"] == row["fix"]
    )
    task = build_history_task(source, lead, generators.restore(source, [lead])[0])
    require(
        task["task_id"] == row["task_id"] and task["source"]["starter_root"] == row["starter_root"],
        "reconstruction mismatch",
    )
    for field in (
        "origin",
        "production_paths",
        "test_paths",
        "production_edit_bytes",
        "test_edit_bytes",
        "changed_test_case_count",
    ):
        require(task["source"][field] == row[field], "source measurements differ")
    return task


def summary(rows):
    tasks = [r for r in rows if "rejection" not in r]
    eligible = [r for r in tasks if r["analysis"]["function_count"] is not None]
    counts = Counter(r["origin"] for r in tasks)
    return dict(
        attempts=len(rows),
        reconstructions=len(tasks),
        eligible_profiles=len(eligible),
        distinct_profiled_starters=len({r["starter_root"] for r in eligible}),
        distinct_starters=len({r["starter_root"] for r in tasks}),
        projects=len(counts),
        largest_project=max(counts.values(), default=0),
        distinct_edits=len({r["exact_edit"] for r in tasks}),
        distinct_shapes=len({r["shape"] for r in tasks}),
        size_screen=sum(r["tier"] == "advanced" for r in tasks),
        possible_dependencies=sum(bool(r["analysis"].get("possible_calls")) for r in eligible),
        signals=dict(Counter(s for r in eligible for s in r["analysis"]["signals"])),
        linked_suggestions=len(related(tasks)),
        rejections=dict(Counter(r["rejection"] for r in rows if "rejection" in r)),
        verified_tasks=0,
        admitted_seats=0,
        agent_runs=0,
        demonstrated_mechanisms=[],
        observed_outcomes=[],
    )


def identity(rows):
    return key("h5-discovery-stream", [key("h5-profile", r) for r in rows])
