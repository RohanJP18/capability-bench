"""Private H13 review of one frozen H11 or H12 task. No model calls or ledger edits."""

import argparse
import ast
import json
import os
import re
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    key,
    need,
    require,
    valid_id,
)
from experiments.full_application_rl.v13.local_generation_v3 import h11_store as store
from experiments.full_application_rl.v13.local_generation_v3 import h13_review as review
from tools import lg3_h11 as cli


def _readonly(root):
    path = root / "h11.sqlite3"
    need(path.is_file() and not path.is_symlink(), "missing ledger")
    return closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True))


def _write_starter(task, work):
    require(not work.exists(), "new blind workspace required")
    work.mkdir(mode=0o700, parents=True)
    (work / "request.txt").write_bytes(task["prompt"].encode())
    for path, data in task["starter"].items():
        file = work / "starter" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)


def _read_tree(task, folder):
    require(folder.is_dir() and not folder.is_symlink(), "missing tree")
    code = {}
    size = 0
    for path in folder.rglob("*"):
        require(not path.is_symlink(), "linked input")
        if path.is_dir():
            continue
        name = path.relative_to(folder).as_posix()
        require(path.is_file() and name in task["starter"], "unexpected file")
        size += path.stat().st_size
        require(size <= 16 << 20, "oversized tree")
        code[name] = path.read_bytes()
    return cli.src.submission(task, code)


def _packet(task, work):
    require(
        not work.is_symlink()
        and not (work / "request.txt").is_symlink()
        and (work / "request.txt").read_bytes() == task["prompt"].encode()
        and _read_tree(task, work / "starter") == task["starter"],
        "blind input drift",
    )
    path = work / "review.json"
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= 1 << 20,
        "invalid review",
    )
    plan = json.loads(path.read_bytes(), object_pairs_hook=cli.grade._object)
    require(
        type(plan) is dict
        and type(plan.get("clauses")) is list
        and 1 <= len(plan["clauses"]) <= 32,
        "invalid clauses",
    )
    controls = []
    for i in range(len(plan["clauses"]) + 1):
        code = _read_tree(task, work / (f"mutant-{i}" if i else "solution"))
        controls.append(dict(code=code, receipts=[]))
    return dict(plan=plan, controls=controls)


def _normalized(raw):
    tree = ast.parse(raw)
    for node in ast.walk(tree):
        if (
            isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and ast.get_docstring(node) is not None
        ):
            node.body.pop(0)
    return ast.dump(tree)


def _syntax(task, code):
    """Refuse duplicates with only cosmetic edits. Never import the supplied files."""
    require(task["starter"].keys() == code.keys(), "roster drift")
    changed = {}
    for path, body in code.items():
        original = task["starter"][path]
        if body != original:
            tree = _normalized(body)
            if tree != _normalized(original):
                changed[path] = tree
    return key("h13/implementation", changed)


def _register(seen, receipts):
    for receipt in receipts:
        for field in ("worker", "challenge"):
            identity = (field, receipt[field])
            require(identity not in seen, "reused worker or challenge")
            seen.add(identity)


def _verify(task, checks, base, packet, seen, *, replay, isolated=False):
    require(packet.keys() == {"plan", "controls"}, "bad certificate")
    plan = packet["plan"]
    controls = packet["controls"]
    ids = review.validate(task, plan, base)
    require(len(controls) == 1 + len(plan["clauses"]), "wrong control count")
    syntaxes = {_syntax(task, task[k]) for k in ("starter", "reference")}
    for row in controls:
        code = cli.src.submission(task, row["code"])
        token = _syntax(task, code)
        require(token not in syntaxes, "duplicate control")
        syntaxes.add(token)
    outcomes = []
    for row in controls:
        receipts = row["receipts"]
        summary = cli._grade(
            task,
            "submission",
            row["code"],
            receipts,
            checks["oracle"],
            seen,
            replay=replay,
            isolated=isolated,
        )
        _register(seen, receipts)
        issues = receipts[0]["issues"]
        need(set(summary["witness_nodes"]) == set(issues), "unattributed control failure")
        outcomes.append(issues)
    need(not cli.screen(task, outcomes), "unfair control")
    review.confirm(ids, outcomes[0], outcomes[1:])
    control_draws = [("failed" if issues else "solved", issues) for issues in outcomes]
    results = review.score(task, control_draws, ids)
    require(
        results["requirements"] == [[]] + [[n] for n in range(1, len(controls))],
        "control attribution",
    )
    return ids, results["rewards"]


def _observations(db, name, frozen, tasks, seen, index, recover):
    if recover:
        cli._outage(db, name, frozen, tasks, seen)
    report = cli.evaluate(db, name, frozen, tasks, seen, replay=True, recover=recover)
    outcomes = []
    prefix = "recovery/" if recover else ""
    reasons = []
    guard = None
    for slot, i, _, checks in cli.slots(frozen["config"], tasks):
        raw = store.get(db, name, prefix + "grade/" + slot)
        if "hold" not in raw:
            _register(seen, raw["submission"])
        if i != index:
            continue
        draw = report["tasks"][index]["draws"][len(outcomes)]
        issues = {}
        reason = draw["reason"]
        if draw["status"] == "failed":
            first = raw["submission"][0]
            issues = first["issues"]
            absent = set(checks["oracle"]["api"]) - set(first["api"])
            if any(
                site["type"] == "AttributeError" and site["api"] not in absent
                for site in issues.values()
            ):
                guard = "unattributed_failure"
        elif reason == "grader":
            if cli._interrupted(raw):
                reason = "infrastructure"
            else:
                guard = reason = "unreliable_grade"
        elif reason == "implementation_detail":
            guard = reason
        reasons.append(reason)
        outcomes.append((draw["status"], issues))
    return outcomes, reasons, guard


