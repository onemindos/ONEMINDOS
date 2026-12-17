---
pr: pending
branch: fix/e2e-owner-token-per-spec
---
The e2e golden path gives each spec its own owner token, so one spec's page loads no longer spend the next spec's pace budget and a late UI write no longer gets 429. The gateway guard and its limits are unchanged.
