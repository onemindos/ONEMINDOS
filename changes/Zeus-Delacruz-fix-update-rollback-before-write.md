---
pr: pending
branch: Zeus-Delacruz/fix-update-rollback-before-write
---
Keep the previous OS version and its saved data snapshot available for rollback if an update fails during a download or required backup. Clear that record just before RAUC can overwrite the spare slot.
