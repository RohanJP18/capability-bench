# Why we rejected these candidates

All entries below reached generated application, ticket, private verifier and **small-case counterfactual replay**. Each belongs to development. None reached the full Harbor pair or a model. These are observed task-quality failures. There is no claim that an LLM failed any of these tasks.

Masks record faults left in place. Mask 0 is fully fixed, mask 4 leaves only the third defect, and mask 7 leaves all three. For 3-defect gateway tasks, bit 0 changes spare accounting, bit 1 changes release timing and bit 2 changes rollback. Counts refer to the 17 functional requests. Recreate any row with the archive identifier and the function below.

~~~python
from experiments.coding_rl_v2 import engine
job = next(x for x in engine.proposals(10000, 271828) if x["id"] == 120)
_, result, _ = engine.evaluate(job)
print(job, result["audit"]["masks"], result["reasons"])
~~~

### 120 · An invisible rollback fault

At 185% takeover CPU, with every refresh draining, the starter failed cases 1, 2, 3, 4, 6, 7 and 11. Repairing just the two routing and timing faults let the grouped admission implementation leave a changed spare row after a rejection and still pass all 17 requests. Mask 4 was empty. Accepting this task on the basis of the starter and oracle alone would reward an incomplete repair.

### 1320 · Two faults share the only distinguishing request

This variant miscredits moved reservations and releases a drain one tick late. After fixing both, the rollback defect fails only on request 16. Another singleton also fails there. The generator requires a dedicated case for each singleton, so the 164% policy failed the diagnostic requirement. This is a weaker attribution problem than the undetected defect in 120. A blanket claim that every excluded task has a false pass would be wrong.

### 1368 · A same-primary refresh immediately frees resources

With 178% surge and no drain on same-primary refresh, the untouched worker failed seven requests. The reservation leak on rollback alone still passed all 17. Discarding this version protects the evaluation from a false reward. Changing the refresh rule did not create a witness for the remaining error.

### 4152 · The deadline is visible while the stale reserve is hidden

For a 156% rule, the starter failed six requests. Case 1 isolated the old-source error and case 4 isolated the extra drain tick. Neither those nor the remaining cases forced the leaked reserve to matter by itself. An accepted solution could omit that repair. The expected next fixture would reject a multi-destination patch, then consume precisely the affected headroom.

### 5880 · Changing the lag source leaves the same grading gap

A 179% policy used an incoming lag instead of the previous reservation's lag. Together with the source-zone and grouped undo faults, this produced six failures. Reversing the first two changes left mask 4 undetected. We kept the audit for diagnosis and removed the task from candidate selection.

### 5 · A single mistaken booking key

The billing worker merges equal booking numbers belonging to different suppliers. Request 3 isolates the mistake. A one-component change suffices within the known fault set, so this version lacks the multi-component interaction required for this release. It could serve as a simple development exercise. Its model difficulty is unknown.

### 4 · Reattribution of a moved gateway lease

The 139% configuration incorrectly debits standby capacity to the replacement failure zone. Case 1 exposes this isolated error. No other defect was present. This version failed the same interaction threshold as ID 5 in a different category.

## What the failures changed

The complete archive records 3,332 one-defect exclusions, 12 additional proposals where a known residual program passed and four more without a unique singleton witness. We excluded all 16 ambiguous multi-defect proposals. These counts describe the generator and small-case suite. They exclude both paid attempts and estimated difficulty. Adding targeted fixtures based on these findings belongs in a new version with fresh holdouts.
