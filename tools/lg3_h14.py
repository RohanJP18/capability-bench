"""Build and verify dependent stages from pinned H12 project histories."""

import argparse
import json
import shutil
import subprocess
import tempfile
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h12_proof as proof
from experiments.full_application_rl.v13.local_generation_v3 import h14 as study
from tools import lg3_h11 as cli
from tools import lg3_h12 as history
from tools import lg3_h13 as fairness

BEAM = 8
# Functional package changes on the established public development mirrors.
EXTRA_PROJECTS = {
    "more-itertools/more-itertools",
    "python-humanize/humanize",
    "pytoolz/toolz",
    "pytransitions/transitions",
    "r1chardj0n3s/parse",
    "Textualize/rich",
}
PROJECTS = tuple(sorted((history.PUBLIC.keys() - {"python-hyper/h11"}) | EXTRA_PROJECTS))
DEFAULT = cli.DEFAULT.parent / "h-v14"


def rank(chain):
    edge_rank = sum(history.PRIORITY.index(row["signal"]) for row in chain)
    paths = {p for row in chain for p in row["late"]["package"]} | set(chain[0]["early"]["package"])
    return (
        edge_rank,
        -len(paths),
        -sum(row["score"] for row in chain),
        sum(row["gap"] for row in chain),
        chain[0]["early"]["revision"],
        tuple(row["late"]["revision"] for row in chain),
    )


def mine(rows, *, ranking=rank):
    """Keep a fixed number of promising prefixes per endpoint and length."""
    paths = defaultdict(lambda: defaultdict(list))
    for edges in _by_endpoint([row for row in rows if _functional(row)]).values():
        end = edges[0]["late"]["revision"]
        for size in range(2, study.STAGES + 1):
            candidates = []
            for edge in edges:
                if size == 2:
                    candidates.append((edge,))
                else:
                    candidates.extend(
                        (*prefix, edge) for prefix in paths[edge["early"]["revision"]][size - 1]
                    )
            paths[end][size] = sorted(candidates, key=ranking)[:BEAM]
    return sorted((chain for sizes in paths.values() for chain in sizes[study.STAGES]), key=rank)


def _functional(row):
    # Administrative commits often share issue references without adding a behavior.
    return not any(
        side.get("title", "").lower().startswith(("refactor:", "style:", "chore:", "test:", "ci:"))
        for side in (row["early"], row["late"])
    )


def _by_endpoint(rows):
    grouped = defaultdict(list)
    for row in rows:
        require(row["early"]["index"] > row["late"]["index"], "reversed history")
        grouped[row["late"]["index"]].append(row)
    return dict(sorted(grouped.items(), reverse=True))


def changes(chain):
    return [chain[0]["early"], *(edge["late"] for edge in chain)]


def _transpose(before, after, current):
    try:
        return history.undo(before, after, current)
    except Hold as exc:
        if str(exc) != "ambiguous intervening edits":
            raise
    with tempfile.TemporaryDirectory(prefix="h14-patch-") as directory:
        root = Path(directory)
        for label, content in (("current", current), ("base", after), ("incoming", before)):
            (root / label).write_bytes(content)
        merged = subprocess.run(
            ["git", "merge-file", "--stdout", "current", "base", "incoming"],
            cwd=root,
            check=False,
            capture_output=True,
            timeout=10,
        )
        need(merged.returncode == 0, "ambiguous intervening edits")
        return merged.stdout


def _revert(current, before, after, paths):
    result = dict(current)
    for path in paths:
        need(path in before and path in after and path in current, "production inventory changed")
        result[path] = _transpose(before[path], after[path], current[path])
    need(result != current, "no independent production change")
    return result


@lru_cache(maxsize=24)
def _read_tree(path, oid):
    return cli.src.sources.read_tree(path, oid)[1]


