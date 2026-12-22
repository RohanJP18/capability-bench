"""Local V10 stage entry point."""

import argparse
from importlib import import_module

COMMANDS = {
    "prepare": ("curriculum", "run"),
    "validate": ("quality", "run"),
    "profile": ("fit", "profile"),
    "train": ("fit", "run"),
    "evaluate": ("evaluate", "run"),
    "regrade": ("reconstruct", "run"),
    "audit": ("audit", "run"),
    "bundle": ("bundle", "build"),
}


def resolve(stage):
    if stage not in COMMANDS:
        raise ValueError("unknown stage")
    module, name = COMMANDS[stage]
    return getattr(import_module("." + module, __package__), name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="stage", required=True)
    for stage in COMMANDS:
        p = commands.add_parser(stage)
        if stage == "audit":
            p.add_argument("--local", action="store_true")
        if stage == "bundle":
            how = p.add_mutually_exclusive_group(required=True)
            how.add_argument("--build", action="store_true")
            how.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.stage == "audit":
        resolve("audit")(local=args.local)
    elif args.stage == "bundle" and args.verify:
        from . import bundle

        bundle.verify()
    else:
        resolve(args.stage)()


if __name__ == "__main__":
    main()
