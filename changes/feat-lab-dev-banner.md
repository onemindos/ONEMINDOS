---
pr: pending
branch: feat/lab-dev-banner
---
Lab dev code is now clearly marked and never outlives a boot: while scripts/lab-dev.sh dev code is on a box (/data/onemind/dev), every dashboard, including the box's own screen and the sign-in page, shows an amber DEV CODE strip naming the parts, from the new open GET /v1/instance/dev-layer (fixed words only). A tmpfiles.d rule deletes /data/onemind/dev at every boot, so a reboot or a RAUC update leaves only the image's own code.
