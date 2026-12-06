---
pr: pending
branch: alpha/debian-native-audit
---
Debian-native audit (job 58, docs only): docs/quality/DEBIAN-NATIVE-AUDIT-2026-12-06.md checks 83 OS-level areas of OneMind OS against what Debian 13 trixie ships (packages and systemd 257 features, versions from Debian's archive index). 53 already use the Debian package or systemd feature, 15 stay custom for a stated reason (read-only root, A/B updates, a founder decision), 4 are clear switches (system users through sysusers.d, the clock wait through Debian's chrony-wait unit, the screen QR from qrencode, explicit LLMNR and mDNS off in resolved) and 11 need a short investigation first (the gateway on Debian python3, growing /data with systemd-repart, restic from Debian, the machine id as a systemd credential, unlocking /data through crypttab, and others). No code or package list changes.
