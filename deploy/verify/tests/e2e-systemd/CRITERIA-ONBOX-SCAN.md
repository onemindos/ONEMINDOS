<!-- SPDX-License-Identifier: Apache-2.0 -->
# e2e-systemd: the on-box scan of an app whose shipped record is older than 7 days (pre-registered)

**Status:** PRE-REGISTERED 2026-12-13, before the harness steps that judge it (`run.sh`, section "on-box scan")
were written or run. Its sha256 is in `test/qemu/PREREGISTRATION.sha256`. Nothing here changes afterwards except
typo fixes; any other change is a new, dated section at the end. Results live in CI logs, never here.

**Serves:** issue #2399 (the on-box scan had never run end to end; the Latitude hub's scanner had no signature
files) and Market 3.0 task 3 (`core/onemind_core/appstore/boxscan.py`). **Why:** every shipped `apps/*/scan.json`
goes stale 7 days after its scan. On a box whose image is older than that, every install needs the box to scan the
app itself: resolve and copy the image (regctl), download the ClamAV signatures (freshclam) into the scan volume,
then scan the copy with no network (Trivy, ClamAV). Before this check, that path had never been proven anywhere.

## 1. Starting state and rules

- The hub is the one `run.sh` installs from the bundle (k3s, kubernetes executor, `ONEMIND_APPSTORE_SCANNER=auto`).
  The app is `E2E_APP` (default ntfy).
- **The image is older than 7 days.** The hub's copy of `apps/<app>/scan.json` keeps every field, and only its
  `scanned_at` is set to 8 days before the check. The repository record is not touched.
- **Signatures, once per run, verified.** Before the hub starts, the runner obtains `main.cvd`, `daily.cvd` and
  `bytecode.cvd` once (from `E2E_CLAMAV_CACHE` when it holds them, else freshclam from the ClamAV CDN with the
  scanner's pinned image, at most 3 tries). Each file must pass `sigtool --info` with `Verification OK` (the ClamAV
  signing key) in that same pinned image, and its sha256 is recorded. A file that fails is discarded and fetched
  again; a run where the three cannot be verified is a FAIL of OS1, never a skip.
- The files are served read-only over plain HTTP by a mirror container on the test network, and the hub's gateway
  gets `ONEMIND_APPSTORE_CLAMAV_MIRROR=http://<mirror address>:8080`. On the box, freshclam downloads from the
  mirror (`PrivateMirror`) and checks the ClamAV signing key again on every file, as it does from the CDN.
- Trivy's databases and the app's image still come from the internet registries, exactly as on a real box.
- A step that cannot run because the environment is missing something (no Docker, no network) is a FAIL with the
  reason, never a PASS.

## 2. Checks

| ID | Check | PASS if | FAIL if |
|---|---|---|---|
| OS1 | Verified signatures for the run | `main.cvd`, `daily.cvd` and `bytecode.cvd` each print `Verification OK` under `sigtool --info` in the scanner's pinned ClamAV image, and their sha256 are recorded | Any of the three missing or not verified after the tries |
| OS2 | The hub has a stale record and a mirror | The hub's `apps/<app>/scan.json` says `result` `pass` with `scanned_at` more than 7 days ago, and the gateway answers `/healthz` after its restart with the mirror setting | Otherwise |
| OS3 | The install goes through the on-box scan | The owner's `app.install` request and approval end with the action `succeeded` (the existing e2e check, unchanged), and the hub's audit log has an `app.scanned` line for the app with `result` `pass` written after OS2 | No such line, a refusal, or another end state |
| OS4 | freshclam filled the real database folder | In the scan volume of namespace `onemind-scan` (claim `trivy-cache`, folder `clamav`, read on the hub's disk), `main.cvd`, `daily.cvd` and `bytecode.cvd` exist and each has exactly the sha256 recorded in OS1, and `freshclam.dat` exists | A file missing, or any sha256 different |
| OS5 | The signatures came over the network, from the mirror | The mirror's access log has a `GET` answered `200` for each of `/main.cvd`, `/daily.cvd` and `/bytecode.cvd` | Any of the three not requested, or not answered 200 |
| OS6 | The stored scan is a finished ClamAV and Trivy scan | The hub's database (`appstore_image_scans`) has a row with `result` `pass` for every image the app pins, scanned after OS2, and each row's `entry.clamav` has `infected` 0 and `signatures` of the form `clamav-<engine>-<N>` with N greater than 0 (ClamAV loaded signatures; the only database folder the offline scan reads is the one OS4 checked) | A pinned image without such a row, a row with another result, or no loaded signatures |
| OS7 | The app runs | The existing check `<app> becomes Available in k3s` passes after OS3 | It does not |

All of OS1 to OS7 must pass for the on-box scan path to count as proven in that run.

## 3. Amendment 2026-12-13 (before any run of OS1-OS7): the scan starts from nothing

Written after the criteria above and before the harness ran once. Why: `verify.sh` installs the same app earlier in
the run. When the shipped record is stale, that install can already scan on the box and store a fresh row for the
app's digests (and fill the signature folder), and the owner's install would then reuse it without scanning. OS3 to
OS6 would then judge a scan that did not happen in the step. No criterion in section 2 changes.

Added to the starting state of section 1, done in one stop of the gateway, before OS2 is judged:
- every `appstore_image_scans` row for a digest the app pins is deleted from the hub's database;
- the `clamav` folder of the scan volume (claim `trivy-cache`) is removed, so only this step's freshclam can fill it;
- the gateway starts again, so no signature update time from before is remembered.

## 4. Amendment 2026-12-13 (after the first run, run 49163443894): where OS4 reads the volume

Written after the first run, and named as such. In that run OS1, OS2, OS3, OS5, OS6 and OS7 passed and OS4 failed:
the harness looked for the volume under a fixed path (`/var/lib/rancher/k3s/storage/*_onemind-scan_trivy-cache`)
on the hub and found nothing. That is a harness bug (section 1: one re-run allowed). The section 3 reset used the
same fixed path, so in that run it removed no folder. The scan volume is a k3s local-path volume: a folder on
whichever machine (hub or node) ran the first pod that used it. "Read on the hub's disk" in OS4 therefore means
**read on the disk of the machine the volume's PersistentVolume names** (its node affinity and its path). OS4's
PASS and FAIL text is otherwise unchanged. Section 3's folder removal applies to that same folder.
