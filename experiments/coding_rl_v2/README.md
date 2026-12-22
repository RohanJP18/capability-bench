# Specific Labs · Two executable coding environments

**Decision on 19 December 2026** — Both candidates passed the local Harbor controls. Model calibration, remote isolation validation and assessment qualification remain open. This is an offline research release. No policy updates, paid calls, assessment access or submissions occurred in this V2 study.

## Why build a second version?

In V1 an agent could choose any subset of four edits. That made all 16 possible submissions enumerable. Only 8 of the 59 complete groups of GPT-4.1 mini attempts contained both rewards. Those figures describe a particular agent, interface and sample. A terminal coding agent can inspect files, form hypotheses, run commands and implement changes the author never enumerated. V2 tests that broader behavior. Its difficulty must be measured again.

| Candidate | Incident | What must survive a repair |
|---|---|---|
| [Systems](../tasks/task-1/instruction.md) | Maintenance leaves a gateway reservation ledger inconsistent. One false rejection can block a valid deployment. | Apply transactions atomically, expire drains on time, preserve spare capacity for a single zone failure and accept every valid overload certificate. |
| [Data](../tasks/task-2/instruction.md) | A regional correction leaves stale invoice totals. | Respect revisions as of receipt time, transfer a booking between pools, price contiguous peaks and answer historical quotes efficiently. |

The release contains two [Harbor tasks](../tasks/) and one evaluator workspace. The solution, private validator and evidence are confidential to the evaluator. Give the policy the ticket and the image built from `environment/` only. The [24-slide walkthrough](presentation/Specific-Labs-Coding-RL-V2.pdf) includes architecture, incident timelines and measured operating costs in time. See [the gate review](rubric.md), [failed candidates](rejections.md), [decision record](process.md), [verification notes](verification.md) and [cost ledger](cost.json).

## The episode contract

A task is a partially observable, finite-horizon process. At reset a fresh application and ticket define the initial observation. The state includes the full filesystem and running processes. The model observes the ticket, visible files and selected terminal results. Each action is a terminal tool call such as opening a module, editing it or running a local test. The action space allows new implementations. Tool output, exit status and file changes inform subsequent actions. The model cannot see private grading requests as it edits.

Harbor ends the agent turn when the agent finishes or reaches its time budget. Time budgets are 1,200 seconds for systems and 1,500 seconds for billing. After a successful handoff, a fresh verifier receives `/app`. Two batch processes run under UID and GID 65534 with a 45-second worker deadline per batch. The verifier itself has a 180-second budget. Test each batch in order and stop at the first confirmed violation. Every answer must pass to earn **terminal reward 1**. A semantic error, malformed response, known application failure or worker deadline earns **0**. No intermediate reward is used. A failed environment, missing reward, solver truncation or ambiguous termination leaves the episode **unscored**. Retain it in the denominator of attempted runs and report it separately.

~~~text
Private generation on CPU                             Private evaluation
48 design cells -> seeded candidate -> defect matrix -> SQLite audit record
                        |                                    |
                        v                                    v
              public ticket + starter             deduplicate and select
                        |                                    |
          +------- agent container -------+          reserve cases
          | inspect -> edit -> test -> ...|                 |
          +---------------+---------------+                 |
                     only /app                              |
                          v                                 v
          +------- separate verifier -------------------------+
          | run as unprivileged worker -> parse -> assertions |
          +------------------------+--------------------------+
                                   v
                   terminal reward or unscored trial
                                   |
                          versioned job evidence
~~~

Docker Desktop executed local controls with a staged network-disabled Compose overlay. A separate Linux container received the app, the private assertions and the reward path. The candidate worker lacked the verifier's privileges. No Docker socket or project directory was deliberately mounted into the worker. The base Dockerfile uses a pinned Python image. **The release Dockerfile alone does not disable networking.** The overlay and launcher implement that local policy. The ordinary agent container uses its default user. Grading permissions, process limits and network restrictions are defense in depth. Hostile submissions, artifact transfer, remote filesystem limits and cloud egress require separate security review before public multi-tenant operation.

