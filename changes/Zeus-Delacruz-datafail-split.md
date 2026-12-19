---
pr: pending
branch: Zeus-Delacruz/datafail-split
---
On pull requests and in the merge queue only, the data-failure tests (TD1-TD3) now run in a separate datafail leg next to the battery tests leg. The datafail leg first boots its own copy of the same checked fixtures (T0, T1). The founder approved this on 2026-12-19, and it is written as dated amendment §5 of CRITERIA-DATAFAIL.md, registered before any code used it. The nightly, pushes to main, manual runs and the release path keep the full pre-registered order, and a unit test proves it. A datafail leg that ends without TD1, TD2 and TD3 each recorded once fails. Part of epic #2454.
