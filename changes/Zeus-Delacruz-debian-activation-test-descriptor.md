---
pr: pending
branch: Zeus-Delacruz/debian-activation-test-descriptor
---
Give the daemon's socket activation test a separate descriptor to hand off so test cleanup cannot close a descriptor number that the process has already reused.
