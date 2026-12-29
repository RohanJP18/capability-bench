"""H11 manual development diagnostic. Neither a release gate nor a batch qualification."""

import argparse
import json
import os
import re
import shutil
import signal
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h11_report as report
from experiments.full_application_rl.v13.local_generation_v3 import h11_store as store
from experiments.full_application_rl.v13.local_generation_v3 import h12_proof as proof
from experiments.full_application_rl.v13.local_generation_v3 import h13_review as review
from tools import lg3_h11_agent as agent
from tools import lg3_h11_grade as grade
from tools import lg3_h11_sources as src
from tools import lg3_h12 as history

DEFAULT = Path("results/full-application-rl/v13/local-generation-v3/h-v11")
SECRET = "CAPABILITY_BENCH_OPENAI_API_KEY"


def _credential():
    value = os.environ.get(SECRET, "")
    if not value and not os.getenv("GITHUB_ACTIONS"):
        path = Path(".env")
        need(
            path.is_file() and not path.is_symlink() and not (path.stat().st_mode & 0o077),
            "no private credentials",
        )
        entries = [
            line.partition("=")[2].strip().strip("\"'")
            for line in path.read_text().splitlines()
            if line.startswith(SECRET + "=")
        ]
        if len(entries) == 1:
            value = entries[0]
    need(
        bool(value)
        and value.isascii()
        and value.isprintable()
        and not any(c.isspace() for c in value),
        "missing credentials",
    )
    return value


def _config(args):
    require(
        0 <= args.attempts <= 6
        and 1 <= args.count <= 20
        and 1 <= args.seconds <= 1800
        and 0 <= args.budget_cents <= 2500,
        "invalid limits",
    )
    require(0 <= args.offset <= 540 and not (args.offset and args.repeat), "bad offset")
    require(1 <= args.scan_limit <= 541, "invalid scan limit")
    require(
        (args.budget_cents > 0) == (args.attempts > 0),
        "budget and attempts must be enabled together",
    )
    require(
        not os.getenv("GITHUB_ACTIONS")
        or (
            args.source in ("preview", "history-chain")
            and not args.repeat
            and getattr(args, "chain_origin", None) in (None, *history.PUBLIC)
        ),
        "private source",
    )
    require(
        not args.repeat
        or (re.fullmatch("[a-z0-9-]+/[1-9][0-9]?", args.repeat) and args.count == 1),
        "repeat format",
    )
    origin = getattr(args, "chain_origin", None)
    issue_limit = getattr(args, "issue_limit", 0)
    require(
        not issue_limit
        or (
            args.source == "history-chain"
            and not os.getenv("GITHUB_ACTIONS")
            and not args.repeat
            and 0 < issue_limit <= 50
        ),
        "invalid issue limit",
    )
    require(
        not origin or args.source == "history-chain" and not args.repeat, "invalid chain project"
    )
    require(args.source != "history-chain" or args.attempts in (0, 6), "six attempts required")
    budget = args.budget_cents * 10000
    if args.attempts:
        need(budget >= agent.reserve_max(args.model), "one call exceeds budget")
    return dict(
        mode="api" if args.attempts else "controls",
        model=args.model,
        count=args.count,
        attempts=args.attempts,
        seconds=args.seconds,
        budget_micros=budget,
        source=args.source,
        **(
            dict(chain_origin=origin, issue_limit=issue_limit)
            if args.source == "history-chain"
            else {}
        ),
        offset=args.offset,
        scan_limit=args.scan_limit,
        repeat=args.repeat,
        screen_private_state=True,
        screen_seeded=True,
        assessment="diagnostic_only",
    )


def _grade(task, role, code, receipts, reference, seen, *, replay, isolated=False):
    options = {"isolated": True} if isolated else {}
    if not replay:
        for _ in range(len(receipts), 2):
            receipts.append(grade.run(code, task["suite"], roots=task["roots"], **options))
    require(len(receipts) == 2, "missing physical grade")
    for row in receipts:
        require(
            row["execution_id"] not in seen and row["roots"] == task["roots"],
            "reused or unrelated receipt",
        )
        seen.add(row["execution_id"])
    return grade.pair(
        *receipts, code=code, suite=task["suite"], role=role, reference=reference, **options
    )


