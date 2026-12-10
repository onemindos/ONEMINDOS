---
pr: pending
branch: fix/f18-timezone-slow-host
---
First-boot check F18 (the host applies a time zone) no longer reports a refusal when the zone was in fact applied on a slow test machine. The request and the seven checks are the same. The harness now waits up to 60 seconds for the host's answer and up to 120 seconds for the operation to finish, and a failure shows the raw answer code and last state.
