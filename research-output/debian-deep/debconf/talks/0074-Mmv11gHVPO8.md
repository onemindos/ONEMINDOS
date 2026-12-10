<!-- SPDX-License-Identifier: Apache-2.0 -->
# reproduce.debian.net - rebuilding what is distributed from ftp.debian.org

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Mmv11gHVPO8 |
| Event and speaker | DebConf 25; Holger Levsen, a Debian developer for 18 years (Debian user for 30), presenting the work of the Reproducible Builds team |
| Length | 25 minutes |
| Area | sec |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 3 — good news about the Debian packages we build on and one small tool to adopt; the rest is Debian-internal policy |

## The answer first
Debian now has an independent service that rebuilds the exact packages it ships and checks they come out identical,
bit for bit. For trixie it reports well over 90% of packages on each architecture. For OneMind this means the base
we pin is largely verifiable by outsiders. The most useful thing to do: run the small tool `debian-repro-status`
against our image and publish the percentage next to the SBOM, and keep an independent rebuild of our own image as a
release check.

## What the talk says
- [01:30] Background: the effort began at a DebConf 13 session. The team designed `.buildinfo` files (a record of the
  exact build environment) in 2014, which the speaker calls an early form of the SBOM (software bill of materials).
- [02:05] He credits many contributors and asks for applause and a moment of silence for Lunar, who started the work
  and died the previous November.
- [03:55] The problem: source is public, but most people install ready-made binaries, and nobody can easily prove the
  two match. That gap allows supply-chain attacks.
- [04:10] Definition: a build is reproducible when anyone, given the same source, build environment and instructions,
  gets bit-for-bit identical results. It does not make software secure; it is one building block.
- [05:15] By 2025 the idea is widely accepted; a US government directive asked for SBOMs and recommended
  reproducible builds.
- [06:00] Why it matters: developers' machines are attractive targets. He cites an example where a real SSH security
  flaw differed from the correct program by a single bit in the binary.
- [06:50] The usual causes of differences: timestamps, more timestamps, and build paths.
- [07:20] Already real in Debian: reproducible container images, reproducible live images, many individual packages,
  and a reproducible bootstrap of a base system.
- [08:00] The older test system (since 2015) builds each package twice with deliberate variations and compares. It has
  led to over 4,000 reproducibility bugs filed, most fixed. Because it tests the whole archive all the time, it
  also finds other bugs (about ten filed a day), mostly packages that no longer build from source.
- [08:50] New since the previous autumn: reproduce.debian.net runs `rebuilderd`, which builds once and tries to match
  what Debian actually distributes. Both systems will continue.
- [09:30] `rebuilderd` is written in Rust, about six years old, and also serves Arch Linux, Fedora and Tails. For each
  package it calls `debrebuild` (tool names garbled in the captions, UNCERTAIN), which recreates the original build
  environment from snapshot.debian.org and rebuilds, with no deliberate variations. This only became possible once the snapshot service, broken for some years, was repaired the year before.
- [11:00] Results: roughly 92% for architecture-independent packages and 90-something percent for amd64, arm64,
  armel, armhf, i386, ppc64el and riscv64. Missing: s390x, and suites other than trixie (unstable, security,
  proposed-updates, backports, the next release). He calls the Debian setup young: support for several
  architectures in `rebuilderd` still depends on a patch in progress.
- [12:45] He asks others to run their own rebuilders so nobody has to trust his instance alone.
- [13:10] Reaching 100% is a policy matter. Since 2017 Debian policy has recommended, not required, reproducibility. Next steps he hopes
  for: no regressions, new packages must be reproducible, and the release team blocking unreproducible packages from
  testing in the next cycle, with an allow list at first. He expects full coverage two releases later.
- [15:20] Of about 2,500 unreproducible architecture-independent packages, about three quarters share causes that can
  be fixed centrally once the next development cycle opens. For amd64 he gives about 1,200 unreproducible binary
  packages.
- [16:25] On trixie you can install `debian-repro-status` and run it to see how much of your own installed system has
  been reproduced; his laptop showed about 97%.
- [18:15] Q&A: he does not expect 100% in the next release; a few hard packages will stay on an allow list. The
  kernel, LibreOffice, Firefox and Chromium are already reproducible. After the goal is reached, constant testing is
  still needed or packages will regress; he hopes Debian's system administrators will run the service one day.
- [19:15] Q&A: NixOS has the same upstream problems and was measured at about 96% in a paper. Combining results from
  several rebuilders (trust if most agree) is wanted but has barely started; only JSON output exists. Something
  reproduced today can usually be reproduced later, but there is no guarantee years on; another developer is
  test-rebuilding trixie as it would be at the end of its supported life to find such bugs early.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run `debian-repro-status` on the built image and record the percentage with the SBOM | Take | Image build, release notes | One Debian-native command; gives owners a plain number for "how verifiable is my box". |
| Keep the twice-built, byte-compare check of our rootfs | Take (we already do this) | Image build (`repro-check`) | Same method as Debian's older test system; it guards our own layer. |
| Add a "rebuild on a second machine and match the released hash" check before a signed release | Adapt | Release signing, hardware lab | This is the newer rebuilder idea applied to our image: proves the published artifact, not just that two local builds agree (our note). |
| Emit and keep `.buildinfo` files for our own .deb packages and kits | Adapt | Our .debs, kits | Lets anyone rebuild them later with the same inputs; pairs with the SBOM. The talk presents `.buildinfo` as Debian's record for this; applying it to our packages is our note. |
| Keep a local copy of the exact snapshot packages each release was built from | Adapt | Pinned snapshot, offline packs | The talk says the snapshot service was broken for years; our reproducibility depends on it (our note: verify what we mirror today). |
| Run our own `rebuilderd` for Debian packages | Not for us | — | The speaker asks more people to run instances so nobody must trust his alone. For now it is too heavy for us and we benefit by reading the results; revisit when we have spare lab capacity (our note). |
| Follow the release team's plan to keep unreproducible packages out of testing | Watch | Next base release | Raises the floor of the next Debian base without work from us. |

## Debian packages, tools and commands named
- rebuilderd (with rebuildctl and workers) — service that rebuilds distributed packages and compares — the talk says it can be installed with apt
- debrebuild — recreates a package's original build environment from its buildinfo and rebuilds — used by rebuilderd; part of Debian tooling
- debootstrap / mmdebstrap — tools that create the base system for the rebuild — heard unclearly (UNCERTAIN which one; our note: possibly `debootsnap`, verify)
- snapshot.debian.org — archive of every past package version — Debian service
- debian-repro-status — reports how much of the installed system is reproduced — installable on trixie per the talk
- .buildinfo files — record of the build environment — produced by Debian package builds
- reproduce.debian.net — the rebuilder instance and its graphs — Debian-related service
- debvm — tool to build Debian virtual machines; said to bootstrap reproducibly, with a pending fix for its container
- britney — the release team's migration tool, mentioned in a question
- Hercules — s390x emulator, rejected as too slow

## Open questions and things to verify
- Exact percentages per architecture were shown on slides and only loosely spoken; check the live site.
- Release names were garbled: "40" and "4K" are almost certainly forky, the release after trixie (UNCERTAIN in places).
- Whether the multi-architecture patch for rebuilderd landed, and whether security and proposed-updates suites are now
  rebuilt. Those suites matter to us because our image pulls security fixes (our note).
- Whether the release team's rule on unreproducible packages is now in force.
- The name of the alternative rebuilder software and of the second web front end were not clear (UNCERTAIN).
- Our own check: which packages in our image are in the unreproduced few percent.

## One line from the talk
"Do you really want to trust me? Don't."
