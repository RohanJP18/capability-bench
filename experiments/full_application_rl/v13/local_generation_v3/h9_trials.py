"""Pure H9 freeze, physical grade validation and decision replay.

The private adapter authenticates blobs, immutable event roots and reviewer identities.
It supplies a zero-dispatch rebuild of the selected tasks and configuration from
construction artifacts. Neither grade requests nor a synthetic PASS authorize work.
"""

from collections import Counter
from copy import deepcopy
from subprocess import SubprocessError

from tools.lg3_h9_guest import inventory

from ...v12.sandbox import InfrastructureError
from . import Hold, Reject, decode, digest, encode, require, valid_id
from .h5_study import POLICY
from .h9_controls import CATEGORIES
from .h9_history import identity, seed

NS = 10**9
LIMIT_NS = 1800 * NS
_CONFIG_IDS = {"edition", "policy", "selection", "exclusions", "grader", "clock"}
_TASK_IDS = {
    "id",
    "view",
    "prompt",
    "suite",
    "runtime",
    "image",
    "starter",
    "reference",
    "blind",
    "eligibility",
}
_TASK_NAMES = {"family", "repository", "lineage", "primary", "reviewer", "builder"}
_TASK_FIELDS = _TASK_IDS | _TASK_NAMES | {"checks", "preserved", "skips", "exposed", "controls"}


def _name(value):
    return type(value) is str and bool(value.strip())


def _integer(value):
    return type(value) is int and value >= 0


def _fields(row, fields, label):
    require(type(row) is dict and row.keys() == fields, f"invalid {label} fields")


def _fresh(seen, value):
    require(_name(value) and value not in seen, "missing or reused physical identity")
    seen.add(value)


def _check_task(task, seen):
    _fields(task, _TASK_FIELDS, "task")
    require(all(valid_id(task[k]) for k in _TASK_IDS), "missing task binding")
    require(all(_name(task[k]) for k in _TASK_NAMES), "missing task provenance")
    require(task["exposed"] is False, "prior exposure")
    require(task["primary"] in CATEGORIES, "unsupported primary challenge")
    require(len({task[k] for k in ("starter", "reference", "blind")}) == 3, "duplicate control")
    require(task["reviewer"] != task["builder"], "dependent reviewer")
    # Builder session IDs share the trial freshness check.
    _fresh(seen, task["builder"])
    controls = task["controls"]
    require(
        # A-only, B-only and a shortcut are additional distinct controls.
        type(controls) is dict
        and len(controls) >= 6
        and {"starter", "reference", "blind"} <= controls.keys(),
        "missing controls",
    )
    for purpose, pair in controls.items():
        require(_name(purpose) and type(pair) is list and len(pair) == 2, "missing control pair")
        for nonce in pair:
            _fresh(seen, nonce)

    checks, preserved, skips = task["checks"], task["preserved"], task["skips"]
    require(type(checks) is dict and all(map(_name, checks)), "missing checks")
    require(
        type(preserved) is list
        and all(map(_name, preserved))
        and len(set(preserved)) == len(preserved)
        and set(preserved) <= checks.keys(),
        "invalid preservation inventory",
    )
    require(
        type(skips) is dict
        and all(_name(k) and _name(v) for k, v in skips.items())
        and not skips.keys() & checks.keys(),
        "invalid skip policy",
    )
    for spec in checks.values():
        _fields(spec, {"clause", "lines", "missing_api"}, "observation")
        lines = spec["lines"]
        require(
            _name(spec["clause"])
            and type(lines) is list
            and lines
            and all(type(x) is int and x > 0 for x in lines)
            and (spec["missing_api"] is None or _name(spec["missing_api"])),
            "invalid disclosure map",
        )
    clauses = {checks[k]["clause"] for k in checks.keys() - set(preserved)}
    require(len(clauses) >= 3, "insufficient requirements")