def witness(receipt, changed):
    observed = False
    for node, issue in receipt["issues"].items():
        kind = issue["type"]
        if kind == "AttributeError":
            need(not issue["api"].split(".")[-1].startswith("_"), "private API witness")
        if node.partition("::")[0] in changed and kind in (
            "AssertionError",
            "DidNotRaise",
            "AttributeError",
        ):
            observed = True
    need(observed, "no target witness")


def controls(task, raw, seen, *, replay):
    oracle = _grade(task, "oracle", task["reference"], raw["oracle"], None, seen, replay=replay)
    noop = _grade(task, "noop", task["starter"], raw["noop"], oracle, seen, replay=replay)
    need(
        any(x.partition("::")[0] in task["changed"] for x in noop["witness_nodes"]),
        "no target witness",
    )
    witness(raw["noop"][0], task["changed"])
    result = dict(oracle=oracle, noop=noop)
    if "chain" in task:
        chain = task["chain"]
        partial = src.submission(task, raw["partial"])
        require(src.fingerprint(partial) == chain["first_tree"], "partial fix drift")
        first = _grade(task, "submission", partial, raw["first"], oracle, seen, replay=replay)
        counts = proof.check(task, noop, first, oracle)
        witness(raw["first"][0], chain["late_tests"])
        need(not src.requires_internals(task, first["witness_nodes"]), "implementation detail")
        result["chain"] = dict(first=first, signal=chain["signal"], changes=2, **counts)
    return result


def _reason(error):
    text = str(error).lower()
    for pattern, slug in (
        ("missing numeric requirement", "missing_numeric_limit"),
        ("request missing_numeric_limit", "missing_numeric_limit"),
        ("request missing_public_rule", "missing_public_rule"),
        ("request missing_field_rule", "missing_field_rule"),
        ("request timing_dependency", "timing_dependency"),
        ("intervening", "overlap"),
        ("earlier witnessed", "no_early_fix"),
        ("witnessed late", "no_late_failure"),
        ("implementation detail", "implementation_detail"),
        ("license", "license"),
        ("terms", "license"),
        ("inventory", "inventory"),
        ("collection", "collection"),
        ("runtime", "environment"),
        ("oracle", "oracle"),
        ("noop", "noop"),
        ("witness", "no_witness"),
        ("request", "request"),
        ("sandbox", "sandbox"),
    ):
        if pattern in text:
            return slug
    return "unavailable" if isinstance(error, Hold) else "unsupported"


def _verify_task(task):
    manifest = {k: v for k, v in task.items() if k not in ("id", "starter", "reference", "suite")}
    require(
        key("h11/task/v1", manifest) == task["id"]
        and task["hashes"] == [src.fingerprint(task[k]) for k in ("starter", "reference", "suite")],
        "frozen task drift",
    )
    src.submission(task, task["starter"])
    src.submission(task, task["reference"])


def _rows(db, config):
    if config["repeat"]:
        edition, number = config["repeat"].split("/")
        old = store.get(db, edition, "freeze")
        require(
            old["config"]["source"] == config["source"] and int(number) <= len(old["admitted"]),
            "wrong parent",
        )
        record = store.get(db, edition, old["admitted"][int(number) - 1])
        parent = record["task"]
        _verify_task(parent)
        return [dict(parent=parent, partial=record.get("partial"))]
    if config["source"] == "history-chain":
        return history.catalog(config.get("chain_origin"), config.get("issue_limit", 0))
    return src.archive() if config["source"] == "h10" else src.preview()


