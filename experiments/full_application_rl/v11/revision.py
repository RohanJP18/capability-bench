"""Candidate grade revision 2. Original study outcomes are never overwritten."""

import json
import random
import sys
import time
from collections import Counter

from .. import catalog, evidence, sandbox
from ..core import digest
from ..replay import require
from ..store import Ledger
from . import calibrate as c
from . import contracts, qualify, scoring, tasks
from . import submission as s
from .journal import Journal

ROOT = s.ROOT / "revision2"
VERSION = "repair.grade.2"


def panel(index):
    t = tasks.build(index)
    q = list(t["cases"])
    y = list(t["expected"])
    challenge, answers = contracts.challenge(t["semantic"])
    q.extend(challenge)
    y.extend(answers)
    rng = random.Random(f"gate2/{t['semantic']}")
    for size in range(65):
        for sign in (-1, 1):
            xs = [rng.randrange(-9, 10) for _ in range(size)]
            if size:
                xs[0] = 9 * sign
            x = dict(events=xs)
            q.append(x)
            y.append(contracts.answer(t["semantic"], x))
    return dict(t, id=t["id"] + "-g2", cases=q, expected=y, grade_version=VERSION)


def accept(outcomes, expected):
    if (
        not expected
        or len(outcomes) != expected
        or len(set(r[0] for r in outcomes)) != expected
        or any(x not in (0, 1) or y not in (0, 1) for _, x, y in outcomes)
    ):
        raise ValueError("incomplete controls")
    return all(x == y for _, x, y in outcomes)


def controls(index):
    t = tasks.build(index)
    programs = qualify.programs(t)
    programs["length-six"] = qualify._stress(t)["primary"][0]
    for name, files in programs.items():
        yield name, files, int(name in {"reference", "rewrite", "alternate"})


def positives():
    lock = json.loads((c.OUT / "lock.json").read_bytes())
    with Journal(c.OUT / "samples.sqlite") as samples, evidence.Archive(c.OUT / "grades") as db:
        for j in lock["jobs"]:
            if samples.state(j["name"]) == "dead":
                continue
            scoring.lock_check(j, lock)
            for row in samples.get(j["name"])["rows"]:
                name, cfg = scoring.claim(j, row, digest(lock))
                evidence.config(db, name, cfg)
                score = db.get(name)["primary"]
                if score["official"] != 1:
                    continue
                _, files, status = scoring.workspace(j, row)
                require(status == "submitted" and digest(files) == score["snapshot"], "workspace")
                yield j["index"], name, files


def jobs():
    positive = list(positives())
    for i in range(36):
        t = panel(i)
        for kind, files, expected in controls(i):
            yield f"{i:02}-{kind}", t, files, expected
        for index, k, f in positive:
            if index == i:
                yield "positive-" + k, t, f, None


def config(case):
    _, t, files, expected = case
    return dict(key=s.key(t, VERSION, files), expected=expected, version=VERSION)


def execute(case):
    _, t, files, _ = case
    return s.grade(t, VERSION, files, "submitted")


def audit(db):
    seen = set()
    matrix = []
    checked = []
    evidence_keys = {}
    categories = Counter()
    issues = []
    for case in jobs():
        name, t, files, expected = case
        cfg = config(case)
        evidence.config(db, name, cfg)
        record = db.get(name)
        grade = record["grade"]
        vote = grade["official"]
        require(
            grade["contract_key"] == cfg["key"]
            and grade["snapshot"] == digest(files)
            and vote == grade["semantic"] == grade["verdict"]["reward"]
            and vote in (0, 1),
            "wrong grade identity or incomplete execution",
        )
        from .analysis import verify_grade

        verify_grade(t, files, VERSION, "submitted", grade)
        flags = grade["verdict"].get("cases")
        require(
            grade["verdict"]["exit"] == 0
            and flags is not None
            and len(flags) == len(t["cases"])
            and vote == int(all(flags)),
            "control must execute on the entire panel",
        )
        if expected is None:
            checked.append((name, vote))
        else:
            categories[name[3:]] += 1
            if vote != expected:
                issues.append(name)
            matrix.append((name, expected, vote))
        require(name not in seen, "duplicate")
        seen.add(name)
        evidence_keys[name] = digest(record)
    require(seen == {x[0] for x in db.db.execute("select name from runs")}, "extra receipts")
    return dict(
        version=VERSION,
        controls=len(matrix),
        valid=sum(x[1] for x in matrix),
        invalid=sum(1 - x[1] for x in matrix),
        accepted=accept(matrix, 36 * 9) and all(v for _, v in checked),
        issues=issues,
        positive_checks=len(checked),
        positive_failures=[k for k, v in checked if not v],
        categories=dict(categories),
        seal=digest(evidence_keys),
        seconds=db.db.execute("select max(finished)-min(started) from runs").fetchone()[0],
    )


def run():
    sandbox.ROOT = ROOT
    start = time.monotonic()
    with Ledger(ROOT) as db:

        def claims():
            for case in jobs():
                if db.get(case[0]) is None:
                    db.start(case[0], config(case))
                    yield case

        pending = []

        def stream():
            for case in claims():
                pending.append(case[0])
                yield case

        for idx, value, elapsed in catalog.stream(4, stream(), execute):
            db.finish(pending[idx], dict(grade=value, seconds=elapsed))
            if (idx + 1) % 40 == 0:
                print(idx + 1, "graded", round(time.monotonic() - start, 1), flush=True)
        result = audit(db)
        c.persist(ROOT / "report.json", result)
        print(result)


if __name__ == "__main__":
    if "--audit" in sys.argv:
        with evidence.Archive(ROOT) as archive:
            require(
                audit(archive) == json.loads((ROOT / "report.json").read_bytes()), "report changed"
            )
    else:
        run()
