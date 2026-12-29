"""Review, run, and replay one H14 candidate in matched study arms."""

import argparse
import json
import shutil
import sys
from fractions import Fraction
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    key,
    need,
    require,
    valid_id,
)
from experiments.full_application_rl.v13.local_generation_v3 import h13_review as review
from experiments.full_application_rl.v13.local_generation_v3 import h14 as study
from tools import lg3_h11 as cli
from tools import lg3_h13 as fair
from tools import lg3_h14 as history

SOURCE = cli.DEFAULT


def _requests(stages):
    requests = []
    for row in stages:
        text = row["task"]["prompt"]
        head, separator, body = text.partition("\n\n")
        if separator and head.startswith("Update the Python package"):
            text = body
        requests.append(text.partition("\n\nPreserve existing behavior outside this change.")[0])
    return requests


def _task_prefix(stages, index):
    original = stages[index]["task"]
    prompt = next(
        prompt
        for stage, prompt, _ in study.presentations(_requests(stages), "staged", 60, 10)
        if stage == index
    )
    updated = dict(original, prompt=prompt)
    updated["id"] = key(
        "h11/task/v1",
        {k: v for k, v in updated.items() if k not in ("starter", "reference", "suite", "id")},
    )
    return updated


def _base(physical, index):
    record = physical[index]
    return [record["noop"][0]["issues"]] + ([record["omission"][0]["issues"]] if index else [])


def _review(stages, controls, physical, plan, seen, *, replay):
    require(len(plan) == study.STAGES, "stage review missing")
    covered = []
    for i, (checked, packet) in enumerate(zip(controls, plan, strict=True)):
        task = _task_prefix(stages, i)
        base = _base(physical, i)
        ids, _ = fair._verify(task, checked, base, packet, seen, replay=replay, isolated=True)
        covered.append(ids)
    return covered


def export(stages, workspace, index, prior):
    require(
        0 <= index < study.STAGES and (prior is not None) == bool(index), "blind stage or parent"
    )
    task = _task_prefix(stages, index)
    code = fair._read_tree(task, prior) if index else task["starter"]
    fair._write_starter(dict(task, starter=code), workspace)


def _new_review(stages, work):
    packs = []
    prior = stages[0]["task"]["starter"]
    for i in range(len(stages)):
        task = _task_prefix(stages, i)
        group = work / str(i + 1)
        require(fair._read_tree(task, group / "starter") == prior, "blind workspace parent drift")
        # Only the grading task uses the historical parent. Blind solvers use their own code.
        actual = dict(task, starter=prior)
        packet = fair._packet(actual, group)
        packs.append(packet)
        prior = packet["controls"][0]["code"]
    return packs


def _load(root, candidate):
    require(valid_id(candidate), "invalid candidate")
    with fair._readonly(root) as db:
        source = (
            cli.store.get(db, candidate, "source")
            if cli.store.exists(db, candidate, "source")
            else None
        )
        stages = cli.store.get(db, candidate, "stages")
        physical = cli.store.get(db, candidate, "controls")
    origin = stages[0]["task"]["origin"]
    if source is not None and source.get("method") == "packaging-workflow-v1":
        from tools import lg3_h14_packaging

        require(
            origin == lg3_h14_packaging.ORIGIN
            and lg3_h14_packaging.identity(source["seed"]) == candidate
            and stages == lg3_h14_packaging.materialize(source["seed"]),
            "workflow source drift",
        )
        return stages, physical
    if source is not None:
        from tools import lg3_h14_cache

        require(
            source.get("method") in {"cache-workflow-v1", "cache-workflow-v2"}
            and origin == lg3_h14_cache.ORIGIN
            and lg3_h14_cache.identity(source["seed"], expanded=source["method"].endswith("v2"))
            == candidate
            and stages
            == lg3_h14_cache.materialize(source["seed"], expanded=source["method"].endswith("v2")),
            "workflow source drift",
        )
        return stages, physical
    revisions = [s["task"]["revision"] for s in stages]
    require(key("h14/history", [origin, revisions]) == candidate, "candidate identity drift")
    require(
        stages == history.materialize(origin, history.identify(origin, revisions)), "history drift"
    )
    return stages, physical


def _storage_floor(stages, *, grading=True):
    # Reserve a base host margin plus room for repeated snapshots and receipts.
    footprint = max(
        sum(
            len(data)
            for section in ("reference", "suite")
            for data in row["task"][section].values()
        )
        for row in stages
    )
    return (256 if grading else 96) * (1 << 20) + 16 * footprint


