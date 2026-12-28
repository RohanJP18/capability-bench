"""Prepare, control and replay supplemental features. No solver dispatch."""

import argparse
import ast
import json
import sqlite3
import time
import zlib
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    decode,
    digest,
    encode,
    h5_validation,
    h7_trials,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h7_extra as extra
from experiments.full_application_rl.v13.local_generation_v3 import h7_sources as src
from tools import lg3_h7_sources as s4

ROOT = s4.ROOT.parent / "extra"
S4 = "a34048201130a5bd6145e24afc92c29d50e7fee47dba032b2961c9df28141fad"
# Do not let a leaked non-daemon connection worker swallow a completed test report.
WORKER = h5_validation._WORKER + "\nimport os\nsys.stdout.flush()\nos._exit(0)\n"
TIMEOUT = 40

# The lifetime of the unittest loop must include asynchronously queued cleanup.
# No patching, retries, warning filters or changes to native test definitions.
DRAIN = b"""import asyncio, threading, pytest

@pytest.fixture(autouse=True)
def drain_workers(request):
    case=request.instance
    if hasattr(case, 'addAsyncCleanup'):
        previous=set(threading.enumerate())
        async def drain():
            pending=set(threading.enumerate())-previous
            loop=asyncio.get_running_loop()
            deadline=loop.time()+0.25
            while loop.time()<deadline and any(t.is_alive() for t in pending):
                await asyncio.sleep(0.002)
        case.addAsyncCleanup(drain)
"""


def _sources():
    report = s4.replay(s4.ROOT, S4)
    with s4._open(s4.ROOT) as db:
        plan = decode(db.execute("SELECT body FROM plan").fetchone()[0])
        blobs = dict(db.execute("SELECT * FROM blobs"))
    entries = {}
    for spec, project in zip(report["projects"], plan["projects"], strict=True):
        graph = src._graph(spec, project["commits"], blobs)
        entries[spec["origin"]] = (spec, graph, project)
    return entries


def _chain(spec, project):
    pairs = []
    for prefix in spec.commits:
        matches = [p for p in project["candidates"] if p["fix"].startswith(prefix)]
        require(len(matches) == 1, "unknown S4 candidate")
        pairs.append(matches[0])
    return pairs


def _snapshot(db, oid):
    row = db.execute("SELECT body FROM snapshots WHERE oid=?", (oid,)).fetchone()
    need(row, "missing historical snapshot")
    try:
        entries = decode(zlib.decompress(row[0]))
        return (
            {p: bytes.fromhex(b) for p, (_, b) in entries.items()},
            {p: m for p, (m, _) in entries.items()},
        )
    except (ValueError, zlib.error) as e:
        raise Reject("damaged snapshot") from e


def _read(db, entry, oid):
    spec, graph, _ = entry
    files, modes = _snapshot(db, oid)
    require(src._tree(files, modes) == graph[oid][0], "changed Git tree")
    src._license(files, spec, oid == spec["revision"])
    return files


def _capture(db, entry):
    spec, graph, project = entry
    pairs = [p for d in extra.DESIGNS if d.origin == spec["origin"] for p in _chain(d, project)]
    revisions = {p[k] for p in pairs for k in ("parent", "fix")}
    if spec["origin"] == extra.PATH:
        revisions.add(next(oid for oid in graph if oid.startswith("9c8036b7a9")))
    with s4.fetch(spec, ROOT) as repo:
        for oid in sorted(revisions):
            _, files = src.sources.read_tree(repo, oid)
            modes = src.source_tasks._tree_modes(repo, oid)
            body = encode({p: [modes[p], b.hex()] for p, b in files.items()})
            db.execute("INSERT INTO snapshots VALUES (?,?)", (oid, zlib.compress(body)))
            _read(db, entry, oid)


def _controls(design, i, starter, previous, reference, upstream):
    enabled = set(range(1, i + 1))
    variant = design.alternative
    result = dict(
        reference=reference, alternative=variant(starter, enabled, False), previous=previous
    )
    if upstream != reference:
        result["upstream"] = upstream
    if i == 3:
        result.update(
            starter=starter,
            omit_1=variant(starter, {2, 3}, False),
            omit_2=variant(starter, {1, 3}, False),
            shortcut=variant(starter, enabled, True),
        )
    return result


