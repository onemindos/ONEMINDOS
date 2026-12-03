---
pr: pending
branch: train/lane-s
---
Lane S, part S-B (D-019): x86_64-efi images now build the signed-UKI route by default (one signed kernel image per slot, RAUC picks the slot with firmware boot entries), and it boots with Secure Boot off too, so each box can turn Secure Boot on later without a re-install. vm, cloud, cloud-proxmox, the GPU variant and the realtime board stay on GRUB. The two routes get different RAUC compatible strings, so a GRUB box is never offered a UKI update or the reverse, and the release record names its route. The UKI command line now keeps every kernel hardening switch GRUB passes (rv7 OS-09). New QEMU tests SB8 and SB9 boot and update the UKI route with Secure Boot off and in setup mode, and the Secure Boot battery step now fails the build when a test fails. The x86 release image is refused until signed UKI releases exist (part S-CD); the nightly release says SECUREBOOT=0 for now.
