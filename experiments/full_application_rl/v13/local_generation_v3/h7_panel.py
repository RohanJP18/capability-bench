"""Prospective H7 panel. Lineages and conditions are fixed before any solver sees the board."""

import fcntl
import sqlite3
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager

from . import decode, digest, encode, h7_horizon, key, need, require
from . import h7_trials as trial

DRAWS = 5
TICKETS = 20


def arms(case):
    if case.kind == "performance":
        return ("D", [])
    require(case.kind == "feature" and 3 <= len(case.stages) <= 5, "advanced feature required")
    if case.cost:
        return ("E", ["B", "C"])
    return ("C", ["B"])


def assess(cases):
    """Never choose the most favorable subset from a pool with observed scores."""
    starters = set()
    ids = set()
    projects = Counter()
    mechanisms = Counter()
    methods = Counter()
    for case in cases:
        primary, _ = arms(case)
        plan = trial.manifest(case, primary, 1, "calibration")
        require(plan["task"] not in ids, "repeated task")
        require(plan["starter"] not in starters, "repeated starter")
        ids.add(plan["task"])
        starters.add(plan["starter"])
        projects[case.origin] += 1
        mechanisms[case.mechanism] += 1
        methods[primary] += 1
    gaps = []
    if len(cases) != TICKETS:
        gaps.append(f"need exactly {TICKETS} validated primary tasks")
    if len(projects) < 10 or max(projects.values()) > 2:
        gaps.append("need ten independent families with at most two tasks per family")
    if len(mechanisms) < 5:
        gaps.append("need at least five demonstrated mechanisms")
    return dict(
        ready=not gaps,
        gaps=gaps,
        tasks=len(cases),
        projects=dict(projects),
        mechanisms=dict(mechanisms),
        methods=dict(methods),
    )


def _study(cases, phase, exposed):
    require(phase in ("calibration", "confirmation"), "wrong panel phase")
    status = assess(cases)
    need(status["ready"], " / ".join(status["gaps"]))
    if phase == "confirmation":
        need(exposed, "missing previous exposure history")
        require(set(status["projects"]).isdisjoint(exposed), "family exposure")
    study = dict(phase=phase, primary=[], comparison=[], excluded_origins=sorted(exposed or []))
    for case in cases:
        chosen, controls = arms(case)
        for draw in range(1, DRAWS + 1):
            study["primary"].append(trial.manifest(case, chosen, draw, phase))
            for arm in controls:
                study["comparison"].append(trial.manifest(case, arm, draw, phase))
    study["panel_id"] = key("h7-panel", study)
    return study


def freeze(root, cases, *, phase="calibration", exposed=None):
    study = _study(cases, phase, exposed)
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    with closing(sqlite3.connect(root / "panel.sqlite")) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS study(id INTEGER PRIMARY KEY CHECK(id=1),"
            "body BLOB NOT NULL)"
        )
        db.execute("INSERT OR IGNORE INTO study VALUES(1,?)", (encode(study),))
        require(
            db.execute("SELECT body FROM study").fetchall() == [(encode(study),)],
            "different frozen panel",
        )
    return study


def workload(study):
    plans = study["primary"] + study["comparison"]
    stages = sum(len(p["steps"]) if p["arm"] in ("C", "E") else 1 for p in plans)
    return dict(
        primary=len(study["primary"]),
        comparison=len(study["comparison"]),
        stages=stages,
        receipts=2 * stages,
    )


def schedule(study, cases, workers):
    """Run each draw across origins. Cost experiments get a dedicated window."""
    require(type(workers) is int and 1 <= workers <= 4, "invalid worker count")
    timed = {c.task_id for c in cases if c.cost}
    waves = []
    for group in ("primary", "comparison"):
        for draw in range(1, DRAWS + 1):
            plans = [p for p in study[group] if p["draw"] == draw]
            batch = []
            for plan in plans:
                if plan["task"] in timed:
                    waves.append([plan])
                    continue
                for wave in batch:
                    if len(wave) < workers and all(p["origin"] != plan["origin"] for p in wave):
                        wave.append(plan)
                        break
                else:
                    batch.append([plan])
            waves.extend(batch)
    return waves


@contextmanager
def exclusive(root):
    """Guard dispatch and manual crash disposition with a process-lifetime lock."""
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / ".dispatch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            need(False, "active dispatch")
        yield


