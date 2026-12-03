---
pr: pending
branch: codex/i27-keys-tpm
---
The Security screen shows what the box's own hardware reports for its owner: the TPM's PCR 7 read through the kernel resource manager, the security keys plugged in, and whether each NVMe drive offers sanitize for the fast wipe. The image gains tpm2-tools, fido2-tools and nvme-cli, and CI proves with swtpm that a secret sealed to PCR 7 unseals and stops unsealing after PCR 7 changes.
