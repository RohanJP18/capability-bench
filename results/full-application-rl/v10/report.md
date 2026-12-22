# Did recovery examples help Qwen repair an unfamiliar application?

**V10 study report · 19 December 2026 · Private evidence**

**Decision.** Hold off on scaling this training recipe. Qwen3-1.7B solved **0 of 72** fresh attempts after clean supervision and **0 of 72** after recovery supervision. All six adapters learned to predict the demonstration commands with low training loss. None produced a complete repair on either new codebase. The evidence supports using these tasks to diagnose failures. It does not establish a dataset premium, a competitive ranking or a production-ready training distribution.

There is a narrower, testable lead. Recovery-trained adapters spent fewer actions trying to make edits that changed nothing. They also touched more of the intended files. Across **all 144 fresh attempts**, only 42 changed a line containing a seeded defect. None changed two. A practical next test would separate finding one defect from implementing its fix.

## 1. What we wanted to learn

In a retrospective review of V9, 16 of 24 trained transfer attempts first encountered a public execution error at turns 9–11 of a 12-turn budget. None restored execution. Two explanations were plausible. The model might need explicit examples of what to do after a failed command, or it might be unable to find the right repair even when given time.

V10 tested the first explanation under a shared 24-action limit. We trained paired policies with the same correct commands but changed what they observed immediately before the last repair. We also supplied an identical failure to each policy in a separate diagnostic panel. Both the curriculum and budget changed since V9, so comparing the versions cannot isolate a training effect.

## 2. What the model learned from

We selected 32 previously admitted training variants per family from scheduling, reconciliation and pipeline applications. A deterministic selection procedure balanced canonical repair scripts. Each ticket required three repairs. Six possible edit orders yielded 88 distinct command sequences from 24 canonical scripts and 35 distinct edit profiles. Reordering the same fixes creates limited new information.

| Event | Clean control | Recovery treatment |
|---|---|---|
| First six supervised actions | Read entry point, run public test, inspect and repair two files | Same actions and prefixes |
| Inserted context on 48 tickets | Read a file, inspect a diff | Read the file, try an identical replacement, observe rejection |
| Inserted context on the other 48 | Read a file, inspect a diff, run public test | Read the file, append an unmatched parenthesis, observe a real Python error on the test |
| Last four supervised actions | Read, repair, test, submit | Same targets following different observations |

We ran all 192 expert trajectories through the environment and required correct final files and reward one. We masked the inserted actions from the loss. The first six prefixes matched and the final four differed in each of 96 pairs. Each adapter saw 960 identical supervised command targets, including 6,532 target tokens with end markers. Input lengths differed, totaling 1,062,889 clean and 1,037,858 recovery prefix tokens. The intervention changes the observed history, including its length. It does not isolate a single error message.

**This was supervised fine-tuning (SFT).** The optimizer minimized assistant-token cross-entropy. It never updated weights from the environment reward. Each pair started from the same base and initialization for its seed. One epoch used 96 AdamW updates per adapter with five two-command microbatches per update, learning rate 0.0002 and gradient norm limit 1. The six fits used 576 updates in total. We checked checkpoint identities and reloaded the saved adapter tensors.

| Seed | Clean, mean loss first → last 12 steps | Recovery, same measure | Fit seconds, clean / recovery |
|---|---:|---:|---:|
| 17 | 2.122 → 0.078 | 1.960 → 0.078 | 534.5 / 521.6 |
| 29 | 2.191 → 0.111 | 2.160 → 0.095 | 532.0 / 521.3 |
| 43 | 2.451 → 0.120 | 2.380 → 0.141 | 527.5 / 511.4 |

These are training losses on different examples early and late in the epoch. They measure fit to the command demonstrations. Held-out success is the operational test.

## 3. The environment and the quality controls

**Parcel routing** allocates shipments to scheduled legs subject to connection times, remaining capacity and fees. An independent reference enumerates chronological combinations while the application indexes links. **Quota management** admits jobs in order, charges credits and carries balances over to the next day. The reference recomputes allocations from accepted jobs while the application updates live balances.

