---
pr: pending
branch: fix/f35-btrfs-replay
---
The x86 Files power-cut test now checks that Btrfs uses full transaction commits before and after reboot, guarding the fix for the boot stall caused by log replay (D-020, #1714).
