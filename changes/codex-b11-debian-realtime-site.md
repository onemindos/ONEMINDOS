---
pr: pending
branch: codex/b11-debian-realtime-site
---
Adds an opt-in x86 site image with Debian's PREEMPT_RT kernel and TuneD's real-time runtime settings. The associated QEMU check verifies the booted configuration and records periodic FIFO wakeup latency with cyclictest.
