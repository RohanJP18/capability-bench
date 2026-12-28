"""H7 development dispatch. One SQLite reservation per solver stage, no silent retries."""

import json
import math
import sqlite3
from collections import Counter
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import PurePosixPath
from statistics import median

from . import Hold, decode, digest, encode, key, need, require, valid_id
from .h5_study import POLICY

NS = 1_000_000_000


@dataclass(frozen=True)
class NativeBinding:
    task_id: str
    inventories: list
    suites: list
    root: Callable
    domain: str

    def verify(self, stage, files, grade):
        from .h7_feature import _coverage

        native = grade.get("native")
        require(isinstance(native, dict), "missing native evidence")
        require(
            native.get("task_id") == self.task_id
            and native.get("stage", stage) == stage
            and native.get("tests_root") == self.suites[stage - 1]
            and native.get("tree_root") == self.root(files)
            and native.get("collected") == self.inventories[stage - 1]
            and native.get("elapsed_ns", 0) > 0
            and native.get("run_id") == grade["run_id"],
            "unbound native evidence",
        )
        _coverage(native)
        passed = set(native["passed"])
        require(
            all(grade["checks"].get(k) is (k in passed) for k in native["collected"]),
            "native result missing or changed",
        )
        if self.domain in ("h7-extra-run", "h7-feature-run"):
            require(
                key(self.domain, {k: v for k, v in native.items() if k != "run_id"})
                == grade["run_id"],
                "invalid native digest",
            )
        else:
            require(self.domain == "h5-run", "unexpected execution protocol")


def _evidence(case, plan, i, files, row):
    if plan["phase"] == "test":
        return
    for grade in row["grades"]:
        if plan["arm"] != "D":
            require(case.native_binding is not None, "missing native evidence")
            case.native_binding.verify(i, files, grade)
        if (plan["arm"] in ("D", "E") or case.cost and plan["arm"] == "C") and i == len(
            plan["steps"]
        ):
            from . import h7_cost_audit

            h7_cost_audit.validate(plan, i, files, grade)


@dataclass
class Case:
    origin: str
    task_id: str
    mechanism: str
    files: dict[str, bytes]
    stages: list[str]
    grade: Callable
    cost: str = ""
    grader_id: str = ""
    kind: str = "feature"
    native_binding: NativeBinding | None = None
    dependencies: tuple[tuple[int, int], ...] | None = None


def tree(files):
    require(files and len(files) <= 20000, "empty or oversized source")
    for name, data in files.items():
        p = PurePosixPath(name)
        require(
            p.as_posix() == name
            and not p.is_absolute()
            and p.suffix in {".py", ".pyi"}
            and not any(s.startswith(".") or s in {"test", "tests", "testing"} for s in p.parts)
            and not p.name.startswith("test_")
            and not p.name.endswith("_test.py")
            and not any(c in name for c in ("\\", ":", "\0")),
            "unsafe public path",
        )
        require(type(data) is bytes and len(data) <= 2 << 20, "invalid source bytes")
    require(len(set(n.casefold() for n in files)) == len(files), "case collision")
    require(sum(map(len, files.values())) <= 64 << 20, "workspace too large")
    return key("h7-source", {p: digest(data) for p, data in files.items()})


def manifest(case, arm, draw, phase):
    require(phase in {"test", "smoke", "calibration", "confirmation"}, "unknown phase")
    require(type(draw) is int and 1 <= draw <= (1 if phase == "smoke" else 5), "invalid draw")
    require(valid_id(case.task_id) and case.origin and case.mechanism, "bad case")
    if phase != "test":
        require(valid_id(case.grader_id), "missing grader binding")
    require(
        arm
        in {"baseline": ["A"], "feature": ["B", "C", "E"], "performance": ["D"]}.get(case.kind, []),
        "different method",
    )
    require(
        (2 if case.kind == "feature" else 1) <= len(case.stages) <= 5
        and all(s.strip() for s in case.stages)
        and len(set(case.stages)) == len(case.stages),
        "invalid milestones",
    )
    require(arm not in ("D", "E") or case.cost.strip(), "no verified workload")
    return dict(
        edition="h7.3",
        origin=case.origin,
        task=case.task_id,
        mechanism=case.mechanism,
        grader=case.grader_id,
        arm=arm,
        phase=phase,
        draw=draw,
        policy=POLICY,
        starter=tree(case.files),
        steps=list(case.stages),
        cost=case.cost if arm in ("D", "E") else "",
        seconds=1200 if arm == "A" else 1800,
    )


