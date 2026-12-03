<!-- SPDX-License-Identifier: Apache-2.0 -->
# How releases sign their kernels (Lane S part S-CD, D-019)

**In plain words.** On x86 boxes the firmware starts a **UKI** (unified kernel image): one EFI file holding the
kernel, the initrd and the kernel command line. Each UKI is signed with the **db key**. A box with Secure Boot on
runs only UKIs signed by a key in its firmware's `db` list. A box with Secure Boot off runs them too, so each box
can turn Secure Boot on later without a re-install.

## Where each key lives (defaults; "Assumed, needs Zeus")

| Key | Where | Why |
|---|---|---|
| db key (signs every UKI) | GitHub environment `secureboot-signing`, main only, secrets `ONEMIND_SB_DB_KEY` and `ONEMIND_SB_DB_CERT` | Nightly security builds sign with no person present. |
| db certificate | Committed as [`trust/db.crt`](trust/README.md) | The pipeline refuses a key whose certificate is not this file. |
| PK, KEK | Offline (YubiKey slots or encrypted sticks) | They change the firmware's key lists, which is rare. |
| Microsoft's keys | Stay enrolled next to OneMind's | Graphics cards and docks need them to show a screen at power-on. |

## Which job signs what

There is **one** pipeline that builds and signs OS images: `.github/workflows/security-nightly.yml`.
`release.yml` only promotes the same bytes to another channel (founder note 18, PR #1623), so it never holds the
db key.

1. **The channel's x86_64-efi bundle, in three jobs.** A GitHub job has one environment, and the RAUC signer
   (`rauc-signing`) and the db key (`secureboot-signing`) never share one, so no job holds both:
   - **`build`** (`rauc-signing`, `build-release.sh STAGE=prepare`): builds the root with `--boot efi` and the two
     UKIs **unsigned** (`assemble.py ukis`). It hands on the staged tree and the unsigned UKIs as artifacts.
   - **`secureboot-sign`** (`secureboot-signing`, `sbrelease.py sign-ukis`): signs the two UKIs with the db key and
     checks each with `sbverify`. It holds no RAUC key and builds no bundle. On a dry run it reads no secret and
     signs with a throwaway key made in the job, so the hand-off runs on every rebuild.
   - **`bundle-x86_64-efi`** (`rauc-signing`, `build-release.sh STAGE=finish`): checks the signed UKIs against the
     committed `trust/db.crt`, puts them in the bundle, RAUC-signs it, and reads the UKIs back out of the bundle with
     `sbverify`. It keeps the public certificate as `<bundle>.db.crt`.
2. **`installer` job** (`os/assemble/release-image.sh` via `make release-image SBKEYS=...`): signs the UKIs on the
   stick's disk image. It reads them back off the disk image (the ESP fallback file and both UKIs on
   `onemind-boot-a`) and checks each with `sbverify`.
3. **The stick** (`scripts/release/installer-payload.py`, `os/boards/installer-x86_64/build.sh`): carries
   `db.crt` and the enrolment files from `trust/`, in the payload and on its FAT partition (`/secureboot/`).

Both jobs that read the db key (`secureboot-sign`, `installer`) first run `scripts/release/check-env-policy.py`. It asks GitHub whether `secureboot-signing`
deploys from `main` only, and refuses otherwise. Only then is the key written to a private temp folder (mode 600).
The folder is deleted right after the build. A dry run (no release keys) never reads the key: it signs with a
throwaway key that dies with the job.

## What the scripts refuse

The full rules, with PASS and FAIL for each, are in [`CRITERIA-RELEASE-SIGNING.md`](CRITERIA-RELEASE-SIGNING.md)
(RS1-RS11); `test/unit/test_sb_release_signing.py` checks them.

`os/assemble/sbrelease.py keys` runs before anything is signed. It refuses:
- a throwaway or short-lived certificate in a release ("throwaway", "DEV" or "TEST" in its subject, or one that
  ends within a year);
- a certificate that is not the committed `trust/db.crt`;
- a key file others can read, or a key that does not belong to the certificate;
- any extra file in the key folder;
- a real key in a rehearsal (the nightly dry run rehearses the release image with a throwaway key).

## Signing with a YubiKey instead (PKCS#11)

Put `db.uri` (one line, `pkcs11:...`, no PIN in it) next to `db.crt` instead of `db.key`. `ukify` then signs
through the OpenSSL pkcs11 engine. The tools image needs `libengine-pkcs11-openssl` for that, which it does not
have yet. This path is **UNVERIFIED**: nothing has signed through a token yet.

## Setting up the environment (Zeus, after the ceremony)

1. Create the environment `secureboot-signing`. Under "Deployment branches and tags" pick "Selected branches and
   tags" and add exactly one rule: the branch `main`. Add no reviewers, or the nightly waits for one.
2. Check it before adding any secret:
   `gh api repos/onemindos/ONEMINDOS/environments/secureboot-signing --jq .deployment_branch_policy` must show
   `"custom_branch_policies": true` and `"protected_branches": false`.
3. Add the secrets `ONEMIND_SB_DB_KEY` (the PEM key) and `ONEMIND_SB_DB_CERT` (the PEM certificate).
4. Commit the same certificate as `os/secureboot/trust/db.crt` in a reviewed PR.

## What only a real run proves (UNVERIFIED here)

- The read-back tools in the tools image (`unsquashfs` on a verity bundle, `mcopy` at a partition offset).
- That `GITHUB_TOKEN` with `actions: read` may read the environment's branch policy.
- Signing through a PKCS#11 token.
- Everything about the Dell's firmware: see `README.md` and the sizing in Lane S.
