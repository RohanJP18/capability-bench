# V11 trainer checks

**Result.** The CPU positive control passed. The frozen V9 study made zero reinforcement updates and V10 used supervised learning only. These checks establish that the specified gradient moves a toy policy in the intended direction. They provide no evidence of improved repair performance, reasoning or off-policy stability.

## Evidence by finding

| Finding | Disposition | Evidence and boundary |
|---|---|---|
| F21 | Measured, scientific limitation remains | Frozen labels and recorded optimizer steps agree. The V9 supervision contains 19 distinct replacement strings for 288 edits. Both V10 arms contain 20 each. The small set can support memorization. |
| F26 | Confirmed | V9 produced one mixed group across 18 groups. No seed qualified. There is no RL checkpoint to compare. V10 deliberately had no RL arm. |
| F27 | Specified and tested | The V9 step uses a single on-policy derivative. The separate V11 CPU reference implements a clipped ratio using stored behavior distributions and an optional exact conditional KL penalty. |
| F28 | Tested on CPU | Frozen grammar masks and V11 selected-token log probabilities agree with independent checks. Equality under Qwen quantization, dropout, padding and inference caches during an actual update remains unmeasured. |
| F29 | Specified and tested | The token average, equal trajectory weights, forced tokens, invalid commands, EOS and caps are explicit. A terminal advantage gives coarse credit to every sampled decision. This leaves causal attribution unresolved. |
| F30 | Positive and negative controls passed | A real SGD update on two synthetic parameters increased reward probability. The V9 AdamW step also passed with synthetic likelihoods. No language model was trained or queried for these checks. |
| F38 | Isolated CPU measurements only | Full score masks matched on 240 prefixes and slots. Timing below covers the existing V9 processor. No GPU or end-to-end speed claim follows. |

### What the frozen studies optimized

Source paths below are relative to `experiments/full_application_rl/` except where stated. `v11/control.py` opens the two ledgers through `v11/history.archive` with read-only immutable SQLite access. It checks training lock digests, file hashes, sealed inputs, label exports, token round trips, per-trajectory recorded token totals, finite training statistics and the V9 decisions. The SQLite training rows remain authoritative. These diagnostic JSON files summarize deterministic checks.

`dataset.py:30–60` and `v10/curriculum.py:111–150` construct assistant labels with EOS. In `experiments/capability_training/training/compute.py:123–155` the last prefix position predicts the first target and subsequent assistant positions predict the remaining targets. Prefix and padding tokens receive no direct cross-entropy target. The CPU test calls that same function with a deterministic tiny head and CPU tensor placement. It checks left padding, attention, position indices, next-token alignment, the last label and gradients.

`v9/train.py:89–109` accumulates ten individual command losses and `v10/fit.py:179–195` accumulates five pairs. Both divide every sum by the total assistant-token count of the trajectory before one AdamW update at 0.0002, weight decay zero and global norm limit 1. Each of 96 demonstrations receives one step per seed. The three seeds repeat these same labels. Within a step a token has weight 1/55 to 1/80, depending on the trajectory. The V10 intervention changes history while holding all supervised labels equal.

| Per seed | V9 SFT | V10 clean | V10 recovery |
|---|---:|---:|---:|
| Prefix tokens | 966,378 | 1,062,889 | 1,037,858 |
| Assistant targets including EOS | 6,570 | 6,532 | 6,532 |
| EOS count | 960 | 960 | 960 |
| Tokens overlapping replacement text | 2,503 | 2,484 | 2,484 |
| Mean within-step weight on replacement text | 37.57% | 37.55% | 37.55% |
| Mean within-step weight on EOS | 14.78% | 14.85% | 14.85% |

For `edit FILE N CODE`, each token whose character span overlaps CODE counts once, including a token that also covers the preceding separator. Count literal payloads independently of file and location. Average each category's token fraction across the 96 steps. These are loss coefficients. Actual gradient contributions depend on predictions and the optimizer. The other targets include command names, locations and tests. Distinct literal payloads need not imply distinct underlying mechanisms.

### V9 reinforcement path

`training.collect` used `policy.sample` with temperature 0.8, unrestricted support, top-p 1, top-k 0, repetition penalty 1. Grammar masking in `v9/trial.py` was an evaluation intervention. The behavior logs preserve prefixes and generated IDs but omit old log probabilities. There are 640 logged training replies, 5,447 generated tokens, 150 invalid actions and one 170-token reply without EOS. These counts cover stored events. Responses discarded by the V8 collector at a deadline cannot be reconstructed from them.

