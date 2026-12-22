"""Paired, repository-weighted analysis of frozen five-draw evaluation grids."""

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from math import lcm
from random import Random
from statistics import mean

ARMS = ("base", "public", "ours", "uniform", "adaptive")
CONTRASTS = (
    ("ours", "public"),
    ("ours", "base"),
    ("public", "base"),
    ("uniform", "ours"),
    ("adaptive", "uniform"),
    ("adaptive", "base"),
)
DRAWS = range(5)
PRIMARY = "ours-public"
BOOTSTRAPS = 10_000
BOOTSTRAP_SEED = 20261219

type Block = dict[tuple[str, int, int], int | None]
type Groups = dict[str, list[Block]]


def _index(rows: list[dict]) -> tuple[Groups, list[int]]:
    """Require a bijection between physical trace IDs and the full factorial grid."""
    blocks: dict[str, Block] = defaultdict(dict)
    owners = {}
    traces = set()
    seeds = set()
    for row in rows:
        if not isinstance(row, dict) or not {"seed", "draw", "reward"} <= row.keys():
            raise ValueError("missing attempt fields")
        for key in ("id", "repo", "arm", "trace_id"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"invalid {key}")
        task, repo, trace = row["id"], row["repo"], row["trace_id"]
        arm, seed, draw, reward = row["arm"], row["seed"], row["draw"], row["reward"]
        if owners.setdefault(task, repo) != repo:
            raise ValueError("inconsistent repository for task")
        if arm not in ARMS or type(seed) is not int or (arm == "base" and seed != 0):
            raise ValueError("invalid arm or seed")
        if type(draw) is not int or draw not in DRAWS:
            raise ValueError("invalid draw")
        if reward is not None and (type(reward) is not int or reward not in (0, 1)):
            raise ValueError("expected binary or null reward")
        slot = arm, seed, draw
        if trace in traces or slot in blocks[task]:
            raise ValueError("duplicate physical trace or attempt slot")
        traces.add(trace)
        blocks[task][slot] = reward
        if arm != "base":
            seeds.add(seed)
    if len(seeds) != 3:
        raise ValueError("require the same three training seeds")
    expected = set(product(ARMS[1:], seeds, DRAWS)) | set(product(["base"], [0], DRAWS))
    groups: Groups = defaultdict(list)
    for task, block in blocks.items():
        if block.keys() != expected:
            raise ValueError("incomplete paired task grid")
        groups[owners[task]].append(block)
    return dict(sorted(groups.items())), sorted(seeds)


@dataclass
class _Arm:
    summary: dict
    by_repo: dict[str, Fraction]
    by_seed: dict[int, Fraction]
    lower: Fraction
    upper: Fraction


def _estimate(arm: str, seeds: list[int], groups: Groups, complete: Groups) -> _Arm:
    # Full inventory. Retain scored outcomes even on partially observed tasks.
    attempts = invalid = 0
    lows, highs = [], []
    for blocks in groups.values():
        draws = [b[arm, s, d] for b in blocks for s in seeds for d in DRAWS]
        missing, successes = draws.count(None), draws.count(1)
        attempts += len(draws)
        invalid += missing
        lows.append(Fraction(successes, len(draws)))
        highs.append(Fraction(successes + missing, len(draws)))
    lower, upper = mean(lows), mean(highs)

    # Same complete tasks in every arm. All seeds have five draws per task.
    by_repo, pass5 = {}, {}
    by_seed = defaultdict(list)
    for repo, blocks in complete.items():
        pass1, solved = [], 0
        for seed in seeds:
            counts = [sum(b[arm, seed, d] for d in DRAWS) for b in blocks]
            rate = Fraction(sum(counts), len(counts) * len(DRAWS))
            by_seed[seed].append(rate)
            pass1.append(rate)
            solved += sum(c > 0 for c in counts)
        by_repo[repo] = mean(pass1)
        pass5[repo] = Fraction(solved, len(blocks) * len(seeds))
    summary = dict(
        attempts=attempts,
        valid=attempts - invalid,
        invalid=invalid,
        valid_rate=(attempts - invalid) / attempts,
        invalid_rate=invalid / attempts,
        pass_at_1=float(mean(by_repo.values())) if complete else None,
        pass_at_5=float(mean(pass5.values())) if complete else None,
        pass_at_1_bounds=[float(lower), float(upper)],
    )
    return _Arm(summary, by_repo, {s: mean(v) for s, v in by_seed.items()}, lower, upper)


def _uncertainty(deltas: list[Fraction]) -> dict:
    """Scale to integers so equal-magnitude sign flips always count as ties."""
    n = len(deltas)
    scale = lcm(*(d.denominator for d in deltas))
    values = [int(d * scale) for d in deltas]
    p = ci = None
    if 1 <= n <= 16:
        threshold = abs(sum(values))
        extreme = sum(
            abs(sum(x * sign for x, sign in zip(values, signs, strict=True))) >= threshold
            for signs in product((-1, 1), repeat=n)
        )
        p = extreme / (2**n)
    if n >= 2:
        rng = Random(BOOTSTRAP_SEED)
        totals = sorted(sum(rng.choices(values, k=n)) for _ in range(BOOTSTRAPS))
        # Inverse empirical CDF at .025 and .975, using one-based ranks.
        ci = [totals[BOOTSTRAPS * q // 40 - 1] / (n * scale) for q in (1, 39)]
    return {"ci95": ci, "p_two_sided": p}


def report(rows: list[dict]) -> dict:
    """Analyze a single split. Caller checks task identities against its frozen manifest."""
    groups, seeds = _index(rows)
    observed = {r: [b for b in blocks if None not in b.values()] for r, blocks in groups.items()}
    complete = {r: blocks for r, blocks in observed.items() if blocks}
    coverage = {
        r: {"tasks": len(blocks), "complete_tasks": len(observed[r])}
        for r, blocks in groups.items()
    }
    arms = {arm: _estimate(arm, [0] if arm == "base" else seeds, groups, complete) for arm in ARMS}
    contrasts = {}
    for left, right in CONTRASTS:
        x, y = arms[left], arms[right]
        differences = {r: x.by_repo[r] - y.by_repo[r] for r in complete}
        name = f"{left}-{right}"
        contrasts[name] = dict(
            delta=float(mean(differences.values())) if complete else None,
            by_repo={r: float(v) for r, v in differences.items()},
            by_seed={
                str(s): float(x.by_seed[s] - y.by_seed[0 if right == "base" else s])
                if complete
                else None
                for s in seeds
            },
            bounds=[float(x.lower - y.upper), float(x.upper - y.lower)],
        )
        if name == PRIMARY:
            contrasts[name].update(_uncertainty(list(differences.values())))
    return dict(
        tasks=sum(map(len, groups.values())),
        repos=len(groups),
        complete_tasks=sum(map(len, complete.values())),
        complete_repos=len(complete),
        training_seeds=seeds,
        coverage=coverage,
        arms={arm: estimate.summary for arm, estimate in arms.items()},
        primary=PRIMARY,
        contrasts=contrasts,
    )
