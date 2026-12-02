---
pr: pending
branch: codex/m2-1-box-scan-at-install
status_rows:
  - CORE-DEPLOY-2 | in-progress | Market 2.0 task 1, catalogue apps scanned on the box at install time
---
Market 2.0 task 1: when a catalogue app's CI scan record is missing or older than 7 days, the box now scans the app itself when the install or update is requested (the sandbox rules on its manifests plus the pinned Trivy Job on every digest-pinned image) and stores the record for those exact images, so a stale central scan no longer blocks the install. The gate does not change: approval still needs a pass at most 7 days old, the owner still approves every install, a tier-blocked app stays blocked, a failed CI scan is never lifted by the box, and a new image digest needs a new scan. A failed box scan blocks with its reason, and a scan that could not run is never stored and refuses the approval with reason scan_unavailable. GET /v1/apps shows who wrote the record (scan.origin repo or box).