def _decision(task, draws, ids, guard, reasons):
    result = review.score(task, draws, ids, reason=guard)
    result["draw_reasons"] = [
        reason if status == "unscored" or result["reason"] == "reviewed" else result["reason"]
        for (status, _), reason in zip(draws, reasons, strict=True)
    ]
    return result


def run(args, db):
    stage, name, index, work = args.stage, args.edition, args.task - 1, args.workspace
    frozen = store.get(db, name, "freeze")
    seen = set()
    tasks = cli.verified(db, name, frozen, seen)
    require(0 <= index < len(tasks), "unknown task")
    task, checks = tasks[index]
    for i, slot in enumerate(frozen["admitted"]):
        raw = store.get(db, name, slot)
        for k in ("oracle", "noop", "first"):
            if k in raw:
                _register(seen, raw[k])
        if i == index:
            base = [raw[k][0]["issues"] for k in ("noop", "first") if k in raw]
    if stage == "export":
        _write_starter(task, work)
        return dict(task=task["id"], exported=True)
    guard = cli.screen(task, base)
    if stage == "inspect":
        rows = [site for issues in base for site in review.sites(issues)]
        return dict(
            task=task["id"],
            reason=guard or "review_required",
            sites=list({key("h13/site/v1", row): row for row in rows}.values()),
        )
    if stage in ("score", "audit"):
        draws, reasons, problem = _observations(db, name, frozen, tasks, seen, index, args.recover)
        guard = guard or problem or cli.screen(task, [x[1] for x in draws])
        if stage == "audit":
            return _decision(task, draws, None, guard, reasons)
    authority = key(
        "h13/v1",
        [
            name,
            index,
            task["id"],
            checks["oracle"]["pair_id"],
            checks["noop"]["pair_id"],
            checks.get("chain", {}).get("first", {}).get("pair_id"),
        ],
    )
    vault = work / "evidence"
    require(not vault.is_symlink(), "linked vault")
    if stage == "check":
        need(not guard, "disclosure or private-state defect")
        require(not vault.exists(), "existing evidence")
        packet = _packet(task, work)
        need(shutil.disk_usage(work).free > 512 << 20, "low disk")
        with store.open_db(vault) as ledger:
            try:
                _, validated = _verify(task, checks, base, packet, seen, replay=False)
            except (Hold, Reject, OSError):
                store.put(ledger, authority, "incomplete", packet)
                raise
            pin = store.put(ledger, authority, "certificate", packet)
        return dict(task=task["id"], pin=pin, controls=validated)
    with _readonly(vault) as ledger:
        ledger.execute("BEGIN")
        packet = store.get(ledger, authority, "certificate")
        proof = ledger.execute(
            "SELECT proof FROM records WHERE edition=? AND name='certificate'", (authority,)
        ).fetchone()[0]
        require(proof == args.pin, "unapproved evidence")
    ids, validated = _verify(task, checks, base, packet, seen, replay=True)
    result = _decision(task, draws, ids, guard, reasons)
    return dict(
        result,
        edition=name,
        recovery=args.recover,
        pin=args.pin,
        controls=validated,
        clauses=[clause["quote"] for clause in packet["plan"]["clauses"]],
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("export", "inspect", "check", "audit", "score"))
    parser.add_argument("--root", type=Path, default=cli.DEFAULT)
    parser.add_argument("--edition", default="pilot")
    parser.add_argument("--task", type=int, default=1)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--recover", action="store_true")
    parser.add_argument("--pin")
    args = parser.parse_args(argv)
    require(re.fullmatch("[a-z][a-z0-9-]{0,47}", args.edition), "invalid edition")
    require(args.stage in {"inspect", "audit"} or args.workspace is not None, "workspace required")
    require(not args.recover or args.stage in {"audit", "score"}, "unexpected recovery")
    require(
        valid_id(args.pin) if args.stage == "score" else args.pin is None, "review pin required"
    )
    require(not os.getenv("GITHUB_ACTIONS") or args.stage == "audit", "local evidence only")
    with _readonly(args.root) as db:
        db.execute("BEGIN")
        return run(args, db)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), indent=2, ensure_ascii=True))
    except (Hold, Reject) as exc:
        # Only release known policy reasons. Never echo guest code or host paths.
        message = str(exc)
        if message not in {
            "review pin required",
            "unapproved evidence",
            "missing evidence",
            "missing ledger",
            "blind independence",
            "missing public quote",
            "missing implication review",
            "chain steps must be independently witnessed",
            "unmapped baseline",
            "duplicate control",
            "mutant mismatch",
            "alternative failed",
            "low disk",
            "disclosure or private-state defect",
            "existing evidence",
            "blind input drift",
            "unfair control",
            "sandbox unavailable or timed out",
            "inconsistent physical grades",
        }:
            message = "invalid evidence"
        print(f"H13 stopped because of {message}. No scores issued.")
        raise SystemExit(2) from None
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        KeyError,
        TypeError,
        SyntaxError,
        RecursionError,
    ):
        print("H13 could not verify the evidence. No scores issued.")
        raise SystemExit(2) from None
