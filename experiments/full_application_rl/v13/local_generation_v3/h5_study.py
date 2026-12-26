"""H V5 development study, bound to private inputs and two independent control runs."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..local_generation import sources
from . import (
    Hold,
    Reject,
    digest,
    encode,
    h5_calibration,
    h5_design,
    h5_proof,
    h5_validation,
    h5_workloads,
    key,
    need,
    require,
)
from .h5_discovery import hydrate
from .h5_evaluation import compile_proof
from .h5_validation import catalog, execute, mask_files, overlay, public_task, suite, suite_id
from .source_tasks import _tree_root

POLICY = dict(
    model="gpt-6.3-astra",
    effort="medium",
    tools=[
        "codex-cli-0.180.0",
        "workspace-write",
        "ephemeral",
        "web-search-disabled",
        "no-subagents",
    ],
)


def prepare(spec, private):
    task = hydrate(spec)
    folder = private / spec["task_id"]
    design = h5_design.design(task)
    blind = (folder / "blind.py").read_bytes()
    require(digest(blind) == spec["blind_sha256"], "different blind checks")
    checks = suite(task, blind, design["checks"])
    variants = {f"mask{i}": files for i, files in enumerate(mask_files(task, design))}
    variants["shortcut"] = overlay(task, design["shortcut"])
    if spec["fix"] == h5_workloads.FIX:
        variants["alternative"] = h5_workloads._control(task, "heap")
        variants["slow"] = h5_workloads._control(task, "slow")
    else:
        edits = {p: (folder / "alternative" / p).read_bytes() for p in spec["production_paths"]}
        variants["alternative"] = overlay(task, edits)
    require(
        _tree_root(variants["alternative"], task["starter_modes"]) == spec["alternative_root"],
        "different alternative control",
    )
    return task, design, checks, variants


def _edition(spec, task, checks, decision, observations):
    tier = decision["tier"]
    workload = h5_workloads.profile(task) if spec["fix"] == h5_workloads.FIX else {}
    solver = public_task(task, workload.get("public_prompt", spec["request"]), tier)
    files = solver["starter_files"]
    edition = dict(
        task_id=task["task_id"],
        origin=spec["origin"],
        tier=tier,
        public_root=_tree_root(files, solver["starter_modes"]),
        prompt=solver["prompt"],
        public_contract=solver["source"],
        tests_root=suite_id(task, checks),
        workload=workload,
        mechanism=spec["mechanism"],
        observations=observations,
        scoring="h5-exact-inventory-v1",
        reference_root=task["source"]["reference_root"],
        source_id=task["source"]["source_id"],
        grader=digest(Path(h5_validation.__file__).read_bytes()),
    )
    return dict(edition, edition_id=key("h5-edition", edition))


def _authors(spec):
    return dict(
        reference=key("h5-upstream", spec["origin"]),
        alternative=key("h5-author", spec["alternative_source"]),
        oracle=key("h5-author", "independent contract-only challenge session"),
        blind=True,
    )


def validate(spec, private, folder):
    folder.mkdir(mode=0o700)
    task, design, checks, variants = prepare(spec, private)
    authors = _authors(spec)
    timing = None
    if "slow" in variants:
        timing = h5_workloads.validate(task)
        save(folder / "timing.json", timing)
        need(timing["passed"], timing.get("reason"))
    runs = {}
    for name, files in variants.items():
        runs[name] = execute(task, files, checks)
        save(folder / (name + ".json"), runs[name])
    result = compile_proof(task, spec, design, runs, authors, checks, timing)
    result["edition"] = _edition(spec, task, checks, result["decision"], result["observations"])
    result["family_id"] = task["source_family_id"]
    save(folder / "validation.json", result)
    return result


def save(path, value):
    with path.open("x", encoding="utf-8") as out:
        json.dump(value, out, sort_keys=True, ensure_ascii=True, allow_nan=False)
        out.write("\n")


def _ancestry(roster):
    by_origin = {s["origin"]: s for s in sources.H_SOURCE_POOL}
    seen = set()
    for spec in roster:
        source = sources._read(by_origin[spec["origin"]])
        need(seen.isdisjoint(source.ancestry), "related development histories")
        seen.update(source.ancestry)


def evaluate(private, directory, workers=2):
    roster = catalog()
    _ancestry(roster)
    directory.mkdir(mode=0o700, parents=True)

    def one(spec):
        tid = spec["task_id"]
        try:
            result = validate(spec, private, directory / tid)
            print(spec["origin"], result["decision"]["tier"], flush=True)
            return result
        except (Hold, Reject, OSError) as exc:
            print(spec["origin"], str(exc), flush=True)
            return dict(reason=str(exc))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(one, roster))
    rows = [
        dict(
            task_id=s["task_id"],
            family_id=r.get("family_id", key("unverified-family", s["origin"])),
            proof=r.get("proof"),
            split="dev",
        )
        for s, r in zip(roster, results, strict=True)
    ]
    report = h5_proof.select(rows)
    report["editions"] = [r["edition"] for r in results if "edition" in r]
    report["errors"] = {
        s["origin"]: r["reason"] for s, r in zip(roster, results, strict=True) if "reason" in r
    }
    save(directory / "report.json", report)
    return report


def _replay(spec, path, inputs):
    task, design, checks, variants = inputs
    runs = {}
    for name, files in variants.items():
        row = json.loads((path / (name + ".json")).read_bytes())
        require(
            row["tests_root"] == suite_id(task, checks)
            and row["tree_root"] == _tree_root(files, task["starter_modes"]),
            "changed variant binding",
        )
        runs[name] = row
    timing = None
    if "slow" in variants:
        timing = json.loads((path / "timing.json").read_bytes())
        evidence = timing["evidence"]
        require(
            encode(timing) == encode(h5_workloads._report("passed", evidence))
            and evidence["edition_id"] == h5_workloads.profile(task)["edition_id"],
            "different calibration",
        )
        h5_workloads._check_controls(evidence)
    result = compile_proof(task, spec, design, runs, _authors(spec), checks, timing)
    result["edition"] = _edition(spec, task, checks, result["decision"], result["observations"])
    result["family_id"] = task["source_family_id"]
    return result


def freeze(first, second, private):
    require(first.resolve() != second.resolve(), "same replay directory")
    _ancestry(catalog())
    inputs = {spec["task_id"]: prepare(spec, private) for spec in catalog()}
    manifests = []
    prior_ids = set()
    for directory in (first, second):
        report = json.loads((directory / "report.json").read_bytes())
        rows = []
        editions = []
        for spec in catalog():
            tid = spec["task_id"]
            path = directory / tid
            result = json.loads((path / "validation.json").read_bytes())
            require(
                encode(result) == encode(_replay(spec, path, inputs[tid])),
                "raw control receipts disagree with proof",
            )
            proof = result["proof"]
            decision = h5_proof.assess(tid, proof)
            need(decision == result["decision"] and decision["eligible"], "unverified decision")
            controls = proof["masks"] + [proof["alternative"]] + proof["shortcuts"]
            if proof["performance"]:
                controls.append(proof["performance"]["slow"])
            ids = {c["run_id"] for c in controls}
            require(ids.isdisjoint(prior_ids), "control replay reused")
            prior_ids.update(ids)
            rows.append(dict(task_id=tid, family_id=result["family_id"], proof=proof, split="dev"))
            edition = result["edition"]
            require(
                edition["edition_id"]
                == key("h5-edition", {k: v for k, v in edition.items() if k != "edition_id"})
                and edition["task_id"] == tid
                and edition["tests_root"] == proof["tests_root"]
                and edition["observations"] == result["observations"],
                "edition drift",
            )
            editions.append(edition)
        selection = h5_proof.select(rows)
        require(report == dict(selection, editions=editions, errors={}), "changed study manifest")
        need(selection["state"] == "ready", "pilot shortage")
        by_id = {e["task_id"]: e for e in editions}
        manifests.append(
            dict(
                tasks=[
                    dict(
                        family=s["family_id"],
                        task_id=s["task_id"],
                        edition_id=by_id[s["task_id"]]["edition_id"],
                        tier=s["tier"],
                        performance=s["kind"] == "performance",
                    )
                    for s in selection["seats"]
                ]
            )
        )
    need(manifests[0] == manifests[1], "different control replays")
    return h5_calibration.freeze(manifests[0], POLICY)
