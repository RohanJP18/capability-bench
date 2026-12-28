"""H8 private offline generator. A draft carries no admission or difficulty credit."""

import argparse
import json
from collections import Counter
from itertools import islice
from pathlib import Path

from experiments.full_application_rl.v12 import sandbox
from experiments.full_application_rl.v13.local_generation_v3 import (
    Hold,
    decode,
    digest,
    encode,
    h7_trials,
    h8_contract,
    h8_controls,
    h8_discovery,
    h8_extract,
    h8_sources,
    h8_trace,
    key,
    need,
    require,
)
from experiments.full_application_rl.v13.local_generation_v3.h8_store import Store
from tools import lg3_h8_guest as guest


def preflight(config):
    require(
        type(config) is dict
        and config.keys()
        <= {
            "origins",
            "confirmation",
            "limit_bytes",
            "per_project",
            "builder_attempts",
            "nested",
            "screened",
        },
        "unknown config",
    )
    require(type(config.get("nested", False)) is bool, "invalid nested mode")
    require(type(config.get("screened", False)) is bool, "invalid screening mode")
    names = config["origins"]
    reserve = config.get("confirmation", [])
    require(
        type(names) is list
        and names
        and len(set(names)) == len(names)
        and type(reserve) is list
        and len(set(reserve)) == len(reserve),
        "invalid origins",
    )
    require(not set(names) & set(reserve), "exposure across splits")
    require(all(type(x) is str for x in names + reserve), "invalid source")
    registry = h8_sources.preflight(names, config.get("confirmation"))
    require(type(config["limit_bytes"]) is int and config["limit_bytes"] > 0, "invalid disk budget")
    for k, default, upper in [("per_project", 1, 1000), ("builder_attempts", 0, 100)]:
        require(
            type(config.get(k, default)) is int and 0 <= config.get(k, default) <= upper,
            "invalid cap",
        )
    return dict(
        projects=len(names),
        index_edition=2,
        **registry,
        image=sandbox.image_id(),
        config=config,
        producer=producer(),
    )


def producer():
    p = Path(h8_trace.__file__).parent
    files = sorted(p.glob("h8_*.py")) + [Path(guest.__file__), Path(__file__)]
    from tools import lg3_h7_trials as runner

    files.extend(
        Path(m.__file__) for m in (h7_trials, runner, sandbox, guest.sources, guest.lg3_h_runtime)
    )
    return key(
        "h8/v1/producer",
        dict(
            files={str(f.relative_to(p.parents[3])): digest(f.read_bytes()) for f in files},
            wheels=guest.WHEELS,
            solver=h7_trials.POLICY,
        ),
    )


def execute(db, slot, files, public, *, trace=False, examples=()):
    request = dict(
        image=sandbox.image_id(),
        tree=h8_controls.tree_id(files),
        production=sorted(public),
        trace=trace,
        examples=list(examples),
        worker=digest(Path(guest.__file__).read_bytes()),
    )

    def run():
        result = guest.execute(files, public, trace=trace, examples=examples)
        return dict(blob=db.put(encode(result)), nonce=result["nonce"])

    r = db.perform("guest", slot, request, run)
    return decode(db.get(r["blob"]))


def qualify(db, name):
    snap, pub, priv, ancestry = h8_sources.load(name)
    h7_trials.tree(pub)
    full = pub | priv
    rows = []
    for i in range(2):
        r = execute(db, f"{name}/baseline/{i}", full, pub)
        require(r["code"] == 0 and not r["collection"], "failed baseline")
        rows.append(r)
    snapshot = h8_sources.qualify(snap, rows)
    trace = execute(db, name + "/trace", full, pub, trace=True)
    require(h8_sources.inventory(trace) == h8_sources.inventory(rows[0]), "trace drift")
    require(not trace["truncated"], "unattributed or truncated trace")
    idx = h8_trace.collect(trace["traces"], trace["tests"], pub)
    idx["bodies"] = h8_extract.index_tree(pub)
    return snap, pub, priv, idx, rows[0], snapshot


def drafts(index, public, private, seeds, losses, *, nested=False, screened=False):
    by_test = None
    if screened:
        by_test = {}
        for seed in seeds:
            for test in seed["targets"]:
                by_test.setdefault(test, seed["id"])
    for targets, cut, contract in h8_extract.documented_groups(
        index, public, nested=nested, by_test=by_test
    ):
        yield "documentation", targets, cut, contract
    if nested or screened:
        return
    for seed in seeds:
        for cut in h8_extract.cuts(seed, public, index):
            try:
                contract = h8_contract.from_tests(public | private, seed["targets"], cut["spans"])
            except ValueError as exc:
                losses[str(exc)] += 1
                continue
            yield "assertions", seed["targets"], cut, contract