def _validate(roster, config):
    _fields(config, _CONFIG_IDS | {"profile", "mode"}, "configuration")
    require(all(valid_id(config[k]) for k in _CONFIG_IDS), "missing policy binding")
    require(config["mode"] in ("synthetic", "live"), "unknown mode")
    require(config["profile"] == POLICY, "changed solver profile")
    require(type(roster) is list and len(roster) == 10, "need ten tasks")
    seen, origins = set(), {}
    for task in roster:
        _check_task(task, seen)
        family = task["family"]
        require(origins.setdefault(task["repository"], family) == family, "split repository")
    for field in ("id", "lineage", "eligibility"):
        require(len({t[field] for t in roster}) == 10, f"duplicate {field}")
    families = Counter(t["family"] for t in roster)
    kinds = Counter(t["primary"] for t in roster)
    require(
        len(origins) >= 5 and len(families) >= 5 and max(families.values()) <= 2, "family quota"
    )
    require(len(kinds) >= 4 and max(kinds.values()) <= 3, "challenge quota")
    return seen


_SLOT_CONFIG = {"edition", "policy", "clock", "grader"}
_SLOT_TREES = {"view", "prompt", "suite", "runtime", "image", "starter", "reference", "blind"}
_SLOT_IDS = _SLOT_CONFIG | _SLOT_TREES | {"id", "freeze", "profile", "task"}
_SLOT_FIELDS = _SLOT_IDS | {"mode", "round", "ordinal", "limit_ns", "checks", "skips"}


def schedule(roster, config):
    """Freeze the ordered private roster and all 30 assignments. Raises Reject on drift."""
    _validate(roster, config)
    order = []
    by_id = {t["id"]: t for t in roster}
    for n in (1, 2, 3):
        for task in sorted(by_id, key=lambda k, n=n: (seed("draw", [n, k]), k)):
            order.append(dict(task=task, round=n, ordinal=len(order) + 1))
    manifest = dict(roster=roster, config=config, limit_ns=LIMIT_NS, order=order)
    frozen = identity("freeze", manifest)
    assignments = []
    for position in order:
        task = by_id[position["task"]]
        slot = dict(
            **position,
            freeze=frozen,
            limit_ns=LIMIT_NS,
            profile=identity("profile", config["profile"]),
            **{k: config[k] for k in _SLOT_CONFIG | {"mode"}},
            **{k: task[k] for k in _SLOT_TREES | {"checks", "skips"}},
        )
        assignments.append(slot | dict(id=identity("assignment", slot)))
    # A caller mutating one request must never mutate the roster or another draw.
    return decode(encode(dict(id=frozen, roster=roster, config=config, assignments=assignments)))


_RUNTIME = {"worker", "dependencies", "roots", "suite_exclusions", "timeout"}
_PROCESS = {"session", "request", "process", "workspace"}
_DRAW = _PROCESS | {
    "slot",
    "clock",
    "start_ns",
    "seal_ns",
    "stop_ns",
    "terminal",
    "submission",
    "transcript",
    "isolated",
    "integrity",
    "cost_micros",
    "tokens",
}


def runtime_id(guest):
    """Bind the runtime from an authenticated baseline guest inventory."""
    require(type(guest) is dict and _RUNTIME <= guest.keys(), "missing guest runtime")
    return identity("runtime", {k: guest[k] for k in _RUNTIME})


def _timing(draw):
    start, seal, stop = (draw.get(k) for k in ("start_ns", "seal_ns", "stop_ns"))
    if all(map(_integer, (start, seal, stop))) and start < seal <= stop:
        return seal - start
    return None


