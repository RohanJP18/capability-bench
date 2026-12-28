"""H10 public-intent experiment. The rehearsal can never dispatch a solver."""

import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path

from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    digest,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3 import h10_checks as checks
from experiments.full_application_rl.v13.local_generation_v3 import h10_contracts as contracts
from experiments.full_application_rl.v13.local_generation_v3 import h10_examples as examples
from experiments.full_application_rl.v13.local_generation_v3 import h10_intent as intent
from experiments.full_application_rl.v13.local_generation_v3 import h10_proof as proof
from experiments.full_application_rl.v13.local_generation_v3 import h10_validation as validation
from experiments.full_application_rl.v13.local_generation_v3.h9_history import identity
from tools import lg3_h9 as h9
from tools import lg3_h10_author as author
from tools import lg3_h10_sources as src


def producer():
    files = [
        *Path(proof.__file__).parent.glob("h10_*.py"),
        *Path(__file__).parent.glob("lg3_h10*.py"),
    ]
    return identity(
        "h10/producer", [h9.producer(), {p.name: digest(p.read_bytes()) for p in files}]
    )


def cohort(scan, rehearsal, prior):
    examples = [x for x in scan["leads"] if x["child"] == src.EXAMPLE]
    require(len(examples) == 1, "example changed")
    excluded = {x["lineage"] for x in scan["leads"] if x["child"] in prior}
    excluded.add(examples[0]["lineage"])
    rows = examples if rehearsal else [x for x in scan["leads"] if x["lineage"] not in excluded]
    return dict(
        scan,
        leads=rows,
        capacity=h9.selection.capacity(rows),
        exclusions=sorted(excluded),
        excluded=len(scan["leads"]) - len(rows),
    )


def verify_plan(plan, name):
    require(
        plan.get("producer") == producer()
        and plan.get("id")
        == identity("h10/edition", [name, {k: v for k, v in plan.items() if k != "id"}]),
        "changed implementation or plan",
    )
    require(plan["profile"] == h9.h5_study.POLICY, "changed solver policy")


def enroll(db, rehearsal, policy):
    reg, base = src.base()
    config = h9.policy_config(policy)
    require(
        config["history"] == 200
        and (not rehearsal or (not config["live_trials"] and not config["builder_attempts"])),
        "invalid edition policy",
    )
    db.limit = config["limit_bytes"]
    need(h9.shutil.disk_usage(db.root).free > db.limit + (256 << 20), "disk reservation")
    with src.reader(src.ARCHIVE) as conn:
        if rehearsal:
            row = next(r for r in base["leads"] if r["child"] == src.EXAMPLE)
            archive = src.read(conn, row)[2]
        else:
            archive = src.completed(conn, "archive")["id"]
    past = h9._past(db.root)
    registry = reg["registration"]
    params = dict(
        producer=producer(),
        parent=src.REG_ID,
        scan=src.SCAN_ID,
        archive=archive,
        mode="rehearsal" if rehearsal else "development",
        profile=reg["profile"],
        image=h9.sandbox.image_id(),
        policy=config,
        registration=registry,
        exposures=dict(prior=past, h9=reg["exposures"], example=src.EXAMPLE),
    )
    require(params["image"] == reg["image"], "different image")

    def make():
        plan = dict(params, created_ns=time.time_ns())
        return dict(plan, id=identity("h10/edition", [db.root.name, plan]))

    return db.perform("registration", "v1", params, make)


def _changed(row):
    path = h9.history.repo(src.catalog()[row["origin"]])
    before, after = h9.history._read_change(path, row["changes"], row["roots"])
    return dict(
        starter=before,
        reference=after,
        docs={k: v for k, v in after.items() if h9.history.is_doc(k)},
    )


def _inputs(row, pack, packet):
    msg, records, source = packet
    public = intent.collect(row, pack, message=msg, records=records)
    require(len(public["apis"]) >= 2 and public["modules"], "insufficient public surface")
    queries = examples.oracle_requests(public)
    route = "examples"
    if not queries:
        queries = contracts.oracle_requests(public, pack)
        route = "contracts"
    direct = examples.proposals(public)
    if not queries and direct:
        route = "documented"
    if not queries and not direct:
        direct = author.proposals(public, pack)
        route = "protocol"
    return dict(source=source, intent=public, queries=queries, route=route, direct=direct)


