---
pr: pending
branch: feat/lab-dev-8h-unlock
---
scripts/lab-dev.sh unlock lets the person at a terminal type the admin password once so that, for 8 hours, lab-dev.sh runs (including an AI agent's) push to that lab box without asking. It is Debian's sudo: the image includes /run/onemind-lab-unlock, and unlock writes one rule there with sudo's own NOTAFTER expiry, so it ends after 8 hours, at any reboot or update, or at once with lab-dev.sh lock. Only on a box with the lab-ring marker; the DEV strip shows LAB UNLOCKED until a time; every change on the box is logged in /data/onemind/lab-dev.log.
