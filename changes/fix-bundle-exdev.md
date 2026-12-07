---
pr: pending
branch: fix/bundle-exdev
---
The signed update bundle step no longer stops with "Invalid cross-device link" in the security nightly: it hard-links the rootfs when the kernel allows it and copies it otherwise, instead of guessing from the device number (which can match across a container's bind mounts).
