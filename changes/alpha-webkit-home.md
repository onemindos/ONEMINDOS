---
pr: 1702
branch: alpha/webkit-home
---
WK-1 closed: WebKit stops producing frames on Home, Appearance and the App Store did not reproduce on current code (a CI run measured 60 to 63 frames per second in WebKit). The WebKit skips and test.fail markers are removed, a frame-liveness check runs on the three screens in every engine and the Home click runs in WebKit, so a return of the stall fails CI. Tests and docs only.