def materialize(origin, chain):
    spec, path = history.project(origin)
    commits = changes(chain)
    roots = spec["roots"]
    parents = [_read_tree(path, c["parent"]) for c in commits]
    finals = [_read_tree(path, c["revision"]) for c in commits]
    need(all(spec["license"] in files for files in parents + finals), "missing license")
    initial = {p: body for p, body in parents[0].items() if cli.src.production(p, roots)}
    ref = [initial]
    for commit, parent, after in zip(commits, parents, finals, strict=True):
        try:
            ref.append(_revert(ref[-1], after, parent, commit["package"]))
        except Hold as exc:
            if str(exc) == "ambiguous intervening edits":
                raise Hold("forward patch conflict") from None
            raise
    stages = []
    protected = set()
    for i, (commit, parent, after) in enumerate(zip(commits, parents, finals, strict=True)):
        changed = proof.test_scope(parent, after, commit["tests"])
        need(changed, "no new native checks")
        scopes = _scopes(after, spec["suite"], [p for c in commits[: i + 1] for p in c["tests"]])
        suite = _suite(after, scopes)
        suite = {p: b for p, b in suite.items() if p not in initial}
        declarations = {
            name
            for p in suite
            if p.endswith(".py")
            for name in ("::".join((p, *parts)) for parts in proof._tests(suite[p]))
        }
        need(protected <= declarations, "earlier tests lost")
        if stages:
            need(
                not protected.intersection(
                    proof.test_scope(stages[-1]["task"]["suite"], suite, suite)
                ),
                "earlier test rewritten",
            )
            need(not protected.intersection(changed), "new and earlier checks overlap")
        task = cli.src.build(
            arm="preview" if origin in history.PUBLIC else "supported",
            origin=origin,
            revision=commit["revision"],
            roots=roots,
            message=history.request(path, commit),
            starter=ref[i],
            reference=ref[i + 1],
            suite=suite,
            changed=commit["tests"],
        )
        need(cli.report.visible_prompt(task["prompt"]), "unsafe public request")
        omission = None
        if i:
            try:
                omission = _revert(
                    ref[i + 1], parents[i - 1], finals[i - 1], commits[i - 1]["package"]
                )
            except Hold as exc:
                if str(exc) == "ambiguous intervening edits":
                    raise Hold("predecessor patch conflict") from None
                raise
        stages.append(
            dict(task=task, novel=changed, protected=sorted(protected), omission=omission)
        )
        protected.update(changed)
    return stages


def _suite(tree, scopes):
    suite = cli.src.sources.subset(tree, [], sorted(scopes))
    roots = {p.split("/", 1)[0] for p in scopes if "/" in p}
    # Include test support modules under the same test roots without registering
    # unrelated tests. Native tests may legitimately import shared strategies.
    for path, body in tree.items():
        if path.split("/", 1)[0] in roots and path.endswith(".py"):
            name = Path(path).name
            if not (name.startswith("test") or name.endswith("_test.py")):
                suite.setdefault(path, body)
    return suite


def _scopes(tree, registered, changed):
    return set(changed) | {
        p
        for p in tree
        if p.endswith(".py")
        and (Path(p).name.startswith("test") or p.endswith("_test.py"))
        and any(
            p == prefix or prefix.endswith("/") and p.startswith(prefix) for prefix in registered
        )
    }


def qualify(stages, evidence, seen, *, replay):
    require(len(stages) == len(evidence) == study.STAGES, "incomplete chain")
    receipts = []
    prior_nodes = set()
    previous_novel = set()
    for i, (stage, raw) in enumerate(zip(stages, evidence, strict=True)):
        task = stage["task"]
        cli._verify_task(task)
        if i:
            require(
                task["starter"] == stages[i - 1]["task"]["reference"], "broken historical lineage"
            )
        oracle = cli._grade(
            task,
            "oracle",
            task["reference"],
            raw["oracle"],
            None,
            seen,
            replay=replay,
            isolated=True,
        )
        starter = cli._grade(
            task, "noop", task["starter"], raw["noop"], oracle, seen, replay=replay, isolated=True
        )
        for name in ("oracle", "noop"):
            fairness._register(seen, raw[name])
        nodes = set(oracle["collected"]) - set(oracle["skipped_nodes"])
        novel = {node for node in nodes if node.partition("[")[0] in stage["novel"]}
        require(
            stage["protected"] == sorted({n for s in stages[:i] for n in s["novel"]}),
            "earlier scope drift",
        )
        need(prior_nodes <= nodes, "earlier collected checks lost")
        need(novel & set(starter["witness_nodes"]), "no failure on new behavior")
        need(
            not prior_nodes & set(starter["failed_nodes"]),
            "earlier behavior regressed before stage",
        )
        items = [raw["noop"][0]["issues"]]
        dependency = []
        if i:
            broken = cli._grade(
                task,
                "submission",
                stage["omission"],
                raw["omission"],
                oracle,
                seen,
                replay=replay,
                isolated=True,
            )
            fairness._register(seen, raw["omission"])
            failed = set(broken["failed_nodes"])
            need(failed & previous_novel, "omission did not break its own requirement")
            need(
                not failed & (prior_nodes - previous_novel), "omission changed an older requirement"
            )
            dependency = sorted(
                study.dependency(nodes, prior_nodes, novel, set(broken["witness_nodes"]))
            )
            items.append(raw["omission"][0]["issues"])
        need(not cli.screen(task, items), "disclosure or private-state defect")
        prior_nodes.update(novel)
        previous_novel = novel
        receipts.append(dict(oracle=oracle, starter=starter, dependency=dependency))
    return receipts


