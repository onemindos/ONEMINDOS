---
pr: 1839
branch: fix/bundle-exdev
---
The signed update bundle step no longer stops with "Invalid cross-device link" in the security nightly: it hard-links the rootfs when the kernel allows it and copies it otherwise, instead of guessing from the device number (which can match across a container's bind mounts).

The QEMU battery no longer fails on boards that ship an ext4 data disk (vm-do, the cloud images) just because T4d, the data snapshot before an update, cannot run there: T4d is still reported as BLOCKED with the reason, never PASS, but it only fails the battery where the product keeps snapshots (btrfs data disks, x86_64-efi), as the new pre-registered section 7 of `test/qemu/CRITERIA.md` says.
