# Requirements quality checklist

Checked at design review. These markers refer to specification completeness only.

- [x] FR1 specifies semantic change and held-out compositions.
- [x] FR2 and FR3 distinguish a legitimate agent failure from a broken reference, invalid input and unstable deadline.
- [x] FR4 specifies the public ticket, workspace, artifact boundary and separate grading.
- [x] FR5 distinguishes generation throughput from agent throughput.
- [x] FR6 defines the five-attempt empirical filter. No substitutions or automatic retries.
- [x] FR7 keeps candidate selection, training, evaluation and delivery separate.
- [x] Performance results must include machine conditions and batch scope. Calibration cannot be inferred from local fixtures.
