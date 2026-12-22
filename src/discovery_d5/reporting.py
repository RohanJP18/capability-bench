"""Persisted evidence only. Candidate failures always require independent adjudication."""

import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing, nullcontext
from statistics import median

from capability_bench.analysis.readiness import analyze
from capability_bench.evaluation.result_store import encode
from capability_bench.randomness import digest

from .policy import BASE, CORE, STAGE_CAP, N, r
from .tasks import grade


def reader(path):
    if not path.is_file() or path.resolve() != path.absolute() or path.stat().st_nlink != 1:
        raise ValueError("Missing or redirected results")
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    db.execute("BEGIN")
    return db


def progress(path, protocol, *, offset=0, previous=0, projected=False):
    total = N - offset
    core = CORE - offset
    if not path.exists():
        return dict(status="no experiment database", remaining=total)
    with closing(reader(path)) as db:
        raw, n, cost, halt = db.execute("SELECT protocol,requests,spent,halted FROM run").fetchone()
        if digest(json.loads(raw)) != digest(protocol):
            raise ValueError("Protocol changed")
        finished, ok, bad, exc = db.execute(
            "SELECT count(*),sum(reward=1),sum(reward=0),sum(reward IS NULL) FROM results"
        ).fetchone()
        current = db.execute("SELECT descriptor FROM jobs WHERE status='running'").fetchone()
        rows = protocol["plan"]["rows"]
        if projected and halt == "uncertain":
            halt = None
        if not current and not halt and core <= finished < total and finished % 4 == core % 4:
            group = rows[finished // 2 : finished // 2 + 2]
            if (
                previous
                + cost
                + 2 * sum((row["prompt_bytes"] + 1024) * 2500 + 40960000 for row in group)
                > STAGE_CAP
            ):
                halt = "paired_budget"
        if current:
            item = json.loads(current[0])
            job = [item["cell"], item["model"]["name"]]
        elif finished < total:
            pos = finished // 2
            job = [rows[pos]["cell"], protocol["models"][(finished + pos) % 2].name]
        else:
            job = None
        sec = (
            db.execute(
                "SELECT avg(max(60.0,latency)) FROM attempts WHERE latency IS NOT NULL"
            ).fetchone()[0]
            or 60
        )
        return dict(
            completed=finished,
            remaining=total - finished,
            active_or_next=job,
            active=bool(current),
            scored_success=ok or 0,
            scored_zero=bad or 0,
            excluded=exc or 0,
            attempts=n,
            stage_nano=cost,
            cumulative_usd=(BASE + previous + cost) / 1e9,
            halt=halt,
            eta_minutes=None if halt else round((total - finished) * sec / 60, 1),
        )


def category(reason, reward, text, diagnostic=None):
    if reward is None:
        return diagnostic or ("invalid_task" if reason == "invalid_task" else reason)
    if reward:
        return "success"
    if reason in ("refusal", "truncated"):
        return reason
    if reason == "format":
        try:
            json.loads(text)
        except (ValueError, RecursionError):
            return "invalid_json"
        return "contract"
    return "semantic_candidate"


def observations(path, batch, pricing, protocol, spec, ledger, strict=True, *, connection=None):
    jobs = r._jobs(batch, pricing, protocol, spec)
    tasks = {t.code: t for t in batch.tasks}
    with nullcontext(connection) if connection is not None else closing(reader(path)) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchall()
        ):
            raise ValueError("Corrupt experiment")
        raw, count, spent, halt = db.execute(
            "select protocol,requests,spent,halted from run"
        ).fetchone()
        if raw != encode(protocol) or (strict and halt):
            raise ValueError("Run mismatch or halt")
        attempts = db.execute("SELECT * FROM attempts ORDER BY rowid").fetchall()
        results = {
            x[0]: x[1:] for x in db.execute("SELECT job,status,reward,reason,artifact FROM results")
        }
        logical = list(db.execute("SELECT id,descriptor,status FROM jobs ORDER BY rowid"))
    n = len(attempts)
    if (
        n != count
        or n > N
        or len(ledger) != n
        or sum(x[7] for x in attempts) != spent
        or len(results) != n
    ):
        raise ValueError("Partial settlement")
    if len(logical) not in (n, n + 1):
        raise ValueError("Unexplained job")
    for i, (key, desc, status) in enumerate(logical):
        if i >= len(jobs) or (key, desc) != jobs[i][:2]:
            raise ValueError("Unapproved job")
        if i >= n and (
            status not in ("ready", "running")
            or (path.with_name(path.name + ".artifacts") / (key + ".json")).exists()
        ):
            raise ValueError("Unsafe orphan")
    if len(logical) < n:
        raise ValueError("Missing logical result")
    output = []
    for i, (a, c) in enumerate(zip(attempts, ledger, strict=True)):
        k, desc, body, model, tokens, amount = jobs[i]
        d = json.loads(desc)
        if (
            a[:3] != (k, 0, 0)
            or a[6] != amount
            or a[8] != tokens
            or c[:6] != (encode((k, 0, 0)), spec.stage, a[5], amount, a[7], tokens)
        ):
            raise ValueError("Physical accounting mismatch")
        status, reward, reason, h = results[k]
        if status != logical[i][2] or (
            strict and (status != "completed" or a[5] != "ok" or reward is None)
        ):
            raise ValueError("Review unresolved outcome")
        file = path.with_name(path.name + ".artifacts") / (k + ".json")
        if not file.is_file() or file.resolve() != file or file.stat().st_nlink != 1:
            raise ValueError("Missing evidence")
        raw = file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != h:
            raise ValueError("Artifact hash mismatch")
        (event,) = json.loads(raw)
        task = tasks[d["cell"]]
        if event["prompt"] != task.text or event["body_sha256"] != body:
            raise ValueError("Request changed")
        ans = event.get("response") or {}
        text = ans.get("text", "")
        if reward is not None:
            if (
                status != "completed"
                or ans != json.loads(a[9])
                or type(ans["inputs"]) is not int
                or type(ans["outputs"]) is not int
                or not 0 <= ans["inputs"] <= tokens - 4096
                or not 0 <= ans["outputs"] <= 4096
                or ans["model"] != model
                or ans["inputs"] * 2500 + ans["outputs"] * 10000 != a[7]
                or a[7] != c[8]
                or a[5] != "ok"
            ):
                raise ValueError("Incorrect reply or settlement")
            if ans["finish"] == "stop":
                result = grade(task, text)
                why = (
                    "success"
                    if result.reward
                    else "format"
                    if not result.format_valid
                    else ",".join(result.violations)
                )
                if why == "value":
                    why = "state_mismatch"
                if (
                    result.reward != reward
                    or why != reason
                    or json.loads(encode(result)) != event["verification"]
                ):
                    raise ValueError("Disputed verifier result")
            elif reward or reason != {"length": "truncated", "refusal": "refusal"}.get(
                ans["finish"]
            ):
                raise ValueError("Finish mismatch")
        output.append(
            dict(
                d,
                model=model,
                job=k,
                reward=reward,
                reason=reason,
                category=category(reason, reward, text, event.get("failure_code")),
                inputs=ans.get("inputs"),
                outputs=ans.get("outputs"),
                latency=a[-1],
                cost=a[7],
                artifact=str(file),
                diagnostic=event.get("failure_code"),
            )
        )
    return output


