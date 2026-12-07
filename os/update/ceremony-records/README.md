<!-- SPDX-License-Identifier: Apache-2.0 -->
# Ceremony records (public evidence)

**What this is.** Each key ceremony leaves one folder here, `<date>/` (for example `2026-12-15/`), committed in the same PR as the new `root.json` ([CEREMONY.md](../CEREMONY.md), online step 1; rv8 F10). The transfer drive is erased after the ceremony, so this folder is where the proof is kept.

**Why it matters.** The attestation files prove that each root key was *made inside* its YubiKey and can never be copied out: Yubico's attestation CA signed the f9 certificate, and the f9 certificate signed the attestation of slot 9c. Anyone can check that later, without trusting us.

**What a folder must hold** (all public; `test/unit/test_signing_upkeep.py` fails a PR otherwise):

| File | What it is |
|---|---|
| `a.pub`, `b.pub`, `c.pub` | The three root public keys, as `create` used them |
| `a-attest.pem`, `b-attest.pem`, `c-attest.pem` | The slot 9c attestation certificate of each YubiKey |
| `a-f9.pem`, `b-f9.pem`, `c-f9.pem` | Each YubiKey's attestation (f9) certificate, issued by Yubico |
| `rauc-ca.pem`, `signer.pem` | The RAUC CA and that year's release signer certificate |
| `SHEET.md` | The sheet's public lines: date, reviewed commit, YubiKey serials, root key IDs, the `root.json` sha256, the RAUC CA and signer fingerprints and expiry |

`*-ykman.pub` may be added. With the optional Secure Boot part of the guided ceremony, `sb-PK.cer`, `sb-KEK.cer`, `sb-db.cer`, `sb-KEK-append.auth`, `sb-db-append.auth` and `sb-owner-guid.txt` are added here too (the other Secure Boot public files go to `os/secureboot/trust/`). **Never** a private key, a `.key` or `.age` file, a PIN, a PUK or a passphrase: the test refuses any file holding `PRIVATE KEY` and any `.key` or `.age` name.
