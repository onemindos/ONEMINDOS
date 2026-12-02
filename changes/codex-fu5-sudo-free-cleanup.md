---
pr: pending
branch: codex/fu5-sudo-free-cleanup
---
The installer job removes the rootfs tar without sudo, so it no longer fails on the self-hosted onemind-kvm runners, which have no sudo; the tar is the runner's own file in its own folder. A new check fails CI if any image or battery job step can run sudo on a self-hosted runner outside a GitHub-hosted-only step or branch (gate review of #1458).
