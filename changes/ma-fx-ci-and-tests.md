---
pr: pending
branch: ma/fx-ci-and-tests
---
CI checks that guard the signed image can now fail: the Secure Boot step in the battery is blocking, the release workflow refuses an image run whose battery or Secure Boot step was skipped or is for another commit (scripts/release/check-release-runs.py), and the golden-path e2e specs fail instead of skipping when the harness sets E2E_HUB_EXPECTED=1. Five e2e skips for routes that have merged are now assertions.