def _draw_problem(draw, seen):
    require(type(draw) is dict and draw.keys() <= _DRAW, "unknown draw fields")
    slot = draw.get("slot")
    _fields(slot, _SLOT_FIELDS, "assignment")
    require(
        all(valid_id(slot[k]) for k in _SLOT_IDS)
        and slot["mode"] in ("live", "synthetic")
        and type(slot["ordinal"]) is int
        and 1 <= slot["ordinal"] <= 30
        and type(slot["round"]) is int
        and slot["round"] == 1 + (slot["ordinal"] - 1) // 10,
        "invalid assignment",
    )
    payload = {k: v for k, v in slot.items() if k != "id"}
    require(
        slot.get("id") == identity("assignment", payload)
        and slot.get("profile") == identity("profile", POLICY)
        and slot.get("limit_ns") == LIMIT_NS,
        "changed assignment",
    )
    for key in sorted(_PROCESS):
        if draw.get(key) is not None:
            _fresh(seen, draw[key])
    for flag in ("isolated", "integrity"):
        require(draw.get(flag) is None or draw[flag] is True, "isolation or integrity violation")
    require(draw.get("clock") in (None, slot["clock"]), "clock mismatch")
    terminal = draw.get("terminal")
    if terminal not in ("submitted", "deadline"):
        return terminal if _name(terminal) else "missing terminal"
    if draw.keys() != _DRAW or any(draw[k] is None for k in _DRAW):
        return "missing draw evidence"
    if not all(valid_id(draw[k]) for k in _PROCESS | {"submission", "transcript"}):
        return "missing process or snapshot"
    if not all(_integer(draw[k]) for k in ("tokens", "cost_micros")):
        return "missing cost"
    duration = _timing(draw)
    if not duration or duration > LIMIT_NS or (duration == LIMIT_NS) != (terminal == "deadline"):
        return "unknown or late seal"
    return None


def _request(draw, purpose, number):
    slot = draw["slot"]
    key = dict(
        phase="pilot",
        purpose=purpose,
        draw=slot["id"],
        rule=slot["policy"],
        submission=draw.get("submission"),
        tree=draw.get("submission") if purpose == "submission" else slot[purpose],
        **{
            k: slot[k]
            for k in ("edition", "mode", "task", "view", "suite", "runtime", "image", "grader")
        },
    )
    return key | dict(grade_key=identity("grade", key), round=number)


def grade_requests(draw):
    """Two fresh physical runs of one logical grade on the sealed production tree."""
    require(_draw_problem(draw, set()) is None, "ungradable draw")
    return [_request(draw, "submission", n) for n in (1, 2)]


def reproduction_requests(draw):
    """Recheck the same suite on both correct trees, privately bound to this draw."""
    require(_draw_problem(draw, set()) is None, "ungradable draw")
    return [_request(draw, purpose, 1) for purpose in ("reference", "blind")]


def receipt(request, guest):
    """Snapshot the raw result of guest.run(..., grade_key=..., round_number=...)."""
    return decode(encode(dict(request=request, guest=guest)))


def _finished(guest):
    if _integer(guest.get("started_ns")) and _integer(guest.get("elapsed_ns")):
        return guest["started_ns"] + guest["elapsed_ns"]
    return 0


def _physical(row, expected, draw, seen, prior):
    guest = row["guest"]
    require(type(guest) is dict, "invalid physical record")
    for field in ("execution_id", "workspace", "receipt"):
        if guest.get(field) is not None:
            _fresh(seen, guest[field])
    for field in ("suite", "tree", "image", "grade_key", "round"):
        if field in guest:
            require(encode(guest[field]) == encode(expected[field]), "wrong physical binding")
    if _RUNTIME <= guest.keys():
        require(runtime_id(guest) == expected["runtime"], "wrong runtime")
    if "receipt" in guest:
        raw = {k: v for k, v in guest.items() if k != "receipt"}
        require(guest["receipt"] == identity("receipt", raw), "corrupt receipt")
    if "execution_id" in guest and "workspace" in guest:
        workspace = identity("workspace", {"execution": guest["execution_id"]})
        require(guest["workspace"] == workspace, "changed guest workspace")
    if "log_digest" in guest and type(guest.get("log")) is str:
        require(guest["log_digest"] == digest(guest["log"].encode()), "corrupt log")
    if _integer(guest.get("started_ns")) and _integer(draw.get("stop_ns")):
        require(guest["started_ns"] >= draw["stop_ns"], "solver active during grading")
    if expected["purpose"] != "submission" and _integer(guest.get("started_ns")):
        for prev in prior:
            if prev["request"]["purpose"] == "submission":
                require(guest["started_ns"] >= _finished(prev["guest"]), "premature reproduction")
    # The guest's pure inventory verifier checks all statuses, skip reasons,
    # collection, phase errors, complete partitions, metadata and receipt bytes.
    try:
        observed = inventory(guest)
    except ValueError:
        return None
    slot = draw["slot"]
    checks, skips = slot["checks"], slot["skips"]
    if (
        observed["tests"] != sorted(checks.keys() | skips.keys())
        or observed["skip_reasons"] != skips
    ):
        return None
    for name, failure in observed["failures"].items():
        if failure["line"] not in checks[name]["lines"] or not _name(failure["detail"]):
            return None
        if (
            name in observed["missing_api"]
            and observed["missing_api"][name] != checks[name]["missing_api"]
        ):
            return None
    return observed


