"""Independent provenance audit and exports. No model inference, no endpoint changes."""

import json
import math
import sqlite3
from collections import Counter

from experiments.coding_rl_v2.package import digest, raw

from ..execution import Grader, key
from ..generation import tasks
from ..pilot import ROOT
from ..training import compute as c
from ..training import rl
from ..training.experiment import environment
from ..training.policy import action, schedule
from ..training.records import Study
from ..verification.audit import frozen
from . import paired, run

OUTPUT = ROOT / "evidence"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def save(name, x):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    file = OUTPUT / name
    if name.endswith(".jsonl"):
        data = "".join(raw(r) + "\n" for r in x)
    else:
        data = json.dumps(x, sort_keys=True, indent=2, allow_nan=False) + "\n"
    if file.exists():
        require(data.encode() == file.read_bytes(), "export drift " + name)
    else:
        with file.open("xb") as f:
            f.write(data.encode())


def verify_join(x, y, t):
    require(all(v == y[k] for k, v in x.items()) and x["id"] == t["id"], "row mismatch")
    if x["complete"]:
        require(y["grade_key"] == key(t, x["line"]), "execution key")
        expected = {"pass": 1, "mismatch": 0, "candidate_exit": 0, "deadline": 0, "format": 0}
        require(y["reward"] == expected.get(y["reason"]), "reason")
    else:
        require(
            y["reason"] == "truncated" and y["reward"] is None and "grade_key" not in y,
            "truncation",
        )


def check_adv(rows):
    copy = [dict(r) for r in rows]
    groups = rl.annotate(copy)
    for r, u in zip(rows, copy, strict=True):
        require(math.isclose(r["adv"], u["adv"], abs_tol=1e-8), "advantage")
    return groups