def _bindings(args):
    require(
        5 <= args.seconds <= 1800 and 5 <= args.calls <= cli.agent.MAX_MATCHED_CALLS,
        "matched budget bounds",
    )
    require(1 <= args.attempts <= study.ATTEMPTS, "attempt bounds")
    require(0 < args.budget_cents <= 2500, "cost bounds")
    config = dict(
        candidate=args.candidate,
        pin=args.pin,
        seconds=args.seconds,
        calls=args.calls,
        attempts=args.attempts,
        model=args.model,
        budget_micros=args.budget_cents * 10_000,
    )
    require(
        cli.agent.MAX_OUTPUT <= args.output_limit <= cli.agent.MAX_MATCHED_OUTPUT,
        "output token bounds",
    )
    if args.output_limit != cli.agent.MAX_OUTPUT:
        config["output_limit"] = args.output_limit
    return config


def _submission(task, code, raw, oracle, seen, covered, *, replay):
    cli.src.submission(task, code)
    require(code.keys() == task["starter"].keys(), "workspace inventory changed")
    if replay and "hold" in raw:
        return None, False
    try:
        report = cli._grade(
            task, "submission", code, raw["receipts"], oracle, seen, replay=replay, isolated=True
        )
    except Hold as exc:
        if replay:
            raise
        raw["hold"] = str(exc)
        return None, False
    fair._register(seen, raw["receipts"])
    issues = raw["receipts"][0]["issues"]
    guard = bool(
        cli.screen(task, [issues])
        or set(report["witness_nodes"]) != set(issues)
        or not review._ids(issues) <= covered.keys()
    )
    if guard:
        return None, True
    return {
        node: node not in issues
        for node in oracle["collected"]
        if node not in oracle["skipped_nodes"]
    }, False


def _attempt(db, edition, slot, model, code, prompt, budget, limit, credential):
    remaining = min(limit - cli.store.used(db, edition), cli.store.CEILING - cli.store.used(db))
    output_limit = budget.get("output_limit", cli.agent.MAX_OUTPUT)
    if remaining < cli.agent.reserve_max(model, output_limit):
        return None
    cli.store.reserve(db, edition, slot, remaining, limit)
    try:
        with cli.deadline(budget["seconds"]):
            result = cli.agent.solve(
                code,
                prompt,
                model=model,
                seconds=budget["seconds"],
                max_calls=budget["calls"],
                output_limit=output_limit,
                budget_micros=remaining,
                api_key=credential,
            )
    except TimeoutError:
        result = dict(
            terminal="deadline",
            code={},
            model=model,
            elapsed_ns=budget["seconds"] * 10**9,
            cost_micros=remaining,
            cost_uncertain=True,
            calls=[],
        )
    result["parent"] = study.fingerprint(code)
    result["prompt"] = key("h14/request", prompt)
    cli.store.settle(db, edition, slot, result)
    return result


def _validate_attempt(result, code, prompt, budget, model, response_ids):
    require(
        result["parent"] == study.fingerprint(code)
        and result["prompt"] == key("h14/request", prompt)
        and result["model"] == model,
        "agent input drift",
    )
    if result["terminal"] != "submitted":
        return None
    calls = result["calls"]
    require(
        0 < result["elapsed_ns"] < budget["seconds"] * 10**9
        and 1 <= len(calls) <= budget["calls"]
        and calls[-1].get("submit") is True,
        "unverified submission",
    )
    require(
        not result["cost_uncertain"]
        and sum(c["cost_micros"] for c in calls) == result["cost_micros"],
        "unverified cost",
    )
    for call in calls:
        token = call.get("response_id_sha256")
        require(
            valid_id(token) and valid_id(call.get("request_sha256")) and token not in response_ids,
            "response reuse",
        )
        response_ids.add(token)
    return result["code"]


def _pairs(config):
    for draw in range(config["attempts"]):
        arms = ("staged", "whole") if draw % 2 == 0 else ("whole", "staged")
        for arm in arms:
            yield draw + 1, arm