`dataset.usable`, `training.relative` and `v9/train.py:17–21,113–132,198–220` check four training draws per task, prompt and policy agreement, distinct draw IDs, nonempty records, no deadline and both binary outcomes. At least two eligible tasks among six were required per seed. Of 72 draws, only one succeeded. Five groups hit deadlines, twelve complete groups returned all zeros and just seed 17 group 5 was mixed. Its trajectory lengths ranged from 63 to 83 generated tokens. The eligible-set decisions for seeds 17, 29 and 43 were all empty.

For an eligible trajectory with binary reward `r`, group success fraction `p` and generated length `n`, V9 used `A = (r - p) / sqrt(p(1 - p))`. Its per-token contribution was `-A exp(lp - stop_gradient(lp)) / (G × 4 × n)` for `G` eligible groups. This ratio is identically one in value and differentiates through the first term only. The derivative equals the on-policy derivative at the behavior parameters **if** the replayed distribution matches sampling. The code supplies temperature 0.8 to the shared likelihood function. It performs one AdamW step at 0.000005 with global norm clip 1, no ratio clipping, no KL term and no replay epochs. Stored IDs cannot establish exact numerical equality of old and replayed probabilities. This estimator would be inappropriate for multiple epochs or a different sampler without separately retained behavior probabilities.

### Executable V11 reference

```text
Tiny frozen base + two adapter logits → mask and temperature → sampled labels and detached old log probabilities
                                                    ↓
two four-draw groups → identity and reward checks → trajectory score → mean → backward → one SGD step
                                                                               ↓
                                                         repeat score only for diagnostics
```

`objective.record` saves the full detached conditional log distribution with disallowed tokens at negative infinity. `objective.score` uses that same support and temperature to normalize current logits. For each stochastic generated token let `q` denote the recorded distribution and `s` the current one, both conditional on the same history. The selected-token ratio is `u = exp(log s(y) - log q(y))`. Minimize the following trajectory loss.

```text
mean over free positions [
    -min(u A, clamp(u, 1 - ε, 1 + ε) A) + β sum_y s(y) (log s(y) - log q(y))
]
```

The sum covers allowed tokens. The reference policy for KL is the behavior snapshot. Default ε is 0.2 and β is zero. Report exact KL in nats, entropy and the fraction where the clipped term strictly reduces the gain. The tests also differentiate a nonzero penalty. Give equal weight to each trajectory within a group and each eligible group. This avoids long responses dominating by token count, at the cost of diluting each decision in longer trajectories. A product of per-token likelihood ratios would compound variance and is outside this objective.

Only generated labels enter this interface. An EOS sampled among alternatives counts. A single-option token has zero policy gradient and is excluded from the denominator, including forced EOS. An invalid completed reply and generated tokens up to a reply cap count because the policy chose them. A capped reply must lack EOS. A trajectory without stochastic positions is rejected. Missing or infrastructure outcomes, incomplete groups and wall deadlines cannot enter the synthetic update. A support mismatch, nonfinite score, nonfinite gradient or inconsistent identity prevents a step. The toy gate binds the two named contexts, prompt, target, slot, split, model parameters, mask and temperature. The separate development protocol governs any future data selection.

**Worked example.** The control uses seed 43 and eight CPU categorical draws. This seed was deliberately chosen to exercise two balanced groups. Each has two rewards of one and two zeros, so advantages are +1 and −1. A distractor EOS logit of 10 is masked until the forced second position. For initially equal legal logits, the loss gradient is `[-0.625, 0.625]` at temperature 0.8. SGD at 0.4 gives `[0.25, -0.25]` and reward probability `1 / (1 + exp(-0.625))`. The 0.4 rate is intentionally large enough to exercise both clipping directions in the diagnostic rescore.

| CPU measurement | Before | After |
|---|---:|---:|
| Rewarded action probability | 0.500000 | 0.651355 |
| Selected-token ratios | 1 for all eight | 0.697290 or 1.302710 |
| Entropy in nats | 0.693147 | 0.646604 |
| KL to behavior in nats | 0 | 0.046543 |
| Active clipping | 0% | 100% |
| Mean surrogate loss | 0 | −0.2 |

The measured gradient norm was 0.883883, adapter change norm 0.353553 and base change norm zero. Reversing the rewarded action reversed the step. All-zero, all-one, missing, short, deadline and stale groups skipped the update. Additional tests reject mismatched prompts, policies, splits, slots, support and nonfinite gradients. The actual V9 step was separately run with a synthetic CPU forward function and real AdamW. It matched the analytic norm and first-step direction. A second fixture varies gradient scale with action and trajectory length so global token averaging would give a different norm. These fixtures are software controls and do not qualify as independent repair attempts.

