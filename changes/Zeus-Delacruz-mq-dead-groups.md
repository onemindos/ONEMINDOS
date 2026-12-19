---
pr: pending
branch: Zeus-Delacruz/mq-dead-groups
---
Merge-queue runs for a group that was dropped or rebuilt now stop instead of holding runners for hours. In the merge queue only, the heavy ci and ci-core jobs share one group per PR, so a newer group for the same PR cancels the older one's jobs, and a run whose queue branch is already gone cancels itself at once. merge-gate fails such a group straight away instead of waiting up to 320 minutes. Pull requests, pushes to main and scheduled runs behave exactly as before. ci-apps.yml is left to its own PR (#2452). Part of epic #2454.