def _read_grades(draw, rows, seen):
    require(type(rows) is list and len(rows) <= 4, "extra or malformed grades")
    if rows and not valid_id(draw.get("submission")):
        # The draw stays U without a snapshot. Still reject cross-task substitutions
        # and receipt reuse, even if the only tree claim comes from the grader.
        _fields(rows[0], {"request", "guest"}, "receipt")
        require(type(rows[0]["request"]) is dict, "invalid grade request")
        draw = draw | dict(submission=rows[0]["request"].get("submission"))
    requests = [
        _request(draw, "submission", 1),
        _request(draw, "submission", 2),
        _request(draw, "reference", 1),
        _request(draw, "blind", 1),
    ]
    positions = {encode(req): i for i, req in enumerate(requests)}
    results = [None] * 4
    last = -1
    for i, row in enumerate(rows):
        _fields(row, {"request", "guest"}, "receipt")
        # Missing rounds may leave a gap, never a reordering or extra execution.
        position = positions.get(encode(row["request"]), -1)
        require(position > last, "stale, out-of-order or repeated grade")
        last = position
        results[position] = _physical(row, requests[position], draw, seen, rows[:i])
    return results


def grade(draw, receipts, *, _seen=None):
    """Classify one draw. Reject integrity violations, keep technical faults as U."""
    seen = set() if _seen is None else _seen
    reason = _draw_problem(draw, seen)
    slot = draw["slot"]
    record = dict(
        task=slot["task"],
        ordinal=slot["ordinal"],
        round=slot["round"],
        active_ns=_timing(draw),
        **{k: draw.get(k) for k in ("start_ns", "seal_ns", "stop_ns", "cost_micros", "tokens")},
        terminal=draw.get("terminal"),
        code="U",
        reason=reason,
        failed=[],
        clauses=[],
    )
    # Even interrupted attempts can contain reused physical evidence.
    first, second, reference, blind = _read_grades(draw, receipts, seen)
    if reason:
        return record
    if not first or not second:
        return record | dict(reason="missing or invalid grade")
    if first != second:
        return record | dict(reason="disagreement")
    if first["failed"] or len(receipts) > 2:
        if not reference or not blind or reference["failed"] or blind["failed"]:
            return record | dict(reason="unverified controls")
    if not first["failed"]:
        return record | dict(code="S", reason=None)
    return record | dict(
        code="F",
        reason="disclosed violation",
        failed=first["failed"],
        clauses=[slot["checks"][k]["clause"] for k in first["failed"]],
    )


_INFRASTRUCTURE = (Hold, OSError, SubprocessError, InfrastructureError)


