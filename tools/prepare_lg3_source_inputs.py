"""Fetch and verify the exact full-history repositories used by the H generator."""

import subprocess

from experiments.full_application_rl.v13.local_generation import sources


def main():
    specs = sources.OPEN[:10]
    for spec in specs:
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
        source = sources._read(spec)
        print(
            f"verified {spec['origin']} at {source.record['oid']} ({len(source.ancestry)} commits)",
            flush=True,
        )


if __name__ == "__main__":
    main()
