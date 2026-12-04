---
pr: pending
branch: ci/perf-budget
---
Raise the idle memory ceilings to 150 MiB for the gateway and 12 MiB for onemindd, with the reason recorded in docs/testing/PERF-BUDGET.md. The box nearly doubled in features since 2026-11-28 (about 316 to 519 modules at startup, 370 to 622 routes) and there is no leak. perf-smoke keeps guarding against new growth. Founder decision 2026-12-03.
