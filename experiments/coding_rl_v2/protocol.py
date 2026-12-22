"""Offline protocol for independent rollouts. This module never starts a provider."""

import hashlib
import json
import math
from collections import Counter
from statistics import fmean

from .package import digest

MODEL = "openai/gpt-6.1-sol"
G = 5


def wilson(c, n):
    z = 1.959963984540054
    p = c / n
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [max(0.0, center - margin), min(1.0, center + margin)]


def metrics(groups):
    """Macro-average unbiased combinatorial pass@k within complete fixed-size groups."""
    counts = []
    missing = 0
    for group in groups:
        if len(group) != G or any(
            x is not None and (type(x) is not int or x not in (0, 1)) for x in group
        ):
            raise ValueError("expected five binary or missing outcomes")
        if None in group:
            missing += 1
        else:
            counts.append(sum(group))
    return {
        **{
            f"pass@{k}": fmean(1 - math.comb(G - c, k) / math.comb(G, k) for c in counts)
            if counts
            else None
            for k in range(1, G + 1)
        },
        "mixed_fraction": fmean(0 < c < G for c in counts) if counts else None,
        "complete_groups": len(counts),
        "unscored_groups": missing,
    }


def training_weights(groups):
    """Optional development-only curriculum. Weight by observed within-group variance."""
    weights = {}
    for version, (split, group) in groups.items():
        if split != "dev":
            raise ValueError("held-out task entered curriculum")
        if metrics([group])["mixed_fraction"]:
            c = sum(group)
            weights[version] = c * (G - c)
    total = sum(weights.values())
    return {version: w / total for version, w in weights.items()}


def admit(rows, checksum):
    """Validate group shape. A structurally valid file alone cannot prove a live run."""
    if Counter(x["name"] for x in rows) != {"oracle": 1, "nop": 1, "codex": G}:
        raise ValueError("expected two controls and exactly five model episodes")
    if not checksum or any(
        len({r[key] for r in rows}) != G + 2 or not all(r[key] for r in rows) for key in ("id",)
    ):
        raise ValueError("missing or duplicate identity")
    if len({r["job"] for r in rows}) != 3 or any(not r["job"] for r in rows):
        raise ValueError("expected three distinct jobs")
    trials = [r for r in rows if r["name"] == "codex"]
    if len({r["job"] for r in trials}) != 1 or len({r["trace"] for r in trials}) != G:
        raise ValueError("unpaired trial set or duplicate trace")
    for r in rows:
        agent = r["name"]
        cost = r["cost_usd"]
        if (
            r["checksum"] != checksum
            or r["env"] != "modal"
            or r["retries"] != 0
            or r["valid"] is not True
            or type(r["reward"]) is not int
            or r["reward"] not in (0, 1)
            or type(cost) not in (int, float)
            or not math.isfinite(cost)
            or cost < 0
        ):
            raise ValueError("unscored, invalid, unpriced or mismatched run")
        if agent == "codex":
            if r["agent_model"] != MODEL or r["effort"] != "high" or r["n"] != G or not r["trace"]:
                raise ValueError("model contract violated")
        elif r["reward"] != int(agent == "oracle") or r["n"] != 1:
            raise ValueError("control failed")
    rewards = [r["reward"] for r in trials]
    hits = sum(rewards)
    return dict(
        status="requires provenance and failure review"
        if hits in (1, 2)
        else "outside OA difficulty band",
        solved=hits,
        rollouts=G,
        wilson95=wilson(hits, G),
        metrics=metrics([rewards]),
        model_cost_usd=sum(r["cost_usd"] for r in rows),
    )


def read_job(folder):
    """Read native Harbor 0.28 job and trial files, without copying secret-bearing config."""

    def load(p):
        return json.loads(p.read_bytes())

    job = load(folder / "result.json")
    cfg = load(folder / "config.json")
    stats = job["stats"]
    n = cfg["n_samples"]
    if (
        not job["finished_at"]
        or n != job["n_total_trials"]
        or stats["n_completed_trials"] != n
        or cfg["retry"]["max_retries"] != 0
        or stats["n_retries"]
        or stats["n_errored_trials"]
        or cfg.get("source_jobs")
    ):
        raise ValueError("incomplete, resumed or retried job")
    trials = []
    for path in sorted(folder.glob("*/result.json")):
        r = load(path)
        c = r["config"]
        a = c["agent"]
        if (
            not r["started_at"]
            or not r["finished_at"]
            or c["job_id"] != job["id"]
            or r["exception_info"]
            or r["verifier_environment_mode"] != "separate"
            or a["name"] != r["agent_info"]["name"]
            or c["source_trial"]
            or c["extra_instructions"]
            or c["extra_instruction_paths"]
            or c["timeout_multiplier"] != 1
            or c["agent_timeout_multiplier"] not in (1, None)
            or c["verifier_timeout_multiplier"] not in (1, None)
            or any(
                a.get(k)
                for k in (
                    "override_timeout_sec",
                    "resume_trajectory",
                    "load_trajectory",
                    "skills",
                    "mcp_servers",
                    "import_path",
                )
            )
            or c["environment"].get("mounts")
        ):
            raise ValueError("drift in trial execution")
        reward = r["verifier_result"]["rewards"]["reward"]
        if type(reward) not in (int, float) or reward not in (0, 1):
            raise ValueError("nonbinary terminal reward")
        trace = None
        if a["name"] == "codex":
            trajectory = load(path.parent / "agent/trajectory.json")
            if not trajectory.get("steps"):
                raise ValueError("missing steps")
            identity = r["agent_info"]["model_info"] or {}
            alias = MODEL.split("/", 1)[1]
            names = [identity.get("name"), trajectory.get("agent", {}).get("model_name")]
            names.extend(s.get("model_name") for s in trajectory["steps"])
            if (
                identity.get("provider") not in ("openai", None)
                or not any(names)
                or any(x and x not in (MODEL, alias) for x in names)
                or a["model_name"] != MODEL
                or a["kwargs"] != {"reasoning_effort": "high"}
            ):
                raise ValueError("unexpected model identity or options")
            actions = [
                (
                    s.get("message"),
                    [
                        (tool["function_name"], tool["arguments"])
                        for tool in s.get("tool_calls") or ()
                    ],
                )
                for s in trajectory["steps"]
                if s["source"] == "agent"
            ]
            if not actions:
                raise ValueError("missing agent trace")
            trace = digest(actions)
        trials.append(
            dict(
                id=r["id"],
                name=a["name"],
                job=job["id"],
                env=c["environment"]["type"],
                checksum=r["task_checksum"],
                retries=stats["n_retries"],
                n=n,
                valid=r["reward_valid"],
                agent_model=a["model_name"],
                effort=a["kwargs"].get("reasoning_effort"),
                reward=int(reward),
                trace=trace,
                cost_usd=r["agent_result"]["cost_usd"] if a["name"] == "codex" else 0,
                receipt=hashlib.sha256(path.read_bytes()).hexdigest(),
            )
        )
    if len(trials) != n:
        raise ValueError("missing trial receipt")
    return trials
