# V3 verifier challenges

Run from the project root with Python 3.12. The local generator and manifest must match
the frozen V3 version. The byte-level tests need no Docker access.

```powershell
$stamp = [guid]::NewGuid().ToString("N")
.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider --basetemp results/capability-training/qa-$stamp tests/capability_training/test_challenge.py
.venv/Scripts/python.exe -B -c "from experiments.capability_training.verification.challenge import assess; print(assess()['ok'])"
```

For a fresh copy without an existing challenge receipt, the following command adds
one real Docker deadline test. The CLI in `challenge.py` refuses to overwrite results.
The Docker invocation uses the existing pinned local image with pulls disabled.

```powershell
.venv/Scripts/python.exe -B -m experiments.capability_training.verification.challenge
```

## What is measured

```text
audit.frozen() -> private expected arrays -> labeled wire probes
                                       -> execution.judge and 13 comparison variants
                                       -> discrepancies by rule and first witness digest
synthetic CPU loop -> execution.docker -> deadline receipt
```

`audit.py` checks executable reference, alternative and starter programs separately.
The challenge isolates output acceptance from that check by constructing candidate
bytes with known valid or invalid behavior. For example, replacing the last item
in a complete expected array with null defeats an ignore-final comparator. Another
probe changes a single primitive while preserving its JSON type. Controls include
equivalent formatting, reversed answers, additions, missing rows, malformed bytes,
nonfinite numbers, type confusion and duplicate keys. Each of the 1,329 answer
positions was individually replaced and individually removed. The judge sees
candidate bytes directly. The probes use no model responses or cached grades.

## Measured results

The production judge classified all **180 valid and 3,715 invalid** inventory
outputs correctly. A separate nested-object supplement added 3 valid and 14 invalid
outputs, all correctly classified. The figures below are counts of errors made by
deliberately faulty comparators. Affected tasks count distinct V3 task IDs with
at least one error.

| Changed rule | V3 false accepts | V3 false rejects | Affected tasks | Supplemental errors |
| --- | ---: | ---: | ---: | ---: |
| Any answer suffices | 1514 | 0 | 90 | 0 |
| Check first only | 1365 | 0 | 90 | 0 |
| Ignore final | 90 | 0 | 90 | 2 |
| Majority suffices | 1486 | 0 | 90 | 0 |
| Compare only zipped pairs | 185 | 0 | 90 | 2 |
| Length only | 1576 | 0 | 90 | 2 |
| Shape and types only | 108 | 0 | 90 | 0 |
| Native Python equality | 67 | 0 | 67 | 1 |
| Ignore order | 90 | 0 | 90 | 0 |
| Parse JSON prefix | 90 | 0 | 90 | 1 |
| Drop invalid UTF-8 | 90 | 0 | 90 | 1 |
| Keep last duplicate key | 0 | 0 | 0 | 2 |
| Exact byte equality | 0 | 90 | 90 | 2 |

The V3 answer corpus has no dictionary outputs. Duplicate-key acceptance required
supplementary dictionary examples. Equivalent valid encodings exposed the brittle
byte comparator. Some probes target grammar outside typical worker output.

One synthetic `while True: pass` replacement ran exclusively inside Docker. With
the existing two-second CPU soft limit, three-second hard limit and four-second
child wall timeout, Docker reported exit **21**, reason **deadline**, reward **0**,
after 2.734 s including container overhead. The supervisor maps CPU and wall deadlines
to the same code. The receipt alone cannot distinguish the signal. Tests also reject
an infrastructure failure, a candidate exception and a missing reward as evidence
of this deadline.

See `results/capability-training/generation/challenge.json` for the manifest,
implementation, source and image identities, witnesses and Docker receipt. To
reconstruct a witness, select its task ID from `audit.frozen()`, select its probe
name from `challenge.probes(task["expected"])` and hash the body bytes with SHA-256.
The separate object examples are in `_supplement()`.

## Cost and scope

For a task with n answers totaling B encoded bytes, individual replacement and
deletion produce O(n) full documents. Most comparators scan O(B) bytes per document.
The unordered variant also sorts n row strings, up to O(n log n) comparisons each
costing up to the longest row length. Probes stream one at a time with O(B) working
space beyond the task collection. Receipts track affected IDs per variant and any
production errors. On larger batches, repeated serialization and parsing dominate.
One Docker invocation is a latency observation only.

This finite suite measures specific parsing and comparison rules. It cannot establish
complete verifier soundness, label correctness on unknown workloads, isolation against
hostile programs, or model ability. Mutants are local comparison variants sharing
selected production helpers. The frozen judge itself stays unchanged.
