<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Reproducible Builds: a verifiable path from source to binary (Spanish-language talk)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=DOiubNQzcSQ |
| Event and speaker | DebConf20 online; the speaker gives his name as Jonathan Bustillos Osornio (as heard) and says he is a Debian user since 2008 and a reproducible-builds enthusiast |
| Length | 42 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible). The talk is in Spanish. |
| Worth for OneMind | 4 — a clear checklist for making our image build byte-identical, which our trust story depends on |

## The answer first
A build is "reproducible" when anyone can rebuild from the same source and get a bit-identical result. The talk lists the usual causes of differences and the Debian tools that find and fix them. OneMind already has repro-check scripts; this gives a checklist and names diffoscope as the way to debug a mismatch.

## What the talk says
- [01:00] The problem: we read source but run binaries, so we must trust the build. Examples from a Chaos Computer Congress talk (31st edition): a one-bit difference in an SSH binary giving root [02:58], and a 2012 CIA presentation about malware aimed at Apple's Xcode compiler [03:47].
- [05:00] The goal is that anyone can rebuild identical binaries. Other projects did this (Bitcoin, coreboot, Tails, Tor, OpenWrt, BSDs). Debian work started in 2014.
- [06:43] Common causes of differences: timestamps, file order, randomness, temp paths, UUIDs, build path, time zone and locale, CPU-specific optimisation, version numbers made at build time.
- [08:22] Fixes: do not trust the network (verify checksums, keep a copy); process inputs in a fixed order (sort, set `LC_ALL=C`) [09:48]; take version and dates from source control or the changelog, not the clock [10:44].
- [12:16] `SOURCE_DATE_EPOCH` is an environment variable with a fixed reference time in seconds since 1970; tools use it instead of "now". Many distributions and tools support it [12:57].
- [17:23] Record the build environment: `.buildinfo` files list exact package versions, and old versions can be fetched from snapshot.debian.org [22:21]. Other approaches named: Gitian, Docker, Bazel, Vagrant.
- [23:43] Test by building twice with different variations. reproducible.debian.net tests about 1300 source packages a day [24:03]. Diffoscope shows deep differences (HTML or text); strip-nondeterminism normalises archives, jars, PNG, zip and gzip [28:19].
- [30:07] Status for the then-testing release (bullseye): about 94.9% of packages reproducible (27,742); Debian Policy has asked for reproducible packages since August 2017 [31:38]. Lintian cannot yet check reproducibility [38:35]; there is no automatic check, so a maintainer builds twice and compares by hand.
- [25:47] On reproducible.debian.net, about 82% of unstable packages for amd64 build reproducibly (the 94.9% above is for bullseye).
- [18:58] Distribute the build environment: record exact tool versions, ship the toolchain itself as a build product (OpenWrt does this), or use a fixed VM or container [19:26-22:00].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Make `SOURCE_DATE_EPOCH` and `LC_ALL=C` standard in every build step, own .debs included | Take | Image build, own .deb packages | Cheap and removes the commonest drift |
| Add a "build twice, compare with diffoscope" gate and keep the output when it fails | Adapt | CI, repro-check | The talk recommends build-twice-and-compare [33:28]; (our note) we have repro-check, and diffoscope gives readable proof for the founder |
| Publish a `.buildinfo`-style record per image next to the SBOM | Adapt | SBOM, signed release | (our note) Lets a third party rebuild from the same snapshot; the talk says .buildinfo plus snapshot.debian.org allows reinstalling the environment |
| Run strip-nondeterminism on own packages | Take | Own .deb packages | Normalises archives that would otherwise differ |

## Debian packages, tools and commands named
diffoscope, strip-nondeterminism, `SOURCE_DATE_EPOCH`, `.buildinfo`, snapshot.debian.org, reproducible.debian.net, lintian, debhelper, dpkg-dev, pbuilder (reproducible repo and custom config mentioned), faketime, Gitian, Bazel, Docker, Vagrant.

## One line from the talk
No quote used (Spanish talk, summarised in English).
