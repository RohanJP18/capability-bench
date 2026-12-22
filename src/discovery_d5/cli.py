"""Local readiness, explicit new authorization, existing scheduler and independent analysis."""

import argparse
import asyncio
import json
import sqlite3
import time
from contextlib import closing

from capability_bench.evaluation.adapters import Failure, Responses
from capability_bench.evaluation.campaign import authorization
from capability_bench.evaluation.transport import AuthorizedPost, access

from .policy import (
    BASE,
    BUDGET,
    CONFIRM,
    CORE,
    HISTORY,
    MAX_UNIT,
    STAGE_CAP,
    TOTAL,
    WORST,
    DiscoveryCampaign,
    N,
    approvals,
    inspect,
    prepare,
    r,
    register,
    stage_limits,
)
from .reporting import observations, progress, reader, report
from .tasks import NAME, STAGE


def paths():
    return r.HOME / "campaign.sqlite3", r.directory(NAME) / "live.sqlite3"


def readiness(campaign, location, prepared):
    b, pricing, _, spec = prepared
    record = inspect(campaign, spec)
    reg, paid = approvals(spec)
    if (campaign.parent / r.D4_NAME / "live.sqlite3").exists():
        raise ValueError("D4 ran")
    if not location.exists() and record["attempted"]:
        raise ValueError("Review missing experiment")
    return dict(
        record,
        manifest=spec.manifest,
        history=HISTORY,
        source=spec.source,
        protocol=spec.protocol,
        policy=spec.policy,
        registration=reg,
        paid=paid,
        plan=r.estimate(b, pricing),
        total_limit=TOTAL,
        budget=BUDGET,
        core=CORE,
        dispatch_cap=STAGE_CAP,
        reserve=CONFIRM * MAX_UNIT,
        shortfall=BASE + WORST + CONFIRM * MAX_UNIT - BUDGET,
        existing=location.exists(),
    )


async def launch(campaign, path, prepared, approval, resume):
    batch, prices, protocol, spec = prepared
    if approval != approvals(spec)[1]:
        raise ValueError("Wrong execution approval")
    info = readiness(campaign, path, prepared)
    if not info["registered"] or info["completed"] or info["existing"] != resume:
        raise ValueError("Wrong experiment state")
    if json.loads((campaign.parent / "access.json").read_bytes()) != {
        "models": list(r.IDS),
        "binding": spec.policy,
    }:
        raise ValueError("Prior receipt required")
    with closing(DiscoveryCampaign(campaign, authorization(prices), spec, approval)) as shared:
        shared.start(
            STAGE,
            spec.protocol,
            manifest=spec.manifest,
            planned=list(batch.jobs(prices.models, protocol)),
            protocol=protocol,
        )
        prefix = shared.check_prefix()
        if prefix != info["attempted"] or path.exists() != resume:
            raise ValueError("Concurrent change")
        if resume:
            observations(path, *prepared, shared.checked_calls())
            if prefix == N or not shared.can_schedule(prefix):
                raise ValueError("No admissible remaining group")
        elif path.parent.exists():
            raise ValueError("Existing output path")
        # No inference until fresh exact model metadata checks have passed.
        await access()
        if not resume:
            path.parent.mkdir()
        stats = await r.evaluate(
            None,
            path,
            prices.models,
            stage_limits(),
            batch=batch,
            client=Responses(AuthorizedPost(shared, prices)),
            experiment=NAME,
            campaign=shared,
            source=spec.source,
        )
        if stats["unexecuted"] or stats["state"][2] or shared.budget_stop:
            print(
                json.dumps(
                    dict(
                        status="incomplete",
                        budget_stop=shared.budget_stop,
                        stats=stats,
                        automatic_retry_allowed=False,
                    )
                )
            )
            raise SystemExit(2)
        checked = observations(path, *prepared, shared.checked_calls())
        if len(checked) != N:
            raise ValueError("Incomplete evidence")
        shared.complete()
        return dict(stats=stats, campaign=shared.state())


async def launch_tail(plan, approval, resume=False):
    from . import continuation as ct

    batch, prices, _, spec = plan
    campaign, _, path = ct.paths()
    ct.require(approval == ct.approvals(spec)[1], "Wrong execution approval")
    ct.require(
        json.loads((campaign.parent / "access.json").read_bytes())
        == {"models": list(r.IDS), "binding": spec.policy},
        "Invalid receipt",
    )
    with closing(ct.TailCampaign(authorization(prices), plan, approval)) as shared:
        shared.verify_start(resume)
        await access()
        if not resume:
            path.parent.mkdir()
        stats = await r.evaluate(
            None,
            path,
            prices.models,
            ct.tail_limits(),
            batch=batch,
            client=Responses(ct.TailPost(shared, prices)),
            experiment=ct.NAME,
            campaign=shared,
            source=spec.source,
        )
        outcome = dict(
            stats=stats,
            campaign=shared.state(),
            excluded=len(shared.excluded),
            budget_stop=shared.budget_stop,
            automatic_retry_allowed=False,
        )
        if stats["unexecuted"] or stats["state"][2] or shared.state()[2] or shared.budget_stop:
            print(json.dumps(dict(outcome, status="incomplete")))
            raise SystemExit(2)
        with r._snapshot(path) as db:
            checked = ct.validate_tail(shared.db, db, path, plan)
            ct.require(len(checked) == ct.COUNT, "Incomplete evidence")
            shared.complete()
        return outcome


