---
pr: pending
branch: codex/i2-gpsd
---
The box knows where it is: Debian's gpsd is on the image but masked until a USB GNSS receiver appears (a udev rule starts it, loopback only), the gateway reads its JSON on port 2947, and `GET /v1/system/position` and `onemind system position` report the fix, or say plainly that there is no receiver or no fix yet. gpsd-clients and gpsd-tools stay off the image.
