"""Deterministic, public-only baseline. Executed by the offline batch worker in Docker."""

import ast
import importlib
import json
import os
import re
import signal
from pathlib import Path


def candidates(line):
    """Generate local expression simplifications without a table of correct patches."""

    def rewrites():
        for pattern, replacement in [
            (r"\b([a-z]+)\s*[+-]\s*1\b", r"\1"),
            (r"max\(\s*0\s*,\s*(\w+)\s*-\s*1\)", r"\1"),
            (r"\b(n|count)\s*\+\s*1\b", r"\1"),
            (r"([, (])1,\s*(n|count)\)", r"\1\2)"),
            (r",\s*1\)$", ")"),
            (r" ([<>])= ", r" \1 "),
            (r" ([<>]) ", r" \1= "),
            (r" != ", " == "),
            (r" == ", " != "),
            (r" False\b", " True"),
            (r" None$", " True"),
            (r"\b(\w+)\s*<\s*0:", r"not \1:"),
            (r"(\bif )(\w+) == [12]:", r"\1not \2:"),
            (r"yield \[(\w+)\]$", r"yield list(\1)"),
            (r"(\breturn )(\w+)\[:n\]", r"\1\2[-n:]"),
            (r"([a-z]+)\[0\]", r"\1[n]"),
            (r"([\"'])[- ]?\1(?=\s*\)$)", "'_'"),
            (r"([\"'])[-_]?\1(?=\s*\)$)", "' '"),
            (r"([\"'])[ _]?\1(?=\s*\)$)", "'-'"),
            (r"\b(\w+)\s*,\s*(\w+)\)", r"\2, \1)"),
        ]:
            yield re.sub(pattern, replacement, line)
        for m in re.finditer(r"(?<![\w.])\d+(?![\w.])", line):
            for value in ["n", "count", "1", "0", "2", "3", "10", "9"]:
                yield line[: m.start()] + value + line[m.end() :]
        for m in re.finditer(r"\((?:\d+,\s*)+\d*\)", line):
            nums = re.findall(r"\d+", m.group())
            if nums:
                for value in range(min(map(int, nums)) - 1, max(map(int, nums)) + 2):
                    yield (
                        line[: m.start()]
                        + repr(tuple(sorted({*map(int, nums), value})))
                        + line[m.end() :]
                    )

    for alt in dict.fromkeys(rewrites()):
        if alt != line:
            yield alt


def witness(info):
    # Evaluate one visible example in a fresh interpreter state after each action.
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if not pid:
        os.close(read_fd)
        signal.alarm(3)
        try:
            importlib.invalidate_caches()
            m = importlib.import_module(info["module"])
            outcome = repr(eval(info["example"], {"m": m}))
        except Exception as exc:
            outcome = "!" + type(exc).__name__
        os.write(write_fd, outcome[:512].encode())
        os._exit(0)
    os.close(write_fd)
    with os.fdopen(read_fd) as stream:
        outcome = stream.read()
    if os.waitpid(pid, 0)[1]:
        raise RuntimeError("public example timeout")
    return re.sub(r"(<list_iterator object at )0x[0-9a-f]+>", r"\1ADDRESS>", outcome)


def solve(task, budget):
    events = []

    def event(action, obs, **kwargs):
        events.append(dict(action=action, arguments=kwargs, observation=obs))

    for info in task["requirements"]:
        path = Path(info["path"])
        text = path.read_text()
        lines = text.splitlines(True)
        f = next(
            n
            for n in ast.parse(text).body
            if isinstance(n, ast.FunctionDef) and n.name == info["function"]
        )
        start = f.body[1].lineno if ast.get_docstring(f) and len(f.body) > 1 else f.lineno
        indices = list(range(start - 1, f.end_lineno))
        event(
            "read", "".join(f"{i + 1} {lines[i]}" for i in indices), path=str(path), function=f.name
        )
        seen = witness(info)
        event("test", seen, example=info["example"])
        if seen == info["expected"]:
            continue
        proposals = []
        for i in indices:
            line = lines[i].rstrip("\n")
            if not line.strip() or line.strip().startswith("#"):
                continue
            for rank, alt in enumerate(candidates(line)):
                changed = lines.copy()
                changed[i] = alt + "\n"
                proposals.append((rank, i, alt, changed))
        used = 0
        for _, i, alt, changed in sorted(proposals):
            if used >= budget:
                break
            body = "".join(changed)
            try:
                ast.parse(body)
            except SyntaxError:
                continue
            used += 1
            path.write_text(body)
            event("edit", "applied", path=str(path), line=i + 1, replacement=alt)
            seen = witness(info)
            event("test", seen, example=info["example"])
            if seen == info["expected"]:
                break
            path.write_text(text)
            event("restore", "restored", path=str(path), line=i + 1)
    event("submit", "accepted for grading")
    return dict(
        events=events, files={r["path"]: Path(r["path"]).read_text() for r in task["requirements"]}
    )


if __name__ == "__main__":
    job = json.loads(Path("public.json").read_text())
    print(json.dumps(solve(job["task"], job["budget"])))