def successor(args):
    from . import continuation as ct
    from . import reporting as rep

    if args.op == "review-v2":
        return ct.review()
    if args.op in ("recover-v2", "launch-v2", "resume-v2"):
        ct.require(args.execute and args.approve, "Explicit approval required")
        if args.op == "recover-v2":
            return ct.register(args.approve)
        return asyncio.run(launch_tail(ct.prepare(), args.approve, args.op == "resume-v2"))
    campaign, old, path = ct.paths()
    plan = ct.prepare()
    if args.op == "progress-v2":
        while True:
            with closing(reader(campaign)) as db:
                active = ct.binding(db, plan[-1])
                halted = db.execute("select halt from policy").fetchone()[0]
                rows = ct.calls(db)
                acknowledgments = ct.resolution_rows(db, ct.STAGE)
            out = progress(
                path, plan[2], offset=4, previous=ct.INITIAL, projected=bool(acknowledgments)
            )
            out.update(
                v1_scored=3,
                v1_excluded=1,
                physical_total=97 + len(rows),
                acknowledged=len(acknowledgments),
                closed=active,
                campaign_usd=(ct.p.BASE + ct.INITIAL + sum(x[4] for x in rows)) / 1e9,
                campaign_halt=halted,
            )
            if not args.watch or not out["remaining"] or active or halted or out.get("halt"):
                return out
            print(json.dumps(out), flush=True)
            time.sleep(30)
    with r._snapshot(campaign) as db, r._snapshot(old) as exp:
        first = ct.check_original(exp, old, ct.calls(db, STAGE))
        with r._snapshot(path) as dest:
            tail = ct.validate_tail(db, dest, path, plan, allow_halt=True)
        status = db.execute("select halt from policy").fetchone()[0]
        result = report(path, plan, ct.calls(db))
        return dict(
            v1=dict(protocol=ct.ORIGINAL, observations=first, totals=rep.summary(first)),
            v2=dict(result, protocol=plan[-1].protocol),
            campaign_halt=status,
            combined_descriptive=rep.summary(first + tail),
            original_planned=N,
            unexecuted=ct.COUNT - len(tail),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "op",
        choices=[
            "check",
            "register",
            "launch",
            "resume",
            "progress",
            "analyze",
            "review-v2",
            "recover-v2",
            "launch-v2",
            "resume-v2",
            "progress-v2",
            "analyze-v2",
        ],
    )
    parser.add_argument("--approve")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    if args.op.endswith("-v2"):
        print(json.dumps(successor(args), sort_keys=True, allow_nan=False))
        return
    campaign, path = paths()
    prepared = prepare()
    spec = prepared[-1]
    if args.op in ("register", "launch", "resume"):
        if not args.execute or not args.approve:
            raise ValueError("Explicit approval required")
        if args.op == "register":
            out = register(
                campaign,
                spec,
                args.approve,
                campaign.parent / "campaign.before-discovery-d5-v1.sqlite3",
            )
        else:
            out = asyncio.run(launch(campaign, path, prepared, args.approve, args.op == "resume"))
    elif args.op == "check":
        out = readiness(campaign, path, prepared)
    elif args.op == "progress":
        while True:
            out = progress(path, prepared[2])
            if not args.watch or not out["remaining"] or out.get("halt"):
                break
            print(json.dumps(out), flush=True)
            time.sleep(30)
    else:
        with closing(reader(campaign)) as db:
            calls = db.execute(
                "SELECT * FROM calls WHERE stage=? ORDER BY rowid", (STAGE,)
            ).fetchall()
        out = report(path, prepared, calls)
    print(json.dumps(out, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except Failure as exc:
        raise SystemExit(
            json.dumps(dict(diagnostic=exc.diagnostic, automatic_retry_allowed=False))
        ) from None
    except (ValueError, KeyError, TypeError, sqlite3.Error, OSError, ExceptionGroup) as exc:
        raise SystemExit(
            f"Stopped ({type(exc).__name__}). Inspect evidence. No automatic retry."
        ) from None
