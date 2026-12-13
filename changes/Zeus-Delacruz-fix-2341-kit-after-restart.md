---
pr: pending
branch: Zeus-Delacruz/fix-2341-kit-after-restart
---
A hub that restarts (a power cut, a reset) before its first owner finishes setup no longer has to be reinstalled: a new boot step asks the TPM for a fresh disk recovery key while setup is unfinished and hands it to the gateway, so the setup kit carries a key that opens the disk (#2341).
