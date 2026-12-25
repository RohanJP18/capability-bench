# Production repository repair · Implementation Plan

> **For agentic workers** — REQUIRED SUB-SKILL when separately authorized to build. Use superpowers:executing-plans task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal** — Deliver replayable repair tasks, expert data and a protocol to test whether the data improves a small policy.

**Architecture** — A trusted coordinator freezes inputs, versions and budgets. Isolated guests execute public episodes and final submissions. Separate roles write behavioral specifications, admit tasks, collect trajectories, train and evaluate.

**Tech stack** — Windows-compatible Python 3.12.16 and uv, local SQLite WAL, immutable blobs, isolated Linux x86-64 KVM/Firecracker workers, PyArrow exports, PyTorch, Transformers and PEFT for a separately authorized local trainer. No additions in this design milestone.

**Spec** — [Outcome and evidence](spec.md), [normative component contracts](contracts.md), [implementation work orders](tasks.md), [design rubric](checklist.md), [reviews](review.md).

## Global constraints

- Follow AGENTS.md, research-engineering-copilot, ADR-017 and ADR-027. Preserve all prior results. No live untrusted execution in the reviewed-only BuildKit path.
- Zero paid or private access by default. No API use, training, installation, acquisition, release or commit from a design signoff. Freeze model, tooling, rights, prices, hardware and dependency locks before their respective runs. A missing required input is BLOCKED.
- Keep pure transition logic independent of clients, trainer and VM transport. One authoritative SQLite writer per installation. No guest database handles. No distributed queue or automatic cloud fallback.
- Ten families. Five train, three development and two sealed test. Roles are assigned before observing rewards. Reject private assessment data. Never export hidden labels to the model.
- Enforce the exact limits, quotas and numerical rules in contracts.md. All gates are conjunctive within their scope. A runtimeless pass on a fixture cannot authorize data promotion.

## Review focus

1. A stale response after a restart must leave one charged or unresolved attempt, even if signing and settlement were interrupted. T01, T12.
2. A valid fix outside the historical diff must survive. A test that silently stops collecting cases must veto promotion. T05.
3. A child of two similar tasks can bridge incompatible splits. Test all connected components after actual demonstrations exist. T06, T09.
4. A successful repair can overwrite an earlier tool action. The failed context may be visible while all loss targets before the last failure are zero. T08, T09.
5. A 50% global pass rate can yield zero learning signal. An interrupted checkpoint or asymmetric missingness must withhold the comparison. T07, T10, T13.

## Architecture and data flow

```mermaid
flowchart TB
  subgraph Host["Trusted local coordinator · C01 and C12"]
    Q["Study locks, rights, leases, budget reservations"]
    DB[("SQLite events, receipts, release pointers")]
    S["Private immutable blob store"]
    Q --> DB
    DB --> S
  end
  subgraph Curate["Restricted curation · never in agent context"]
    M["C02 source + image locks"] --> G["C03 historical, behavioral, dependency"]
    G --> P["Public projection"]
    P --> O["C05 blind specification + independent oracle"]
    O --> V["Host judge, challenge vault, control matrix"]
    G -->|"private variants after oracle lock"| V
    V --> L["C06 clone graph, shortcuts, split lock"]
  end
  subgraph Isolated["Untrusted execution · no key, external NIC or answer key"]
    A["C04 live episode guest · persistent allowed files"]
    B["Fresh guest per private panel, separate native suite guest"]
  end
  subgraph Model["Privileged broker outside guests"]
    H["C07 paired study or C08 experts"]
    F["Local policy or authorized provider"]
    H -->|"public context only"| F
    F -->|"one action"| A
    A -->|"public observation"| H
  end
  Q --> M
  Q --> H
  L -->|"development and train only"| H
  A -->|"validated final delta via supervisor"| B
  V -->|"bounded inputs only"| B
  B -->|"typed outputs"| V
  V -->|"terminal verdict"| DB
  H -->|"observable history"| DB
  DB -->|"development aggregates once"| G
  DB --> D["C09 verified training rows + masks"]
  D --> X["C11 signed staging and release"]
  X -->|"authorized training view"| T["C10 SFT"]
  L -->|"eligible training prompts via C07"| R["C10 separate on-policy pilot"]
  L -->|"sealed test IDs"| E["Sealed comparison"]
  T --> E
  E -->|"aggregate card"| DB
```

