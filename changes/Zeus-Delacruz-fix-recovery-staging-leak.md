---
pr: pending
branch: Zeus-Delacruz/fix-recovery-staging-leak
---
Clean exact-restore staging when the recovery journal could not be published. Keep the staging if a journal already names it so an interrupted restore can still roll back.