def evaluate(
    db,
    edition,
    config,
    stages,
    baseline,
    covered,
    seen,
    *,
    credential=None,
    storage=None,
    defer_grades=False,
    grade_pending=False,
):
    replay = credential is None
    flags = set()
    trials = []
    response_ids = set()
    waiting = False
    requests = _requests(stages)
    for draw, arm in _pairs(config):
        code = dict(stages[0]["task"]["starter"])
        prior = {}
        report = []
        trials.append(dict(arm=arm, draw=draw, stages=report))
        for i, prompt, budget in study.presentations(
            requests, arm, config["seconds"], config["calls"]
        ):
            if "output_limit" in config:
                budget["output_limit"] = config["output_limit"]
            slot = f"{draw}/{arm}/{i + 1}"
            key_name = "attempt/" + slot
            existing = cli.store.exists(db, edition, key_name)
            reserved = db.execute(
                "SELECT 1 FROM charges WHERE edition=? AND slot=?", (edition, slot)
            ).fetchone()
            if existing:
                result = cli.store.get(db, edition, key_name)
            elif (
                replay
                or waiting
                or reserved
                or (
                    storage is not None
                    and shutil.disk_usage(storage).free
                    < _storage_floor(stages, grading=not defer_grades)
                )
            ):
                result = None
            else:
                result = _attempt(
                    db,
                    edition,
                    slot,
                    config["model"],
                    code,
                    prompt,
                    budget,
                    config["budget_micros"],
                    credential,
                )
            proposed = (
                None
                if result is None
                else _validate_attempt(result, code, prompt, budget, config["model"], response_ids)
            )
            latest = None
            if proposed is not None:
                name = "grade/" + slot
                recorded = cli.store.exists(db, edition, name)
                can_grade = (grade_pending or not replay and not defer_grades) and (
                    storage is None or shutil.disk_usage(storage).free >= _storage_floor(stages)
                )
                raw = (
                    cli.store.get(db, edition, name)
                    if recorded
                    else dict(receipts=[])
                    if can_grade
                    else None
                )
                if raw is not None:
                    latest, disputed = _submission(
                        _task_prefix(stages, i),
                        proposed,
                        raw,
                        baseline[i]["oracle"],
                        seen,
                        covered[i],
                        replay=recorded,
                    )
                    if disputed:
                        flags.add("unmapped_failure")
                    if not recorded:
                        cli.store.put(db, edition, name, raw)
            entry = study.transition(i, code, proposed, latest, prior)
            entry.update(
                elapsed_ns=result["elapsed_ns"] if result else 0,
                cost_micros=result["cost_micros"] if result else 0,
                terminal=result["terminal"] if result else "unstarted",
            )
            report.append(entry)
            if not replay:
                print(
                    f"Draw {draw}, {arm}, stage {i + 1}: {entry['terminal']}, "
                    f"reward {entry['reward']}, cost {entry['cost_micros']} microdollars",
                    file=sys.stderr,
                    flush=True,
                )
            if proposed is None:
                # The interrupted slot stays recorded and remains in its original denominator.
                # An unrelated later slot can spend only from the remaining global allowance.
                if (result is None and not replay and not reserved) or (
                    result is not None
                    and (result.get("http_status") in (401, 403) or result["terminal"] == "budget")
                ):
                    waiting = True
                break
            code = dict(proposed)
            if latest is not None:
                prior = latest
    return summarize(trials, flags)


def _fraction(value):
    return None if value is None else dict(numerator=value.numerator, denominator=value.denominator)


def summarize(trials, flags):
    """Project binary values and edit counts without exposing private test identifiers."""
    arms = {}
    for t in trials:
        result = study.aggregate(t["stages"])
        if flags:
            result = dict(final=None, whole=None)
        stage_reports = [
            dict(
                stage=s["stage"],
                changed_files=len(s["changed"]),
                regressions=len(s["regressed"]),
                elapsed_ns=s.get("elapsed_ns", 0),
                cost_micros=s.get("cost_micros", 0),
                terminal=s.get("terminal", "submitted"),
                reward=s["reward"] if not flags else None,
            )
            for s in t["stages"]
        ]
        first_failure = next((s["stage"] for s in stage_reports if s["reward"] == 0), None)
        arms.setdefault(t["arm"], []).append(
            dict(draw=t["draw"], stages=stage_reports, first_failure=first_failure, **result)
        )
    return dict(
        arms={
            arm: dict(
                draws=arr,
                final_variance=_fraction(study.variance([a["final"] for a in arr])),
                whole_variance=_fraction(study.variance([a["whole"] for a in arr])),
            )
            for arm, arr in arms.items()
        },
        flags=sorted(flags),
    )


