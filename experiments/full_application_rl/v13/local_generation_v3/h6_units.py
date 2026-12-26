"""Recover exact historical function replacements without executing project code."""

import ast
import warnings
from itertools import pairwise

from ..history import _objects
from ..local_generation import sources
from . import h5_discovery, need, require


def _bounds(node):
    start = min([node.lineno] + [d.lineno for d in node.decorator_list])
    return start - 1, node.end_lineno


def split(old, new):
    """Return the source order and every combination for two or three edited functions."""
    before, after = h5_discovery._functions(old), h5_discovery._functions(new)
    need(before.keys() == after.keys(), "added_removed_or_renamed")
    need(not any("#" in name for name in before), "ambiguous_definition")
    edits = []
    original, updated = old.splitlines(keepends=True), new.splitlines(keepends=True)
    for name, fn in before.items():
        target = after[name]
        if ast.dump(fn) == ast.dump(target):
            continue
        start, end = _bounds(fn)
        left, right = _bounds(target)
        edits.append((start, end, name, updated[left:right]))
    edits.sort()
    need(len(edits) in (2, 3), "unsupported_unit_count")
    need(all(a[1] <= b[0] for a, b in pairwise(edits)), "overlapping_units")
    variants = []
    for mask in range(1 << len(edits)):
        parts = original.copy()
        for bit in reversed(range(len(edits))):
            start, end, _, replacement = edits[bit]
            if mask & (1 << bit):
                parts[start:end] = replacement
        raw = b"".join(parts)
        need(len(raw) <= 4 << 20, "oversized_variant")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            ast.parse(raw)
        variants.append(raw)
    need(variants[0] == old and variants[-1] == new, "unrelated_edits")
    need(len(set(variants)) == len(variants), "duplicate_variants")
    return [e[2] for e in edits], variants


def history(row):
    """Bounded lookup for screening only. Full hydration is required before execution."""
    require(len(row["production_paths"]) == 1)
    path = sources.safe(row["production_paths"][0])
    repo = sources.repo(row["origin"])
    ids = []
    for commit in (row["parent"], row["fix"]):
        require(bool(sources.OID.fullmatch(commit)))
        index = sources.entries(
            sources._git(repo, "ls-tree", "-l", "-z", commit, "--", ":(literal)" + path)
        )
        require(set(index) == {path} and index[path][1] <= 2 << 20)
        ids.append(index[path][0])
    blobs = _objects(repo, ids, "blob")
    return split(*(blobs[oid] for oid in ids))
