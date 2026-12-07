<!-- SPDX-License-Identifier: Apache-2.0 -->
# The first signed release, 2026-12-07: how it got out, and the 8 bugs on the way

**Result:** OneMind OS 0.1.20261207193752 (security channel), published 2026-12-07 at about 5:00 PM ET, marked **Alpha** (pre-release) on GitHub at the founder's request. Release: `os-security-0.1.20261207193752`; channel: `os-channel-security`; run: Actions 47908457432 (real run #3).
**What it contains (41 files):** RAUC update bundles for x86_64-efi (1.9 GB), vm, vm-do and arm64-efi; one SBOM per board; Debian security reports, licences and VEX; the installer stick `onemind-installer-amd64-0.1.20261207193752.img.xz` (1.84 GiB) with `installer-SHA256SUMS` and its signature.
**Checked after publishing:** every job green; the channel's root.json sha256 is `f301059857576d691a73e2cfe1c27aab4e6250e3359280b48300a890e879324b`, the root made at the key ceremony (`docs/learning/key-ceremony-2026-12-06-record.md`).
**Boxes do not read GitHub labels.** They find updates through the signed TUF channel and check every file against the founder's root.

## Why it took a day: the release line had never run with real keys
All tests before 2026-12-07 used throwaway keys. The real keys take a few different paths (a locked key folder, real publishing, a real installer), and each attempt stopped at the first problem the earlier stage had hidden. None of the 8 bugs was in the keys or in the operating system.

| # | Found by | What broke | Fix |
|---|---|---|---|
| 1 | Dry run #1 | Packing the update bundle: a hard link across container mounts failed (EXDEV) | PR #1839: link, or copy when the kernel refuses |
| 2 | Dry run #1 | Cloud image boot tests failed on a test that cannot apply to an ext4 data disk | PR #1839: that case is reported, not a failure, on ext4 boards (pre-registered criteria section 7) |
| 3 | Dry run #2 | A unit test had yesterday's date written in it; its signed file expired overnight | PR #1843: the test uses "this hour, today" |
| 4 | Pre-flight rehearsal | The publish step would upload 8 files twice (GitHub refuses duplicates) after the tag was pushed | PR #1844: the metadata folder holds only TUF metadata |
| 5 | Real run #1 | With real keys, the public keyring file was saved readable by root only; every build failed at saving its results | PR #1845: written world-readable (`install -m 0644`) |
| 6 | Pre-flight rehearsal | The same problem for the Secure Boot certificate in the installer | PR #1845, plus a test covering every copy out of a key folder |
| 7 | Pre-flight rehearsal | The installer stick was 2.19 GB, over GitHub's 2 GiB file limit | PR #1845: stronger compression (zstd -12 --long=27), 1.84 GiB, plus an early size check that fails at build time |
| 8 | Real run #2 | The run picked a Debian snapshot minutes old that was listed but not fully served (apt 404) | PR #1846: take the newest snapshot that actually answers |
| — | Real runs #1, #2 | Network flake: the built-in world map download dropped | PR #1845: retry up to 5 times; the checksum still decides |

Also on the day: a 15-minute GitHub Actions outage (2:29 to about 2:45 PM ET).

## What worked, to repeat next time
- **A pre-flight rehearsal** of every never-run stage on a separate machine with throwaway keys and the real build outputs, run in parallel with the release. It found bugs 4, 6 and 7 in minutes instead of at the end of a 2-hour run.
- **Rehearse as a normal user, not root.** Bugs 5 and 6 only appear when docker runs as root and the runner reads the files as a normal user with keys in a locked folder.
- **One fix PR per round, proven by its own tests and one single-leg image run,** merged under a founder-approved exception (the long boot tests do not run release-pipeline code).
- **Switch publishing off** the moment a run fails, so nothing half-ready can go out.
- **A watch loop** with a timetable and a deadline per stage, and a fixed report format for the founder.

## Open follow-ups
- Size headroom is thin: the x86 bundle is about 148 MB under 2 GiB and the stick 63 MB under the 1.9 GiB warning. A size plan comes before any package is added to the image (worklist #70).
- The release scan checks Debian packages but not libraries built into Go programs (worklist #69).
- Own release hosting and a Debian mirror, so a GitHub limit, an outage or a half-served snapshot cannot block a release.
- The R530's six test machines lack the `onemind-kvm` label, so they sat idle while jobs queued.
