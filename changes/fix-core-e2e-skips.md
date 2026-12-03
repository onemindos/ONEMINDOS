---
pr: pending
branch: fix/core-e2e-skips
---
The golden-path run no longer fails on two skipped specs. The Market spec now runs: the harness removes the committed scan record of bentopdf on the test hub (a verified-tier app) so the "Not scanned yet" block is really shown. The whole-box backup spec stays an explicit skip, named with its reason in tests/e2e/lib/expected-skips.json; harness/check-skips.mjs fails the run on any other skipped test, or if the named test is missing or fails.