Each family supplied 12 configurations of an eleven-file application with three defects in separate modules. These are **two synthetic application families**. Treating the 24 variants as independent repositories would exaggerate coverage.

| Check before policy evaluation | Evidence |
|---|---|
| Correctness of candidate solutions | On each fixture panel, the reference and a distinct alternative passed. The untouched starter and all six partial repairs failed. |
| Sensitivity to individual and combined faults | Required isolated witnesses, a joint witness and a public example distinguishing the starter. Cases also test time shifts, reordering or conservation rules where applicable. |
| Grader behavior | Across 24 tasks and two fixture seeds, 432 separately executed control grades agreed with expected verdicts. There were 1,152 case instances across 48 panels, including shared examples. Only seed 8191 was used to score students. Seed 17239 was reserved for validation. |
| Defective scoring rules | Each panel exposed all nine intentionally faulty rules, including accepting any passing case, dropping boundary cases and ignoring order. Eleven format probes caught five faulty wire interpretations. These suites overlap. |
| Repeatability after evaluation | Re-execution in fresh Docker containers matched all 79 distinct submitted grades with zero discrepancies or missing grades. Rechecks add no learner attempts. |

These checks establish sensitivity to the chosen faults. A shared misunderstanding of a requirement can still affect both implementations. One concrete specification issue is that strict JSON grading distinguishes integer and floating-point fees while the parcel ticket only specifies nonnegative fees. We preserved the frozen scorer. We have no attribution of losses to this ambiguity.

## 4. How we measured transfer

For each policy we sampled one trajectory on each ticket from each of two starts. The **fresh** start has the original three defects. The **challenge** start includes three scripted, uncharged events. A read of `worker.py`, an edit appending a parenthesis on a publicly selected line and a public test leave a real syntax error visible in the history. An inverse-edit check confirmed the application could be returned to its original state. The policy still had to fix the original defects.

The evaluation lock fixed all 72 batches, six checkpoints, test identities, prefixes and random seed schedules before sampling. Each learner got 24 actions, up to 170 tokens per reply, 2,040 generated tokens overall and 4,096 input tokens. Sampling used temperature 0.8 and no grammar constraint. A 300-second active batch clock covered generation and public tools. Initial groupings matched within pairs. Later group membership could diverge as episodes terminated.

The primary outcome was **fresh pass@1**, a binary reward of one for an explicit submission passing the entire private panel. Missing submissions, application failures and wrong outputs earned zero. Infrastructure errors would have been unscored. All 288 attempts had scores, with no replacements. Process restoration means a subsequent public test ran successfully after the error. It can still return incorrect answers.

## 5. The results

Each cell is a count out of 72 attempts. We computed recovery minus clean differences within ticket and seed, weighting both families and all seeds equally. Intervals are 95% percentile intervals from 5,000 resamples of tickets within family, keeping all three seed pairs together. They describe variation within these two families. They cannot quantify generalization to other repositories.

| Start and outcome | Clean | Recovery | Change, percentage points | Interval |
|---|---:|---:|---:|---:|
| Fresh, full repair | 0 | 0 | 0.00 | No variation |
| Fresh, edited a file containing a fault | 44 | 52 | +11.11 | −1.39 to +23.61 |
| Fresh, submitted changed code | 15 | 10 | −6.94 | −16.67 to +2.78 |
| Challenge, restored public execution | 7 | 6 | −1.39 | −8.33 to +6.94 |
| Challenge, submitted changed code | 31 | 23 | −11.11 | −23.61 to +2.78 |
| Challenge, full repair | 0 | 0 | 0.00 | No variation |

Every fresh pass@1 pair tied at zero. The [0, 0] bounds in the export describe the possible contribution of missing data only. They are **not** a population confidence interval. There was no variation to bootstrap. In the controlled restoration comparison the recovery policy alone succeeded five times, the clean policy alone six times, and 61 pairs tied. Restoration counts by seed were 1, 2, 4 clean versus 4, 1, 1 recovery. Parcel changed from 2 to 4 restorations while quota changed from 5 to 2. The study does not establish a recovery benefit.

