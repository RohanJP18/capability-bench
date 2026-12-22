"""Optional Docker transport. Grading and answer keys stay in the caller."""

import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time

_IMAGE = re.compile(
    r"(?:docker\.io/library/)?python(?::3\.12(?:\.\d+)?(?:-[a-z0-9.-]+)?)?@sha256:[a-f0-9]{64}"
)
_MIB = 1 << 20
_READY = b"worker-ready\n"
_LIMITS = (
    "--interactive",
    "--pull=never",
    "--network=none",
    "--read-only",
    "--ipc=none",
    "--cgroupns=private",
    "--init=false",
    "--restart=no",
    "--no-healthcheck",
    "--user=65534:65534",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--pids-limit=32",
    "--cpus=1",
    "--memory=256m",
    "--memory-swap=256m",
    "--log-driver=none",
    "--ulimit=nofile=64:64",
    "--ulimit=core=0:0",
    "--ulimit=cpu=60:60",
    "--entrypoint=/usr/local/bin/python3.12",
)

# The command below is fixed. Docker receives both source and cases over stdin,
# after creation, so neither appears in container metadata or command arguments.
_BOOT = """
import json, os, signal, socket, sys
from pathlib import Path
if sys.version_info[:2] != (3, 12) or sys.platform != 'linux' or os.getpid() != 1:
    sys.exit(1)
signal.signal(signal.SIGALRM, lambda *_: os._exit(124))
signal.alarm(70)
status = dict(line.split(':', 1) for line in Path('/proc/self/status').read_text().splitlines())
cg = Path('/sys/fs/cgroup')
quota, period = map(int, (cg / 'cpu.max').read_text().split())
# LinuxKit creates dormant tunnel devices even with --network=none. Accept only
# known defaults with IFF_UP cleared. No capability can bring them up.
tunnels = {'tunl0','gre0','gretap0','erspan0','ip_vti0','ip6_vti0','sit0','ip6tnl0','ip6gre0'}
devices = {n for _, n in socket.if_nameindex()} - {'lo'}
if not (
    os.getuid() == os.getgid() == 65534 and os.statvfs('/').f_flag & os.ST_RDONLY
    and int(status['NoNewPrivs']) == 1 and int(status['Seccomp']) == 2
    and int(status['CapEff'], 16) == 0 and int(status['CapBnd'], 16) == 0
    and devices <= tunnels
    and all(int((Path('/sys/class/net') / n / 'flags').read_text(), 16) & 1 == 0 for n in devices)
    and int((cg / 'memory.max').read_text()) <= 268435456
    and int((cg / 'memory.swap.max').read_text()) == 0
    and int((cg / 'pids.max').read_text()) <= 32 and 0 < quota <= period
):
    sys.exit(1)
# PID 1 keeps an independent wall limit if the host runner disappears.
child = os.fork()
if child:
    code = os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])
    os._exit(code if code >= 0 else 128 - code)
source = json.loads(sys.stdin.buffer.readline())
print('worker-ready', flush=True)
exec(compile(source, 'worker.py', 'exec'), {'__name__': '__main__', '__file__': 'worker.py'})
"""


class CandidateError(Exception):
    """The worker failed within a confirmed runtime or broke the protocol."""


class InfrastructureError(Exception):
    """Execution or cleanup could not be verified. Exclude this observation."""


