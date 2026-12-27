---
pr: pending
branch: wo/21-release-after-merge
---
After each merge to main, OneMind now checks whether the newest release is missing changes that reach the box, and says why or why not in the run summary. Once the founder sets the repository variable ONEMIND_RELEASE_ON_MERGE to true, it starts one signed release run when one is due, never next to a waiting renewal and never twice for the same commit.
