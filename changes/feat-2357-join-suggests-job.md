---
pr: pending
branch: feat/2357-join-suggests-job
---
The box's setup page reads the box's own hardware (memory, disk, graphics, a connected screen) without extra privileges and its Join choice suggests worker or leaf with the reason in plain words: below 4 GiB of memory or 64 GB of disk it suggests a leaf. The owner can pick the other one (founder standard D-047, #2357).
