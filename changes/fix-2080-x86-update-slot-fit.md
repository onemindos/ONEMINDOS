---
pr: pending
branch: fix/2080-x86-update-slot-fit
---
Refs #2080. Check the logical root and EFI payload sizes before signing an x86 update bundle. Check against both A/B destinations and preserve the original installer limits of 10 GiB for a system slot and 512 MiB for a boot slot. Log the measured size and limit in bytes.