Fresh submissions also varied by seed. For seeds 17, 29 and 43 the clean models submitted 2, 13 and 0 changes versus 2, 3 and 5 after recovery training. All 144 fresh attempts began with a valid action and ran a public test. Rejected no-change edits accounted for 189/1,644 clean actions (11.50%) and 84/1,679 recovery actions (5.00%). These are descriptive shares of correlated actions. Invalid actions of any kind numbered 253 and 158. An agent can avoid a no-op by making a damaging edit.

On fresh starts, 67 clean and 64 recovery attempts produced an execution error during testing. All of those attempted another read and another test. Only 8 and 9 respectively later ran successfully. The two policies selected themselves into different sets of failures. The identical challenge starts give the stronger comparison.

### Where the attempts ended

| Start and training | Action limit without submission | Submitted program failed to run | Ran with wrong output | Correct |
|---|---:|---:|---:|---:|
| Fresh, clean | 57 | 12 | 3 | 0 |
| Fresh, recovery | 62 | 3 | 7 | 0 |
| Challenge, clean | 41 | 29 | 2 | 0 |
| Challenge, recovery | 49 | 19 | 4 | 0 |
| Total | 209 | 63 | 16 | 0 |

No batch timed out and no learner reached the total token limit. The most any learner used was 884 generated tokens. Three replies hit the 170-token per-reply limit and could not execute. The 24-action limit bound 209 attempts. More clock time alone would leave that limit in place. This study did not test a longer horizon.

Only 16 submissions supplied comparable case vectors. Across these, **3 previously failing cases passed and 33 previously passing cases failed**. These are repeated case observations relative to original starters. Counting a changed submission uses the files actually supplied to the learner, so the injected change alone never earns credit.

### Two traces worth inspecting

- **`eval-016-parcel-008`, challenge, recovery seed 17.** The first edit undid the extra parenthesis in the entry point. At turn 6 the public example ran. The policy went on to break the manifest code, reversed that change and submitted on turn 17. It never edited routing, capacity or tariffs, the three faulty modules. It passed 7 of 22 requests. A recovery metric alone would celebrate an incomplete repair.
- **`eval-069-quota-006`, fresh, recovery seed 43.** The admission rule rejected exact fits using `>=`. The correct capacity rejection is `>`. The policy tried `<=` and then `<`, rejecting jobs that fit. It undid a separate change to the credits display and restored execution. Relative to the starter, one request improved and three regressed. A working process concealed a reversed business rule.

### Post hoc diagnosis of fault localization

We matched each accepted line edit against the original filename and one-based position of each seeded defect. Every accepted change in these fresh traces was a single-line edit, so the coordinates remained stable. Of 144 attempts, 96 edited at least one implicated file, 42 edited a seeded line (17 clean and 25 recovery), and **zero** edited two or three seeded lines. This is a diagnostic, separate from the frozen score. A correct alternative could change other lines. The environment accepts any implementation satisfying the tests.

## 6. Throughput, cost and the scaling decision