def _payload(source: str, requests: list) -> bytearray:
    try:
        if not isinstance(source, str) or len(source) > 65536 or len(source.encode()) > 65536:
            raise CandidateError("invalid or oversized worker source")
    except UnicodeError:
        raise CandidateError("invalid worker source encoding") from None
    if not isinstance(requests, list) or len(requests) > 4096:
        raise InfrastructureError("invalid request batch")
    data = bytearray(json.dumps(source).encode() + b"\n")
    end = len(data) + _MIB
    encoder = json.JSONEncoder(ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    try:
        for request in requests:
            for part in encoder.iterencode(request):
                if len(part) >= end - len(data):
                    raise InfrastructureError("oversized request batch")
                data.extend(part.encode())
            data.append(10)
            if len(data) > end:
                raise InfrastructureError("oversized request batch")
    except (ValueError, TypeError, RecursionError):
        raise InfrastructureError("invalid request JSON") from None
    return data


def _unique_object(pairs: list) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate object key")
    return obj


def _answers(output: bytes, count: int) -> list:
    lines = output.removesuffix(b"\n").split(b"\n", count) if output else []
    if len(lines) != count:
        raise CandidateError("wrong response count")
    try:
        answers = [json.loads(line.decode(), object_pairs_hook=_unique_object) for line in lines]
        # Ensure downstream consumers never see nonfinite numbers or lone surrogates.
        json.dumps(answers, ensure_ascii=False, allow_nan=False).encode()
    except (ValueError, RecursionError):
        raise CandidateError("invalid response JSON") from None
    return answers


def _control(cli: list, env: dict, *args: str) -> bytes:
    # Control commands emit only Docker metadata. No candidate stream is captured here.
    result = subprocess.run(
        [*cli, *args],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=5,
    )
    if result.returncode:
        raise InfrastructureError(f"docker {args[0]} failed")
    return result.stdout.strip()


def _exchange(command: list, env: dict, data: bytearray, timeout: float) -> tuple[int, bytes]:
    """Drain both pipes concurrently while writing. Never buffer unbounded output."""
    deadline = time.monotonic() + timeout
    completed = queue.SimpleQueue()
    output = bytearray()

    def send(stream):
        try:
            with stream:
                view = memoryview(data)
                while view:
                    written = stream.write(view)
                    if not written:
                        raise OSError
                    view = view[written:]
        except BrokenPipeError:
            pass  # Early exit is checked independently against Docker's recorded status.
        except OSError:
            completed.put("io")
            return
        completed.put(None)

    def drain(stream, limit, capture):
        try:
            with stream:
                while chunk := stream.read(16384):
                    if capture:
                        output.extend(chunk)
                    limit -= len(chunk)
                    if limit < 0:
                        completed.put("output limit")
                        return
        except OSError:
            completed.put("io")
            return
        completed.put(None)

    proc = subprocess.Popen(
        command,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,
    )
    threads = []
    try:
        for target, args in (
            (drain, (proc.stdout, _MIB + len(_READY), True)),
            (drain, (proc.stderr, 65536, False)),
            (send, (proc.stdin,)),
        ):
            thread = threading.Thread(target=target, args=args, daemon=True)
            thread.start()
            threads.append(thread)
        for _ in threads:
            failure = completed.get(timeout=max(0.0, deadline - time.monotonic()))
            if failure:
                break
        if not failure:
            proc.wait(timeout=max(0.0, deadline - time.monotonic()))
    except (queue.Empty, subprocess.TimeoutExpired):
        failure = "timeout"
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2)
        for thread in threads:
            thread.join(timeout=1)
            if thread.is_alive():
                raise InfrastructureError("docker pipe did not close")

    if failure == "io" or not output.startswith(_READY):
        raise InfrastructureError("unverified sandbox startup or transport")
    if failure:
        raise CandidateError(f"worker {failure}")
    return proc.returncode, bytes(output[len(_READY) :])


def run_worker(source: str, requests: list, *, image: str, timeout: float = 10.0) -> list:
    """Run one disposable Python worker and return its untrusted JSON values."""
    if not isinstance(image, str) or not _IMAGE.fullmatch(image):
        raise InfrastructureError("a pinned Python 3.12 image is required")
    if type(timeout) not in (float, int) or not 0 < timeout <= 60:
        raise InfrastructureError("invalid sandbox timeout")
    data = _payload(source, requests)
    docker = shutil.which("docker.exe" if os.name == "nt" else "docker")
    if not docker:
        raise InfrastructureError("Docker CLI unavailable")
    host = (
        "npipe:////./pipe/docker_engine_linux" if os.name == "nt" else "unix:///var/run/docker.sock"
    )
    # Ignore remote contexts and proxy variables, including Docker config proxy injection.
    env = {k: os.environ[k] for k in ("SystemRoot", "TEMP", "TMP", "PATH") if k in os.environ}
    try:
        with tempfile.TemporaryDirectory() as config:
            cli = [docker, "--host", host, "--config", config]
            raw = _control(
                cli,
                env,
                "create",
                *_LIMITS,
                image,
                "-I",
                "-S",
                "-B",
                "-u",
                "-X",
                "utf8",
                "-c",
                _BOOT,
            )
            if not re.fullmatch(rb"[a-f0-9]{64}", raw):
                raise InfrastructureError("invalid Docker container ID")
            cid = raw.decode("ascii")
            try:
                code, output = _exchange(
                    [*cli, "start", "--attach", "--interactive", cid], env, data, timeout
                )
                status = _control(
                    cli, env, "inspect", "--format={{.State.Status}} {{.State.ExitCode}}", cid
                )
                if code < 0 or status != f"exited {code}".encode():
                    raise InfrastructureError("unverified worker exit")
                if code:
                    raise CandidateError("worker exited unsuccessfully")
                return _answers(output, len(requests))
            finally:
                _control(cli, env, "rm", "--force", cid)
    except (OSError, subprocess.SubprocessError, RuntimeError):
        raise InfrastructureError("Docker unavailable or unresponsive") from None
