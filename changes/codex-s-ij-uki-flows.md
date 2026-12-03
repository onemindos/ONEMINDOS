---
pr: pending
branch: codex/s-ij-uki-flows
---
Lane S, part S-IJ (D-019): on the signed-UKI route, first boot no longer writes a GRUB boot menu password that nothing reads. It tells the owner once to set a firmware admin password instead, worded by whether Secure Boot is on. The GRUB boards keep their password. New pre-registered QEMU tests U1-U5 (CRITERIA-UKIFLOWS.md, make ukiflows-test, run blocking in CI next to the Secure Boot step) check on the UKI route the boot lock, an approved owner rollback that stays on the old slot, recovery mode on a committed slot and during the one trial boot (BootNext), and a factory reset that keeps the slots. The recovery and Secure Boot READMEs say how this route differs.
