# Can a small coding policy learn from these repairs?

**V11 decision · December 20, 2026**  
Keep the local environment for research. Hold reinforcement learning and deployment. The policy produced some correct open-ended repairs, but the same task accounted for five of six successes in the follow-up. Only one mechanism met the repeated mixed-reward rule. Two were required. No Qwen parameters changed during V11.

## 1. Was the old evaluation hiding correct work?

I reconstructed **529 attempts and 9,853 actions** from the V9 and V10 ledgers. I graded final and selected intermediate workspaces privately, including work left behind when an agent failed to submit. All 132 submitted decisions reconciled. **Zero of 397 unsubmitted final workspaces passed.** Changing the submission rule alone would have recovered zero successful repairs on the original panels.

| Source | Attempts | Program exited unsuccessfully | Ran with wrong output | Fully correct |
|---|---:|---:|---:|---:|
| V9 development | 128 | 98 | 30 | 0 |
| V9 transfer, eight tickets across four policies | 32 | 25 | 7 | 0 |
| V9 clock comparison | 9 | 9 | 0 | 0 |
| V9 training draws | 72 | 16 | 55 | 1 |
| V10 fresh | 144 | 130 | 14 | 0 |
| V10 challenge | 144 | 136 | 8 | 0 |

The unit here is an attempt. The distinct-state audit ran 1,975 Docker grades including controls. One training repair and a reference control passed. This audit preserves the original evaluation rules and shares their oracle. Each V9 transfer policy scored 0/8. A descriptive 95% Wilson interval for eight independent trials would be 0–32.4%. Shared designs and selected tasks further limit interpretation. The four policies saw the same eight tickets.

Twenty V9 training draws were affected by the clock, all in seed 43. Counting the original zeroes gives 1/72. Allowing every censored attempt to have eventually succeeded gives an optimistic ceiling of 21/72. Thirteen of eighteen groups were complete. Only one complete group was mixed. None qualified for the original update rule.

**Example.** On pipeline-112 the agent reached 18/29 correct cases at turn six. Its next edit reduced that to 13/29. The public test still matched. The final submission failed. The [case histories and scheduling interventions](../../../specs/006-critique-remediation/history.md) show why a public pass can be misleading.

## 2. Was the verifier trustworthy?

The first control suite accepted 216 valid programs and rejected 360 invalid ones across two panels. A new parser defect triggered by six input events still passed both panels on **14 of 36 programs**, including eight development tasks. The original grade is blocked for training. Its recorded outcomes remain intact.

I extended the verifier with 2,181 requests over small event alphabets and 130 generated histories spanning lengths zero through 64. A development program now faces 2,346 requests in one run. Some requests overlap. The revised grade accepted **108/108** valid controls and rejected **216/216** invalid ones, including all 36 instances of the missed defect. All 72 earlier positives passed regrading. Of these, 70 involved selecting a supplied answer. These checks address the observed bug. New defects could still escape, and independent specification review remains open.

## 3. Could anyone solve the new tasks?

The study used 24 small stateful Python applications, two implementations of each of 12 requirements. Six different structures and six programs in another family were reserved from model sampling. There is no V11 transfer score. Two fresh-context coding reviewers each received twelve open prompts. All 24 first replies passed the two original seed panels and the expanded grader. This is evidence of solvability from the public prompt. The reviewers shared context within batches, with no matched compute, pinned comparison model or enforced blind environment.

For one ticket, the wallet retains up to ten units. If the balance becomes 13, overflow is three. The faulty line added all 13. In the first screen the frozen adapter replaced `surplus += stored` with `surplus += stored - 10`. That repair passed the expanded checks. Its repeatability made this example the exception.

## 4. Could Qwen solve them often enough for RL?

The first screen collected all **648** planned replies. Each window gave the base policy four draws per task. The existing V10 clean-17 adapter had one draw per task and condition. Inputs included all numbered source files. The open condition gave no location hint. All stochastic Qwen inference ran locally.

| Task | Qwen3-1.7B window 1 | Window 2 | Clean-17 | What the result measures |
|---|---:|---:|---:|---|
| Open repair | 0/96 | 0/96 | 1/24 | Locate the fault and write a replacement |
| Location provided | 0/96 | 0/96 | 1/24 | Write the replacement at a named line |
| Four alternatives | 30/96 | 34/96 | 6/24 | Recognize a supplied answer, 25% expected by chance |

On open tasks, the base returned 188 well-formed submissions in 192 draws and targeted the fault 27 times. Giving the location increased correct targeting to 160/192, with zero complete passes. For the paired first open draws the observed clean-17 difference was +4.17 percentage points. A domain-stratified bootstrap over tickets with 5,000 resamples gave a descriptive 95% interval of 0 to +12.5 points. Shared rules, small samples and selection preclude a claim that SFT improved transfer.

### The repeated test

After seeing the first result, I locked a follow-up on the same 24 tickets, with the expanded grade and clean-17 only. I sampled four fresh replies per ticket in each of two windows, 192 total. All groups completed. A mixed group has at least one success and one failure. Its reward variance supplies a relative learning signal. For promotion, the same task must be mixed in both windows, all positives must survive regrading, and at least two distinct repair mechanisms must qualify.

