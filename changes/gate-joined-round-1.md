---
pr: pending
branch: gate/joined-round-1
---
Finished changes may now share one full round of checks (founder, December 25 2026). The gate still reads every change on its own and each keeps its own pull request; the gate then joins the passed ones in one pull request and every check runs on them together. Security changes in the gateway, signing and releases still go alone. No check was removed.
