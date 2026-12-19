---
pr: pending
branch: Zeus-Delacruz/t10r-owner-rollback
---
The nightly battery's recovery test T10r works with the signed-boot anti-downgrade check instead of failing against it every night. On the signed-UKI route it first proves the box refuses to go back from version 7 to version 2 without the owner's say-so (new step T10g, the boot proof listed as SB10), then writes the owner's rollback approval the way the daemon does, keeps the unchanged T10r check that version 2 commits, and checks the approval is used once and the version floor drops to 2 (new step T10m). The GRUB route runs T10r as before.