def attempt(slot, solve, execute):
    """Build one raw event with fresh or replay-only callbacks. Never retry.

    The trusted solve(slot) adapter receives the private assignment, projects
    only the public view and returns the draw fields except slot. execute(request)
    returns the raw guest.run result for its grade_key and round. Infrastructure
    exceptions or absent results preserve all available evidence for U accounting.
    """
    slot = deepcopy(slot)
    _draw_problem(dict(slot=slot, terminal="unstarted"), set())
    try:
        binding = solve(deepcopy(slot))
    except _INFRASTRUCTURE:
        binding = None
    if binding is None:
        binding = dict(terminal="uncertain")
    require(type(binding) is dict and "slot" not in binding, "invalid solver binding")
    draw = dict(slot=slot, **deepcopy(binding))
    rows = []
    event = dict(draw=draw, receipts=rows)
    seen = set()
    if _draw_problem(draw, seen):
        return event

    def requests():
        yield from grade_requests(draw)
        if any(row["guest"].get("failed") for row in rows):
            yield from reproduction_requests(draw)

    for request in requests():
        try:
            guest = execute(deepcopy(request))
        except _INFRASTRUCTURE:
            return event
        if guest is None:
            return event
        row = receipt(request, guest)
        _physical(row, request, draw, seen, rows)
        rows.append(row)
    return event


def public_review(task, reviewer, report):
    """Bind the independent public-only review before disclosing any trial evidence."""
    require(_name(reviewer) and valid_id(report), "missing public review")
    require(reviewer not in (task["builder"], task["reviewer"]), "dependent reviewer")
    return dict(view=task["view"], prompt=task["prompt"], reviewer=reviewer, report=report)


def audit_evidence(task, events, public):
    """Bind the second phase to the exact first review, blind control and three draws."""
    return identity(
        "audit",
        dict(
            task=task["id"],
            public=public,
            eligibility=task["eligibility"],
            blind=task["blind"],
            controls=task["controls"],
            events=[identity("event", event) for event in events],
        ),
    )


def _review(review, task, events, seen, role):
    if review is None:
        return "pending"
    fields = {"task", "reviewer", "role", "public", "evidence", "verdict", "reason", "signature"}
    require(review.keys() <= fields, "unknown audit fields")
    if review.keys() != fields or not valid_id(review["signature"]) or not _name(review["reason"]):
        return "pending"
    _fresh(seen, review["signature"])
    require(review["role"] == role, "wrong audit role")
    public = review["public"]
    if type(public) is not dict or not valid_id(public.get("report")):
        return "pending"
    require(
        public == public_review(task, review["reviewer"], public["report"])
        and review["evidence"] == audit_evidence(task, events, public),
        "wrong audit evidence",
    )
    verdict = review["verdict"]
    require(verdict in ("accept", "defect", "pending"), "unknown verdict")
    return verdict


def _task_result(task, rows, audit):
    wins = [row["active_ns"] for row in rows if row["code"] == "S"]
    failures = sum(row["code"] == "F" for row in rows)
    difficult = (
        (failures == 3 and audit == "accept")
        or (failures == 2 and len(wins) == 1)
        or (failures == 1 and len(wins) == 2 and min(wins) >= 480 * NS)
    )
    return dict(
        **{k: task[k] for k in ("id", "family", "repository", "primary", "lineage")},
        S=len(wins),
        F=failures,
        U=3 - len(wins) - failures,
        audit=audit,
        qualifies=difficult,
        draws=rows,
    )


def _index_events(events, slots):
    require(type(events) is list and len(events) <= 30, "invalid event count")
    index = {}
    previous = 0
    for event in events:
        _fields(event, {"draw", "receipts"}, "event")
        require(type(event["draw"]) is dict, "malformed draw")
        slot = event["draw"]["slot"]
        i = slot["ordinal"]
        require(
            type(i) is int and previous < i <= 30 and encode(slot) == encode(slots[i - 1]),
            "out-of-order, duplicate or changed assignment",
        )
        index[i] = event
        previous = i
    return index