### Grammar verification and cost

`v11/grammar_check.py` uses the offline Qwen tokenizer. `Reference` enumerates headers and in-range decimal lines for tiny workspaces, decodes vocabulary pieces directly and checks whole decoded payloads for EOS. It shares no V9 transition tables or byte-fragment code. `verify` compares the actual V9 processor, its replay checks and the masked likelihood calculation. Cases include Unicode whitespace, multibyte text, empty files, EOS, invalid commands, heterogeneous slots, file replacement from 1 to 12 lines and back, a same-length edit and a 160-token prefix. A mutation admitting one padded token must fail. The V11 `draw.Draw` sampler is tested separately with full, reordered restricted and single-token support.

All 240 masks matched across 151,936 output columns including padding. Maximum absolute log-probability difference on checked allowed positions was 0. Verification took 4.47 s after constructing the reference. These finite checks assume the V9 processor's fixed-order append-only batch and a new processor after workspace changes. They cannot guarantee behavior under beam reordering or every UTF-8 sequence.

`measure` used a warm vocabulary, one 12-line file, one slot and five 160-position sequences. Each timed incremental call was followed by the identical prefix at unchanged width to force replay. Each cell has 40 observations on a shared host. The fixed order and scheduler noise limit speed comparisons.

| CPU milliseconds, median / p95 | Positions 1–8 | Positions 153–160 |
|---|---:|---:|
| Incremental | 1.605 / 3.387 | 1.298 / 3.475 |
| Same-width replay | 1.412 / 5.123 | 3.891 / 8.907 |

The median warm constructor cost was 0.225 ms with an outlier of 184.087 ms. Table setup plus first mask had median 2.618 ms. Four table tensors occupied 1,241,722 bytes. Peak process memory was not measured.

| Component | Work, space and limiting factor |
|---|---|
| Historical audit | Linear reads over the checked ledger pages, source and export bytes. Target retokenization is per unique command. Memory holds one arm of labels and prefixes and one seed of group logs. |
| Synthetic scorer | With N generated positions and vocabulary V, dense normalization and exact KL require O(NV) time and memory. A single 2,040-position float32 distribution at V = 151,936 would take about 1.15 GiB. A future trainer should retain selected old log probabilities, reconstruct masks and stream any full-distribution checks. |
| Grammar | For B slots and prefix length L, warm incremental masking takes O(BV) work per position. Same-width replay adds O(BL). Table space scales with V plus states times compressed columns. The independent oracle explicitly enumerates legal lines and scans V columns per check, so it is restricted to small fixtures. |

### Reproduction and artifacts

Run from the repository root with the pre-existing local training environment and tokenizer. The recorded host was Intel64 family 6 model 198, Windows, Python 3.12.16, PyTorch 2.9.1+cu128 on CPU, Transformers 4.57.3, one torch thread. The synthetic proof took 3.87 s including lazy optimizer initialization. No paid calls or dependency changes occurred.

```powershell
$env:CUDA_VISIBLE_DEVICES = ""
$env:HF_HUB_OFFLINE = "1"
$env:TOKENIZERS_PARALLELISM = "false"
$env:OMP_NUM_THREADS = "1"
$py = "results/capability-training/v/Scripts/python.exe"
$r = "results/full-application-rl/v11/control"
$t = "tests/full_application_rl/v11"
$v = "experiments/full_application_rl/v11"
New-Item -ItemType Directory -Force -Path $r | Out-Null
$env:TEMP = (Resolve-Path $r).Path
$env:TMP = $env:TEMP
& $py -B -m experiments.full_application_rl.v11.control
& $py -B -m experiments.full_application_rl.v11.grammar_check
& $py -B -m pytest -q -p no:cacheprovider --basetemp=$r/tests-$([guid]::NewGuid().ToString('N')) "$t/test_control.py" "$t/test_objective.py" "$t/test_grammar_check.py"
$paths = @("$v/control.py","$v/objective.py","$v/grammar_check.py","$t/test_control.py","$t/test_objective.py","$t/test_grammar_check.py")
& .venv/Scripts/ruff.exe check --no-cache @paths
& .venv/Scripts/ruff.exe format --check --no-cache @paths
```

The two JSON outputs were captured in `results/full-application-rl/v11/control/control.json` and `grammar_check.json`. The focused suite passed 56 tests with no skips in 18.77 s, recorded in `tests.txt`. An earlier run using a repeated vocabulary-size lookup in the independent checker was interrupted. The measured run uses the fixed tokenizer's cached size. Ruff checked all six Python files. Repository-wide verification belongs to the integrated review.