def ticket(plan, stage):
    visible = plan["steps"][:stage]
    text = "\n\n".join(visible)
    if stage == len(plan["steps"]) and plan["cost"]:
        text += "\n\n" + plan["cost"]
    if plan["arm"] != "A":
        text += (
            "\n\nPreserve previous requirements and existing behavior. "
            "Edit only the supplied production Python files. Private verification runs separately."
        )
    return text


def _receipt_pair(case, arm, stage, submitted):
    before = tree(submitted)
    raw = []
    try:
        for _ in range(2):
            receipt = case.grade(stage, dict(submitted), arm)
            require(tree(submitted) == before and valid_id(receipt["run_id"]), "invalid receipt")
            require(
                receipt["checks"] and all(type(x) is bool for x in receipt["checks"].values()),
                "missing check outcomes",
            )
            require(receipt["cost"] in ("na", "pass", "slow"), "unmeasured cost")
            if arm in ("D", "E") and stage == len(case.stages) and all(receipt["checks"].values()):
                need(receipt["cost"] != "na", "workload unmeasured")
            raw.append(receipt)
    except Hold:
        return raw, "unscored"
    return raw, _verdict(raw, arm in ("D", "E") and stage == len(case.stages))


def _verdict(raw, timed):
    if len(raw) < 2:
        return "unscored"
    require(len(raw) == 2, "invalid grade count")
    a, b = raw
    for g in raw:
        require(
            valid_id(g["run_id"])
            and g["checks"]
            and all(type(v) is bool for v in g["checks"].values()),
            "invalid grade",
        )
        require(g["cost"] in ("na", "pass", "slow"), "invalid cost decision")
        if all(g["checks"].values()):
            require(timed == (g["cost"] != "na"), "missing or unexpected cost proof")
        if "native" in g:
            native = g["native"]
            require(
                native["call_failures"] == native["failed"]
                and sorted(native["passed"] + native["failed"]) == native["collected"]
                and native["exit_code"] == int(bool(native["failed"])),
                "invalid native grade",
            )
            for name in native["passed"] + native["failed"]:
                if name in g["checks"]:
                    require(
                        g["checks"][name] == (name in native["passed"]), "incorrect native grade"
                    )
            require(not native["failed"] or not all(g["checks"].values()), "hidden native failure")
    require(a["run_id"] != b["run_id"], "reused grade receipt")
    if a["checks"] != b["checks"] or a["cost"] != b["cost"]:
        return "unscored"
    if not all(a["checks"].values()):
        return "semantic"
    return "efficiency" if a["cost"] == "slow" else "success"


def _validate_stage(row, plan, i, prior, remaining):
    require(
        row["stage"] == i
        and row["before"] == prior
        and valid_id(row["after"])
        and row["slot"] == key("h7-slot", [plan, i]),
        "stage or continuity mismatch",
    )
    if row["outcome"] == "interrupted":
        require(
            row["after"] == prior
            and not row["grades"]
            and row["process"] is None
            and valid_id(row.get("interruption")),
            "invalid interruption",
        )
        return
    process = row["process"]
    state = process["state"]
    require(
        type(process["elapsed_ns"]) is int
        and process["elapsed_ns"] >= 0
        and valid_id(process["run_id"])
        and remaining > 0,
        "invalid process",
    )
    if state == "returned" and process["elapsed_ns"] >= remaining:
        state = "timeout"
    if state == "returned":
        require(bool(process.get("thread")), "missing solver identity")
        if plan["phase"] != "test":
            require(
                valid_id(process.get("events"))
                and process.get("usage")
                and process.get("exit_code") == 0,
                "invalid execution evidence",
            )
        state = _verdict(row["grades"], plan["arm"] in ("D", "E") and i == len(plan["steps"]))
    else:
        require(
            state in ("timeout", "infrastructure", "invalid") and not row["grades"],
            "unscored process carries grades",
        )
    require(row["outcome"] == state, "outcome mismatch")