def inspect_candidate(db, origin, snapshot, before, public, private, entry):
    method, targets, cut, ticket = entry
    candidate = key("h8/v1/cut", [snapshot, cut["spans"], ticket])
    starter = cut["starter"]
    require(h8_extract.restore(cut) == public, "nonreversible patch")
    examples = ticket.get("examples", [])
    if "seed" in cut:
        for example in examples:
            h8_contract._check_document(example["doc"], example["name"], example["module"])
    reference = execute(db, candidate + "/reference", public | private, public, examples=examples)
    require(
        len(reference["examples"]) == len(examples) and all(reference["examples"]),
        "public example failed",
    )
    broken = execute(db, candidate + "/starter", starter | private, public)
    failed = h8_extract.check_cut(before, broken, reference)
    require(
        set(failed) <= set(targets) and len(failed) < len(before["passed"]), "unrelated regression"
    )
    if "seed" in cut:
        h8_contract.from_documented(
            dict(method=method, spans=cut["spans"], ticket=ticket, failed=failed), public, private
        )
    request = dict(snapshot=snapshot, source=h7_trials.tree(starter), method=method)

    def freeze():
        return dict(
            id=candidate,
            origin=origin,
            method=method,
            starter={p: db.put(b) for p, b in starter.items()},
            spans=cut["spans"],
            ticket=ticket,
            failed=failed,
            retained=sorted(set(before["passed"]) - set(failed)),
            proof=[reference["nonce"], broken["nonce"]],
        )

    return db.perform("draft", candidate, request, freeze)


def process(db, name, limit, capacity, *, nested=False, screened=False):
    losses = Counter()
    snap, pub, priv, index, before, snapshot = qualify(db, name)
    seeds = list(islice(h8_discovery.nominate(index, dict(family=name)), limit))
    attempts = []
    spent = Counter()
    emitted = []
    used = set()
    seen = set()
    stream = drafts(index, pub, priv, seeds, losses, nested=nested, screened=screened)
    for entry in stream if capacity else ():
        method, targets, cut, ticket = entry
        nodes = {(s["path"], s["name"]) for s in cut["spans"]}
        if used & nodes:
            continue
        if (
            not screened
            and method == "documentation"
            and not any(set(s["targets"]) & set(targets) for s in seeds)
        ):
            continue
        signature = h7_trials.tree(cut["starter"])
        if signature in seen:
            continue
        seen.add(signature)
        if screened:
            seed = cut["seed"]
            if spent[seed] >= 8:
                losses["seed cap"] += 1
                continue
            spent[seed] += 1
            attempts.append(dict(seed=seed, source=signature, draft=None, reason=None))
        try:
            draft = inspect_candidate(db, name, snapshot, before, pub, priv, entry)
        except ValueError as exc:
            losses[str(exc)] += 1
            if screened:
                attempts[-1]["reason"] = str(exc)
            continue
        if screened:
            attempts[-1]["draft"] = draft["id"]
        used.update(nodes)
        emitted.append(draft["id"])
        if len(emitted) >= capacity:
            break
    return dict(
        attempts=attempts,
        origin=name,
        snapshot=snap,
        tests=len(before["passed"]),
        groups=len(index["groups"]),
        seed_ids=[s["id"] for s in seeds],
        drafts=emitted,
        losses=dict(losses),
    )


def public_view(db, row):
    return dict(
        id=row["id"],
        status="draft",
        origin=row["origin"],
        prompt=row["ticket"]["prompt"],
        files={p: db.get(blob).decode() for p, blob in row["starter"].items()},
    )


def summary(db):
    verification = [r["result"] for r in db.entries("verification") if r["state"] == "complete"]
    states = dict(db.conn.execute("select state,count(*) from jobs group by state"))
    projects = list(db.entries("source"))
    values = [r["result"] for r in projects if r["state"] == "complete"]
    return dict(
        registered=len(projects),
        eligible=sum("tests" in x for x in values),
        failed={x["origin"]: x["failure"] for x in values if "failure" in x},
        seeds=len({s for x in values for s in x.get("seed_ids", [])}),
        drafts=sum(1 for _ in db.entries("draft")),
        verified=sum(v["verified"] for v in verification),
        qualified=sum(r["state"] == "complete" for r in db.entries("qualified")),
        rejections=dict(Counter(v["reason"] for v in verification if not v["verified"])),
        pending=states.get("pending", 0),
        interrupted=states.get("interrupted", 0),
        jobs=db.conn.execute("select count(*) from jobs").fetchone()[0],
    )


