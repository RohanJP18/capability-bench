"""Recompute decisions from evidence without re-running a model or candidate code."""

import json
from collections import Counter
from statistics import median

from .curation import curate
from .evaluation import POLICY, replay, summarize
from .generation import checks, task_view, tree
from .partition import assignment
from .sources import REPOS, ROOT, dump, sha, snapshot_id
from .verification import connect, expected, read


def require(condition, label):
    if not condition:
        raise ValueError(label)


def audit_control(row, observations, gold):
    prefix = row["repo"] + "/"
    require(row["repeats"] >= 2, "missing repetition")
    require(
        observations[prefix + "reference"] == gold == observations[prefix + row["alternate"]],
        "positive control",
    )
    nop = observations[prefix + row["id"]]
    require(nop.keys() == gold.keys(), "missing observation")
    failed = {k for k in gold if nop[k] != gold[k]}
    visible = {f"{fn}/{i}" for fn, i in row["visible"].items()}
    require(set(row["visible"]) == set(row["functions"]) and visible <= failed, "public witness")
    require(
        failed == set(row["failed"]) and set(gold) - failed == set(row["pass_to_pass"]),
        "regression labels",
    )
    hidden = failed - visible
    require(hidden and row["pass_to_pass"] and hidden == set(row["fail_to_pass"]), "hidden labels")
    for key in row["functions"]:
        require(any(k.startswith(key + "/") for k in hidden), "missing private witness")
    negatives = row["negative"]
    for key in negatives if isinstance(negatives, list) else [negatives]:
        mutant = observations[prefix + key]
        require(
            mutant.keys() == gold.keys()
            and mutant != nop
            and any(mutant[k] != gold[k] for k in hidden),
            "weak negative control",
        )


def verify_masks(row):
    weights = row["loss_mask"]
    require(sum(weights) > 0 and len(weights) == len(row["messages"]), "mask shape")
    for w, m in zip(weights, row["messages"], strict=True):
        require(w in (0, 1) and (not w or m["role"] == "assistant"), "target outside assistant")