def build(db, entry, design):
    spec, graph, project = entry
    pairs = _chain(design, project)
    first = pairs[0]["parent"]
    starter = extra.public(_read(db, entry, first), spec["roots"])
    prior = starter
    current = first
    manifest = dict(
        origin=design.origin,
        mechanism=design.mechanism,
        steps=list(design.steps),
        s4=S4,
        pin=spec["revision"],
        first=first,
        starter=h7_trials.tree(starter),
        image=sandbox.image_id(),
        worker=digest(WORKER.encode()),
        timeout=TIMEOUT,
        stages=[],
    )
    stages = []
    checks = design.prelude
    targets = []
    definitions = {}
    for i, pair in enumerate(pairs, 1):
        parent, fix = pair["parent"], pair["fix"]
        require(graph[fix][1] == [parent], "not a direct change")
        bridge = extra.lineage(graph, current, fix)
        before, after = (_read(db, entry, k) for k in (parent, fix))
        old, upstream = (extra.public(files, spec["roots"]) for files in (before, after))
        require(upstream.keys() == old.keys() == starter.keys(), "module boundary changed")
        changed = sorted(p for p in old if old[p] != upstream[p])
        require(
            changed == pair["production_paths"]
            and src._targets(pair["test_paths"], before, after) == pair["targets"],
            "S4 target or production mismatch",
        )
        reference = prior | {p: extra.project(prior[p], old[p], upstream[p]) for p in changed}
        targets.append(pair["targets"])
        checks += design.checks[i - 1]
        if i == 3:
            checks += design.combined
        paths = [n for group in targets for n in group]
        for target in paths:
            path, *name = target.split("::")
            case = src.source_tasks._test_inventory(after[path], path)[tuple(name)]
            identity = digest(ast.dump(case).encode())
            require(
                definitions.setdefault(target, identity) == identity, "earlier native case changed"
            )
        suite = {
            p: v for p, v in after.items() if set(p.split("/")[:-1]) & {"test", "tests", "testing"}
        }
        require(not starter.keys() & suite.keys() and extra.SUITE not in suite)
        if design.origin == extra.ASYNC:
            require("conftest.py" not in after, "fixture collision")
            suite["conftest.py"] = DRAIN
        suite[extra.SUITE] = checks.encode()
        args = [*s4.FLAGS, *paths, extra.SUITE]
        controls = _controls(design, i, starter, prior, reference, upstream)
        roots = {k: h7_trials.tree(files) for k, files in controls.items()}
        require(len(set(roots.values())) == len(roots), "duplicate control tree")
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
        stages.append(dict(controls=controls, suite=suite, args=args))
        prior, current = reference, fix
    return dict(
        manifest=manifest,
        starter=starter,
        stages=stages,
        steps=list(design.steps),
        mechanism=design.mechanism,
    )


def execute(plan, stage, files):
    manifest = plan["manifest"]
    inputs = plan["stages"][stage - 1]
    entry = manifest["stages"][stage - 1]
    need(sandbox.image_id() == manifest["image"], "image drift")
    require(files.keys() == plan["starter"].keys(), "changed paths")
    root = h7_trials.tree(files)
    start = time.monotonic_ns()
    try:
        raw = sandbox.run(files | inputs["suite"], WORKER, args=inputs["args"], timeout=TIMEOUT)
        run = json.loads(raw.rsplit("H5OUTPUT", 1)[1])
    except (OSError, ValueError, IndexError, sandbox.InfrastructureError) as exc:
        raise Hold("V12 grade unavailable") from exc
    run.update(
        stage=stage,
        task_id=key("h7-extra", manifest),
        tests_root=entry["tests_root"],
        tree_root=root,
        started_ns=start,
        elapsed_ns=time.monotonic_ns() - start,
    )
    run["run_id"] = key("h7-extra-run", run)
    return run


