---
pr: pending
branch: fix/f72-leak-search-timeout
---
First-boot check F72 (the Calls relay) no longer fails on a slow test machine because its secret-leak search ran out of time. The search still reads every file under /etc and /usr/lib/onemind and still fails if any file holds the box's TURN secret. It now has 300 seconds instead of 60, runs as a plain byte search, and a search that did not finish is reported as such, never as "no leak".
