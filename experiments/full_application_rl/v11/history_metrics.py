"""Post hoc summaries. Original rewards remain immutable, including clock zeroes."""

import json
import random
from collections import Counter, defaultdict
from statistics import mean, median

from .. import core, replay, sandbox, validation
from ..core import digest, raw
from ..replay import require
from ..store import Ledger
from ..v9 import metrics as paired
from .history import ROOT, archive, identity, task_for


def public_match(status, output, expected):
    if status != "executed":
        return None
    marker = "\nExample output (other valid answers may exist):\n"
    value, sep, example = output.removeprefix("Public output:\n").rpartition(marker)
    if not sep or example != "\n".join(map(raw, expected)) or len(value) >= 2000:
        return None  # Potential truncation.
    return bool(sandbox.score(expected, value))


def evidence(version):
    root = core.ROOT / version
    matches = {}

    def observe(task, record):
        key = version + "/" + record["id"]
        require(key not in matches, "duplicate policy attempt")
        results = {}
        for i, event in enumerate(record["log"], 1):
            if replay.normalize(event["action"]).lower() == "test":
                results[i] = public_match(
                    event["status"], event["output"], task_for(task)["expected"][:1]
                )
        matches[key] = results
        return record["tokens"]

    with archive(root) as src:
        lock = src.get("eval-lock")
        # Keep one batch of large token arrays live at a time.
        seconds = generation = tools = 0.0
        peak = tokens = discarded = 0
        for cfg in lock["jobs"]:
            batch = src.get(cfg["job"])
            seconds += batch["seconds"]
            peak = max(peak, batch["peak"])
            for tick in batch["stats"]:
                generation += tick["generation"]
                tools += tick["tools"]
            tokens += sum(observe(row["task"], row["trial"]) for row in batch["rows"])
            discarded += sum(d["generated"] for pack in batch["late"] for d in pack["decisions"])
        groups = {}
        if version == "v9":
            for key, group in src.group("group-"):
                groups[key] = dict(
                    seconds=group["metrics"]["elapsed"],
                    peak_bytes=group["metrics"]["peak"],
                    recorded_tokens=sum(observe(group["task"], r) for r in group["group"]),
                )
        info = json.loads((root / "analysis.json").read_bytes())
        costs = dict(
            source=info["ledger"],
            elapsed_seconds=info["elapsed"],
            fit_seconds=sum(t["seconds"] for t in info["training"]),
            supervised_tokens=sum(t["tokens"] for t in info["training"]),
            evaluation_batches=len(lock["jobs"]),
            active_eval_seconds=seconds,
            generation_seconds=generation,
            tools_seconds=tools,
            eval_peak_allocated_bytes=peak,
            eval_tokens=tokens,
            discarded_eval_tokens=discarded,
            active_sample_seconds=sum(g["seconds"] for g in groups.values()),
            recorded_sample_tokens=sum(g["recorded_tokens"] for g in groups.values()),
            discarded_sample_tokens=None if groups else 0,
            paid_inference_usd=0,
        )
        if groups:
            costs["sample_batches"] = groups
            costs["gate"] = {k: v for k, v in src.group("decision-")}
    return matches, costs


def classify(event):
    if not event["complete"]:
        return "incomplete"
    if event["status"] != "invalid":
        return "accepted"
    if event["feedback"] == "no change":
        return "no_change"
    if event["feedback"] in ("unknown file", "invalid line number"):
        return "bad_target"
    return "malformed"


def changes(before, after):
    if before["cases"] is None or after["cases"] is None:
        return None
    return validation.changes(before["cases"], after["cases"])


def executable(grade):
    return None if grade["reward"] is None else grade["reason"] in ("pass", "mismatch")


