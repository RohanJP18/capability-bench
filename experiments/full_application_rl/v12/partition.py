"""Group split before policy selection. Evaluation has priority over training."""

import ast
from collections import Counter
from functools import lru_cache

from .generation import CONTRACTS, materialize, tree
from .sources import REPOS, ROOT, dump, snapshot_id
from .verification import connect, read, replace


def assignment(repo):
    if repo not in REPOS:
        raise ValueError("unknown repository")
    return {"toolz": "test", "inflection": "development"}.get(repo, "train")


@lru_cache(maxsize=512)
def fingerprint(key, value):
    c = CONTRACTS[key]
    before = tree(c.repo)[c.path]
    after = materialize(c.repo, {key: value})[c.path]

    def signature(text):
        node = next(
            n
            for n in ast.parse(text).body
            if isinstance(n, ast.FunctionDef) and n.name == c.function
        )
        node.name = "function"
        if ast.get_docstring(node) is not None:
            node.body.pop(0)
        return ast.dump(node)

    return snapshot_id([signature(before), signature(after)])


def separate(rows):
    protected = {}
    out = {}
    rejected = []
    for row in sorted(
        rows, key=lambda r: (["test", "development", "train"].index(assignment(r["repo"])), r["id"])
    ):
        i = row["id"]
        if i in out or i in rejected:
            raise ValueError("repeated identifier")
        split = assignment(row["repo"])
        if any(protected.get(k, split) != split for k in row["prints"]):
            rejected.append(i)
            continue
        out[i] = {**row, "split": split}
        for key in row["prints"]:
            protected[key] = split
    return out, rejected


def freeze():
    db = connect()
    allrows = read(db, "candidates")
    meta = read(db, "qualification")["run"]
    if snapshot_id(allrows) != meta["manifest"]:
        raise ValueError("stale qualification")
    rows = []
    for r in allrows.values():
        if r["status"] != "qualified":
            continue
        prints = [fingerprint(k, v) for k, v in r["edits"].items()]
        rows.append(
            {
                **r,
                "prints": prints,
                "structural": {"edited_functions": len(prints), "edited_files": len(r["files"])},
            }
        )
    out, blocked = separate(sorted(rows, key=lambda r: r["origin"] != "historical"))
    unique = {}
    duplicates = []
    for row in sorted(out.values(), key=lambda r: r["origin"] != "historical"):
        signature = tuple(row["prints"])
        if signature in unique:
            duplicates.append(row["id"])
        else:
            unique[signature] = row
    out = {r["id"]: r for r in unique.values()}
    summary = {
        "input": meta["manifest"],
        "hash": snapshot_id(out),
        "excluded": blocked,
        "duplicates": duplicates,
        "tasks": len(out),
        "origins": Counter(r["origin"] for r in out.values()),
        "splits": Counter(r["split"] for r in out.values()),
        "repositories": Counter(r["repo"] for r in out.values()),
        "unique_changed_functions": len({k for r in out.values() for k in r["functions"]}),
        "distinct_edits": len({p for r in out.values() for p in r["prints"]}),
        "multi_file": sum(len(r["files"]) > 1 for r in out.values()),
        "exclusions": Counter(r["status"] for r in allrows.values() if r["status"] != "qualified"),
    }
    replace(db, "partition", out)
    replace(db, "diversity", {"report": summary})
    (ROOT / "diversity.json").write_text(dump(summary))
    print(dump(summary))
    db.close()


if __name__ == "__main__":
    freeze()
