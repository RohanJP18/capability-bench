"""Single-writer development catalog. One row per attempted generation."""

import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import yaml

from .families import commitments, constraints, planning, state_tracking, transforms
from .oracles.cache import cached
from .probes import Ordered, Plan, Probe, State
from .randomness import canonical_json, derive_seed, digest

REGISTRY = {
    "planning": planning.generate,
    "allocation": constraints.cycles,
    "commitment": commitments.generate,
    "state": state_tracking.generate,
}
DDL = """
CREATE TABLE validation(pos INTEGER PRIMARY KEY,status TEXT,report TEXT);
CREATE TABLE attempts(pos INTEGER PRIMARY KEY, cell TEXT, replicate INTEGER, trial INTEGER,
 seed TEXT, reason TEXT, structure TEXT, task_hash TEXT, prompt_hash TEXT,
 private TEXT, public TEXT, diagnostics TEXT, hit INTEGER);
CREATE INDEX groups_idx ON attempts(structure);
CREATE TABLE oracle_cache(key TEXT PRIMARY KEY,task_hash TEXT,version TEXT,
 settings_hash TEXT,answer BLOB,elapsed REAL);
CREATE INDEX answer_idx ON oracle_cache(task_hash);
CREATE TABLE manifest(hash TEXT PRIMARY KEY, plan TEXT, version TEXT, stage TEXT);
"""


def load(path: Path):
    return Plan.model_validate_json(canonical_json(yaml.safe_load(path.read_text("utf8"))))


def encode(value):
    return canonical_json(value).decode()


def describe(d):
    if d.kind == "planning":
        return dict(recipes=len(d.recipes), budget=d.budget, goals=len(d.goals))
    if isinstance(d, State):
        gaps = state_tracking.distances(d)
        return {"refs": len(gaps), "fraction": len(gaps) / len(d.operations), "distances": gaps}
    g = d.graph
    info = {"edges": sum(len(row) for _, row in g.eligibility)}
    if isinstance(d, Ordered):
        first = dict(g.eligibility)[g.projects[0]]
        info["first"] = {r: commitments.feasible(d, (r,)) for r in first}
        info["distance"] = next(
            (i for i, (_, row) in enumerate(g.eligibility) if i and row[0] in first), None
        )
        return info
    # Generated disjoint cycles only. Walk each incidence list twice.
    owners = {}
    for k, row in g.eligibility:
        for r in row:
            owners.setdefault(r, []).append(k)
    edges = dict(g.eligibility)
    unseen = set(g.projects)
    fixed = dict(g.fixed)
    components = []
    free = 0
    while unseen:
        todo = [unseen.pop()]
        group = []
        while todo:
            k = todo.pop()
            group.append(k)
            for r in edges[k]:
                for other in owners[r]:
                    if other in unseen:
                        unseen.remove(other)
                        todo.append(other)
        free += int(not any(k in fixed for k in group))
        components.append(len(group))
    return info | {
        "components": sorted(components),
        "count": len(components),
        "largest": max(components),
        "solutions": 2**free,
    }


def structure(d):
    if d.kind == "planning":
        return planning.structure(d.public())
    if isinstance(d, Ordered):
        return digest([d.kind, len(d.graph.projects), describe(d)["distance"], d.reversible])
    if isinstance(d, State):
        # First-use order removes register names, including consistently renamed copies.
        initial = dict(d.initial)
        names = {}

        def index(k):
            return names.setdefault(k, len(names))

        ops = [
            (o.op, index(o.target), index(o.operand) if isinstance(o.operand, str) else o.operand)
            for o in d.operations
        ]
        return digest(
            [
                d.kind,
                ops,
                [initial[k] for k in names],
                sorted(initial[k] for k in initial.keys() - names.keys()),
            ]
        )
    # Fixed successor edges orient anchored cycles, up to rotation.
    g = d.graph
    # Canonical generator order before INV.
    lengths = []
    start = 0
    anchors = dict(g.fixed)
    for i, (_, row) in enumerate(g.eligibility):
        if row[1] == g.resources[start]:
            bits = "".join("1" if k in anchors else "0" for k in g.projects[start : i + 1])
            if bits.count("1") <= 1:
                lengths.append((len(bits), bits.count("1"), ""))
            else:
                rotation = min(bits[j:] + bits[:j] for j, b in enumerate(bits) if b == "1")
                lengths.append((len(bits), bits.count("1"), rotation))
            start = i + 1
    return digest([d.kind, sorted(lengths)])


