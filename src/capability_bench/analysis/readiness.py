"""M7-A descriptive analysis. Read persisted observations without a provider."""

import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from itertools import combinations

from ..randomness import digest
from .metrics import mean, paired
from .reporting import reader


def planned(protocol):
    plan = protocol["plan"]
    if digest(plan) != protocol["manifest"]:
        raise ValueError("Plan digest mismatch")
    fingerprint = digest(protocol)
    for row in plan["rows"]:
        for i in range(plan["repeats"]):
            for model in protocol["models"]:
                d = dict(protocol=fingerprint, model=model, attempt=i, **row)
                yield digest(d), d


def summarize_plan(protocol, records, skipped=0):
    expected = dict(planned(protocol))
    if len(expected) != protocol["plan"]["jobs"] or not records.keys() <= expected.keys():
        raise ValueError("Unexpected workload")
    models = {}
    for model in protocol["models"]:
        name = model["name"]
        counts = Counter(
            dict(planned=0, attempted=0, scored=0, successful=0, excluded=0, unexecuted=0)
        )
        reasons = Counter()
        groups = defaultdict(lambda: defaultdict(list))
        cells = defaultdict(set)
        pairs = defaultdict(lambda: defaultdict(dict))
        for key, d in expected.items():
            if d["model"]["name"] != name:
                continue
            counts["planned"] += 1
            if d["pair"]:
                pairs[d["pair"]][d["variant"]]
            if key not in records or not records[key]["attempted"]:
                counts["unexecuted"] += 1
                reasons[records.get(key, {}).get("reason", "not_scheduled")] += 1
                continue
            counts["attempted"] += 1
            row = records[key]
            reasons[row["reason"]] += 1
            score = row["reward"]
            if score is None:
                counts["excluded"] += 1
                continue
            if type(score) is not int or score not in (0, 1):
                raise ValueError("Nonbinary reward")
            counts["scored"] += 1
            counts["successful"] += score
            cells[d["cell"]].add(d["lineage"])
            groups[d["lineage"]][d["task"]].append(score)
            if d["pair"]:
                pairs[d["pair"]][d["variant"]][d["attempt"]] = score
        contrasts = []
        for pair, arms in pairs.items():
            for left, right in combinations(arms, 2):
                contrasts.append(
                    dict(pair=pair, left=left, right=right, **paired(arms[left], arms[right]))
                )
        by_task = {k: mean(v) for group in groups.values() for k, v in group.items()}
        by_group = {k: mean(mean(v) for v in tasks.values()) for k, tasks in groups.items()}
        models[name] = dict(
            counts=counts,
            reasons=reasons,
            task_means=by_task,
            task_rate=mean(by_task.values()),
            lineage_means=by_group,
            lineage_rate=mean(by_group.values()),
            scored_units={k: len(v) for k, v in cells.items()},
            contrasts=contrasts,
            pair_coverage=sum(c["n"] > 0 for c in contrasts),
            planned_contrasts=len(contrasts),
        )
    names = list(models)
    return dict(
        stage=protocol["stage"],
        target=protocol["target"],
        manifest=protocol["manifest"],
        planned=len(expected),
        latest_replay_skips=skipped,
        models=models,
        model_order=names,
        paired_lineages=paired(*(models[m]["lineage_means"] for m in names)),
        iid=False,
        pass_at_k=None,
        confidence_interval=None,
    )


def efficiency(descriptors, records):
    by_model = defaultdict(list)
    for key, d in descriptors.items():
        optimum = d.get("features", {}).get("optimal_length")
        if optimum is None:
            continue
        row = records.get(key, {})
        reward = row.get("reward")
        length = row.get("length") if reward is not None else None
        if reward and (length is None or length < optimum or length > d["features"]["budget"]):
            raise ValueError("Plan length inconsistent with verified optimum")
        by_model[d["model"]["name"]].append(
            dict(
                cell=d["cell"],
                stratum=d["variant"],
                lineage=d["lineage"],
                reward=reward,
                submitted=length,
                optimal=optimum,
                excess=length - optimum if reward else None,
                ratio=length / optimum if reward else None,
            )
        )

    def summary(rows):
        scored = sum(r["reward"] is not None for r in rows)
        valid = [r for r in rows if r["reward"]]
        count = sum(r["excess"] == 0 for r in valid)
        return dict(
            scored=scored,
            valid=len(valid),
            optimal=count,
            optimal_rate=count / scored if scored else None,
            conditional_optimality=count / len(valid) if valid else None,
            mean_ratio=mean(r["ratio"] for r in valid) if valid else None,
        )

    return {
        m: dict(
            rows=rows,
            overall=summary(rows),
            strata={
                s: summary([r for r in rows if r["stratum"] == s])
                for s in sorted({r["stratum"] for r in rows})
            },
        )
        for m, rows in by_model.items()
    }


