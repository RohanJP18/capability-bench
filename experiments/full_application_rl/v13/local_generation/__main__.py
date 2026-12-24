"""LG1 discovery entry point. An unsigned plan never dispatches protected work."""

import argparse
import re
import sqlite3
import subprocess

from . import audit as a
from . import runtime as r
from . import sources as s

OPS = ["baseline", "trace", "generate", "benchmark", "qualify"]


def directory(name):
    s.require(type(name) is str and re.fullmatch("[a-z0-9-]{1,48}", name))
    return s.regular(s.regular(s.ROOT) / s.safe(name))


def make_plan(items, operations, workers):
    return dict(
        schema="lg1",
        profile="discovery",
        producer=s.key("producer", a.producer()),
        seed=13,
        workers=workers,
        sources=items,
        operations=operations,
        private=None,
        grants=None,
        role_map=None,
    )


def validate_plan(plan, lock, profile):
    s.require(profile in ("discovery", "scored") and plan.get("profile") == profile)
    s.require(s.key("input", plan) == lock, "input lock mismatch")
    s.require(
        set(plan)
        == set(
            "schema profile producer seed workers sources operations "
            "private grants role_map".split()
        )
    )
    s.require(
        plan["schema"] == "lg1"
        and plan["seed"] == 13
        and plan["producer"] == s.key("producer", a.producer())
    )
    s.require(type(plan["workers"]) is int and plan["workers"] in (1, 2))
    ops = plan["operations"]
    s.require(ops and ops[0] == "baseline" and ops == [x for x in OPS if x in ops])
    s.require("generate" not in ops or "trace" in ops)
    if profile == "scored":
        s.require(ops == OPS)
        raise a.Incomplete("independent registry and audited stage 8 custody root unavailable")
    s.require(
        all(plan[k] is None for k in ("private", "grants", "role_map")) and "qualify" not in ops
    )
    s.require(
        plan["sources"] and len({p["origin"] for p in plan["sources"]}) == len(plan["sources"])
    )
    for p in plan["sources"]:
        q = p.copy()
        s.require(s.HEX.fullmatch(q.pop("approval")) and q in s.OPEN)


def native(db, x, **kwargs):
    files, req = r.request(x, **kwargs)
    job = db.intent("native", req)
    value = r.run(files, req)
    d = value["data"]
    ok = d["code"] in (0, 1) and not d["error"]
    db.end(job, value, "observed" if ok else "infra")
    if not ok:
        raise a.Incomplete("incomplete runtime")
    return value


