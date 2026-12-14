"""Read-only reporting. No dependency on generation or model clients."""

import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from itertools import combinations
from math import ceil
from pathlib import Path

from .metrics import aggregate, mean, paired


def timing(values):
    xs = sorted(x for x in values if x is not None)
    return {
        "n": len(xs),
        "mean": mean(xs),
        "p50": xs[ceil(0.5 * len(xs)) - 1] if xs else None,
        "p95": xs[ceil(0.95 * len(xs)) - 1] if xs else None,
    }


def reader(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.execute("BEGIN")
    return db


def generation(path, manifest):
    with closing(reader(path)) as db:
        if db.execute("SELECT hash FROM manifest").fetchall() != [(manifest,)]:
            raise ValueError("Different catalog")
        counts = dict(db.execute("SELECT reason,count(*) FROM attempts GROUP BY reason"))
        total = sum(counts.values())
        accepted = counts.get("unique", 0) + counts.get("variant", 0)
        return {
            "attempts": total,
            "counts": counts,
            "rejected_fraction": (1 - accepted / total if total else None),
            "gates": dict(db.execute("SELECT status,count(*) FROM validation GROUP BY status")),
            "oracle_s": timing(r[0] for r in db.execute("SELECT elapsed FROM oracle_cache")),
            "hits": db.execute("SELECT sum(hit) FROM attempts").fetchone()[0],
        }


def report(path: Path, catalog=None):
    with closing(reader(path)) as db:
        protocol, requests, spent, halt = db.execute(
            "SELECT protocol,requests,spent,halted FROM run"
        ).fetchone()
        protocol = json.loads(protocol)
        models = {m["name"]: defaultdict(list) for m in protocol["models"]}
        if len(models) != len(protocol["models"]):
            raise ValueError("Model labels ambiguous")
        reasons = defaultdict(Counter)
        excluded = defaultdict(Counter)
        elapsed = []
        verification = []
        diagnostic = defaultdict(Counter)
        failures = []
        observed = defaultdict(dict)
        root = path.with_name(path.name + ".artifacts")
        rows = db.execute("""SELECT j.id,j.descriptor,j.status,r.reward,r.reason,r.artifact,
            r.elapsed,r.status FROM jobs j LEFT JOIN results r ON j.id=r.job ORDER BY j.id""")
        for job, desc, status, reward, reason, h, latency, result_status in rows:
            d = json.loads(desc)
            m = d["model"]["name"]
            key = (d["family"], d["cell"], d["task"])
            values = models[m][key]
            events = []
            if h:
                if len(job) != 64 or not all(c in "0123456789abcdef" for c in job):
                    raise ValueError("Invalid job key")
                target = root / (job + ".json")
                raw = target.read_bytes() if target.is_file() else b""
                if hashlib.sha256(raw).hexdigest() != h:
                    status = reason = "corrupt"
                else:
                    events = json.loads(raw)
            elapsed.append(latency)
            if status != "completed" or result_status != status or not h:
                excluded[m][reason if status == result_status and reason else status] += 1
                continue
            if reward not in (0, 1):
                raise ValueError("Missing score")
            values.append(reward)
            observed[m][key + (d["attempt"],)] = reward
            reasons[m][reason] += 1
            for event in events:
                verification.append(event.get("verify_s"))
                for k, v in event.get("verification", {}).get("counts", []):
                    diagnostic[m][k] += v
                for k, v in event.get("diagnostic", {}).items():
                    diagnostic[m][f"{k}={v}"] += 1
            if reward == 0:
                failures.append({"model": m, "task": key[2], "job": job, "reason": reason})
        summary = {}
        rates = {}
        for m, data in models.items():
            s = aggregate(data)
            rates[m] = {r["task"]: r["rate"] for r in s["samples"] if r["valid"]}
            valid = sum(reasons[m].values())
            success = sum(sum(v) for v in data.values())
            summary[m] = s | {
                "attempted": valid + sum(excluded[m].values()),
                "scored": valid,
                "successful": success,
                "pooled": success / valid if valid else None,
                "excluded": dict(excluded[m]),
                "outcomes": dict(reasons[m]),
                "diagnostics": dict(diagnostic[m]),
            }
        usage = Counter()
        physical = []
        for status, response, latency in db.execute("SELECT status,response,latency FROM attempts"):
            usage[status] += 1
            physical.append(latency)
            if response:
                r = json.loads(response)
                usage["inputs"] += r["inputs"]
                usage["outputs"] += r["outputs"]
            else:
                usage["unknown_usage"] += 1
        stats = [
            json.loads(row[0]) for row in db.execute("SELECT stats FROM telemetry ORDER BY id")
        ]
        for s in stats:
            s["finalized_per_s"] = s["finalized"] / s["elapsed_s"] if s["elapsed_s"] else None
        return {
            "protocol": protocol,
            "requests": requests,
            "accounted_nanodollars": spent,
            "halted": halt,
            "models": summary,
            "usage": dict(usage),
            "latency_s": timing(physical),
            "rollout_s": timing(elapsed),
            "verifier_s": timing(verification),
            "runs": stats,
            "pairs": [
                {
                    "left": a,
                    "right": b,
                    "task": paired(rates[a], rates[b]),
                    "binary": paired(observed[a], observed[b]),
                }
                for a, b in combinations(models, 2)
            ],
            "generation": generation(catalog, protocol["manifest"]) if catalog else None,
            "failure_candidates": failures,
        }


def publish(db, catalog, output):
    data = report(db, catalog)
    output.mkdir(exist_ok=False)
    candidates = data.pop("failure_candidates")
    for name, value in (
        ("summary", data),
        (
            "selected_failures",
            {
                "selection": "observed scored zeros only, unconfirmed",
                "manifest": data["protocol"]["manifest"],
                "rows": candidates,
            },
        ),
    ):
        (output / (name + ".json")).write_text(json.dumps(value, indent=2, sort_keys=True), "utf8")
    p = data["protocol"]
    lines = [
        f"# {p['stage']} | {p['experiment']} | {p['limits']['mode']}",
        f"Manifest {p['manifest']}",
        "",
        "Task means weighted equally. Macro averages covered families. "
        "Scripted observations support no iid interval or pass@k estimate. "
        "Cells show structural settings only. Bars scale from 0 to 100%.",
        "",
        "| Model | Attempted | Scored | Success | Excluded | Micro | Macro |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for m, s in data["models"].items():
        lines.append(
            f"|{m}|{s['attempted']}|{s['scored']}|{s['successful']}|"
            f"{sum(s['excluded'].values())}|{s['micro']}|{s['macro_family']}|"
        )
    lines += ["", "| Model | Cell | Tasks | Rate | Curve |", "|---|---|---:|---:|---|"]
    for m, s in data["models"].items():
        for cell, v in s["cells"].items():
            n = round(20 * v["rate"])
            lines.append(f"|{m}|{cell}|{v['n']}|{v['rate']:.1%}|" + "█" * n + "░" * (20 - n) + "|")
    for pair in data["pairs"]:
        lines += [
            "",
            f"{pair['left']} minus {pair['right']} across {pair['task']['n']} "
            f"shared tasks gives {pair['task']['delta']}.",
        ]
    lines += [
        "",
        "See summary.json for protocol, exclusions, timing and usage. "
        "selected_failures.json is a filtered diagnostic set only.",
    ]
    (output / "report.md").write_text("\n".join(lines) + "\n", "utf8")
