"""Read private, untrusted discovery leads from local bare Git archives only."""

import ast
import io
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .records import path_role, test_files

_OID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_LINK = re.compile(rb"\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?)\s*:?\s+#([1-9]\d{0,11})\b", re.I)


def _git(repo: Path, *args: str, data: bytes = b"") -> bytes:
    # Do not let the caller's working tree, alternate object store or a
    # partial clone's fetch helper affect the inspected object graph.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_OPTIONAL_LOCKS="0",
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
    )
    result = subprocess.run(
        [
            "git",
            "--no-replace-objects",
            "--no-lazy-fetch",
            "--git-dir",
            str(repo),
            "-c",
            "core.fsmonitor=false",
            *args,
        ],
        env=env,
        capture_output=True,
        input=data,
        timeout=60,
    )
    if result.returncode or len(result.stdout) > 32 << 20:
        raise ValueError("unavailable or excessive local Git data")
    return result.stdout


def _objects(repo: Path, ids: list[str], kind: str) -> dict[str, bytes]:
    if not ids:
        return {}
    request = "".join(oid + "\n" for oid in ids).encode()
    sizes = _git(repo, "cat-file", "--batch-check", data=request).splitlines()
    total = 0
    for oid, line in zip(ids, sizes, strict=True):
        name, obj_type, size = line.decode().split()
        total += int(size)
        if (name, obj_type) != (oid, kind) or total > 16 << 20:
            raise ValueError("unexpected object or byte limit")
    stream = io.BytesIO(_git(repo, "cat-file", "--batch", data=request))
    blobs = {}
    for oid, expected in zip(ids, sizes, strict=True):
        if stream.readline() != expected + b"\n":
            raise ValueError("object metadata drift")
        blobs[oid] = stream.read(int(expected.split()[-1]))
        if stream.read(1) != b"\n":
            raise ValueError("truncated object")
    return blobs


def _edits(repo, ids):
    """One batched, NUL-framed diff on commits with one complete parent."""
    changes = {oid: [] for oid in ids}
    if not changes:
        return changes
    raw = _git(
        repo,
        "diff-tree",
        "--stdin",
        "-r",
        "--raw",
        "--no-abbrev",
        "-z",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--ignore-submodules=none",
        data="".join(oid + "\n" for oid in ids).encode(),
    )
    parts = iter(raw.split(b"\0"))
    child = None
    for part in parts:
        if not part:
            break
        if not part.startswith(b":"):
            child = part.decode()
            if child not in changes:
                raise ValueError("unexpected commit")
            continue
        old, new, before, after, status = part[1:].decode().split()
        path = next(parts).decode()
        if (
            not unicodedata.is_normalized("NFC", path)
            or "\\" in path
            or ":" in path
            or any(p in {"", ".", "..", ".git"} for p in path.lower().split("/"))
        ):
            raise ValueError("unsafe path")
        changes[child].append(
            dict(path=path, before=before, after=after, status=status, old_mode=old, new_mode=new)
        )
    return changes


def _role(name, *, native=()):
    return path_role(name, native=native)


