---
pr: pending
branch: fix/lab-dev-sudo-prompt
---
scripts/lab-dev.sh now works on a box built from the OneMind image, where admin has password sudo: run from a terminal it asks once for the admin password (echo off, kept in memory only, sent as the first line of the encrypted SSH input and handed to sudo -S through a pipe; never stored, logged, echoed or put on a command line). Without a terminal nothing is asked, so an AI agent still works only on a passwordless-sudo box. Tested against a fake ssh, a fake sudo, a real pseudo-terminal and once against real sudo on Debian 13.
