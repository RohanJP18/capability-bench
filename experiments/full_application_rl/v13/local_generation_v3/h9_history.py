"""H9 discovery from registered development mirrors. No checkouts or imported project code."""

import ast
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
from itertools import zip_longest
from pathlib import PurePosixPath
from textwrap import dedent

from ..history import _git, _objects
from ..local_generation import sources
from . import decode, digest, encode, h8_sources, require

SEED = "h9-feature-pilot-01"
EXAMPLES = ("40127ac6de73750b573c7a93224c0c88cf232f7b", "365c9b886858bcdb6da2bc29a6bd60331dab705c")
BASE = h8_sources.INTAKE.parent
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def identity(kind, payload):
    require(type(kind) is str and re.fullmatch(r"[a-z][a-z0-9_/-]*", kind), "bad H9 domain")
    return digest(
        b"".join(
            len(raw).to_bytes(8, "big") + raw
            for raw in (("h9/v1/" + kind).encode(), encode(payload))
        )
    )


def seed(kind, value):
    return identity("seed", [kind, SEED, value])


def healthy():
    path = BASE / "coverage-01/study.sqlite3"
    require(
        path.is_file() and not path.with_name(path.name + "-wal").exists(),
        "coverage database unavailable or active",
    )
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        return [
            n
            for n, v in db.execute(
                "select slot,result from jobs where kind='source' and state='complete' "
                "order by slot"
            )
            if "tests" in decode(v)
        ]


def repo(pin):
    require(pin["split"] == "development", "reserved origin")
    return (
        h8_sources.mirror(h8_sources._pin(pin))
        if pin.get("ancestors")
        else sources.repo(pin["origin"])
    )


def origins(names):
    """Verify registration and ancestry before visiting any candidate."""
    check = h8_sources.preflight(sorted(names))
    catalog = h8_sources.catalog(include_reserved=True)
    prior = [catalog[n] for n in check["confirmation"]]
    rows = []
    failures = {}
    for name in sorted(names):
        try:
            pin = catalog[name]
            snapshot, _, _, ancestry = h8_sources.load(name)
            rows.append(
                dict(
                    origin=name,
                    split="development",
                    revision=pin["revision"],
                    ancestors=sorted(ancestry),
                    snapshot=snapshot,
                    roots=pin["roots"],
                    license=pin["license"],
                )
            )
        except (ValueError, OSError, SyntaxError) as exc:
            failures[name] = str(exc)[:140] or type(exc).__name__
    registered = h8_sources.register(rows + prior, [], {})
    permitted = {
        r["origin"]: {k: v for k, v in r.items() if k != "ancestors"}
        for r in registered
        if r["split"] == "development"
    }
    return dict(sources=permitted, failures=failures, reserve=check["reserve_id"])


def entries(raw):
    # Consume a filename only after a raw metadata record. A file can itself
    # begin with CHANGE, so searching the binary stream for a marker loses rows.
    fields = iter(raw.split(b"\0"))
    ids = []
    paths = {}
    for field in fields:
        if not field:
            continue
        if field.startswith(b"CHANGE"):
            if len(ids) >= 2:
                yield ids[0], ids[1], paths
            ids = field[6:].decode().split()
            require(ids and all(sources.OID.fullmatch(oid) for oid in ids), "bad revision")
            paths = {}
        else:
            require(ids and field.lstrip().startswith(b":"), "bad raw record")
            _, _, old, new, _ = field.strip().split()
            name = next(fields, b"").decode()
            require(name and name not in paths, "invalid changed path")
            paths[name] = [old.decode(), new.decode()]
    if len(ids) >= 2:
        yield ids[0], ids[1], paths


def is_test(path):
    p = PurePosixPath(path)
    return p.suffix == ".py" and bool(
        set(p.parts[:-1]) & {"tests", "test", "testing"}
        or p.name.startswith("test_")
        or p.name.endswith("_test.py")
    )


def is_doc(path):
    return path.lower().startswith(("doc/", "docs/", "readme")) and path.lower().endswith(
        (".md", ".rst", ".txt")
    )


def definitions(tree, prefix=""):
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            yield from definitions(node, prefix + node.name + "::")
        if isinstance(node, FUNCTIONS):
            yield prefix + node.name, node


def calls(node):
    return sorted(
        {
            ast.unparse(n.func).rsplit(".", 1)[-1]
            for n in ast.walk(node)
            if isinstance(n, ast.Call)
            and isinstance(n.func, (ast.Name, ast.Attribute))
            and not ast.unparse(n.func).rsplit(".", 1)[-1].startswith(("assert", "_"))
        }
    )


def assertion(n):
    return (
        isinstance(n, ast.Assert)
        or isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr.startswith("assert")
    )


class _Normalize(ast.NodeTransformer):
    """Normalize local bindings and values while retaining public calls and operators."""

    def __init__(self, fn):
        names = [n.arg for n in ast.walk(fn) if isinstance(n, ast.arg)]
        names.extend(
            n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
        )
        self.local = {name: f"v{i}" for i, name in enumerate(dict.fromkeys(names))}

    def visit_Name(self, n):
        n.id = self.local.get(n.id, n.id)
        return n

    def visit_Constant(self, n):
        if type(n.value) not in (bool, type(None)):
            n.value = type(n.value).__name__
        return n


