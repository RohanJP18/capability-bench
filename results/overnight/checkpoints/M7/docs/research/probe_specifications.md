# Probe specifications (v0.1)

These precise baseline mechanics implement the approved preliminary design. Numeric configurations and interface refinements here are proposed operational defaults to be reviewed at preflight; richer mechanics require approval. All names and examples are synthetic. Ground truth below is evaluator-only, never rendered to the tested model.

## Common rules
Use explicit instructions; no external tools in static probes, independent sessions. Output one JSON object; allow optional surrounding whitespace or one fenced JSON block under a documented parser rule; reject duplicate keys, non-JSON, missing/extra required keys or wrong types with explicit format diagnostics. Report strict format score separately from semantic diagnostics when a well-defined answer can be recovered; do not secretly repair responses. All values are exact integers (bool not accepted as int). Public prompt has no seed, planted solution, private oracle data, other model outputs or test split labels. Stable entity names per instance; seeded renaming/order variants. Model receives only the problem, objective, rules and output schema. Verifier accepts all valid assignments, not exact oracle text. No-op is empty response / no actions; for state tasks, ensure no-op/initial state cannot coincidentally be the expected response when testing copy-baseline (if it can, exclude or explicitly mark gate not applicable).

## EXP-001 — Allocation constraint reasoning

### Domain and task mechanics
Given projects P1..Pn, resources R1..Rn (capacity one each), eligibility map and optional fixed assignments, assign each project exactly one eligible resource with no resource reuse and all fixed assignments satisfied. Response schema `{"P1":"R2",...}`. Verifier checks exact project key set, resources exist, eligibility, uniqueness and fixed constraints; partial diagnostics count individually satisfied predicates with a documented denominator. Primary reward is 1 only if every requirement holds.

Oracle: remove fixed project/resource pairs after checking validity, then run maximum bipartite matching on remaining adjacency lists. A perfect matching certifies feasibility. Implement Hopcroft–Karp (or approved equivalent) and cross-check small cases by exhaustive enumeration. Direct verifier must not use equality to matching output. If no perfect matching, classify as infeasible; reject normal feasible-task generation. Rich capacities/conditional constraints require a new typed constraint grammar and approved CP-SAT extension, not silently mixed into first sweep.

### Worked matched pair
Both six projects, resources A..F, exactly two eligibility edges per project, fixed P1=B:

| Project | Low connectivity | High connectivity |
|---|---|---|
| P1 | A,B | A,B |
| P2 | B,C | B,C |
| P3 | C,A | C,D |
| P4 | D,E | D,E |
| P5 | E,F | E,F |
| P6 | F,D | F,A |

Oracle low: B,C,A,D,E,F. Alternate: B,C,A,E,F,D. Oracle high: B,C,D,E,F,A. Low has 2 feasible solutions and high 1 given P1=B. Therefore solution-space size is a measured covariate/confounder; don't attribute effect solely to topology. Use largest connected component in project projection (shared eligible resource) as parameter; record component count and eligibility counts. In the basic family construct cycles: choose a partition of n into lengths ≥2; in each cycle project i allows its own resource and next in that cycle; fix one project to its next resource. Seed-permute project labels, resource labels and presentation order, preserving the mapped solution. A cycle length 2 has both projects eligible for both resources; no duplicate edges. Fixed anchor and cyclic topology are reproducible; may expose an easy algorithm, not a presumed gap.

### Screening configurations (three proposed)
| ID | n | Cycle lengths | Fixed | Edges |
|---|---:|---|---|---:|
| C1 | 4 | 2,2 | one anchor | 8 |
| C2 | 12 | 6,6 | one anchor | 24 |
| C3 | 30 | 30 | one anchor | 60 |
These vary n and topology; descriptive sweep only. For controlled contrasts at n=12 use lengths (3,3,3,3), (6,6), (12), holding edges/domain size fixed; record solution count when exact count is easy for this cycle construction (2^(number of cycles−1) given one fixed anchor). An MFT at n=2 with eligibility P1={A}, P2={B} verifies basic functionality. INV: seeded bijective renaming, map solution back. DIR: introduce an extra fixed assignment consistent with oracle and eliminating at least one other valid assignment; valid set shrinks (verify on small enumerated fixture). Alternative fixture as above. Mutations: reuse resource, violate eligibility, omit project, violate fixed assignment, unknown resource. If all models solve high levels, propose richer constraints or pivot rather than inflate length indefinitely.

## EXP-002 — Irreversible commitments

### Domain
Same capacity-one resource assignment, now ordered projects, all future requirements visible from reset. State: immutable task plus independent allocation map, remaining resources, next project index and action history. For interactive phase, expose `observe()` and `allocate(resource)` for current unassigned project; optionally `undo_last()` only in reversible condition; `finish()` checks complete valid assignment. Reversible condition uses LIFO undo: pop last assignment, restore resource and current index. Invalid actions consume action budget and return explicit error without mutating assignments. Terminal: successful complete allocation, budget exhausted, or irrecoverable no-eligible-current-resource state in irreversible mode; reversible mode can recover. At successful completion terminate automatically; no hidden information; all visible requirements remain accessible. Use same action schema in both conditions, clearly report whether undo is enabled; attempts to undo when disabled are rejected and counted. Specify and log budgets and exact transition semantics before interactive trials. Static screening asks for full assignment in prescribed order and cannot by itself establish effects of actual commitment/recovery.