def diagnose(row, grades, tests):
    """One row per original trial. Public observations and counterfactual scores stay apart."""
    original, initial, final = [grades[row[k]] for k in ("starter", "initial", "final")]
    seen = set()
    steps = []
    first_full = first_improvement = first_public = first_restored = None
    first_failure = 0 if row["panel"] == "challenge" else None
    previous = initial
    for event in row["log"]:
        pos, status = event["step"], event["status"]
        grade = grades[event["state"]]
        category = classify(event)
        key = (event["after"], replay.normalize(event["command"]), status, event["observed"])
        failed = status in {"candidate_exit", "deadline", "invalid"}
        repeated = failed and bool(key[1]) and key in seen
        if failed:
            seen.add(key)
        if pos in tests and status == "candidate_exit" and first_failure is None:
            first_failure = pos
        if pos in tests and status == "executed":
            first_public = first_public or pos
            if first_failure is not None:
                first_restored = first_restored or pos
        diff = changes(original, grade)
        if status == "edited":
            if grade["reward"] == 1:
                first_full = first_full or pos
            if diff and diff["repairs"] > diff["regressions"]:
                first_improvement = first_improvement or pos
        details = {
            "class": category,
            "repeat_error": repeated,
            "public_test": pos in tests,
            "public_match": tests.get(pos),
            "executable": executable(grade),
            "reason": grade["reason"],
            "syntax_errors": grade["syntax_errors"],
            "full": grade["reward"],
            "passed": sum(grade["cases"]) if grade["cases"] is not None else None,
            "vs_starter": diff,
            "vs_previous": changes(previous, grade),
        }
        steps.append(dict(event, **details))
        previous = grade
    invalid_next = [b for a, b in zip(steps, steps[1:], strict=False) if a["status"] == "invalid"]
    diagnosis = dict(
        reward=row["official"]["reward"],
        diagnostic=final["reward"],
        final_reason=final["reason"],
        final_executable=executable(final),
        final_syntax_errors=final["syntax_errors"],
        final_cases=final["cases"],
        final_delta=changes(original, final),
        vs_supplied=changes(initial, final),
        first_full=first_full,
        first_improvement=first_improvement,
        first_public=first_public,
        first_failure=first_failure,
        first_restored=first_restored,
        exposed=first_failure is not None,
        restored=first_restored is not None,
        changed_submission=bool(row["submitted"] and row["changed"]),
        noops=sum(e["class"] == "no_change" for e in steps),
        repeat_error=sum(e["repeat_error"] for e in steps),
        after_invalid=len(invalid_next),
        next_valid=sum(e["status"] in paired.OK for e in invalid_next),
        valid_first=bool(steps and steps[0]["status"] in paired.OK),
        edited_files=sorted(
            {replay.normalize(e["command"]).split()[1] for e in steps if e["status"] == "edited"}
        ),
        public_match=any(t is True for t in tests.values()),
        discrepancy=row["submitted"]
        and any(
            final.get(k) != row["official"].get(k) for k in ("reward", "reason", "exit", "cases")
        ),
    )
    # The staged field counts recorded late tokens. The training sampler discarded
    # late decisions without emitting any receipt, so their actual count is unknown.
    if row["panel"] == "sample" and row["terminal"] == "agent_deadline":
        diagnosis["late_tokens"] = None
    return {**row, "log": steps, **diagnosis}


def bounds(values):
    n = len(values)
    lower = values.count(1)
    return [lower / n, (lower + values.count(None)) / n]


