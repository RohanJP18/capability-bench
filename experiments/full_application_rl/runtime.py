"""V8 student grading revision 2. Preserve the initial pilot command runtime separately."""

import subprocess
import time

from .core import digest, raw, validate
from .sandbox import launch, score, valid

# This supervisor is container PID 1. On timeout its exit tears down the namespace.
# No kill capability is granted to signal across UIDs. Never use Popen as a context
# manager here, since its __exit__ waits for the untrusted child.
SUPERVISOR = r"""import json,sys,tempfile,subprocess,pathlib,signal,resource,os
payload=json.load(sys.stdin)
d=pathlib.Path('/tmp/app')
d.mkdir(mode=0o755)
for name,text in payload["files"].items():
    (d/name).write_text(text,encoding='utf8')
def limit():
    for k,n in [(resource.RLIMIT_NOFILE,64),(resource.RLIMIT_FSIZE,262144),
                (resource.RLIMIT_CORE,0),(resource.RLIMIT_NPROC,12)]:
        resource.setrlimit(k,(n,n))
    resource.setrlimit(resource.RLIMIT_CPU,(4,5))
with tempfile.TemporaryFile() as fp:
    child=subprocess.Popen([sys.executable,'-B','worker.py'],
        stdin=subprocess.PIPE,stdout=fp,stderr=subprocess.DEVNULL,
        user=65534,group=65534,extra_groups=[],preexec_fn=limit,cwd=d,
        env={'PATH':'/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','HOME':'/tmp'})
    try:
        child.communicate(input=payload['data'].encode(),timeout=7)
    except subprocess.TimeoutExpired:
        os._exit(21)
    if child.returncode==-signal.SIGKILL:sys.exit(22)
    if child.returncode==-signal.SIGXCPU:sys.exit(21)
    if child.returncode:sys.exit(20)
    fp.seek(0)
    sys.stdout.buffer.write(fp.read(262144))
"""


def classify(code):
    return {0: "executed", 20: "candidate_exit", 21: "deadline"}.get(code, "infrastructure")


def grade(files, requests, expected):
    validate(files)
    if not requests or len(requests) != len(expected):
        raise ValueError("invalid fixture")
    payload = dict(files=files, data="".join(raw(q) + "\n" for q in requests))
    key = digest([SUPERVISOR, payload, expected])
    t0 = time.monotonic()
    try:
        result = launch(SUPERVISOR, payload)
    except (OSError, subprocess.SubprocessError) as exc:
        return dict(reward=None, reason="infrastructure", source=type(exc).__name__, key=key)
    reason = classify(result.returncode)
    out = dict(key=key, exit=result.returncode, elapsed=time.monotonic() - t0)
    if reason != "executed":
        return dict(out, reward=None if reason == "infrastructure" else 0, reason=reason)
    text = result.stdout.decode("utf8") if valid(result.stdout) else ""
    passed = score(expected, text)
    lines = text.removesuffix("\n").split("\n")
    flags = (
        [score([y], line) for y, line in zip(expected, lines, strict=True)]
        if len(lines) == len(expected)
        else None
    )
    return dict(out, reward=passed, reason="pass" if passed else "mismatch", cases=flags)
