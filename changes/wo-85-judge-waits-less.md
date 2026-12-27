---
pr: pending
branch: wo/85-judge-waits-less
---
The short jobs that judge a pull request's checks now start only when their answer could change: when the pull request changes, when a check ends, when one is started again, or when a label starts a re-check. They run on GitHub's ARM machines as a trial, because the looks waited 13 minutes for a machine on December 25. The result is still a trial status beside the old gate.
