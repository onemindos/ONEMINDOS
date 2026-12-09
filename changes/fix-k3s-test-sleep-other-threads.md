---
pr: pending
branch: fix/k3s-test-sleep-other-threads
---
Test fix: the k3s image-store repair test counted pauses from a background thread another test left running, so it failed on slower CI machines (job 147028563610). It now counts only its own pauses; the test still checks the same repair behaviour.