def analyze(path, *, acknowledged=(), sealed=False):
    with closing(reader(path)) as db:
        raw, n, cost, halt = db.execute("SELECT protocol,requests,spent,halted FROM run").fetchone()
        protocol = json.loads(raw)
        records = {}
        evidence = Counter()
        by_model = defaultdict(Counter)
        descriptors = dict(planned(protocol))
        for key, status, reward, reason, sha, attempted in db.execute("""
            SELECT j.id,j.status,r.reward,r.reason,r.artifact,
            EXISTS(SELECT 1 FROM attempts a WHERE a.job=j.id)
            FROM jobs j LEFT JOIN results r ON j.id=r.job"""):
            if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
                raise ValueError("Invalid job id")
            length = None
            if sha:
                f = path.with_name(path.name + ".artifacts") / (key + ".json")
                data = f.read_bytes() if f.is_file() else b""
                if hashlib.sha256(data).hexdigest() != sha:
                    status = reason = "corrupt"
                else:
                    model = descriptors[key]["model"]["name"]
                    for e in json.loads(data):
                        from ..evaluation.adapters import DIAGNOSTICS

                        if (
                            "optimal_length" in descriptors[key].get("features", {})
                            and "verification" in e
                        ):
                            try:
                                plan = json.loads(e["response"]["text"])
                            except (ValueError, RecursionError):
                                plan = None
                            if isinstance(plan, list) and all(isinstance(x, str) for x in plan):
                                length = len(plan)
                        code = e.get("failure_code")
                        if isinstance(code, str) and code in DIAGNOSTICS:
                            evidence[code] += 1
                        if e.get("malformed"):
                            by_model[model]["malformed_turns"] += 1
                        if e.get("local_dead_end"):
                            by_model[model]["visible_dead_end_turns"] += 1
                        for k, v in e.get("diagnostic", {}).items():
                            by_model[model][f"{k}={v}"] += 1
                        if e.get("local_dead_end"):
                            evidence["visible_dead_end_turns"] += 1
                        diag = e.get("diagnostic", {})
                        if diag:
                            for k in ("first_feasible", "first_loss", "first_recovery"):
                                evidence[f"{k}={diag[k]}"] += 1
            if status != "completed" or not sha:
                reward = None
            records[key] = dict(
                length=length, attempted=bool(attempted), reward=reward, reason=reason or status
            )
        stats = db.execute("SELECT stats FROM telemetry ORDER BY id DESC LIMIT 1").fetchone()
        summary = summarize_plan(protocol, records, json.loads(stats[0])["skipped"] if stats else 0)
        if stats and (execution := json.loads(stats[0])).get("continuation_source"):
            summary["continuation_source"] = execution["continuation_source"]
            summary["continuation_scope"] = execution["scope"]
            if execution["scope"] == "simulation":
                summary["stage"] = "mixed_history_and_simulation"
        if acknowledged:
            unknown = {
                k for k, v in records.items() if v["reason"] == "uncertain" and v["reward"] is None
            }
            if not set(acknowledged) <= unknown:
                raise ValueError("Unmatched acknowledgment")
            unresolved = unknown - set(acknowledged)
            scored = sum(row["counts"]["scored"] for row in summary["models"].values())
            summary.update(
                acknowledged=sorted(acknowledged),
                unresolved=sorted(unresolved),
                recorded_halt=halt,
                finished_with_exclusions=bool(
                    sealed and not unresolved and scored + len(acknowledged) == summary["planned"]
                ),
            )
            if halt == "uncertain" and not unresolved:
                halt = None
        if metrics := efficiency(descriptors, records):
            summary["efficiency"] = metrics
        return summary | dict(
            physical=n,
            accounted_nanodollars=cost,
            halt=halt,
            diagnostics=evidence,
            model_diagnostics=by_model,
        )
