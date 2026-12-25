"""Public function-edit episodes. Candidate Python only runs in disposable Docker workers."""

import ast
import json
import sqlite3
from collections import Counter
from functools import lru_cache

from .curation import SENSITIVE
from .evaluation import start_tree, validate_submission
from .generation import CONTRACTS, task_view
from .sources import ROOT, dump, snapshot_id
from .verification import read

OUT = ROOT / "completion"
RULES = (
    "Repair each reported defect while preserving other behavior. Use only the "
    "supplied public source and examples. Submit one JSON array of edits. Each "
    "edit is [function_name, exact_unique_old_substring, replacement_substring]. "
    "Edits are sequential and scoped to the named function. Preserve the "
    "function signature and documentation. No imports, external effects or test "
    "edits. Return only the JSON array."
)
# Same functional contract or edit as a protected repository. Exclude all descendants.
PROTECTED = {"more.take", "more.nth", "humanize.ordinal", "boltons.ordinalize"}


def corpus():
    db = sqlite3.connect(
        (ROOT / "discovery.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1", uri=True
    )
    try:
        return read(db, "partition")
    finally:
        db.close()


def select(rows):
    eligible = [
        r
        for r in rows.values()
        if r["split"] == "train" and not PROTECTED.intersection(r["functions"])
    ]
    hist = json.loads((ROOT / "function_membership.json").read_text())
    # Prefer missing scripted coverage, then unique semantic pairs, then least served functions.
    seen = Counter()
    clusters = Counter()
    counts = Counter()
    groups = []
    for wave in range(10):
        used = set()
        group = []
        for repo, quota in (("humanize", 1), ("boltons", 3), ("more", 5)):
            for _ in range(quota):
                options = [
                    r
                    for r in eligible
                    if r["repo"] == repo and not used.intersection(r["functions"])
                ]
                if not options:
                    break

                def priority(r, wave=wave):
                    keys = tuple(r["functions"])
                    return (
                        r["origin"] != "historical",
                        clusters[keys],
                        max(seen[x] for x in r["prints"]),
                        sum(counts[k] for k in keys) / len(keys),
                        sum(hist[k]["wins"] / hist[k]["pairs"] for k in keys) / len(keys),
                        len(r["files"]) == 1,
                        snapshot_id([12, wave, r["id"]]),
                    )

                choice = min(options, key=priority)
                eligible.remove(choice)
                used.update(choice["functions"])
                group.append(choice["id"])
                counts.update(choice["functions"])
                seen.update(choice["prints"])
                clusters[tuple(choice["functions"])] += 1
        if group:
            groups.append(group)
    return groups


@lru_cache(maxsize=256)
def section(code, name):
    f = next(n for n in ast.parse(code).body if isinstance(n, ast.FunctionDef) and n.name == name)
    lines = code.splitlines(keepends=True)
    start = f.lineno - 1
    j = f.body[1 if ast.get_docstring(f) is not None else 0].lineno - 1
    return start, j, f.end_lineno, "".join(lines[start : f.end_lineno])


def packet(row):
    view = task_view(row)
    files = start_tree(row)
    view["source"] = {
        r["function"]: section(files[r["path"]], r["function"])[3] for r in view["requirements"]
    }
    if SENSITIVE.search(dump(view)):
        raise ValueError("sensitive")
    return view


def edge_packet(s):
    from .coupled import public

    prompt = public(s)
    prompt["source"] = {
        name: section(s["states"]["broken"][path], name)[3]
        for name, path in zip(s["functions"], s["files"], strict=True)
    }
    prompt["paths"] = dict(zip(s["functions"], s["files"], strict=True))
    if SENSITIVE.search(dump(prompt)):
        raise ValueError("sensitive")
    return prompt


def apply(row, edits):
    if row["origin"] == "dependency":
        initial = row["states"]["broken"]
        names = dict(zip(row["functions"], row["files"], strict=True))
    else:
        initial = start_tree(row)
        names = {CONTRACTS[k].function: CONTRACTS[k].path for k in row["functions"]}
    files = {p: initial[p] for p in row["files"]}
    if (
        not isinstance(edits, list)
        or not 1 <= len(edits) <= 8
        or len(dump(edits)) > 8000
        or SENSITIVE.search(dump(edits))
    ):
        raise ValueError("invalid action")
    for e in edits:
        if not isinstance(e, list) or len(e) != 3 or not all(type(t) is str for t in e):
            raise ValueError("invalid edit")
        name, old, new = e
        if name not in names or not old or old == new:
            raise ValueError("scope")
        path = names[name]
        lines = files[path].splitlines(keepends=True)
        _, lo, hi, _ = section(files[path], name)
        chunk = "".join(lines[lo:hi])
        if chunk.count(old) != 1:
            raise ValueError("anchor")
        updated = chunk.replace(old, new)
        lines[lo:hi] = [updated]
        code = "".join(lines)
        try:
            validate_submission([path], {path: code})
            after = section(code, name)
        except (StopIteration, IndexError, RecursionError) as exc:
            raise ValueError("invalid edit") from exc
        if after[1] != lo or after[2] != lo + len(updated.splitlines()):
            raise ValueError("outside function")
        body = ast.parse(after[3])
        for node in ast.walk(body):
            if (
                isinstance(
                    node, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.ClassDef)
                )
                or (
                    isinstance(node, ast.Name)
                    and node.id
                    in {
                        "eval",
                        "exec",
                        "__import__",
                        "open",
                        "globals",
                        "locals",
                        "getattr",
                        "setattr",
                        "compile",
                        "breakpoint",
                        "os",
                        "sys",
                        "subprocess",
                        "print",
                        "input",
                        "builtins",
                        "vars",
                        "exit",
                        "quit",
                        "inspect",
                        "help",
                        "dir",
                    }
                )
                or (
                    isinstance(node, ast.Attribute)
                    and node.attr.startswith("__")
                    and not (
                        name == "unique_everseen"
                        and ast.unparse(node) == "seen.__contains__"
                        and updated.count(".__contains__") == chunk.count(".__contains__") == 1
                    )
                )
            ):
                raise ValueError("outside edit language")
        files[path] = code
    validate_submission(row["files"], files)
    if all(v == initial[p] for p, v in files.items()):
        raise ValueError("unchanged")
    return files


