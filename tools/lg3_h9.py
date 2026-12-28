"""H9 development command. Default is offline and never launches a solver."""

import argparse
import json
import re
import shutil
import sqlite3
import subprocess
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation_v2.custody import OpenSSH
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    Reject,
    decode,
    digest,
    encode,
    h5_study,
    h8_store,
    need,
    require,
    valid_id,
)
from experiments.full_application_rl.v13.local_generation_v3 import h9_controls as controls
from experiments.full_application_rl.v13.local_generation_v3 import h9_history as history
from experiments.full_application_rl.v13.local_generation_v3 import h9_select as selection
from experiments.full_application_rl.v13.local_generation_v3 import h9_tasks as tasks
from experiments.full_application_rl.v13.local_generation_v3 import h9_trials as trials
from experiments.full_application_rl.v13.local_generation_v3.h9_history import identity
from tools import lg3_h9_guest as guest

ROOT = history.BASE.parent / "h-v9"
DEFAULTS = dict(
    history=200,
    limit_bytes=1 << 30,
    guest_runs=1200,
    builder_attempts=0,
    live_trials=False,
    reviewers={},
    seconds=86400,
    paid_micros=0,
)
REHEARSAL = "675afd8a9213a67f2dc114aeee5573d8a2ca1221"
COMMANDS = (
    "preflight",
    "discover",
    "construct",
    "inspect",
    "qualify",
    "freeze",
    "evaluate",
    "report",
    "replay",
)


def producer():
    folder = Path(history.__file__).parent
    files = [
        *folder.glob("h9_*.py"),
        Path(__file__),
        Path(guest.__file__),
        folder / "h8_select.py",
        folder / "h8_sources.py",
        folder / "h8_store.py",
        folder / "h7_trials.py",
        Path(sandbox.__file__),
        Path(guest.h8.__file__),
        Path(guest.h8.__file__).with_name("lg3_h7_trials.py"),
        folder.parent / "history.py",
        folder.parent / "local_generation/sources.py",
    ]
    return identity("producer", {f.name: digest(f.read_bytes()) for f in files})


def policy_config(values):
    require(type(values) is dict and values.keys() <= DEFAULTS.keys(), "unknown policy")
    config = DEFAULTS | values
    for name, minimum, maximum in (
        ("history", 1, 200),
        ("limit_bytes", 32 << 20, 32 << 30),
        ("guest_runs", 1, 10000),
        ("builder_attempts", 0, 200),
        ("seconds", 1, 604800),
        ("paid_micros", 0, 0),
    ):
        v = config[name]
        require(type(v) is int and minimum <= v <= maximum, "invalid budget " + name)
    require(
        type(config["live_trials"]) is bool
        and type(config["reviewers"]) is dict
        and all(valid_id(x) for x in config["reviewers"].values()),
        "bad authorization",
    )
    return config


def _past(root):
    # A frozen roster in any prior edition is excluded, even if the study failed.
    changes = set()
    if root.parent.exists():
        for db_path in sorted(root.parent.glob("*/study.sqlite3")):
            if db_path.parent == root:
                continue
            with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as conn:
                for (raw,) in conn.execute(
                    "select result from jobs where kind='roster' and state='complete'"
                ):
                    changes.update(decode(raw)["history"])
    return sorted(changes)


def preflight(db, config, names, extra):
    require(
        type(names) is list and names and len(set(names)) == len(names),
        "invalid development roster",
    )
    require(
        type(extra) is list
        and all(type(x) is str and history.sources.OID.fullmatch(x) for x in extra),
        "invalid prior changes",
    )
    config = policy_config(config)
    db.limit = config["limit_bytes"]
    need(shutil.disk_usage(db.root).free > db.limit + (256 << 20), "disk reservation")
    seen = selection.prior()
    seen["history"] = sorted(set(seen["history"] + [REHEARSAL] + extra + _past(db.root)))
    params = dict(
        policy=config,
        origins=sorted(names),
        exposures=seen,
        producer=producer(),
        image=sandbox.image_id(),
        profile=h5_study.POLICY,
    )

    def make():
        reg = history.origins(params["origins"])
        payload = dict(**params, registration=reg, seed=history.SEED)
        return dict(
            **payload, id=identity("edition", [db.root.name, payload]), created_ns=time.time_ns()
        )

    return db.perform("registration", "v1", params, make)


def fetch(db, kind, slot="v1"):
    job = db.read(kind, slot)
    need(job and job["state"] == "complete", "missing " + kind + " evidence")
    return job["result"]