def scan(repo: Path, revision: str, limit: int = 200, *, native=()) -> list[dict]:
    """Newest first. References and filenames are hints, never issue or test evidence."""
    native = test_files(native)
    if type(limit) is not int or not 1 <= limit <= 200 or not _OID.fullmatch(revision):
        raise ValueError("require a pinned revision and 1..200 records")
    if _git(repo, "rev-parse", "--is-bare-repository").strip() != b"true":
        raise ValueError("bare repository required")
    lines = _git(repo, "rev-list", "--first-parent", "--parents", f"-n{limit}", revision, "--")
    ancestry = {oid: rest for oid, *rest in (row.split() for row in lines.decode().splitlines())}
    if next(iter(ancestry), None) != revision:
        raise ValueError("revision must identify a commit")
    rows = []
    for oid, obj in _objects(repo, list(ancestry), "commit").items():
        headers, _, message = obj.partition(b"\n\n")
        parents = [s[7:].decode() for s in headers.splitlines() if s.startswith(b"parent ")]
        tree = headers.splitlines()[0][5:].decode()
        missing = parents != ancestry[oid]
        links = sorted({int(x) for x in _LINK.findall(message)})
        issues = sorted({int(x) for x in re.findall(rb"(?<![\w./])#([1-9]\d{0,11})\b", message)})
        reasons = []
        if missing:
            reasons.append("missing_ancestry")
        if len(parents) != 1:
            reasons.append("merge" if parents else "root")
        rows.append(
            dict(
                child=oid,
                tree=tree,
                parents=parents,
                missing_ancestry=missing,
                parent=parents[0] if len(parents) == 1 else None,
                reasons=reasons,
                issues=issues,
                links=links,
                qualified=False,
                feature_lead=bool(re.search(rb"\b(add(?:ed|s)?|feature|support)\b", message, re.I)),
            )
        )
    changes = _edits(repo, [r["child"] for r in rows if not r["reasons"]])
    for row in rows:
        edits = row["edits"] = changes.get(row["child"], [])
        reasons = row["reasons"]
        for role in ("production", "tests"):
            row[role] = [e["path"] for e in edits if _role(e["path"], native=native) == role]
        if len({e["path"].casefold() for e in edits}) != len(edits):
            reasons.append("path_collision")
        if not 1 <= len(row["production"]) <= 3:
            reasons.append("production_scope")
        if any(
            e["new_mode"] not in {"100644", "100755"}
            or e["old_mode"] not in {"000000", e["new_mode"]}
            for e in edits
        ):
            reasons.append("unsupported_mode")
        if not row["tests"]:
            reasons.append("no_test_delta")
        row["history_lead"] = not reasons
        row["feature_hint"] = row["feature_lead"]
        row["feature_lead"] &= row["history_lead"]
        if len(row["links"]) != 1:
            reasons.append("no_unique_issue_link")
        reasons.extend(("unverified_issue_revision", "unverified_behavior"))
    return rows


@dataclass(frozen=True)
class Change:
    """Restricted projection of touched Python files, not a public workspace."""

    parent: str
    child: str
    before: dict[str, bytes]
    after: dict[str, bytes]
    tests_before: dict[str, bytes]
    tests_after: dict[str, bytes]


def reconstruct(repo: Path, lead: dict, *, native=()) -> Change:
    """Re-read the child's unique ancestry and object IDs before resolving any bytes."""
    (row,) = scan(repo, lead["child"], 1, native=native)
    if (
        row != lead
        or not row["parent"]
        or row["missing_ancestry"]
        or any(r in row["reasons"] for r in ("path_collision", "unsupported_mode"))
        or len(row["production"]) > 3
    ):
        raise ValueError("drift or unsupported change")
    names = set(row["production"] + row["tests"])
    edits = [e for e in row["edits"] if e["path"] in names]
    ids = sorted({e[side] for e in edits for side in ("before", "after") if e[side].strip("0")})
    blobs = _objects(repo, ids, "blob")
    result = []
    for role in ("production", "tests"):
        for side in ("before", "after"):
            files = {
                e["path"]: blobs[e[side]]
                for e in edits
                if e["path"] in row[role] and e[side] in blobs
            }
            for path, data in files.items():
                ast.parse(data.decode("utf-8-sig"), filename=path)
            result.append(files)
    return Change(row["parent"], row["child"], *result)


def linked_intervals(rows):
    """Yield chronological candidates across unbroken changes, newest endpoint first.

    An issue number is a lead only. Reconstruct each original object and require
    independent issue-version, test and regression evidence before admission.
    """
    if len(rows) > 200 or len({row["child"] for row in rows}) != len(rows):
        raise ValueError("duplicate or excessive history")
    for end, head in enumerate(rows):
        prod, links, refs = set(), set(), set()
        test = feature = False
        next_id = head["child"]
        for start in range(end, len(rows)):
            row = rows[start]
            if (
                next_id != row["child"]
                or not row["parent"]
                or row["parents"] != [row["parent"]]
                or row["missing_ancestry"]
                or {"unsupported_mode", "path_collision"} & set(row["reasons"])
                or not row["edits"]
                or {x["path"] for x in row["edits"]} != set(row["production"] + row["tests"])
            ):
                break
            next_id = row["parent"]
            prod.update(row["production"])
            links.update(row["links"])
            refs.update(row["issues"])
            if len(prod) > 3 or len(links | refs) > 1:
                break
            test |= bool(row["tests"])
            feature |= row["feature_hint"]
            if start > end and prod and test and feature and len(links) == 1:
                yield next(iter(links)), tuple(reversed(rows[end : start + 1]))