class Campaign(h9.Campaign):
    def save(self, kind, slot, result):
        req = dict(edition=self.plan["id"], value=identity("h10/record", result))
        saved = self.effect(kind, slot, req, lambda: result)
        require(saved == result, "reconstructed result differs")
        return saved

    def screen(self):
        reg, base = src.base()
        require(reg["registration"] == self.plan["registration"], "changed registration")
        practice = self.plan["mode"] == "rehearsal"
        scan = cohort(base, practice, self.plan["exposures"]["prior"])
        with src.reader(src.ARCHIVE) as conn:
            if practice:
                require(
                    src.read(conn, scan["leads"][0])[2] == self.plan["archive"],
                    "changed practice data",
                )
            else:
                ids = [src.completed(conn, "request", r["id"])["id"] for r in base["leads"]]
                require(
                    self.plan["archive"]
                    == identity("h10/archive", ids)
                    == src.completed(conn, "archive")["id"],
                    "changed source archive",
                )
            for row in scan["leads"]:
                if not self.replay and self.db.read("intent", row["id"]):
                    h9.fetch(self.db, "intent", row["id"])
                    continue
                packet = src.read(conn, row)
                try:
                    data = _inputs(row, _changed(row), packet)
                    if not data["queries"] and not data["direct"]:
                        data["reason"] = "no supported composition"
                except (ValueError, RecursionError, SyntaxError, OverflowError) as exc:
                    data = dict(reason=str(exc)[:128] or "unsupported source")
                self.save("intent", row["id"], data)
        return self.save("scan", "v1", scan)

    def draft(self, row):
        entry = h9.fetch(self.db, "intent", row["id"])
        if entry.get("reason"):
            raise Reject(entry["reason"])
        raw = super().pack(row)
        with src.reader(src.ARCHIVE) as conn:
            packet = src.read(conn, row)
        require(_inputs(row, raw, packet) == entry, "source projection drift")
        public = entry["intent"]
        variants = []
        answers = {}
        if entry["queries"]:
            qq = entry["queries"]
            baseline = self.pair(row, "oracle", raw["reference"], proof.probes(qq))
            answers = proof.answers(qq, baseline, h9.guest.verify_pair)
            if entry["route"] == "contracts":
                variants = contracts.synthesize(public, raw, answers)
            else:
                variants = examples.synthesize(public, answers)
        variants = [*variants, *entry["direct"]][:8]
        require(variants, "no supported generated cases")
        # Freeze first syntactically admissible scenario before any partial grades.
        compiled = checks.compile_checks(public, variants[0])
        evidence = dict(
            request=entry["source"],
            intent=public["id"],
            has_example=any(s["kind"] in ("doctest", "example") for s in public["sources"]),
            route=entry["route"],
            queries=identity("h10/answers", answers),
            proposal=variants[0],
        )

        def grade(name, code, suite):
            return self.pair(row, name, code, suite)

        task = validation.build(
            row, raw, compiled, pair=grade, verify=h9.guest.verify_pair, evidence=evidence
        )
        return task

    def pack(self, row):
        pack = super().pack(row)
        task = h9.fetch(self.db, "draft", row["id"])["task"]
        entry = h9.fetch(self.db, "intent", row["id"])
        compiled = checks.compile_checks(entry["intent"], task["evidence"]["proposal"])
        require(
            validation.ticket(compiled, has_example=task["evidence"]["has_example"])
            == task["ticket"],
            "changed public projection",
        )
        pack["reference_suite"] = validation.common_suite(pack, compiled)
        return pack

    def qualify(self, scan, summary):
        need(self.plan["mode"] == "development", "rehearsal cannot qualify")
        return super().qualify(scan, summary)

    def qualify_one(self, row):
        task = h9.fetch(self.db, "draft", row["id"])["task"]
        require(task["primary"] in h9.controls.CATEGORIES, "no observed category")
        require(all(v["lines"] for v in task["checks"].values()), "unmapped regression")
        pack = self.pack(row)
        reference = self.pair(row, "reference", pack["reference"], pack["reference_suite"])
        fixed = h9.guest.verify_pair(reference)
        require(
            [x["receipt"] for x in reference] == task["controls"]["reference"], "changed reference"
        )
        blind, run = self.solve(task["id"], task, pack, row["roots"], builder=True)
        require(run["terminal"] == "submitted", "incomplete blind build")
        blind_id = proof.distinct_solution(pack, blind)
        grades = self.pair(row, "blind", blind, pack["reference_suite"])
        h9.guest.verify_pair(grades, expected=fixed)
        controls = dict(task["controls"], blind=[r["receipt"] for r in grades])
        evidence = identity("h10/eligibility", [task, controls, run, blind_id])
        review, signature = self.review("construction", task["id"], evidence)
        require(
            review.get("verdict") == review.get("clause_implication") == "accept",
            "public behavior unresolved",
        )
        return dict(
            id=task["id"],
            family=row["family"],
            repository=row["origin"],
            lineage=row["lineage"],
            primary=task["primary"],
            exposed=False,
            view=task["view"],
            prompt=digest(task["ticket"]["prompt"].encode()),
            suite=task["suite"],
            runtime=h9.trials.runtime_id(fixed),
            image=fixed["image"],
            starter=task["starter"],
            reference=task["reference"],
            blind=blind_id,
            eligibility=identity("h10/authorized", [evidence, signature]),
            reviewer=review["reviewer"],
            builder=run["session"],
            controls=controls,
            checks=task["checks"],
            preserved=task["preserved"],
            skips=task["skips"],
        )