def make_case(plan, proofs):
    info = extra.verify(plan["manifest"], proofs)
    tid = info["task_id"]

    def grade(stage, files, arm):
        require(
            type(stage) is int and 1 <= stage <= 3 and (arm == "C" or (arm == "B" and stage == 3)),
            "unexpected arm or stage",
        )
        require(type(files) is dict and files.keys() == plan["starter"].keys(), "changed paths")
        require(key("h7-extra", plan["manifest"]) == tid, "changed plan")
        run = execute(plan, stage, files)
        extra.h7_feature._coverage(run)
        extra.check_environment(run)
        need(run["collected"] == proofs[0][stage - 1]["reference"]["collected"], "lost coverage")
        return dict(
            run_id=run["run_id"],
            checks={n: n in run["passed"] for n in run["collected"]},
            cost="na",
            native=run,
        )

    references = [stage["reference"] for stage in proofs[0]]
    return h7_trials.Case(
        plan["manifest"]["origin"],
        tid,
        plan["mechanism"],
        dict(plan["starter"]),
        list(plan["steps"]),
        grade,
        grader_id=tid,
        native_binding=h7_trials.NativeBinding(
            references[0]["task_id"],
            [list(run["collected"]) for run in references],
            [run["tests_root"] for run in references],
            lambda files: h7_trials.tree(files),
            "h7-extra-run",
        ),
    )


def _open(path):
    need(path.is_file() and not path.is_symlink(), "missing extra ledger")
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def prepare():
    """Archive all selected S4 parent/child Git trees once, without running them."""
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    s4._space(ROOT)
    path = ROOT / "sources.sqlite"
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE snapshots(oid TEXT PRIMARY KEY,body BLOB)")
        for entry in _sources().values():
            with db:
                _capture(db, entry)


def _plans():
    sources = _sources()
    with _open(ROOT / "sources.sqlite") as db:
        return [build(db, sources[d.origin], d) for d in extra.DESIGNS]


def _screen():
    entry = _sources()[extra.PATH]
    oid = next(k for k in entry[1] if k.startswith("9c8036b7a9"))
    with _open(ROOT / "sources.sqlite") as db:
        data = _read(db, entry, oid)
    check = b"""from pathfinding.core.util import raytrace, smoothen_path
from pathfinding.core.grid import Grid

def test_reverse_endpoint():
    assert raytrace([3, 0], [0, 0])[-1] == [0, 0]

def test_obstacle():
    grid=Grid(matrix=[[1,0],[1,1]])
    path=smoothen_path(grid, [[0,0],[0,1],[1,1]], use_raytrace=True)
    for a,b in zip(path,path[1:]):
        assert all(grid.walkable(x,y) for x,y in raytrace(a,b))
"""
    start = time.monotonic_ns()
    raw = sandbox.run(
        data | {extra.SUITE: check},
        WORKER,
        args=[*s4.FLAGS, "test/util_test.py", extra.SUITE],
        timeout=TIMEOUT,
    )
    obs = json.loads(raw.rsplit("H5OUTPUT", 1)[1])
    obs.update(
        started_ns=start,
        elapsed_ns=time.monotonic_ns() - start,
        commit=oid,
        checks=digest(check),
        image=sandbox.image_id(),
    )
    return obs


def _read_proofs(db, plan):
    manifest = plan["manifest"]
    tid = key("h7-extra", manifest)
    proofs = [[{} for _ in range(3)] for _ in range(2)]
    for batch, i, role, raw, checksum in db.execute(
        "SELECT batch,stage,role,body,checksum FROM runs WHERE task=?", (tid,)
    ):
        require(batch in (0, 1) and i in (1, 2, 3) and digest(raw) == checksum, "damaged run")
        proofs[batch][i - 1][role] = decode(raw)
    return proofs


