"""Bounded, fail-closed LG3 command-line entry point."""

import argparse
import json
import re
import sys
from pathlib import Path

from . import Hold, Reject, need, require, valid_id
from .operator import (
    authorize,
    grant_commitment,
    load_production_registry,
    pinned_producer_manifest,
    store_order,
    verify_production_custody,
)

_RUN = re.compile(r"[a-z][a-z0-9-]{0,47}")
_RESERVED_RUNS = {"con", "prn", "aux", "nul"}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Reject("invalid arguments")


class _Unique(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise Reject("duplicate argument")
        setattr(namespace, self.dest, values)


def _parser():
    parser = _Parser(allow_abbrev=False, add_help=False)
    parser.add_argument("operation", choices=("check", "verify"))
    parser.add_argument("--profile", choices=("discovery", "scored"), action=_Unique)
    parser.add_argument("--input", choices=("open", "flow"), action=_Unique)
    parser.add_argument("--run", action=_Unique)
    parser.add_argument("--lock", action=_Unique)
    parser.add_argument("--custody", action=_Unique)
    parser.add_argument("--custody-lock", action=_Unique)
    parser.add_argument("--grants-lock", action=_Unique)
    parser.add_argument("--roles-lock", action=_Unique)
    parser.add_argument("--workers", type=int, choices=(1, 2), action=_Unique)
    return parser


def _result(state, reason, **fields):
    return {
        "state": state,
        "reason": reason,
        "qualification": "HOLD",
        "production": "BLOCKED",
        **fields,
    }


def _run_name(value):
    require(type(value) is str and _RUN.fullmatch(value) is not None, "invalid run name")
    require(value not in _RESERVED_RUNS, "invalid run name")
    require(not re.fullmatch(r"com\d|lpt\d", value), "invalid run name")
    return value


def _custody_path(value):
    require(type(value) is str and bool(value), "malformed custody locator")
    path = Path(value)
    require(path.is_absolute(), "malformed custody locator")
    require(".." not in path.parts and str(path) == value, "malformed custody locator")
    require(path.resolve(strict=False) == path, "malformed custody locator")
    return str(path)


def _scored(args):
    need(args.operation == "verify", "scored profile only supports verify")
    values = (args.custody, args.custody_lock, args.grants_lock, args.roles_lock)
    need(all(value is not None for value in values), "independent custody required")
    need(
        args.input is None and args.run is None and args.lock is None and args.workers is None,
        "scored profile accepts only custody locators",
    )
    custody = _custody_path(args.custody)
    for value in (args.custody_lock, args.grants_lock, args.roles_lock):
        require(valid_id(value), "malformed custody locator")

    project_root = Path(__file__).resolve().parents[4]
    pinned_producer_manifest(project_root)
    registry = load_production_registry(project_root)
    need(custody == registry["roots"]["evaluation"], "custody root mismatch")
    need(args.custody_lock == registry["final"], "custody lock mismatch")
    need(args.grants_lock == grant_commitment(registry), "grant lock mismatch")
    need(args.roles_lock == registry["roles"], "role lock mismatch")

    evaluator = next(
        (row[0] for row in registry["grants"] if row[2:4] == ["evaluation", "evaluation"]),
        None,
    )
    need(evaluator is not None, "evaluation grant unavailable")
    authorize(registry, evaluator, "evaluation", "evaluation")
    need(len(store_order()) == 15, "store protocol unavailable")
    verified = verify_production_custody(project_root)
    return _result(
        "review_pending",
        "automated custody replay passed; three independent reviews required",
        final=verified["final"],
        stores=len(verified["stores"]),
        receipts=sum(row["receipts"] for row in verified["stores"]),
    )


def _discovery(args):
    custody = (args.custody, args.custody_lock, args.grants_lock, args.roles_lock)
    need(
        not any(value is not None for value in custody),
        "discovery cannot use scored custody locators",
    )
    if args.operation == "check":
        need(args.input is not None and args.run is not None, "discovery input and run required")
        _run_name(args.run)
        need(args.lock is None, "check does not accept a release lock")
        need(args.workers in (None, 2), "discovery check requires two workers")
        # Collection needs an LG3 physical-intent adapter.  Keep this CLI
        # read-only and never fall back to the LG2 writer or an unsealed run.
        raise Hold("discovery collection requires LG3 intent adapter")

    need(args.run is not None and args.lock is not None, "run and lock required")
    _run_name(args.run)
    require(valid_id(args.lock), "invalid discovery lock")
    require(args.input is None and args.workers is None, "verify accepts only run and lock")
    raise Hold("LG3 cold verifier unavailable; legacy locks are not accepted")


def _execute(args):
    if (args.profile or "discovery") == "scored":
        return _scored(args)
    require(
        args.custody is None
        and args.custody_lock is None
        and args.grants_lock is None
        and args.roles_lock is None,
        "discovery cannot use scored custody locators",
    )
    return _discovery(args)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = _parser().parse_args(argv)
        output = _execute(args)
    except Hold as exc:
        output = _result("held", str(exc))
        print(json.dumps(output, sort_keys=True))
        return 2
    except (Reject, ValueError, TypeError, KeyError, OSError) as exc:
        output = _result("held", str(exc))
        print(json.dumps(output, sort_keys=True))
        return 1
    print(json.dumps(output, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
