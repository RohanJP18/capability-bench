# H12 results for 27 December 2026

**Difficulty target missed.** The four usable tasks scored 24 solves in 24 attempts. All four had zero observed binary reward variance. Historic developer follow-up is useful for identifying incomplete fixes. It did not predict difficulty for this agent in this sample.

[Download the pilot archive](H12-pilot.zip) for exact requests, starter code, licenses, agent patches and public reports. The excluded Click prompt is in its own folder.

## Measured pilot

Astra (gpt-6.3-astra) ran six fresh attempts per prompt using H11's medium-effort editor and the 1,800-second ceiling. The same final native suite graded each tree twice. The two control failure columns show failed test cases, not agent failures. Each final reference passed every executed test. Times are medians among solved attempts.

| Edition | Public behavior | Starter failures | First fix failures | Final passed | Solved | Failed | Variance | Time | USD |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| h12-flags-b | Click optional arguments and callable defaults | 9 | 7 | 611 | 6 | 0 | 0 | 28.2s | 1.361295 |
| h12-marker | Packaging marker normalization and string rejection | 16 | 12 | 7,803 | 6 | 0 | 0 | 14.6s | 0.909850 |
| h12-cron | Validators Sunday alias and cron range steps | 6 | 3 | 62 | 6 | 0 | 0 | 10.4s | 0.207772 |
| h12-telnet | Validators URI structure and control characters | 3 | 3 | 135 | 6 | 0 | 0 | 20.2s | 0.921844 |

In Telnet, the first fix resolved three original failures and exposed three different failures. The equal failure counts alone would miss that change.

### Why the apparent 3/6 was excluded

The earlier Click edition h12-flags cost $1.268601 and recorded three solves and three failures. Each failure was on the same undisclosed distinction. A callable selected by default=True must remain uncalled, and the raw Option.default attribute must still be True while get_default returns the selected value. The first prompt did not explain the raw attribute. A public field contract derived from the changed initialization and getter was added before running h12-flags-b independently. The original is retained in the ledger and excluded from valid difficulty counts. Six new solves are evidence against counting the first split as difficulty. They do not establish causality from the prompt change alone.

Across all versions there were 30 submitted attempts, 27 solves and 3 failures. H12 used $4.669362. Including prior local costs and reservations plus the $0.436476 hosted debit, cumulative exposure was $21.758642 of $25. The balance was $3.241358. No extra model call was required for infrastructure recovery.

### Discovery and exclusions

The final offline scan of ten public pins took 0.65 seconds locally and returned 1,596 possible pairs from eight projects, including seven shared references, 575 follow-up matches and 1,014 weaker shared-behavior matches. They are hypotheses. An optional live check with eight lookup slots confirmed no qualifying close/reopen interval. The evaluated pairs should not be described as reopened issues.

Across development iterations, the ledger has 41 preparation records for 36 distinct revision pairs in 13 projects. These include local development projects outside the public pool. The screening sample was deliberately targeted by project and candidate offset. Ranks and prompts evolved during development. It is not a random sample and the admission rate cannot be extrapolated.

| Last preparation outcome per pair | Count |
| --- | ---: |
| Passed three controls | 5 |
| Missing applicable failure witness | 7 |
| Ambiguous intervening change | 6 |
| Reference failed | 5 |
| No demonstrated early fix | 4 |
| Sandbox unavailable | 4 |
| Test collection failed | 3 |
| Unsupported or inconsistent evidence | 2 |

The fifth control-qualified pair, h12-offset-b from r1chardj0n3s/parse, checks timezone hour and minute ranges. It has no solver measurement. With disk space below H11's 512 MiB admission floor, new preparation stopped. The remaining budget alone cannot demonstrate ten hard tasks. Docker Desktop was stopped after grading to relieve disk pressure. Restore space and the runtime before further grading.

### Replay and inspection

A Docker outage interrupted two Packaging grades and five cron grades. Original results remain stored as incomplete. The separate recovery reports retain all completed grades and one existing receipt of a partially graded submission. Every missing physical grade was run against the already submitted code. The corrected reports replay with no network or Docker launches.

In the local h-v11 results directory, h12-marker and h12-cron use the recovery subdirectory. The other editions use their own directory. Each evaluated edition contains summary.md, report.json and public-tasks.zip. The archive includes request.txt, starter files, license and submitted patches. Do not distribute private test or solver ledgers.

### Decision

This phase demonstrates automated history selection, partial-fix controls, live evaluation, and auditable outcomes. It yielded zero verified difficult tasks, zero valid 3/6 splits, and three evaluated repositories. The target of ten across five remains open. The best next experiment is to require an interaction between fixes, for example a shared state transition where either fix alone still breaks a disclosed end-to-end behavior. Measure that hypothesis against matched two-change tasks before increasing volume. Longer time limits cannot address 10 to 28 second median solves.
## Verification

- The H11 and H12 suites with H11_LOCAL=1 and warnings as errors passed 426 tests. Seven Docker-only tests were skipped. Live runs used the real Docker grader.
- Ruff check and format passed on 20 Python files. Spec Kit prerequisites passed with the task list included.
- All five original H12 measurements, both recovered reports and a legacy H11 edition replayed. The five public archives contained the exact prompts and six patches each. The export test covers the public Asterisk license identifier that triggered the credential scan.
- The standalone H12 patch applied cleanly against f81f4f28. The isolated public checkout passed 425 tests and skipped the seven opt-in Docker tests and one local archive test. The new workflow option was tested locally. The pilot used no hosted H12 run.
