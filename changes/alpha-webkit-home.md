---
pr: 1702
branch: alpha/webkit-home
---
WK-1 (WebKit sometimes stops producing frames on Home, Appearance and the App Store) is documented as open and intermittent, with evidence from two CI runs: one run read 60 to 63 frames per second and passed every Home check, the other froze the page after it loaded. A frame-liveness check on the three screens is added as a ratchet in WebKit. Tests and docs only.