def _validate_trial(row):
    plan = row["plan"]
    last = len(plan["steps"])
    remaining = plan["seconds"] * NS
    prior = plan["starter"]
    stages = row["stages"]
    sequence = list(range(1, last + 1)) if plan["arm"] in ("C", "E") else [last]
    require(0 < len(stages) <= len(sequence), "unexpected stage count")
    seen = set()
    passed = set()
    broken = set()
    for pos, stage in enumerate(stages):
        _validate_stage(stage, plan, sequence[pos], prior, remaining)
        prior = stage["after"]
        if stage["process"] is not None:
            remaining -= stage["process"]["elapsed_ns"]
        if stage["outcome"] in ("success", "semantic", "efficiency"):
            checks = stage["grades"][0]["checks"]
            require(seen <= checks.keys(), "lost earlier checks")
            seen.update(checks)
            broken.update(k for k in passed if not checks[k])
            passed.update(k for k, v in checks.items() if v)
            require(pos + 1 < len(stages) or sequence[pos] == last, "incomplete trial")
        else:
            require(pos + 1 == len(stages), "continued interrupted trial")
    require(
        row["outcome"] == stages[-1]["outcome"]
        and len(broken) == row["regressions"]
        and row["elapsed_ns"]
        == (None if row["outcome"] == "interrupted" else plan["seconds"] * NS - remaining),
        "inconsistent result",
    )


def _store(db, slot_id, record):
    body = encode(record)
    with db:
        changed = db.execute(
            "UPDATE stages SET body=?,checksum=? WHERE id=? AND body IS NULL",
            (body, digest(body), slot_id),
        ).rowcount
        require(changed == 1, "reservation changed")


def interruption_digest(root, slot, header):
    """Only an observed unfinished turn can be sealed. Never derive an answer from its events."""
    folder = root / slot
    path = folder / "events.jsonl"
    require(not folder.is_symlink() and path.is_file() and not path.is_symlink(), "missing events")
    raw = path.read_bytes()
    kinds = [json.loads(line)["type"] for line in raw.splitlines()]
    require(
        kinds.count("turn.started") == 1
        and set(kinds)
        <= {"thread.started", "turn.started", "item.started", "item.updated", "item.completed"},
        "not an interrupted turn",
    )
    return key("h7-interruption", [slot, digest(header), digest(raw)])


def interruption(db, root, slot, header, body):
    if not db.execute(
        "select 1 from sqlite_master where type='table' and name='interruptions'"
    ).fetchone():
        return None
    audit = db.execute("select evidence from interruptions where id=?", (slot,)).fetchone()
    if audit is None:
        return None
    require(
        body is None and audit[0] == interruption_digest(root, slot, header), "changed interruption"
    )
    return audit[0]


def _stage(db, root, case, plan, solver, files, stage, remaining):
    prompt = ticket(plan, stage)
    slot_id = key("h7-slot", [plan, stage])
    state = tree(files)
    header = encode(
        dict(
            plan=plan, stage=stage, prior=state, prompt=digest(prompt.encode()), remaining=remaining
        )
    )
    existing = db.execute(
        "SELECT header,body,checksum FROM stages WHERE id=?", (slot_id,)
    ).fetchone()
    if existing is not None:
        h, body, checksum = existing
        require(h == header, "changed reserved inputs")
        audit = interruption(db, root, slot_id, h, body)
        if audit:
            require(checksum is None, "unexpected interrupted checksum")
            return files, dict(
                slot=slot_id,
                stage=stage,
                before=state,
                after=state,
                outcome="interrupted",
                grades=[],
                process=None,
                interruption=audit,
            )
        need(body is not None, "reserved stage requires review")
        require(digest(body) == checksum, "changed receipt")
        record = decode(body)
        event = record["process"].get("events")
        if event is not None:
            path = root / slot_id / "events.jsonl"
            require(
                path.is_file() and not path.is_symlink() and digest(path.read_bytes()) == event,
                "changed solver event file",
            )
        updated = {p: bytes.fromhex(v) for p, v in record.pop("edits").items()}
        require(updated.keys() <= files.keys(), "invalid replay path")
        submitted = files | updated
        require(
            record["slot"] == slot_id
            and record["before"] == state
            and record["after"] == tree(submitted),
            "broken replay chain",
        )
        _validate_stage(record, plan, stage, state, remaining)
        _evidence(case, plan, stage, submitted, record)
        return submitted, record
    need(solver is not None, "absent observation")
    require(not interruption(db, root, slot_id, header, None), "lost reservation")
    require(not (root / slot_id).exists(), "orphaned solver evidence")
    with db:
        db.execute("INSERT INTO stages(id,header) VALUES (?,?)", (slot_id, header))
    submitted, process = solver(dict(files), prompt, remaining, root / slot_id)
    require(
        process["state"] in ("returned", "timeout", "infrastructure", "invalid")
        and type(process["elapsed_ns"]) is int
        and process["elapsed_ns"] >= 0
        and valid_id(process["run_id"]),
        "bad solver response",
    )
    require(submitted.keys() == files.keys(), "workspace changed")
    raw = []
    outcome = process["state"]
    if outcome == "returned" and process["elapsed_ns"] >= remaining:
        outcome = "timeout"
    if outcome == "returned":
        require(process.get("thread"), "missing thread")
        raw, outcome = _receipt_pair(case, plan["arm"], stage, submitted)
    record = dict(
        slot=slot_id,
        stage=stage,
        before=state,
        after=tree(submitted),
        process=process,
        outcome=outcome,
        grades=raw,
    )
    _validate_stage(record, plan, stage, state, remaining)
    _evidence(case, plan, stage, submitted, record)
    _store(
        db,
        slot_id,
        dict(record, edits={p: data.hex() for p, data in submitted.items() if data != files[p]}),
    )
    return submitted, record