def confirmation(reports):
    """One fixed roster. Refuse an incomplete denominator."""
    require(
        len(reports) == 10
        and len({row["candidate"] for row in reports}) == 10
        and len({row["origin"] for row in reports}) >= 5,
        "invalid confirmation roster",
    )
    values = [row["arms"]["staged"]["whole_variance"] for row in reports]
    if any(v is None for v in values):
        return dict(status="incomplete", mean=None, mixed=None)
    rates = [Fraction(v["numerator"], v["denominator"]) for v in values]
    mean = sum(rates) / len(rates)
    mixed = sum(v > 0 for v in rates)
    return dict(
        status="pass" if mixed >= 8 and mean >= Fraction(1, 5) else "target_missed",
        mean=_fraction(mean),
        mixed=mixed,
    )


def _campaigns(root, roster):
    require(type(roster) is list and len(roster) in (1, 3, 10), "invalid roster size")
    campaigns = []
    origins = set()
    common = set()
    for row in roster:
        require(
            type(row) is dict
            and row.keys() - {"output_limit"}
            == {"candidate", "pin", "seconds", "calls", "model", "attempts", "budget_micros"},
            "invalid campaign manifest",
        )
        require(valid_id(row["candidate"]) and valid_id(row["pin"]), "roster identity")
        require(
            row["model"] in cli.agent.MODELS
            and 5 <= row["seconds"] <= 1800
            and 5 <= row["calls"] <= cli.agent.MAX_MATCHED_CALLS
            and 1 <= row["attempts"] <= 6
            and 0 < row["budget_micros"] <= cli.store.CEILING
            and cli.agent.MAX_OUTPUT
            <= row.get("output_limit", cli.agent.MAX_OUTPUT)
            <= cli.agent.MAX_MATCHED_OUTPUT,
            "roster budgets",
        )
        require(len(roster) < 10 or row["attempts"] == 6, "confirmation needs six attempts")
        stages, physical = _load(root, row["candidate"])
        seen = set()
        baseline = history.qualify(stages, physical, seen, replay=True)
        covered = _pinned(root, row["candidate"], row["pin"], stages, baseline, physical, seen)
        origins.add(stages[0]["task"]["origin"])
        common.add(
            (
                *tuple(row[k] for k in ("seconds", "calls", "attempts", "model", "budget_micros")),
                row.get("output_limit", cli.agent.MAX_OUTPUT),
            )
        )
        campaigns.append((key("h14/campaign", row), row, stages, baseline, covered, seen))
    require(
        len({r["candidate"] for r in roster}) == len(roster)
        and len(common) == 1
        and (len(roster) < 10 or len(origins) >= 5),
        "roster composition",
    )
    return campaigns


def _pinned(root, candidate, pin, stages, baseline, physical, seen):
    with fair._readonly(root) as vault:
        accepted = cli.store.get(vault, candidate, "review")
        seal = vault.execute(
            "select proof from records where edition=? and name='review'", (candidate,)
        ).fetchone()[0]
        require(seal == pin, "review pin drift")
    return _review(stages, baseline, physical, accepted, seen, replay=True)


