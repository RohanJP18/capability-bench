"""Fetch and verify the exact full-history repositories used by the H generator."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from experiments.full_application_rl.v13.local_generation import sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    specs = sorted(sources.H_SOURCE_POOL, key=lambda row: row["origin"])

    def fetch(spec):
        destination = sources.repo(spec["origin"])
        destination.parent.mkdir(parents=True, exist_ok=True)
        if not destination.exists():
            subprocess.run(
                [
                    "git",
                    "clone",
                    "--mirror",
                    "--",
                    f"https://github.com/{spec['origin']}.git",
                    str(destination),
                ],
                check=True,
                timeout=900,
            )
        return spec

    failures = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fetch, spec): spec for spec in specs}
        fetched = []
        for future, spec in futures.items():
            try:
                fetched.append(future.result())
            except Exception as exc:
                failures.append(
                    {
                        "origin": spec["origin"],
                        "revision": spec["revision"],
                        "stage": "fetch",
                        "reason": str(exc),
                    }
                )
    for spec in fetched:
        try:
            source = sources._read(spec)
            print(
                f"verified {spec['origin']} at {source.record['oid']} "
                f"({len(source.ancestry)} commits)",
                flush=True,
            )
        except Exception as exc:
            failures.append(
                {
                    "origin": spec["origin"],
                    "revision": spec["revision"],
                    "stage": "verify",
                    "reason": str(exc),
                }
            )
    report = {
        "source_count": len(specs),
        "verified_source_count": len(specs) - len(failures),
        "failure_count": len(failures),
        "failures": failures,
        "catalog_rejection_count": len(sources.H_FAILED_SOURCE_REGISTRATIONS),
        "catalog_rejections": sources.H_FAILED_SOURCE_REGISTRATIONS,
    }
    encoded = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    if args.report:
        args.report.write_text(encoded, encoding="utf-8")
    print(encoded, end="", flush=True)
    if failures:
        raise SystemExit(f"{len(failures)} H candidate sources failed fetch or pin verification")


if __name__ == "__main__":
    main()