def _measure(slots, index, seen, invalid):
    rows = []
    ready = tokens = cost = grade_ns = 0
    first_start = None
    for slot in slots:
        number = slot["ordinal"]
        event = index.get(number, dict(draw=dict(slot=slot, terminal="unstarted"), receipts=[]))
        draw = event["draw"]
        if _integer(draw.get("start_ns")):
            if first_start is None:
                first_start = draw["start_ns"]
            if draw["start_ns"] < ready:
                invalid.append(f"overlap at slot {number}")
        if _integer(draw.get("stop_ns")):
            ready = max(ready, draw["stop_ns"])
        if _integer(draw.get("tokens")):
            tokens += draw["tokens"]
        if _integer(draw.get("cost_micros")):
            cost += draw["cost_micros"]
        try:
            record = grade(**event, _seen=seen)
        except Reject as error:
            invalid.append(f"slot {number}: {error}")
            record = dict(
                task=slot["task"],
                ordinal=number,
                round=slot["round"],
                code="U",
                terminal=draw.get("terminal"),
                reason="integrity",
                active_ns=_timing(draw),
                failed=[],
                clauses=[],
            )
        else:
            for row in event["receipts"]:
                guest = row["guest"]
                ready = max(ready, _finished(guest))
                if _integer(guest.get("elapsed_ns")):
                    grade_ns += guest["elapsed_ns"]
        rows.append(record)
    elapsed = ready - first_start if first_start is not None and first_start <= ready else None
    return rows, dict(tokens=tokens, cost_micros=cost, grade_ns=grade_ns, elapsed_ns=elapsed)


def _tasks(roster, index, rows, audits, seen, incomplete):
    require(type(audits) is list and len(audits) <= 10, "invalid audits")
    reviews = {review["task"]: review for review in audits}
    require(len(reviews) == len(audits), "repeated audit")
    tasks = []
    for task in roster:
        records = [row for row in rows if row["task"] == task["id"]]
        audit = None
        zero = all(row["code"] == "F" for row in records)
        if zero or task["id"] in reviews:
            events = [index[row["ordinal"]] for row in records if row["ordinal"] in index]
            role = "zero-solve" if zero else "fairness"
            audit = _review(reviews.pop(task["id"], None), task, events, seen, role)
            if audit == "pending":
                incomplete.append(f"pending audit for {task['id']}")
            elif audit == "defect":
                for row in records:
                    row.update(code="U", reason="fairness defect")
        tasks.append(_task_result(task, records, audit))
    require(not reviews, "audit for wrong task")
    return tasks


