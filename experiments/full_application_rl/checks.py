"""Recompute coverage, artifact and grade joins without generating a new policy action."""

import hashlib
import json

from experiments.capability_training.pilot import FROZEN
from experiments.capability_training.rollouts import harbor
from experiments.coding_rl_v2.package import tree_hash

from . import catalog, dataset, gates, independent, pilot, portable, runtime, validation
from . import policy as p
from .core import ROOT, digest, original, reset
from .generation import factory as f
from .replay import advance, require


def grade(ev, n):
    reason = ev["reason"]
    code = ev.get("exit")
    if reason == "infrastructure":
        require(ev["reward"] is None and runtime.classify(code) == "infrastructure", "infra")
    elif reason in {"candidate_exit", "deadline"}:
        require(ev["reward"] == 0 and runtime.classify(code) == reason, "program exit")
    else:
        flags = ev["cases"]
        if flags is not None:
            require(len(flags) == n and all(i in (0, 1) for i in flags), "case vector")
        passed = int(bool(flags) and all(flags))
        require(
            code == 0 and ev["reward"] == passed and reason == ("pass" if passed else "mismatch"),
            "verdict",
        )


def control(task, m, records, revised):
    require(independent.matches(task, m) and independent.accept(records), "control semantics")
    for r in records:
        mask = r["mask"]
        files = f.apply(task, mask)
        require(digest(files) == r["identity"], "control snapshot")
        if revised:
            grade(r, m["cases"])
            require(
                r["key"] == dataset.key(task, files)
                and r["cases"] == [int(i not in m["fails"][mask]) for i in range(m["cases"])],
                "control join",
            )


def application(files):
    return digest({k: hashlib.sha256(v.encode()).hexdigest() for k, v in files.items()})


def harbor_check(ev, files, initial, source, root=None, task=None):
    changes = {k: v for k, v in files.items() if initial[k] != v}
    require(
        ev["source"] == source
        and ev["app"] == application(files)
        and ev["submission"] == application(changes)
        and ev["reward"] in (0, 1)
        and ev["harbor"] == "0.28.0"
        and ev["verifier_mode"] == "separate"
        and ev["retries"] == 0
        and ev["exit"] == 0
        and ev["agent"] == "patch-replay",
        "Harbor receipt",
    )
    if task:
        require(
            ev["identity"] == digest(files) and ev["checksum"] == harbor.STAGED_CHECKSUM[task],
            "artifact",
        )
    if root is not None:
        for field, name in (("staged", "task"), ("submission", "submission"), ("plugin", "plugin")):
            require(ev[field] == tree_hash(root / name), "stage " + field)
        receipt = (
            harbor._receipt(root, ev["app"], task)
            if task
            else portable.receipt(root, ev["app"], ev["checksum"])
        )
        require(all(ev.get(k) == v for k, v in receipt.items()), "raw trial")


def handoffs(db, local):
    pilot.gate(db)
    for i in (1, 2):
        for mode in ("nop", "ref", "alt"):
            k = f"control-{mode}{i}"
            row = db.get(k)
            v = original(i)
            e = reset(v, 0)
            for r in row["log"]:
                advance(e, r)
            require(
                e.log[0]["status"] == "invalid" and e.log[2]["status"] == "executed", "recovery"
            )
            harbor_check(
                row["outcome"],
                e.submit(),
                v.files,
                FROZEN[i - 1],
                ROOT / "harbor" / k if local else None,
                f"task-{i}",
            )
    folder = ROOT / "portable"
    summary = json.loads((folder / "summary.json").read_bytes())
    require(summary["count"] == summary["passed"] == 18 and summary["ok"], "portable")
    for family, row in zip(f.SPLITS, summary["families"], strict=True):
        t = f.get(family, 0)
        source = tree_hash(folder / "tasks" / t["id"])
        require(
            row["private"] == digest(t) and digest(row["files"]) == source == row["source"],
            "export",
        )
        for ev, mask in zip(row["runs"], (7, 0, 8), strict=True):
            require(
                ev["mask"] == mask
                and ev["reward"] == int(mask != 7)
                and ev["artifact"] == ev["app"],
                "verdict",
            )
            root = folder / "runs" / family / ev["mode"] if local else None
            harbor_check(ev, f.apply(t, mask), f.expose(t).files, source, root)
    return {
        "original": 6,
        "portable": 18,
        "seconds": summary["seconds"],
        "digest": p.sha(folder / "summary.json"),
    }