def summary(rows):
    c = Counter(x["category"] for x in rows)
    n = c["semantic_candidate"] + c["success"]
    times = sorted(x["latency"] for x in rows if x["latency"] is not None)
    return dict(
        attempts=len(rows),
        categories=c,
        scored=sum(x["reward"] is not None for x in rows),
        zeros=sum(x["reward"] == 0 for x in rows),
        excluded=sum(x["reward"] is None for x in rows),
        semantic_n=n,
        semantic_candidate_rate=c["semantic_candidate"] / n if n else None,
        roots=len({x["lineage"] for x in rows}),
        tasks=len({x["cell"] for x in rows}),
        candidate_roots=len({x["lineage"] for x in rows if x["category"] == "semantic_candidate"}),
        inputs=sum(x["inputs"] or 0 for x in rows),
        outputs=sum(x["outputs"] or 0 for x in rows),
        accounted_nano=sum(x["cost"] for x in rows),
        median_s=median(times) if times else None,
        p95_s=times[(95 * len(times) - 1) // 100] if times else None,
        exclusion_rate=sum(x["reward"] is None for x in rows) / len(rows) if rows else None,
    )


def report(path, prepared, ledger, verified=()):
    obs = observations(path, *prepared, ledger, strict=False)
    common = analyze(path)
    groups = defaultdict(list)
    pairs = defaultdict(dict)
    proxy = defaultdict(lambda: defaultdict(list))
    queue = {}
    arms = defaultdict(dict)
    for x in obs:
        m = x["model"]
        for f in [
            "model",
            "family",
            "group",
            "variant",
            "lineage",
            "origin",
            "old_gate",
            "cell",
            "reason",
            "category",
            "branch",
        ]:
            groups[f + "=" + x[f]].append(x)
            if f != "model":
                groups[m + "/" + f + "=" + x[f]].append(x)
        if x["category"] == "semantic_candidate":
            queue[x["job"]] = {k: x[k] for k in ("model", "cell", "reason", "lineage", "artifact")}
        if x["category"] in ("semantic_candidate", "success"):
            pairs[x["cell"]][m] = x["reward"]
            if x["pair"]:
                arms[m, x["family"], x["branch"], x["pair"]][x["variant"]] = x["reward"]
            for k, v in x["features"].items():
                groups[f"{m}/{x['family']}/{k}={v}"].append(x)
                if type(v) in (int, float) and x["group"] == "generated":
                    proxy[f"{m}/{x['family']}/{k}"][x["lineage"]].append((v, 1 - x["reward"]))
    if len(set(verified)) != len(verified) or not set(verified) <= queue.keys():
        raise ValueError("Unrecognized adjudication")
    confirmed = {queue[k]["lineage"] for k in verified}
    metrics = summary(obs)
    both = [p for p in pairs.values() if len(p) == 2]
    auc = {}
    for name, roots in proxy.items():
        points = [(sum(x for x, y in vs) / len(vs), max(y for x, y in vs)) for vs in roots.values()]
        wins = [x for x, y in points if y]
        passes = [x for x, y in points if not y]
        auc[name] = dict(
            roots=len(points),
            candidate_roots=len(wins),
            auc=sum((x > y) + 0.5 * (x == y) for x in wins for y in passes)
            / (len(wins) * len(passes))
            if wins and passes
            else None,
        )
    contrasts = defaultdict(Counter)
    for (m, f, branch, _), v in arms.items():
        if set(v) == {"B", "V"}:
            contrasts[f"{m}/{f}/{branch}"][f"base_{v['B']}_mutation_{v['V']}"] += 1
    return dict(
        totals=metrics,
        semantic_arm_pairs=contrasts,
        planned_roots=len({x["lineage"] for x in prepared[0].manifest["rows"]}),
        planned_tasks=len(prepared[0].tasks),
        unattempted_cells=sorted({t.code for t in prepared[0].tasks} - {x["cell"] for x in obs}),
        unexecuted=prepared[-1].max_n - len(obs),
        by_group={k: summary(v) for k, v in groups.items()},
        observations=obs,
        paired_semantic=len(both),
        disagree=sum(len(set(p.values())) == 2 for p in both),
        both_wrong=sum(not any(p.values()) for p in both),
        protocol_pairs=common["paired_lineages"],
        within_model_pairs={k: v["contrasts"] for k, v in common["models"].items()},
        exploratory_higher_proxy_auc_by_root=auc,
        adjudication_queue=queue,
        verified_f1=len(verified),
        verified_roots=len(confirmed),
        cost_per_verified_usd=metrics["accounted_nano"] / 1e9 / len(verified) if verified else None,
        verified_roots_per_100=100 * len(confirmed) / len(obs) if obs else None,
    )