def screen(task, groups):
    """Check old and new requests against current disclosure rules without rewriting them."""
    nodes = {node for issues in groups for node in issues}
    if src.requires_internals(task, nodes, seeded=False):
        return "private_state"
    if src.requires_internals(task, nodes):
        return "fixed_random_sequence"
    if review.timing(task, nodes):
        return "timing_dependency"
    prompt = task["prompt"]
    try:
        src.check_numeric(prompt)
    except Hold:
        return "missing_numeric_limit"
    for path, after in task["reference"].items():
        before = task["starter"].get(path, b"")
        if before == after:
            continue
        if any(line not in prompt for line in history.binding_changes(before, after)):
            return "missing_field_rule"
        old = src._requirements(before)
        if any(
            line not in prompt for k, line in src._requirements(after).items() if old.get(k) != line
        ):
            return "missing_public_rule"
    return None


def prepare(db, name, config):
    store.put(db, name, "config", config)
    admitted = []
    seen = set()
    losses = Counter()
    starters = set()
    scanned = 0
    for index, row in enumerate(_rows(db, config)[config["offset"] :][: config["scan_limit"]]):
        if len(admitted) == config["count"]:
            break
        scanned += 1
        record = dict(
            revision=row["parent"]["revision"]
            if "parent" in row
            else row["late"]["revision"]
            if "late" in row
            else src.candidate_id(row),
            oracle=[],
            noop=[],
        )
        slot = f"candidate/{index}"
        try:
            if config["source"] == "history-chain":
                if "parent" in row:
                    t, partial = row["parent"], row["partial"]
                else:
                    record["proposal"] = row
                    t, partial = history.materialize(row)
                record.update(partial=partial, first=[])
                need(report.visible_prompt(t["prompt"]), "unpublishable request")
            else:
                t = row["parent"] if "parent" in row else src.materialize(row)
            _verify_task(t)
            need(t["hashes"][0] not in starters, "duplicate starter")
            if config["source"] == "preview":
                need(t["arm"] == "preview", "wrong source")
                need(report.visible_prompt(t["prompt"]), "unpublishable request")
            # Only complete projections enter the immutable roster.
            checks = controls(t, record, seen, replay=False)
            need(
                not src.requires_internals(t, checks["noop"]["witness_nodes"]),
                "implementation detail",
            )
            reason = screen(t, [record[k][0]["issues"] for k in ("noop", "first") if k in record])
            if reason:
                raise Hold(f"request {reason}")
            record["task"] = t
            starters.add(t["hashes"][0])
            admitted.append(slot)
            print(f"Task {len(admitted)}: oracle passed twice, no-op failed twice", flush=True)
        except (Hold, ValueError, SyntaxError, RecursionError, OverflowError, OSError) as err:
            reason = _reason(err)
            losses[reason] += 1
            record.update(reason=reason, detail=str(err)[:160])
            print(f"Candidate {index + 1} excluded ({reason})", flush=True)
        store.put(db, name, slot, record)
    frozen = dict(config=config, scanned=scanned, rejected=dict(losses), admitted=admitted)
    store.put(db, name, "freeze", frozen)
    return frozen


def verified(db, name, freeze, seen):
    require(freeze["config"] == store.get(db, name, "config"), "changed configuration")
    result = []
    order = []
    rejected = Counter()
    for i in range(freeze["scanned"]):
        slot = f"candidate/{i}"
        raw = store.get(db, name, slot)
        if "reason" in raw:
            rejected[raw["reason"]] += 1
            continue
        t = raw["task"]
        _verify_task(t)
        require(
            ("chain" in t) == (freeze["config"]["source"] == "history-chain"), "chain source drift"
        )
        require(t["revision"] == raw["revision"], "revision drift")
        if os.getenv("GITHUB_ACTIONS"):
            require(t["arm"] == "preview", "private publication")
        checks = controls(t, raw, seen, replay=True)
        if freeze["config"].get("screen_private_state"):
            require(
                not src.requires_internals(
                    t,
                    checks["noop"]["witness_nodes"],
                    seeded=freeze["config"].get("screen_seeded", False),
                ),
                "implementation detail",
            )
        result.append((t, checks))
        order.append(slot)
    require(order == freeze["admitted"] and rejected == freeze["rejected"], "roster drift")
    return result


