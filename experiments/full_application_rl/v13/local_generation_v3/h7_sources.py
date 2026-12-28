"""Private H7 supplemental discovery. No registration in the H6 reader or roster."""

import ast
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from .. import history
from ..local_generation import generators, sources
from . import Hold, digest, key, require, source_tasks, valid_id

REGISTRY = Path(__file__).with_suffix(".json")
# SHA-256 of the complete reviewed MIT terms after whitespace normalization.
MIT_TERMS = "fe2a9817987f862eaced948f0468c7f51d2fedfc48c5c505b246a49a3870e9a5"
DEPTH = 96
WINDOW = 160
LIMIT = 5


def validate(rows):
    """Reuse H path, origin and object rules without extending the approved pool."""
    require(type(rows) is list and 3 <= len(rows) <= 8, "source count")
    catalog = []
    for row in rows:
        require(
            type(row) is dict
            and set(row)
            == {
                "origin",
                "revision",
                "roots",
                "category",
                "motivation",
                "license",
                "license_spdx",
                "license_sha256",
            }
            and row["license_spdx"] == "MIT"
            and valid_id(row["license_sha256"])
            and type(row["motivation"]) is str
            and row["motivation"].strip()
            and type(row["category"]) is str
            and re.fullmatch("[a-z][a-z_]{0,40}", row["category"]),
            "invalid supplemental pin",
        )
        catalog.append(
            dict(
                {k: row[k] for k in ("origin", "revision", "roots", "license", "license_spdx")},
                suite=[],
            )
        )
    sources._h_catalog(
        dict(
            schema_version=1,
            sources=sources.H_EXTRA_SOURCES + catalog,
            failed_registrations=sources.H_FAILED_SOURCE_REGISTRATIONS,
        )
    )
    return rows


def registry():
    return validate(json.loads(REGISTRY.read_bytes()))


def url(spec):
    return "https://github.com/" + spec["origin"] + ".git"


def _license(files, spec, pinned):
    raw = files.get(spec["license"], b"")
    notice, separator, terms = raw.partition(b"Permission is")
    require(
        separator
        and re.fullmatch(
            rb"(?:(?:The )?MIT License(?: \(MIT\))?\s+)?Copyright [^\r\n]+\s+", notice, re.I
        )
        and digest(b" ".join((separator + terms).split())) == MIT_TERMS,
        "unreviewed license terms",
    )
    checksum = digest(raw)
    require(not pinned or checksum == spec["license_sha256"], "license pin changed")
    return checksum


def changed_nodes(path, before, after):
    """Select exact native definitions. A changed file alone is insufficient."""

    def inventory(raw):
        require(len(raw) <= 1 << 20, "test module too large")
        return source_tasks._test_inventory(raw.decode("utf-8-sig"), path)

    old, new = inventory(before), inventory(after)
    return sorted(
        "::".join([path, *name])
        for name, node in new.items()
        if name not in old or ast.dump(old[name]) != ast.dump(node)
    )


def _roles(spec, paths):
    production, tests = [], []
    for path in sorted(paths):
        sources.safe(path)
        if history._role(path) == "tests":
            # Node IDs are passed as argv. Pytest expands @files and treats '['
            # as the start of a parameter ID, even without shell interpretation.
            require(not path.startswith(("-", "@")) and "[" not in path, "unsafe test path")
            tests.append(path)
        elif sources.production(path, spec["roots"]):
            production.append(path)
    return production, tests


def _targets(tests, before, after):
    return [node for p in tests for node in changed_nodes(p, before.get(p, b""), after[p])]


def _candidates(repo, spec, ids, skipped):
    changes = generators._history_edits(repo, ids, history._edits, skipped)
    pairs = []
    for fix in ids:
        if fix not in changes:
            continue
        edits = {e["path"]: e for e in changes[fix]}
        try:
            production, tests = _roles(spec, edits)
        except ValueError:
            skipped["unsafe_path"] += 1
            continue
        if not production or not tests:
            skipped["no_pair"] += 1
            continue
        if (
            len(production) > 8
            or any(
                edits[p]["status"] != "M" or edits[p]["old_mode"] != edits[p]["new_mode"]
                for p in production
            )
            or any(edits[p]["status"] not in {"A", "M"} for p in tests)
        ):
            skipped["unsupported_edit"] += 1
            continue
        try:
            oids = sorted(
                {
                    edits[p][side]
                    for p in tests
                    for side in ("before", "after")
                    if edits[p][side].strip("0")
                }
            )
            raw = history._objects(repo, oids, "blob")
            targets = _targets(
                tests,
                {p: raw.get(edits[p]["before"], b"") for p in tests},
                {p: raw[edits[p]["after"]] for p in tests},
            )
        except (Hold, ValueError, RecursionError):
            skipped["unreadable_tests"] += 1
            continue
        if not targets:
            skipped["no_changed_definition"] += 1
            continue
        pairs.append(
            dict(
                fix=fix,
                parent=ids[fix],
                production_paths=production,
                test_paths=tests,
                targets=targets,
            )
        )
    return pairs