def discover(db, plan, *, rebuild=False):
    def scan():
        reg = plan["registration"]
        d = history.discover(reg["sources"], plan["policy"], plan["exposures"]["history"])
        graph = selection.lineages(d["leads"], plan["exposures"])
        rows = []
        for change in d["leads"]:
            lineage = graph["by_id"][change["id"]]
            if lineage in graph["exposed"]:
                d["losses"].append(
                    dict(origin=change["origin"], child=change["child"], reason="exposed lineage")
                )
            else:
                rows.append(dict(change, lineage=lineage))
        return dict(
            census=d["counts"],
            losses=d["losses"],
            leads=rows,
            graph=graph,
            capacity=selection.capacity(rows),
        )

    if rebuild:
        data = scan()
        require(data == fetch(db, "scan"), "discovery replay drift")
        return data
    return db.perform("scan", "v1", dict(edition=plan["id"]), scan)


class Campaign:
    """All effects use one reservation path. On replay, effects can only read."""

    def __init__(self, db, plan, *, replay=False, live=False):
        self.db, self.plan, self.replay, self.live = db, plan, replay, live
        self.config = plan["policy"]
        self.guest_digest = digest(Path(guest.__file__).read_bytes())
        self.used = db.conn.execute("select count(*) from jobs where kind='guest'").fetchone()[0]

    def admit(self, seconds=0):
        need(
            time.time_ns() + seconds * 10**9
            <= self.plan["created_ns"] + self.config["seconds"] * 10**9,
            "edition runtime",
        )
        self.db._budget(1 << 20)

    def effect(self, kind, slot, request, operation):
        prior = self.db.read(kind, slot)
        if prior:
            require(prior["request"] == request, "changed dispatch identity")
            return fetch(self.db, kind, slot)
        need(not self.replay, "missing " + kind + " during replay")
        return self.db.perform(kind, slot, request, operation)

    def execution(self, files, roots, key, number, *, trial=False):
        slot = identity("physical", [key, number])
        bound = guest.bindings(files, roots=roots)
        request = dict(edition=self.plan["id"], **bound, key=key, round=number, roots=roots)

        def run():
            self.admit(120)
            need(
                digest(Path(guest.__file__).read_bytes()) == self.guest_digest,
                "guest implementation changed",
            )
            need(self.used < self.config["guest_runs"], "guest quota")
            self.used += 1
            try:
                return guest.run(files, roots=roots, grade_key=key, round_number=number)
            except (sandbox.InfrastructureError, OSError, subprocess.SubprocessError) as exc:
                return dict(unavailable=type(exc).__name__, detail=str(exc)[-240:])

        result = self.effect("guest", slot, request, run)
        if "unavailable" in result:
            if trial:
                raise Hold("guest infrastructure")
            raise Reject("guest infrastructure")
        require(
            result["grade_key"] == key
            and result["round"] == number
            and result["roots"] == sorted(roots)
            and result["image"] == self.plan["image"].removeprefix("sha256:")
            and all(bound[k] == result[k] for k in bound),
            "guest binding changed",
        )
        nonce = result["execution_id"]
        previous = self.db.read("physical", nonce)
        if previous:
            require(previous["request"] == request, "reused physical run")
        else:
            need(not self.replay, "missing receipt mapping")
            self.db.perform("physical", nonce, request, lambda: dict(receipt=result["receipt"]))
        require(
            fetch(self.db, "physical", nonce)["receipt"] == result["receipt"], "receipt mismatch"
        )
        return result

    def pair(self, change, name, code, suite):
        require(not code.keys() & suite.keys(), "suite overwrite")
        files = code | suite
        roots = change["roots"]
        key = identity(
            "control", [self.plan["id"], change["id"], name, guest.bindings(files, roots=roots)]
        )
        return [self.execution(files, roots, key, n) for n in (1, 2)]

    def pack(self, row):
        return tasks.reconstruct(row, self.plan["registration"]["sources"])

    def draft(self, row):
        pack = self.pack(row)
        tasks.nomination(pack, row)
        return tasks.validate(row, pack, lambda *args: self.pair(row, *args), guest.verify_pair)

    def outcome(self, row):
        try:
            return dict(task=self.draft(row))
        except (ValueError, SyntaxError, RecursionError) as exc:
            return dict(reason=str(exc)[:180] or type(exc).__name__)

    def construct(self, scan):
        losses = Counter()
        admitted = []
        for row in scan["leads"]:
            req = dict(edition=self.plan["id"], change=row["id"])
            prior = self.db.read("draft", row["id"])
            if prior:
                require(prior["request"] == req, "changed draft")
                result = fetch(self.db, "draft", row["id"])
                if self.replay:
                    require(self.outcome(row) == result, "draft replay drift")
            else:
                need(not self.replay, "missing draft")
                result = self.outcome(row)
                self.db.perform("draft", row["id"], req, lambda result=result: result)
            if "task" in result:
                admitted.append(row)
            else:
                losses[result["reason"]] += 1
        summary = dict(
            admitted=[r["id"] for r in admitted],
            capacity=selection.capacity(admitted),
            losses=dict(losses),
        )
        return self.effect("construction", "v1", summary, lambda: summary)

    def solve(self, slot, task, pack, roots, *, builder=False):
        purpose = "builder" if builder else "solver"
        req = dict(
            edition=self.plan["id"],
            task=task["id"],
            view=task["view"],
            role=purpose,
            profile=self.plan["profile"],
        )
        prompt = task["ticket"]["prompt"]
        files = pack["starter"]
        require(
            identity("view", [tasks.tree(files), prompt]) == task["view"], "solver projection drift"
        )

        def launch():
            need(self.live and not self.replay, "live authorization required")
            result, run = guest.solve(
                files, prompt, self.db.root / (purpose + "-" + slot), roots=roots
            )
            return dict(run=run, output={k: self.db.put(v) for k, v in sorted(result.items())})

        if not self.db.read(purpose, slot) and not self.replay:
            need(self.live, "live authorization required")
            self.admit(1800)
            if builder:
                count = self.db.conn.execute(
                    "select count(*) from jobs where kind='builder'"
                ).fetchone()[0]
                need(count < self.config["builder_attempts"], "no builder allocation")
            else:
                need(self.config["live_trials"], "no solver allocation")
        record = self.effect(purpose, slot, req, launch)
        run = record["run"]
        if run["terminal"] in ("submitted", "deadline"):
            path = self.db.root / (purpose + "-" + slot) / "events.jsonl"
            require(
                path.is_file() and digest(path.read_bytes()) == run["transcript"],
                "missing or changed transcript",
            )
        return {p: self.db.get(v) for p, v in record["output"].items()}, run

    def review(self, kind, task, evidence):
        """Signed, immutable independent judgment. No operator acceptance flag."""
        packet = dict(edition=self.plan["id"], task=task, role=kind, evidence=evidence)
        code = identity("review", packet)
        folder = self.db.root / "reviews"

        def receive():
            path = folder / (code + ".json")
            need(path.is_file(), "awaiting independent " + kind + " review " + code)
            return decode(path.read_bytes())

        if not self.replay:
            self.db.perform("review-request", code, packet, lambda: packet)
            need(
                (folder / (code + ".json")).is_file() or self.db.read("review", code),
                "awaiting independent " + kind + " review " + code,
            )
        outcome = self.effect("review", code, packet, receive)
        require(
            set(outcome) == {"body", "signature"} and type(outcome["body"]) is dict, "bad review"
        )
        body = outcome["body"]
        require(
            body["request"] == code and body["reviewer"] in self.config["reviewers"],
            "wrong reviewer or evidence",
        )
        verifier = OpenSSH(folder, self.config["reviewers"])
        require(
            verifier.verify(body["reviewer"], encode(["h9/v1/review", body]), outcome["signature"]),
            "invalid review signature",
        )
        return body, digest(outcome["signature"].encode())

    def qualify_one(self, row):
        pack = self.pack(row)
        task = fetch(self.db, "draft", row["id"])["task"]
        suite = pack["reference_suite"]
        obs = task["ticket"]["observations"]
        proposal = controls.propose(pack["starter"], pack["reference"])
        grades = {k: self.pair(row, k, pack[k], suite) for k in ("starter", "reference")}
        fixed = guest.verify_pair(grades["reference"])
        for ctrl in proposal["controls"]:
            code = dict(pack["starter"])
            for path, raw in ctrl["overlay"].items():
                if raw is None:
                    del code[path]
                else:
                    code[path] = raw
            name = ctrl["id"]
            pair = self.pair(row, name, code, suite)
            guest.verify_pair(pair, expected=fixed, failures=pair[0]["failed"], targets=list(obs))
            grades[name] = pair
        observations = controls.verify(proposal, grades, obs, cheap=True)
        proof_id = identity("cheap", observations)
        self.effect("cheap", row["id"], {"proof": proof_id}, lambda: observations)
        blind, run = self.solve(task["id"], task, pack, row["roots"], builder=True)
        require(run["terminal"] == "submitted", "blind build unsuccessful")
        grades["blind"] = self.pair(row, "blind", blind, suite)
        guest.verify_pair(grades["blind"], expected=fixed)
        proof = controls.verify(proposal, grades, obs, blind=blind)
        evidence = identity("eligibility", [task, proof, run])
        review, signature = self.review("construction", task["id"], evidence)
        require(
            review.get("verdict") == "accept" and review.get("clause_implication") == "accept",
            "quarantined at fairness review",
        )
        return dict(
            id=task["id"],
            family=row["family"],
            repository=row["origin"],
            lineage=row["lineage"],
            primary=proof["primary"],
            exposed=False,
            view=task["view"],
            prompt=digest(task["ticket"]["prompt"].encode()),
            suite=task["suite"],
            runtime=trials.runtime_id(fixed),
            image=fixed["image"],
            starter=task["starter"],
            reference=task["reference"],
            blind=tasks.tree(blind),
            eligibility=identity("reviewed", [evidence, signature]),
            reviewer=review["reviewer"],
            builder=run["session"],
            controls=proof["receipts"],
            checks=task["checks"],
            preserved=task["preserved"],
            skips=task["skips"],
        )

    def qualify(self, scan, summary):
        need(summary["capacity"] >= 10, "not enough independent starters")
        entries = [r for r in scan["leads"] if r["id"] in summary["admitted"]]
        need(
            any(
                not fetch(self.db, "draft", r["id"])["task"]["ticket"]["has_example"]
                for r in entries
            ),
            "missing non-docstring case",
        )
        queue = history.order(entries)
        verified = []
        visited = 0
        rows = {}
        while queue:
            next_round = []
            seen = set()
            for row in queue:
                if row["family"] in seen:
                    next_round.append(row)
                    continue
                seen.add(row["family"])
                try:
                    result = dict(task=self.qualify_one(row))
                except Reject as exc:
                    result = dict(reason=str(exc))
                self.effect("qualification", row["id"], result, lambda result=result: result)
                if "task" in result:
                    verified.append(result["task"])
                    rows[result["task"]["id"]] = row
            decision = selection.select(verified, max_states=1_000_000 - visited)
            visited += decision["visited"]
            if decision["selected"]:
                selected = decision["selected"]
                roster = [item for item in verified if item["id"] in selected]
                chosen = {task: rows[task]["id"] for task in selected}
                record = dict(
                    roster=roster,
                    changes=chosen,
                    visited=visited,
                    history=[rows[task]["child"] for task in selected],
                )
                return self.effect(
                    "roster",
                    "v1",
                    dict(roster=identity("roster", record)),
                    lambda record=record: record,
                )
            need(visited < 1_000_000, "search cap")
            queue = next_round
        raise Hold("insufficient verified tasks under diversity quotas")

    def schedule(self, roster):
        config = dict(
            edition=self.plan["id"],
            policy=identity("policy", self.config),
            selection=identity("selection", roster),
            exclusions=identity("exclusions", self.plan["exposures"]),
            grader=self.plan["producer"],
            clock=identity("clock", ["monotonic_ns", 1800]),
            mode="live",
            profile=self.plan["profile"],
        )
        return trials.schedule(roster["roster"], config)

    def measure(self, freeze, roster, scan):
        by_change = {r["id"]: r for r in scan["leads"]}
        events = []
        for slot in freeze["assignments"]:
            row = by_change[roster["changes"][slot["task"]]]
            pack = self.pack(row)
            task = fetch(self.db, "draft", row["id"])["task"]

            def solve(assignment, task=task, pack=pack, row=row):
                output, run = self.solve(assignment["id"], task, pack, row["roots"])
                return dict(run, submission=tasks.tree(output), clock=assignment["clock"])

            def execute(request, row=row, pack=pack, slot=slot):
                purpose = request["purpose"]
                if purpose == "reference":
                    code = pack["reference"]
                else:
                    result = (
                        fetch(self.db, "builder", slot["task"])
                        if purpose == "blind"
                        else fetch(self.db, "solver", slot["id"])
                    )
                    code = {p: self.db.get(v) for p, v in result["output"].items()}
                require(
                    tasks.tree(code) == request["tree"]
                    and not code.keys() & pack["reference_suite"].keys(),
                    "submission drift",
                )
                return self.execution(
                    code | pack["reference_suite"],
                    row["roots"],
                    request["grade_key"],
                    request["round"],
                    trial=True,
                )

            event = trials.attempt(slot, solve, execute)
            events.append(
                self.effect(
                    "draw",
                    slot["id"],
                    dict(event=identity("event", event)),
                    lambda event=event: event,
                )
            )
        return dict(freeze=freeze, draws=events, audits=[])

    def audits(self, ledger):
        for t in ledger["freeze"]["roster"]:
            events = [e for e in ledger["draws"] if e["draw"]["slot"]["task"] == t["id"]]
            if not all(
                trials.grade(event["draw"], event["receipts"])["code"] == "F" for event in events
            ):
                continue
            body, _ = self.review("public", t["id"], t["view"])
            public = trials.public_review(t, body["reviewer"], body["report"])
            evidence = trials.audit_evidence(t, events, public)
            final, sig = self.review("zero-solve", t["id"], evidence)
            require(final["reviewer"] == body["reviewer"], "reviewer mismatch")
            ledger["audits"].append(
                dict(
                    task=t["id"],
                    reviewer=body["reviewer"],
                    role="zero-solve",
                    public=public,
                    evidence=evidence,
                    verdict=final["verdict"],
                    reason=final["reason"],
                    signature=sig,
                )
            )
        return trials.seal(ledger)


