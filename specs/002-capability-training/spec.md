# Capability training · preregistration and decision criteria

Rohan authorized V2.1–V7 on 19 December 2026. The existing V2 release, M7, assessment and Git state remain separate. The main question is whether learning from synthetic, validated software repairs raises resolution rate on unseen implementations compared with an equal-budget coding control. A second question is whether adapting task selection to failures helps. A negative or inconclusive result is reportable. No relative ranking against commercial systems without matching access and head-to-head trials.

## V2.1 diagnostic · before model results

One policy turn per attempt. Show each frozen V2 ticket and all public starter files. Allow an unrestricted replacement of code within those files through literal search and replace. No private fixture or test feedback. Record raw visible output and application edits. Use Harbor 0.28 and Docker on Windows to replay edits as an agent in the application and grade the exported artifact in a separate verifier. This measures full-application repair with a single action, distinct from the original terminal Codex plus Modal protocol. No OA qualification.

1. On both V2 finalists, measure Qwen/Qwen3-1.7B from revision 70d244cc86ccca08cf5af4e1e306ecf908b1ad5e with thinking disabled and greedy decoding, one attempt per task capped at 1,536 new tokens. One completed invalid patch fails, length truncation and infrastructure failures are null. Preserve each stage and its failure class.
2. Run the same public prompts with direct OpenAI gpt-6.1-sol high effort up to five fresh trials per finalist, max 16,000 tokens each, no retries. Use only public task content. Record visible answer, usage and request ID. Use independent Docker execution and Harbor replay. Reserve $0.50 per draw before calling, $5 maximum in this study. Prior estimate plus outstanding reservation $0.67581. No cloud GPU or Modal. Samples are diagnostic only, excluded from every training and evaluation corpus for the Qwen study.
3. Validate version hashes, score a reference, alternative and starter, and verify a model-generated artifact handoff before accepting measurements. Recheck control receipts and include malformed actions, interruptions and errors in the attempt ledger. Separate the rate of completion, valid patch construction and full resolution.

## V3–V7

Use a separate, narrower one-line repair task for a local causal learning experiment. The target line is explicitly localized, the replacement is free-form Python. No inference from this experiment to unrestricted repository resolution. Freeze the repository split, objective, policies, resource caps, sample counts, outcome exclusions and comparisons before test inference. Maintain the full development archive and a held-out confirmation result. SQLite has authoritative job records. No test-driven hyperparameter changes. See plan and protocol for stage gates.
