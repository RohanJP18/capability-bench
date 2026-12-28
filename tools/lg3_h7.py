"""H7 read-only source census. Never check out, import or run upstream code."""

import argparse
import json
from pathlib import Path

from experiments.full_application_rl.v13.history import _git
from experiments.full_application_rl.v13.local_generation import sources
from experiments.full_application_rl.v13.local_generation_v3 import (
    encode,
    h7_discovery,
    key,
    require,
)
from tools.lg3_h_report import _pool

ROOT = Path("results/full-application-rl/v13/local-generation-v3")
STREAM = "7d6b53d04c14edba0844c4fbf45055242e5b5d9a0b6ec6b4a47bba97c4ea0335"


def census(pool):
    rows, meta = _pool(pool)
    require(meta["stream"] == STREAM, "unregistered index")
    require(
        meta["registration_exclusions"] == sources.H_FAILED_SOURCE_REGISTRATIONS, "registration"
    )
    pins = {p["origin"]: p["revision"] for p in sources.H_SOURCE_POOL}
    require(set(pins) == {r["origin"] for r in rows}, "roster drift")
    available = set()
    parents = {}
    for name, revision in sorted(pins.items()):
        mirror = sources.repo(name)
        if not mirror.is_dir():
            continue
        data = _git(mirror, "rev-list", "--parents", "--max-count=25000", revision)
        lines = data.decode("ascii").splitlines()
        require(lines and lines[0].split()[0] == revision, "mirror revision unavailable")
        available.add(name)
        for line in lines:
            parts = line.split()
            if len(parts) == 2:
                parents[(name, parts[0])] = parts[1]
    result = h7_discovery.scan(rows, pins, available, parents)
    result["excluded"] = [p["origin"] for p in meta["registration_exclusions"]]
    return result


def summarize(result):
    return dict(
        digest=key("h7-scan", result),
        prefixes=result["prefixes"],
        missing=result["missing"],
        excluded=result["excluded"],
        projects=result["projects"],
        links=len(result["links"]),
        available_links=sum(r["available"] for r in result["links"]),
        chains=len(result["chains"]),
        performance_signals=len(result["performance"]),
        admitted=result["admitted"],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pool", type=Path, default=ROOT / "h-v5")
    parser.add_argument("--output", type=Path, default=ROOT / "h-v7" / "discovery")
    args = parser.parse_args()
    result = census(args.pool / "pool1")
    require(result == census(args.pool / "pool2"), "discovery mismatch")
    args.output.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name, obj in [("private", result), ("summary", summarize(result))]:
        path = args.output / (name + ".json")
        raw = encode(obj)
        if path.exists():
            require(path.read_bytes() == raw, "changed discovery evidence")
        else:
            with path.open("xb") as f:
                f.write(raw)
    print(json.dumps(summarize(result), indent=2))


if __name__ == "__main__":
    main()