def generate(db, plan, limit):
    cfg = plan["config"]
    require(
        plan["producer"] == producer() and plan["image"] == sandbox.image_id(), "producer changed"
    )
    left = limit
    for name in cfg["origins"]:
        if left <= 0:
            break

        def run(name=name, left=left):
            try:
                return process(
                    db,
                    name,
                    left,
                    cfg.get("per_project", 1),
                    nested=cfg.get("nested", False),
                    screened=cfg.get("screened", False),
                )
            except (ValueError, OSError, sandbox.InfrastructureError) as exc:
                return dict(origin=name, failure=str(exc).strip()[:200] or type(exc).__name__)

        result = db.perform("source", name, dict(limit=left, pin=plan["pins"][name]), run)
        left -= len(result.get("seed_ids", []))
    return summary(db)


def assert_runtime(plan):
    need(plan["producer"] == producer() and plan["image"] == sandbox.image_id(), "producer changed")


def construction_contract(row):
    need(row["method"] == "documentation", "missing assertion control protocol")
    need(len(row["spans"]) >= 3, "requires three independent clauses")
    _, public, private, _ = h8_sources.load(row["origin"])
    contract = h8_contract.from_documented(row, public, private)
    need(len(contract["requirements"]) >= 3, "requires three independent clauses")
    return contract


def build(db, plan, position):
    """One isolated, blind construction attempt per draft. Never an evaluated draw."""
    import shutil
    import subprocess

    from tools import lg3_h7_trials as runner

    cfg = plan["config"]
    need(cfg.get("builder_attempts", 0) > 0, "no builder allocation")
    drafts = [r["result"] for r in db.entries("draft") if r["state"] == "complete"]
    require(position <= len(drafts), "missing draft")
    row = drafts[position - 1]
    assert_runtime(plan)
    construction_contract(row)
    code = shutil.which("codex")
    need(
        code
        and subprocess.run(
            [code, "--version"], capture_output=True, text=True, check=True
        ).stdout.strip()
        == "codex-cli 0.180.0",
        "unsupported builder version",
    )
    need(shutil.disk_usage(db.root).free > 512 << 20, "builder disk reserve")
    files = {p: db.get(blob) for p, blob in row["starter"].items()}
    require(
        h7_trials.tree(files) == db.read("draft", row["id"])["request"]["source"], "starter drift"
    )
    prompt = (
        row["ticket"]["prompt"]
        + "\nProvide an independent implementation. Prefer a different algorithm "
        "or data representation to the obvious direct solution wherever possible. Preserve the "
        "declarations, docstrings and all unrelated source. Only fill the "
        "missing function bodies. Design a separate algorithm for each operation. "
        "Do not implement one missing function by calling another missing function. "
        "Use a genuinely different computational approach even for simple adapters."
    )
    request = dict(
        task=row["id"],
        policy=h7_trials.POLICY,
        role="alternative",
        context=key("h8/v1/builder", [row["starter"], prompt]),
        runner=digest(Path(runner.__file__).read_bytes()),
    )

    def attempt():
        need(sum(1 for _ in db.entries("builder")) <= cfg["builder_attempts"], "builder capacity")
        folder = db.root / ("builder-" + row["id"])
        result, process = runner.solve(files, prompt, 1800 * 10**9, folder)
        return dict(process=process, output={p: db.put(b) for p, b in result.items()})

    existing = db.read("builder", row["id"])
    if not existing:
        need(sum(1 for _ in db.entries("builder")) < cfg["builder_attempts"], "builder exhausted")
    result = db.perform("builder", row["id"], request, attempt)
    return dict(
        id=row["id"], state=result["process"]["state"], elapsed_ns=result["process"]["elapsed_ns"]
    )


def construct(db, plan):
    """Attempt eligible drafts in reservation order. Failed or interrupted calls cost a slot."""
    assert_runtime(plan)
    cap = plan["config"].get("builder_attempts", 0)
    used = {j["slot"] for j in db.entries("builder")}
    blocked = Counter()
    attempted = verified = unfunded = 0
    drafts = [r["result"] for r in db.entries("draft") if r["state"] == "complete"]
    for position, row in enumerate(drafts, 1):
        tid = row["id"]
        try:
            construction_contract(row)
        except (ValueError, Hold) as exc:
            blocked[str(exc)] += 1
            continue
        if tid not in used and len(used) >= cap:
            unfunded += 1
            continue
        check = db.read("verification", tid)
        if check and check["state"] != "complete":
            blocked[check["state"]] += 1
            continue
        prior = db.read("builder", tid)
        if prior and prior["state"] != "complete":
            blocked[prior["state"]] += 1
            continue
        used.add(tid)
        state = build(db, plan, position)["state"]
        attempted += 1
        if state != "returned":
            blocked[state] += 1
            continue
        result = verify(db, plan, position)
        verified += int(result["verified"])
    return dict(declined=dict(blocked), attempted=attempted, verified=verified, unfunded=unfunded)


