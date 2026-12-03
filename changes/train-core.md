---
pr: pending
branch: train/core
---
The core train: the core OS, security, signing and gateway fixes from the two final reviews, plus the must-fix gaps and native Debian package PRs from the queue, in one branch so they share one CI run. Each merged branch keeps its own fragment. Train fixes: the surface-parity scanner now sees the map region and import reads and the mesh Add a device call (written as calls); the PC board list keeps the audio line last with espeak-ng above it; service cards for onemind-clock-wait, onemind-machine-id, onemind-display, onemind-relay-link and onemind-wsdd2; the gateway AppArmor profile may write /data/onemind/display (the gateway unit's new ReadWritePaths); the secrets-serial first-boot amendment is section 34 of CRITERIA-FIRSTBOOT.md (the AppArmor F37 amendment is 33); the signing ceremony keeps both the age-encrypted transfer and the order "set the TUF and RAUC secrets from the drive, then wipe it".