def audit():
    import pyarrow.parquet as pq

    db = connect()
    require(db.execute("PRAGMA integrity_check").fetchone() == ("ok",), "sqlite integrity")
    cfg = json.loads((ROOT / "protocol.json").read_text())
    pid = cfg.pop("id")
    require(
        snapshot_id(cfg) == pid and read(db, "protocol/" + pid)["frozen"] == cfg, "protocol drift"
    )
    require(snapshot_id(POLICY.read_text(encoding="utf8")) == cfg["policy"], "policy drift")
    meta = read(db, "qualification")["run"]
    controls = read(db, "observations")
    candidates = read(db, "candidates")
    partition = read(db, "partition")
    require(snapshot_id(partition) == cfg["partition"], "partition drift")
    require(meta["manifest"] == snapshot_id(candidates), "candidate drift")
    require(meta["checks"] == snapshot_id({repo: checks(repo) for repo in REPOS}), "verifier drift")
    baseline = json.loads((ROOT / "baseline.json").read_text())
    history = read(db, "history")
    for repo, (_, _, fix, _) in REPOS.items():
        for fixed in range(1 + bool(fix)):
            snap = baseline[repo + ("-fixed" if fixed else "")]
            require(
                snap["tree"] == snapshot_id(tree(repo, not fixed))
                and snap["repeat"] == 2
                and not snap["code"]
                and not snap["failed"],
                "native controls",
            )
        if fix:
            h = history[repo]
            require(
                set(h["fail_to_pass"] + h["pass_to_pass"]) == set(snap["passed"])
                and len(h["fail_to_pass"]) == 1,
                "historical regression",
            )
    runtime = read(db, "runtime")["report"]
    require(
        set(runtime["native_alternate"]) == set(REPOS)
        and all(v["pass"] for v in runtime["native_alternate"].values()),
        "native alternates",
    )
    require(runtime["batch_reset"] == [dict(initial="old", written="new", uid=65534)] * 2, "reset")
    count = 0
    splits = {}
    seen = set()
    for i, row in candidates.items():
        if row["status"] != "qualified":
            continue
        audit_control(row, controls, expected(row["repo"]))
        count += 1
        if i in partition:
            record = partition[i]
            require(row.items() <= record.items(), "partition disagrees with candidate")
            require(assignment(row["repo"]) == record["split"], "wrong split")
            marks = tuple(record["prints"])
            require(marks not in seen, "duplicate repair")
            seen.add(marks)
            for mark in marks:
                require(splits.setdefault(mark, record["split"]) == record["split"], "leak")
    require(count == meta["qualified"] and len(seen) == len(partition), "lost evidence")

    def stage(key):
        return read(db, key + "/" + pid)

    attempts, grades, runs, gates = map(stage, ("attempts", "grades", "runs", "native"))
    for key, a in attempts.items():
        t = a["task"]
        row = partition[t]
        require(
            a["prompt"] == dump(task_view(row)) and a["split"] == row["split"],
            "prompt or split drift",
        )
        if a["status"] != "graded":
            require(a["reward"] is None, "infrastructure scored")
            continue
        gold = expected(row["repo"])
        observed = grades[key]
        require(gold.keys() == observed.keys(), "grade evidence")
        if a["policy"] == "search":
            files = replay(row, a["events"])
            require(
                snapshot_id(files) == runs[t]["submission"] and runs[t]["events"] == a["events"],
                "replay",
            )
        else:
            require(observed == controls[row["repo"] + "/" + t], "NOP did not reproduce")
        if observed == gold:
            require(a["policy"] == "search", "vacuous NOP")
            repo = row["repo"]
            digest = snapshot_id([repo, {k: v for k, v in files.items() if v != tree(repo)[k]}])
            require(digest == a["native"], "native grade refers to different submission")
        passed = observed == gold and gates[a["native"]]["pass"]
        require(int(passed) == a["reward"], "reward")
    require(
        summarize(cfg["ids"], list(attempts.values())) == stage("evaluation")["result"]["summary"],
        "pair report",
    )
    exported = stage("curated")
    selected, excluded = curate(attempts.values())
    require(exported == {r["task_id"]: r for r in selected}, "selection drift")
    manifest = stage("export")["manifest"]
    require(excluded == manifest["exclusions"], "exclusion counts")
    for t, row in exported.items():
        require(partition[t]["split"] == "train", "held-out training data")
        verify_masks(row)
    base = ROOT / "scripted" / pid
    for file, digest in manifest["files"].items():
        require(sha((base / file).read_bytes()) == digest, "artifact digest")
    require(
        list(exported.values())
        == pq.read_table(base / "train.parquet").to_pylist()
        == [json.loads(line) for line in (base / "train.jsonl").read_text().splitlines()],
        "roundtrip",
    )
    by_function = {}
    for example in attempts.values():
        if example["policy"] != "search" or example["status"] != "graded":
            continue
        for name in example["functions"]:
            stats = by_function.setdefault(name, dict(pairs=0, wins=0, ties=0, losses=0))
            baseline_reward = attempts[example["task"] + "/nop"]["reward"]
            if baseline_reward is None:
                continue
            delta = example["reward"] - baseline_reward
            stats["pairs"] += 1
            stats[{1: "wins", 0: "ties", -1: "losses"}[delta]] += 1
    (ROOT / "function_membership.json").write_text(dump(by_function))
    lengths = [len(v["events"]) for v in runs.values()]
    report = dict(
        protocol=pid,
        qualified=count,
        retained=len(partition),
        replayed=sum(
            a["policy"] == "search" and a["status"] == "graded" for a in attempts.values()
        ),
        recomputed_rewards=sum(a["status"] == "graded" for a in attempts.values()),
        verified_rows=len(exported),
        actions_median=median(lengths),
        actions_max=max(lengths),
        live_shell=runtime["live_shell"],
        joint_alternate_passes=sum(v["count"] for v in runtime["native_alternate"].values()),
        native_vetoes=sum("native" in a and not a["reward"] for a in attempts.values()),
        native_checks=len(gates),
        cases={k: len(checks(k)) for k in REPOS},
        native_rejections=sum(not v["pass"] for v in gates.values()),
        origins=Counter(partition[t]["origin"] for t in exported),
    )
    (ROOT / "audit.json").write_text(dump(report))
    db.close()
    print(dump(report))


if __name__ == "__main__":
    audit()
