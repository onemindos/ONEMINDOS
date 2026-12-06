---
pr: pending
branch: alpha/deb-systemd-ways
---
Debian native first, boot path (audit ranks 8-10): the health gate is now the unit systemd's standard boot-complete.target requires (Before= and RequiredBy=), so any standard unit that should run only on a good boot can rely on the usual signal while RAUC stays the A/B decider; QEMU check F45 proves the wiring on a booted image. The other two were checked and stay custom, with the reasons in docs/quality/DEBIAN-NATIVE-AUDIT-2026-12-06.md: no systemd source can give PID 1 the box's machine id before the encrypted /data is unlocked (the signed UKI command line is the same on every box and the initrd has no systemd to import credentials), and a crypttab unlock would need three drop-ins plus the same script and would lose the one-time recovery-key re-seal the pre-registered encryption checks rely on.
