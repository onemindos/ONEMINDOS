---
pr: pending
branch: wo/143-release-starts-building-at-once
---
A release run starts building sooner. The short checks before the build each waited in line for a machine of their own; the ones that need no key now share one machine, and the check of the release keys runs beside them. Every check still runs, and nothing is built when one of them fails.
