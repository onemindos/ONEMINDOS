---
pr: pending
branch: wo/85-gate-holds-no-machine
---
A pull request's merge gate is now also judged by short jobs that look once and leave, instead of one that holds a machine for hours while it waits. For now the result is a trial status beside the old gate, so the two can be compared before the old one stops waiting. On main only one image run goes at a time; of those that wait, the newest stays.
