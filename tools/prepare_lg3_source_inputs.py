"""Fetch and verify pinned histories for the fixed H preview or the full scale probe."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from experiments.full_application_rl.v13.local_generation import sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("preview", "scale", "h6"), default="preview")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    # Seat order is fixed by OPEN, before any sorting for deterministic reporting.
    roster = sources.OPEN[:10] if args.mode == "preview" else sources.H_SOURCE_POOL
    if args.mode == "h6":
        from experiments.full_application_rl.v13.local_generation_v3.h6_study import catalog

        selected = {row["origin"] for row in catalog()}
        roster = [spec for spec in roster if spec["origin"] in selected]
        if len(roster) != len(selected):
            raise SystemExit("Missing H6 project registration")
    specs = sorted(roster, key=lambda row: row["origin"])
    exclusions = sources.H_FAILED_SOURCE_REGISTRATIONS if args.mode == "scale" else []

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
    verified = []
    for spec in fetched:
        try:
            source = sources._read(spec)
            verified.append(
                {
                    "origin": spec["origin"],
                    "pinned_revision": source.record["oid"],
                    "license_path": spec["license"],
                    "license_sha256": source.record["licenses"][spec["license"]],
                }
            )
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
        "mode": args.mode,
        "source_count": len(specs),
        "verified_source_count": len(verified),
        "verified_sources": verified,
        "failure_count": len(failures),
        "failures": failures,
        "catalog_rejection_count": len(exclusions),
        "catalog_rejections": exclusions,
    }
    encoded = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    if args.report:
        args.report.write_text(encoded, encoding="utf-8")
    print(encoded, end="", flush=True)
    if failures:
        raise SystemExit(f"{len(failures)} H candidate sources failed fetch or pin verification")


if __name__ == "__main__":
    main()