### Matched horizon example
P1 accepts A/B, P2–P4 require A/C/D respectively (short), or C/D/A (long), all resources available once. Unique valid assignments respectively B,A,C,D and B,C,D,A. Both fix the same first feasible choice B. P1=A eliminates all future complete assignments; distance to conflict is 1 vs 3. Control for multiset and presentation size; positional salience remains a confounder. Oracle matching on remaining projects given current allocations; check initially feasible, compute feasibility after each valid commitment, record first transition from feasible to infeasible, and first-action feasibility. In irreversible mode a local dead end may not be detected until later; do not terminate early based on hidden oracle unless explicitly specified. A reversible feasibility diagnostic means completion **without undo**, separately from global reachability with undo. Verifier checks trajectory semantics (legal accepted state changes; invalid attempts may be recovered from under protocol), complete valid final assignment; don't penalize a valid recovery unless specified. NOP no allocation fails.

### Screening configurations (proposed)
For n=4,8,16 resources/projects, first project has a flexible choice between critical A and spare B; other projects each have single requirements from A and remaining resources excluding B. Place A last, with seeded order of other singleton requirements; preserve labels by bijective renaming. To introduce greater branching after baseline, propose additional flex projects with a feasible planted matching and independently check remaining feasibility; report changed mechanics, do not silently include them. Initial screen static with output assignment; interactive matched horizon test at fixed n=8, distance 1/4/7 × reversible/irreversible. In interactive matched pairs set equal action cap (proposed 3n+2 to allow recovery), same future visibility, same per-turn budget and normalized tool definitions. Preflight confirm exact action counting, finish/termination and per-episode token cap. MFT one project and one resource; INV consistent renaming; DIR add a new compatible spare for a later blocked project and verify formerly dead-end prefix is now feasible. Mutation cases: reused resource, invalid project order, illegal undo, incomplete allocation; alternate valid final assignment in a fixture with multiple solutions.

## EXP-003 — Mutable state tracking

### Domain and grammar
Registers keyed by strings, initialized to integers. Sequential operations are interpreted from pre-operation state. Grammar: `ADD_CONST(target,value)`, `SET_CONST(target,value)`, `ADD_REF(target,source)`, `SET_REF(target,source)`; source value is read before updating target. Source distinct from target for dependent variants; all registers exist. No modulo, implicit rounding, external actions or arithmetic beyond these semantics. Prompt uses consistent simple rendering (e.g. 'Add current A to C'); final response exact JSON register map. No need to provide intermediate values unless separate protocol requests them.

Oracle deterministic interpreter computes expected full state and optional intermediate states; direct verifier checks exact keys and integer equality. Since oracle is the ground truth for this family, independently test it using hand-computed fixtures, a simple independent reference interpreter for small cases, metamorphic properties and bounded generation. Ground truth trace is never model-visible. Attribute accuracy is matching fields / required fields; missing or wrong-type field scores incorrect. First error is measurable only in intermediate-state variants, not inferred from final answer.

### Matched pair
Initial A=10 B=20 C=30. Operations common: ADD_CONST A 5; ADD_CONST B −3; then control ADD_CONST C 15, SET_CONST A 17; intervention ADD_REF C A, SET_REF A B; then ADD_CONST B 2. Both final A=17 B=19 C=45. Reference trace: (10,20,30)→(15,20,30)→(15,17,30)→(15,17,45)→(17,17,45)→(17,19,45). To generate matched control, execute dependent intervention with oracle and replace selected reference operands by their concrete pre-operation values. Keep operation categories (add/set), targets, count and final state matched. Record wording/token length difference. Use deterministic bounded rejection for state values outside proposed range −99..99; attempt cap and rejection reason logged; no infinite loops. Require at least one changed final value for initial-copy negative fixture.

### Screening configurations (proposed)
| ID | Registers | Operations | Reference fraction |
|---|---:|---:|---:|
| S1 | 2 | 5 | 0.2 |
| S2 | 5 | 20 | 0.5 |
| S3 | 12 | 60 | 0.8 |
Choose exact reference count by deterministic rounding (nearest integer, ties down, proposed); shuffle positions seeded; keep set/add mix close to equal; choose initial and constant operands from −9..9; reject out-of-range intermediate states. Matched follow-up fixes register/operation counts and reuses a dependent base trace, converting specified subsets of references to constants; record realized coupling fraction, outcome and dependency distances. MFT one ADD_CONST. INV consistent register rename. DIR increase an initial source by 1 in a simple fixture `SET_REF B A; ADD_CONST B 2` (B increases by 1); not assume monotonicity for arbitrary traces. Mutations: off-by-one, stale value, missing/extra register, bool/string. Hand-check example and independent interpreter. Conditional branches and external updates are future extensions requiring explicit semantics.

## Seed schedule, splits and quality
Three independent seed replicates per screening configuration, proposed master 20261213; derive component streams with SHA-256 over canonical stable values (see contracts). Manifest lists all accepted and rejected generation attempts; don't silently regenerate based on model performance. MFT/INV/DIR are extra fixture probes, not included in 27 screening tasks. Related base/matched/renamed variants share a group ID and stay together when splitting. Confirm on fresh seed groups and, where feasible, new structural variants. Explicitly distinguish oracle validity, model success and infrastructure status. Proposed initial levels can all exhibit ceiling effects; this is a reason for a focused pivot, not to fabricate a harder gap.