Arrows that return to curation create a **successor study** with new IDs. Within a study the receipt graph is acyclic. Store large objects by digest and immutable foreign keys. Each parent is checked at consumption. No request obtains private results as a next observation. C10 RL gets a scalar only after the whole episode. C11 stages the training view, T13 verifies staging, C11 publishes to the internal registry, then the authorized C10 trainer may read it. An audit-only validation of trainer math precedes sealing. A later claim card is a new release referencing the earlier data digest.

## Decisions that affect execution

| Boundary | Owner, visible data and failure response |
| --- | --- |
| Ingest to public tree | Source curator validates rights, immutable archive and clean reproducible build. Omit VCS, issue history, generated variants, future tests and sensitive material. Missing rights block even internal use. |
| Blind spec to private grade | Separate oracle author and reviewer see ticket, pre-fix public contract and documentation only. A repair curator supplies controls after the expected-value lock. Grader accepts a bounded result, never an in-guest reward assertion. |
| Coordinator to worker | Host-authenticated lease, guest profile, approved root image and required projection only. Destroy guest on privilege drift. File deltas are data, never imported on the host. |
| Policy to grader | Broker maps an opaque episode handle to a frozen task. Only an admissible final delta moves via the trusted supervisor. Rebuild from the starter. Private case details stay in restricted evidence. |
| Selection to learner | Train IDs and C09 projection only. Holdout service has separate storage permissions and discloses aggregate evidence after the single sealed analysis. |
| Ledger to consumer | Release reviewer checks parent closure and signs the same root as curator. No access without a live registry pointer, current rights and matching digest. |

**Versioning.** A study input contains a sorted vector of predecessor receipt IDs. A root lock uses the empty vector. New seeds produce new attempts, changed policies, controls or cutoffs produce new studies. A correction may reuse immutable source bytes only after checking affected parent digests. Recompute every dependent eligibility decision. Historical scores stay append-only. An untrusted submission cannot enter the oracle authoring lane.

**Interfaces.** C01 job identity includes action type. C04 Session and C08 Trajectory share the same initial public tree and immutable task ID. C05 receives a C04 Submission and rejects a mismatch between its initial hash and the qualified starter. Each qualification control uses its own synthetic Submission under a control-only study. C07 and C08 invoke the identical public loop, with only the policy and study purpose changing. C09 receives training-only projections and restricted verification attestations. C11 cross-checks the restricted mapping against actual ledger parents. A receipt never stands in for fresh behavior-policy samples.

## Phases and dependencies

| Phase | Work and exit evidence | Stop boundary |
| --- | --- | --- |
| P0 · design | Freeze rubric, write five document bundle, complete independent reviews and log in the sixth file. | Show owner scores and runtime prerequisites. No code. |
| P1 · smallest vertical slice | T01, T12 admission logic, T04 simulated transport, T05 typed host comparison and T13 synthetic trace. One local sample through reset, failure, correction, submit, grade and receipt. | No release claims. Approve exact code paths and test fixtures before work. |
| P2 · real execution | T02 static manifests, T04 host preflight on inert fixtures, T02 offline build in that boundary, T04 reset pairs, T12 capacity runs on those sources. | Host, runtime ADR, source acquisition and pinned dependencies need independent authorization. No external model. |
| P3 · valid corpus | T03 proposals, T05 panel qualification including independent reviewers, T06 role admission and shortcuts. | Record attrition before model use. Fail closed on quota shortfall. |
| P4 · development and census | T07 calibrated policies, budget study, training census and conditional RL replication. Optional generation produces a separate discovery study only. | No paid or local model runs without the exact frozen protocol and applicable authorization. Stop if estimates exceed the grant. |
| P5 · experts and export | T08 fresh public loops, C06 re-audit, T09 masks and balanced selection, T10 offline math, T11, T13 full data audit. | Internal signed data only if all mandatory gates clear. |
| P6 · learning | Independently authorized T10 SFT, optional RL, single sealed pilot and separately registered replication. T11 claim card and T13 lineage recheck. | A valid dataset permits no inference about gains until measured. |