def contrast(groups, field):
    """Paired differences. Resample tasks within family, keeping all paired seeds together."""
    deltas = [paired.diff(left, right, field) for left, right in groups]
    tasks = defaultdict(list)
    for left, right in groups:
        by_task = {(r["family"], r["task"]): r[field] for r in right}
        for r in left:
            key = (r["family"], r["task"])
            a, b = r[field], by_task[key]
            tasks[key].append(None if a is None or b is None else int(a) - int(b))
    require(all(len(v) == len(groups) for v in tasks.values()), "unpaired seeds")
    values = [d["delta"] for d in deltas]
    out = dict(
        tasks=len(tasks),
        seed_deltas=values,
        delta=mean(values) if None not in values else None,
        bounds=[mean(d["bounds"][j] for d in deltas) for j in (0, 1)],
        seed_pairs=deltas,
        interval=None,
    )
    if any(None in diffs for diffs in tasks.values()):
        return dict(out, reason="missing pairs")
    strata = defaultdict(list)
    for (fam, _), diffs in sorted(tasks.items()):
        strata[fam].append(mean(diffs))
    if all(len(set(v)) == 1 for v in strata.values()):
        return dict(out, reason="no observed within-family variation")
    rng = random.Random(11031)
    draws = sorted(
        sum(sum(rng.choices(v, k=len(v))) / len(v) for v in strata.values()) / len(strata)
        for _ in range(5000)
    )
    return dict(out, interval=[draws[124], draws[4874]], draws=len(draws), seed=11031)


def gate(rows, decisions=None):
    by_group = defaultdict(list)
    for r in rows:
        require(r["panel"] == "sample" and r["split"] == "train", "nontraining sample")
        by_group[r["job"]].append(r)
    groups = {}
    mixed = Counter()
    for key, draws in by_group.items():
        require(len(draws) == len({r["id"] for r in draws}) == 4, "incomplete group")
        require(len({(r["task"], r["policy"]) for r in draws}) == 1, "unmatched group")
        complete = all(r["terminal"] != "agent_deadline" and r["reward"] is not None for r in draws)
        signal = complete and {r["reward"] for r in draws} == {0, 1}
        policy = draws[0]["policy"]
        mixed[policy] += signal
        groups[key] = dict(
            policy=policy,
            task=draws[0]["task"],
            complete=complete,
            mixed=signal,
            ids=[r["id"] for r in draws],
        )
    for name, group in groups.items():
        eligible = group["mixed"] and mixed[group["policy"]] >= 2
        consumed = False
        if decisions is not None:
            _, seed, ordinal = name.split("-")
            result = decisions["decision-" + seed]
            require(
                (int(ordinal) in result["mixed"]) == group["mixed"]
                and (int(ordinal) in result["eligible"]) == eligible,
                "gate mismatch",
            )
            consumed = eligible and "relative" in result
        group.update(eligible_for_update=eligible, consumed=consumed)
    return dict(
        groups=groups,
        **{
            key: sum(g[key] for g in groups.values())
            for key in ("complete", "mixed", "eligible_for_update", "consumed")
        },
    )


def load(ledger):
    grades = {}
    for key, info, name, files in ledger.db.execute("SELECT id,identity,task,files FROM states"):
        require(
            digest(json.loads(info)) == key == digest(identity(task_for(name), json.loads(files))),
            "state identity",
        )
        grade = ledger.get("grade-" + key)
        require(grade is not None, "missing deterministic grade")
        grades[key] = grade
    return grades


def summarize_terminals(rows):
    rewards = [r["reward"] for r in rows]
    terminal = Counter(r["terminal"] for r in rows)
    clock_unknown = [None if r["terminal"] == "agent_deadline" else r["reward"] for r in rows]
    return dict(
        complete=sum(x is not None for x in clock_unknown),
        submitted=sum(r["submitted"] for r in rows),
        budget=terminal["turn_limit"] + terminal["token_limit"],
        clock=terminal["agent_deadline"],
        terminal=terminal,
        grader_failed=sum(r["submitted"] and r["reward"] is None for r in rows),
        validly_graded=sum(r["submitted"] and r["reward"] is not None for r in rows),
        scored=len(rows) - rewards.count(None),
        passed=rewards.count(1),
        bounds=bounds(rewards),
        clock_unknown_bounds=bounds(clock_unknown),
        diagnostic_missing=sum(r["diagnostic"] is None for r in rows),
    )


