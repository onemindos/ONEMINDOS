<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reproducible Builds status update

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=PJSefKKlGzg |
| Event and speaker | DebConf16, per the archive link in the transcript header. Speaker: Chris Lamb (introduced by the session chair; heard as "Chris Lam"). He says co-presenter Holger was ill. |
| Length | 44 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — names the exact Debian tools for proving an image is reproducible; our build-twice check can use more of them |

## The answer first

Reproducible builds means anyone can rebuild a package from its source and get a bit-for-bit identical file, so a hidden change on one build machine shows up. This 2016 status report explains why it matters and lists the tools Debian built for it: diffoscope, reprotest, disorderfs, strip-nondeterminism, SOURCE_DATE_EPOCH and .buildinfo files.

OneMind already builds its root filesystem twice in CI and compares hashes. The most useful next step: when the two builds differ, run diffoscope to show why, and make the second build vary more (time zone, locale, directory order, user) the way Debian's test farm does, so we catch problems before an owner's box does.

## What the talk says

- [00:32] The speaker stresses this is a team effort and thanks contributors in the room. He joined the effort in January 2015 after a package he rebuilt did not match its earlier checksum.
- [01:53] Why it matters: free software lets you read the source, but most people install binaries. You cannot easily know the binary really came from that source.
- [03:01] The answer: make every rebuild give the same result on any day and machine, then let several independent people compare. An attacker would need to compromise all of them at once.
- [04:11] Side benefits: catches a polluted build environment, network access during builds, general non-determinism; lets embedded teams rebuild old versions to check their pipeline; makes it easy to see if a toolchain change actually changed the output.
- [05:32] Status: Debian testing over 90% reproducible on amd64, unstable about 88%, but only with three dpkg patches from the team's own archive. Without them a normal build gives 0%.
- [07:31] Agreements: a fixed build path (binaries often record the folder they were built in), and the .buildinfo file, which records the exact build environment and dependency versions so a build can be repeated later.
- [08:17] They pushed a GCC change so the __DATE__ and __TIME__ macros respect a fixed date, instead of patching each program.
- [08:47] Tools: diffoscope (a deep diff that unpacks archives, packages and ISOs layer by layer, also online); disorderfs (a FUSE filesystem that returns directory entries in random order); reprotest (builds a package twice with variations on your own machine); strip-nondeterminism (removes timestamps and similar noise from files like ZIP and JPEG).
- [10:48] SOURCE_DATE_EPOCH: an environment variable that gives the build a fixed date, normally taken from the last changelog entry. Also usable to seed randomness, so output is stable per version.
- [11:56] Test farm: three suites, three architectures, several distributions. The second build changes user, locale, time zone and more; CPU type and filesystem were planned. ext4 tends to list files in creation order while btrfs does not, so disorderfs forces programs to sort explicitly.
- [14:11] Beyond Debian: other distributions, Tails and Tor, even Homebrew. A cross-distribution summit was held in Athens. Tests moved to a distribution-neutral reproducible-builds.org address.
- [16:06] How to help: fix your own packages, upstreams should stop embedding current dates and use SOURCE_DATE_EPOCH, and the .buildinfo format needs documentation.
- [18:09] Q&A on stretch: landing the dpkg patches is the main step; a fully reproducible release would need a full rebuild of the archive a day before release. Discussion of whether uploaded binaries should be thrown away and rebuilt; if builds are reproducible, where a binary was built matters less.
- [28:28] A comment relayed from IRC (heard as "Guilhem", UNCERTAIN) says sid is already reproducible from the dpkg point of view: two builds in a row on the same setup match with dpkg 1.18.8; one patch is only needed with a different umask, and the .buildinfo is needed to rebuild later on a different setup.
- [22:31] A GPL-enforcement worker says diffoscope helps prove a vendor's source does not match its binary. Ideas: show checksums of embedded blobs in diffoscope output.
- [26:24] The Debian Linux kernel package was made reproducible (credit to Ben Hutchings). Unknown causes are tracked in a categorised file; about 200 packages share a Sphinx documentation issue.
- [29:08] Not yet done: comparing farm builds against the archive's binaries, and comparing architecture-independent packages built on different architectures (prompted by u-boot building different targets per architecture).
- [31:21] Ideas raised: a pre-upload check (a dput target that rejects non-reproducible uploads; the team pointed to reprotest for local testing and welcomed a contribution to its Jenkins), email alerts (32:54) when a package stops being reproducible, and later making reproducibility regressions block migration to testing.
- [34:17] No backdoored packages found, but many oddly broken ones. Weirdest bug: a dh-python build that finished in under a second picked Python 2 or 3 at random for script headers.
- [36:17] Monoculture worry: identical binaries everywhere. Reply: the gain outweighs edge cases like grsecurity's randomised kernel layouts; you can still choose a random seed and verify with it.
- [40:22] A reproducible netinst installer image would need deterministic maintainer scripts (the install-time scripts in packages); the speaker guessed five years, and an audience member volunteered to try within one.
- [40:36] The same maintainer-script problem blocks reproducible bootstrapping of a system; someone in the room said they have a working but ugly branch for a reproducible bootstrap (speaker not identified). Relevant to any mmdebstrap-style image build (our note).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build the root filesystem twice and compare hashes in CI | Take (we already do this: a repro check runs in CI with a pinned SOURCE_DATE_EPOCH) | Image build, CI | The core idea of the talk. Keep it as a release gate. |
| Run diffoscope on the two outputs when they differ, upload its report | Adapt | CI reproducibility job | Today our check prints the first differing tar entries; diffoscope explains the cause inside ext4, deb and squashfs layers. |
| Vary the second build: TZ, LC_ALL, umask, user, build path, and directory order (disorderfs) | Adapt | CI reproducibility job | Two identical builds a few seconds apart hide many bugs the Debian farm catches with variations. |
| Use reprotest and strip-nondeterminism for our own .deb packages and kits | Take | Our .deb packages, kits | Our own Go and Python packages are where non-determinism will come from; Debian ships tools for it. |
| Keep a .buildinfo-style record per image (exact package versions and tools) next to the SBOM | Adapt | SBOM, release metadata | Lets anyone repeat the build later; pairs with our pinned snapshot. |
| Check that first-boot and maintainer scripts do not write random or dated data into the read-only root | Watch | Rootfs, firstboot | The talk names maintainer scripts as the main blocker for reproducible system images. |
| Later: let an outside party rebuild our release and publish matching hashes | Watch | Release, TUF metadata | The trust gain comes from independent comparisons, not from our own CI alone. |