@lru_cache(maxsize=64)
def _analyze(raw, is_suite):
    """Keep only immutable tuples. The same blob often appears in adjacent revisions."""
    facts = []
    for name, fn in definitions(ast.parse(raw)):
        if is_suite and (not fn.name.startswith("test_") or not any(map(assertion, ast.walk(fn)))):
            continue
        program = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
        targets = tuple(calls(fn))
        normalized = _Normalize(fn).visit(ast.Module(body=program, type_ignores=[]))
        facts.append(
            (name, digest(ast.dump(normalized).encode()), targets, fn.lineno, fn.end_lineno)
        )
    return tuple(facts)


def _functions(files, roots):
    prod, tests = {}, {}
    for path, raw in sorted(files.items()):
        if (
            not path.endswith(".py")
            or b"generated by" in raw[:300].lower()
            or b"do not edit" in raw[:300].lower()
        ):
            continue
        is_suite = is_test(path)
        if not is_suite and not h8_sources._production(path, roots):
            continue
        analyze = _analyze if len(raw) <= 512 << 10 else _analyze.__wrapped__
        for name, shape, targets, start, end in analyze(raw, is_suite):
            (tests if is_suite else prod)[path + "::" + name] = dict(
                shape=shape, operations=list(targets), start=start, end=end
            )
    return prod, tests


def classify(parent, child, roots):
    old, prior = _functions(parent, roots)
    new, after = _functions(child, roots)

    def delta(left, right):
        seen = {r["shape"] for r in left.values()}
        out = {}
        for k, r in right.items():
            if r["shape"] not in seen:
                seen.add(r["shape"])
                out[k] = r
        return out

    changed = delta(old, new)
    tests = delta(prior, after)
    require(len(changed) >= 2, "fewer than two distinct operations")
    require(len(tests) >= 3, "fewer than three distinct test behaviors")
    joint = any(len(t["operations"]) >= 2 for t in tests.values())
    multi = len({p.split("::")[0] for p in changed}) >= 2
    require(multi or joint, "no combined operation in single-file change")
    fragments = []
    split = {}
    for key, op in sorted(changed.items()):
        path = key.partition("::")[0]
        if path not in split:
            split[path] = child[path].decode().splitlines()
        lines = split[path]
        fragments.append(dedent("\n".join(lines[op["start"] - 1 : op["end"]])))
    return dict(
        implementation="\n".join(fragments),
        stream="multi" if multi else "single",
        tests=tests,
        operations=changed,
        groups=min(5, len(tests)),
        joint=joint,
        modified=sorted(tests.keys() & prior.keys()),
    )


def order(leads):
    buckets = defaultdict(list)
    for row in leads:
        buckets[row["family"]].append(row)
    keys = sorted(buckets, key=lambda n: (seed("family", n), n))

    def rank(r):
        return (
            r["stream"] != "multi",
            -min(r["groups"], 5),
            not r["joint"],
            seed("lead", r["id"]),
            r["id"],
        )

    return [
        r
        for batch in zip_longest(*(sorted(buckets[k], key=rank) for k in keys))
        for r in batch
        if r
    ]


def _read_change(path, changes, roots):
    selected = {
        k: v
        for k, v in changes.items()
        if is_doc(k) or is_test(k) or h8_sources._production(k, roots)
    }
    require(len(selected) <= 100, "oversized change")
    for name in selected:
        sources.safe(name)
    blobs = _objects(
        path, sorted({oid for ids in selected.values() for oid in ids if oid.strip("0")}), "blob"
    )
    return [{k: blobs[ids[i]] for k, ids in selected.items() if ids[i] in blobs} for i in (0, 1)]


def discover(pins, policy, seen):
    limit = policy["history"]
    require(type(limit) is int and 1 <= limit <= 200, "history cap")
    catalog = h8_sources.catalog()
    candidates = []
    losses = []
    counts = {}
    for n, pin in sorted(pins.items()):
        path = repo(catalog[n])
        roots = pin["roots"]
        totals = Counter()
        try:
            raw = _git(
                path,
                "log",
                "--first-parent",
                "--diff-merges=first-parent",
                "--no-renames",
                "--no-ext-diff",
                "--no-textconv",
                "--format=%x00CHANGE%H %P",
                "--raw",
                "--no-abbrev",
                "-z",
                f"-{limit}",
                pin["revision"],
                "--",
            )
            history = list(entries(raw))
        except (OSError, ValueError) as e:
            losses.append(dict(origin=n, reason=str(e)))
            continue
        for rev, parent, files in history:
            totals["visited"] += 1
            try:
                require(
                    any(map(is_test, files))
                    and any(h8_sources._production(f, roots) for f in files),
                    "no production/test pair",
                )
                totals["pair"] += 1
                before, after = _read_change(path, files, roots)
                details = classify(before, after, roots)
                totals["structural"] += 1
                if rev in seen:
                    totals["exposed"] += 1
                entry = dict(
                    origin=n,
                    family=pin["family"],
                    roots=roots,
                    parent=parent,
                    child=rev,
                    changes=files,
                    **details,
                )
                candidates.append(dict(entry, id=identity("change", entry)))
                totals[details["stream"]] += 1
            except (SyntaxError, ValueError, RecursionError, OverflowError) as exc:
                losses.append(
                    dict(origin=n, child=rev, reason=str(exc)[:140] or type(exc).__name__)
                )
        counts[n] = dict(totals)
    return dict(leads=order(candidates), counts=counts, losses=losses)
