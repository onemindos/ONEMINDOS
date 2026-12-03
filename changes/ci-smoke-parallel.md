---
pr: pending
branch: ci/smoke-parallel
---
The image workflow's smoke now runs as four legs side by side (first boot, rollback with the printing check, power cut, boot menu lock), one VM per onemind-kvm runner, instead of one serial job: about 55-60 minutes instead of about 2 h 10 min, with exactly the same suites, commands and pass criteria. The one list of its 67 cases and the leg assignment live in test/qemu/smoke_legs.py; the unit job proves image.yml runs that list (no case missing, repeated or added, dependent cases never split, the serial job's exact commands), and the check named smoke passes only when every leg passed and the legs' results together hold every case exactly once. The power-cut results are now uploaded as evidence too.
