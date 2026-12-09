---
pr: pending
branch: fix/pick-snapshot-retry
---
Release pipeline: the snapshot picker retries a download that Debian's snapshot service cuts short or resets (up to 5 tries with a growing pause), so one dropped answer no longer fails the release's decide step; an HTTP error status such as 404 is still treated as an answer at once. Found by the interim release run of 2026-12-08, where the 2 MB timestamp list arrived incomplete twice.
