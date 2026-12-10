---
pr: pending
branch: Zeus-Delacruz/fix-setup-recovery-kit-atomic
---
Keep first-owner setup and the saved recovery kit in one transaction so a failed write leaves the previous kit usable and setup can be retried.
