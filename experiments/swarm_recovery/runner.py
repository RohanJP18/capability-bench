"""Run the fixed scripted experiment to a fresh SQLite ledger, with no external calls."""

import argparse
import sqlite3
import sys
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from .environment import RecoveryEnv
from .generator import VERSION, digest, encode, pair
from .policies import POLICIES, act
from .verifier import validate_pair

DEFAULT = Path("results/swarm-s1/run")
DDL = """
CREATE TABLE protocol (body TEXT NOT NULL, sha TEXT NOT NULL);
CREATE TABLE tasks (id TEXT PRIMARY KEY, lineage TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE results (
    task TEXT NOT NULL REFERENCES tasks(id), policy TEXT NOT NULL,
    status TEXT NOT NULL, reward INTEGER, reason TEXT NOT NULL, trace TEXT NOT NULL,
    sha TEXT NOT NULL, PRIMARY KEY(task,policy),
    CHECK ((status='completed' AND reward IS NOT NULL AND reward IN (0,1)) OR
           (status='excluded' AND reward IS NULL))
);
"""


def source_hash():
    root = Path(__file__).parent
    return digest({p.name: p.read_text(encoding="utf-8") for p in sorted(root.glob("*.py"))})


def inventory(pairs, seed):
    if type(pairs) is not int or not 1 <= pairs <= 10000:
        raise ValueError("Expected 1 to 10000 pairs")
    for i in range(pairs):
        cases = pair(i, seed=seed)
        validate_pair(cases)
        for case in cases:
            yield digest(asdict(case)), case


def protocol(pairs, seed):
    return dict(
        version=VERSION,
        source=source_hash(),
        split="dev",
        seed=seed,
        pairs=pairs,
        policies=list(POLICIES),
        message_bytes=5,
        ids=[key for key, _ in inventory(pairs, seed)],
    )


def rollout(case, policy):
    env = RecoveryEnv(case, solo=policy == "global")
    obs = env.reset()
    steps = []
    for _ in range(4):
        try:
            actions = {role: act(policy, v) for role, v in obs.items()}
        except TimeoutError:
            return "excluded", None, "policy_timeout", steps
        obs, reward, done, cut, info = env.step(actions)
        steps.append(actions)
        if done or cut:
            return "completed", reward, info["reason"], steps
    raise RuntimeError("Environment exceeded finite horizon")


def run(folder: Path, *, pairs=30, seed=4619):
    spec = protocol(pairs, seed)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "manifest.json").write_bytes(encode(spec).encode())
    with closing(sqlite3.connect(folder / "run.sqlite3")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(DDL)
        with db:
            db.execute("INSERT INTO protocol VALUES (?,?)", (encode(spec), digest(spec)))
        for key, case in inventory(pairs, seed):
            with db:
                db.execute(
                    "INSERT INTO tasks VALUES (?,?,?)", (key, case.lineage, encode(asdict(case)))
                )
                for policy in POLICIES:
                    status, reward, reason, steps = rollout(case, policy)
                    if policy == "oracle" and reward != 1:
                        raise ValueError("Oracle failed. Quarantine this run.")
                    row = (key, policy, status, reward, reason, encode(steps))
                    db.execute("INSERT INTO results VALUES (?,?,?,?,?,?,?)", (*row, digest(row)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", required=True, action="store_true")
    parser.add_argument("--pairs", type=int, default=30)
    parser.add_argument("--seed", type=int, default=4619)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    options = parser.parse_args()
    start = perf_counter()
    run(options.out, pairs=options.pairs, seed=options.seed)
    print(
        f"{options.pairs * 2} tasks, {options.pairs * 2 * len(POLICIES)} offline rollouts "
        f"in {perf_counter() - start:.3f}s with Python {sys.version.split()[0]}."
    )


if __name__ == "__main__":
    main()
