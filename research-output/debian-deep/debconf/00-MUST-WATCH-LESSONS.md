<!-- SPDX-License-Identifier: Apache-2.0 -->
# DebConf study: top lessons from the 95 must-watch talks (INTERIM)

**Date:** 2026-12-10 · **Status:** INTERIM research report. Nothing here is built or decided. Each lesson is an option for the founder to pick.
**What was studied:** all 2,103 talks on the DebConf video channel were ranked. The best 95 (the "must-watch" tier) were each summarised from a transcript, and a second reader checked every summary against its transcript. The lower tiers are not read yet, so this ranking can still change.
**Sources:** the 95 summaries in [`talks/`](talks/). Transcripts are machine-made, so names and numbers can be wrong; the summaries mark those UNCERTAIN. The talks run from 2009 to 2025, so old details may be out of date.
**Our side, checked for this report:** `docs/leap/NEXT-MAJOR-RELEASE.md`, `docs/DECISIONS.md`, `research-output/debian-deep/06-NATIVE-MASTER-PLAN.md`, `os/update/`, `os/versions.lock.yaml`, `os/rootfs/`, `os/assemble/`, `os/secureboot/README.md`, `os/boards/rpi5/`, `test/qemu/`, `test/unit/`, `scripts/release/`, `.github/workflows/`. Every "we do this" or "we do not do this yet" below names the file that was checked.
**Ties to:** D-007 (Debian 13 base), the Debian-native-first rule (2026-12-06), D-019 and D-043 (signed boot), D-010 and D-031 (key ceremony), tracks C and D of the next major release.
**Track letters** come from `docs/leap/NEXT-MAJOR-RELEASE.md`. That file lists tracks A to G and has no track H. Work outside the tracks is named by the part of the OS.

## 1. The answer first

**Our design is right; our proof is thin.** Speakers who ship Debian-based products confirm our main choices: a read-only system, A/B updates (two copies of the system, and the box goes back to the old one if the new one fails), packages pinned to one date, and the owner's own keys. What the talks add is how to prove a release is what we say it is, and how to keep it alive for years.

Scores after reading: 4 talks scored 5, 38 scored 4, 34 scored 3, 18 scored 2 and 1 scored 1 (out of 5).

The five things to do first:
1. **Make the package source safe.** Pin a real snapshot ID, put a cache with retries in front of Debian's snapshot service, and keep our own copy of every package a release was built from (lessons 1 and 5).
2. **Run Debian's own package checks** on every package we build (lesson 2).
3. **Prove each release twice.** A second machine rebuilds it before signing, and a tool explains any difference (lessons 3 and 4).
4. **Scan inside our Go and Rust programs.** Today's security scan reads Debian packages only (lesson 6).
5. **Start a public list of every signed release, and write the plan for banning a bad one** before we need it (lessons 7 and 8).

## 2. The top 20 lessons, ranked

Ranked by: how much it protects the foundation × how many independent talks say it × how cheap it is. "Talks" counts the summaries that support the lesson.

| # | Lesson in plain words | Track or part of our OS | Effort | Talks | Do we do part of it? |
|---|---|---|---|---|---|
| 1 | Do not let a release depend on Debian's snapshot service being up | D; image build, security pipeline | medium | 7 | Part: pinned date, "fully served" check |
| 2 | Run Debian's own package checks on every package we build | D; our packages, CI | small to medium | 12 | Part: one smoke test |
| 3 | A second machine rebuilds each release before it is signed | Release and signing; lab | medium | 7 | Part: two builds in one place |
| 4 | When two builds differ, show why; make the second build different on purpose | D; image build CI | small | 6 | No |
| 5 | Pin only snapshot IDs that really exist | Image build (lock file) | small | 1 | No (confirmed, section 6) |
| 6 | Look inside Go and Rust programs for security holes | Security pipeline | small | 5 | No (confirmed, section 6) |
| 7 | Keep a public, add-only list of everything we sign | Release and signing | small to start | 4 | No |
| 8 | Plan the ban of a bad signed file before you need it; keep the signer simple | Secure Boot, release | medium | 5 | Part: written as "not built" |
| 9 | Prove the hardening with tests, not words | C; security | small to medium | 5 | Part: service score gate |
| 10 | Gate on regressions, retry before blaming, label tests honestly | C; CI and trains | small | 7 | Part: flakes are rerun |
| 11 | Build our packages the Debian way | D; our packages | medium | 9 | No |
| 12 | Every package source has its own key, and no kit brings a key | D; image build, kits | small | 6 | Part: keys named per source |
| 13 | Turn the classic image mistakes into tests | C; first boot | small | 4 | Part |
| 14 | Do not trust the firmware's memory | C; boot | small to medium | 3 | Part |
| 15 | Staging first, a person promotes, and the test report sits beside the build | Release pipeline | small | 8 | Mostly |
| 16 | Keep our difference from Debian close to zero | D; whole OS | small | 10 | Part: the house rule |
| 17 | Let Debian's security tracker drive rebuilds | Security pipeline | small | 4 | Mostly |
| 18 | Test on real boards automatically | C (gate 4); hardware lab | large | 8 | No |
| 19 | Test the upgrade from what owners really run | C; updates | medium | 5 | Part: update and rollback tests |
| 20 | Make a failed boot explain itself | C and G; diagnostics | small | 4 | Part |