def candidates(plan: Plan, cap=64):
    if not 1 <= cap <= 64:
        raise ValueError("Invalid cap")
    for c in plan.cells:
        for rep in range(plan.replicates):
            for trial in range(cap):
                seed = derive_seed(plan.master, "structure", c.id, rep, trial)
                key = (c.id, rep, trial, str(seed))
                try:
                    base = REGISTRY[c.family](c, seed)
                except (ValueError, OverflowError) as exc:
                    if str(exc) not in ("range", "unchanged"):
                        raise
                    yield key, str(exc), None
                    continue
                group = structure(base)
                d = (
                    base
                    if base.kind == "planning"
                    else transforms.rename(base, derive_seed(seed, "presentation"))[0]
                )
                yield key, "candidate", Probe(config=c, seed=seed, lineage_id=group, data=d)
                break


def build(plan: Plan, path: Path):
    path.touch(exist_ok=False)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.executescript(DDL)
        chain = digest(["development", plan, "generator-v2/quality-v2"])
        for pos, (key, reason, t) in enumerate(candidates(plan)):
            fields = (None,) * 7
            if t:
                from .evaluation.validation import quality

                try:
                    answer, hit = cached(db, t)
                except (ValueError, OverflowError):
                    answer, hit = None, False
                report = quality(t, answer)
                db.execute(
                    "INSERT INTO validation VALUES(?,?,?)", (pos, report.status, encode(report))
                )
                seen = db.execute(
                    "SELECT 1 FROM attempts WHERE structure=? LIMIT 1", (t.lineage_id,)
                ).fetchone()
                reason = "variant" if seen else "unique"
                public = encode(t.render())
                fields = (
                    t.lineage_id,
                    t.task_hash,
                    digest(t.render()),
                    encode(t),
                    public,
                    encode(
                        describe(t.data)
                        | {"prompt_bytes": len(public.encode()), "task_id": t.task_id}
                    ),
                    hit,
                )
            chain = digest([chain, key, reason, fields[:3]])
            db.execute(
                "INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pos, *key, reason, *fields),
            )
            if pos % 50 == 49:
                db.commit()
        db.execute(
            "INSERT INTO manifest VALUES(?,?,?,?)",
            (chain, encode(plan), "generator-v2/quality-v2", "development"),
        )
        db.commit()
        return chain


def inspect(path: Path, output: Path | None = None, private=False):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        manifest = db.execute("SELECT hash FROM manifest").fetchone()
        if not manifest:
            raise ValueError("Incomplete generation")
        counts = Counter()
        from .evaluation.validation import check_catalog

        db.execute("BEGIN")
        coverage = check_catalog(db)
        if output:
            with output.open("x", encoding="utf8") as f:
                if private:
                    rows = db.execute("""SELECT pos,cell,replicate,trial,seed,reason,
                    structure,task_hash,prompt_hash,private,diagnostics,
                    (SELECT report FROM validation v WHERE v.pos=a.pos) AS report,
                    (SELECT answer FROM oracle_cache c WHERE c.task_hash=a.task_hash) AS answer
                    FROM attempts a ORDER BY pos""")
                    for row in rows:
                        item = dict(zip([x[0] for x in rows.description], row, strict=True))
                        for k in ("private", "diagnostics", "answer", "report"):
                            if item[k] is not None:
                                item[k] = json.loads(item[k])
                        f.write(encode(item) + "\n")
                else:
                    for (public,) in db.execute(
                        "SELECT public FROM attempts JOIN validation USING(pos) "
                        "WHERE reason='unique' AND status='accepted' ORDER BY pos"
                    ):
                        f.write(public + "\n")
        for cell, reason, n in db.execute(
            "SELECT cell,reason,count(*) FROM attempts GROUP BY cell,reason"
        ):
            counts[cell + "/" + reason] = n
        return {"manifest": manifest[0], "counts": dict(counts), "quality": coverage}
