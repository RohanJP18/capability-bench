import argparse
import asyncio
import hashlib
import re
import shutil
import subprocess
from contextlib import closing
from pathlib import Path

from .analysis.metrics import summarize
from .config import load_config
from .evaluation.clients import MockModelClient
from .evaluation.result_store import SQLiteResultStore
from .evaluation.runner import StaticRunner, make_job
from .evaluation.validation import validate
from .families.constraints import AllocationFamily
from .oracles.matching import MatchingOracle
from .randomness import derive_seed, digest
from .schemas import ModelConfig, Protocol

ROOT = Path(__file__).resolve().parents[2]


def provenance(config: Path) -> dict:
    git = shutil.which("git") or str(Path.home() / "AppData/Local/Programs/Git/cmd/git.exe")

    def read(*args):
        return subprocess.check_output([git, "--no-optional-locks", *args], cwd=ROOT).strip()

    paths = [
        *(ROOT / "src/capability_bench").rglob("*.py"),
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
        config.resolve(),
    ]
    hashes = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }
    try:
        revision = {
            "commit": read("rev-parse", "HEAD").decode(),
            "dirty": bool(read("status", "--porcelain", "--untracked-files=all")),
        }
    except (OSError, subprocess.CalledProcessError):
        # Fail closed for consumers that require a verified clean checkout.
        revision = {"commit": local_head(), "dirty": True, "git_status": "unavailable"}
    return {
        **revision,
        "fingerprint": digest(hashes),
        "files": hashes,
    }


def local_head() -> str:
    """Resolve a detached HEAD or a loose local branch without invoking Git."""
    git_dir = ROOT / ".git"
    head = (git_dir / "HEAD").read_text(encoding="ascii").strip()
    if head.startswith("ref: "):
        ref = head[5:]
        if not re.fullmatch(r"refs/heads/[A-Za-z0-9_/-]+", ref):
            raise ValueError("Unsupported branch reference")
        head = (git_dir / ref).read_text(encoding="ascii").strip()
    if not re.fullmatch("[0-9a-f]{40}", head):
        raise ValueError("Invalid HEAD")
    return head


def demo(config_path: Path, path: Path):
    config = load_config(config_path)
    family = AllocationFamily()
    task = family.generate(
        config, derive_seed(config.master_seed, "allocation.presentation", "fixture-6", 0)
    )
    oracle = MatchingOracle().solve(task)
    report = validate(task, oracle, family)
    protocol = Protocol(
        config=config, manifest_hash=digest([task.task_hash, task.seed, task.lineage_id])
    )
    source = provenance(config_path)
    print(
        "offline | 1 fixture | up to 2 mock calls | $0",
        task.task_hash,
        oracle.status,
        report.status,
    )
    with closing(SQLiteResultStore(path)) as store:
        store.put_task(task, oracle, report, protocol, source)
        if report.status != "accepted":
            raise ValueError(report.reason)
        runner = StaticRunner(family, MockModelClient(), store)
        for scenario in config.scenarios:
            job = make_job(task, family.render(task), ModelConfig(model_id=scenario), protocol)
            record = asyncio.run(runner.run(job, task, protocol))
            print(
                scenario,
                job.rollout_id,
                "skipped" if record is None else record.status,
                record.verification.reward if record and record.verification else "",
            )
    analyze(path, config.experiment_id)


def analyze(path: Path, experiment: str):
    with closing(SQLiteResultStore(path, readonly=True)) as store:
        print(summarize(store.iter_scores(experiment)).model_dump_json())


def main():
    import sys

    if sys.argv[1:2] == ["m7a"]:
        from .readiness import main as readiness

        readiness(sys.argv[2:])
        return
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("demo")
    run.add_argument("--config", type=Path, required=True)
    run.add_argument("--db", type=Path, required=True)
    report = commands.add_parser("analyze")
    report.add_argument("--db", type=Path, required=True)
    report.add_argument("--experiment", required=True)
    for name in ("generate", "inspect", "export", "validate"):
        command = commands.add_parser(name)
        command.add_argument("--db", type=Path, required=True)
        if name == "generate":
            command.add_argument("--config", type=Path, required=True)
        if name == "export":
            command.add_argument("--output", type=Path, required=True)
            command.add_argument("--private", action="store_true")
    evaluate = commands.add_parser("evaluate")
    evaluate.add_argument("--catalog", type=Path, required=True)
    evaluate.add_argument("--db", type=Path, required=True)
    report = commands.add_parser("report")
    for flag in ("--db", "--catalog", "--output"):
        report.add_argument(flag, type=Path, required=True)
    args = parser.parse_args()
    if args.command == "report":
        from .analysis.reporting import publish

        publish(args.db, args.catalog, args.output)
        return
    if args.command == "evaluate":
        from .evaluation.scheduler import Limits, Model, evaluate

        source = provenance(ROOT / "configs/screen.yaml")
        print(
            asyncio.run(
                evaluate(
                    args.catalog,
                    args.db,
                    (Model(name="mock-empty"), Model(name="mock-malformed")),
                    Limits(),
                    source=source,
                )
            )
        )
        return
    if args.command in ("generate", "inspect", "export", "validate"):
        from . import generation

        if args.command == "generate":
            generation.build(generation.load(args.config), args.db)
        print(
            generation.inspect(
                args.db, getattr(args, "output", None), getattr(args, "private", False)
            )
        )
        return
    if args.command == "demo":
        demo(args.config, args.db)
    else:
        analyze(args.db, args.experiment)


if __name__ == "__main__":
    main()