def verify_tokens(rows, ts, tok):
    prefixes = {t["id"]: c.observation(tok, t) for t in ts}
    lookup = {t["id"]: t for t in ts}
    require(len({r["trace_id"] for r in rows}) == len(rows), "duplicate trace")
    conn = sqlite3.connect((ROOT / "grades.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    try:
        for r in rows:
            prefix = prefixes[r["id"]]
            require(prefix == r["prefix"] and digest(prefix) == r["prompt_hash"], "observation")
            require(
                tok.decode(r["label"], skip_special_tokens=True) == r["text"]
                and action(r["text"]) == r["line"],
                "decode",
            )
            verify_join(r, r, lookup[r["id"]])
            if r["complete"]:
                grades = conn.execute(
                    "SELECT evidence FROM checks WHERE cachekey=? AND task=? AND line=?",
                    (r["grade_key"], r["id"], r["line"]),
                )
                require(
                    any(all(r[k] == v for k, v in json.loads(ev).items()) for (ev,) in grades),
                    "missing SQLite grade",
                )
    finally:
        conn.close()


def training(db, ts, lock, tok):
    training = [t for t in ts if t["split"] == "train"]
    results = {}
    trace = []
    for a in rl.ARMS:
        for s in c.SEEDS:
            name = f"{a}-{s}"
            run_info = rl.validate_branch(db, a, s, lock)
            history = {}
            summary = Counter()
            times = Counter()
            norms = []
            clips = []
            all_steps = []
            for j in range(6):
                k = f"{name}-round-{j}"
                outcome = db.read(k)
                rows = db.read(k + "-actions")["rows"]
                choice = s * 1000 + j * 10
                selected = schedule(training, a, history, choice)
                require(
                    [(r["id"], r["draw"]) for r in rows]
                    == [(t["id"], d) for t in selected for d in range(4)],
                    "schedule",
                )
                require(check_adv(rows) == outcome["groups"], "group")
                for i, r in enumerate(rows):
                    require(
                        (r["arm"], r["seed"], r["round"], r["rng"])
                        == (a, s, j, choice + 1 + i // 16),
                        "rng",
                    )
                    if r["reward"] is not None:
                        history.setdefault(r["id"], []).append(r["reward"])
                trace.extend(rows)
                summary.update(outcome["groups"])
                times.update({k: outcome[k] for k in ["sampling", "grading", "optimization"]})
                norms.extend(o["grad_norm"] for o in outcome["updates"])
                clips.extend(o["clip_fraction"] for o in outcome["updates"] if o["epoch"] == 1)
                all_steps.append(outcome)
            results[name] = dict(
                **run_info,
                groups=dict(summary),
                timing=dict(times),
                updates=len(norms),
                norms=norms,
                clip=clips,
                unique_tasks=len(history),
                round_logs=all_steps,
            )
    require(len(trace) == 1152, "GRPO budget")
    verify_tokens(trace, training, tok)
    save("grpo.json", results)
    save("training.jsonl", trace)


def testing(db, ts, config, tok):
    lock = run.freeze_eval(db, config)
    test = run.split(ts)
    lookup = {t["id"]: t for t in test}
    info = json.loads((ROOT / "freeze-reload.json").read_bytes())
    require(info["lock"] == lock, "reload drift")
    trace = []
    timing = []
    for a, s, b, g in run.batches(test):
        name = run.name(a, s, b)
        sample = db.read(name)
        cfg = sample["cfg"]
        require(
            cfg
            == dict(
                arm=a,
                seed=s,
                rng=run.seed(b),
                lock=lock,
                adapter=info["verified"][f"{a}-{s}"],
                ids=[t["id"] for t in g],
            ),
            "identity",
        )
        run.check_raw(sample["rows"], g, b, tok.eos_token_id)
        grade = db.read(name + "-grade")
        require(grade["sample_hash"] == digest(sample), "grade linkage")
        for x, y in zip(sample["rows"], grade["rows"], strict=True):
            require((x["arm"], x["seed"]) == (a, s), "model")
            verify_join(x, y, lookup[x["id"]])
            trace.append(y)
        timing.append(
            dict(
                name=name,
                sampling=sample["elapsed"],
                grading=grade["elapsed"],
                gpu=sample["peak_gpu"],
            )
        )
    require(len(trace) == 2600, "test budget")
    verify_tokens(trace, test, tok)
    save("test.jsonl", trace)
    save("test-timing.json", timing)
    save("scored-failures.jsonl", [r for r in trace if r["reward"] == 0])
    save("unscored.jsonl", [r for r in trace if r["reward"] is None])
    summary = analyze(trace)
    save("analysis.json", summary)
    return trace


def analyze(rows):
    result = {}
    for label, repos in [("all", run.CONF | run.OOD), ("confirmation", run.CONF), ("ood", run.OOD)]:
        sub = [r for r in rows if r["repo"] in repos]
        result[label] = paired.report(sub)
        for a, item in result[label]["arms"].items():
            part = [r for r in sub if r["arm"] == a]
            item.update(
                reasons=dict(Counter(r["reason"] for r in part)),
                successes=sum(r["reward"] == 1 for r in part),
                failures=sum(r["reward"] == 0 for r in part),
            )
    return result


def passing(rows):
    return sorted({(r["id"], r["line"]) for r in rows if r["reward"] == 1})


def robustness(rows):
    """Independent fixed seed plus 96 random cases. Never replace the original score."""
    # Keep the existing controls, then add a new deterministic random stream.
    ts = {r["id"]: r for r in tasks(seed=845903, draws=96) if r["split"] == "test"}
    attempts = passing(rows)
    grader = Grader()
    controls = [(t, t[k]) for t in ts.values() for k in ("new", "alternate", "old")]
    valid = grader.many(controls)
    require([r["reward"] for r in valid] == [1, 1, 0] * 40, "expanded fixture failed its controls")
    receipts = grader.many([(ts[i], line) for i, line in attempts])
    challenged = [
        dict(id=i, line=line, **r) for (i, line), r in zip(attempts, receipts, strict=True)
    ]
    save("supplement.json", dict(seed=845903, draws=96, controls=valid, passing=challenged))


def main():
    import sys

    from transformers import AutoTokenizer

    config = environment()
    ts = frozen()
    tok = AutoTokenizer.from_pretrained(ROOT / "model", local_files_only=True, padding_side="left")
    with Study() as db:
        training(db, ts, rl.lock_rl(db, config), tok)
        print("checked training schedules and tokens", flush=True)
        if "--training-only" in sys.argv:
            return
        rows = testing(db, ts, config, tok)
        print("verified held-out decisions", len(rows), flush=True)
        if "--supplement" in sys.argv:
            robustness(rows)
            print("expanded fixtures checked", flush=True)


if __name__ == "__main__":
    main()
