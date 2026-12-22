"""Inspect and play the synthetic tasks, run individual stages, or verify the local bundle."""

import argparse
import json
import sys

from . import (
    catalog,
    dataset,
    demos,
    evidence,
    gates,
    handoff,
    independent,
    invariants,
    pilot,
    transfer,
    validation,
)
from .core import ROOT, digest, raw
from .env import ApplicationEnv
from .generation import factory as f
from .replay import require


def ticket(family, index):
    t = f.get(family, index)
    return dict(id=t["id"], split=t["split"], **vars(f.expose(t)))


def emit(write=True):
    rows = catalog.read()
    folder = ROOT / "public"
    if write:
        folder.mkdir(exist_ok=True, parents=True)
    counts = {}
    for split in ("train", "dev", "test"):
        lines = []
        for row in rows:
            if row["split"] != split:
                continue
            public = ticket(row["family"], row["index"])
            require(
                public["id"] == row["id"]
                and public["split"] == split
                and digest({k: v for k, v in public.items() if k not in ("split", "id")})
                == row["public"],
                "public export",
            )
            lines.append(raw(public) + "\n")
        counts[split] = len(lines)
        dataset.same(folder / (split + ".jsonl"), "".join(lines).encode(), write)
    return counts


def play(family, index):
    env = ApplicationEnv(f.SPLITS[family])
    try:
        text, info = env.reset(family, index)
        print(text, info)
        for line in sys.stdin:
            # Optional JSON string for multi-line write actions in a terminal.
            action = json.loads(line) if line.startswith('"') else line.rstrip("\r\n")
            text, reward, done, cut, info = env.step(action)
            print(text, flush=True)
            if done or cut:
                print(raw(dict(reward=reward, terminated=done, truncated=cut, info=info)))
                break
    finally:
        env.close()


def main(argv=None):
    router = {
        "generate": catalog.generate,
        "bench": catalog.bench,
        "controls": handoff.controls,
        "pilot": pilot.run,
        "grade": pilot.worker,
        "expand": validation.run,
        "isolate": independent.run,
        "admit": gates.run,
        "invariants": invariants.run,
        "public": emit,
        "demos": demos.export,
        "encode": dataset.run,
        "transfer": transfer.run,
    }
    cli = argparse.ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(dest="command", required=True)
    for k in router:
        cmds.add_parser(k)
    for k in ("show", "play"):
        cmd = cmds.add_parser(k)
        cmd.add_argument("family", choices=f.SPLITS)
        cmd.add_argument("index", type=int)
    cmds.add_parser("verify", help="Offline audit. No Docker, model, network or training.")
    cmds.add_parser(
        "analyze", help="Include raw Harbor and tokenization checks on the original host."
    )
    args = cli.parse_args(argv)
    if args.command == "show":
        print(json.dumps(ticket(args.family, args.index), indent=2))
    elif args.command == "play":
        play(args.family, args.index)
    elif args.command in ("analyze", "verify"):
        result = evidence.audit(args.command == "analyze")
        counts = emit(False)
        print(result["jobs"], "sealed entries", counts, "public tasks")
        for section in ("pilot", "transfer"):
            print(section, result[section]["all"])
    else:
        result = router[args.command]()
        if result is not None:
            print(result)


if __name__ == "__main__":
    main()
