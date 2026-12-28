"""Independent second-family screening and verification on archived S4 inputs."""

import argparse
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    decode,
    digest,
    encode,
    h7_trials,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_extra as base
from experiments.full_application_rl.v13.local_generation_v3 import h7_extra2 as extra
from tools import lg3_h7_extra as first

ROOT = first.ROOT / "extra2"
SCREEN = "f6316f78086e9198737a470197f6aadf0d0a334609d78cccb522287e04638fda"
FINAL = "006c0c7a7d7759167190737733135a67e684bf0762bad12fdbc8bbabbd4df353"


def _screen(db, sources):
    body, sha = db.execute("SELECT body,checksum FROM plan").fetchone()
    require(digest(body) == sha)
    plan = decode(body)
    require(plan["s4"] == first.S4 and plan["image"] == first.sandbox.image_id())
    records = []
    for origin, index, pair in plan["roster"]:
        require(pair == sources[origin][2]["candidates"][index])
        body, sha = db.execute(
            "SELECT body,checksum FROM runs WHERE oid=?", (pair["fix"],)
        ).fetchone()
        require(digest(body) == sha)
        record = decode(body)
        runs = record["runs"]
        state = first.src.classify(pair["targets"], runs.get("reference"), runs.get("starter"))
        require(record["state"] == state)
        records.append(dict(origin=origin, commit=pair["fix"], state=state, executions=len(runs)))
    return records


def build():
    archive = ROOT / "screen.sqlite"
    need(archive.is_file() and digest(archive.read_bytes()) == SCREEN, "changed screen")
    report = (first.ROOT / "final" / "report.json").read_bytes()
    need(digest(report) == FINAL, "changed initial intake")
    sources = first._sources()
    spec = extra.WRAPPED
    extra.check_family(spec, decode(report)["candidates"])
    entry = sources[spec.origin]
    registration, graph, project = entry
    pairs = first._chain(spec, project)
    current = pairs[0]["parent"]
    with first._open(archive) as db:
        screen = _screen(db, sources)
        extra.witnesses(
            spec, {r["commit"][:10]: r["state"] for r in screen if r["origin"] == spec.origin}
        )
        starter = prior = base.public(first._read(db, entry, current), registration["roots"])
        manifest = dict(
            origin=spec.origin,
            mechanism=spec.mechanism,
            steps=list(spec.steps),
            s4=first.S4,
            pin=registration["revision"],
            first=current,
            starter=h7_trials.tree(starter),
            screen=SCREEN,
            image=first.sandbox.image_id(),
            worker=digest(first.WORKER.encode()),
            timeout=first.TIMEOUT,
            stages=[],
        )
        stages = []
        checks = spec.prelude
        targets = []
        suites = {}
        for i, pair in enumerate(pairs, 1):
            parent, fix = pair["parent"], pair["fix"]
            require(graph[fix][1] == [parent])
            bridge = base.lineage(graph, current, fix)
            before, after = (first._read(db, entry, oid) for oid in (parent, fix))
            old, upstream = (base.public(data, registration["roots"]) for data in (before, after))
            require(old.keys() == upstream.keys() == starter.keys(), "production boundary changed")
            changed = sorted(p for p in old if old[p] != upstream[p])
            require(
                changed == pair["production_paths"]
                and first.src._targets(pair["test_paths"], before, after) == pair["targets"]
            )
            reference = prior | {p: base.project(prior[p], old[p], upstream[p]) for p in changed}
            files, nodes = extra.native(i, after, pair["targets"])
            require(not files.keys() & (starter.keys() | suites.keys()))
            suites.update(files)
            targets.append(nodes)
            checks += spec.checks[i - 1]
            if i == 3:
                checks += spec.combined
            suite = suites | {base.SUITE: checks.encode()}
            args = [
                "--import-mode=importlib",
                *first.s4.FLAGS,
                *(n for group in targets for n in group),
                base.SUITE,
            ]
            controls = first._controls(spec, i, starter, prior, reference, upstream)
            roots = {role: h7_trials.tree(tree) for role, tree in controls.items()}
            require(len(set(roots.values())) == len(roots))
            manifest["stages"].append(
                dict(
                    commit=fix,
                    parent=parent,
                    bridge=bridge,
                    edited=changed,
                    excluded_drift=sorted(p for p in old if old[p] != prior[p]),
                    controls=roots,
                    targets=list(targets),
                    tests_root=key("extra-suite", [args, {p: digest(b) for p, b in suite.items()}]),
                )
            )
            stages.append(dict(controls=controls, args=args, suite=suite))
            prior, current = reference, fix
    return dict(
        manifest=manifest,
        stages=stages,
        steps=list(spec.steps),
        mechanism=spec.mechanism,
        starter=starter,
        screen=screen,
    )