def check(root, plan):
    ops = plan["operations"]
    with a.Ledger(root, plan) as db:
        j = db.intent("capacity", {})
        version, ram, cpu = (
            subprocess.check_output(
                [
                    r.sandbox.DOCKER,
                    "info",
                    "--format",
                    "{{.ServerVersion}} {{.MemTotal}} {{.NCPU}}",
                ],
                timeout=15,
            )
            .decode()
            .split()
        )
        db.end(j, dict(version=version, ram=int(ram), cpu=int(cpu), host=a.benchmark.detect(root)))
        if int(ram) < 1024 * a.M:
            raise a.Incomplete("insufficient Docker memory")
        inputs = []
        seen = set()
        for p in plan["sources"]:
            j = db.intent("source", p)
            x = s.intake(p)
            s.require(not seen.intersection(x.ancestry), "shared family")
            seen.update(x.ancestry)
            db.end(j, x.record)
            inputs.append(x)
        jobs = []
        summary = {}
        for x in inputs:
            origin = x.record["plan"]["origin"]
            first = native(db, x, repeat=0, marker=True)
            second = native(db, x, repeat=1)
            if not r.healthy(first, second):
                raise a.Incomplete("baseline drift or failure")
            item = dict(nodes=len(first["data"]["nodes"]))
            summary[origin] = item
            if "trace" in ops:
                traced = native(db, x, trace=True)
                data = traced["data"]
                if data["rows"] != first["data"]["rows"]:
                    raise a.Incomplete("trace drifted")
                item["trace_status"] = "overflow" if data["trace"]["overflow"] else "complete"
                item["lines"] = len(data["trace"]["lines"])
                if "generate" in ops:
                    job = db.intent("generate", dict(source=x.id))
                    from collections import Counter

                    group = a.register(x, first, traced)
                    db.end(job, group)
                    outcomes = Counter()
                    for candidate, binding in zip(
                        group["candidates"], group["bindings"], strict=True
                    ):
                        if binding["blocked"]:
                            outcomes[binding["blocked"]] += 1
                            continue
                        trials = []
                        for rep in (0, 1):
                            files, q = r.request(x, repeat=rep, edits=candidate["edits"])
                            j = db.intent("native", q)
                            result = r.run(files, q)
                            db.end(j, result)
                            trials.append(result)
                        result = a.paired_result(x, first, candidate, binding, trials)
                        db.end(db.intent("intervention", binding), result)
                        outcomes[result[0]] += 1
                    item.update(
                        history_leads=len(group["history"]["leads"]),
                        static_trees=len(
                            {z["starter"] for z in group["overlays"] if "starter" in z}
                        ),
                        reconstructions={},
                        nominations=len(group["candidates"]),
                        outcomes=dict(outcomes),
                    )
            jobs.extend(
                (origin + "/" + n, b)
                for n, b in x.files.items()
                if s.production(n, x.record["plan"]["roots"])
            )
        if "generate" in ops:
            for p in a.registrations(summary):
                j = db.intent("historical_source", p)
                src = s.intake(p)
                db.end(j, src.record)
                trials = [
                    native(db, src, repeat=i, history=old) for old in (False, True) for i in (0, 1)
                ]
                j = db.intent("historical_screen", dict(source=src.id))
                actual = a.history_result(src, trials)
                db.end(j, actual)
                summary[p["origin"]]["reconstructions"][p["revision"]] = actual["status"]
        if "benchmark" in ops:
            a.schedule(jobs, db, plan["workers"])
        db.end(db.intent("summary", {}), summary)
        return db.seal()


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    cmds = p.add_subparsers(dest="cmd", required=True)
    c = cmds.add_parser("prepare")
    c.add_argument("--input", required=True)
    c.add_argument(
        "--family", action="append", choices=[v["origin"] for v in s.OPEN], required=True
    )
    c.add_argument("--operation", choices=["baseline", "trace", "generate"], default="baseline")
    c.add_argument("--workers", type=int, choices=[1, 2], default=1)
    c.add_argument("--benchmark", action="store_true")
    for name in ("check", "verify"):
        c = cmds.add_parser(name)
        c.add_argument("--run", required=True)
        if name == "check":
            c.add_argument("--profile", choices=["discovery", "scored"], required=True)
            c.add_argument("--input", required=True)
            c.add_argument("--input-lock", required=True)
        else:
            c.add_argument("--lock", required=True)
        for opt in ("custody", "custody-lock", "grants-lock", "roles-lock"):
            c.add_argument("--" + opt)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.cmd == "prepare":
            root = s.regular(directory("intake") / directory(args.input).name)
            sources = [s.prepare(p) for p in s.OPEN if p["origin"] in args.family]
            ops = OPS[: OPS.index(args.operation) + 1] + (["benchmark"] if args.benchmark else [])
            plan = make_plan(sources, ops, args.workers)
            root.mkdir(exist_ok=False, parents=True)
            a.write(root / "input.json", plan)
            print(s.key("input", plan))
            return 0
        root = directory(args.run)
        if args.cmd == "check":
            entry = s.regular(directory("intake") / directory(args.input).name)
            plan = a.read(entry / "input.json")
            validate_plan(plan, args.input_lock, args.profile)
            s.require(not any((args.custody, args.custody_lock, args.grants_lock, args.roles_lock)))
            print(check(root, plan))
        else:
            plan = a.read(root / "input.json")
            s.require(plan.get("schema") == "lg1", "use the dedicated archived diagnostic reader")
            result = a.verify(root, args.lock)
            if plan.get("profile") == "scored":
                raise a.Incomplete("scored custody unavailable")
            if plan.get("schema") == "lg1":
                validate_plan(plan, s.key("input", plan), "discovery")
            print(s.encode(result).decode())
        return 0
    except (a.Incomplete, OSError, subprocess.SubprocessError, r.sandbox.InfrastructureError) as e:
        print("HOLD", type(e).__name__)
        return 2
    except (TypeError, KeyError, ValueError, sqlite3.Error) as e:
        print("REJECT", type(e).__name__)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