def select(pairs):
    """Three recent pairs, then two widest remaining edits, ties in history order."""
    return pairs[:3] + sorted(pairs[3:], key=lambda p: -len(p["production_paths"]))[: LIMIT - 3]


def _oid(kind, data):
    return hashlib.sha1(f"{kind} {len(data)}\0".encode() + data).hexdigest()


def _tree(files, modes):
    """Recreate Git tree IDs offline, including file modes and Git's directory sort."""
    root = {}
    for path, raw in files.items():
        *parts, leaf = sources.safe(path).split("/")
        node = root
        for part in parts:
            node = node.setdefault(part + "/", {})
        node[leaf] = (modes[path], _oid("blob", raw))

    def visit(node):
        rows = []
        for name, value in sorted(node.items()):
            mode, oid = ("40000", visit(value)) if name.endswith("/") else value
            rows.append((mode + " " + name.rstrip("/")).encode() + b"\0" + bytes.fromhex(oid))
        return _oid("tree", b"".join(rows))

    return visit(root)


def _graph(spec, commits, blobs):
    """Verify a bounded connected prefix. Never infer parents from shallow cutoffs."""
    reachable = {spec["revision"]}
    graph = {}
    for oid, checksum in commits:
        raw = blobs[checksum]
        require(
            oid in reachable and oid not in graph and _oid("commit", raw) == oid, "unbound commit"
        )
        lines = raw.partition(b"\n\n")[0].splitlines()
        tree = lines[0].removeprefix(b"tree ").decode()
        parents = [s[7:].decode() for s in lines if s.startswith(b"parent ")]
        require(all(sources.OID.fullmatch(x) for x in [tree, *parents]), "invalid ancestry")
        graph[oid] = (tree, parents)
        reachable.update(parents)
    require(0 < len(graph) <= WINDOW, "empty or excessive history")
    # A shallow boundary still exposes parent IDs in the original commit.
    check_ancestry(reachable, set())
    return graph


def _boundary(graph):
    return sorted({p for _, parents in graph.values() for p in parents} - graph.keys())


def mine(repo, spec, blobs):
    """Persist only commit proofs and deduplicated input snapshots, never a checkout."""
    git = history._git
    require(
        git(repo, "remote", "get-url", "origin").decode().strip() == url(spec)
        and git(repo, "rev-parse", "--is-bare-repository").strip() == b"true"
        and not any((repo / p).exists() for p in ("info/grafts", "objects/info/alternates")),
        "untrusted mirror",
    )
    pin = spec["revision"]
    ids = git(repo, "rev-list", "--topo-order", f"-n{WINDOW}", pin, "--").decode().splitlines()
    commits = []
    for oid, raw in history._objects(repo, ids, "commit").items():
        checksum = digest(raw)
        blobs[checksum] = raw
        commits.append([oid, checksum])
    graph = _graph(spec, commits, blobs)
    singles = {
        oid: parents[0]
        for oid, (_, parents) in graph.items()
        if len(parents) == 1 and parents[0] in graph
    }
    skipped = Counter(root_merge_or_boundary=len(graph) - len(singles))
    snapshots = {}

    def snapshot(oid):
        if oid in snapshots:
            return
        manifest, files = sources.read_tree(repo, oid)
        modes = source_tasks._tree_modes(repo, oid)
        require(_tree(files, modes) == graph[oid][0], "tree identity")
        _license(files, spec, oid == pin)
        snapshots[oid] = [[p, modes[p], sha] for p, _, sha, _ in manifest]
        for p, _, sha, _ in manifest:
            blobs[sha] = files[p]

    snapshot(pin)
    pairs = _candidates(repo, spec, singles, skipped)
    require(sum(skipped.values()) + len(pairs) == len(ids), "incomplete history accounting")
    rejected = {}
    for pair in select(pairs):
        try:
            snapshot(pair["parent"])
            snapshot(pair["fix"])
        except (ValueError, RecursionError) as exc:
            rejected[pair["fix"]] = str(exc) or type(exc).__name__
    return dict(
        state="registered",
        commits=commits,
        boundary=_boundary(graph),
        snapshots=snapshots,
        skipped=dict(skipped),
        candidates=pairs,
        rejected=rejected,
    )


