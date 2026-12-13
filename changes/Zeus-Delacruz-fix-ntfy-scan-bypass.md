---
pr: pending
branch: Zeus-Delacruz/fix-ntfy-scan-bypass
---
App-install scan gate, checked on every approval path: new tests prove that an app whose scan record is older than 7 days is refused when the on-box scan fails, cannot finish (for example ClamAV cannot update its signatures) or does not exist, for the owner's approval of app.install and app.update, a kit's one approval and the auto-update standing rule. The e2e-systemd test now prints the hub's scan evidence for its app and fails if an install was approved with none. This followed two quick ntfy approvals on 2026-12-13 after its shipped scan expired; they were backed by an on-box scan that passed minutes earlier, not a bypass.