def summary(rows):
    def count(field):
        return sum(bool(r[field]) for r in rows)

    def total(field):
        return sum(r[field] for r in rows)

    def cases(key):
        changes = Counter()
        for r in rows:
            changes.update(r[key] or {})
        return dict(aligned=sum(r[key] is not None for r in rows), **changes)

    steps = [e for r in rows for e in r["log"]]
    return dict(
        **summarize_terminals(rows),
        claimed=len(rows),
        begun=count("log"),
        sealed=len(rows),
        changed_submission=count("changed_submission"),
        eligible=total("eligible") if rows[0]["panel"] == "sample" else None,
        consumed=total("consumed") if rows[0]["panel"] == "sample" else None,
        official_reasons=Counter(r["official"]["reason"] for r in rows),
        disagreements=[r["id"] for r in rows if r["discrepancy"]],
        diagnostic_reasons=Counter(r["final_reason"] for r in rows),
        diagnostic_pass=count("diagnostic"),
        diagnostic_bounds=bounds([r["diagnostic"] for r in rows]),
        executable=count("final_executable"),
        syntax_error=count("final_syntax_errors"),
        unsubmitted_pass=sum(not r["submitted"] and r["diagnostic"] == 1 for r in rows),
        ever_full=count("first_full"),
        ever_improved=count("first_improvement"),
        improvement_turns=Counter(r["first_improvement"] for r in rows if r["first_improvement"]),
        improved=sum(
            bool(r["final_delta"] and r["final_delta"]["repairs"] > r["final_delta"]["regressions"])
            for r in rows
        ),
        regressed=sum(bool(r["final_delta"] and r["final_delta"]["regressions"]) for r in rows),
        cases=cases("final_delta"),
        supplied_cases=cases("vs_supplied"),
        tokens=total("tokens"),
        actions=len(steps),
        commands=Counter(e["status"] for e in steps),
        command_classes=Counter(e["class"] for e in steps),
        first_valid=count("valid_first"),
        changed=count("changed"),
        edited=count("edited_files"),
        noops=total("noops"),
        noop_episodes=count("noops"),
        repeated_errors=total("repeat_error"),
        repeated_episodes=count("repeat_error"),
        after_invalid=total("after_invalid"),
        next_valid=total("next_valid"),
        exposed=count("exposed"),
        restored=count("restored"),
        public_tests=sum(e["public_test"] for e in steps),
        public_executions=sum(e["public_test"] and e["status"] == "executed" for e in steps),
        public_match=sum(e["public_match"] is True for e in steps),
        public_match_episodes=count("public_match"),
        ever_public_execution=count("first_public"),
    )


def developmental(rows, field):
    def cell(policy, turns, grammar):
        return [
            r
            for r in rows
            if r["panel"] == "dev"
            and r["policy"] == policy
            and r["turns"] == turns
            and r["grammar"] == grammar
        ]

    effects = {}
    for arm, policies in (("sft", ["sft-17", "sft-29", "sft-43"]), ("base", ["base"])):
        for turns in (12, 24):
            effects[f"{arm}_mask_at_{turns}"] = contrast(
                [(cell(p, turns, True), cell(p, turns, False)) for p in policies], field
            )
        for mode, mask in (("masked", True), ("free", False)):
            effects[f"{arm}_horizon_{mode}"] = contrast(
                [(cell(p, 24, mask), cell(p, 12, mask)) for p in policies], field
            )
    return effects


def comparisons(rows):
    def subset(**spec):
        return [r for r in rows if all(r[k] == v for k, v in spec.items())]

    seeds = (17, 29, 43)
    contrasts = {
        "test_sft_minus_base": [
            (subset(panel="test", policy=f"sft-{seed}"), subset(panel="test", policy="base"))
            for seed in seeds
        ]
    }
    for panel in ("fresh", "challenge"):
        contrasts[panel + "_recovery_minus_clean"] = [
            (
                subset(panel=panel, policy=f"recovery-{seed}"),
                subset(panel=panel, policy=f"clean-{seed}"),
            )
            for seed in seeds
        ]
    fields = (
        "reward",
        "diagnostic",
        "final_executable",
        "changed_submission",
        "restored",
        "public_match",
        "valid_first",
    )
    for clock in (600, 1200):
        contrasts[f"clock_{clock}_minus_300"] = [
            (subset(panel="clock", seconds=clock), subset(panel="clock", seconds=300))
        ]
    estimates = {
        name: {field: contrast(groups, field) for field in fields}
        for name, groups in contrasts.items()
    }
    estimates["dev"] = {field: developmental(rows, field) for field in fields}
    return estimates


