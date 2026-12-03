<!-- SPDX-License-Identifier: Apache-2.0 -->
# Criteria: release and nightly pipelines sign real UKIs (Lane S part S-CD, D-019)

**Written before the code and tests of part S-CD.** These are the rules the unit tests in
`test/unit/test_sb_release_signing.py` check (each test names its RS id). A boot test or real hardware proves the
rest, listed at the end as UNVERIFIED. Why: from Lane S on, x86_64-efi releases run on the signed-UKI route. The
db key signs every kernel that every OneMind box will trust, so the scripts must refuse every wrong key, and CI
must never hand that key to a branch other than `main`.

| ID | Rule | PASS if | FAIL if |
|---|---|---|---|
| RS1 | A release takes only the ceremony's db key | `sbrelease.py keys --mode release` prints the key to sign with when the folder holds `db.crt` + `db.key` (mode 600, the key of that certificate), the certificate is long-lived, has no "throwaway", "DEV" or "TEST" in its subject, and is byte for byte the pinned `os/secureboot/trust/db.crt` | It accepts a throwaway subject, a certificate that ends within 365 days, one that is not the pin, a missing pin, a key others can read, a key that is not the certificate's, an extra file, both or neither of `db.key` and `db.uri`, or a `db.crt` holding a private key |
| RS2 | A token key never leaks its PIN | `db.uri` must be one `pkcs11:` line with no spaces and no `pin-value=` | It accepts a second line, another scheme, or a URI carrying a PIN |
| RS3 | Nothing from a key file is printed | No refusal prints a byte of `db.key` | Any output holds the key's content |
| RS4 | A rehearsal never holds a real key | `--mode rehearsal` takes only a certificate whose subject says throwaway; `sbrelease.py throwaway` makes exactly such a key (30 days, key mode 600), and `--mode release` refuses it | A rehearsal accepts a real-looking key, or release mode accepts a throwaway |
| RS5 | Read-back finds the signed files | `verify-disk` reads the GPT of the image, takes the ESP fallback file and both UKIs from `onemind-boot-a`, runs `sbverify --cert db.crt` on each, and needs the fallback to be slot A's UKI. `verify-bundle` takes both UKIs from the bundle's `efi.vfat` and verifies each | A missing partition, a missing file, a file `sbverify` rejects, or a fallback that differs from UKI A passes |
| RS6 | The release image signs or refuses | `release-image.sh` with `SECUREBOOT=1` refuses without `SBDIR`, with `SBDIR` = `TRUSTDIR`, or with a key RS1 refuses, before the assembler runs. With good keys it passes `--sb-key`/`--sb-cert` to the assembler, verifies the disk (RS5), and keeps `db.crt` next to the image. A failed read-back or a tree that is not `bootloader=efi` removes the image. `SECUREBOOT=0` with `SBDIR` is refused. The assembler is never given a RAUC `--cert`/`--key` | Any of these passes the other way |
| RS7 | The channel bundle signs or refuses | `build-release.sh` follows the board's route (`boot:`; `SECUREBOOT` overrides). On the UKI route: a release without `SBDIR` is refused, `SBDIR` on a dry run is refused, `SBDIR` on a GRUB build is refused, all before anything is built. The tree is built with `--boot efi`, the bundle with `--sb-key --sb-cert --work`, the bundle's UKIs are read back (RS5) and the bundle is removed if they fail, and `<bundle>.db.crt` is kept. A dry run signs with a throwaway key made in its own temp folder | Any refusal comes after a build step, or the route is not passed through |
| RS8 | Only `main` can read the db key | In `.github/workflows/`, only `security-nightly.yml` names `ONEMIND_SB_DB_KEY`/`ONEMIND_SB_DB_CERT`; each job that does declares `environment: secureboot-signing`; in that job a step runs `check-env-policy.py --env secureboot-signing --branch main` before the step that reads the secrets; that step runs only on a publishing run (build) or in release mode (installer); a step with `if: always()` removes the key folder. `release.yml` never names the secrets | Any other workflow or job names them, the check comes after, or the read is not gated |
| RS9 | The branch-policy check refuses anything but main-only | `check-env-policy.py` passes only when the run is on `refs/heads/main`, the environment answer has the right name, `protected_branches` is false, `custom_branch_policies` is true, and the rule list is exactly one branch rule named `main` | Another ref, no policy, protected-branches mode, a pattern, a second rule, a tag rule, or a wrong environment name passes |
| RS10 | The stick carries the public Secure Boot files | `installer-payload.py`, for a release record with `"boot_route": "efi"`, needs `--secureboot-dir` (empty), needs `<bundle>.db.crt` to be the pinned certificate, and copies `db.crt` plus the enrolment files committed next to it. A dev record or a GRUB-route record copies nothing. `installer-x86_64/build.sh` takes only the listed public names and refuses a file holding a private key | A record's certificate that differs from the pin is copied, or a private key reaches the stick |

**Not covered here (UNVERIFIED until a CI run or real hardware):**
- `sbsign`, `ukify`, `sbverify`, `mcopy` at a partition offset and `unsquashfs` on a real verity bundle, inside the tools image (CI's KVM battery and the security nightly run them).
- That `GITHUB_TOKEN` with `actions: read` may read an environment's branch policy.
- Signing through a PKCS#11 token (the tools image has no `libengine-pkcs11-openssl` yet).
- That a box on the signed-UKI route takes the release bundle (SB5-SB8 do this with throwaway keys only).
- Every Dell and Proxmox firmware detail.
