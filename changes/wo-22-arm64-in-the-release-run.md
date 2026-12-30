---
pr: pending
branch: wo/22-arm64-in-the-release-run
---
Every release run now also builds, scans and boots the ARM64 image, in jobs of its own that no x86 job waits for, so a fault on ARM64 never holds back an x86 release. The ARM64 bundle is signed with a throwaway key and is not published yet.