def brief(db):
    """Never export private tickets, references or traces as the aggregate report."""
    report = dict(edition=db.root.name, status="INCOMPLETE")
    for kind in (
        "registration",
        "scan",
        "construction",
        "roster",
        "freeze",
        "evaluation",
        "sealed",
        "decision",
    ):
        job = db.read(kind, "v1")
        if not job or job["state"] != "complete":
            break
        value = job["result"]
        report["through"] = kind
        if kind == "registration":
            reg = value["registration"]
            report.update(
                origins=len(reg["sources"]),
                registration_losses=reg["failures"],
                identity=value["id"],
            )
        if kind == "scan":
            report.update(
                census=value["census"],
                visited=sum(v["visited"] for v in value["census"].values()),
                candidates=len(value["leads"]),
                capacity=value["capacity"],
                scan_losses=dict(Counter(v["reason"] for v in value["losses"])),
            )
        if kind == "construction":
            report.update(
                starters=len(value["admitted"]),
                starter_capacity=value["capacity"],
                construction_losses=value["losses"],
            )
        if kind == "roster":
            report["roster"] = [
                {k: r[k] for k in ("id", "repository", "primary")} for r in value["roster"]
            ]
        if kind == "freeze":
            report["freeze_id"] = value["id"]
        if kind in ("sealed", "decision"):
            result = value["decision"] if kind == "sealed" else value
            report.update({k: v for k, v in result.items() if k not in ("draws", "tasks")})
            report["matrix"] = result["tasks"]
    for kind in ("guest", "builder", "solver", "qualification", "review-request"):
        report[kind] = dict(
            db.conn.execute("select state,count(*) from jobs where kind=? group by state", (kind,))
        )
    report["guest_ns"] = sum(
        j["result"].get("elapsed_ns", 0) for j in db.entries("guest") if j["state"] == "complete"
    )
    report["physical_faults"] = sum(
        "unavailable" in j["result"] for j in db.entries("guest") if j["state"] == "complete"
    )
    report["pending_reviews"] = [
        j["slot"] for j in db.entries("review-request") if not db.read("review", j["slot"])
    ]
    return report