def immutable(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    payload = (dump(data) + "\n").encode()
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError("immutable evidence drift")
    else:
        with path.open("xb") as f:
            f.write(payload)


def prepare():
    rows = corpus()
    packets = []
    for i, group in enumerate(select(rows)):
        content = {"instructions": RULES, "tickets": [packet(rows[k]) for k in group]}
        immutable(OUT / "public" / f"{i}.json", content)
        packets.append(dict(group=i, digest=snapshot_id(content), tickets=group))
    immutable(
        OUT / "expert_protocol.json",
        dict(
            authors="Codex, fresh independent contexts per batch",
            groups=packets,
            quota_per_function_set=3,
            quota_per_function=14,
            one_submission=True,
            repeat=2,
            verifier="private behavior and native inventory in fresh containers",
        ),
    )
    print(
        len(packets), sum(len(x["tickets"]) for x in packets), [len(x["tickets"]) for x in packets]
    )


if __name__ == "__main__":
    prepare()


def edge_batches():
    from .coupled import chain, generate

    tasks = generate() + [chain()]
    return [[tasks[i] for i in group] for group in ((0, 1, 2, 7), (3, 4, 5, 8), (6, 9))]


def prepare_edges():
    plans = []
    for i, items in enumerate(edge_batches(), start=10):
        content = dict(instructions=RULES, tickets=[edge_packet(t) for t in items])
        immutable(OUT / "public" / f"{i}.json", content)
        plans.append(dict(group=i, digest=snapshot_id(content), tickets=[t["id"] for t in items]))
    immutable(
        OUT / "edge_expert_protocol.json",
        dict(
            groups=plans,
            one_submission=True,
            repeat=2,
            eligibility=(
                "Controls and both native positives must pass before inclusion. Third "
                "boundary required only on development ceiling."
            ),
            source="Codex independent expert contexts",
        ),
    )