def _evaluate(raw, *, replayed):
    frozen, events = raw["freeze"], raw["draws"]
    roster, config = frozen["roster"], frozen["config"]
    require(encode(schedule(roster, config)) == encode(frozen), "changed freeze")
    seen = _validate(roster, config)
    invalid, incomplete, misses = [], [], []
    index = _index_events(events, frozen["assignments"])
    rows, usage = _measure(frozen["assignments"], index, seen, invalid)
    tasks = _tasks(roster, index, rows, raw["audits"], seen, incomplete)
    for row in rows:
        if row["code"] == "U":
            incomplete.append(f"slot {row['ordinal']}: {row['reason']}")
    if not replayed:
        incomplete.append("replay pending")
    qualifying = sum(task["qualifies"] for task in tasks)
    times = sorted(row["active_ns"] for row in rows if row["code"] == "S")
    s = len(times)
    u = sum(row["code"] == "U" for row in rows)
    median2 = times[(s - 1) // 2] + times[s // 2] if times else None
    if qualifying < 10:
        misses.append("individual difficulty")
    if not 6 <= s <= 12:
        misses.append("solve count")
    if median2 is None or not 960 * NS <= median2 <= 1800 * NS:
        misses.append("median successful duration")
    gates = {
        "SC-901": replayed,
        "SC-902": True,
        "SC-903": replayed and all(t["audit"] in (None, "accept") for t in tasks),
        "SC-904": qualifying == 10,
        "SC-905": u == 0
        and 6 <= s <= 12
        and median2 is not None
        and 960 * NS <= median2 <= 1800 * NS,
        "SC-906": replayed and not invalid and not incomplete,
    }
    status = "INVALID" if invalid else "INCOMPLETE" if incomplete else "MISS" if misses else "PASS"
    reasons = invalid + incomplete + misses
    return dict(
        status=status,
        first_failure=reasons[0] if reasons else None,
        reasons=reasons,
        mode=config["mode"],
        freeze=frozen["id"],
        exclusions=config["exclusions"],
        root=_root(raw),
        replayed=replayed,
        gates=gates,
        draws=rows,
        tasks=tasks,
        N=30,
        S=s,
        F=30 - s - u,
        U=u,
        qualifying=qualifying,
        lower=[s, 30],
        upper=[s + u, 30],
        median_twice_ns=median2,
        success_ns=times,
        **usage,
        limit_ns=LIMIT_NS,
        active_ns=sum(row["active_ns"] or 0 for row in rows),
    )


def _root(raw):
    # Commit each event separately to bound temporary encoded bytes to one event.
    return identity(
        "ledger",
        dict(
            freeze=raw["freeze"],
            audits=raw["audits"],
            events=[identity("event", event) for event in raw["draws"]],
        ),
    )


def _blocked(reason, status="INVALID"):
    return dict(
        status=status,
        reasons=[reason],
        first_failure=reason,
        N=30,
        S=0,
        F=0,
        U=30,
        lower=[0, 30],
        upper=[30, 30],
        tasks=[],
        draws=[],
        qualifying=0,
        median_twice_ns=None,
        replayed=False,
        gates={f"SC-90{i}": False for i in range(1, 7)},
    )


_RAW = {"freeze", "draws", "audits"}


def decide(ledger):
    """Recompute a provisional report from raw events. No PASS before independent replay."""
    try:
        _fields(ledger, _RAW, "ledger")
        if ledger["freeze"] is None and ledger["draws"] == [] and ledger["audits"] == []:
            return _blocked("insufficient supply", "INCOMPLETE")
        return _evaluate(ledger, replayed=False)
    except Reject as error:
        return _blocked(str(error))
    except (ValueError, KeyError, TypeError, IndexError):
        return _blocked("malformed evidence")


def seal(ledger):
    """Return a snapshot for the adapter to commit atomically in private storage."""
    _fields(ledger, _RAW, "ledger")
    raw = deepcopy(ledger)
    return raw | dict(root=_root(raw), decision=decide(raw))


def replay(ledger, *, rebuild, mode):
    """Independently recover a sealed decision without solver or grader calls.

    rebuild() returns (roster, config) by replaying authenticated generation, control,
    disclosure, exposure and selection artifacts. Raise Hold for unavailable bytes,
    Reject on mismatches. The caller checks the seal against the private authority.
    """
    try:
        require(
            type(ledger) is dict
            and _RAW <= ledger.keys()
            and ledger.keys() <= _RAW | {"root", "decision"},
            "expected raw trial ledger",
        )
        raw = {k: ledger[k] for k in _RAW}
        provisional = decide(raw)
        if provisional["status"] == "INVALID":
            return provisional
        if "root" in ledger:
            require(ledger["root"] == _root(raw), "changed evidence root")
        if "decision" in ledger:
            require(encode(ledger["decision"]) == encode(provisional), "changed decision")
        if raw["freeze"] is None:
            return provisional
        require(mode == raw["freeze"]["config"]["mode"], "wrong replay mode")
        if "root" not in ledger or "decision" not in ledger or rebuild is None:
            return provisional
        try:
            regenerated = schedule(*rebuild())
        except (Hold, OSError):
            return provisional
        require(encode(regenerated) == encode(raw["freeze"]), "upstream replay mismatch")
        final = _evaluate(raw | dict(freeze=regenerated), replayed=True)
        require(final["root"] == provisional["root"], "evidence changed during replay")
        return final
    except Reject as error:
        return _blocked(str(error))
    except (ValueError, KeyError, TypeError, IndexError):
        return _blocked("malformed replay evidence")