def inspect(db, index):
    data = brief(db)
    if index is not None:
        summary = fetch(db, "construction")
        require(1 <= index <= len(summary["admitted"]), "no such draft")
        task = fetch(db, "draft", summary["admitted"][index - 1])["task"]
        return dict(id=task["id"], prompt=task["ticket"]["prompt"], view=task["view"])
    return data


def reserve(campaign):
    need(
        campaign.config["live_trials"] and campaign.config["reviewers"],
        "no live trial authorization",
    )
    need(
        campaign.config["guest_runs"] - campaign.used >= 120,
        "insufficient grades and reproductions",
    )
    campaign.admit(30 * 1800 + 120 * 120)
    campaign.db._budget(256 << 20)
    need(
        shutil.disk_usage(campaign.db.root).free > campaign.db.limit + (256 << 20),
        "solver disk reserve",
    )


def run(db, args):
    cmd = args.command
    if cmd == "preflight":

        def read(path, default):
            return json.loads(path.read_bytes()) if path else default

        preflight(
            db,
            read(args.policy, {}),
            read(args.origins, history.healthy()),
            read(args.exposures, []),
        )
        return brief(db)
    if cmd in ("report", "inspect"):
        return inspect(db, args.index)
    plan = fetch(db, "registration")
    db.limit = plan["policy"]["limit_bytes"]
    require(
        plan["producer"] == producer() and plan["profile"] == h5_study.POLICY,
        "changed implementation or profile",
    )
    replay = cmd == "replay"
    if not replay:
        need(plan["image"] == sandbox.image_id(), "different image")
    if args.live:
        need(cmd in ("qualify", "evaluate"), "unexpected live request")
        runtime = shutil.which("codex")
        need(
            runtime
            and subprocess.run(
                [runtime, "--version"], capture_output=True, check=True, text=True
            ).stdout.strip()
            == "codex-cli 0.180.0",
            "missing solver runtime",
        )
    campaign = Campaign(db, plan, replay=replay, live=args.live)
    if cmd == "discover":
        discover(db, plan)
        return brief(db)
    if replay:
        require(plan["registration"] == history.origins(plan["origins"]), "origin drift")
        require(
            not set(_past(db.root)) - set(plan["exposures"]["history"]), "new external exposure"
        )
    scan = discover(db, plan, rebuild=True) if replay else fetch(db, "scan")
    if cmd == "construct" or (replay and db.read("construction", "v1")):
        campaign.construct(scan)
    if cmd == "construct":
        return brief(db)
    if replay and not db.read("roster", "v1"):
        return dict(brief(db), replay="available development evidence matches", dispatches=0)
    summary = fetch(db, "construction")
    if cmd == "qualify" or replay:
        roster = campaign.qualify(scan, summary)
    else:
        roster = fetch(db, "roster")
    if cmd == "qualify":
        return brief(db)
    frozen = campaign.schedule(roster)
    if cmd == "freeze" and not db.read("freeze", "v1"):
        require(not set(roster["history"]).intersection(_past(db.root)), "prior roster overlap")
        reserve(campaign)
        check = Campaign(db, plan, replay=True)
        regenerated = discover(db, plan, rebuild=True)
        require(check.qualify(regenerated, check.construct(regenerated)) == roster, "rebuild drift")
        db.perform("freeze", "v1", dict(id=frozen["id"]), lambda: frozen)
    if replay and not db.read("freeze", "v1"):
        return dict(brief(db), replay="roster matches", dispatches=0)
    require(fetch(db, "freeze") == frozen, "different freeze")
    if cmd == "freeze":
        return brief(db)
    if not replay:
        need(
            args.live and args.freeze_id == frozen["id"],
            "explicit --live and correct --freeze-id required",
        )
    if not db.read("evaluation", "v1") and replay:
        return dict(brief(db), replay="freeze matches", dispatches=0)
    ledger = campaign.measure(frozen, roster, scan)
    campaign.effect("evaluation", "v1", dict(root=identity("evaluation", ledger)), lambda: ledger)
    sealed = campaign.audits(ledger)
    campaign.effect("sealed", "v1", dict(root=sealed["root"]), lambda: sealed)
    if replay:
        require(sealed == fetch(db, "sealed"), "changed evidence")
        result = trials.replay(
            sealed, rebuild=lambda: (roster["roster"], frozen["config"]), mode="live"
        )
        require(not db.read("decision", "v1") or fetch(db, "decision") == result, "decision drift")
        db.perform("decision", "v1", dict(root=sealed["root"]), lambda result=result: result)
    return brief(db)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("--edition", required=True)
    for field in ("policy", "origins", "exposures"):
        parser.add_argument("--" + field, type=Path)
    parser.add_argument("--index", type=int)
    parser.add_argument("--freeze-id")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args(argv)
    require(re.fullmatch(r"[a-z][a-z0-9-]{0,62}", args.edition), "invalid edition name")
    path = ROOT / args.edition
    require(not path.is_symlink() and not ROOT.is_symlink(), "linked edition")
    require(args.command == "preflight" or (path / "study.sqlite3").is_file(), "unknown edition")
    require(
        args.command == "preflight" or not (args.origins or args.policy or args.exposures),
        "new inputs require preflight",
    )
    with h8_store.Store(path) as db:
        if args.command not in ("inspect", "report"):
            db._writer()
        result = run(db, args)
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