def report(db):
    result = h9.brief(db)
    result.pop("census", None)
    result.pop("scan_losses", None)
    if db.read("registration", "v1"):
        result["mode"] = h9.fetch(db, "registration")["mode"]
    if db.read("scan", "v1"):
        result["excluded"] = h9.fetch(db, "scan")["excluded"]
    screens = [j["result"] for j in db.entries("intent") if j["state"] == "complete"]
    result["screen"] = dict(Counter(v.get("reason", v.get("route", "missing")) for v in screens))
    result["with_public_evidence"] = sum("intent" in v for v in screens)
    result["with_linked_prose"] = sum(
        any(s["kind"] in ("pr", "issue") for s in v.get("intent", {}).get("sources", []))
        for v in screens
    )
    result["observed_categories"] = dict(
        Counter(
            j["result"]["task"]["primary"] or "unclassified"
            for j in db.entries("draft")
            if j["state"] == "complete" and "task" in j["result"]
        )
    )
    return result


def inspect(db, plan):
    need(plan["mode"] == "rehearsal", "no access to pending live tasks")
    admitted = h9.fetch(db, "construction")["admitted"]
    need(admitted, "no reconstructed example")
    task = h9.fetch(db, "draft", admitted[0])["task"]
    return dict(prompt=task["ticket"]["prompt"], id=task["id"], demo=True, eligible=False)


def operate(db, args):
    stage = args.command
    if stage == "preflight":
        config = json.loads(args.policy.read_bytes()) if args.policy else {}
        enroll(db, args.rehearsal, config)
        return report(db)
    if stage == "report":
        return report(db)
    plan = h9.fetch(db, "registration")
    verify_plan(plan, db.root.name)
    if stage == "inspect":
        return inspect(db, plan)
    replay = stage == "replay"
    db.limit = plan["policy"]["limit_bytes"]
    if not replay:
        need(plan["image"] == h9.sandbox.image_id(), "guest image changed")
    actor = Campaign(db, plan, replay=replay, live=args.live)
    if replay and not db.read("scan", "v1"):
        raise Hold("no discovery record")
    scan = actor.screen() if stage == "discover" or replay else h9.fetch(db, "scan")
    if stage == "discover":
        return report(db)
    if stage == "construct" or (replay and db.read("construction", "v1")):
        actor.construct(scan)
    if stage == "construct":
        return report(db)

    def stop():
        return dict(report(db), dispatches=0, replay="matched")

    if replay and not db.read("roster", "v1"):
        return stop()
    summary = h9.fetch(db, "construction")
    if not replay and not db.read("roster", "v1"):
        require(
            not set(h9._past(db.root)) - set(plan["exposures"]["prior"]), "new external exposure"
        )
    roster = (
        actor.qualify(scan, summary) if stage == "qualify" or replay else h9.fetch(db, "roster")
    )
    if stage == "qualify":
        return report(db)
    frozen = actor.schedule(roster)
    if stage == "freeze" and not db.read("freeze", "v1"):
        require(not set(roster["history"]).intersection(h9._past(db.root)), "prior roster overlap")
        h9.reserve(actor)
        check = Campaign(db, plan, replay=True)
        refreshed = check.screen()
        require(check.qualify(refreshed, check.construct(refreshed)) == roster, "selection drift")
        actor.save("freeze", "v1", frozen)
    if replay and not db.read("freeze", "v1"):
        return stop()
    require(frozen == h9.fetch(db, "freeze"), "different assignment manifest")
    if stage == "freeze":
        return report(db)
    if replay and not db.read("evaluation", "v1"):
        return stop()
    if not replay:
        need(args.live and args.freeze_id == frozen["id"], "explicit trial authorization required")
    ledger = actor.measure(frozen, roster, scan)
    actor.save("evaluation", "v1", ledger)
    sealed = actor.audits(ledger)
    actor.save("sealed", "v1", sealed)
    if not replay:
        return report(db)
    decision = h9.trials.replay(
        sealed, rebuild=lambda: (roster["roster"], frozen["config"]), mode="live"
    )
    db.perform("decision", "v1", dict(root=sealed["root"]), lambda: decision)
    require(h9.fetch(db, "decision") == decision, "decision drift")
    return stop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=h9.COMMANDS)
    parser.add_argument("--edition", required=True)
    parser.add_argument("--rehearsal", action="store_true")
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--freeze-id")
    a = parser.parse_args(argv)
    require(re.fullmatch("[a-z][a-z0-9-]{0,62}", a.edition), "invalid edition")
    require(not a.live or a.command in ("qualify", "evaluate"), "unexpected live flag")
    require(a.command == "preflight" or not (a.policy or a.rehearsal), "preflight option")
    root = src.ROOT / a.edition
    need(a.command == "preflight" or (root / "study.sqlite3").is_file(), "missing edition")
    with h9.h8_store.Store(root) as db:
        result = operate(db, a)
        print(json.dumps(result, sort_keys=True, indent=2))
        return result


if __name__ == "__main__":
    try:
        main()
    except (Hold, Reject) as exc:
        print(
            json.dumps(
                dict(status="INCOMPLETE" if isinstance(exc, Hold) else "INVALID", reason=str(exc))
            )
        )
        raise SystemExit(2) from None