def neighbor_proof(db, draft, *, replay_only):
    """Double-check shared dependencies outside the cut on pristine code."""
    name, tid = draft["origin"], draft["id"]
    _, public, private, _ = h8_sources.load(name)
    source = db.read("guest", name + "/trace")
    require(
        source["request"]["tree"] == h8_controls.tree_id(public | private), "trace source drift"
    )
    trace = decode(db.get(source["result"]["blob"]))
    index = h8_trace.collect(trace["traces"], trace["tests"], public)
    plan = db.read("plan", "smoke")["result"]
    index["bodies"] = h8_extract.index_tree(public, edition=plan.get("index_edition", 1))
    inventory = set(draft["failed"] + draft["retained"])
    admitted = {}
    for dep, nominations in h8_discovery.neighbors(index, draft).items():
        changed = h8_extract._candidate(public, index["bodies"][dep][:1])["starter"] | private
        observations = []
        for ordinal in range(2):
            label = f"{tid}/neighbor/{dep}/{ordinal}"
            if replay_only:
                item = db.read("guest", label)
                require(
                    item
                    and item["state"] == "complete"
                    and item["request"]["tree"] == h8_controls.tree_id(changed),
                    "missing dependency omission",
                )
                raw = decode(db.get(item["result"]["blob"]))
            else:
                raw = execute(db, label, changed, public)
            try:
                require(raw["skipped"] == trace["skipped"], "skip drift")
                outcomes = h8_controls._guest_outcomes(raw, inventory, inventory, "omit")
            except ValueError:
                break
            observations.append(dict(nonce=raw["nonce"], outcomes=outcomes))
        if len(observations) != 2 or observations[0]["outcomes"] != observations[1]["outcomes"]:
            continue
        for n in h8_discovery.witnessed(nominations, observations):
            group = n["protected"].partition("[")[0]
            if not any(r["caller"] == n["caller"] for r in admitted.values()):
                admitted.setdefault(group, n)
    return admitted


def derive_task(db, tid, *, replay_only=True):
    draft = db.read("draft", tid)
    check = db.read("verification", tid)
    require(
        draft
        and check
        and draft["state"] == check["state"] == "complete"
        and check["result"]["verified"] is True,
        "unlinked qualification",
    )
    row = draft["result"]
    evidence = decode(db.get(check["result"]["proof"]))
    require(
        h8_controls.admit(evidence["case"], evidence["receipts"]) == evidence["decision"],
        "admission drift",
    )
    family = h8_sources.catalog()[row["origin"]].get("family", row["origin"])
    report = dict(verified=True, reason=None, evidence=evidence)
    from experiments.full_application_rl.v13.local_generation_v3 import h8_select

    task = h8_controls.qualified_task(report, row, family, "development")
    proof = neighbor_proof(db, row, replay_only=replay_only)
    task["proof"]["protected"] = [key("h8/v1/neighbor", r) for _, r in sorted(proof.items())]
    task["score"] = h8_select.rank(task["proof"])["score"]
    h8_select.validate_task(task)
    return task


def qualified(db):
    result = []
    for r in db.entries("qualified"):
        require(r["state"] == "complete", "unfinished qualification")
        task = derive_task(db, r["slot"])
        require(task == r["result"]["task"], "changed qualification")
        result.append(task)
    return result


def replay(db):
    checked = db.replay()
    seen = set()
    for item in db.entries("guest"):
        if item["state"] != "complete":
            continue
        row = item["result"]
        evidence = decode(db.get(row["blob"]))
        require(
            row["nonce"] == evidence["nonce"] and row["nonce"] not in seen, "non-unique guest nonce"
        )
        seen.add(row["nonce"])
    for item in db.entries("draft"):
        if item["state"] != "complete":
            continue
        row = item["result"]
        expected = item["request"]
        starter = {p: db.get(blob) for p, blob in row["starter"].items()}
        require(
            h7_trials.tree(starter) == expected["source"]
            and key("h8/v1/cut", [expected["snapshot"], row["spans"], row["ticket"]])
            == row["id"]
            == item["slot"],
            "changed candidate",
        )
        controls = [
            db.read("guest", row["id"] + "/" + role)["result"] for role in ("reference", "starter")
        ]
        require(row["proof"] == [c["nonce"] for c in controls], "wrong control receipts")
        ref, starter_run = [decode(db.get(c["blob"])) for c in controls]
        require(
            h8_extract.check_cut(ref, starter_run, ref) == row["failed"]
            and row["retained"] == sorted(set(ref["passed"]) - set(row["failed"])),
            "changed cut",
        )
        require(all(ref["examples"]), "broken example")
    for item in db.entries("builder"):
        if item["state"] != "complete":
            continue
        output = item["result"]
        events = db.root / ("builder-" + item["slot"]) / "events.jsonl"
        require(
            digest(events.read_bytes()) == output["process"]["events"], "changed builder transcript"
        )
        h7_trials.tree({p: db.get(addr) for p, addr in output["output"].items()})
    for item in db.entries("verification"):
        if item["state"] != "complete" or "proof" not in item["result"]:
            continue
        evidence = decode(db.get(item["result"]["proof"]))
        for row in evidence["observations"]:
            record = db.read("guest", row["label"])["result"]
            require(
                row["nonce"] == record["nonce"] and row["result"] == record["blob"],
                "verification drift",
            )
        if item["result"]["verified"]:
            require(
                h8_controls.admit(evidence["case"], evidence["receipts"]) == evidence["decision"],
                "admission drift",
            )
    qualified(db)
    return dict(checked=checked, physical_runs=len(seen), **summary(db))


