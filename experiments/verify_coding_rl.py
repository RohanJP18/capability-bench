"""Portable verification. Offline by default. Docker only when requested."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .coding_rl import learning, live, source_run
from .coding_rl.contracts import Job, digest, fingerprint, unpack
from .coding_rl.environment import RepairEnv
from .coding_rl.evidence import describe
from .coding_rl.runner import manifest
from .coding_rl.validation import inspect_job, mutations
from .coding_rl_temperature import paired


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def lines(p):
    with p.open(encoding="utf8") as stream:
        for row in stream:
            yield json.loads(row)


def integrity(root, hashes):
    for path, h in hashes.items():
        f = (root / path).resolve()
        if (
            not f.is_relative_to(root.resolve())
            or not f.is_file()
            or hashlib.sha256(f.read_bytes()).hexdigest() != h
        ):
            raise ValueError(f"file mismatch {path}")


def expect(ok, desc):
    if not ok:
        raise ValueError(desc)


def check_edit(card, r):
    job = Job(**card["job"])
    env = RepairEnv()
    expect(
        digest(env.reset(job)) == card["public"]
        and digest(job.build()) == r["task"] == card["task"],
        "assignment",
    )
    if r["reward"] is not None:
        result = env.step(unpack(r["response"]))
        expect((result.reward, result.reason) == (r["reward"], r["reason"]), "decision")
    else:
        expect(
            r["reason"] == "interrupted_unknown" and r["unresolved_nano"] == live.HOLD, "exclusion"
        )


def training(folder):
    config = read(folder / "training.json")
    refs = {t: Job(f, level, s, i) for s, f, level, i, t in read(folder / "manifest.json")}
    count = 0
    with closing(
        sqlite3.connect((folder / "learning.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        for r in config["runs"]:
            w = {}
            selected = {}
            if r["chosen"] == 0:
                selected = w.copy()
            for step, t, raw, rs in db.execute(
                "select seq,task,masks,rewards from episodes where seed=? order by seq",
                (r["seed"],),
            ):
                masks = json.loads(raw)
                job = refs[t]
                task = job.build()
                expect(job.split == "train" and digest(task) == t, "training task mismatch")
                scores = [int(job.module.verify(task, job.module.trusted(task, m))) for m in masks]
                expect(scores == json.loads(rs), "training reward")
                learning.update(w, learning.features(task["public"]), masks, scores)
                if step + 1 == r["chosen"]:
                    selected = w.copy()
                count += len(masks)
            expected = read(folder / f"policy-{r['seed']}.json")
            expect(expected == dict(selected=selected, final=w), "policy")
    expect(count == config["train_rollouts"], "training sample count")
    return count


def run(root, full=False, docker=False):
    if (root / "SHA256.json").exists():
        integrity(root, read(root / "SHA256.json"))
    results = root / "results"
    scale = results / "coding-rl-scale"
    data = read(scale / "validation.json")
    expect(data["source"] == fingerprint(), "source drift")
    expect(data["mutants"] == mutations(), "mutant survival")
    rows = list(lines(scale / "audit.jsonl"))
    expect(len(rows) == data["accepted"] == 10000 and manifest(rows) == data["manifest"], "catalog")
    repeat = rows if full else rows[:12]
    for row in repeat:
        fresh = inspect_job(Job(**row["job"]), True)
        expect(
            fresh == {k: v for k, v in row.items() if k != "latency_ms"} and fresh["ok"],
            "task replay",
        )
    print("Verified catalog, 17 mutants and", len(repeat), "regenerated tasks", flush=True)
    live_dir = results / "coding-rl-live"
    scores = read(live_dir / "replayed.json")
    base = []
    all_costs = 0
    for phase in ["pilot", "confirmation", "temperature"]:
        temp = phase == "temperature"
        p = read(live_dir / (("confirmation" if temp else phase) + ".json"))
        if temp:
            td = results / "coding-rl-temperature"
            rows = list(lines(td / "traces.jsonl"))
            summary = read(td / "report.json")
            expect(paired(base, rows) == summary["paired"], "paired analysis")
        else:
            rows = list(lines(live_dir / f"{phase}-traces.jsonl"))
            summary = scores[phase]
            if phase == "confirmation":
                base = rows
        expect(describe(rows, p["group"]) == summary["overall"], "metrics drift")
        expect(len(rows) == len(p["order"]), "records")
        for r, (i, j) in zip(rows, p["order"], strict=True):
            expect([r["index"], r["repeat"]] == [i, j], "repeat index")
            check_edit(p["tasks"][i], r)
            if r["reward"] is not None:
                expect(
                    r["model"] == live.RESOLVED
                    and 400 * r["prompt_tokens"] + 1600 * r["completion_tokens"] == r["spend"],
                    "charge",
                )
                all_costs += r["spend"]
        print(phase, len(rows), "records reconciled", flush=True)
    for name in ["source", "wire"]:
        d = results / ("coding-rl-" + name)
        p = read(d / "protocol.json")
        rows = list(lines(d / "responses.jsonl"))
        report = read(d / "report.json")
        expect(sum(r["reward"] for r in rows) == report["passes"], "source report")
        for card, r in zip(p["tasks"], rows, strict=True):
            expect(r["task"] == card["task"], "source ID")
            expect(r["spend"] == 400 * r["prompt_tokens"] + 1600 * r["completion_tokens"], "cost")
            all_costs += r["spend"]
            if docker:
                a = source_run.grade(card, r["response"])
                expect((a.reward, a.reason) == (r["reward"], r["reason"]), "container result")
        print(name, len(rows), "Docker replays" if docker else "record checks only")
    if full:
        print("Training rewards replayed", training(results / "coding-rl-learn-release"))
    print("Standard-price estimate USD", all_costs / 1e9, "plus reserve", live.HOLD / 1e9)
    return all_costs


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--full", action="store_true")
    p.add_argument("--docker", action="store_true")
    a = p.parse_args()
    run(Path.cwd(), a.full, a.docker)
