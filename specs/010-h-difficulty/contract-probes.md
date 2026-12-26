# Independent checks for real two-stage repairs

[Spec](spec.md) | [Follow-up](native-results.md)

## Question and preflight

A test of parsing followed by rendering can fail for either of two reasons. It cannot alone demonstrate which step is broken. On the two repairs marked `shared_only` in the 34 and 11 case surveys, test each stage independently and repeat the actual combined operation. The queue is fixed before evaluation. Boltons 276 and Click 5348 were the only matching observations. Both were originally tagged core by edit size. Preserve the original statuses, tiers, receipts and all failed checks.

```text
frozen profile -> reconstruct both versions -> exact function or file subsets
starter + contract -> separate challenge author and solution author
four subsets + independent solution + shortcut -> same V12 tests -> V13 proof
second set of fresh six runs -> compare identities and outcomes -> discovery report
```

Use the existing proof compiler and validation runner. Add `tools/lg3_h_contracts.py`, a small input manifest and corresponding tests under `tests/full_application_rl/v13/local_generation_v3`. Keep private inputs and evidence under the ignored study directory. Update this checklist and the living docs. No new dependency or solver invocation. These diagnostic inputs cannot fill a seat or reopen the pilot.

For each of the following two contracts a challenge author sees only the starter modules and the request. A different author prepares an alternative on the same restricted inputs without the challenges. The assessment also uses an explicit stage check per operation, a combined case and a shortcut that works for some inputs.

### Boltons | 276

Boltons ParsedException must handle Python 3.13+ tracebacks with multiline source expressions. For a normal frame, the first row after its header is source_line. If followed by an anchor of carets/tildes and spaces, preserve as source_line_anchor. Additional indented source rows and any corresponding pointers are a list of strings, source_line_continuations, in order, absent if none. Remove exactly the traceback four-space indent from continuation rows, preserving internal spacing. Do not consume the next frame or exception. Support existing normal tracebacks, whole-block indentation and UTF-8 bytes. Rendering must honor manually constructed frames with continuations, including their alignment, and round-trip canonical multiline tracebacks. Keep original exception info, existing APIs and syntax errors.

### Click | 5348

Click repeated option defaults. For multiple=True infer the parameter from the first occurrence in tuple or list defaults. A scalar sequence of integer values means one INT per option. A sequence of rows means the first tuple/list determines field types and arity. Empty sequence should fall back to STRING. Explicit types remain authoritative. Preserve existing flag rules, scalar conversion, and normal options. Validate repeated composite values per occurrence, with any number of occurrences independent of field count. Accept correct repeated pairs for an explicit tuple type even with one or three occurrences. Use actual click.Context and click.Option, and command callback via click.testing.CliRunner for joint cases. Do not require undocumented error messages.

## Verification

Require lossless reconstruction, a native starter defect, no regression on prior passing checks, a common failing endpoint on all incomplete repairs, an isolated witness for each missing stage, a rejected shortcut and an independent passing solution. Compare two fresh runs including every receipt. Reject missing or reused observations, altered code and altered private inputs. If a request exceeds the known fix's behavior or the checks lack support, keep that result separate and explain it. Never weaken a test to force admission.

Run targeted pytest, Ruff check and format, and Git whitespace checks. Each task has two units and six variants. For U units and T tests the inventory work grows as O((2^U + 2) T) before sorting. Source trees require O((2^U + 2) B) memory for B source bytes as an upper bound. Container startup and project test time dominate. Work sequentially within a case to bound resource use.

## Measured results

Both independent alternatives passed. Both original fixes failed. The results below cover two new sets of controls, no solver attempts and no change to pilot admission. The two repairs are a subset of the earlier 11, not two new histories.

| Project | Cases per run | Independent | Starter failures | Producer alone | Consumer alone | Upstream fix | Alternative | Shortcut |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Boltons | 37 | 28 | 27 | 22 | 22 | 3 | 0 | 21 |
| Click | 116 | 36 | 29 | 16 | 23 | 1 | 0 | 9 |

Each count from the starter onward measures failing cases. Every observed pass and failure set repeated on a second physical run. All 24 executions used separate receipts. No checks were skipped. Both stages had isolated failures in both projects. Total measured runner times over the 12 executions per project were 9.32 seconds for Boltons and 9.76 for Click. A separate preliminary run of each upstream fix already showed the same three and one failures. Those two exploratory executions do not enter the 24.

- Boltons preserved the indentation of a surrounding text block in the exception name. It failed at three indentation widths. Even a broken parser could regenerate the same text in the designated round-trip example. That example therefore missed the combined failure requirement. Correct information in a parsed frame needs its own check.
- Click passed the combined operation after the two edits, but it also changed how a regular option interprets a tuple. The starter already supported a single composite value in that case. The historical change broke it. The independent implementation preserved the behavior.
- The deliberately incomplete fixes failed 18 and eight independent cases respectively. The alternatives show the requests are achievable. Substituting either alternative for the historical fix would lose the required provenance. Both candidates remain excluded.

## Reproduction

The [manifest](../../tools/lg3_h_contracts.json) binds the contract, starter and both private control identities. Using the original frozen local inputs, choose a fresh destination for the first invocation and the same destination for the second.

```sh
export PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
C=results/full-application-rl/v13/local-generation-v3/h-v6/work/continuation/contracts
.venv/bin/python -B -m tools.lg3_h_contracts "$C/private" "$C/evidence"
.venv/bin/python -B -m tools.lg3_h_contracts "$C/private" "$C/evidence" --replay
.venv/bin/python -B -m pytest -p no:cacheprovider -q tests/full_application_rl/v13/local_generation_v3/test_h6_contracts.py
```

The [aggregate record](contract-results.json) excludes test identities, test bodies, alternative sources, stdout and solver material. The replay reconstructs the source, validates private inputs and control file identities, and checks the digest of every original physical receipt. It contributes zero new executions.