def slots(config, tasks):
    for attempt in range(config["attempts"]):
        for i, (t, checks) in enumerate(tasks):
            yield f"{attempt + 1}-{i + 1}", i, t, checks


@contextmanager
def deadline(seconds):
    """Also bound slow partial responses on POSIX, where the live CLI runs."""
    need(hasattr(signal, "setitimer"), "live agent requires POSIX clock")
    need(not signal.getitimer(signal.ITIMER_REAL)[0], "timer in use")

    def expire(signum, frame):
        raise TimeoutError("agent deadline")

    saved = signal.signal(signal.SIGALRM, expire)
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, saved)


def solve(db, name, config, tasks):
    need(config["attempts"] and tasks, "no authorized agents")
    if os.getenv("GITHUB_ACTIONS"):
        require(
            os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and os.getenv("GITHUB_RUN_ATTEMPT") == "1",
            "manual first run required",
        )
    for task, checks in tasks:
        targets = [checks["noop"]["witness_nodes"]]
        if "chain" in checks:
            targets.append(checks["chain"]["first"]["witness_nodes"])
        need(not screen(task, targets), "incomplete public request")
    credential = _credential()
    store.put(db, name, "dispatch", dict(model=config["model"]))
    stop = ""
    for slot, _, t, _ in slots(config, tasks):
        limit = config["budget_micros"]
        remaining = min(limit - store.used(db, name), store.CEILING - store.used(db))
        if remaining < agent.reserve_max(config["model"]):
            stop = "budget"
        if stop:
            store.put(
                db,
                name,
                "attempt/" + slot,
                dict(
                    terminal=stop,
                    elapsed_ns=0,
                    tokens=0,
                    cost_micros=0,
                    calls=[],
                    model=config["model"],
                ),
            )
            continue
        store.reserve(db, name, slot, remaining, limit)
        try:
            with deadline(config["seconds"]):
                result = agent.solve(
                    dict(t["starter"]),
                    t["prompt"],
                    model=config["model"],
                    seconds=config["seconds"],
                    budget_micros=remaining,
                    api_key=credential,
                )
        except TimeoutError:
            result = dict(
                terminal="deadline",
                elapsed_ns=config["seconds"] * 10**9,
                tokens=0,
                cost_micros=remaining,
                cost_uncertain=True,
                model=config["model"],
                calls=[dict(cost_micros=remaining, cost_uncertain=True)],
            )
        result["task"] = t["id"]
        store.settle(db, name, slot, result)
        print(f"Attempt {slot}: {result['terminal']} ({result['tokens']} tokens)", flush=True)
        if result.get("cost_uncertain") or result["terminal"] in ("transport", "budget"):
            stop = "not_started"
    store.put(db, name, "complete", dict(spend=store.used(db, name)))


def _draw(t, oracle, record, raw, seen, *, replay):
    result = dict(
        status="unscored",
        reason=record["terminal"],
        changed=0,
        grade=None,
        **{k: record[k] for k in ("elapsed_ns", "cost_micros", "tokens")},
    )
    if record["terminal"] != "submitted":
        if record["terminal"] == "transport" and record["calls"]:
            result["reason"] = record["calls"][-1].get("problem", "transport")
        return result
    code = src.submission(t, record["code"])
    require(code.keys() == t["starter"].keys(), "unexpected files")
    result["changed"] = sum(b != t["starter"][p] for p, b in code.items())
    if replay and "hold" in raw:
        result["reason"] = "grader"
        return result
    try:
        summary = _grade(t, "submission", code, raw["submission"], oracle, seen, replay=replay)
    except (Hold, Reject, OSError) as exc:
        if replay:
            raise
        raw["hold"] = str(exc)[:180]
        result["reason"] = "grader"
        return result
    success = summary["status"] == "pass"
    result.update(
        status="solved" if success else "failed",
        reason="ok" if success else "checks_failed",
        grade=summary,
    )
    return result


