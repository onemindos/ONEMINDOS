---
pr: pending
branch: Zeus-Delacruz/build-once-retry
---
The image workflow's build-once jobs now run their `docker buildx build` a second time if the first attempt fails (`buildx-cache.sh --retry`), so one BuildKit cancel no longer fails every leg of the run; a build that fails twice still fails with its own exit code, and no other build retries.
