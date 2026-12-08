---
pr: pending
branch: fix/installer-blank-data-no-fsck
---
Installer: no more false "onemind-data not grown" warning. The data partition ships blank (the box builds it, encrypted, at first boot), so the installer now grows the partition and only runs the ext4 check and resize when an older image really has ext4 there. Found by the first install of the signed release in the x86 lab (2026-12-07).