def summarize(db, plan):
    manifest = plan["manifest"]
    tid = key("h7-extra", manifest)
    require(db.execute("SELECT task,body FROM plans").fetchall() == [(tid, encode(manifest))])
    proofs = first._read_proofs(db, plan)
    count = sum(len(roles) for batch in proofs for roles in batch)
    require(db.execute("SELECT COUNT(*) FROM runs").fetchone() == (count,))
    report = dict(
        schema="h7-extra2-v1",
        s4=first.S4,
        initial=FINAL,
        screen=SCREEN,
        positions=plan["screen"],
        screen_executions=sum(r["executions"] for r in plan["screen"]),
        origin=manifest["origin"],
        task_id=tid,
        mechanism=manifest["mechanism"],
        executions=count,
        async_disposition="No second linked triple. Two related lifecycle witnesses. "
        "Connection error and both backup changes pass on their parents. "
        "Cursor row factories and authorizers are separate features.",
    )
    try:
        need(
            not any(
                "error" in run for batch in proofs for roles in batch for run in roles.values()
            ),
            "execution unavailable",
        )
        result = base.verify(manifest, proofs)
    except (Hold, Reject) as exc:
        return dict(report, state="excluded", reason=str(exc)), []
    report.update(
        result,
        state="verified",
        native=[x - y for x, y in zip(result["inventories"], [2, 3, 5], strict=True)],
    )
    return report, [first.make_case(plan, proofs)]


def controls(output):
    first.s4._space(ROOT)
    plan = build()
    manifest = plan["manifest"]
    tid = key("h7-extra", manifest)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    jobs = [
        (batch, i, role, tree)
        for batch in range(2)
        for i, row in enumerate(plan["stages"], 1)
        for role, tree in row["controls"].items()
    ]

    def run(job):
        batch, i, role, tree = job
        try:
            raw = encode(first.execute(plan, i, tree))
        except Hold as exc:
            raw = encode(dict(error=str(exc)))
        return tid, batch, i, role, raw, digest(raw)

    with closing(sqlite3.connect(output / "controls.sqlite")) as db:
        db.executescript("""
        CREATE TABLE plans(task TEXT PRIMARY KEY,body BLOB);
        CREATE TABLE runs(task TEXT,batch INTEGER,stage INTEGER,role TEXT,body BLOB,
                           checksum TEXT,PRIMARY KEY(task,batch,stage,role));""")
        with db:
            db.execute("INSERT INTO plans VALUES (?,?)", (tid, encode(manifest)))
        with ThreadPoolExecutor(max_workers=2) as pool:
            for record in pool.map(run, jobs):
                with db:
                    db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)", record)
        report, _ = summarize(db, plan)
    with (output / "report.json").open("xb") as out:
        out.write(encode(report))
    return report


def replay(output):
    with first._open(output / "controls.sqlite") as db:
        report, admitted = summarize(db, build())
    require(encode(report) == (output / "report.json").read_bytes(), "changed report")
    return report, admitted


def cases(output=ROOT / "final"):
    return replay(output)[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["controls", "replay"])
    parser.add_argument("--output", type=Path, default=ROOT / "final")
    args = parser.parse_args()
    report = controls(args.output) if args.action == "controls" else replay(args.output)[0]
    print(json.dumps(report, indent=2))
