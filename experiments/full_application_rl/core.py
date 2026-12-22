"""Pure in-memory workspace transitions. All program execution is delegated."""

import difflib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from experiments.capability_training.pilot import SOURCE, public
from experiments.coding_rl_v2.package import digest, raw

ROOT = Path("results/full-application-rl")
TOOLS = """You are the developer. Fix all bugs in the Python application. Use one command per reply.
read FILE [START]     show numbered lines
find TEXT             search source
edit FILE N CODE      replace line N with CODE, preserving indentation
write FILE            replace the whole file with code on following lines
test                  run public examples
run COMMAND           run a shell command in a disposable copy (edits do not persist)
diff                  show changes
submit                finish and grade the current files
Example action: read worker.py
Example edit: edit fees.py 5 return price - refund
Only edit or write can change existing files. Use plain text. No markdown or explanation.
Inspect code before editing. Submit when ready."""
MAX_TURNS = 12
TOKENS = 2048
TIME = 300


@dataclass(frozen=True)
class Public:
    ticket: str
    files: dict[str, str]
    inputs: list
    outputs: list


def original(i):
    _, files = public(i)
    ticket = (SOURCE / f"task-{i}" / "instruction.md").read_text(encoding="utf8")
    rows = [
        [json.loads(line) for line in block.strip().splitlines()]
        for block in re.findall(r"```jsonl?\n(.*?)```", ticket, re.S)
    ]
    if len(rows) != 2 or len(rows[0]) != len(rows[1]):
        raise ValueError("public examples")
    return Public(ticket, files, *rows)


def validate(files):
    if (
        not files
        or len(files) > 50
        or any(
            not re.fullmatch(r"[a-zA-Z_]\w{0,63}\.py", k) or not isinstance(v, str) or "\0" in v
            for k, v in files.items()
        )
        or sum(len(v.encode()) for v in files.values()) > 256000
    ):
        raise ValueError("invalid files")


def reset(task, seed, execute=None):
    return Episode(task, seed, execute)


class Episode:
    def __init__(self, task, seed, execute):
        validate(task.files)
        self.start = task
        self.seed = seed
        self.execute = execute
        self.files = task.files.copy()
        self.log = []
        self.reason = None
        self.tokens = 0

    @property
    def done(self):
        return self.reason is not None

    def observation(self):
        listing = ", ".join(sorted(self.files))
        return (
            f"{TOOLS}\n\n{self.start.ticket}\n\nFiles: {listing}\n"
            f"Commands remaining: {MAX_TURNS - len(self.log)}"
        )

    def _do(self, action):
        fence = re.fullmatch(r"```(?:sh|bash|text|python)?[ \t]*\n(.*?)\n```", action.strip(), re.S)
        if fence and "```" not in fence[1]:
            action = fence[1]
        first, _, body = action.strip().partition("\n")
        cmd, _, arg = first.partition(" ")
        cmd = cmd.lower()
        arg = arg.strip()
        if cmd != "write" and body:
            raise ValueError("one command only")
        if cmd == "submit" and not arg:
            self.reason = "submitted"
            return "submitted", digest(self.files)
        if cmd == "ls" and not arg:
            return "listed", ", ".join(sorted(self.files))
        if cmd == "diff" and not arg:
            return "diff", "".join(
                line
                for f in sorted(self.files)
                for line in difflib.unified_diff(
                    self.start.files[f].splitlines(True),
                    self.files[f].splitlines(True),
                    fromfile=f,
                    tofile=f,
                    n=1,
                )
            ) or "No changes."
        if cmd == "find" and arg:
            lines = (
                f"{f}:{i} {line}"
                for f in sorted(self.files)
                for i, line in enumerate(self.files[f].splitlines(), 1)
                if arg.lower() in line.lower()
            )
            return "searched", "\n".join(lines) or "No matches."
        if cmd in ("read", "edit", "write"):
            parts = arg.split(maxsplit=2)
            if not parts or parts[0] not in self.files:
                raise ValueError("unknown file")
            f = parts[0]
            lines = self.files[f].splitlines()
            if cmd == "write":
                if len(parts) != 1 or not body.strip():
                    raise ValueError("missing file body")
                text = body.rstrip() + "\n"
            else:
                idx = (
                    int(parts[1])
                    if len(parts) >= 2 and parts[1].isdecimal() and len(parts[1]) < 7
                    else 1
                    if len(parts) == 1
                    else 0
                )
                if idx < 1 or idx > len(lines):
                    raise ValueError("invalid line number")
                if cmd == "read" and len(parts) <= 2:
                    return "read", "\n".join(
                        f"{i} {line}" for i, line in enumerate(lines[idx - 1 :], idx)
                    )
                if cmd != "edit" or len(parts) != 3:
                    raise ValueError("use edit FILE N CODE")
                prior = lines[idx - 1]
                lines[idx - 1] = prior[: len(prior) - len(prior.lstrip())] + parts[2]
                text = "\n".join(lines) + "\n"
            current = {**self.files, f: text}
            validate(current)
            if current == self.files:
                raise ValueError("no change")
            self.files = current
            return "edited", f"Updated {f}."
        if (cmd == "test" and not arg) or (cmd == "run" and arg):
            if self.execute is None:
                raise RuntimeError("no sandbox")
            r = self.execute(
                self.files.copy(),
                cmd if cmd == "test" else "run " + arg,
                self.start.inputs if cmd == "test" else [],
            )
            display = r["output"]
            if cmd == "test":
                display = (
                    "Public output:\n"
                    + display[:2000]
                    + "\nExample output (other valid answers may exist):\n"
                    + "\n".join(map(raw, self.start.outputs))
                )
            if r["status"] == "infrastructure":
                self.reason = "infrastructure"
            return r["status"], display
        raise ValueError("invalid command. Use read, find, edit, write, run, test, diff or submit.")

    def step(self, action, generated=0):
        if self.done:
            raise RuntimeError("closed episode")
        self.tokens += generated
        before = digest(self.files)
        try:
            if len(action) > 16384 or "\0" in action:
                raise ValueError("invalid command")
            status, out = self._do(action)
        except (ValueError, UnicodeError) as exc:
            status, out = "invalid", str(exc)[:180]
        if len(out) > 3200:
            out = out[:3174] + "\n[output truncated]"
        r = dict(
            turn=len(self.log) + 1,
            action=action,
            status=status,
            output=out,
            before=before,
            after=digest(self.files),
            generated=generated,
        )
        self.log.append(r)
        if not self.done and (len(self.log) >= MAX_TURNS or self.tokens >= TOKENS):
            self.reason = "token_limit" if self.tokens >= TOKENS else "turn_limit"
        return r

    def submit(self):
        if self.reason != "submitted":
            raise RuntimeError("no submission")
        return self.files.copy()

    def close(self):
        if not self.done:
            self.reason = "closed"
        self.files = {}