def spread(chains):
    buckets = defaultdict(list)
    for chain in chains:
        buckets[chain[0]["early"]["revision"]].append(chain)
    while buckets:
        for revision, items in list(buckets.items()):
            yield items.pop(0)
            if not items:
                del buckets[revision]


def compact_rank(chain):
    return sum(e["gap"] for e in chain), -changes(chain)[-1]["at"], rank(chain)


def scan(origins, limit, *, ranking=rank):
    counts = {}
    for origin in origins:
        try:
            rows = history.scan(origin)
        except (Hold, Reject, OSError):
            counts[origin] = dict(
                pairs=0, chains=0, visited=0, materialized=[], rejected={"source_unavailable": 1}
            )
            continue
        chains = mine(rows, ranking=ranking)
        rejects = Counter()
        ready = []
        for chain in list(spread(chains))[:limit]:
            try:
                materialize(origin, chain)
            except (
                ValueError,
                SyntaxError,
                OSError,
                RecursionError,
                Hold,
                subprocess.TimeoutExpired,
            ) as exc:
                reason = str(exc)
                rejects[reason if reason in SAFE_REJECTIONS else "unsupported candidate"] += 1
            else:
                ready.append([c["revision"] for c in changes(chain)])
        counts[origin] = dict(
            pairs=len(rows),
            chains=len(chains),
            visited=min(limit, len(chains)),
            materialized=ready,
            rejected=dict(rejects),
        )
    return counts


SAFE_REJECTIONS = {
    "earlier tests lost",
    "earlier test rewritten",
    "new and earlier checks overlap",
    "missing license",
    "production inventory changed",
    "forward patch conflict",
    "predecessor patch conflict",
    "no new native checks",
    "no independent production change",
    "unsafe public request",
}


def identify(origin, revisions):
    require(len(revisions) == study.STAGES, "five revisions required")
    table = {
        (row["early"]["revision"], row["late"]["revision"]): row for row in history.scan(origin)
    }
    pairs = list(zip(revisions, revisions[1:], strict=False))
    need(all(pair in table for pair in pairs), "missing connected history")
    return tuple(table[pair] for pair in pairs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("scan", "prepare", "replay"))
    parser.add_argument("--origin", choices=PROJECTS)
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--root", type=Path, default=DEFAULT)
    parser.add_argument("--revision", action="append", default=[])
    args = parser.parse_args(argv)
    require(1 <= args.limit <= 80, "scan bound")
    if args.operation == "scan":
        return scan(
            [args.origin] if args.origin else PROJECTS,
            args.limit,
            ranking=compact_rank if args.compact else rank,
        )
    require(args.origin, "origin required")
    chain = identify(args.origin, args.revision)
    edition = key("h14/history", [args.origin, args.revision])
    if args.operation == "prepare":
        parent = args.root.absolute()
        while not parent.is_dir():
            parent = parent.parent
        need(shutil.disk_usage(parent).free > 512 << 20, "low disk")
        stages = materialize(args.origin, chain)
        evidence = [dict(oracle=[], noop=[], omission=[]) for _ in stages]
        with cli.store.open_db(args.root) as db:
            require(not cli.store.exists(db, edition, "stages"), "candidate already prepared")
            cli.store.put(db, edition, "stages", stages)
            try:
                qualify(stages, evidence, set(), replay=False)
            except (Hold, Reject, OSError):
                cli.store.put(db, edition, "partial_controls", evidence)
                raise
            cli.store.put(db, edition, "controls", evidence)
    with fairness._readonly(args.root) as db:
        stages = cli.store.get(db, edition, "stages")
        require(stages == materialize(args.origin, chain), "historical proof drift")
        evidence = cli.store.get(db, edition, "controls")
        results = qualify(stages, evidence, set(), replay=True)
    return dict(
        origin=args.origin,
        candidate=edition,
        stages=len(results),
        new_dependencies=[len(r["dependency"]) for r in results],
        reference_files=len({p for c in changes(chain) for p in c["package"]}),
        status="review_required",
    )


if __name__ == "__main__":
    try:
        print(json.dumps(main(), indent=2))
    except (Hold, Reject) as exc:
        print(f"H14 withheld candidate: {exc}")
        raise SystemExit(2) from None
