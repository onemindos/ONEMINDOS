---
pr: pending
branch: codex/s-k-battery-uki
---
Lane S, part S-K (D-019): the main QEMU battery now runs on the signed-UKI route that x86_64-efi ships. The test fixtures follow the board's boot route and write it into a boot-route file. One small reader (test/qemu/slotstate.py) gets the slot state from grubenv on GRUB or from the firmware boot entries on the UKI route, read the same way the health gate reads them, so T1 to T11, TD1 to TD3, first boot, rollback and power cut run unchanged on both routes. Where the routes really differ (the firmware gives a new slot one trial boot, GRUB gives three), the pre-registered criteria say so: T6, T7, T9, TD2 and TD3 have a UKI-route column. New tests ES1 to ES3 boot encrypted data with Secure Boot on (throwaway keys) and a software TPM, then turn Secure Boot off and check that the box asks for the recovery key. GRUB stays tested through the boot menu lock (SECUREBOOT=0 fixtures), the vm-do battery and the Ubuntu-leg nightly.
