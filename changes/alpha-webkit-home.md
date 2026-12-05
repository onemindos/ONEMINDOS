---
pr: pending
branch: alpha/webkit-home
---
WK-1 (WebKit stops producing frames on Home, Appearance and the App Store): the cause is not yet proven, because the stall only happens in WebKit on the Linux runner and does not reproduce in WebKit on a Mac. This adds a frame-liveness ratchet for the three screens (expected to fail in WebKit, turns red when fixed) and one isolated probe per suspect CSS feature that prints its frames per second in the WebKit job log, so one CI run names the cause. Tests only.