def read(name):
    return json.loads((ROOT / "catalog/release" / (name + ".json")).read_bytes())


def second(rows, seed):
    require(seed == validation.SECOND, "second seed")
    for r in rows:
        task = f.get(r["family"], r["index"], seed=seed)
        require(independent.matches(task, r), "second seed binding")


def probes(commands):
    expected = {
        "identity": "pass",
        "role": "pass",
        "syntax": "candidate_exit",
        "nonfinite": "mismatch",
        "duplicate": "mismatch",
        "exit": "candidate_exit",
        "wall": "deadline",
        "bytes": "mismatch",
        "extra": "mismatch",
    }
    require({k: r["reason"] for k, r in commands.items()} == expected, "probe verdicts")
    for r in commands.values():
        grade(r, 1)


def controls(db):
    manifest = catalog.read()
    meta = read("summary")
    lock = meta["lock"]
    require(
        db.get("catalog-" + lock) == meta
        and catalog.validate(manifest) == meta["families"]
        and all(
            d["variants"] == d["fixed_outputs"] == d["distinct_rules"] == 168
            for d in meta["families"].values()
        ),
        "variants",
    )
    for prefix, expected in (
        ("admit-" + lock + "-", meta["manifest"]),
        ("second-", read("independent-seed")["manifest"]),
    ):
        batches = [r for i in range(126) for r in db.get(prefix + str(i))["rows"]]
        batches.sort(key=lambda x: x["id"])
        require(digest(batches) == expected, "batch manifest")
    expanded = db.get("cross-audit-v2")
    require(
        expanded == read("independent-seed")
        and expanded["wire"] == validation.wire()
        and expanded["wire"]["ok"]
        and validation.cross(manifest, batches) == 1008,
        "second fixtures",
    )
    second(batches, expanded["seed"])
    probes(expanded["commands"])
    bench = read("bench")
    for n, value in zip((1, 2, 4), bench, strict=True):
        require(
            value == db.get(f"throughput-{lock}-{n}")
            and value["selection"] == bench[0]["selection"]
            and value["variants"] == 96,
            "throughput",
        )
    first = db.get("runtime-audit")
    final = db.get("final-admission")
    old = read("isolated")
    new = read("executions")
    require(
        first == read("quality")
        and not first["failed"]
        and first["records"] == digest(old)
        and len(first["mutants"]) == 9
        and set(first["mutants"].values()) == {1008},
        "initial controls",
    )
    require(
        final == read("admission")
        and not final["failures"]
        and final["hash"] == digest(new)
        and final["lock"] == digest([runtime.SUPERVISOR, digest(manifest)])
        and all(final[k] == v for k, v in gates.profile(manifest).items()),
        "final controls",
    )
    for m, v1, v2 in zip(manifest, old, new, strict=True):
        t = f.get(m["family"], m["index"])
        require(
            v1 == db.get("isolated-" + t["id"])
            and v1["comparison"] == independent.compare(t["expected"])
            and not v1["comparison"]["errors"],
            "first join",
        )
        require(
            v2 == db.get("runtime2-" + t["id"]) and v2["lock"] == final["lock"] and v2["ok"],
            "second join",
        )
        control(t, m, v1["checks"], False)
        control(t, m, v2["records"], True)
    from . import invariants

    proof = invariants.run(write=False)
    require(proof == read("invariants"), "oracle invariants")
    return dict(
        summary=meta, bench=bench, second=expanded, initial=first, admission=final, invariants=proof
    )
