---
pr: 2406
branch: Zeus-Delacruz/lab-walk
---
Lab walk (test/lab-walk): a nightly read-only walk of the lab hub, run by a systemd timer in an R530 lab VM. It calls every simple GET route of the hub's OpenAPI spec and opens every dashboard page in a headless robot browser, refuses any request that could change the hub, and writes a short morning summary. Its token holds only read scopes for 30 days and the walk stops at start if the token can do more. Issue filing stays off until a GitHub token is approved.
