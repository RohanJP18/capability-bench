# Living threats to validity register

| Threat | Validity / reliability | Mitigation | Remaining limitation |
|---|---|---|---|
| JSON formatting dominates errors | construct | standardized output and separate format diagnostics; optionally approved format ablation | parser changes can alter scores |
| Graph connectivity and number of solutions covary | internal | matched edge/variable counts, record solution count; constrain comparisons | topology can affect multiple graph properties |
| Horizon shifts requirement order | internal | rotate positions, paired tasks, counterbalance labels | attention/salience not fully separable |
| Reversibility changes recovery opportunity | construct/internal | first-commitment and recovery metrics, 3×2 factorial | not pure lookahead |
| Ref vs constant changes wording | internal | matched numeric trajectory, measure prompt length | phrasing may still affect results |
| Solver tools make diagnostic tasks trivial | construct/ecological | separate no-tool, domain tool, terminal protocols | no-tool results not general agent competence |
| Too narrow a family | content/external | taxonomy and coverage; fresh structures | no broad claim of planning ability |
| Synthetic task realism | ecological | later holistic interactive variants | no claim of real workplace performance |
| No independent external criterion | criterion | compare independent related tasks if time | criterion evidence may be absent |
| Verifier accepts invalid/rejects valid | measurement | direct predicates, independent oracle, alternatives, mutations, hand fixtures | no finite tests prove complete soundness |
| Model sampling and serving drift | reliability | repeated runs, log exact IDs/config/time | provider nondeterminism and drift |
| Hidden answers/state leakage | validity | explicit projection, isolated sessions, file isolation if terminal | encapsulation alone not sandbox |
| Selection on Sol failures | representativeness | separate targeted subset; independent confirmation | target subset cannot estimate general performance |
| Training/confirmation leakage | external | grouped split by lineage, fresh student test, frozen manifests | new seed may still share template |
| Unequal inference/tool budgets | internal | standardized semantics and report non-equivalence | provider reasoning budgets not necessarily comparable |
| Provider faults counted as model faults | reliability | status/reward separation and retry policy | ambiguous timeout cases |
| Small sample, multiple comparisons | statistical conclusion | descriptive screening, predeclared confirmatory contrast, grouped CIs | uncertain estimates, no guarantee of significance |
| Mock load tests misread as live | engineering evidence | explicitly label workload, latency model, machine | live quotas and costs remain separate |

Update after each experiment: threat ID, evidence path, impact, mitigation approved, residual risk, affected runs. No claims of gap until evidence supports operational scope. No results have been measured yet.