**1. Do not let a release depend on Debian's snapshot service being up.** snapshot.debian.org is Debian's dated copy of its whole package archive; every OneMind image is built from one date on it. The people who know the service best say it stalls, drops connections and returns broken files under automated load, is one system in one place, and was too throttled for mass use. **Do:** put a cache in front of every build (`apt-cacher-ng`, or a small mirror of only our package set); add retries with steep waits to our own download code; store the exact package and index files behind each release next to that release.
- Talks: [Making use of snapshot.debian.org for fun and profit](talks/0522-wtob_2d1JKI.md); [Leveraging Deterministic Updates to Improve the Customer Experience on Debian](talks/0205-xLsNiAJnvao.md); [What's missing so that Debian is finally reproducible?](talks/0346-qnMqKMLB3tA.md); [ReproducibleBuilds for Bullseye, Bookworm and beyond](talks/0464-HKAC5NHEKww.md); [reproduce.debian.net - rebuilding what is distributed from ftp.debian.org](talks/0074-Mmv11gHVPO8.md); [Workshop: Making your own Debian Distro](talks/0572-2GHAP-X9LTc.md); [Using sbuild in 2025 (extended version)](talks/0079-VrJnqd0kNEA.md).
- Today: we pin one date and check that a new snapshot is fully served before using it (`os/update/pick-snapshot.py`). Not yet: builds download straight from the service (`os/rootfs/sources/configure-apt.sh`, `mkbase.sh`); no cache is set up in `os/rootfs/Containerfile` or `.github/workflows/image.yml`; no step that stores a release's package files was found in `os/update/build-release.sh` or `.github/workflows/security-nightly.yml`.

**2. Run Debian's own package checks on every package we build.** A `.deb` is a Debian package file. Debian has free tools that check one: `lintian` (finds packaging mistakes and explains the fix), `autopkgtest` (installs the package in a clean throwaway machine and runs its tests), `piuparts` (install, upgrade, remove, purge). Twelve talks point to this set, in whole or in part. **Do:** lintian in CI (automatic checks on every change), failing on errors, with a reasons file for anything we keep; one small "does it start" test per package; a piuparts job. Later: `blhc` (checks compiler safety flags; C and C++ only) and `reprotest`.
- Talks: [Salsa CI - Debian Pipeline for Developers](talks/0799-HuS3EitUmuE.md); [Where is Salsa CI right now?](talks/0721-r3QGINyBZG0.md); [Salsa CI now running for 27 000 packages - what have we learnt?](talks/0035-WPCl2PAcoA8.md); [E: lintian: bits-from-the-lintian-maintainers](talks/0820-hdvfDGyv-Es.md); [running autopkgtest for your package](talks/0663-7WabjKdP7do.md); [status update on autopkgtest and friends](talks/0707-R3hLQyiy8yo.md); [Patterns for Testing Debian Packages](talks/1077-yy-vxXx1JtM.md); [Tutorial: functional testing of Debian packages](talks/1267-XDog5gJqa2Y.md); [ci.debian.net/autopkgtest BoF](talks/0026-Q_gtp3C5O3s.md); [Using sbuild in 2025 (extended version)](talks/0079-VrJnqd0kNEA.md); [Salsa CI BoF](talks/0009-xiuNqbA9KEc.md); [Live packaging workshop](talks/0338-iz67S1cGz3s.md).
- Today: we build one `.deb`, the `onemind` command-line tool (`scripts/release/build-cli-packages.sh`), with our own smoke test: install, run, manual page, no build paths (`.github/workflows/cli-packages.yml`). No lintian, autopkgtest or piuparts in `.github/workflows/`, `scripts/` or `os/` (searched).

**3. A second machine rebuilds each release before it is signed.** A reproducible build means anyone who rebuilds the same source gets the same file, bit for bit. Seven talks agree that building twice in one place is a test, not proof. Debian's own "93% reproducible" figure fell to about a third when the packages actually shipped were checked. **Do:** the lab server rebuilds the release from its tag and must get the same hash as CI before anything is signed; publish the rebuild record (commit, snapshot ID, package list) and the expected hash so an owner can check too.
- Talks: [Reproducible Builds: The First Eleven Years](talks/0209-afJEjSf1m2Q.md); [ReproducibleBuilds for Bullseye, Bookworm and beyond](talks/0464-HKAC5NHEKww.md); [Reproducing Bullseye in practice](talks/0673-S8M0FmZx8S8.md); [Reproducible Builds - aiming for bullseye](talks/0854-QCSKL9ndOUg.md); [Reproducible Buster and beyond](talks/0941-F8_wUWibrO8.md); [Stretching out for trustworthy reproducible builds - creating bit by bit identical binaries](talks/1242-w9UKzmZH3NU.md); [reproduce.debian.net - rebuilding what is distributed from ftp.debian.org](talks/0074-Mmv11gHVPO8.md).
- Today: `os/rootfs/repro-check.sh` builds the root file system twice on the same runner and compares (`.github/workflows/reproducible.yml`). No second-machine rebuild of a published release was found.

**4. When two builds differ, show why; make the second build different on purpose.** `diffoscope` opens two files, archives or disk images layer by layer and shows exactly where they differ. The talks' test method is to change the host name, user, time zone, language setting and machine between the two builds, because that is what finds real leaks. **Do:** run diffoscope when the check fails and keep its report; vary the second build.
- Talks: [Stretching out for trustworthy reproducible builds - creating bit by bit identical binaries](talks/1242-w9UKzmZH3NU.md); [Reproducible Buster and beyond](talks/0941-F8_wUWibrO8.md); [Reproducible Builds - aiming for bullseye](talks/0854-QCSKL9ndOUg.md); [Reproducible Builds: The First Eleven Years](talks/0209-afJEjSf1m2Q.md); [ReproducibleBuilds for Bullseye, Bookworm and beyond](talks/0464-HKAC5NHEKww.md); [What's missing so that Debian is finally reproducible?](talks/0346-qnMqKMLB3tA.md).
- Today: `os/rootfs/repro-check.sh` prints only the first differing file names, and only the clock differs between its two builds. diffoscope appears nowhere in `os/`, `scripts/` or `.github/workflows/` (searched).

**5. Pin only snapshot IDs that really exist.** The snapshot service accepts any time and quietly answers with the nearest real snapshot. One talk reports that this mapping changed after missing snapshots were filled in later, so the same made-up time began to mean different packages. **Do:** replace the pin with an ID the service lists, and add a test that refuses a pin that is not on the list.
- Talks: [Leveraging Deterministic Updates to Improve the Customer Experience on Debian](talks/0205-xLsNiAJnvao.md). One talk only, but it is confirmed in our repo and costs almost nothing.
- Today: the pin is `20261111T000000Z` (`os/versions.lock.yaml`, `os/rootfs/debian.args`). That exact time is not in the service's own list (checked 2026-12-10; see section 6).

**6. Look inside Go and Rust programs for security holes.** Go and Rust programs carry a private copy of every library inside one file (this is called static linking). A library fix reaches the box only when the program is rebuilt, and a scan of the Debian package list cannot see inside. A CVE is the public ID of a security hole. **Do:** scan our own daemon, command-line tool and desktop app, and shipped Go programs such as k3s, by their library lists; put those lists in the SBOM (the list of everything inside an image); treat a library CVE as "rebuild and release again".
- Talks: [Rust packaging in Debian](talks/0007-8hk8SLwR-Fc.md); [How do Rust packages get into Debian ?](talks/0225-AuulizRly3U.md); [Debian Go packaging team BoF](talks/0798-ab8qhP-Srk0.md); [New Directions in Rust packaging - workshop](talks/0004-tZAdh8zcZ68.md); [Fixing CVEs on Debian: Everything you probably know already](talks/0202-Cw4mgw_wni4.md).
- Today: for the OS image, `os/update/scan-rootfs.sh` runs the CVE scanner with `--pkg-types os`, which limits it to Debian packages. No Go or Rust library check was found in `.github/workflows/` (searched). Market app images have their own scan (`.github/workflows/apps-gate-all.yml`), not read for this report.

**7. Keep a public, add-only list of everything we sign.** A signature proves who signed a file. It does not prove everyone got the same file. With a stolen or forced key, one box could be sent a different, validly signed update and nobody else would see it. "All the security rests in the signing key of the archive." (Benjamin Hof, DebConf19). **Do now:** a public list of every signed release (name, version, hash, which key), starting from the first one, and a one-page threat note. **Later:** a transparency log (a public record that can only grow, which a box can check even offline) and an outside watcher.
- Talks: [Software transparency: improving package manager security](talks/0858-vA0Krd5UyWM.md); [Software transparency: package security beyond signatures and reproducible builds](talks/0977-W89ecLNcKT8.md); [Apt Transparency](talks/0185-Mt4eR2Gr66Y.md); [Report from the Debian EFI team about the support of Secure Boot on Debian](talks/0954-Rg1q8A5QTQY.md).
- Today: releases and their signed update metadata are published (`os/update/README.md`). No public list or log of signatures was found in the repo (searched). The first signed release already exists (`docs/leap/NEXT-MAJOR-RELEASE.md`), so the list would start by adding it.

**8. Plan the ban of a bad signed file before you need it; keep the signer simple.** Revocation means banning a signed boot file that turned out to be unsafe. Debian's team says it had no plan at first. After a revocation, old installer and rescue sticks stop booting too. "Revocations are hard." (Steve McIntyre). **Do:** write the revocation runbook, with "reissue the installer and the recovery media" as a fixed step; decide how our boot file's generation number (SBAT) is enforced; confirm the signing step only reads and signs files and never runs code from them; send boot-chain changes through the lab ring first, because A/B switching cannot undo a broken boot loader.
- Talks: [Report from the Debian EFI team about the support of Secure Boot on Debian](talks/0954-Rg1q8A5QTQY.md); [Don't Fear the Secure Boot](talks/0122-x0uju0VOkGs.md); [Secure Boot. In Debian. In Buster. Really.](talks/0859-_3mwK6AXo_k.md); [What's new in the Linux kernel (and what's missing in Debian)](talks/0013-wPkQWt68sjk.md); [What's new in APT this decade?](talks/0449-X53EjiU8vOk.md).
- Today: `os/secureboot/README.md` says the generation number is written but "nothing enforces it", and lists revocation as "work item O, not built". `os/update/KEYS.md` lists the ban list as "No entry yet".

**9. Prove the hardening with tests, not words.** Hardening means closing what an attacker could use. AppArmor is Debian's built-in way to give each program a list of what it may touch. One of the top-scored security talks writes one small test per rule of a public hardening guide and generates a table of which rules are covered. **Do:** a boot-test check that fails when a program listening on the network has no enforcing AppArmor profile; profiles for network-facing services first; a "read only, no network" profile for programs that open untrusted files; then the one-test-per-rule table.
- Talks: [Hardening Debian from UEFI to Userland, an example with LF Energy SEAPATH](talks/0048-aATB_RK9Klo.md); [AppArmor Crash Course](talks/1236-Uq1d60TLebE.md); [AppArmor 3.0](talks/0907-PRZ59lxLlOY.md); [Tails: a technical overview](talks/1308-_O75mp7zTLM.md); [E: lintian: bits-from-the-lintian-maintainers](talks/0820-hdvfDGyv-Es.md).
- Today: `test/unit/test_unit_security.py` fails any service whose `systemd-analyze security` score gets worse, and five profiles ship in `os/rootfs/layers/onemind/etc/apparmor.d/`. No listening-program check and no hardening-guide reference were found in `test/` or `os/` (searched).

**10. Gate on regressions, retry before blaming, label tests honestly.** Debian's test farm learned these rules the hard way: block only when a pass turned into a fail; retry before blaming a change; show unreliable tests but never let them block; when thousands of tests fail at once, stop and look for one shared cause; a test that needs missing hardware must report "skipped", not "passed"; no test may need the internet. **Do:** write these into the train gate and the boot tests.
- Talks: [using autopkgtest results for unstable to testing migration](talks/1053-KfWbZE1J8x8.md); [status update on autopkgtest and friends](talks/0707-R3hLQyiy8yo.md); [Debian CI/autopkgtest BoF](talks/0943-iiGvV4TrFJA.md); [Salsa CI now running for 27 000 packages - what have we learnt?](talks/0035-WPCl2PAcoA8.md); [Salsa CI BoF](talks/0009-xiuNqbA9KEc.md); [ci.rocm.debian.net: a Debian CI with AMD GPUs, for AI/ML packages](talks/0039-PeuSLbdMaqU.md); [Patterns for Testing Debian Packages](talks/1077-yy-vxXx1JtM.md).
- Today: the landing standard already reruns flakes and allows named informational checks to be red (`CLAUDE.md`, "How work lands"). A written known-failures list was not found. One part touches a standing rule: see section 7.

**11. Build our packages the Debian way.** That means a real `debian/` folder per package, the three-line `dh` build recipe, and a build inside a clean throwaway system with the network off (`sbuild` in "unshare" mode). Use settings files in place of install scripts where possible. Give test builds a version that a release always beats, and mark changed Debian packages with our own suffix. **Do:** start with the one package we have.
- Talks: [Using sbuild in 2025 (extended version)](talks/0079-VrJnqd0kNEA.md); [Live packaging workshop](talks/0338-iz67S1cGz3s.md); [not your grandpa's debhelper](talks/1754-h7wXEC-0Rc8.md); [Building a Debian Derivative: Lessons Learned and Solutions Found](talks/0981-OPsfX5_YCiQ.md); [What is DPKG_ROOT? And what is it not?](talks/0387-_N_al1VK-WM.md); [Dpkg: The Interface](talks/1232-Y22RanNi5pw.md); [Isar - Building Images with the Power of Debian](talks/0313-GMz3Gyrj0So.md); [Create YOUR custom Debian image with recipes](talks/0511-zQYIpaSi0oI.md); [Automating "downstream" Debian package builds and updates in CI](talks/0043-tYSeMlG2QZA.md).
- Today: the repo has no `debian/` source folder (checked the file list); the `.deb` is made by `scripts/release/build-cli-packages.sh`. Settings files for system users already exist in `os/rootfs/layers/*/usr/lib/sysusers.d/`.

**12. Every package source has its own key, and no kit brings a key.** One unsigned or over-trusted package source breaks the whole chain. **Do:** a CI check that fails on the "trust this anyway" switches or on a source without a named key; a separate key for our own package and kit repository; limit any outside repository to a named list of packages (new in Debian 13's APT, per the talk); refuse any kit that ships a keyring; test our repository signatures with the new signature checker that, per the talk, Debian 13's APT uses.
- Talks: [This APT has Super Cow Powers](talks/1248-ER3mbtkvTV8.md); [What's new in APT this decade?](talks/0449-X53EjiU8vOk.md); [Bits from APT](talks/0006-K-HMgFK5tEE.md); [APT 2.0 and other news](talks/0844-1gwzfPPbXZA.md); [E: lintian: bits-from-the-lintian-maintainers](talks/0820-hdvfDGyv-Es.md); [Apt Transparency](talks/0185-Mt4eR2Gr66Y.md).
- Today: both Debian sources name their key (`os/rootfs/sources/configure-apt.sh`). No check for the trust switches was found in `test/unit/` or `scripts/` (searched).

**13. Turn the classic image mistakes into tests.** Image builders repeat the same errors: a built-in password, the same secret key on every box, no growth to the real disk size, no record of how the image was made. **Do:** a boot test proving two fresh boxes get different keys and IDs; treat the initramfs (the small starter system loaded before the real one) as public; write the source commit, snapshot ID and board into every image and show them in the command-line tool.
- Talks: [Creating bootable Debian images](talks/1256-Z2Cab3MOSOc.md); [Using FAI to build Live debian images for ARM developer boards](talks/0947-Og8g1q8k-fc.md); [Cryptsetup in Debian: tips, tricks, and future plans](talks/0926-lVJvcBpIxSs.md); [Beyond Yocto: Exploring Debian for Embedded Linux Development](talks/0203-7nnAC5iECK0.md).
- Today: machine-ID tests exist (`test/unit/test_machine_id.py`) and the data area grows on first boot (`test/qemu/CRITERIA-FIRSTBOOT.md`, F46). A "two boxes differ" test and a build record inside the image were not found: UNVERIFIED.

**14. Do not trust the firmware's memory.** NVRAM is the small settings memory of a PC's firmware. SteamOS found it unreliable on ordinary PCs, and some firmware accepts a boot setting and then ignores it. Our signed boot route keeps "which slot to start" there. **Do:** a test that wipes those settings and proves the box still starts a good slot; always keep a boot file at the standard fallback place; add bad-firmware cases on real old PCs.
- Talks: [Adventures in bootloading - How the SteamOS bootloader works (and why it works that way)](talks/0279-_d0jlVI26mU.md); [Don't Fear the Secure Boot](talks/0122-x0uju0VOkGs.md); [Hardware enablement in Debian: the Thinkpad X13s experience](talks/0282-WH-e3ibFjuw.md).
- Today: slot state on the signed route is read from the firmware's boot list (`test/qemu/slotstate.py`), and release images are checked for the fallback boot file (`os/assemble/sbrelease.py`). No wiped-settings case is in `test/qemu/CRITERIA*.md` (searched).

**15. Staging first, a person promotes, and the test report sits beside the build.** Derivatives of every size keep a test area in front of the real one and a human between them. **Do:** keep it; when we host our own package or kit repository, give it a staging copy first; fix a bad published package with a higher version, never by pulling it back.
- Talks: [Infrastructure as Code Meets Linux Distribution: Our Debian Derivative CI/CD Experience](talks/0046-pamQt72w9Bg.md); [Automating "downstream" Debian package builds and updates in CI](talks/0043-tYSeMlG2QZA.md); [An infrastructure on containers to build your own Debian based distro](talks/0809-Zef4mTYC4rk.md); [Building a Debian Derivative: Lessons Learned and Solutions Found](talks/0981-OPsfX5_YCiQ.md); [Managing build infrastructure of a Debian derivative](talks/1079-fpHAowKEmeQ.md); [Debian meets OSTree and Flatpak, a case study: Endless OS](talks/1093-XNDlCADG4ws.md); [Debian Package Infrastructure walk through](talks/1320-Am6tuRX0qTI.md); [Leveraging Deterministic Updates to Improve the Customer Experience on Debian](talks/0205-xLsNiAJnvao.md).
- Today: mostly done. Dry runs, a publish switch and a 10% → 50% → 100% rollout are in `os/update/README.md`. We host no package repository of our own yet (no `reprepro` or `aptly` in `os/`, `scripts/` or `.github/workflows/`).

**16. Keep our difference from Debian close to zero.** Every derivative says the same: carrying changes on top of Debian is the main cost, every year. **Do:** keep a written list of every Debian package we change or replace, with the reason; when a patch is needed, one branch follows Debian, one holds our change, and a nightly merge ends in a review; never copy single drivers into the kernel, take the whole newer kernel from Debian's backports for new hardware.
- Talks: [Managing build infrastructure of a Debian derivative](talks/1079-fpHAowKEmeQ.md); [Infrastructure as Code Meets Linux Distribution: Our Debian Derivative CI/CD Experience](talks/0046-pamQt72w9Bg.md); [What’s new in Apertis, a Debian derivative tailored for industrial embedded devices](talks/0047-7swB_Frgw-Q.md); [Tails: a technical overview](talks/1308-_O75mp7zTLM.md); [Building a Debian derivative from Git](talks/0793-ikdZMLPHnQA.md); [Automating "downstream" Debian package builds and updates in CI](talks/0043-tYSeMlG2QZA.md); [Techniques for using git for Debian packaging](talks/1098-yhoxXfSHc7Y.md); [Backporting hardware support in Debian](talks/0956-7JWQJLLnQKw.md); [Kali Linux's Experience of a Derivative Tracking Debian Testing](talks/1174-E-rs7OXH7Ls.md); [Create YOUR custom Debian image with recipes](talks/0511-zQYIpaSi0oI.md).
- Today: the Debian-native-first rule is written in `docs/leap/BUILDER-BRIEFING.md`. One exception found: the Pi 5 board takes Raspberry Pi's own kernel from the maker's archive (`os/boards/rpi5/fetch-rpi.sh`). A list of our differences was not found: UNVERIFIED.

**17. Let Debian's security tracker drive rebuilds.** Debian fixes a hole by copying only the fix into the old version, so version numbers and raw CVE lists mislead. The tracker is the truth, and a Debian Security Advisory (DSA) is the "update now" signal. **Do:** keep what we have; make a new DSA for a package in our image start a release build; move the pin after each Debian point release; write down the support window per release.
- Talks: [The security of Debian - An introduction to advanced users](talks/0063-y1iNuwbdnR4.md); [Fixing CVEs on Debian: Everything you probably know already](talks/0202-Cw4mgw_wni4.md); [Long Term Support starts in unstable](talks/0277-0aUMhorKmdw.md); [Debian and new EU cybersecurity-related regulation](talks/0171-_lMi0v5wXe4.md).
- Today: the core is done: a nightly check against the tracker, a rebuild from a newer snapshot, a scan gate (`os/update/README.md`, `check-security.py`, `debian-vex.py`).

**18. Test on real boards automatically.** "we regularly see some bugs only show up on real hardware" (the speakers of the labgrid talk). labgrid is a free tool that lets a script switch a board on and off, write a fresh image to it, read its serial console and lock it for one user. **Do:** one test station for one board: a small helper computer, a power switch, a serial cable, a full rewrite before each run, and the recovery step scripted first; reuse the checks of the virtual-machine boot tests.
- Talks: [Testing Debian on embedded systems using labgrid and gitlab-ci.](talks/0050-GnIIEYRJpGg.md); [Infrastructure as Code Meets Linux Distribution: Our Debian Derivative CI/CD Experience](talks/0046-pamQt72w9Bg.md); [Managing build infrastructure of a Debian derivative](talks/1079-fpHAowKEmeQ.md); [Isar - Building Images with the Power of Debian](talks/0313-GMz3Gyrj0So.md); [What’s new in Apertis, a Debian derivative tailored for industrial embedded devices](talks/0047-7swB_Frgw-Q.md); [An infrastructure on containers to build your own Debian based distro](talks/0809-Zef4mTYC4rk.md); [ci.debian.net/autopkgtest BoF](talks/0026-Q_gtp3C5O3s.md); [ci.rocm.debian.net: a Debian CI with AMD GPUs, for AI/ML packages](talks/0039-PeuSLbdMaqU.md).
- Today: real hardware is gate 4 of track C and is done by hand (`docs/leap/NEXT-MAJOR-RELEASE.md`). No labgrid or LAVA in `os/`, `test/` or `.github/workflows/` (searched).

**19. Test the upgrade from what owners really run.** **Do:** a boot-test case that starts from each release we shipped and updates to the new candidate; a short result record for every update attempt that the owner's hub can show; every failure seen on a real box becomes a test before it is fixed.
- Talks: [Building Linux distributions for fun and profit](talks/0723-okn1jU6mzKc.md); [Kali Linux's Experience of a Derivative Tracking Debian Testing](talks/1174-E-rs7OXH7Ls.md); [Salsa CI now running for 27 000 packages - what have we learnt?](talks/0035-WPCl2PAcoA8.md); [Salsa CI - Debian Pipeline for Developers](talks/0799-HuS3EitUmuE.md); [Debian meets OSTree and Flatpak, a case study: Endless OS](talks/1093-XNDlCADG4ws.md).
- Today: `test/qemu/CRITERIA.md` covers a good update, a bad update, rollback and a power cut (T3 to T9), using test bundles built in the same run. No case that starts from an older published release was found there.

**20. Make a failed boot explain itself.** **Do:** save from every boot-test run the log warnings, the failed services, the jobs still waiting and the boot-time breakdown; put the same read-only commands in the "send diagnostics" bundle; report firmware the kernel asked for and did not find.
- Talks: [Your systemd tool box: dissecting and debugging boot and services](talks/1225--QtaSPHhfYk.md); [Testing Debian on embedded systems using labgrid and gitlab-ci.](talks/0050-GnIIEYRJpGg.md); [Adventures in bootloading - How the SteamOS bootloader works (and why it works that way)](talks/0279-_d0jlVI26mU.md); [Fixing the firmware mess](talks/0428-y1eks8VYSgk.md).
- Today: `test/qemu/cloudboot.py` already collects failed services and waiting jobs, and the serial log is kept (`test/qemu/README.md`). A boot-time breakdown was not found in `test/qemu/` (searched).

## 3. Signals repeated by three or more talks

These are the strongest evidence, because separate speakers in separate years reach the same point. Numbers link to the talk summaries.

| Signal | Talks | What it means for us |
|---|---|---|
| Debian's own package checks are the baseline (lintian, autopkgtest, piuparts) | 12: [799](talks/0799-HuS3EitUmuE.md) [721](talks/0721-r3QGINyBZG0.md) [35](talks/0035-WPCl2PAcoA8.md) [9](talks/0009-xiuNqbA9KEc.md) [820](talks/0820-hdvfDGyv-Es.md) [663](talks/0663-7WabjKdP7do.md) [707](talks/0707-R3hLQyiy8yo.md) [1077](talks/1077-yy-vxXx1JtM.md) [1267](talks/1267-XDog5gJqa2Y.md) [26](talks/0026-Q_gtp3C5O3s.md) [79](talks/0079-VrJnqd0kNEA.md) [338](talks/0338-iz67S1cGz3s.md) | Lesson 2 |
| Whole-image updates with a way back (A/B or similar) are the right shape | 6: [723](talks/0723-okn1jU6mzKc.md) [1093](talks/1093-XNDlCADG4ws.md) [853](talks/0853-ySeJfGF7-ww.md) [349](talks/0349-BmgY6mQiZMg.md) [47](talks/0047-7swB_Frgw-Q.md) [279](talks/0279-_d0jlVI26mU.md) | Confirms what we built; no change |
| Building twice in one place is not proof; an independent rebuild is | 7: [209](talks/0209-afJEjSf1m2Q.md) [464](talks/0464-HKAC5NHEKww.md) [673](talks/0673-S8M0FmZx8S8.md) [854](talks/0854-QCSKL9ndOUg.md) [941](talks/0941-F8_wUWibrO8.md) [1242](talks/1242-w9UKzmZH3NU.md) [74](talks/0074-Mmv11gHVPO8.md) | Lesson 3 |
| Keep the change set on top of Debian small | 6: [1079](talks/1079-fpHAowKEmeQ.md) [46](talks/0046-pamQt72w9Bg.md) [1308](talks/1308-_O75mp7zTLM.md) [47](talks/0047-7swB_Frgw-Q.md) [511](talks/0511-zQYIpaSi0oI.md) [1174](talks/1174-E-rs7OXH7Ls.md) | Lesson 16 |
| diffoscope is the tool that explains a difference | 6: [209](talks/0209-afJEjSf1m2Q.md) [346](talks/0346-qnMqKMLB3tA.md) [464](talks/0464-HKAC5NHEKww.md) [854](talks/0854-QCSKL9ndOUg.md) [941](talks/0941-F8_wUWibrO8.md) [1242](talks/1242-w9UKzmZH3NU.md) | Lesson 4 |
| Bugs that only real boards show need an automatic board lab | 6: [50](talks/0050-GnIIEYRJpGg.md) [46](talks/0046-pamQt72w9Bg.md) [313](talks/0313-GMz3Gyrj0So.md) [1079](talks/1079-fpHAowKEmeQ.md) [47](talks/0047-7swB_Frgw-Q.md) [809](talks/0809-Zef4mTYC4rk.md) | Lesson 18 |
| A staging area and a human before production | 6: [43](talks/0043-tYSeMlG2QZA.md) [46](talks/0046-pamQt72w9Bg.md) [809](talks/0809-Zef4mTYC4rk.md) [981](talks/0981-OPsfX5_YCiQ.md) [1079](talks/1079-fpHAowKEmeQ.md) [1093](talks/1093-XNDlCADG4ws.md) | Lesson 15 |
| snapshot.debian.org is fragile under automated use | 5: [522](talks/0522-wtob_2d1JKI.md) [205](talks/0205-xLsNiAJnvao.md) [346](talks/0346-qnMqKMLB3tA.md) [464](talks/0464-HKAC5NHEKww.md) [74](talks/0074-Mmv11gHVPO8.md) | Lessons 1 and 5 |
| Build packages in a clean throwaway system | 5: [79](talks/0079-VrJnqd0kNEA.md) [338](talks/0338-iz67S1cGz3s.md) [981](talks/0981-OPsfX5_YCiQ.md) [809](talks/0809-Zef4mTYC4rk.md) [313](talks/0313-GMz3Gyrj0So.md) | Lesson 11 |
| A signature is not enough; publish what was signed | 4: [858](talks/0858-vA0Krd5UyWM.md) [977](talks/0977-W89ecLNcKT8.md) [185](talks/0185-Mt4eR2Gr66Y.md) [954](talks/0954-Rg1q8A5QTQY.md) | Lesson 7 |
| Go and Rust programs hide their libraries from package scans | 4: [7](talks/0007-8hk8SLwR-Fc.md) [798](talks/0798-ab8qhP-Srk0.md) [4](talks/0004-tZAdh8zcZ68.md) [202](talks/0202-Cw4mgw_wni4.md) | Lesson 6 |
| Every network-facing program gets an AppArmor profile | 4: [1236](talks/1236-Uq1d60TLebE.md) [907](talks/0907-PRZ59lxLlOY.md) [1308](talks/1308-_O75mp7zTLM.md) [48](talks/0048-aATB_RK9Klo.md) | Lesson 9 |
| Screen-driven tests of the installer and desktop (openQA comes up in three talks; the Tails talk names its own screen-test tools) | 4: [9](talks/0009-xiuNqbA9KEc.md) [132](talks/0132-hQ4_tSJ4hi4.md) [346](talks/0346-qnMqKMLB3tA.md) [1308](talks/1308-_O75mp7zTLM.md) | Fits track C ("judged on its own display"); a weaker signal, mostly raised in passing |
| Debian's security tracker, not version numbers, is the truth | 3: [63](talks/0063-y1iNuwbdnR4.md) [202](talks/0202-Cw4mgw_wni4.md) [277](talks/0277-0aUMhorKmdw.md) | Lesson 17 |
| Each package source is tied to its own key | 3: [1248](talks/1248-ER3mbtkvTV8.md) [449](talks/0449-X53EjiU8vOk.md) [6](talks/0006-K-HMgFK5tEE.md) | Lesson 12 |
| Never read the package database files directly | 3: [844](talks/0844-1gwzfPPbXZA.md) [978](talks/0978-TnxTmPRpIHw.md) [1232](talks/1232-Y22RanNi5pw.md) | Section 6, row 6 |
| Never ship a fixed password or a shared key | 3: [1256](talks/1256-Z2Cab3MOSOc.md) [947](talks/0947-Og8g1q8k-fc.md) [926](talks/0926-lVJvcBpIxSs.md) | Lesson 13 |
| Firmware settings are unreliable on ordinary PCs | 3: [279](talks/0279-_d0jlVI26mU.md) [122](talks/0122-x0uju0VOkGs.md) [282](talks/0282-WH-e3ibFjuw.md) | Lesson 14 |

## 4. By area

### Packaging
- Every package gets the same five files, the short `dh` recipe, a clean build and lintian ([338](talks/0338-iz67S1cGz3s.md), [1754](talks/1754-h7wXEC-0Rc8.md), [79](talks/0079-VrJnqd0kNEA.md), [820](talks/0820-hdvfDGyv-Es.md)).
- Test what the owner gets: the installed package, in a fresh machine, not the source folder ([663](talks/0663-7WabjKdP7do.md), [1077](talks/1077-yy-vxXx1JtM.md), [1267](talks/1267-XDog5gJqa2Y.md)).
- Version rules: a test build carries a tilde, a timestamp and the commit, so a release always wins; a changed Debian package carries our suffix ([981](talks/0981-OPsfX5_YCiQ.md), [43](talks/0043-tYSeMlG2QZA.md)).
- Fewer install scripts. Declare users and folders in settings files, and put a version number in every format we publish ([387](talks/0387-_N_al1VK-WM.md), [1232](talks/1232-Y22RanNi5pw.md)).
- Write the licence file in the machine-readable format and check it with `licensecheck`; Debian's licence data is strict but not complete ([12](talks/0012-nmzBj5MOGMI.md), [333](talks/0333-9YDdoFAQI1g.md), [47](talks/0047-7swB_Frgw-Q.md), [203](talks/0203-7nnAC5iECK0.md)).
- Build our own Go and Rust code from our own locked library lists, not from Debian's library packages ([4](talks/0004-tZAdh8zcZ68.md), [7](talks/0007-8hk8SLwR-Fc.md), [225](talks/0225-AuulizRly3U.md), [798](talks/0798-ab8qhP-Srk0.md)).
- Ship glue as small settings-only packages, so a newly installed app is wired into monitoring and backups by itself ([680](talks/0680-kEbfFC3459w.md)).
- APT's package-choosing engine is being replaced around Debian 13. Naming the engine in the image build and comparing the two package lists is our own note, not the talk's advice ([197](talks/0197-kJz5SWfBNu4.md)).
- What we already do: one package with its own smoke test (`.github/workflows/cli-packages.yml`); Rust builds pinned to an exact toolchain and locked library list (`desktop/src-tauri/rust-toolchain.toml`, `.github/workflows/ci-desktop.yml`).

### Adding capabilities (image build, hardware, firmware, kernel)
- Keep the special "install without entering the folder" build step limited to the minimal base; Debian promises it for a small core set only ([387](talks/0387-_N_al1VK-WM.md)).
- Put changes into packages, not into build-script edits; keep one shared base and a thin layer per board ([1256](talks/1256-Z2Cab3MOSOc.md), [947](talks/0947-Og8g1q8k-fc.md), [1079](talks/1079-fpHAowKEmeQ.md), [966](talks/0966-pfIXmIt9NP0.md)).
- A black screen on a new board is usually a driver missing from the initramfs. Keep an explicit driver list per board and boot-test every image type ([282](talks/0282-WH-e3ibFjuw.md)).
- Keep Debian's kernel and harden it from outside. For newer hardware take the whole backports kernel and keep it moving; never copy single drivers ([48](talks/0048-aATB_RK9Klo.md), [956](talks/0956-7JWQJLLnQKw.md)).
- Debian's newer real-time kernel is a settings-only build and loses Intel graphics, by the talk's account; test before moving the real-time board ([13](talks/0013-wPkQWt68sjk.md)).
- Firmware: ship closed firmware by default from Debian's firmware-only section, ask no scary questions, and show the owner a plain list of what runs ([428](talks/0428-y1eks8VYSgk.md), [810](talks/0810-AOxYftlVprU.md)).
- Aim for one general arm64 image for boards with standard firmware; label boards that need a maker's kernel honestly ([686](talks/0686-j8T7uWZUoJk.md), [947](talks/0947-Og8g1q8k-fc.md)).
- Build release packages on the real processor type; use cross building only for speed (our conclusion from [29](talks/0029-ilfpHJS1aLU.md)). Dropping manuals at install time cut one talk's image by about a third ([409](talks/0409-UrDlUWNNkDY.md)).
- What we already do: the firmware-only section (`os/rootfs/sources/configure-apt.sh`), the minimal base step (`os/rootfs/sources/mkbase.sh`), one folder per board (`os/boards/`).

### Security and supply chain
- Own copy of the packages, independent rebuild, public list of signatures: lessons 1, 3 and 7 ([522](talks/0522-wtob_2d1JKI.md), [209](talks/0209-afJEjSf1m2Q.md), [858](talks/0858-vA0Krd5UyWM.md)).
- Trust the tracker; prefer waiting for Debian's fix over our own backport, above all for cryptography ([63](talks/0063-y1iNuwbdnR4.md), [202](talks/0202-Cw4mgw_wni4.md)).
- Each patch we carry: the untouched upstream change, then our adaptation, then the changelog ([202](talks/0202-Cw4mgw_wni4.md)).
- The TPM (the key-safe chip in most PCs) can do more than unlock the disk: service secrets that only open on a healthy box (`systemd-creds`) and an identity key per box that cannot be copied ([51](talks/0051-OGz7S4hIAdw.md)).
- Never build on Debian's internal early-boot unlock scripts, and test every disk layout automatically ([926](talks/0926-lVJvcBpIxSs.md)).
- One test per hardening rule and a generated table turn "we are hardened" into evidence ([48](talks/0048-aATB_RK9Klo.md)).
- Hardware keys: back up before moving a key onto a YubiKey, change both PINs, and decide on purpose whether each key is made inside the device or outside with a backup ([811](talks/0811-xGsixSh6sC4.md)).
- EU Cyber Resilience Act: the seller answers for the whole product, Debian included. Keep a duty table and get legal advice before the first EU sale ([171](talks/0171-_lMi0v5wXe4.md)).
- What we already do: tracker-driven scan gate, SBOM, licence gate (`os/update/README.md`, `os/update/scan-rootfs.sh`).

### Boot and Secure Boot
- Secure Boot lets the firmware start only signed boot files. Enrolling the owner's keys is rated better than switching it off, but every box then needs an enrolment step ([122](talks/0122-x0uju0VOkGs.md), [859](talks/0859-_3mwK6AXo_k.md)).
- Every revocation also kills old installer and rescue media; plan reissues now ([122](talks/0122-x0uju0VOkGs.md), [954](talks/0954-Rg1q8A5QTQY.md)).
- The signer never runs code from what it signs, and every signature is logged ([954](talks/0954-Rg1q8A5QTQY.md)).
- With Secure Boot on, the kernel blocks hibernation, unsigned kernel modules and some debug tools. Write the list and test what we rely on, NVIDIA modules first ([859](talks/0859-_3mwK6AXo_k.md), [122](talks/0122-x0uju0VOkGs.md)).
- Our single signed kernel file also covers the initramfs, a gap Debian's 2018 chain left open. This holds on the main x86 board only ([954](talks/0954-Rg1q8A5QTQY.md)).
- Microsoft's signing certificates will roll over, and some firmware fails on a file with two signatures ([122](talks/0122-x0uju0VOkGs.md)). This reaches us because D-043 keeps Microsoft's keys enrolled.
- Keep slot state safe from bad firmware: lesson 14 ([279](talks/0279-_d0jlVI26mU.md)).
- What we already do: owner keys and a signed single-file kernel on the main x86 board (`os/secureboot/README.md`, D-043); tests that refuse changed or unsigned boot files (`test/qemu/CRITERIA-SECUREBOOT.md`).

### Updates
- Four rollout rules: the same payload whatever the day, never all boxes at once, a health check, the owner's maintenance window ([205](talks/0205-xLsNiAJnvao.md)).
- Never ask the owner a question during an update; ask for a restart, never force one; no large automatic downloads on a metered link ([686](talks/0686-j8T7uWZUoJk.md), [1093](talks/1093-XNDlCADG4ws.md)).
- Write the contract for settings and data across updates, with a migration step under the rollback gate ([1093](talks/1093-XNDlCADG4ws.md)).
- Offer signed updates from a USB stick or a nearby box ([1093](talks/1093-XNDlCADG4ws.md)).
- The boot loader is the one update A/B cannot undo: roll it slowly ([449](talks/0449-X53EjiU8vOk.md)).
- On Pi and Jetson the maker's boot files sit outside the two slots; decide how each is updated ([1256](talks/1256-Z2Cab3MOSOc.md)).
- Write a support promise per release; Debian gives three years of security team cover, then LTS up to five ([63](talks/0063-y1iNuwbdnR4.md), [277](talks/0277-0aUMhorKmdw.md)).
- What we already do: A/B updates with a health gate and staged rollout (`os/update/README.md`); power-cut tests (`test/qemu/CRITERIA.md`, T8 and T9).

### Testing
- Test labels: unreliable, smoke-only, needs-internet, skip-when-not-possible ([707](talks/0707-R3hLQyiy8yo.md)).
- Block on regressions only, retry first, stop on mass failure ([1053](talks/1053-KfWbZE1J8x8.md)).
- Hardware tests skip cleanly without the device, run for real in the lab, and ship on the box as a self-test the owner can run ([39](talks/0039-PeuSLbdMaqU.md)).
- When a snapshot bump breaks the boot tests, search the package set between the two dates; our pins make that possible ([943](talks/0943-iiGvV4TrFJA.md), [522](talks/0522-wtob_2d1JKI.md)).
- An unlock test for every disk layout with a software TPM ([926](talks/0926-lVJvcBpIxSs.md), [51](talks/0051-OGz7S4hIAdw.md)).
- Screen-driven tests of the first run, in plain-language steps ([1308](talks/1308-_O75mp7zTLM.md)); real boards with labgrid ([50](talks/0050-GnIIEYRJpGg.md)).
- Keep the test report with the build and let a person read it before publishing ([46](talks/0046-pamQt72w9Bg.md)).
- What we already do: the virtual-machine boot battery (`test/qemu/CRITERIA.md`), a software TPM in tests (`os/rootfs/Containerfile`), and track C's "judged on its own display" gate (`docs/leap/NEXT-MAJOR-RELEASE.md`).

## 5. Debian packages and tools to evaluate

None of these is in our package lists, build files, scripts or workflows today (searched `os/rootfs/packages/`, `os/rootfs/Containerfile`, `os/`, `scripts/`, `.github/workflows/`). They are build and test tools, so almost all would live in CI or the lab, not on the box. No Debian 13 version was verified for this report: **check availability in Debian 13** for every row.

| Tool | What it does | Talks naming it | Where it would go |
|---|---|---|---|
| autopkgtest | Tests a package after installing it in a clean machine | 23 | Package CI; lab |
| lintian | Finds packaging mistakes and explains each one | 17 | Package CI |
| sbuild | Builds a package in a clean throwaway system, network off | 17 | Package CI |
| devscripts | A toolbox of packaging helpers. Talk [522](talks/0522-wtob_2d1JKI.md) presents `debbisect` (finds which Debian update broke something) and `debootsnap` (rebuilds an exact old package set) with it; confirm which package ships them | 11 | Bug loop; lab |
| debhelper (`dh`) | The standard short build recipe for packages | 10 | Our package sources |
| piuparts | Install, upgrade, remove and purge test | 7 | Package CI |
| diffoscope | Shows exactly where two builds differ | 6 | Reproducibility check |
| reprotest | Builds a package twice in different conditions | 6 | Package CI (check its upkeep first, per [464](talks/0464-HKAC5NHEKww.md)) |
| reprepro (or aptly, 3 talks) | Runs a small signed package repository | 6 | Our package and kit repository; named once in report 06 |
| dgit | Treats any Debian package as a git repository | 6 | Only when we patch a Debian package |
| LAVA | Runs tests on real boards from CI | 6 | Hardware lab (alternative to labgrid) |
| openQA | Tests by looking at the screen and clicking | 4 | Track C; whether it is packaged is UNVERIFIED |
| labgrid | Scripted power, flashing and console for real boards | 3 | Hardware lab |
| apt-cacher-ng | A local cache for package downloads | 3 | In front of every build (lesson 1) |
| blhc | Checks a build log for compiler safety flags (C and C++) | 3 | Package CI |
| apparmor-utils | Tools to build AppArmor profiles and list unconfined programs | 2 | Boot tests; lab |
| licensecheck | Scans source files for licences | 2 | Licence gate |
| strip-nondeterminism | Removes timestamps and other noise from built files | 2 | Comes with debhelper builds |
| debian-repro-status | Says which installed packages Debian has rebuilt identically | 1 | Image build report |
| dh-apparmor | Installs an AppArmor profile with its package | 1 | Our package sources |
| lintian-brush | Fixes simple lintian findings automatically | 1 | Our package sources |
| systemd-creds | Encrypts a service secret to the box's TPM | 1 | Services (a systemd feature; not used in `os/` today, searched) |
| sigsum | A small transparency log | 1 | Release signing (lesson 7) |
| bmaptool (package name to confirm) | Writes disk images to sticks much faster | 1 | Installer download page |
| paperkey | Prints a secret key in a form that survives on paper | 1 | Recovery kit, key ceremony |
| cargo-debstatus | Shows how much of a Rust program Debian already packages | 1 | Before agreeing to package a Rust program |

## 6. Things to verify in our own repo

Findings the talks and their checkers raised about us. Each was checked in the repo for this report, unless marked UNVERIFIED.

| # | Finding | Raised by | What I found | Status |
|---|---|---|---|---|
| 1 | The lock file pins an exact-midnight snapshot time, which may be a made-up time | Checker of [205](talks/0205-xLsNiAJnvao.md) | The pin is `20261111T000000Z` (`os/versions.lock.yaml`, `os/rootfs/debian.args`). On 2026-12-10 the service's own list had no such ID; the nearest real ones were `20261110T213526Z` and `20261111T023651Z`. The service still answers the midnight address, so builds work, but which snapshot it serves is the service's choice. | CONFIRMED |
| 2 | The CVE scan does not look inside Go and Rust programs | Earlier finding; [7](talks/0007-8hk8SLwR-Fc.md), [798](talks/0798-ab8qhP-Srk0.md) | `os/update/scan-rootfs.sh` calls the scanner with `--pkg-types os` (Debian packages only). Whether the SBOM lists the libraries inside those programs was not checked. | CONFIRMED (scan); UNVERIFIED (SBOM) |
| 3 | Our reproducibility check is "two builds in one place" | [209](talks/0209-afJEjSf1m2Q.md), [464](talks/0464-HKAC5NHEKww.md) | `os/rootfs/repro-check.sh`: same runner, same container, a pause so the clock differs; no diffoscope. | CONFIRMED |
| 4 | Our snapshot picker downloads with one plain request | Checker of [522](talks/0522-wtob_2d1JKI.md) | `os/update/pick-snapshot.py`: one request, 300-second timeout, no retry. The image build itself lets apt retry 8 times (`os/rootfs/sources/configure-apt.sh`). | CONFIRMED |
| 5 | The expiry check of package lists is switched off for everything in one build step | Checker of [1248](talks/1248-ER3mbtkvTV8.md) | `os/rootfs/sources/mkbase.sh` passes the switch for the whole base step; `configure-apt.sh` sets it per source, as the summary recommends. | CONFIRMED |
| 6 | Tools should not read the package database files directly | [844](talks/0844-1gwzfPPbXZA.md), [978](talks/0978-TnxTmPRpIHw.md), [1232](talks/1232-Y22RanNi5pw.md) | `os/update/scan-rootfs.sh` hands the raw `var/lib/dpkg/status` file to `check-security.py` and `debian-vex.py`. It is a copy inside an unpacked image, not a live box, so the risk is small; `dpkg-query` can read such a tree too. | CONFIRMED, low risk |
| 7 | Our generation number does nothing without an enforcer, and there is no revocation path | Checker of [122](talks/0122-x0uju0VOkGs.md) | `os/secureboot/README.md` says so in its own words ("nothing enforces it"; "work item O, not built"). | CONFIRMED |
| 8 | The certificate expiry check covers only the update-signing certificates | Checker of [122](talks/0122-x0uju0VOkGs.md) | `os/update/cert-expiry.sh` checks the update signer and its CA only. An expiry check for Secure Boot certificates was not found in `os/update/`. | CONFIRMED |
| 9 | The Pi 5 board uses the maker's kernel, not Debian's | Checker of [947](talks/0947-Og8g1q8k-fc.md) | `os/boards/rpi5/fetch-rpi.sh` takes kernel packages from Raspberry Pi's archive. | CONFIRMED |
| 10 | The key ceremony laptop goes online once | Checker of [132](talks/0132-hQ4_tSJ4hi4.md) | `os/update/CEREMONY-RUNBOOK.md` step 1 installs tools on the live laptop "while online" before the offline part. | CONFIRMED |
| 11 | No test wipes the firmware's settings | [279](talks/0279-_d0jlVI26mU.md) | No such case in `test/qemu/CRITERIA*.md`; other test files were not read in full. | Not found; UNVERIFIED |
| 12 | The build machine for the base step should hold the same package versions as the target | [387](talks/0387-_N_al1VK-WM.md) | `mkbase.sh` points the build container's apt at the same snapshot, but the container starts from a Docker Hub Debian image. Whether the versions match was not compared. | UNVERIFIED |
| 13 | Is the installer image and update bundle also covered by the reproducibility check? | [941](talks/0941-F8_wUWibrO8.md) | `repro-check.sh` compares the root file system tar and its ext4 image only, by its own header. | CONFIRMED (not covered) |
| 14 | Is the apt bug with native snapshot support fixed in Debian 13? | [205](talks/0205-xLsNiAJnvao.md) | Not checked; our build uses dated addresses, which work on every apt. | UNVERIFIED |

## 7. Conflicts with founder decisions

**No talk argues against a recorded decision outright.** Four points lean against a detail. They are flagged here and not reopened.

| Decision | What the talks say | Note |
|---|---|---|
| D-043, the open default that the kernel-signing key lives in a CI environment so nightly updates are signed without a person (D-043 marks it "Assumed, needs Zeus") | Debian keeps its signing keys in hardware only ([859](talks/0859-_3mwK6AXo_k.md)). One talk raises a human look before a real-key signature, because a bad published signature can only be undone by revocation ([954](talks/0954-Rg1q8A5QTQY.md)) | Points against the assumed default, not against D-043 itself |
| D-019 and D-043, owner keys with no Microsoft-signed first stage | Own keys do not scale to thousands of unknown machines without an enrolment step; two talks keep a Microsoft-signed path as a fallback for firmware that blocks enrolment ([122](talks/0122-x0uju0VOkGs.md), [859](talks/0859-_3mwK6AXo_k.md), [954](talks/0954-Rg1q8A5QTQY.md)) | A scaling warning; the summaries list it as "watch" only |
| D-010 and D-031, key ceremony on an offline PC | The root DNS key ceremony runs on a diskless Debian live image rebuilt from the snapshot service ([132](talks/0132-hQ4_tSJ4hi4.md)). Building our own stick with the tools baked in (the summary's note) would remove our runbook's one online step | Does not conflict with the decision; an option for the next ceremony |
| Standing rule "never weaken a test" (no D-number) | A Debian planning session proposes blocking on regressions only ([1053](talks/1053-KfWbZE1J8x8.md)), and one talk's pattern is an explicit, reviewed known-failures list in place of loosened tests ([1077](talks/1077-yy-vxXx1JtM.md)) | The summary of talk 1077 itself marks this "founder call" |

Two exceptions to the Debian-native-first rule are confirmed by talks rather than challenged: k3s from upstream, because Debian packages only the Kubernetes client ([41](talks/0041-jATLlRjSj-k.md)), and the Pi boot firmware, which is closed and non-free ([810](talks/0810-AOxYftlVprU.md)). The Pi 5 maker's kernel (section 6, row 9) is the one place where two summaries point the other way ([810](talks/0810-AOxYftlVprU.md), [947](talks/0947-Og8g1q8k-fc.md)); it is an exception to record, not a decision conflict.

## 8. What the talks are NOT good for

Nineteen of the 95 scored 1 or 2 after reading. The first ranking was made from titles alone, so some talks promised more than they held. The second reader also corrected most summaries (a few were clean); the corrections are listed per talk in the study's results file.

| Talk | Score | Why it scored low |
|---|---|---|
| [New Directions in Rust packaging - workshop](talks/0004-tZAdh8zcZ68.md) | 1 | A working argument between two packaging groups; nothing decided |
| [Salsa CI BoF](talks/0009-xiuNqbA9KEc.md) | 2 | A question hour with no news; the pipeline needs GitLab |
| [What I Learned while rewriting the d/copyright file for rsync](talks/0012-nmzBj5MOGMI.md) | 2 | A newcomer's story; thin on answers |
| [Kubernetes in Debian: A Resurgence from the Ashes](talks/0041-jATLlRjSj-k.md) | 2 | Debian ships only the client; it confirms our k3s route |
| [Debian Policy & Developer's Reference BoF](talks/0186-jj41oaH9l4A.md) | 2 | An open session asking for help writing Debian's rule books |
| [Meet the ftpteam](talks/0190-FZ-axj5vuWs.md) | 2 | Debian's internal entry gate for new packages |
| [Beyond Yocto: Exploring Debian for Embedded Linux Development](talks/0203-7nnAC5iECK0.md) | 2 | A beginner comparison that confirms what we decided |
| [How do Rust packages get into Debian ?](talks/0225-AuulizRly3U.md) | 2 | Mostly Debian-internal; one useful check |
| [Chatting with ftpmasters](talks/0333-9YDdoFAQI1g.md) | 2 | One developer's complaint; the team it was aimed at did not answer |
| [State of Stateless - A Talk about Immutability and Reproducibility in Debian](talks/0349-BmgY6mQiZMg.md) | 2 | A beginner tour; the first ten minutes of the transcript are unusable |
| [Create YOUR custom Debian image with recipes](talks/0511-zQYIpaSi0oI.md) | 2 | Presents a build tool we do not need |
| [Workshop: Making your own Debian Distro](talks/0572-2GHAP-X9LTc.md) | 2 | A first-steps workshop; shows hand-editing habits we avoid |
| [Debian Go packaging team BoF](talks/0798-ab8qhP-Srk0.md) | 2 | A team meeting from 2019; the recording starts mid-discussion |
| [An infrastructure on containers to build your own Debian based distro](talks/0809-Zef4mTYC4rk.md) | 2 | A build farm too heavy for our few packages |
| [Debian on the Raspberryscape](talks/0810-AOxYftlVprU.md) | 2 | Short; we already follow both lessons |
| [Essential Ingredients For Debian System Images In Minutes With Debos](talks/0840-Cn3F-kPD4x4.md) | 2 | A build tool we do not need; one tip (faster stick writing) |
| [News from the APT team](talks/0978-TnxTmPRpIHw.md) | 2 | Mostly 2018 history |
| [Techniques for using git for Debian packaging](talks/1098-yhoxXfSHc7Y.md) | 2 | A discussion around one tool; the upload parts are not for us |
| [Debian Package Infrastructure walk through](talks/1320-Am6tuRX0qTI.md) | 2 | Debian's internal plumbing, which we do not run |

## 9. What comes next

The remaining tiers of the DebConf channel (strong, useful and background talks) will be summarised with the same method, and this report will be redone when they are in.
After that come the other sources: All Systems Go!, the RAUC talks, the FOSDEM tracks and MiniDebConf.
