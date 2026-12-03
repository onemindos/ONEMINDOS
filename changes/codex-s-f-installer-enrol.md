---
pr: pending
branch: codex/s-f-installer-enrol
---
Lane S, part S-F (D-019): the USB installer can give a PC OneMind's Secure Boot keys. When the firmware is in setup mode (a Dell after "delete all keys", a Proxmox VM with pre-enrolled-keys=0) the menu and the LAN page ask whether to enrol. It writes db (OneMind's plus the firmware maker's), then KEK, then the firmware's own revocation list, and the platform key last. It reads each write back. If anything fails it puts every key back and installs with Secure Boot off, saying why. The stick itself now boots from one signed kernel image, so a Secure Boot box can still be reinstalled or rescued. The stick carries public certificates only. New QEMU tests I6 (enrol in setup mode, then boot with Secure Boot on) and I8 (the stick boots with Secure Boot on); I7 checks the no-setup-mode path inside the normal installer run. The installer README has the Dell and Proxmox steps (UNVERIFIED on real firmware).