A phase preflight pins exact proposed paths in [tasks.md](tasks.md), dependency hashes, allowed changes to living docs, test commands and rollback. A change in host isolation requires an ADR before P2. Review results after each phase. No schema migration over V12. Roll back by disabling the new release pointer and preserving evidence. Distinct users approve operational grants, sign oracle and release reviews and conduct sealed analysis.

**Bootstrapping.** P1 results use `fixture` identity everywhere. The normative substage order and the successor and replication exceptions are in contracts.md under Receipt order and role profiles. P2 starts with a reviewed inert image and isolation probes before any repository code. C04 preflight allows only supervised qualification and capacity work, then baseline build on provisional ten-family manifests. A failed onboarding can be replaced before lock. A full 300-pair run and T12 must pass on the final ten before production sampling. P3 qualification uses the preflight-cleared host and full runtime evidence. C03 dependency masks are evaluated once through C05 after the blind lock. C02 never requires a model result. P4 generation feedback cannot use a test row or move a split. Material from an iterative successor cannot enter the current confirmation.

## Integrated cold walkthrough · I

Suppose a synthetic public contract specifies negative signed amounts, exact decimal arithmetic, round half away from zero at the *end* and two fractional digits. A producer truncates before billing and a consumer takes an absolute value. For −1.235 the two faults produce 1.23. Restoring the producer alone yields 1.24. Restoring just the consumer gives −1.23. Both corrected give −1.24. Positive 2.00 stays 2.00 through all masks. The unchanged endpoint, negative witness, preserved case, exercised cross-file edge and qualification checks make this one dependency repair. A pair of defects in unrelated endpoints fails C03. A second historical proposal with a different issue and identical changes joins the original component.

1. C01 freezes the source grant and C02 registers the parent and exact offline image twice. C03 creates a starter and public reproduction on another value. Independent reviewers derive expected integer cents from the written decimal rule, then C05 tests all four masks plus invalid and alternate controls, both hidden panels and the native suite twice. A challenge disagreement retires this version before any model draw.
2. Assuming the remaining cohort meets C06, the accepted representative falls in a training cell. A student solving 3/8 and a teacher solving 2/3 with a tested passing patch qualifies for demonstration collection. A student replication of 1/8 makes this task ineligible for RL. Two different tasks solving 0/8 and 8/8 still yield no mixed group.
3. A fresh expert locates both files, reads and patches the producer, observes the remaining sign failure on public input −2.345 (2.34 → 2.35 with −2.35 expected), inspects and changes the consumer, reruns the supervisor probe and submits. Reverting the producer alone now yields −2.34, proving the retained correction matters. The grader independently passes the public cases, hidden panels and native inventory twice. Since the expert first invoked the probe after editing, there is recovery credit and zero pre-edit test-compliance credit. Two public replays match. If a stale worker replays the earlier action, the supervisor returns the recorded event with no second change. A crash after provider send freezes the grant until C01 reconciliation. With no recoverable result the draw remains missing.
4. C09 masks the failed prefix. Its later correction still depends on the visible partial workspace. The whole trajectory is replayed from the original state. Provided selection admits the cluster, C11 projects the surviving turns into both formats and checks all 50 grouped rows. A private case ID in decoded training text or mismatched mask blocks the release. A late split collision invalidates descendants.
5. An unrelated sealed family follows the same C02–06 admissions. Only the sealed service runs the C10 policies after checkpoint freeze. A missing base draw withholds the entire primary comparison. A complete two-family report remains descriptive. A later replication references the frozen checkpoints without updating them.