## Debian packages, tools and commands named

- diffoscope — deep, recursive file comparison — Debian team tool, online version too.
- reprotest — build twice with variations and compare — defined by the team, work starting then.
- disorderfs — FUSE filesystem with random directory order — Debian team tool.
- strip-nondeterminism — removes timestamps and noise from common file formats — Debian team tool.
- SOURCE_DATE_EPOCH — fixed build date variable — specification by the team.
- .buildinfo — record of the build environment — format defined with Debian.
- dpkg — Debian package tool; reproducibility patches discussed — in Debian.
- GCC — C compiler; __DATE__/__TIME__ change sent upstream — in Debian.
- pbuilder — clean-room package builder (mentioned in passing) — in Debian.
- dput — package upload tool — in Debian.
- dak, britney — archive and migration tools — Debian infrastructure.
- dh-python — Python packaging helper — in Debian.
- Sphinx — documentation generator — in Debian.
- linux (kernel source package), u-boot, grsecurity — mentioned as examples.
- Jenkins — runs the team's test farm.
- netinst, debian-installer, udebs, debootstrap — installer pieces discussed for reproducibility.

## Open questions and things to verify

- The talk is from 2016; percentages and the dpkg patch status are long out of date (our note: the dpkg changes landed later; check current numbers on reproducible-builds.org).
- Whether reprotest can drive a whole image build (not just one package) is not covered; we would likely script variations ourselves (our note).
- Whether our assemble step (ext4, partition tables, signatures) stays byte-identical across machines, not only across two runs on one CI runner, is not tested by our current check.
- The name relayed from IRC sounded like "Guilhem" (dpkg developer). UNCERTAIN.
- "Profit Bricks" and the ARM sponsor names were hard to hear. UNCERTAIN.

## One line from the talk

Repeated builds "will always produce the same result", whatever day or machine.
