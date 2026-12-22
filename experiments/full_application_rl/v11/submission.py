"""V11 single-reply contract. Only a Public view is formatted in open mode."""

import hashlib
import random
import re
from pathlib import Path

from .. import core, runtime, sandbox
from ..core import digest

ROOT = Path("results/full-application-rl/v11")
MODES = ("open", "located", "choice")
SEEDS = (81173, 92027)


def location(task, view):
    ((name, _, broken, _),) = task["edits"]
    lines = view.files[name].splitlines()
    if lines.count(broken) != 1:
        raise ValueError("ambiguous location")
    return name, lines.index(broken) + 1


def options(task):
    from . import tasks

    lines = list(tasks.choices(task))
    if len(lines) != 4 or len(set(lines)) != 4:
        raise ValueError("ambiguous choices")
    random.Random("v11-letters:" + task["id"]).shuffle(lines)
    return lines


def prompt(task, view, mode, lines=None):
    if mode not in MODES:
        raise ValueError("mode")
    parts = [
        "Repair the Python program. One line is wrong.",
        view.ticket,
        "Starter code with line numbers",
    ]
    for name, code in sorted(view.files.items()):
        parts.extend([name, *[f"{i} {line}" for i, line in enumerate(code.splitlines(), 1)]])
    if mode != "open":
        name, i = location(task, view)
        parts.append(f"Fault location is {name} line {i}.")
    if mode == "choice":
        parts.append("Choose the replacement for that line. Submit a single letter A, B, C or D.")
        parts.extend(
            f"{letter}. {line.strip()}" for letter, line in zip("ABCD", lines, strict=True)
        )
    else:
        parts.append(
            "Submit one replacement line with this exact format: submit FILE LINE CODE\n"
            "Example for an unrelated file: submit rates.py 8 return x + 2\n"
            "Use a line number from the starter code. Indentation is preserved. "
            "Return only the submit command. No Markdown or explanation."
        )
    return "\n".join(parts)


def apply(view, mode, response, menu=None):
    files = view.files.copy()
    if mode == "choice":
        name, index, lines = menu
        if response not in ("A", "B", "C", "D"):
            return files, "invalid"
        code = lines["ABCD".index(response)]
        rows = files[name].splitlines()
        rows[index - 1] = code
        files[name] = "\n".join(rows) + "\n"
    elif mode in ("open", "located"):
        match = re.fullmatch(
            r"submit ([a-zA-Z_]\w{0,63}\.py) ([1-9]\d{0,5}) ([^\r\n]+)", response.strip()
        )
        if not match or len(response) > 16384:
            return files, "invalid"
        name, number, code = match.groups()
        index = int(number)
        if name not in files or len(code.splitlines()) != 1 or not code.strip():
            return files, "invalid"
        ep = core.reset(view, 0)
        if ep.step(f"edit {name} {index} {code.strip()}")["status"] != "edited":
            return files, "invalid"
        files = ep.files
    else:
        raise ValueError("mode")
    core.validate(files)
    return files, "submitted"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def contract():
    from experiments.coding_rl_v2 import harness, package

    modules = (core, runtime, sandbox, harness, package)
    return dict(
        schema="repair.grade.1",
        image=sandbox.IMAGE,
        flags=sandbox.flags(),
        supervisor=digest(runtime.SUPERVISOR),
        transport="stdin canonical JSON, isolated CPython -I -B",
        mode="fixed by supervisor",
        timeout=60,
        stochastic_cache=False,
        sources={mod.__name__: sha(mod.__file__) for mod in modules},
        wrapper=sha(__file__),
    )


def key(task, seed, files):
    return digest([contract(), seed, task["id"], digest(task), files])


def grade(task, seed, files, status):
    if status not in (
        "invalid",
        "submitted",
        "turn_limit",
        "token_limit",
        "cancelled",
        "infrastructure",
    ):
        raise ValueError("status")
    snapshot = files.copy()
    identity = key(task, seed, snapshot)
    verdict = runtime.grade(snapshot, task["cases"], task["expected"])
    score = verdict["reward"]
    official = (
        None
        if score is None or status in ("cancelled", "infrastructure")
        else score
        if status == "submitted"
        else 0
    )
    return dict(
        contract_key=identity,
        snapshot=digest(snapshot),
        status=status,
        semantic=score,
        official=official,
        verdict=verdict,
    )