This is a worked specification, not a run. Integration requires every applicable stage receipt, zero orphan references, one role per component, exact money reconciliation and no leakage, reward or projection discrepancies. Every count must reconcile to accepted, rejected, blocked, quarantined or superseded work, with zero RUNNING work at seal. HOLD maps to a BLOCKED receipt and FAIL to QUARANTINE for integrity failures or REJECT for simple ineligibility. A successor is the only way to repair a failed frozen version. Prefer these explicit boundaries over a single train-and-evaluate script because they permit independent replay without reopening a holdout.

## Workload bounds and ordering

- Up to 3,000 proposals. For k=3, the eight masks already include starter and reference. With one independent alternative, three wrong repairs, one overfit and two held-back variants, that is at most 15 variants and 30 evaluations per candidate for this control set. At 3,000 candidates this is 90,000 evaluations before early exclusions, each with a mandatory 60 s public panel, two private panels, an ordinary native suite and its independent proxy run. The latter four each have 180 s. This bounds those runs at 90,000 × 780 = 70,200,000 sequential operation-seconds, or 19,500 hours. A proxy pair uses two guest slots, so reserve up to 90,000 × 960 s = 24,000 guest-hours for that set before overhead, extra replays, discovery and retries. Cache immutable environments. Never substitute a cached pass for a required repeat.
- The 450 development, 990 census, up to 720 replication, 108 budget and up to 180 expert episodes sum to at most 2,448 prior to training. At most 750 hosted episodes or 24,000 turn requests, with no implicit retry. Worst-case reservations must include hidden billable output and all other tariff components. Absence of a finite bound blocks dispatch. These are ceilings, no price quote.
- A further 120 RL, 630 pilot and 4,200 replication episodes require separate grants and cannot be hidden in generation costs. C12 main capacity uses two campaigns of 240 timed workflows plus two warm-ups each, 484 workflows in all. Replication repeats both on its new families before use. Include qualification, control, replay and grader work in resource reports outside policy draw counts. At 2,448 × 600 seconds with 18 longer draws adding 600 s each and 18 shorter draws saving 300 s each, the policy clock cap is 1,474,200 s or 409.5 guest-hours before grades, retries and replay. Parallel wall time depends on C12 and model throughput.
- Monitor qualification yield by family, mode, mechanism, failure reason and reviewer minutes per accepted cluster. Before each phase reserve measured upper bounds on guest time, artifact storage and human review capacity under the frozen cap. Exhaustion leaves a partial, auditable study. Changes require a new study. The first scale limit may be independent review, insufficient source diversity or replay reliability even if CPU is idle.

## Earlier critique to regression coverage

| Findings from [the critique register](../006-critique-remediation/findings.md) | Design response and proof |
| --- | --- |
| F01–04 | Scope, historical signal, real interactions and counted mechanisms in T02–03, T13 |
| F05–10 | Blind oracles, alternative acceptance, held-back negatives, native preservation and independent final state in T04–05 |
| F11–15 | Stateful tools, budgets, recovery and censored outcomes in T04, T07–08 |
| F16–19 | Isolation, observation projection, split and shortcut attacks in T04, T06, T09 |
| F20–22 | Expert quality, availability of teacher signal and transfer in T07–10 |
| F23–30 | Empirical variance, estimator, length, action grammar, masks, stale policy and toy controls in T07, T09–10 |
| F31–35 | Paired uncertainty, proxy checks, grant, lock and censoring in T01, T07, T10 |
| F36–38 | Cost denominators, bounded batches and token accounting in T09–10, T12 |
| F39–43 | Resume and identity, release integrity, scale and provenance in T01, T11–13 |

These are planned regressions. Their location in a plan changes no earlier finding's measured status.
