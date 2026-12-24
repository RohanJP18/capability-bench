# V12.7 acceptance checklist

## Required observations

- [x] CHK701 Round trips preserve every selected row and its mask. Record all exclusion counts and report independent expert yield separately. No training is performed.
- [x] CHK702 Quarantine suspected secrets, missing observations, invalid sequences, failed repairs and held-out data. Keep scripted repair examples separate from independent expert evidence.
- [x] CHK703 A tool reply is conditioning context with loss weight zero. A successful edit is an assistant target with weight one.

## Notes

This checklist distinguishes implementation from evidence. An open check is a limitation on promotion. See the V12 review for measured scope.

The original 48 scripted demonstrations remain separate. The [expert study](../review.md) retained 52 independently authored Codex examples after repeat verification, split exclusion and clustering. User messages receive weight zero and the final edit receives weight one.
