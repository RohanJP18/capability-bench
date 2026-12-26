"""Replay H V5 private evidence and emit an allowlisted development summary."""

import argparse
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    decode,
    digest,
    encode,
    h5_calibration,
    h5_discovery,
    h5_study,
    h5_validation,
    key,
    require,
)
from tools.lg3_h_profile import triage


def _read(path):
    return json.loads(path.read_bytes())


def coverage(rows, verified, attempts):
    ids = {r["task_id"] for r in rows if "task_id" in r}
    require(
        set(verified) <= ids and all(a["slot"]["task_id"] in verified for a in attempts),
        "foreign task",
    )
    prefixes = {}
    for n in sorted({size for size in (100, 500, 1000, 10000, len(rows)) if size <= len(rows)}):
        sample = rows[:n]
        selected = {
            r["task_id"]: verified[r["task_id"]] for r in sample if r.get("task_id") in verified
        }
        draws = [a for a in attempts if a["slot"]["task_id"] in selected]
        prefixes[str(n)] = dict(
            h5_discovery.summary(sample),
            verified_tasks=len(selected),
            admitted_seats=len(selected),
            agent_runs=len(draws),
            valid_attempts=sum(a["score"] is not None for a in draws),
            demonstrated_mechanisms=len({r["mechanism_id"] for r in selected.values()}),
            observed_outcomes=dict(Counter(a["reason"] for a in draws)),
        )
    return prefixes