## Reproduce offline

Use Python 3.12 from the unpacked `workspace` or checkout root. The generator and its evidence checks use the standard library. Use an empty output directory and a short Windows path. Run in PowerShell with the Python interpreter active. In the checkout replace `python` with `.venv\Scripts\python.exe` if needed. Leave assertions enabled.

~~~powershell
$r = "replay"
python -B -m experiments.coding_rl_v2.cli generate --root $r --count 10000 --workers 8
python -B -m experiments.coding_rl_v2.cli freeze --root $r
python -B -m experiments.coding_rl_v2.cli validate --root $r
python -B -m experiments.coding_rl_v2.cli review --root $r
python -B -m experiments.coding_rl_v2.cli challenge --root $r
python -B -m experiments.coding_rl_v2.cli bench --root $r
python -B -m experiments.coding_rl_v2.cli memory --root $r
python -B -m experiments.coding_rl_v2.cli sample --root $r --count 10 --out dev-drafts
python -B -m pytest -q -p no:cacheprovider tests/coding_rl_v2
~~~

Test tooling used pytest 8.4.2 and Ruff 0.17.7. The command `generate` resumes a partially written SQLite ledger when the run contract matches. A second completed call reports zero new audits. The task directories use exclusive creation to prevent silent replacement. Compare `build.json` manifest and `frozen.json` tree identifiers, ignoring timings. The `sample` command emits balanced, unique development drafts without either finalist. Their small-case checks do not replace the full release review.

### Run the real local controls

Use a separate environment under `harbor-tools`. The supplied launcher expects Windows Docker Desktop installed for the current user, a running Linux engine, a pre-cached pinned image, Compose and Harbor 0.28.0. In the checkout the launcher lives under `results/coding-rl-v2/harbor-tools`. From the unpacked workspace run the following after the offline replay. Initial tool installation requires normal package access. The controls themselves need no provider credentials.

~~~powershell
$h = "harbor-tools"
uv venv --python 3.12 "$h/.venv"
uv pip install --python "$h/.venv/Scripts/python.exe" -r "$h/requirements-windows.txt"
foreach ($t in "task-1","task-2") {
  & "$h/.venv/Scripts/python.exe" -I "$h/run_checks.py" --task "$r/release/tasks/$t" --alternate "$r/controls/$t/solution"
  if ($LASTEXITCODE -ne 0) { throw "Control failed for $t" }
}
~~~

The script stages a copy for each role and records full job files locally. The package includes the command, times, source and staged hashes, sanitized receipt data and verifier stdout. It excludes user profiles, raw machine paths and credential sources. Use the original job directories for operational debugging.

## Where to inspect the evidence

- [Build](evidence/build.json), [paired worker benchmark](evidence/bench.json) and [Python allocation peaks](evidence/memory.json) measure different stages. The authoritative local database is `jobs.sqlite`. The portable [archive](evidence/archive.jsonl) contains the 10,000 raw audit records. One JSON line per proposal preserves even excluded attempts.
- [Frozen pair](evidence/frozen.json) includes failing case lists per residual defect mask. [QC](evidence/qc.json) includes the actual failing input, expected answer, starter output, alternate output, cross-module call edges and named grader mutations. [Additional checks](evidence/challenge.json) cover freshly generated inputs.
- [Gateway receipts](evidence/harbor/task-1/receipts.json) and [invoice receipts](evidence/harbor/task-2/receipts.json) show the local outcome of each control. Failure indices in the audit are zero-based. Human-readable worker errors number requests starting at one.
- Technical notes for the [gateway](experiments/coding_rl_v2/systems/README.md) and [billing](experiments/coding_rl_v2/data/README.md) explain the algorithms, bounds and examples. [Research sources](specs/001-coding-rl-v2/research.md) identify which design choices were informed by earlier work.
