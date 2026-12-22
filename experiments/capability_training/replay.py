"""Stage a new local training run without copying prior student jobs or credentials."""

import argparse
from pathlib import Path

from .release import CODE, ROOT, SPECS, check, read
from .training.public_data import validate
from .verification.audit import frozen


def inputs():
    for folder in (CODE, SPECS):
        for p in folder.rglob("*"):
            if p.is_file() and p.suffix in (".py", ".md", ".txt"):
                yield p
    for name in ("__init__.py", "package.py", "harness.py"):
        yield Path("experiments/coding_rl_v2") / name
    for name in (
        "development.json",
        "generation/manifest.json",
        "public/LICENSE",
        "public/manifest.json",
        "public/control.jsonl",
        "public/evidence.jsonl",
        "pilot.sqlite",
        "weights.json",
    ):
        yield ROOT / name


def stage(dest):
    if dest.exists():
        raise FileExistsError(dest)
    frozen()
    validate()
    staged = [(p, read(p)) for p in inputs()]
    for p, data in staged:
        check(p, data)
    dest.mkdir(parents=True)
    for p, data in staged:
        file = dest / p
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("xb") as f:
            f.write(data)
    print(len(staged), "local inputs staged")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--stage", type=Path, required=True)
    stage(cli.parse_args().stage)
