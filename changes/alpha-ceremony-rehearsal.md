---
pr: pending
branch: alpha/ceremony-rehearsal
---
Key ceremony dress rehearsal on Debian 13 before the founder runs it: the guided YubiKey ceremony walked in real mode with SoftHSM stand-ins, LUKS and exFAT loop-file sticks and a scripted typist, offline and online, and a signed test channel accepted by the box's own update client. Fixes what a non-technical person would get stuck on (ykman warnings read as serials, a root-owned fresh stick called read-only, typed mount paths, no git or python3-venv on the live image, *.pem in .gitignore dropping the attestation evidence, the Mac's old Python, Yubico's newer attestation root), adds scripts/ceremony-live-prepare.sh for the one online step on the live USB, and adds the Secure Boot owner keys (PK, KEK, db; Debian efitools) as an optional part of the same ceremony, with enrolment kept as a later separate step.
