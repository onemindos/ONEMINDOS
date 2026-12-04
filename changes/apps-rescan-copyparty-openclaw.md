---
pr: pending
branch: apps/rescan-copyparty-openclaw
---
Refreshes the committed Market scan records (scan.json and README scan section) for copyparty and openclaw from a real app-gate write-tier scan run on CI, so the tier checks in sdk/tools tests agree with the manifests again. The fresh copyparty scan finds fixable CRITICAL findings in its pinned image, which keeps its tier blocked.
