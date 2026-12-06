<!-- SPDX-License-Identifier: Apache-2.0 -->
# Key ceremony runbook: the order of the day (first signed release)

**What this is.** The one-page order of the whole job, from preparation to the first signed update on the Dell, after reviewer 8's outline (rv8 §5). It names each step; the commands and checks are in the **single source**: [CEREMONY.md](CEREMONY.md#rehearsal-checklist) ("Rehearsal checklist") and [CEREMONY-CHECKLIST.md](CEREMONY-CHECKLIST.md) part Y (Y0 to Y17) and part C. If this page and those differ, they win. **How to run it:** `python3 scripts/ceremony-guide.py --yubikey` on the offline PC walks steps 2 to 10 (part Y, Y0 to Y9) and `--yubikey --online <drive>` on the online computer walks step 11 (Y10 to Y13); see CEREMONY-CHECKLIST.md part Y. The printed checklist stays the paper record. [STEP5-SIGNED-UPDATE.md](STEP5-SIGNED-UPDATE.md) is superseded. You (Zeus) run every step; no agent sees a PIN, a passphrase or a private key.

**Words.** *Offline PC*: a spare x86 laptop booted from a Debian live USB, never networked. *Transfer drive*: the exFAT stick that carries files between it and the online computer; private files on it are only ever `age`-encrypted, so the online computer can be the Mac (rv8 F9). *RAUC CA*: the certificate every box trusts for bundles (`/etc/rauc/keyring.pem`); *signer*: the yearly key the nightly signs bundles with, issued by the CA.

1. **Before (online).**
   - The rv8 fixes for F1, F3, F4 and F5 are merged; record the reviewed commit (Y-sheet header).
   - Download the Debian live ISO and check it. On the live laptop, while online, run `sh scripts/ceremony-live-prepare.sh <commit>` once: it installs the tools (the live image lacks git and python3-venv), fetches the reviewed commit, the pinned Python wheels and Yubico's PIV attestation CAs (old root + new root for firmware 5.7.4+), prints the CA file's sha256 to compare with the paper, and writes `~/onemind-ceremony.sh`. Then the network goes off for good. *Pre-staging all of it on a stick so the offline PC never connects (rv8 F18) is still open.*
   - Make the exFAT transfer drive (the Mac can). Make the two LUKS CA sticks on the Debian laptop (Disks app; a Mac cannot make LUKS). Install `age` on the online computer (`brew install age` on the Mac) and a Python 3.12 venv with the pinned tools (`uv`; macOS's own python3 is 3.9).
   - Print CEREMONY-CHECKLIST part Y.
2. **Boot the offline PC** from the live USB; network off. `umask 077`, unset the env secrets. Check `date -u` against a phone (Y3).
3. **Rehearse** (Y0): `rehearse-tokens` and `scripts/rauc-ca.sh rehearse <new dir>` must print `REHEARSAL PASSED`.
4. **The trial** (CEREMONY.md step 2, Y1) on a spare or, with no spare, on one of the three production keys, then reset it; nothing from the trial is kept.
5. **Prepare A, B and C** (Y2): new PIN, new PUK, management key `--generate --protect`, slot 9c empty. PINs and PUKs on paper for the envelope.
6. **`yubikey-key` for A, B and C**, one at a time (Y4). Each must say `attestation OK`. Write the serials and key IDs on paper.
7. **`online-keys`, `create security 2 A B c.pub`, `check 2 3`** (Y5 to Y7). Copy the sha256 onto the sheet.
8. **Test-sign with C** (Y7b): `tuf-bootstrap-root.sh test-sign` with B and C into a scratch directory, destroyed by the command.
9. **RAUC CA and this year's signer** (Y7c): `scripts/rauc-ca.sh ca`, then `signer`. Copy the fingerprints onto the sheet. The CA key goes onto the two CA sticks, kept apart; never online.
10. **Copy to the transfer drive** (Y8): `root.json`, `1.root.json`, the pubs and attestations, `rauc-ca.pem`, `signer.pem` (public); the 3 online keys and `signer.key` (private, only as `age -p` files). Then shred (Y9) and power off.
11. **On the online computer** (Y10 to Y13):
    - check the sha256 values against the sheet, and run `check` again on this network-synced clock: about 365 days left (rv8 F19);
    - open the root PR with the public evidence under `os/update/ceremony-records/<date>/` (rv8 F10), plus `os/update/rauc-signer.pem` and `rauc-ca.pem` (rv8 F13);
    - create the environments `tuf-signing` and `rauc-signing` (`main` only) and verify each with `gh api`;
    - `gh secret set` the TUF secrets in `tuf-signing` and the RAUC secrets in `rauc-signing` (`ONEMIND_RAUC_KEYRING_CERT` = the CA);
    - `age -d … | gh secret set …` for each private file, TUF and RAUC; only then delete the `.age` files and erase the drive (the signer key is on it: set the RAUC secrets first).
12. **After merge** (Y14, Y15, Y17; CEREMONY.md online steps 4 to 8):
    - a dry run on `main` (I1 to I5 green);
    - set `ONEMIND_SECURITY_PUBLISH=true`, then run `force_rebuild` with `dry_run=false`;
    - check the release and installer fingerprints against the paper;
    - flash the Dell, publish the next build, approve the update, then roll back.
13. **Store** the YubiKeys in 3 places and the PINs elsewhere; seal the succession note (Y16). Calendar: root renewal (part B) and signer renewal (part C), each 90 days before expiry.

**Not covered yet (rv8 findings left open):** F2 (release.yml cannot publish an OS image; the signed image is the security-nightly installer, now attached to its `os-security-<v>` release with signed checksums), F6 and F7 (Secure Boot keys), F8 (newer YubiKey attestation chains), F15, F18 (see step 1).
