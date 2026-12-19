---
pr: pending
branch: Zeus-Delacruz/mq-dead-groups-apps
---
The app checks (ci-apps) now stop dead merge-queue runs too. In the merge queue only, the plan and the per-app gates share one group per PR, so a newer group for the same PR cancels the older one's app gates, and a run whose queue branch is already gone cancels itself. Pull requests, pushes to main and the nightly sweep behave exactly as before. A comment that said hosted runners have 14 GB free disk now gives the measured 72 to 81 GB (145 GB root). Part of epic #2454.
