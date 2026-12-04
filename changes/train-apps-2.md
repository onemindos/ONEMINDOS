---
pr: pending
branch: train/apps-2
---
Train apps-2 assembles the phone and desktop client work on top of today's main: the earlier apps train plus 38 PRs that were open against it (#1522 to #1531, #1533 to #1557, #1559, #1561, #1608), with #1532 and #1558 left out. The merges needed three fixes of their own: dictation history pages with `limit` and `cursor`, `GET /v1/appearance` declares its scope in the spec, and the new routes have human-only entries in the surface parity table. Four unsafe routes are argued onto the idempotency exemption list with reasons.