def report(db, *, prior_paths=()):
    """Allowlist development counts only. Never export a private guest failure."""
    from experiments.full_application_rl.v13.local_generation_v3 import h8_trials

    counts = summary(db)
    verified = [
        r["slot"]
        for r in db.entries("verification")
        if r["state"] == "complete" and r["result"]["verified"]
    ]
    origins = {db.read("draft", tid)["result"]["origin"] for tid in verified}
    roster = h8_sources.catalog() if origins else {}
    tasks = qualified(db)
    from experiments.full_application_rl.v13.local_generation_v3 import h8_select

    selected = overlap(db, prior_paths, tasks=tasks)[1] if tasks or prior_paths else []
    missing = h8_trials.match_pilot(selected, {"seed": 812})["shortfall"]
    runs = [j["result"] for j in db.entries("guest") if j["state"] == "complete"]
    physical = sum(decode(db.get(j["blob"]))["elapsed_ns"] for j in runs)
    builders = [r["result"]["process"] for r in db.entries("builder") if r["state"] == "complete"]
    return dict(
        phase="development",
        sources=counts["registered"],
        healthy=counts["eligible"],
        seeds=counts["seeds"],
        drafts=counts["drafts"],
        verified=len(verified),
        verified_families=len({roster[n].get("family", n) for n in origins}),
        verified_task_ids=verified,
        qualified=len(tasks),
        ranked_after_overlap=len(selected),
        high_after_overlap=sum(h8_select.rank(t["proof"])["high"] for t in selected),
        ranked_mechanisms=dict(Counter(t["mechanism"] for t in selected)),
        physical_runs=len(runs),
        guest_elapsed_ns=physical,
        builders=len(builders),
        builder_elapsed_ns=sum(r["elapsed_ns"] for r in builders),
        pending=counts["pending"],
        interrupted=counts["interrupted"],
        pilot_missing_pairs=missing,
    )


def _draft_facts(db):
    """Recover private source facts from the pinned snapshot, including unranked drafts."""
    import ast

    catalog = h8_sources.catalog()
    previous = None
    for job in db.entries("draft"):
        require(job["state"] == "complete", "incomplete draft evidence")
        draft = job["result"]
        origin, tid = draft["origin"], draft["id"]
        if origin != previous:
            snapshot, public, private, _ = h8_sources.load(origin)
            tree = h8_controls.tree_id(public | private)
            previous = origin
        source = db.read("guest", tid + "/reference")
        require(source["request"]["tree"] == tree, "different lineage source")
        spans = draft["spans"]
        require(
            draft["method"] == "documentation"
            and draft["ticket"] == h8_extract.documented(public, spans),
            "unsupported lineage contract",
        )
        _, functions = h8_contract._spans(public, spans)
        symbols = []
        fragments = []
        behavior = []
        for path, name, fn in functions:
            # The same feature on two revisions of an origin remains one exposure.
            symbols.append(key("h8/v1/symbol", [origin, path, name]))
            body = h8_controls._body(fn)
            fragments.append(ast.unparse(ast.Module(body=body, type_ignores=[])))
            behavior.append(key("h8/v1/logic", h8_controls._logic(fn)))
        clauses = draft["ticket"]["requirements"]
        predicates = sorted(
            {
                key("h8/v1/public-predicate", " ".join(row["clause"].casefold().split()))
                for row in clauses
            }
        )
        yield dict(
            id=tid,
            exposed=False,
            family=catalog[origin].get("family", origin),
            history=sorted(symbols),
            implementation="\n".join(fragments),
            predicates=predicates,
            contract=key("h8/v1/public-contract", predicates),
            behavior=key("h8/v1/behavior", sorted(behavior)),
            spans=[
                [
                    key("h8/v1/file", [origin, snapshot["revision"], s["path"]]),
                    s["first"],
                    s["last"],
                ]
                for s in spans
            ],
        )


