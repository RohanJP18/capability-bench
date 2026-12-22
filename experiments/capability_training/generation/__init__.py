"""Generate trusted private task records. Never send entire records to students."""

import hashlib
import io
import json
import tokenize
from copy import deepcopy
from random import Random

from .catalog import Repo
from .confirmation import CONFIRMATION
from .dev import DEV
from .ood import OOD
from .train import TRAIN

SEED = 10391
DRAWS = 12
GROUPS: dict[str, list[Repo]] = {"train": TRAIN, "dev": DEV, "test": CONFIRMATION + OOD}


def _inject(repo, correct, buggy):
    files = {repo.name + ".py": repo.policy.strip() + "\n", "worker.py": repo.worker.strip() + "\n"}
    ((target, index),) = [
        (name, i)
        for name, source in files.items()
        for i, line in enumerate(source.splitlines())
        if line.strip() == correct
    ]
    lines = files[target].splitlines()
    lines[index] = lines[index].replace(correct, buggy)
    files[target] = "\n".join(lines) + "\n"
    return target, files


def tasks(*, seed: int = SEED, draws: int = DRAWS) -> list[dict]:
    """Build a deterministic suite with a shared workload within each repository."""
    if not 0 <= draws <= 1024:
        raise ValueError("choose 0..1024 generated cases per repository")
    rows = []
    for split, repos in GROUPS.items():
        for repo in repos:
            rng = Random(f"v3:{seed}:{repo.name}")
            cases = repo.examples + [repo.generate(rng) for _ in range(draws)]
            expected = [repo.oracle(request) for request in cases]
            for defect, new, old, alternate in repo.edits:
                target, files = _inject(repo, new, old)
                rows.append(
                    dict(
                        id=f"{repo.name}-{defect}",
                        repo=repo.name,
                        family=repo.family,
                        split=split,
                        ticket=repo.ticket,
                        files=files,
                        target=target,
                        old=old,
                        new=new,
                        alternate=alternate,
                        cases=deepcopy(cases),
                        expected=deepcopy(expected),
                        defect=defect,
                    )
                )
    return rows


def _digest(row):
    body = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(body.encode()).hexdigest()


def _repair_size(row):
    """Single-token insertion, deletion or substitution after stripping shared context."""
    a, b = [
        [token.string for token in tokenize.generate_tokens(io.StringIO(row[k]).readline)]
        for k in ("old", "new")
    ]
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    while len(a) > start and len(b) > start and a[-1] == b[-1]:
        a.pop()
        b.pop()
    return "single-token" if max(len(a), len(b)) - start == 1 else "multi-token"


def manifest(*, seed: int = SEED, draws: int = DRAWS) -> dict:
    records = []
    strata = {r.name: "ood" for r in OOD} | {r.name: "confirmation" for r in CONFIRMATION}
    for row in tasks(seed=seed, draws=draws):
        private_hash = _digest(row)
        public = {k: row[k] for k in ("ticket", "files", "target", "old")}
        records.append(
            {
                **{k: row[k] for k in ("id", "repo", "family", "split", "defect", "target")},
                "cases": len(row["cases"]),
                "cohort": strata.get(row["repo"], row["split"]),
                "repair_size": _repair_size(row),
                "public_sha256": _digest(public),
                "task_sha256": private_hash,
            }
        )
    return dict(version="v3.0", seed=seed, draws=draws, tasks=records)
