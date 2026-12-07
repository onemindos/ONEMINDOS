---
pr: pending
branch: fix/tuf-rollout-test-clock
---
The staged-rollout tests no longer carry a fixed date: their clock is "this hour, today", so the 1-day timestamp they build does not expire the day after the tests were written (they began to fail on 2026-12-07 and stopped the security nightly at its unit-test step).
