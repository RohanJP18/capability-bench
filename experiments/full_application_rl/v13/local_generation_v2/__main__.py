"""Offline local discovery and separately provisioned final assembly."""

import argparse
import json
import sqlite3
import subprocess
import sys

from ..local_generation.sources import require
from . import audit, custody


def _options():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("operation", choices=["prepare", "check", "verify"])
    parser.add_argument("--profile", choices=["discovery", "scored"], default="discovery")
    parser.add_argument("--input", choices=["open", "flow"])
    for name in (
        "input-lock",
        "run",
        "lock",
        "custody",
        "custody-lock",
        "grants-lock",
        "roles-lock",
    ):
        parser.add_argument("--" + name)
    parser.add_argument("--workers", type=int, choices=(1, 2))
    return parser


def _execute(args):
    op = args.operation
    pins = dict(
        custody=args.custody,
        custody_lock=args.custody_lock,
        grants_lock=args.grants_lock,
        roles_lock=args.roles_lock,
    )
    if args.profile == "scored":
        require(
            op in ("check", "verify")
            and all(
                x is None for x in [args.run, args.input, args.lock, args.input_lock, args.workers]
            )
        )
        if not all(pins.values()):
            raise audit.Incomplete("independent custody required")
        plan = custody.scored_plan(args.custody)
        require(plan["producer"] == audit.key("producer", audit.producer()))
        return custody.assemble(**pins, plan=plan, operation=op)
    require(all(v is None for v in pins.values()))
    if op == "prepare":
        require(args.input and not any([args.run, args.lock, args.input_lock, args.workers]))
        return dict(input_lock=audit.prepare(args.input), study=args.input)
    if op == "check":
        require(args.input and args.run and args.lock is None)
        release = audit.check(args.input, args.input_lock, args.run, args.workers or 2)
        return dict(run=args.run, release=release, qualification="HOLD")
    require(args.run and args.input is args.input_lock is args.workers is None)
    result = audit.verify(args.run, args.lock)
    return dict(
        run=args.run,
        semantic=result["semantic"],
        qualification="HOLD",
        builds=result["builds"],
        status="verified discovery",
    )


def main(argv=None):
    try:
        argv = sys.argv[1:] if argv is None else argv
        flags = [s.split("=")[0] for s in argv if s.startswith("--")]
        require(len(set(flags)) == len(flags))
        result = _execute(_options().parse_args(argv))
    except (
        audit.Incomplete,
        custody.Hold,
        FileNotFoundError,
        TimeoutError,
        subprocess.SubprocessError,
    ) as exc:
        print(json.dumps(dict(status="HOLD", reason=type(exc).__name__)))
        return 2
    except (ValueError, TypeError, KeyError, IndexError, sqlite3.Error, FileExistsError) as exc:
        print(json.dumps(dict(status="REJECT", reason=type(exc).__name__)))
        return 1
    except (OSError, RuntimeError) as exc:
        print(json.dumps(dict(status="HOLD", reason=type(exc).__name__)))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
