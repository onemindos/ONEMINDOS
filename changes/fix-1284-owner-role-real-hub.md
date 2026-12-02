---
pr: pending
branch: fix/1284-owner-role-real-hub
---
Owner-only controls no longer disappear on a real hub (Refs #1284). The dashboard session now fills the signed-in person from the GET /v1/me answer, so every screen that checks the role (SSH keys, Rename this box, Agent browser, Vault, Backups, restoring from another box, disk changes and the rest) sees the owner on a real box, not only in the demo. An agent is never treated as an owner, and an unknown kind or role leaves the person unknown. The gateway still checks the role on every owner route; the dashboard only decides what it offers. New tests mount the app the way a real hub does and check the owner sees these controls while an adult, teen or guest does not, and that the demo still works.
