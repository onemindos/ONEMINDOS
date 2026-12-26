---
pr: pending
branch: wo/142-release-test-in-parallel
---
The release's long update test now runs as three parts side by side instead of one after the other. The same sixteen cases run, each owned by one part, and each part checks that it tests the same root filesystem the signed image is made from. If any part is not green, nothing is signed into the update channel or published.
