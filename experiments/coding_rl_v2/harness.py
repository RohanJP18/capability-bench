"""Trusted verifier. The submission is only started inside a Linux verifier sandbox."""

import json
import math
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

LIMIT = 8 * 1024 * 1024
DEADLINE = 45


class Wrong(Exception):
    """Only a confirmed violation of the submitted program's contract."""


def strict(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def finite(raw):
    number = float(raw)
    if not math.isfinite(number):
        raise ValueError("nonfinite")
    return number


def assess(batch, raw, check):
    if len(raw) > LIMIT:
        raise Wrong("output limit")
    lines = raw.removesuffix(b"\n").split(b"\n")
    if len(lines) != len(batch):
        raise Wrong("line count")
    for i, (q, line) in enumerate(zip(batch, lines, strict=True), 1):
        try:
            a = json.loads(
                line.decode("utf8"),
                object_pairs_hook=strict,
                parse_constant=finite,
                parse_float=finite,
            )
        except (ValueError, RecursionError) as exc:
            raise Wrong(f"request {i} invalid JSON") from exc
        try:
            check(q, a)
        except AssertionError as exc:
            raise Wrong(f"request {i} semantic assertion") from exc


def limits():
    import resource

    for name, cap in [
        (resource.RLIMIT_FSIZE, LIMIT + 1),
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_NOFILE, 128),
        (resource.RLIMIT_NPROC, 32),
    ]:
        resource.setrlimit(name, (cap, cap))


def execute(batch):
    payload = b"".join(
        json.dumps(r, allow_nan=False, separators=(",", ":")).encode() + b"\n" for r in batch
    )
    if len(payload) > 16 * 1024**2:
        raise RuntimeError("invalid test batch")
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen(
            [sys.executable, "-B", "worker.py"],
            cwd="/app",
            stdin=subprocess.PIPE,
            stdout=output,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            user=65534,
            group=65534,
            extra_groups=[],
            preexec_fn=limits,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp", "LANG": "C.UTF-8"},
        ) as proc:
            try:
                proc.communicate(input=payload, timeout=DEADLINE)
            except subprocess.TimeoutExpired as exc:
                raise Wrong("worker deadline") from exc
            finally:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if proc.returncode:
                if proc.returncode == -signal.SIGKILL:
                    raise RuntimeError("unexplained termination")
                raise Wrong(f"worker exit {proc.returncode}")
        output.seek(0)
        return output.read(LIMIT + 1)


def main():
    if not __debug__:
        raise RuntimeError("assertions disabled")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import judge

    reward = Path("/logs/verifier/reward.txt")
    try:
        for stress in (False, True):
            cases = judge.cases(stress)
            if not cases:
                raise RuntimeError("empty test batch")
            assess(cases, execute(cases), judge.check)
            print("stress" if stress else "functional", "passed", len(cases), flush=True)
    except Wrong as exc:
        print("candidate failed", exc, flush=True)
        reward.write_text("0\n")
    else:
        reward.write_text("1\n")


if __name__ == "__main__":
    main()
