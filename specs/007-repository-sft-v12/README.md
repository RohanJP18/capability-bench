# Repository-based supervised data discovery

Read the [engineering review](review.md) for the architecture, measured results and reproducible checks. The local expert study retained 359 tasks and 52 supervised examples. The paired development sample saturated for both models. Reviewed Docker replay passed, while the unrestricted interactive shell remains unverified.

These seven ordered specifications use the spec, plan, tasks and checklist templates from the local Spec Kit 1.5.1 scaffold at `results/coding-rl-v2/spec-kit-1.5.1/.specify/templates/`. They apply the project research requirements to V12. No branch or global Spec Kit state is changed.

1. [Freeze upstream software](01-sources/spec.md)
2. [Isolate the agent and grader](02-episodes/spec.md)
3. [Construct three kinds of repair task](03-generate/spec.md)
4. [Qualify executable labels](04-verify/spec.md)
5. [Measure diversity and quarantine overlaps](05-partition/spec.md)
6. [Measure public repair policies](06-evaluate/spec.md)
7. [Curate observable supervised examples](07-export/spec.md)

Exploratory volume targets are five upstream repositories, three construction methods, 500 candidates, 100 qualified tasks, 30 behavior groups and 50 independent demonstrations. Count actual evidence for each separately. A scripted success cannot satisfy the independent demonstration target. No score in this track constitutes a confirmation benchmark.