def _pool(folder):
    report = _read(folder / "report.json")
    with closing(
        sqlite3.connect((folder / "discovery.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        rows = []
        for body, checksum in db.execute("SELECT body,checksum FROM profiles"):
            require(digest(body) == checksum, "changed profile database")
            rows.extend(decode(body))
    rows.sort(key=lambda row: row["candidate_index"])
    require(h5_discovery.identity(rows) == report["stream"], "different discovery stream")
    return rows, report


def _check_response(evidence, run, seen):
    """Verify a fresh process thread and completed usage without exporting transcripts."""
    identifiers = []
    usage = []
    with (evidence / "source.codex-events.jsonl").open(encoding="utf-8") as events:
        for line in events:
            item = json.loads(line)
            if item.get("type") == "thread.started":
                identifiers.append(item.get("thread_id"))
            if item.get("type") == "turn.completed":
                usage.append(item.get("usage"))
    require(
        len(identifiers) == 1
        and identifiers[0]
        and identifiers[0] not in seen
        and usage
        and usage[-1] == run["usage"]
        and run["exit_code"] == 0
        and not run["timed_out"],
        "missing, reused or incomplete process evidence",
    )
    seen.add(identifiers[0])


def _check_grade(attempt, grade, reference):
    require(
        grade["tests_root"] == reference["tests_root"]
        and grade["collected"] == reference["collected"]
        and sorted(grade["passed"] + grade["failed"]) == reference["passed"]
        and grade["failed"] == grade["call_failures"]
        and grade["exit_code"] == int(bool(grade["failed"])),
        "different test coverage",
    )
    reason = "semantic" if grade["failed"] else "success"
    if reason == "success" and attempt["slot"]["performance"]:
        cost = grade["cost"]
        require(cost["state"] in ("failed", "passed"), "ambiguous performance result")
        if not cost["passed"]:
            reason = cost["reason"]
    require(attempt["reason"] == reason, "grade classification drift")


def _attempts(plan, folder, first, seen, *, review=False):
    require(encode(_read(folder / "plan.json")) == encode(plan), "foreign plan")
    attempts = []
    with closing(
        sqlite3.connect((folder / "jobs.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        for sid, slot, body in db.execute("SELECT id,slot,result FROM jobs"):
            if body is None:
                continue
            attempt = decode(body)
            require(attempt["slot"] == decode(slot) and sid == attempt["slot"]["slot_id"])
            evidence = folder / sid
            run = _read(evidence / "process.json")
            require(
                run["run_id"] == attempt["run_id"]
                and run["task_id"] == attempt["slot"]["task_id"]
                and run["elapsed_ns"] == attempt["elapsed_ns"],
                "process drift",
            )
            if attempt["reason"] in ("success", "semantic", "performance"):
                _check_response(evidence, run, seen)
                path = first if review else first / run["task_id"]
                control = _read(path / "validation.json")
                reference = control["proof"]["masks"][-1]
                reference = dict(
                    reference, collected=sorted(reference["collected"] + control["skipped"])
                )
                grade = _read(evidence / "grade.json")
                _check_grade(attempt, grade, reference)
                require(
                    grade["tree_root"] == attempt["submission_id"]
                    and grade["task_id"] == run["task_id"]
                    and key("h5-grade", [run["run_id"], grade]) == attempt["evidence_id"],
                    "grade drift",
                )
                if attempt["replay"]:
                    replay = _read(evidence / "replay.json")
                    _check_grade(attempt, replay, reference)
                    require(
                        replay["tree_root"] == grade["tree_root"]
                        and replay["failed"] == grade["failed"]
                        and replay["run_id"] != grade["run_id"]
                        and key("h5-grade", [run["run_id"], replay])
                        == attempt["replay"]["evidence_id"],
                        "replay drift",
                    )
            attempts.append(attempt)
    if review:
        from tools.lg3_h_review import summarize
    else:
        summarize = h5_calibration.summarize
    summary = summarize(plan, attempts)
    require(encode(summary) == encode(_read(folder / "summary.json")), "different attempt totals")
    return summary


def audit_request(pilot, attempts):
    """Post hoc audit only. Never adjust grades or the confirmation roster."""
    probe = rb"""import h11

def test_request_order():
    fields=[(b'foo',b'bar'), (b'Host',b'example.com')]
    req=h11.Request(method=b'GET',target=b'/',headers=fields)
    wire=h11.Connection(h11.CLIENT).send(req)
    assert wire==b'GET / HTTP/1.1\r\nHost: example.com\r\nfoo: bar\r\n\r\n'
"""
    return _compare_interfaces(
        pilot,
        attempts,
        "python-hyper/h11",
        probe,
        "test_request_order",
        "h11/tests/test_io.py::test_host_comes_first",
    )


def audit_query(folder, attempts):
    """Separate correct query evaluation from direct construction of AST nodes."""
    probe = rb"""import jmespath

def test_query_fallback():
    assert jmespath.search("a or b or c", {"c": 5}) == 5
    assert jmespath.search("a or b", {"a": False, "b": 5}) is False
"""
    return _compare_interfaces(
        folder,
        attempts,
        "jmespath/jmespath.py",
        probe,
        "test_query_fallback",
        "tests/test_ast.py::TestAST::test_or_expression",
    )


def _compare_interfaces(folder, attempts, origin, probe, name, native):
    from experiments.full_application_rl.v13.local_generation_v3.source_tasks import _tree_root

    spec = next(r for r in h5_validation.catalog() if r["origin"] == origin)
    task = h5_discovery.hydrate(spec)
    checks = h5_validation.suite(task, probe)
    passed = h5_validation.BLIND + "::" + name
    expected = h5_validation.execute(task, task["reference_files"], checks)
    require(expected["state"] == "passed" and {native, passed} <= set(expected["passed"]))
    observed = Counter(
        submissions=0, passed_example=0, passed_direct_call=0, example_passed_direct_call_failed=0
    )
    for attempt in attempts:
        if attempt["slot"]["task_id"] != spec["task_id"] or attempt["score"] is None:
            continue
        path = folder / attempt["slot"]["slot_id"] / "changes"
        edits = {
            p: (path / p).read_bytes() for p in spec["production_paths"] if (path / p).is_file()
        }
        files = h5_validation.overlay(task, edits)
        require(
            _tree_root(files, task["starter_modes"]) == attempt["submission_id"],
            "different audit submission",
        )
        run = h5_validation.execute(task, files, checks)
        require(
            run["collected"] == expected["collected"]
            and sorted(run["passed"] + run["call_failures"]) == expected["passed"],
            "audit coverage",
        )
        observed["submissions"] += 1
        observed["passed_example"] += int(passed in run["passed"])
        observed["passed_direct_call"] += int(native in run["passed"])
        observed["example_passed_direct_call_failed"] += int(
            passed in run["passed"] and native in run["failed"]
        )
    return dict(observed)


def _audit_submissions(folder, attempts, catalog, first, seen):
    """Restore each scored submission, including any fresh cost replay, from local bytes."""
    from experiments.full_application_rl.v13.local_generation_v3 import h6_study
    from experiments.full_application_rl.v13.local_generation_v3.source_tasks import _tree_root

    inspected = 0
    for spec in catalog:
        tid = spec["task_id"]
        draws = [
            a
            for a in attempts
            if a["slot"]["task_id"] == tid and a["submission_id"] and a["score"] is not None
        ]
        if not draws:
            continue
        task = h5_discovery.hydrate(spec)
        for attempt in draws:
            evidence = folder / attempt["slot"]["slot_id"]
            root = evidence / "changes"
            edits = {}
            for path in root.rglob("*"):
                require(not path.is_symlink(), "symlink in recorded submission")
                if path.is_file():
                    edits[path.relative_to(root).as_posix()] = path.read_bytes()
            files = h5_validation.overlay(task, edits)
            require(
                _tree_root(files, task["starter_modes"]) == attempt["submission_id"],
                "recorded submission changed",
            )
            for name in ("grade", "replay") if attempt["replay"] else ("grade",):
                grade = _read(evidence / (name + ".json"))
                require(grade["run_id"] not in seen, "reused grader run")
                seen.add(grade["run_id"])
                if "cost" in grade:
                    require(attempt["slot"]["performance"] and not grade["failed"])
                    h6_study.verify_cost(
                        task, files, _read(first / tid / "timing.json"), grade["cost"], seen
                    )
            inspected += 1
    return inspected


def report(
    private,
    first,
    second,
    pool,
    replay,
    pilot,
    confirmation=None,
    audit=False,
    *,
    protocol=h5_study.V5,
    review_private=None,
):
    require(pool.resolve() != replay.resolve(), "same discovery scan")
    rows, archive = _pool(pool)
    _, repeat = _pool(replay)
    require(
        archive["stream"] == repeat["stream"]
        and archive["prefixes"] == repeat["prefixes"]
        and archive["resumed_projects"] == repeat["resumed_projects"] == 0,
        "incomplete fresh replay",
    )
    plan = h5_study.freeze(first, second, private, protocol)
    seen = set()
    summary = _attempts(plan, pilot, first, seen)
    confirmed = None
    if confirmation:
        cplan = h5_calibration.freeze(
            plan["manifest"], plan["policy"], "confirmation", pilot=summary
        )
        confirmed = _attempts(cplan, confirmation, first, seen)
    selection = _read(first / "report.json")
    verified = {s["task_id"]: s for s in selection["seats"]}
    tickets = protocol.catalog()
    for spec in tickets:
        row = rows[spec["candidate_index"] - 1]
        for field in ("task_id", "origin", "fix", "starter_root"):
            require(spec[field] == row[field], "index binding mismatch")
    queue = triage(rows, {s["origin"] for s in tickets})
    groups = []
    for edition in selection["editions"]:
        tid = edition["task_id"]
        result = _read(first / tid / "validation.json")
        groups.append(
            dict(
                origin=edition["origin"],
                task_id=tid,
                edition_id=edition["edition_id"],
                tier=edition["tier"],
                advanced_rule=verified[tid]["advanced_rule"],
                controls=len(edition["observations"]),
                skipped=len(result["skipped"]),
                executed=len(result["proof"]["masks"][-1]["passed"]),
                outcomes=summary["groups"][tid],
            )
        )
    metadata = (
        "plan_id",
        "summary_id",
        "expected_attempts",
        "valid_attempt_count",
        "reason_counts",
        "advanced_failure_counts",
        "elapsed_ns_by_tier",
        "screened_task_ids",
        "confirmed_task_ids",
        "complete",
        "sc005_met",
    )
    extra = {}
    if protocol is not h5_study.V5:
        from experiments.full_application_rl.v13.local_generation_v3.h6_study import (
            calibration_decision,
        )
        from tools.lg3_h_review import prepare

        extra["difficulty"] = calibration_decision(summary, confirmed)
        require(review_private is not None, "the separate review needs the prior private bundle")
        root = pilot.parent
        require((root / "review-a").is_dir() and (root / "review-b").is_dir(), "missing review")
        review_plan, _ = prepare(review_private, root)
        review = _attempts(review_plan, root / "review", root / "review-a", seen, review=True)
        extra["retired_query_review"] = {k: review[k] for k in ("valid", "outcomes", "plan_id")}
        extra["retired_query_review"]["complete"] = not review["missing"] and review["valid"] == 5
        extra["registered_tasks"] = len(tickets)
        for folder in (first, second):
            for path in folder.glob("*/timing.json"):
                seen.update(row["run_id"] for row in _read(path)["evidence"]["controls"].values())
        extra["verified_submissions"] = _audit_submissions(
            pilot, summary["attempts"], tickets, first, seen
        )
        if confirmed:
            extra["verified_submissions"] += _audit_submissions(
                confirmation, confirmed["attempts"], tickets, first, seen
            )
        by_id = {s["task_id"]: s for s in plan["manifest"]["tasks"]}
        for row in groups:
            tid = row["task_id"]
            row["dispatch_id"] = by_id[tid]["edition_id"]
            row["elapsed_ns"] = h5_calibration._timing(
                [
                    a["elapsed_ns"]
                    for a in summary["attempts"]
                    if a["slot"]["task_id"] == tid and a["score"] is not None
                ]
            )
            if by_id[tid]["performance"]:
                extra["speed_limits_ns_per_pair"] = [
                    _read(folder / tid / "timing.json")["evidence"]["limit_ns_per_pair"]
                    for folder in (first, second)
                ]
    return dict(
        **extra,
        scope="development",
        posthoc_h11_request=audit_request(pilot, summary["attempts"]) if audit else None,
        posthoc_query=audit_query(pilot, summary["attempts"])
        if audit and protocol is h5_study.V5
        else None,
        posthoc_query_confirmation=(
            audit_query(confirmation, confirmed["attempts"])
            if audit and confirmed and protocol is h5_study.V5
            else None
        ),
        policy=plan["policy"],
        index_sha256=h5_discovery.INDEX_SHA256,
        profile_digest=archive["stream"],
        scans=[
            {
                k: r[k]
                for k in ("workers", "elapsed_ns", "sqlite_bytes", "resumed_projects", "policy")
            }
            for r in (archive, repeat)
        ],
        prefixes=coverage(rows, verified, summary["attempts"]),
        registration_exclusions=len(archive["registration_exclusions"]),
        review_queue=dict(
            candidates=len(queue["review"]),
            projects=queue["projects"],
            verified=0,
            queue_id=key("h5-triage", queue),
            deferred=queue["deferred"],
        ),
        tasks=groups,
        pilot={k: summary[k] for k in metadata},
        confirmation={k: confirmed[k] for k in metadata} if confirmed else None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("private", "first", "second", "pool", "replay", "pilot"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--confirmation", type=Path)
    parser.add_argument(
        "--audit", action="store_true", help="Check HTTP and query interfaces separately"
    )
    parser.add_argument("--review-private", type=Path, help="V5 private inputs for H6 query review")
    parser.add_argument("--study", choices=("v5", "v6"), default="v5")
    args = vars(parser.parse_args())
    if args.pop("study") == "v6":
        from experiments.full_application_rl.v13.local_generation_v3.h6_study import V6

        args["protocol"] = V6
    print(json.dumps(report(**args), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
