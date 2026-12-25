---
pr: pending
branch: wo/03-never-covers-secret-settings
---
An owner's "never" now also covers changing an app's secret settings. In a home with two owners, one owner can set a deny rule on the other's changes. A settings change that carries secrets used to skip that check: it was stored and waited for an owner. Now it goes through the same check as every other request, so it is refused, the refusal is written to the audit log, and no secret value is left waiting on the box. A change that no deny rule covers works exactly as before.