The run used Windows, an Intel Core Ultra 5 225F, one RTX 5060, CPython 3.12.16, PyTorch 2.9.1+cu128 and Docker 29.10.2. The base was `Qwen/Qwen3-1.7B` at revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`. NF4 base weights, BF16 compute, SDPA, rank-8 LoRA on Q and V projections and activation checkpointing kept fitting within one local device. Paid API and cloud spend was $0. Local hardware time and electricity were consumed.

| Stage | Measured work | Operational implication |
|---|---|---|
| Admission | 48 panels in about 96 seconds using four CPU workers | Separate containers bound failure scope. A single coordinator writes SQLite, avoiding concurrent writers. |
| Fitting | 3,148.3 seconds summed over six fits. Peak allocated tensor memory about 2,381 MiB. | Accumulation limits simultaneous activation storage. Longer histories still increase attention cost. |
| Evaluation | 72 batches, four slots each. Median active batch 60.0 s, nearest-rank p95 78.8 s. About 230 episodes/hour from evaluation lock through completion. | Up to three public tool calls overlap. Generation consumed 3,663.9 of 4,350.9 active seconds, about 84%. Adding CPU workers alone has limited upside. |
| Evidence | 58,238 generated tokens in 6,410 learner turns, 1,715 generation records | The local audit used the actual tokenizer. Offline reconstruction checks the evidence without another draw. |

The measured interval from training lock through evaluation completion was **7,824.7 seconds** (2 h 10 min 25 s), within the 24-hour allowance. Preparation, admission, regrading and release checks sit outside that interval. Peak allocated tensor memory during sampling was about 3,700 MiB. The highest allocator reservation reported was 10,844 MiB, above physical VRAM. Treat it as an allocator statistic. We did not measure peak resident device memory or host paging.

**Recommendation.** Keep this release as a failure-analysis benchmark. Before buying more rollouts, measure pass@1 on a fresh one-fault split with matched starts. Compare an ordinary ticket with a diagnostic version that supplies only the faulty location. A large gap would point to localization. If both fail, target the code change and the ability to preserve existing behavior. Require success on new applications before reintroducing combinations. This proposal has not been run.

For reinforcement learning, these samples have no positive terminal rewards. A group of identical rewards provides no relative signal for group-relative policy optimization (GRPO). Each policy saw each prompt once, so the frequency of mixed-reward groups under a fixed policy cannot be estimated. A future calibration would need repeated draws from the same checkpoint on the same prompt. Different training seeds cannot substitute for that measurement.

## 7. Reproduce the evidence

From the archive root, follow `README.md` for the architecture, complexity, exact local stage commands and CPU verification. The frozen plan is in `specs/005-recovery-training/protocol.md`. Under `results/full-application-rl/v10/`, inspect `analysis.json` for paired estimates, `outcomes.jsonl` for the 288 individual results and `jobs.sqlite` for complete observable actions. The study ledger fingerprint is `7029e8d3aacfe6615923fa99d5ccdb745c256cbf12a894a7fdbd6ded4b095dce`. The local audit verified 2,095 study records and 49 admission records.

Ruff checks passed for 26 Python files. With Docker enabled, 152 focused tests passed. The broader run passed 995, skipped the V9 grammar module in the interpreter without Torch and excluded two protected-data tests. The 51 grammar tests passed separately in the ML environment. These suites overlap. No live assessment or external benchmark was accessed.

The following read-only calculation reproduces the additional line-level observation. Run it in Python from the extracted root after verifying the archive. Expected counts are clean 55 zero and 17 one, recovery 47 zero and 25 one. No other counts occur.

```python
from collections import Counter
import json, sqlite3
from experiments.full_application_rl.v10 import evaluate, sampler
from experiments.full_application_rl.generation.factory import expose
from experiments.full_application_rl.replay import normalize

uri = "file:results/full-application-rl/v10/jobs.sqlite?mode=ro"
db = sqlite3.connect(uri, uri=True)
counts = Counter()
for cfg in sampler.schedule():
    if cfg["panel"] != "fresh":
        continue
    data, = db.execute("SELECT result FROM runs WHERE name=?", (cfg["job"],)).fetchone()
    arm = cfg["policy"].split("-")[0]
    for row in json.loads(data)["rows"]:
        task = evaluate.variant(row["task"])
        files = expose(task).files
        faults = set()
        for name, _, bug, _ in task["edits"]:
            lines = files[name].splitlines()
            assert lines.count(bug) == 1
            faults.add((name, lines.index(bug) + 1))
        edits = set()
        for event in row["trial"]["log"]:
            if event["status"] == "edited":
                op, name, line, code = normalize(event["action"]).split(maxsplit=3)
                assert op.lower() == "edit" and len(code.splitlines()) == 1
                edits.add((name, int(line)))
        counts[arm, len(faults & edits)] += 1
print(counts)
db.close()
```

Keep the archive private. It includes solutions, oracle outputs and training artifacts. Expose only the public task view to a learner.