def perform(root, case, arm, draw, solver, *, phase="smoke", legacy=False):
    plan = manifest(case, arm, draw, phase)
    if legacy:
        require(phase == "smoke" and solver is None, "diagnostic replay only")
        plan["edition"] = "h7.2"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(root / "trials.sqlite", timeout=30)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS stages(id TEXT PRIMARY KEY,header BLOB NOT NULL,"
            "body BLOB,checksum TEXT)"
        )
        return _attempt(db, root, case, plan, solver)


def _attempt(db, root, case, plan, solver):
    arm = plan["arm"]
    remaining = plan["seconds"] * NS
    files = dict(case.files)
    last = len(plan["steps"])
    checked = set()
    retained = set()
    broken = set()
    observations = []
    for i in range(1, last + 1) if arm in ("C", "E") else [last]:
        files, row = _stage(db, root, case, plan, solver, files, i, remaining)
        observations.append(row)
        if row["outcome"] == "interrupted":
            break
        remaining -= row["process"]["elapsed_ns"]
        if row["outcome"] not in ("success", "semantic", "efficiency"):
            break
        checks = row["grades"][0]["checks"]
        need(checked <= checks.keys(), "lost earlier behavior")
        checked.update(checks)
        broken.update(c for c in retained if not checks[c])
        retained.update(c for c, v in checks.items() if v)
    return dict(
        plan=plan,
        stages=observations,
        regressions=len(broken),
        elapsed_ns=None
        if observations[-1]["outcome"] == "interrupted"
        else plan["seconds"] * NS - remaining,
        outcome=observations[-1]["outcome"],
    )


def _wilson(wins, n):
    if not n:
        return None
    z = 1.96
    p = wins / n
    center = p + z * z / (2 * n)
    delta = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return [round((center + d) / (1 + z * z / n), 4) for d in (-delta, delta)]


def _stats(rows):
    counts = Counter(r["outcome"] for r in rows)
    valid = [r for r in rows if r["outcome"] in ("success", "semantic", "efficiency", "timeout")]
    solved = counts["success"]
    times = sorted(r["elapsed_ns"] / NS for r in valid)
    solves = [r["elapsed_ns"] / NS for r in valid if r["outcome"] == "success"]
    return dict(
        attempts=len(rows),
        valid=len(valid),
        solved=solved,
        outcomes=dict(counts),
        wilson95=_wilson(solved, len(valid)),
        median_active_s=median(times) if times else None,
        times_s=times,
        median_solved_s=median(solves) if solves else None,
        regressions=sum(r["regressions"] for r in valid),
        timeout_rate=counts["timeout"] / len(valid) if valid else None,
        timeout_s=[r["elapsed_ns"] / NS for r in valid if r["outcome"] == "timeout"],
    )