def interrupt(root, slots):
    """Account for a reviewed, abandoned wave without overwriting any observation."""
    with exclusive(root):
        status = progress(root)
        require(slots and sorted(slots) == status["reservations"], "reservation set changed")
        with closing(sqlite3.connect(root / "trials.sqlite")) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "create table if not exists interruptions (id text primary key, "
                "evidence text not null, recorded_ns integer not null)"
            )
            for slot in slots:
                (h, body, checksum) = db.execute(
                    "select header,body,checksum from stages where id=?", (slot,)
                ).fetchone()
                require(body is None and checksum is None, "reservation changed")
                evidence = trial.interruption_digest(root, slot, h)
                db.execute(
                    "insert into interruptions values(?,?,?)", (slot, evidence, time.time_ns())
                )
        return progress(root)


def run(root, cases, solver, **kwargs):
    with exclusive(root):
        return _run(root, cases, solver, **kwargs)


def _run(root, cases, solver, *, phase="calibration", exposed=None, workers=1, admission=None):
    if solver is None:
        need((root / "panel.sqlite").is_file(), "no frozen panel to replay")
    frozen = freeze(root, cases, phase=phase, exposed=exposed)
    if (root / "trials.sqlite").exists():
        need(progress(root)["reserved"] == 0, "reserved stage requires review")
    by_id = {c.task_id: c for c in cases}
    results = {}

    def observe(plan):
        row = trial.perform(
            root, by_id[plan["task"]], plan["arm"], plan["draw"], solver, phase=phase
        )
        require(row["plan"] == plan, "frozen plan changed")
        return row

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for wave in schedule(frozen, cases, workers):
            if solver is not None and admission:
                admission(wave)
            batch = list(pool.map(observe, wave))
            for row in batch:
                results[key("h7-plan", row["plan"])] = row
            if solver is not None:
                need(
                    all(r["outcome"] not in ("infrastructure", "unscored") for r in batch),
                    "unscored or interrupted dispatch, preserve reservations and diagnose",
                )
    rows = [results[key("h7-plan", plan)] for plan in frozen["primary"] + frozen["comparison"]]
    return dict(
        panel_id=frozen["panel_id"], workload=workload(frozen), **trial.report(rows, frozen=frozen)
    )


def _check_audits(db):
    if not db.execute(
        "select 1 from sqlite_master where type='table' and name='interruptions'"
    ).fetchone():
        return
    for slot, header in db.execute(
        "select a.id,s.header from interruptions a left join stages s on s.id=a.id"
    ):
        require(header is not None, "lost interrupted reservation")
        record = decode(header)
        n, plan = record["stage"], record["plan"]
        require(key("h7-slot", [plan, n]) == slot, "different interrupted slot")
        for later in range(n + 1, len(plan["steps"]) + 1):
            require(
                not db.execute(
                    "select 1 from stages where id=?", (key("h7-slot", [plan, later]),)
                ).fetchone(),
                "continued interrupted trial",
            )


def progress(root):
    """Read-only dispatch counts. Only a full replay of materialized inputs can verify results."""

    def open_readonly(name):
        path = root / name
        need(path.is_file() and not path.is_symlink(), "missing ledger")
        return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))

    with open_readonly("panel.sqlite") as db:
        ((body,),) = db.execute("select body from study").fetchall()
    study = decode(body)
    ident = study.pop("panel_id")
    require(ident == key("h7-panel", study), "corrupt study")
    planned = workload(study)
    members = {}
    for kind in ("primary", "comparison"):
        for plan in study[kind]:
            last = len(plan["steps"])
            for n in range(1, last + 1) if plan["arm"] in ("C", "E") else [last]:
                slot = key("h7-slot", [plan, n])
                require(slot not in members, "repeated stage")
                members[slot] = (plan, n, kind)
    counts = Counter()
    attempts = Counter()
    reservations = []
    withheld = set()
    if (root / "trials.sqlite").exists():
        with open_readonly("trials.sqlite") as db:
            db.execute("begin")
            _check_audits(db)
            for slot, h, body, checksum in db.execute("select id,header,body,checksum from stages"):
                require(slot in members, "unplanned stage")
                plan, n, kind = members.pop(slot)
                header = decode(h)
                require(header["plan"] == plan and header["stage"] == n, "unmatched header")
                if trial.interruption(db, root, slot, h, body):
                    require(checksum is None, "unexpected checksum")
                    counts["interrupted"] += 1
                    withheld.update(
                        key("h7-slot", [plan, j]) for j in range(n + 1, len(plan["steps"]) + 1)
                    )
                    continue
                if body is None:
                    reservations.append(slot)
                    require(checksum is None, "unexpected checksum")
                    counts["reserved"] += 1
                    continue
                require(digest(body) == checksum, "corrupt trial body")
                row = decode(body)
                require(row["stage"] == n and row["slot"] == slot, "different stage")
                counts["recorded"] += 1
                counts["receipts"] += len(row["grades"])
                if n == len(plan["steps"]) or row["outcome"] not in (
                    "success",
                    "semantic",
                    "efficiency",
                ):
                    attempts[kind] += 1
    require(withheld <= members.keys(), "continued interrupted trial")
    return dict(
        reservations=sorted(reservations),
        withheld=len(withheld),
        interrupted=counts["interrupted"],
        verified=False,
        panel_id=ident,
        phase=study["phase"],
        planned=planned,
        recorded=counts["recorded"],
        reserved=counts["reserved"],
        receipts=counts["receipts"],
        absent=len(members) - len(withheld),
        primary_finished=attempts["primary"],
        comparison_finished=attempts["comparison"],
    )