def summarize(rows, costs):
    def partition(keys):
        grouped = defaultdict(list)
        for row in rows:
            grouped[" ".join(str(row[k]) for k in keys)].append(row)
        return {k: summary(v) for k, v in grouped.items()}

    groups = gate([r for r in rows if r["panel"] == "sample"], costs["v9"]["gate"])
    for row in rows:
        group = groups["groups"].get(row["job"])
        row.update(
            arm=row["policy"].split("-")[0],
            seed=int(row["policy"].split("-")[1]) if "-" in row["policy"] else None,
            eligible=group["eligible_for_update"] if group else None,
            consumed=group["consumed"] if group else None,
        )
    cell = ("panel", "policy", "turns", "grammar", "seconds")
    return dict(
        costs=costs,
        gate=groups,
        by_panel=partition(["panel"]),
        by_arm=partition(["panel", "arm"]),
        by_submission=partition(["panel", "submitted"]),
        by_terminal=partition(["panel", "terminal"]),
        by_cell=partition(cell),
        by_family=partition((*cell, "family")),
        by_task=partition((*cell, "task", "job")),
        paired=comparisons(rows),
    )


def write(name, items):
    path = ROOT / name
    content = (
        "".join(raw(item) + "\n" for item in items)
        if name.endswith(".jsonl")
        else json.dumps(items, sort_keys=True, indent=2) + "\n"
    )
    temp = path.with_suffix(".partial")
    temp.write_bytes(content.encode())
    temp.replace(path)


def run():
    from .history import stage

    tests, costs = {}, {}
    with Ledger(ROOT) as ledger:
        db = ledger.db
        for version in ("v9", "v10"):
            # Verify every stored episode against the sealed source before projecting it.
            with db:
                stage(db, version)
            matches, costs[version] = evidence(version)
            tests.update(matches)
        grades = load(ledger)
        rows = [
            diagnose(json.loads(data), grades, tests[name])
            for name, data in db.execute("SELECT id,data FROM episodes ORDER BY id")
        ]
        require(len(rows) == len(tests) == 529, "episode coverage")
        controls = []
        for (data,) in db.execute("SELECT data FROM controls ORDER BY mask"):
            row = json.loads(data)
            controls.append(dict(**row, result=grades[row["state"]]))
        require(len(controls) == 8, "control coverage")
        elapsed = sorted(g["elapsed"] for g in grades.values())
        (wall,) = db.execute(
            "SELECT max(finished)-min(started) FROM runs WHERE name LIKE 'grade-%'"
        ).fetchone()
        costs["diagnostic"] = dict(
            states=len(grades),
            wall_seconds=wall,
            summed_seconds=sum(elapsed),
            median_seconds=median(elapsed),
            p95_seconds=elapsed[int(0.95 * len(elapsed))],
            workers=3,
            per_second=len(grades) / wall,
            reasons=Counter(g["reason"] for g in grades.values()),
            interrupted=db.execute(
                "SELECT count(*) FROM runs WHERE name LIKE 'interrupted-%'"
            ).fetchone()[0],
            paid_inference_usd=0,
        )
        data = summarize(rows, costs)
        data["diagnostic_seal"] = digest([rows, grades, controls])
        write(
            "grades.jsonl",
            (
                dict(id=key, identity=json.loads(identity), result=grades[key])
                for key, identity in db.execute("SELECT id,identity FROM states ORDER BY id")
            ),
        )
        write("masks.json", controls)
        write("episodes.jsonl", rows)
        write("analysis.json", data)
        print(data["diagnostic_seal"], costs["diagnostic"])


if __name__ == "__main__":
    run()
