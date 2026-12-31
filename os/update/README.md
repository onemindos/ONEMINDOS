# OS security pipeline (`os/update/`)

This directory is the CI side of poc-v0 §10.1. Every night CI asks one question: "does Debian have a security fix the OneMind image lacks?" If it does, CI rebuilds the image from a newer frozen copy of the Debian archive, scans and tests the result, signs it, and offers it on the **security channel**.

On the box, `onemindd` installs from that channel by the owner's policy (BD-09: automatic by default), and the RAUC health gate rolls back anything that does not come up healthy.

Why it works this way: the image's root filesystem is read-only, so packages are never upgraded in place on a box. OneMind applies Debian's own default policy ("security updates install automatically, new features do not") **at build time**, and ships the result as a signed A/B update.

The interface between this pipeline and the updater is **[CHANNEL.md](CHANNEL.md)**.

## Pipeline (`.github/workflows/security-nightly.yml`)

| Job | Does | Code |
|---|---|---|
| `first-checks` | The checks that need no key, on one machine. Steps named `update-unit: …`: unit tests for everything here (also on every PR touching `os/update/`). Steps named `check: …`: package list of the **last published** build (channel assets `current-<board>.*`), or of a fresh rootfs build when nothing is published yet | `tests/` |
| `rauc-keys` (beside `first-checks`) | Environment `rauc-signing`. Are the RAUC release keys usable: signer present, `ONEMIND_RAUC_KEYRING_CERT` is the CA and not the signer, the signer chains to it with 30+ days left (warns at 60). Its verdict feeds `decide`'s switch | `check-rauc-keys.sh` |
| `decide` | Debian security tracker JSON → per-board report; choose a newer snapshot.debian.org timestamp that carries the fixes; publish switch | `check-security.py`, `pick-snapshot.py` |
| `build-rootfs` | The x86_64-efi rootfs from the commit plus the generated snapshot change, built once. `build` and every battery leg fetch this one file and check its SHA-256 before use. No environment, no secret | `test/qemu/built-once.py`, `test/qemu/fetch-build` |
| `build` (tier 1 only: x86_64-efi. Since 2026-12-08, founder decision, every other board is tier 2: vm, vm-do, the cloud images, rpi5, jetson-orin and the GPU and realtime variants are built weekly and on demand by `boards-weekly.yml` and are never part of a release. ARM64 has jobs of its own, below) | The rootfs from `build-rootfs`, checksum checked before and after the image is staged from it; post-build check; OpenVEX from the tracker; SBOM (syft); CVE scan (Trivy v0.76.2 with the VEX); ClamAV with fresh signatures; scan gate; signed RAUC bundle | `scan-rootfs.sh`, `debian-vex.py`, `scan-gate.py`, `build-release.sh` |
| `battery-x86_64-efi` | QEMU battery through `battery.yml` as three legs side by side: `updates` (T0–T4 with T4d, T4v, T11 and the network-share cases TN0–TN2), `stale-ready` (T5, T5v) and `datafail` (TD1–TD3). Each leg makes its test disk from `build-rootfs`'s rootfs. A leg that is not green stops `tuf` and `publish` | `RELEASE_LEGS` in `test/qemu/battery_legs.py`, `test/qemu/CRITERIA.md` section 13 |
| `build-arm64-efi`, `battery-arm64-efi` | ARM64 with every release run, apart from x86: the same rootfs, scan and gate as `build`, then a bundle signed by a throwaway CA and marked `dry_run` (artifact `arm64-efi-bundle`), and T0–T1 plus the first boot with a real A/B update. No key, no environment, nothing published. No other job needs these two, so a red one never holds back an x86 build. It does turn the run red, and `scripts/release/promote.py` promotes only a run that is green as a whole | `build-release.sh`, `RELEASED_APART` in `scripts/ci-tier2-boards.py` |
| `installer` | The USB installer stick (I1-I5). Release-signed build: the `x86_64-efi` image with the release CA (the bundle's public `keyring.pem`) as its keyring, no key used, so a box installed from it takes every later release ([UPDATES.md](../boards/installer-x86_64/UPDATES.md)). The image's keyring (read back from the assembled tree) must accept this run's bundle (`rauc info`) and its packages must equal the signed build's. Dry run: the dev stick, built like image.yml's, plus a rehearsal of the release image with the dry run's public throwaway keyring. Reads no secret; not a publishing gate | `scripts/release/installer-payload.py`, `os/assemble/release-image.sh`, `scripts/release/check-release-image.sh` |
| `tuf` | TUF targets/snapshot/timestamp on top of the published channel; a python-tuf client then verifies every new file. The downloaded channel metadata is verified against the committed root first (never re-signed blind), an existing channel must download completely (restarting at version 1 would freeze every box), and only throwaway-key runs may list `dry_run` bundles (`--allow-dry-run`) | `tuf-repo.py` |
| `publish` | Only when the switch is on (below). Tags the exact source, creates release `os-security-<version>`, updates the rolling release `os-channel-security` (targets first, `timestamp.json` last) | — |
| `installer-sign`, `installer-attach` | Publishing runs only, after `publish`: sign the release stick's checksums with the RAUC signer (environment `rauc-signing`), then attach the stick, its CA and the signed sums to `os-security-<version>` (rv8 F17) | `scripts/release/installer-sums.sh` |
| `timestamp` (every 3 hours, best effort) | Re-signs `timestamp.json` (1-day expiry), and `snapshot`/`targets` near expiry; puts a newly committed root (`<N>.root.json`) on the channel without a rebuild (rv8 F14) | `tuf-repo.py refresh`, `add-root` |
| `root-expiry` | Red 60 days before the committed TUF root, RAUC signer or RAUC CA expires (rv8 F13) | `root-expiry.py`, `cert-expiry.sh` |

**Why the first checks share a machine (WO-143).** Every job waits in line for a machine of its own, also a job that works for ten seconds. On December 25, 2026 four short jobs ran one after another before the build, and it was queued 29 minutes 41 seconds after the start; about 25 of those minutes were waiting. So the checks that need no key are steps of one job, and the build waits in line twice before it is queued (`first-checks` with `rauc-keys` beside it, then `decide`) instead of four times. `rauc-keys` and `decide` stay jobs of their own because each names a different signing environment, and a job can have only one: joining them would hand a key's environment to steps that do not need it. `decide` needs both, so a failed check still means nothing is built, signed or published. `root-expiry` is apart because no job waits for it.

**Triggers and permissions:**
- **Triggers:** cron nightly at 02:23 UTC, plus timestamp renewals every 3 hours, best effort.
- **Queue:** Renewals, builds and promotions share the `security-channel` queue. They run one at a time, with room for up to 100 waiting runs so a new run does not replace a waiting renewal.
- **`workflow_dispatch` inputs:**
  - `force_rebuild`: build even when no new fix was found.
  - `dry_run`: default **true** for manual runs.
- **Permissions:** `contents: read` everywhere, except `publish` and `timestamp`, which need `contents: write` to upload release assets and push the tag.

**The gate fails the board, and so blocks publishing, when:**
- ClamAV finds anything, or did not run;
- Trivy reports a **CRITICAL** finding whose Debian fix the image does not carry.

**The gate reports without failing:**
- other fixable findings;
- sources still behind an archive fix (from the post-build check);
- files ClamAV could not open.

### Reproducible from the commit

- The only input that changes between nights is the snapshot timestamp.
- `pick-snapshot.py apply --snapshot <TS>` writes it into `os/rootfs/debian.args` and `os/versions.lock.yaml` (the "generated change").
- Every job (`build`, `battery`, `publish`) applies the same value to the same commit.
- `publish` commits that change and pushes it as the tag `os-security-<version>`. So "what was built" is always a commit, and `git checkout os-security-<version> && make rootfs` rebuilds it.
- Tagging the change does not update `main`, so a maintainer must also merge it there. The nightly `check` reads the last *published* package list, so an unmerged bump does not trigger the same rebuild again.

## Keys, the publish switch, and dry runs

These are founder decisions ([CHANNEL.md §6–7](CHANNEL.md)). The pipeline names the secrets and never creates a production key (brief 30 SB-10, B4.6).

| Repository setting | Kind | Purpose |
|---|---|---|
| `ONEMIND_RAUC_SIGNING_KEY` | secret of the Environment `rauc-signing` (`main` only; rv8 F3) | PEM private key that signs RAUC bundles (K-RAUC-SIGN; certificate with keyUsage digitalSignature, `os/assemble/signer.ext`) |
| `ONEMIND_RAUC_SIGNING_CERT` | secret of `rauc-signing` | Its certificate (PEM), issued by the CA, 1 year |
| `ONEMIND_RAUC_KEYRING_CERT` | secret of `rauc-signing` (public content), **required to publish** | The RAUC CA certificate the image trusts (`/etc/rauc/keyring.pem`, K-RAUC-CA). Never the signer: `rauc-keys`/`decide` and `build-release.sh` refuse it (rv8 F4, `check-rauc-keys.sh`) |
| `ONEMIND_TUF_TARGETS_KEY` / `_SNAPSHOT_KEY` / `_TIMESTAMP_KEY` | secrets of the Environment `tuf-signing` (`main` only; D-010) | ed25519 PKCS#8 PEM private keys of the online TUF roles (K-TUF-ONLINE) |
| `ONEMIND_TUF_ROOT_KEY` | — | **Deliberately not used.** The root signs offline (K-ROOT, 2-of-3). CI never holds it |
| `ONEMIND_SECURITY_PUBLISH` | variable | `true` turns publishing on |

**Publishing happens only when all of these hold:**
- the RAUC and online TUF secrets exist, and the RAUC keyring is the CA the signer chains to, with 30+ days left;
- `os/rootfs/layers/base/usr/lib/onemind/tuf/security/root.json` is committed;
- the variable is `true`;
- the run is not a `dry_run` dispatch.

**Otherwise the run is a dry run:**
- Bundles are signed by a throwaway CA made inside the build container, and TUF metadata by a throwaway root and keys made inside the `tuf` job. Both are deleted when the step ends.
- Results stay as workflow artifacts (`release-<board>`, `tuf-security-metadata`, `decide`).
- Nothing is uploaded to a release.

**The TUF keys live in the Environment `tuf-signing`** (D-010), restricted to `main`; the jobs that read them declare it, and `test/unit/test_tuf_secrets.py` fails if anything else does. A required reviewer on that environment would stop the nightly automation, so there is none. The RAUC secrets live the same way in the Environment `rauc-signing` (`main` only, no reviewer), declared only by `rauc-keys`, `build` and `installer-sign` (same test). They are made by `scripts/rauc-ca.sh` at the ceremony (CEREMONY.md).

**Bootstrapping the root (offline, once per channel).** The full runbook is [CEREMONY.md](CEREMONY.md); print [CEREMONY-CHECKLIST.md](CEREMONY-CHECKLIST.md).
1. Practise first: `scripts/tuf-bootstrap-root.sh rehearse <dir>` (a VM or container with networking off). It does the whole 2-of-3 ceremony on throwaway keys.
2. At the ceremony: `root-key` once per holder (a passphrase-protected key on each encrypted stick), `online-keys`, then `create <dir> security 2 <holder-a>/root.key <holder-b>/root.key <holder-c>.pub -- targets.pub snapshot.pub timestamp.pub`, then `check <dir> 2 3`.
3. Commit `<dir>/root.json` as `os/rootfs/layers/base/usr/lib/onemind/tuf/security/root.json`.
4. Store the three online private keys as secrets of the GitHub Environment `tuf-signing` (only `main` may deploy to it, no required reviewer), as in [CEREMONY.md](CEREMONY.md) step 9.

The script refuses to run in CI. Root keys can also live on hardware tokens (a YubiKey, or any PKCS#11 device; ECDSA P-256, made on the device so it never leaves it): `tuf-repo.py` signs through `securesystemslib`'s `HSMSigner` for a key given as `hsm:<id>?label=<token>`, with the module from `$PYKCS11LIB` and the PIN typed at a prompt. `scripts/tuf-bootstrap-root.sh token-pub` exports a token's public key and `rotate-root` moves a channel's root from the sticks onto the tokens (new `<N+1>.root.json`, signed by 2 old and 2 new keys); rehearse it with `rehearse-rotate`. The runbook is [CEREMONY.md](CEREMONY.md#rotate-the-root-onto-hardware-keys-rel-02-272); CI tests it with SoftHSM (`tests/test_tuf_hsm.py`), real devices are the founder's trial.

## Staged rollout: 10% → 50% → 100%

A release can go to a small share of boxes first ([CHANNEL.md §5.1](CHANNEL.md)). Each box decides for itself from a hash of its own machine id and the version; nothing reports back. The percent is signed into `targets.json`, so only the online targets key can change it. The owner of a box can always install a held release at once.

**Default:** 100%. Every new build goes to every box at once, as before, until you choose otherwise.

**Scheduled builds publish paused** (since 2026-12-13): the nightly run has no inputs, so its new release reaches no box until it has passed the R530 proof and someone resumes it (a dispatch with `rollout_version` and `rollout_paused` unticked). A build you dispatch yourself keeps the `rollout_paused` you choose.

**A rollout, step by step** (Actions → security-nightly → Run workflow, on `main`, `dry_run` unticked):

1. **Start at 10%.** Either set the repository variable `ONEMIND_ROLLOUT_PERCENT = 10` (every scheduled nightly then starts at 10%), or run the workflow once with `force_rebuild` ticked and `rollout_percent = 10`. Note the version in the run summary (for example `0.1.20261207022301`).
2. **Watch.** Wait as long as you like. Read your own boxes, owner reports, and issues.
3. **Widen to 50%.** Run the workflow with `rollout_version = 0.1.20261207022301` and `rollout_percent = 50`. It builds nothing. The `timestamp` job re-signs the channel metadata over the same files and uploads it.
4. **Widen to 100%.** The same, with `rollout_percent = 100`. Boxes in the 10% and 50% waves already have it. The rest see it on their next check (hourly): offered to the owner (the default, policy notify), or installed in the maintenance window where the owner chose automatic updates.

**Pause:** run with `rollout_version` and `rollout_paused` ticked (leave `rollout_percent` empty to keep the percent). Boxes not yet updated wait; updated boxes keep it. **Resume:** the same run with `rollout_paused` unticked. A bad release is then fixed forward: publish the next build, which has a higher version.

**Security fix:** publish at 100% (the default). If `ONEMIND_ROLLOUT_PERCENT` is set lower, run the build with `rollout_percent = 100`.

**The stable channel:** `release.yml` promotes at 100%. To stage a promotion, run security-nightly with `rollout_channel = stable` and the version right after promoting.

Locally (or offline), the same command: `tuf-repo.py rollout --repo <channel dir> --root <root.json> --version <v> --percent 50 --targets-key ... --snapshot-key ... --timestamp-key ...`, then `tuf-repo.py verify`, then upload `targets.json`, `snapshot.json` and `timestamp.json` in that order.

**Moving the hosting:** see [CHANNEL.md §7](CHANNEL.md). Any static host that serves the flat files works. Change `url` in `channel.json` and `os/rootfs/layers/base/etc/onemind/update.conf`, and keep the old URL serving for a release cycle.

## Running it locally

For Mac prerequisites, isolated native unit tests, and the Docker Desktop / Docker-inside-Lima choices, follow [the Mac developer loop](../../docs/learning/mac-dev-loop.md). Run the image assembly and release commands below in a Linux build environment (for example, the Lima guest); the TUF tests use their own pinned dependencies as shown.

```sh
# unit tests (stdlib), then the TUF tests with the pinned python-tuf
python3 -I -m unittest discover -s os/update/tests -p 'test_*.py'
python3 -m venv V && V/bin/pip install --require-hashes --only-binary :all: -r os/update/requirements-tuf.txt
V/bin/python -I -m unittest discover -s os/update/tests -p 'test_tuf_repo.py'

# what does the current image lack?
curl -fsSL -o tracker.json https://security-tracker.debian.org/tracker/data/json
make rootfs BOARD=arm64-efi && tar -xf out/rootfs-debian-arm64-efi.tar usr/lib/onemind/packages.txt var/lib/dpkg/status
python3 -I os/update/check-security.py --packages usr/lib/onemind/packages.txt --status var/lib/dpkg/status --tracker tracker.json
python3 -I os/update/pick-snapshot.py pick --report check.json --archs arm64

# scan, sign (throwaway CA), TUF (throwaway keys), verify
os/update/fetch-tools.sh ~/bin && TRACKER=tracker.json BIN=~/bin os/update/scan-rootfs.sh <rootfs-dir> arm64-efi rel onemind-arm64-efi-<v>
docker run --rm -v $PWD:/src:ro -v $PWD/out:/out -v $PWD/rel:/rel -e BOARD=arm64-efi -e VERSION=<v> -e SNAPSHOT=<ts> \
  -e ROOTFS=/out/rootfs-debian-arm64-efi.tar onemind-tools:arm64 /src/os/update/build-release.sh /rel
V/bin/python -I os/update/tuf-repo.py keygen --out-dir k && V/bin/python -I os/update/tuf-repo.py init-root --root-key k/root.key \
  --targets-pub k/targets.pub --snapshot-pub k/snapshot.pub --timestamp-pub k/timestamp.pub --out root
V/bin/python -I os/update/tuf-repo.py build --repo chan --root root/root.json --release rel/release-arm64-efi.json \
  --targets-key k/targets.key --snapshot-key k/snapshot.key --timestamp-key k/timestamp.key
V/bin/python -I os/update/tuf-repo.py verify --repo chan --root root/root.json
```

## Files

| File | Purpose |
|---|---|
| `CHANNEL.md` | The shared interface (TUF layout, custom metadata, `update.conf`) |
| `channel.json` | CI settings: base version, expiries, retention, channel URLs and release tags |
| `check-security.py` | debsecan-style check: installed **source** packages (via `dpkg` status) against the tracker's `resolved` fixed versions |
| `pick-snapshot.py` | Choose the snapshot timestamp (`pick`), write the generated change (`apply`), print the release version (`version`) |
| `debian-vex.py` | OpenVEX v0.2.0 from tracker states: `not_affected` (fixed_version 0), `fixed`, `affected` with Debian's no-dsa/ignored/postponed reason |
| `scan-rootfs.sh`, `fetch-tools.sh`, `scan-gate.py` | Scans and the gate; Trivy and syft pinned by version + sha256, ClamAV by image digest (`os/versions.lock.yaml`) |
| `licence-gate.py`, `licence-watch.txt` | Task I29: debian/copyright of every Lane I package in the built rootfs (section non-free/contrib or a non-open licence fails; unreadable = UNVERIFIED), model and voice list licences, SBOM annotations; runs in every `image.yml` build and in `scan-rootfs.sh`, next to a `debsecan` report from the tools image |
| `build-release.sh` | Tree → ext4 → signed verity bundle + `release-<board>.json`, in the tools container |
| `tuf-repo.py`, `requirements-tuf.txt` | TUF tool on python-tuf 7.0.1 (hash-pinned): keygen, offline `init-root`, `build`, `refresh`, `verify` |
| `tests/` | `unittest` suites with a recorded tracker fixture (subset of the 2026-11-12 tracker JSON plus synthetic states) |

## Local results (2026-11-12, Lima VM, arm64 host)

- **check-security** on the real `arm64-efi` rootfs (175 binaries) against the live tracker found **zlib**: CVE-2026-27171, -76844 and -85091 are fixed in `1:1.3.dfsg+really1.3.1-1+deb13u1`, and the image has `…-1+b1`.
  - Without `dpkg` status the check misses it, because binary `zlib1g` ≠ source `zlib`. That is why CI always passes `--status`.
- **pick-snapshot** against the live snapshot API chose `20261112T025704Z`. It also reported `not_picked_by_build: ["zlib"]`: the fix is **already in** the current snapshot `20261111T000000Z`, yet the image does not have it.
  - Cause: `os/rootfs/Containerfile` runs `apt-get install <list>` but never `apt-get upgrade`. Packages that come from the `debian:trixie` base image (zlib1g here) stay at the base image's versions, whatever the snapshot.
  - **A new snapshot alone cannot fix base-image packages.** The fix belongs in the Containerfile, outside this stream: one `apt-get -y upgrade` after `apt-get update` in the `rootfs` stage. Until then, `decide` reports these packages and the gate fails if one of them is CRITICAL.
- **Scans** of the same rootfs:
  - Trivy found 516 findings (0 CRITICAL, 130 HIGH), 3 of them fixable (the zlib ones), and 1 more suppressed by our VEX (Trivy's own Debian data already covers most tracker states).
  - The VEX has 2055 statements.
  - syft wrote the SBOM.
  - ClamAV 1.5.3 with fresh signatures: 13,724 files, 0 infected.
  - Gate: **PASS**.
  - Under the VM's *rootless* Docker, 13 root-only files (e.g. `/etc/shadow`) could not be opened. The gate lists them as `unscanned`. GitHub runners use rootful Docker, where they are expected to be readable (not yet observed in CI).
- **Release** `arm64-efi`: a verity bundle signed by a throwaway CA, which `rauc info --keyring` verifies. Then TUF metadata (throwaway keys), and the python-tuf client verified all 3 targets. A one-byte change to the bundle is reported as a length mismatch.
- **x86_64-efi** (amd64 emulated under qemu-user in the arm64 VM) went through the same pass: rootfs → throwaway-CA verity bundle (verified by `rauc info`) → scans (ClamAV 12,579 files, 0 infected; same zlib finding; gate PASS).
  - Its TUF build on top of the arm64 channel produced metadata version 2 with both boards.
  - The client verified all 6 targets against the dry-run root embedded in the images.
  - No published artifact contains a host path.
- **Not run locally:** the QEMU battery and the GitHub workflow itself. Both need GitHub's runners (`battery.yml` with KVM). This stream does not push, so the first CI run comes after review.