def _interrupted(raw):
    return raw.get("hold") == "sandbox unavailable or timed out" and len(raw["submission"]) < 2


def _recovery(original, recovered):
    """Copy complete results and retain the exact prefix of interrupted pairs."""
    if not _interrupted(original):
        require(recovered is None or recovered == original, "cannot replace a grade")
        return original
    prefix = original["submission"]
    if recovered is None:
        return dict(submission=list(prefix))
    require(recovered["submission"][: len(prefix)] == prefix, "cannot replace a receipt")
    return recovered


def evaluate(db, name, freeze, tasks, seen, *, replay, recover=False):
    prefix = "recovery/" if recover else ""
    config = freeze["config"]
    if config["attempts"]:
        require(
            store.get(db, name, "complete")["spend"] == store.used(db, name), "settlement drift"
        )
    responses = set()
    result = _report(freeze, tasks)
    for slot, i, t, checks in slots(config, tasks):
        record = store.get(db, name, "attempt/" + slot)
        require(
            record["model"] == config["model"] and record.get("task", t["id"]) == t["id"],
            "draw drift",
        )
        require(
            record["terminal"] != "submitted"
            or 0 < record["elapsed_ns"] <= config["seconds"] * 10**9,
            "invalid deadline",
        )
        require(
            sum(call["cost_micros"] for call in record["calls"]) == record["cost_micros"],
            "cost drift",
        )
        if record["terminal"] == "submitted":
            calls = record["calls"]
            require(
                record.get("task") == t["id"]
                and 1 <= len(calls) <= agent.MAX_CALLS
                and calls[-1].get("submit") is True
                and all(
                    all(
                        isinstance(call.get(k), str) and re.fullmatch("[a-f0-9]{64}", call[k])
                        for k in ("request_sha256", "response_id_sha256")
                    )
                    and all(
                        type(call.get(k)) is int and 0 < call[k] <= limit
                        for k, limit in (
                            ("input_tokens", agent.MAX_INPUT),
                            ("output_tokens", agent.MAX_OUTPUT),
                        )
                    )
                    for call in calls
                )
                and sum(c["input_tokens"] + c["output_tokens"] for c in calls) == record["tokens"],
                "unverified submission",
            )
        for call in record["calls"]:
            if "response_id_sha256" in call:
                token = call["response_id_sha256"]
                require(token not in responses, "reused model output")
                responses.add(token)
        raw = store.get(db, name, prefix + "grade/" + slot) if replay else dict(submission=[])
        existing = False
        if recover and config["source"] == "history-chain":
            original = store.get(db, name, "grade/" + slot)
            existing = not _interrupted(original)
            raw = _recovery(original, raw if replay else None)
        draw = _draw(t, checks["oracle"], record, raw, seen, replay=replay or existing)
        if config.get("screen_private_state") and draw["status"] == "failed":
            issues = raw["submission"][0]["issues"]
            if src.requires_internals(t, issues, seeded=config.get("screen_seeded", False)) or any(
                issue["type"] == "AttributeError" and issue["api"].split(".")[-1].startswith("_")
                for issue in issues.values()
            ):
                draw.update(status="unscored", reason="implementation_detail", grade=None)
        if not replay:
            store.put(db, name, prefix + "grade/" + slot, raw)
        result["tasks"][i]["draws"].append(draw)
    safe = report.public(result)
    require(
        safe["overall"]["cost_micros"] == store.used(db, name) <= config["budget_micros"],
        "charge mismatch",
    )
    if replay:
        require(safe == store.get(db, name, prefix + "result"), "replay mismatch")
    else:
        store.put(db, name, prefix + "result", safe)
    return safe