def report(rows, *, frozen=None):
    seen = set()
    slots = {}
    for row in rows:
        _validate_trial(row)
        plan = row["plan"]
        label = (plan["task"], plan["arm"], plan["draw"])
        require(label not in slots, "repeated draw")
        slots[label] = row
        for stage in row["stages"]:
            process = stage["process"]
            ids = [
                stage["slot"],
                process["run_id"] if process else stage["interruption"],
                *(g["run_id"] for g in stage["grades"]),
            ]
            ids.extend(g["cpu"]["run_id"] for g in stage["grades"] if g.get("cpu"))
            if process and process.get("thread"):
                ids.append(process["thread"])
            for name in ids:
                require(name not in seen, "repeated process or receipt")
                seen.add(name)
    phases = {r["plan"]["phase"] for r in rows}
    require(len(phases) <= 1, "mixed phases")
    groups = {arm: _stats([r for r in rows if r["plan"]["arm"] == arm]) for arm in "ABCDE"}
    missing = [a for a, g in groups.items() if not g["valid"]]
    pairs = {}
    for first, last in ("BC", "CE"):
        delta = []
        for (tid, arm, draw), one in slots.items():
            two = slots.get((tid, last, draw))
            if arm != first or not two:
                continue
            for field in ("origin", "starter", "steps", "seconds", "policy", "grader"):
                require(one["plan"][field] == two["plan"][field], "unmatched comparison")
            if all(_stats([r])["valid"] for r in (one, two)):
                delta.append(
                    dict(
                        success_delta=int(two["outcome"] == "success")
                        - int(one["outcome"] == "success"),
                        active_delta_s=(two["elapsed_ns"] - one["elapsed_ns"]) / NS,
                    )
                )
        pairs[first + last] = delta
    return dict(
        phase=next(iter(phases), None),
        advanced=advanced(rows, frozen=frozen),
        arms=groups,
        missing=missing,
        pairs=pairs,
        tasks=len({r["plan"]["task"] for r in rows}),
        families=len({r["plan"]["origin"] for r in rows}),
        mechanisms=len({r["plan"]["mechanism"] for r in rows}),
        qualified=False,
        qualification="diagnostic_only",
    )


def advanced(rows, *, frozen=None):
    """Predeclared primary condition, one contribution per independent task/draw."""
    selected = {}
    if frozen is not None:
        require(
            key("h7-panel", {k: v for k, v in frozen.items() if k != "panel_id"})
            == frozen["panel_id"],
            "invalid panel digest",
        )
        require(
            [r["plan"] for r in rows] == frozen["primary"] + frozen["comparison"], "different panel"
        )
        for row in rows:
            _validate_trial(row)
            for stage in row["stages"]:
                require(all(g.get("native") for g in stage["grades"]), "missing native evidence")
        rows = rows[: len(frozen["primary"])]
    for row in rows:
        p = row["plan"]
        if p["phase"] not in ("calibration", "confirmation") or p["arm"] not in ("C", "D", "E"):
            continue
        if p["arm"] in "CE" and len(p["steps"]) < 3:
            continue
        k = (p["task"], p["draw"])
        if k not in selected or selected[k]["plan"]["arm"] < p["arm"]:
            selected[k] = row
    values = list(selected.values())
    tasks = {r["plan"]["task"]: r["plan"] for r in values}
    families = Counter(t["origin"] for t in tasks.values())
    mechanisms = {t["mechanism"] for t in tasks.values()}
    stats = _stats(values)
    complete = (
        frozen is not None
        and len(tasks) == 20
        and len(families) >= 10
        and max(families.values()) <= 2
        and len(mechanisms) >= 5
        and stats["valid"] == 100
        and len({v["starter"] for v in tasks.values()}) == 20
        and all(
            set(i for (t, i) in selected if t == tid) == set(range(1, 6))
            and len({row["plan"]["arm"] for (t, _), row in selected.items() if t == tid}) == 1
            for tid in tasks
        )
    )
    difficulty = bool(
        complete
        and 20 <= stats["solved"] <= 40
        and 480 <= stats["median_active_s"] <= 900
        and {"semantic", "efficiency"} <= stats["outcomes"].keys()
    )
    by_family = {o: _stats([r for r in values if r["plan"]["origin"] == o]) for o in families}
    rates = [r["solved"] / r["valid"] for r in by_family.values() if r["valid"]]
    return dict(
        complete=complete,
        difficulty=difficulty,
        tasks=len(tasks),
        family_counts=dict(families),
        mechanisms=len(mechanisms),
        metrics=stats,
        by_family=by_family,
        by_task={tid: _stats([r for r in values if r["plan"]["task"] == tid]) for tid in tasks},
        mean_family_rate=sum(rates) / len(rates) if rates else None,
    )