def filter_lineages(current, prior, tasks):
    """Do not pool studies. Only current, unexposed groups can supply a representative."""
    from experiments.full_application_rl.v13.local_generation_v3 import h8_select

    facts = {}
    for item in [*current, *prior]:
        require(facts.setdefault(item["id"], item) == item, "divergent repeated task")
    here = {r["id"] for r in current}
    old = {r["id"] for r in prior}
    closure = h8_select.lineages([dict(row, exposed=tid in old) for tid, row in facts.items()])
    groups = closure["by_id"]
    exposed = set(closure["exposed"])
    require(
        len(here) == len(current)
        and len({t["id"] for t in tasks}) == len(tasks)
        and all(t["id"] in here for t in tasks),
        "unbound task",
    )
    blocked = {tid for tid in here if groups[tid] in exposed}
    representatives = {}
    for task in sorted(tasks, key=lambda t: (-t["score"], t["id"])):
        if task["id"] not in blocked:
            group = groups[task["id"]]
            representatives.setdefault(group, dict(task, lineage=group))
    summary = dict(
        drafts=len(here),
        prior_drafts=len(old),
        current_lineages=len({groups[t] for t in here}),
        exposed_drafts=len(blocked),
        unexposed_lineages=len({groups[t] for t in here - blocked}),
        ranked_representatives=len(representatives),
    )
    return summary, list(representatives.values())


def overlap(db, paths, *, tasks=None):
    paths = [p.resolve() for p in paths]
    require(len(paths) == len(set(paths)) and db.root.resolve() not in paths, "duplicate prior")
    prior = []
    for path in paths:
        require((path / "study.sqlite3").is_file(), "missing prior")
        with Store(path) as old:
            status = replay(old)
            require(not status["pending"] and not status["interrupted"], "incomplete prior")
            prior.extend(_draft_facts(old))
    status = replay(db)
    require(not status["interrupted"] and not status["pending"], "incomplete study")
    return filter_lineages(list(_draft_facts(db)), prior, qualified(db) if tasks is None else tasks)


def gate(db, phase, *, prior_paths=()):
    """Compute actual assignment deficits before requesting any solver."""
    from experiments.full_application_rl.v13.local_generation_v3 import h8_select, h8_trials

    tasks = qualified(db)
    policy = {"seed": 812}
    if phase == "pilot":
        _, tasks = overlap(db, prior_paths, tasks=tasks)
        choice = h8_trials.match_pilot(tasks, policy)
    else:
        need(phase in ("calibration", "confirmation"), "unsupported phase")
        prior = db.read("decision", "calibration" if phase == "confirmation" else "pilot")
        need(prior and prior["result"]["passed"], "prior phase unverified")
        choice = h8_select.select(tasks, phase, policy)
    need(
        choice["status"] == "selected",
        "unverified task roster: " + json.dumps(choice.get("shortfall", {})),
    )
    return choice


def verify(db, plan, position):
    drafts = [item["result"] for item in db.entries("draft") if item["state"] == "complete"]
    require(position <= len(drafts), "missing draft")
    draft = drafts[position - 1]
    assert_runtime(plan)
    tid = draft["id"]
    builder = db.read("builder", tid)
    need(
        builder
        and builder["state"] == "complete"
        and builder["result"]["process"]["state"] == "returned",
        "missing blind alternative",
    )
    request = dict(candidate=tid, process=builder["result"]["process"]["run_id"], policy=producer())

    def attempt():
        _, pub, priv, _ = h8_sources.load(draft["origin"])
        alt = {p: db.get(blob) for p, blob in builder["result"]["output"].items()}
        examples = draft["ticket"].get("examples", [])
        reports = []
        for i in range(2):
            r = execute(db, tid + "/alternative/" + str(i), alt | priv, pub, examples=examples)
            reports.append(
                dict(
                    code=r["code"],
                    passed=len(r["passed"]),
                    failed=len(r["failed"]),
                    examples=r["examples"],
                    nonce=r["nonce"],
                )
            )
        status = dict(id=tid, checks=reports, verified=False)
        if any(r["code"] or not all(r["examples"]) for r in reports):
            return dict(status, reason="incorrect alternative")
        try:
            h8_controls.validate_alternative(pub, alt, draft["spans"])
            if draft["method"] == "documentation":
                contract = h8_contract.from_documented(draft, pub, priv)
            else:
                contract = draft["ticket"]
            require(len(contract["requirements"]) >= 3, "requires three independent clauses")
        except ValueError as exc:
            return dict(status, reason=str(exc))
        context = builder["request"]["context"]
        provenance = dict(
            source="builder",
            context=context,
            artifact=builder["result"]["process"]["events"],
            policy=key("h8/v1/builder-policy", builder["request"]["policy"]),
            environment=key(
                "h8/v1/guest", [plan["image"], digest(Path(guest.__file__).read_bytes())]
            ),
        )

        def run(label, files, examples):
            return execute(db, label, files, pub, examples=examples)

        proof = h8_controls.verify_draft(draft, pub, priv, alt, provenance, run)
        return status | dict(
            verified=proof["verified"],
            reason=proof["reason"],
            proof=db.put(encode(proof["evidence"])),
        )

    result = db.perform("verification", tid, request, attempt)
    if result["verified"]:
        try:
            task = derive_task(db, tid, replay_only=False)
        except ValueError as exc:
            db.perform(
                "unranked",
                tid,
                {"proof": result["proof"]},
                lambda reason=str(exc): dict(reason=reason),
            )
        else:
            db.perform("qualified", tid, {"proof": result["proof"]}, lambda: dict(task=task))
    return result