def _outage(db, name, freeze, tasks, seen):
    """Check the original ledger before filling missing infrastructure receipts."""
    config = freeze["config"]
    require(config["attempts"] and tasks, "no attempts")
    evaluate(db, name, freeze, tasks, seen.copy(), replay=True)
    if config["source"] == "history-chain":
        missing = [
            slot
            for slot, _, _, _ in slots(config, tasks)
            if _interrupted(store.get(db, name, "grade/" + slot))
        ]
        require(
            missing
            and all(
                store.get(db, name, "attempt/" + s)["terminal"] == "submitted" for s in missing
            ),
            "cannot replace a grade",
        )
        return
    for slot, _, _, _ in slots(config, tasks):
        require(
            store.get(db, name, "attempt/" + slot)["terminal"] == "submitted"
            and store.get(db, name, "grade/" + slot)
            == dict(submission=[], hold="sandbox unavailable or timed out"),
            "cannot replace a grade",
        )


def _report(freeze, tasks):
    return dict(
        freeze["config"],
        scanned=freeze["scanned"],
        rejected=freeze["rejected"],
        tasks=[
            dict(**{k: t[k] for k in ("id", "origin", "prompt", "arm")}, **checks, draws=[])
            for t, checks in tasks
        ],
    )


def export(root, name, result):
    folder = root / name
    folder.mkdir(mode=0o700, exist_ok=True)
    (folder / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n")
    (folder / "summary.md").write_text(report.markdown(result), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "solve", "grade", "replay", "bundle"))
    parser.add_argument("--root", type=Path, default=DEFAULT)
    parser.add_argument("--edition", default="pilot")
    parser.add_argument("--source", choices=("preview", "h10", "history-chain"), default="preview")
    parser.add_argument("--chain-origin")
    parser.add_argument("--issue-limit", type=int, default=0)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--attempts", type=int, default=0)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--scan-limit", type=int, default=40)
    parser.add_argument("--seconds", type=int, default=1800)
    parser.add_argument("--model", choices=agent.MODELS, default=agent.ASTRA)
    parser.add_argument("--budget-cents", type=int, default=0)
    parser.add_argument("--repeat")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--recover", action="store_true")
    args = parser.parse_args(argv)
    name = args.edition
    require(
        re.fullmatch("[a-z][a-z0-9-]{0,47}", name) and args.live == (args.stage == "solve"),
        "edition or live flag",
    )
    require(not args.recover or args.stage in ("grade", "replay", "bundle"), "invalid recovery")
    config = _config(args) if args.stage == "prepare" else None
    target = name + "/recovery" if args.recover else name
    with store.open_db(args.root) as db:
        if config:
            need(shutil.disk_usage(args.root).free > 512 << 20, "low disk")
            freeze = prepare(db, name, config)
        else:
            freeze = store.get(db, name, "freeze")
        seen = set()
        tasks = verified(db, name, freeze, seen)
        if args.stage == "solve":
            solve(db, name, freeze["config"], tasks)
            return
        if args.stage == "prepare":
            safe = report.public(_report(freeze, tasks))
        else:
            if args.recover:
                _outage(db, name, freeze, tasks, seen)
            if args.stage == "grade":
                require(
                    not store.exists(db, name, "recovery/result" if args.recover else "result"),
                    "already graded",
                )
            safe = evaluate(
                db,
                name,
                freeze,
                tasks,
                seen,
                replay=args.stage in ("replay", "bundle"),
                recover=args.recover,
            )
            if args.stage == "bundle":
                from tools import lg3_h11_bundle

                lg3_h11_bundle.publish(
                    args.root,
                    name,
                    db,
                    freeze,
                    tasks,
                    dict(safe, assessment="diagnostic_only"),
                    recover=args.recover,
                )
        export(args.root, target, dict(safe, assessment="diagnostic_only"))
        print(
            f"{name} {args.stage}: {len(tasks)} tasks, "
            f"{store.used(db)} microdollars charged or reserved"
        )
        need(tasks, "no valid tasks")
        return safe


if __name__ == "__main__":
    try:
        main()
    except (Hold, Reject, ValueError, OSError) as exc:
        print("H11 could not complete:", _reason(exc))
        raise SystemExit(2) from None