def _cohort(args):
    roster = json.loads(args.roster.read_bytes(), object_pairs_hook=cli.grade._object)
    runs = _campaigns(args.root, roster)
    edition = key("h14/roster/v1", roster)
    if args.operation == "freeze":
        require((SOURCE / "h11.sqlite3").is_file(), "missing shared cost ledger")
        with cli.store.open_db(SOURCE) as db, cli.store.write(db):
            require(
                not any(cli.store.exists(db, run, "config") for run, *_ in runs),
                "roster must precede agent runs",
            )
            cli.store.put(db, edition, "roster", roster)
        return dict(roster=edition, tasks=len(runs))
    with fair._readonly(SOURCE) as db:
        require(cli.store.get(db, edition, "roster") == roster, "roster drift")
        reports = []
        for run, cfg, stages, baseline, covered, seen in runs:
            if cli.store.exists(db, run, "config"):
                require(cli.store.get(db, run, "config") == cfg, "campaign drift")
            result = evaluate(db, run, cfg, stages, baseline, covered, seen)
            reports.append(
                dict(result, candidate=cfg["candidate"], origin=stages[0]["task"]["origin"])
            )
    verdict = (
        confirmation(reports)
        if len(roster) == 10
        else dict(status="discovery" if len(roster) == 1 else "pilot")
    )
    return dict(verdict, roster=edition, tasks=reports)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation",
        choices=(
            "export",
            "inspect",
            "check",
            "solve",
            "resume",
            "grade",
            "replay",
            "freeze",
            "report",
        ),
    )
    parser.add_argument("--candidate")
    parser.add_argument("--roster", type=Path)
    parser.add_argument("--root", type=Path, default=history.DEFAULT)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--stage", type=int, default=1)
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--pin")
    parser.add_argument("--model", choices=cli.agent.MODELS, default=cli.agent.ASTRA)
    parser.add_argument("--seconds", type=int, default=1800)
    parser.add_argument("--calls", type=int, default=cli.agent.MAX_MATCHED_CALLS)
    parser.add_argument("--attempts", type=int, default=6)
    parser.add_argument("--budget-cents", type=int, default=0)
    parser.add_argument("--output-limit", type=int, default=cli.agent.MAX_OUTPUT)
    parser.add_argument("--defer-grades", action="store_true")
    args = parser.parse_args(argv)
    if args.operation in {"freeze", "report"}:
        require(args.roster is not None and args.candidate is None, "roster required")
        return _cohort(args)
    stages, physical = _load(args.root, args.candidate)
    seen = set()
    baseline = history.qualify(stages, physical, seen, replay=True)
    if args.operation == "export":
        require(args.workspace is not None, "workspace required")
        export(stages, args.workspace, args.stage - 1, args.prior)
        return dict(exported=True)
    if args.operation == "inspect":
        i = args.stage - 1
        require(0 <= i < study.STAGES, "stage out of range")
        task = _task_prefix(stages, i)
        rows = [site for issues in _base(physical, i) for site in review.sites(issues)]
        sites = list({key("h14/private-site", site): site for site in rows}.values())
        return dict(task=task["id"], stage=i + 1, sites=sites)
    if args.operation == "check":
        require(args.workspace is not None, "workspace required")
        need(shutil.disk_usage(args.root).free >= _storage_floor(stages), "low disk")
        plan = _new_review(stages, args.workspace)
        with cli.store.open_db(args.root) as vault:
            require(not cli.store.exists(vault, args.candidate, "review"), "already reviewed")
            _review(stages, baseline, physical, plan, seen, replay=False)
            return dict(pin=cli.store.put(vault, args.candidate, "review", plan))
    require(valid_id(args.pin), "review pin required")
    covered = _pinned(args.root, args.candidate, args.pin, stages, baseline, physical, seen)
    config = _bindings(args)
    edition = key("h14/campaign", config)
    require(
        not args.defer_grades or args.operation in {"solve", "resume"}, "unexpected defer option"
    )
    if args.operation == "grade":
        with cli.store.open_db(SOURCE) as db:
            require(cli.store.get(db, edition, "config") == config, "campaign drift")
            evaluate(
                db,
                edition,
                config,
                stages,
                baseline,
                covered,
                seen.copy(),
                storage=args.root,
                grade_pending=True,
            )
    if args.operation in {"solve", "resume"}:
        need(
            shutil.disk_usage(args.root).free
            >= _storage_floor(stages, grading=not args.defer_grades),
            "low disk",
        )
        # Keep the same cumulative API spending cap as H11 and account for hosted debit.
        require((SOURCE / "h11.sqlite3").is_file(), "missing shared cost ledger")
        with cli.store.open_db(SOURCE) as db:
            require(args.roster is not None, "freeze a pilot or confirmation roster first")
            roster = json.loads(args.roster.read_bytes(), object_pairs_hook=cli.grade._object)
            require(
                cli.store.get(db, key("h14/roster/v1", roster), "roster") == roster
                and config in roster,
                "campaign is outside the frozen roster",
            )
            resume = args.operation == "resume"
            exists = cli.store.exists(db, edition, "config")
            require(exists == resume, "campaign start or resume mismatch")
            if resume:
                require(cli.store.get(db, edition, "config") == config, "campaign drift")
            need(
                cli.store.CEILING - cli.store.used(db)
                >= cli.agent.reserve_max(
                    config["model"], config.get("output_limit", cli.agent.MAX_OUTPUT)
                ),
                "campaign budget unavailable",
            )
            credential = cli._credential()
            if not resume:
                cli.store.put(db, edition, "config", config)
            evaluate(
                db,
                edition,
                config,
                stages,
                baseline,
                covered,
                seen.copy(),
                credential=credential,
                storage=args.root,
                defer_grades=args.defer_grades,
            )
    with fair._readonly(SOURCE) as db:
        require(cli.store.get(db, edition, "config") == config, "campaign drift")
        result = evaluate(db, edition, config, stages, baseline, covered, seen)
    return dict(
        result, candidate=args.candidate, origin=stages[0]["task"]["origin"], campaign=edition
    )


if __name__ == "__main__":
    try:
        print(json.dumps(main(), indent=2))
    except (Hold, Reject, OSError, ValueError):
        print("H14 could not certify this operation. No result issued.")
        raise SystemExit(2) from None
