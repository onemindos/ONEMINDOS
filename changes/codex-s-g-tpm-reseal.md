---
pr: pending
branch: codex/s-g-tpm-reseal
---
Lane S part S-G: after a BIOS update, a dbx update or Secure Boot turned on or off, a box with a TPM asks for the data disk's recovery key once, opens the disk and re-seals the TPM to the new state, so it unlocks by itself again from the next start. The re-seal lands in the audit log once (storage.tpm_resealed), and `data-encrypt reseal` does the same at the box console after a planned firmware change. The security screen and `onemind status` now say plainly what the encryption protects in the box's current state: with Secure Boot off a disk taken out of the box, with Secure Boot on a stolen box too. os/secureboot/README.md has the design and open questions for the signed PCR 11 policy (not built, UNVERIFIED).
