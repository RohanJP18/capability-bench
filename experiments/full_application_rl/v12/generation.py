"""Content-addressed function edits and bounded, evidence-guided pairing."""

import ast
from functools import lru_cache

from .contracts import catalog
from .sandbox import source
from .sources import REPOS, snapshot_id

CONTRACTS = catalog()


@lru_cache(maxsize=10)
def tree(repo, base=False):
    return source(repo, not base and bool(REPOS[repo][2]))


@lru_cache(maxsize=256)
def bounds(text, function):
    f = next(
        n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == function
    )
    return f.body[0].lineno - 1, f.end_lineno


def normalized(text):
    return ast.dump(ast.parse(text))


def splice(text, function, old, new):
    start, end = bounds(text, function)
    lines = text.splitlines(keepends=True)
    chunk = "".join(lines[start:end])
    if old not in chunk or old == new:
        raise ValueError("absent or unchanged anchor")
    result = "".join(lines[:start]) + chunk.replace(old, new) + "".join(lines[end:])
    try:
        ast.parse(result)
    except SyntaxError as e:
        raise ValueError("invalid edit") from e
    return result


def materialize(repo, edits):
    files = {}
    for key, value in edits.items():
        c = CONTRACTS[key]
        if c.repo != repo:
            raise ValueError("wrong repository")
        if value == "@parent":
            if len(edits) != 1 or not REPOS[repo][2]:
                raise ValueError("invalid parent")
            files[c.path] = tree(repo, True)[c.path]
        else:
            files[c.path] = splice(files.get(c.path, tree(repo)[c.path]), c.function, c.good, value)
    return files


def candidate(edits, parents=()):
    keys = sorted(edits)
    repo = CONTRACTS[keys[0]].repo
    files = materialize(repo, edits)
    origin = (
        "compound" if parents else ("historical" if "@parent" in edits.values() else "procedural")
    )
    ref = REPOS[repo][1] if origin == "historical" else REPOS[repo][2] or REPOS[repo][1]
    return dict(
        id=snapshot_id([repo, ref, files]),
        repo=repo,
        revision=ref,
        origin=origin,
        functions=keys,
        edits=edits,
        files=sorted(files),
        parents=list(parents),
    )


def singles():
    for key, c in CONTRACTS.items():
        if key in ("boltons.split_iter", "more.interleave_evenly"):
            yield candidate({key: "@parent"})
        for fault in c.faults:
            yield candidate({key: fault})


def compose(rows, limit=500, seed=12):
    if limit < 1:
        return
    ordered = sorted(rows, key=lambda r: snapshot_id([seed, r["id"]]))
    emitted = 0
    for offset in range(1, len(ordered)):
        for a, b in zip(ordered, ordered[offset:], strict=False):
            if a["repo"] != b["repo"] or set(a["functions"]) & set(b["functions"]):
                continue
            if not a["failed"] or not b["failed"] or set(a["failed"]) & set(b["failed"]):
                continue
            if "historical" in (a.get("origin"), b.get("origin")):
                continue
            yield a, b
            emitted += 1
            if emitted == limit:
                return


def task_view(row):
    public = []
    for key in row["functions"]:
        c = CONTRACTS[key]
        i = row["visible"][key]
        call, expected = c.cases[i]
        public.append(
            dict(
                module=c.module,
                path=c.path,
                function=c.function,
                requirement=c.requirement,
                example=call,
                expected=repr(expected),
            )
        )
    return {"task": row["id"], "repository": row["repo"], "requirements": public}


def checks(repo):
    return {
        f"{key}/{i}": (c.module, expr, repr(expected))
        for key, c in CONTRACTS.items()
        if c.repo == repo
        for i, (expr, expected) in enumerate(c.cases)
    }