def _prefix_runs(db, parent, task, policy, nonces, *, replaying):
    from experiments.full_application_rl.v13.local_generation_v3 import h8_milestones as ms

    tid = task["id"]
    draft = parent.read("draft", tid)["result"]
    evidence = decode(parent.get(parent.read("verification", tid)["result"]["proof"]))
    case = evidence["case"]
    rows = case["contract"]["requirements"]
    proposed = ms.feature_prefixes(rows, task["proof"])
    if not proposed:
        return dict(id=tid, status="insufficient depth", prefixes=[])
    _, pub, private, _ = h8_sources.load(draft["origin"])
    require(h8_controls.tree_id(pub | private) == case["solutions"]["reference"], "reference drift")
    spans = draft["spans"]
    require(
        len(spans) == len(rows) and {s["name"] for s in spans} == {r["api"] for r in rows},
        "unbound prefix edit",
    )
    original = h8_extract._candidate(pub, spans)
    require(h8_controls.tree_id(original["starter"] | private) == case["starter"], "starter drift")
    inventory = set(draft["failed"] + draft["retained"])
    previous = set(draft["retained"])
    prefixes = []
    for stage, active in enumerate(proposed, 1):
        missing = [s for s in spans if s["name"] not in active]
        tree = h8_extract._candidate(pub, missing)["starter"] if missing else pub
        files = tree | private
        tree_id = h8_controls.tree_id(files)
        runs = []
        for repeat in (1, 2):
            slot = f"{tid}/boundary/{stage}/{repeat}"
            if not replaying:
                execute(db, slot, files, pub)
            job = db.read("guest", slot)
            require(
                job
                and job["state"] == "complete"
                and job["request"]
                == dict(
                    image=policy["image"],
                    worker=policy["worker"],
                    tree=tree_id,
                    production=sorted(pub),
                    trace=False,
                    examples=[],
                ),
                "wrong boundary request",
            )
            raw = decode(db.get(job["result"]["blob"]))
            require(
                raw["nonce"] == job["result"]["nonce"] and raw["nonce"] not in nonces,
                "repeated boundary run",
            )
            nonces.add(raw["nonce"])
            require(
                raw["skipped"] == case["skipped"] and not raw["examples"],
                "boundary inventory drift",
            )
            h8_controls._guest_outcomes(raw, inventory, set(draft["failed"]), "omit")
            runs.append(raw)
        passing = ms.check_prefix(rows, active, draft["retained"], runs, previous)
        prefixes.append(
            dict(
                stage=stage,
                operations=len(active),
                passed=len(passing),
                newly_passing=len(passing - previous),
                failed=len(inventory - passing),
            )
        )
        previous = passing
    return dict(id=tid, status="reconstructed", prefixes=prefixes)


