<!-- SPDX-License-Identifier: Apache-2.0 -->
# Secure Boot trust files (public only)

**What goes here.** The public half of OneMind's Secure Boot keys, committed by a reviewed PR after the key
ceremony. Nothing here is secret. **Never put a private key in this folder.**

| File | What it is | Who reads it |
|---|---|---|
| `db.crt` | The db certificate. Firmware with this certificate in its `db` list runs OneMind's signed kernels (UKIs). | `os/assemble/sbrelease.py` refuses to sign a release with any other key. `scripts/release/installer-payload.py` puts it on the installer stick. |
| `PK.crt`, `KEK.crt` | The platform key and key-exchange key certificates (the keys stay offline). | The installer stick, for an owner who enrols by hand. |
| `PK.esl`, `KEK.esl`, `db.esl` | EFI signature lists made from the certificates. | The installer stick (some BIOS key menus import `.esl`). |
| `PK.auth`, `KEK.auth`, `db.auth` | The same lists, signed by the offline PK or KEK, as firmware in setup mode needs them. | The installer stick, and later the installer's key enrolment (Lane S part S-F). |

**Why `db.crt` is pinned here.** The release and nightly pipelines take the db *key* from the GitHub environment
`secureboot-signing` (main only). A key in that environment could be swapped by anyone with admin rights. So the
pipeline also checks that the key's certificate is exactly this committed file. A swapped key then fails the build
instead of signing kernels that boxes would trust.

**Until the ceremony.** This folder holds only this README. A dry run signs with a throwaway key and needs nothing
here. A publishing run of the signed-UKI route (x86_64-efi) stops with "not committed" until `db.crt` is here.

How the files are made and where the keys live: [`../RELEASE-SIGNING.md`](../RELEASE-SIGNING.md).
