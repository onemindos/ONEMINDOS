---
pr: 2599
branch: Zeus-Delacruz/debian-arm64-battery-fixes
---
First-boot CI reads the gateway's actual systemd dependencies and records startup phase timings even when the dashboard takes too long. F11 rejects missing or repeated dependency answers, accepts explicitly empty optional dependencies, and still fails above 90 seconds. The firmware check records Debian's command results and classifies activation errors without showing hardware identifiers. The runner creates the directory for the temporary test disk before Docker starts, so routine cleanup can remove the disk with the runner's own rights.
