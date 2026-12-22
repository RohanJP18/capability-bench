# Optional Docker worker

`RepairEnv.submit_source(source, image=..., timeout=10.0)` uses this transport for a
single submission. The offline edit experiments have a different execution path.
The worker receives all request inputs in one batch and can correlate them.
Keep grading rules, expected answers, seeds, credentials and other task metadata
out of the requests. Never forward its raw replies to a policy.

```text
trusted caller ── source + request JSON lines ──► disposable Linux container
trusted grader ◄── checked JSON replies ◄─────── worker stdout
       │
       └── private answer checks and reward
```

The trusted caller supplies a reviewed local image, for example
`python:3.12-slim@sha256:<64 lowercase hex digits>`. The digest has to come from
the operator. An image name alone cannot establish trust. Docker must already have
the image. The adapter never pulls it. Use an isolated host or disposable VM with
a trusted Docker CLI, daemon and patched Linux kernel. On Windows the CLI
requires the local Linux engine named pipe `npipe:////./pipe/docker_engine_linux`.
The default Windows pipe stalled at Docker Desktop's volume registration even
without any mounts on the tested host. Linux uses `/var/run/docker.sock`.
The adapter uses an empty temporary CLI configuration. Remote contexts, proxy
configuration, a custom socket and host execution fallbacks are unsupported.

## Contract

Call `run_worker(source, requests, *, image, timeout=10.0)` with Python 3.12
standard-library source and a list of JSON inputs. For example, a worker with
`import json, sys` and `for line in sys.stdin: print(json.loads(line) + 1)`
on separate lines should return `[4, 6]` for `[3, 5]`. Each output line must
encode one JSON value in order. The adapter rejects invalid UTF-8, duplicate
keys, nonfinite numbers, unpaired surrogates and wrong line counts. The caller
still validates types and correctness.

| Resource | Limit per submission |
| --- | --- |
| Source and requests | 64 KiB of UTF-8 source, 4,096 requests and 1 MiB of compact request JSON lines |
| Output | 1 MiB stdout for answers, 64 KiB stderr discarded |
| Container | One CPU, 256 MiB memory, zero swap, 32 processes including the supervisor |
| Process | 64 file descriptors, 60 CPU seconds, core dumps disabled |
| Time | Positive timeout through 60 s for attached start and I/O, plus up to 5 s each for create, inspect and remove and additional local process teardown |

The container receives no host mounts. Its root filesystem is read-only, with
Docker-managed virtual filesystems still present. The launcher requests no network
or IPC sharing, user and group 65534, dropped capabilities, no new privileges,
disabled Docker logging, no health check and no restart. The bootstrap checks the
interpreter, identity, root mount, interfaces, seccomp filter mode, effective and
bounding capability sets and private cgroup v2 CPU, memory, swap and PID limits
before running source. LinuxKit exposes dormant tunnel devices even with
`--network=none`. The check rejects non-loopback devices unless they are known
default tunnels with `IFF_UP` cleared. A separate PID 1 supervisor arms a
70-second alarm as a backstop for a disconnected host.

- `CandidateError` covers invalid source, bad replies, confirmed nonzero worker
  exit and time or output overruns after startup.
- `InfrastructureError` covers configuration, invalid request batches, absent
  Docker, unverified startup or exit, transport and removal failures. Exclude
  these outcomes from scoring. The adapter makes no retries.

Once Docker returns a valid container ID, the adapter attempts forced removal
in a finally block, including on interruption. A lost create response can leave
an unstarted container. Host or daemon failures can leave other artifacts.
Inspect the isolated daemon after an incident and reconcile before further use.
Resource controls share the host kernel and cannot guarantee isolation from
kernel flaws, hostile images, side channels or a compromised daemon.

For input and output sizes I and O in bytes, normal JSON and pipe work takes
O(I + O) expected time and space, including decoded values, assuming bounded
nesting and ordinary numeric fields. Three threads drain both outputs and write
input concurrently to avoid pipe deadlocks. Each submission launches four CLI
commands on success. Container startup and teardown can dominate small batches.
Concurrency multiplies resource limits. No live throughput or memory profile
was measured.

## Reproduce from the repository root

On 2026-12-19 the Windows Python 3.12.16 run passed 42 tests in 8.75 seconds.
The 40 offline tests use a fixed inert subprocess simulator for pipe I/O,
validation, deadlines, cleanup requests and failure classification. The two
opt-in tests ran against Docker Engine 29.10.2 with a local Linux Python image.
They exercised the bootstrap, network and mount checks, echo, timeout and real
grading. The 70-second backstop after host loss remains untested.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q tests/test_coding_rl_sandbox.py
.\.venv\Scripts\ruff.exe check --no-cache experiments/coding_rl/sandbox tests/test_coding_rl_sandbox.py
.\.venv\Scripts\ruff.exe format --no-cache --check experiments/coding_rl/sandbox tests/test_coding_rl_sandbox.py
```

For an opt-in run on an isolated host, use the same reviewed local image.
The development fixtures at level 3, index 0, included 12 rack and six billing
cases. Both references earned 1 and both unchanged starters earned 0 via
`RepairEnv.submit_source`. The four calls took 0.495–0.565 seconds each,
including grading and teardown. These are synthetic checks with a small sample.
To record a new proof, also set `CODING_RL_TEST_PROOF=1` for the test process.
This creates `results/coding-rl-docker/proof.json` and refuses to overwrite it.

```powershell
$env:CODING_RL_TEST_IMAGE = 'python@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b'
$env:CODING_RL_TEST_DOCKER = "1"
try {
    .\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -q tests/test_coding_rl_sandbox.py -k live_local_image
} finally {
    Remove-Item Env:CODING_RL_TEST_DOCKER, Env:CODING_RL_TEST_IMAGE
}
```