def _summarize(db, plans):
    stored = dict(db.execute("SELECT task,body FROM plans"))
    require(
        len(stored) == len(plans)
        and not db.execute(
            "SELECT 1 FROM runs WHERE task NOT IN (SELECT task FROM plans)"
        ).fetchone(),
        "roster drift",
    )
    rows = []
    admitted = []
    for plan in plans:
        manifest = plan["manifest"]
        tid = key("h7-extra", manifest)
        require(stored.get(tid) == encode(manifest), "changed plan")
        proofs = _read_proofs(db, plan)
        row = dict(
            task_id=tid,
            origin=manifest["origin"],
            mechanism=plan["mechanism"],
            executions=sum(len(r) for proof in proofs for r in proof),
        )
        try:
            need(
                not any(
                    "error" in r for proof in proofs for roles in proof for r in roles.values()
                ),
                "unavailable execution",
            )
            result = extra.verify(manifest, proofs)
        except (Hold, Reject) as exc:
            row.update(state="excluded", reason=str(exc))
        else:
            row.update(
                result,
                state="verified",
                native=[n - j for n, j in zip(result["inventories"], [2, 3, 5], strict=True)],
            )
            admitted.append(make_case(plan, proofs))
        rows.append(row)
    screen, sha = db.execute("SELECT body,checksum FROM screening").fetchone()
    require(digest(screen) == sha, "damaged exclusion")
    raw = decode(screen)
    extra.h7_feature._coverage(raw)
    require(
        all(n.startswith(extra.SUITE + "::") for n in raw["failed"]) and len(raw["passed"]) >= 3,
        "inconclusive smoothing check",
    )
    disposition = dict(
        origin=extra.PATH,
        mechanism="Grid path smoothing",
        state="excluded",
        reason="historical reference failed independent checks"
        if raw["failed"]
        else "unverified history",
        commit=raw["commit"],
        receipt=sha,
        failed=len(raw["failed"]),
        passed=len(raw["passed"]),
    )
    return dict(
        schema="h7-extra-v1",
        s4=S4,
        verified=len(admitted),
        candidates=rows,
        screened=[disposition],
        executions=1 + sum(r["executions"] for r in rows),
    ), admitted


def controls(output):
    from concurrent.futures import ThreadPoolExecutor

    s4._space(ROOT)
    plans = _plans()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with closing(sqlite3.connect(output / "controls.sqlite")) as db:
        db.executescript("""
            CREATE TABLE plans(task TEXT PRIMARY KEY, body BLOB);
            CREATE TABLE runs(task TEXT, batch INTEGER, stage INTEGER, role TEXT,
                              body BLOB,checksum TEXT,PRIMARY KEY(task,batch,stage,role));
            CREATE TABLE screening(body BLOB, checksum TEXT);
        """)
        with db:
            for plan in plans:
                meta = plan["manifest"]
                db.execute("INSERT INTO plans VALUES (?,?)", (key("h7-extra", meta), encode(meta)))
        raw = encode(_screen())
        with db:
            db.execute("INSERT INTO screening VALUES (?,?)", (raw, digest(raw)))
        queue = [
            (plan, batch, i, role, files)
            for batch in range(2)
            for plan in plans
            for i, stage in enumerate(plan["stages"], 1)
            for role, files in stage["controls"].items()
        ]

        def evaluate(job):
            plan, batch, i, role, files = job
            try:
                result = execute(plan, i, files)
            except Hold as exc:
                result = dict(error=str(exc))
            raw = encode(result)
            return (key("h7-extra", plan["manifest"]), batch, i, role, raw, digest(raw))

        with ThreadPoolExecutor(max_workers=2) as pool:
            for record in pool.map(evaluate, queue):
                with db:
                    db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)", record)
        report, _ = _summarize(db, plans)
    with (output / "report.json").open("xb") as f:
        f.write(encode(report))
    return report


def _load(output):
    with _open(output / "controls.sqlite") as db:
        report, admitted = _summarize(db, _plans())
    require(encode(report) == (output / "report.json").read_bytes(), "changed extra report")
    return report, admitted


def cases(output=ROOT / "final"):
    """Only twice-verified three-stage features, without running any external code."""
    return _load(output)[1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "controls", "replay"])
    parser.add_argument("--output", type=Path, default=ROOT / "final")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare()
    else:
        report = controls(args.output) if args.action == "controls" else _load(args.output)[0]
        print(json.dumps(report, indent=2))