def unreachable(metrics, total):
    """Necessary bounds only. A missing slot cannot be replaced or treated as a loss."""
    require(
        total == TICKETS * DRAWS
        and 0 <= metrics["solved"] <= metrics["valid"] <= metrics["attempts"] <= total
        and len(metrics["times_s"]) == metrics["valid"],
        "unexpected denominator",
    )
    reasons = []
    if metrics["valid"] != metrics["attempts"]:
        reasons.append("incomplete_evidence")
    if metrics["solved"] > 40:
        reasons.append("above_success_band")
    if metrics["solved"] + total - metrics["attempts"] < 20:
        reasons.append("below_success_band")
    if sum(t < 480 for t in metrics["times_s"]) > total // 2:
        reasons.append("short_median")
    if sum(t > 900 for t in metrics["times_s"]) > total // 2:
        reasons.append("long_median")
    return reasons


def checkpoint(root, cases):
    """Verify terminal calibration attempts at one SQLite snapshot, with no dispatch or writes."""
    study = _study(cases, "calibration", None)
    paths = [root / f"{s}.sqlite" for s in ("panel", "trials")]
    need(all(p.is_file() and not p.is_symlink() for p in paths), "missing study")
    with closing(sqlite3.connect(paths[0].resolve().as_uri() + "?mode=ro", uri=True)) as db:
        require(
            db.execute("select body from study").fetchall() == [(encode(study),)],
            "different frozen panel",
        )
    cases_by_id = {c.task_id: c for c in cases}
    results = {"primary": [], "comparison": []}
    breadth = Counter()
    with closing(sqlite3.connect(":memory:")) as db:
        with closing(
            sqlite3.connect(paths[1].resolve().as_uri() + "?mode=ro", uri=True)
        ) as original:
            original.backup(db)
        db.execute("pragma query_only=ON")
        _check_audits(db)
        members = {key("h7-plan", p): role for role in results for p in study[role]}
        terminal = set()
        widths = {}
        for slot, h, body, checksum in db.execute("select id,header,body,checksum from stages"):
            header = decode(h)
            plan, n = header["plan"], header["stage"]
            ident = key("h7-plan", plan)
            last = len(plan["steps"])
            require(
                ident in members
                and slot == key("h7-slot", [plan, n])
                and (n == last or plan["arm"] in ("C", "E") and 1 <= n < last),
                "foreign stage",
            )
            if trial.interruption(db, root, slot, h, body):
                terminal.add(ident)
            if body is None:
                require(checksum is None, "unexpected checksum")
                continue
            require(digest(body) == checksum, "changed body")
            row = decode(body)
            widths[slot] = len(row["edits"])
            if n == last or row["outcome"] not in ("semantic", "success", "efficiency"):
                terminal.add(ident)
        for role, finished in results.items():
            for plan in study[role]:
                if key("h7-plan", plan) not in terminal:
                    continue
                row = trial._attempt(db, root, cases_by_id[plan["task"]], plan, None)
                finished.append(row)
                if role == "primary" and plan["draw"] == 1 and trial._stats([row])["valid"]:
                    breadth[max(widths[s["slot"]] for s in row["stages"])] += 1
    rows = results["primary"] + results["comparison"]
    report = trial.report(rows, frozen=study if len(rows) == len(members) else None)
    metrics = trial._stats(results["primary"])
    return dict(
        panel_id=study["panel_id"],
        planned=workload(study),
        qualified=False,
        pending={role: len(study[role]) - len(rs) for role, rs in results.items()},
        primary=metrics,
        staged={role: h7_horizon.diagnostics(rs) for role, rs in results.items()},
        comparison=trial._stats(results["comparison"]),
        primary_first_draw_max_files_per_stage=dict(breadth),
        observed_stages=sum(s["process"] is not None for r in rows for s in r["stages"]),
        receipts=sum(len(s["grades"]) for r in rows for s in r["stages"]),
        unreachable=unreachable(metrics, len(study["primary"])),
        pairs=report["pairs"],
    )