| Ticket | Window 301 | Window 302 | Outcome |
|---|---:|---:|---|
| unit-014, overflow | 3/4 | 2/4 | Confirmed |
| unit-000, maximum altitude | 0/4 | 1/4 | Mixed once |
| Other 22 tasks combined | 0/88 | 0/88 | No successes |
| **All** | **3/96** | **3/96** | **One confirmed mechanism** |

Six successes in 192 samples is **3.125%** on this exploratory roster. Repeated samples of one prompt are correlated evidence about a task. The result does not estimate the share of novel applications a trained model could fix. Training on this distribution would concentrate the observed positive signal in the overflow task.

## 5. What did supervised learning help with?

I supplied an expert history that read the entry file, ran the public test and read the affected module. I measured negative log likelihood of the first canonical edit including EOS at temperature 1. Lower means the policy assigns higher probability to those tokens. A teacher provides the previous correct tokens throughout scoring.

| Set | Tickets | Normalized replacement groups | Edit tokens | Base loss | Clean-17 loss |
|---|---:|---:|---:|---:|---:|
| V10 seen expert histories | 96 | 19 | 1,450 | 3.269 | 0.010 |
| V11 development histories | 24 | 23 | 329 | 5.024 | 1.011 |

Loss is in nats per target token. The development result remained lower when weighting every ticket equally (5.483 to 1.063) or every normalized replacement group equally (5.513 to 1.076). Mean prefix lengths were 912.4 and 473.7 tokens, mean commands 15.1 and 13.7 tokens respectively. The first two seen examples had zero measured log-probability change after adapter reload. Code lengths, tasks and interfaces differ. These results support better prediction of canonical edit commands when the correct file is provided. They leave fault discovery, alternative solutions and unconstrained completion unresolved.

## 6. Was the tool interface getting in the way?

Across 60 multi-turn episodes, I crossed 6 or 12 commands with 160 or 480 total generated tokens on six shared tickets and added a legacy tool comparison for each policy. The model made 410 invalid actions in 497 turns. No prompt was clipped or dropped. Forty-two episodes ended on turns and 18 on tokens. Three reached both caps. None timed out or submitted. All final states failed, with six program exits and 54 wrong answers.

Clean-17 copied a nonexistent filename from the example shown in the patch command. I changed just that filename from `a.py` to the real entry file `worker.py` and repeated the six matched 12-turn, 480-token episodes. The new public interface includes this correction.

| Observation | Original example | Corrected example |
|---|---:|---:|
| Reads of nonexistent example | 54 | 0 |
| Valid first commands | 0/6 | 5/6 |
| Valid commands | 0/72 | 32/63 |
| Explicit submissions | 0/6 | 1/6 |
| Correct final workspaces | 0/6 | 0/6 |

This is a small, targeted follow-up. Better tool use did not produce a correct multi-turn repair.

## 7. What can the system support?

- **Trainer.** A real CPU gradient step on a two-parameter synthetic policy moved the rewarded action probability from 0.500 to 0.651. Frozen parameters stayed fixed. Negative and ineligible controls skipped updates. V9 made zero reinforcement updates. V10 was supervised. V11 has no new trained model.
- **Sampling.** Width and restart probes matched all token sequences in 18 comparisons per policy. Maximum absolute log-probability differences were 0.113 and 0.210. Preserve the actual sampled probabilities. Same tokens alone do not prove identical distributions.
- **Local throughput.** The 648-reply screen took 419.53 seconds from first start through last finish, including overlapping grading. Generation accounted for 336.09 seconds and 5,406 tokens. The 192-draw follow-up spanned 128.63 seconds between recorded job boundaries. The 60 interactive episodes used 584.39 active seconds, including 571.38 generating and 9.55 running tools. Queue tests reached 191.75, 314.81 and 358.68 synthetic jobs/s on one, two and four workers. These rates measure different workloads. They cannot predict distributed training costs.
- **Release.** The trusted local smoke run produced identical successful results twice, each over 2,346 requests. Security assurance, independent comparison, representative heterogeneous repositories and distributed recovery remain open. No paid inference, new package installation or external publication was needed.

## Decision for the next experiment

A worthwhile next experiment would hold a frozen stronger policy and the current policy to the same tools, budgets and development prompts. Compare free-form repair, a location hint and public evidence of the failing behavior. Add independently authored repair mechanisms where both succeed and fail across fresh windows. Reject any pool whose signal still comes from one mechanism. Only after that gate passes should new on-policy sampling and a matched RL versus SFT comparison use a separate untouched evaluation roster.

**Evidence** · [43 findings](../../../specs/006-critique-remediation/findings.md) · [architecture and commands](../../../specs/006-critique-remediation/README.md) · [original sampling analysis](screen/analysis.json) · [follow-up](replication/report.json) · [teacher-forcing results](loss/report.json) · [interactive episodes](budgets/analysis.json) · [filename comparison](legend/report.json)
