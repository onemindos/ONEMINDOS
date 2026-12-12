---
pr: pending
branch: feat/lab-dev-dashboard
---
scripts/lab-dev.sh sync --dashboard pushes a fresh dashboard build (or a prebuilt folder) onto a lab box: root-owned, plain files only, bind-mounted read-only over /usr/lib/onemind/dashboard inside the gateway only, so the box's own screen shows it at its next page load. Like the gateway and Go parts it lives in /data/onemind/dev and a /run drop-in, so lab-dev.sh undo or any reboot returns the box to the image's dashboard.