def stage_check(root, parent_path, *, replaying=False):
    """Inspect all ranked B tasks. Never modify the parent's task decisions."""
    require(parent_path and (parent_path / "study.sqlite3").is_file(), "missing parent")
    require(
        not root.resolve().is_relative_to(parent_path.resolve())
        and not parent_path.resolve().is_relative_to(root.resolve()),
        "use a separate study",
    )
    if replaying:
        require((root / "study.sqlite3").is_file(), "missing boundary study")
    else:
        require(not root.exists(), "use a fresh boundary study")
    with Store(parent_path) as parent:
        summary_parent = replay(parent)
        require(
            not summary_parent["interrupted"] and not summary_parent["pending"], "incomplete parent"
        )
        plan = parent.read("plan", "smoke")["result"]
        roster = qualified(parent)
        require(
            roster and all(t["phase"] == "development" and t["arms"] == ["B"] for t in roster),
            "requires verified development features",
        )
        nonces = {r["result"]["nonce"] for r in parent.entries("guest")}
        binding = key("h8/v1/prefix-parent", [plan, roster])
        with Store(root, plan["config"]["limit_bytes"]) as db:
            if replaying:
                db.replay()
                saved = db.read("boundary", "plan")
                require(
                    saved
                    and saved["request"] == dict(parent=binding)
                    and saved["state"] == "complete",
                    "different boundary parent",
                )
                policy = saved["result"]
            else:
                policy = dict(
                    producer=producer(),
                    image=sandbox.image_id(),
                    worker=digest(Path(guest.__file__).read_bytes()),
                )
                db.perform("boundary", "plan", dict(parent=binding), lambda: policy)
            result = []
            for task in roster:
                result.append(_prefix_runs(db, parent, task, policy, nonces, replaying=replaying))
            report = dict(phase="development", staged_admissions=0, features=result)
            n = sum(len(row["prefixes"]) for row in result)
            require(sum(1 for _ in db.entries("guest")) == n * 2, "unexpected boundary jobs")
            if replaying:
                saved = db.read("boundary", "result")
                require(
                    saved and saved["request"] == policy and saved["result"] == report,
                    "boundary drift",
                )
            else:
                db.perform("boundary", "result", policy, lambda: report)
            return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=[
            "preflight",
            "pipeline",
            "status",
            "generate",
            "inspect",
            "resume",
            "replay",
            "report",
            "build",
            "construct",
            "prepare",
            "profile",
            "verify",
            "freeze",
            "overlap",
            "stage-check",
            "stage-replay",
        ],
    )
    parser.add_argument("--run", type=Path)
    parser.add_argument("--parent", type=Path)
    parser.add_argument("--prior", type=Path, action="append", default=[])
    parser.add_argument("--replay-profile")
    parser.add_argument("--limit-pairs", type=int, default=3)
    parser.add_argument("--config", type=Path)
    parser.add_argument(
        "--phase", choices=["smoke", "pilot", "calibration", "confirmation", "all"], default="smoke"
    )
    parser.add_argument("--limit-seeds", type=int, default=10000)
    parser.add_argument("--position", type=int, default=1)
    parser.add_argument("--public", action="store_true")
    args = parser.parse_args()
    try:
        require(args.position > 0 and args.limit_seeds > 0, "invalid position or cap")
        if args.command in {"prepare", "profile"}:
            require(
                args.phase == "smoke" and args.run is None and args.config is None,
                "development only",
            )
            if args.command == "prepare":
                result = {"wheels": guest.prepare()}
            else:
                from experiments.full_application_rl.v13.local_generation_v3 import h8_cost

                require(1 <= args.limit_pairs <= 3, "diagnostic cap")
                result = h8_cost.discover_runtime(
                    limit=args.limit_pairs, replay=args.replay_profile
                )
            print(json.dumps(result, indent=2))
            return
        require(args.run is not None, "missing run")
        require(
            not args.prior
            or args.command in {"overlap", "report"}
            or (args.command == "freeze" and args.phase == "pilot"),
            "unsupported prior",
        )
        if args.command in {"stage-check", "stage-replay"}:
            require(args.phase == "smoke" and args.config is None, "development only")
            result = stage_check(args.run, args.parent, replaying=args.command == "stage-replay")
            print(json.dumps(result, indent=2))
            return
        require(args.parent is None, "unexpected parent")
        if args.command in {"preflight", "pipeline"}:
            require(args.phase == "smoke", "development only")
            require(args.config is not None, "missing config")
            config = json.loads(args.config.read_bytes())
            plan = preflight(config)
            if args.command == "pipeline":
                need(config.get("builder_attempts", 0) > 0, "no builder allowance")
            with Store(args.run, config["limit_bytes"]) as db:
                db.perform("plan", "smoke", config, lambda: plan)
                require(db.read("plan", "smoke")["result"] == plan, "configuration changed")
                result = dict(
                    projects=plan["projects"], image=plan["image"], producer=plan["producer"]
                )
                if args.command == "pipeline":
                    generate(db, plan, args.limit_seeds)
                    construction = construct(db, plan)
                    replay(db)
                    result = dict(report(db), construction=construction)
        else:
            require((args.run / "study.sqlite3").is_file(), "missing preflight")
            with Store(args.run) as db:
                plan = db.read("plan", "smoke")["result"]
                db.limit = plan["config"]["limit_bytes"]
                if args.command == "freeze":
                    print(json.dumps(gate(db, args.phase, prior_paths=args.prior), indent=2))
                    return
                need(args.phase in {"smoke", "all"}, "unqualified phase")
                if args.command == "overlap":
                    result, _ = overlap(db, args.prior)
                elif args.command == "generate":
                    result = generate(db, plan, args.limit_seeds)
                elif args.command == "report":
                    result = report(db, prior_paths=args.prior)
                elif args.command == "inspect":
                    require(args.public, "private export forbidden")
                    rows = list(db.entries("draft"))
                    require(args.position <= len(rows), "no such draft")
                    result = public_view(db, rows[args.position - 1]["result"])
                elif args.command == "resume":
                    result = dict(recovered=db.resume(), **summary(db))
                elif args.command == "replay":
                    result = replay(db)
                elif args.command == "verify":
                    result = verify(db, plan, args.position)
                elif args.command == "construct":
                    result = construct(db, plan)
                elif args.command == "build":
                    result = build(db, plan, args.position)
                else:
                    result = summary(db)
        print(json.dumps(result, indent=2))
    except (ValueError, Hold, KeyError, OSError, sandbox.InfrastructureError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