def restore(spec, project, blobs):
    """Recheck lineage and all tree bytes before releasing any private task to V12."""
    graph = _graph(spec, project["commits"], blobs)
    require(project["boundary"] == _boundary(graph), "changed ancestry boundary")
    snapshots = {}
    for oid, rows in project["snapshots"].items():
        files = {p: blobs[sha] for p, _, sha in rows}
        modes = {p: mode for p, mode, _ in rows}
        require(len(rows) == len(files) and _tree(files, modes) == graph[oid][0], "tree drift")
        license_sha = _license(files, spec, oid == spec["revision"])
        snapshots[oid] = files, modes, license_sha
    require(spec["revision"] in snapshots, "missing pinned tree")
    pairs = project["candidates"]
    require(len(pairs) + sum(project["skipped"].values()) == len(graph), "history count")
    for pair in pairs:
        require(
            graph[pair["fix"]][1] == [pair["parent"]] and pair["parent"] in graph,
            "not a direct parent",
        )
    for pair in select(pairs):
        fix, parent = pair["fix"], pair["parent"]
        task_id = key("h7-pair", [spec, pair])
        if fix in project["rejected"]:
            yield dict(pair, task_id=task_id, reason=project["rejected"][fix]), None
            continue
        before, old_modes, old_license = snapshots[parent]
        reference, modes, license_sha = snapshots[fix]
        changed = [
            p
            for p in before.keys() | reference.keys()
            if before.get(p) != reference.get(p) or old_modes.get(p) != modes.get(p)
        ]
        production, tests = _roles(spec, changed)
        require(
            production == pair["production_paths"]
            and tests == pair["test_paths"]
            and _targets(tests, before, reference) == pair["targets"]
            and all(modes[p] == old_modes[p] for p in production),
            "pair drift",
        )
        starter = {**reference, **{p: before[p] for p in production}}
        row = dict(
            pair,
            task_id=task_id,
            parent_tree=graph[parent][0],
            fix_tree=graph[fix][0],
            parent_license_sha256=old_license,
            fix_license_sha256=license_sha,
            reference_root=source_tasks._tree_root(reference, modes),
            starter_root=source_tasks._tree_root(starter, modes),
        )
        require(row["reference_root"] != row["starter_root"], "unchanged starter")
        yield row, dict(reference=reference, starter=starter)


def _complete(targets, run):
    nodes = run["collected"]
    return (
        nodes
        and len(set(nodes)) == len(nodes)
        and {n.partition("[")[0] for n in nodes} == set(targets)
        and sorted(nodes) == sorted(run["passed"] + run["failed"])
        and sorted(run["failed"]) == sorted(run["call_failures"])
        and run["exit_code"] == int(bool(run["failed"]))
    )


def classify(targets, reference, starter):
    for role, obs in (("reference", reference), ("starter", starter)):
        if not obs or "error" in obs:
            return role + "_unavailable"
        if any(
            token in obs["output"]
            for token in (
                "ModuleNotFoundError",
                "ImportError",
                "SyntaxError",
                "IndentationError",
                "async def function and no async plugin",
            )
        ):
            return role + "_environment"
        if obs["exit_code"] not in (0, 1):
            return role + "_collection_or_execution"
        if not _complete(targets, obs):
            return role + "_coverage_loss"
        if role == "reference" and obs["failed"]:
            return "reference_failed"
    if reference["collected"] != starter["collected"]:
        return "collection_changed"
    return "native_witness" if starter["call_failures"] else "starter_passed"


def check_ancestry(commits, seen):
    prior = {r["revision"] for r in sources.H_SOURCE_POOL + sources.H_FAILED_SOURCE_REGISTRATIONS}
    require(not (seen | prior).intersection(commits), "overlapping source ancestry")
