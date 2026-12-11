<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reproducible buster

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jhHfA2sCIgw |
| Event and speaker | MiniDebConf Hamburg 2018 (per the archive link); the Reproducible Builds team, introduced as Holger plus three co-presenters (names heard as Steven, Chris and "Jartan", UNCERTAIN) |
| Length | 36 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — confirms why we build images twice and compare, and names the gaps (installer images, buildinfo) that still matter for a signed image |

## The answer first
Reproducible builds mean anyone can rebuild the same source and get byte-for-byte the same result,
which, in our view, lets outsiders check that nobody slipped something into the binaries (our note). This 2018 status talk says Debian was
about 93% reproducible in tests, but installer images were not, buildinfo files were not public,
and the infrastructure lagged. For OneMind: we already build our rootfs twice and compare hashes.
The most useful next step is to extend that check to the whole installer image and run diffoscope
on any mismatch, as the talk suggests for Debian's own installer.

## What the talk says
- [00:35] Goal of Reproducible Builds: anyone can recreate identical binary packages from a given source. The team wants "free software" to come to mean "reproducible" too.
- [01:37] News since the Montreal conference (heard as "DEFCON 70", so DebConf17 is our inference): moved to Salsa (Debian's GitLab), held a summit in Berlin (heard as "tiered", probably third), picked a new logo.
- [02:33] GCC upstream merged a "macro prefix map" option. Build paths (the folder you compile in) leak into binaries through macros like `__FILE__`, so two people get different results. The option rewrites those paths to a fixed value.
- [04:08] For buster they still rebuild in the same path as the original build, otherwise the score would drop from about 93% into the 80s. They call this a shortcut and want a real fix in all compilers, long term.
- [05:03] Side benefit found: with a reproducible package you can drop a build dependency and see if the output changes. If not, the dependency may be unneeded, or a feature was silently not built.
- [06:05] Other projects: Arch Linux about 80% with a modified package manager, openSUSE 93%, NetBSD and FreeBSD potentially 100%; Tails made its whole install image bit-for-bit reproducible; OpenWrt does this for some images.
- [07:28] After Montreal, Debian Policy gained a "should be reproducible" rule. It is a recommendation, not a hard requirement.
- [07:51] Gaps: debian-installer (d-i) images are not reproducible and nobody is working on it; an easy start is build twice, run diffoscope (a tool that shows exactly how two files differ), and fix. CD images could be assembled reproducibly like the Tails ISO. Tests compare their own two builds, not against the real archive packages.
- [08:59] Funding from the Core Infrastructure Initiative ended late 2017; progress slowed and test hosts (54 of them) need care. The speaker says the 93% figure overstates reality without infrastructure and "must" policies.
- [11:29] Blocker bugs: source-only uploads produce an extra amd64 .buildinfo file (record of the exact build environment) that the archive (dak) then rejects on the real build; binNMUs (rebuilds without a source change) reuse the same timestamp (SOURCE_DATE_EPOCH) so different files share a modification time, which confuses rsync and also breaks multiarch.
- [13:32] Buildinfo files should be published (a buildinfo.debian.net service as a workaround, later in the archive itself); security updates need their own handling because the security host is embargoed. Stretch was reproducible "in theory", buster "should" be, bullseye maybe.
- [18:02] About 500 reproducibility patches sit unapplied in the bug tracker (a later speaker at 29:57 says closer to a thousand); maintainers are invited to do NMUs (uploads by non-maintainers) regularly.
- [18:20] Q&A on big packages like Thunderbird and Firefox: needs upstream buy-in; Tor Browser made Firefox reproducible in 2012 but it regressed, so reproducibility must be tested continuously. Suggestion: focus first on the roughly 50 unreproducible packages in a basic install.
- [23:13] Proposal to block unreproducible uploads: technically possible, but would lose Firefox and maybe the kernel; the release team would override it anyway. Opt-in blocking per maintainer was floated.
- [26:37] Tools for maintainers: reprotest builds a package twice with varied environments (time zone, locale, fake time) and narrows down which variation breaks it; it adds build time and can cause failures from fake time. You can only prove something is not reproducible, never that it always is.
- [31:10] A simple check for a patch: the patch author says what hash the build should give, and if you get the same hash it worked; if not, suspect your build environment. The test setup builds with German, French, English and Italian locales; some packages fail only with others such as Finnish.
- [14:43] Reproducible security updates are possible since stretch in the toolchain, but the infrastructure lacks it: buildinfo files must be kept outside the embargoed security host.
- [32:23] Funding question: each sponsor needs its own message (compliance, security, faster builds, easier audits); the team prefers broad research funding.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep building the rootfs twice from a pinned snapshot with SOURCE_DATE_EPOCH and comparing hashes | Take — we already do this (our note: os/rootfs/repro-check.sh) | Image build, CI | Our repro check does the talk's build-twice-and-compare |
| Extend the twice-and-compare check to the full signed installer image and RAUC bundle, not just the rootfs | Adapt | Installer, update bundles | The talk's main gap was installer images; ours is what users actually flash (our note) |
| Run `diffoscope` automatically when the two builds differ and attach its report to the CI log | Adapt | CI | Our check currently prints only the first differing tar entries (our note); diffoscope gives a deeper report |
| Use `reprotest` on our own .deb packages (vary locale, time zone, build path) | Adapt | Our .deb packages | Catches leaks like build paths and locale; expect some fake-time noise |
| Publish a buildinfo-style record (snapshot date, tool versions) next to each image and SBOM | Adapt | Release, SBOM | Lets outsiders rebuild and check our image (our note) |
| Watch Debian's own reproducibility status for trixie packages we ship, especially the kernel and big apps | Watch | Image contents | Our image can only be as reproducible as its inputs; numbers here are from 2018 |
| Block releases on unreproducible packages | Not for us (yet) | CI gate | The talk shows hard blocking is impractical; flag and track instead |

## Debian packages, tools and commands named
- GCC macro prefix map (`-fmacro-prefix-map`) — rewrites build paths in macros — GCC upstream change
- diffoscope — shows in depth how two files or images differ — named as the tool to use
- reprotest — builds twice with varied environments — said to be in Debian
- pbuilder, piuparts (heard as "PU parts", UNCERTAIN) — build in a clean chroot; test install/remove — Debian tools
- sbuild, dput, dpkg — builder, upload tool, package tool — involved in the buildinfo bug
- dak — Debian archive software
- .buildinfo files, buildinfo.debian.net — record of build environment and a service to publish them
- SOURCE_DATE_EPOCH — fixed timestamp for builds
- binNMU — rebuild without source change
- rsync — file sync tool affected by identical mtimes
- tests.reproducible-builds.org — Debian's reproducibility test results site
- Salsa — Debian's GitLab
- debian-installer (d-i), Debian CD images — installer media named as not reproducible

## Open questions and things to verify
- All figures (93%, 500 patches, 54 hosts) are from 2018; current Debian status is very different (our note, verify on the reproducible-builds site).
- Whether d-i images, buildinfo publishing and the binNMU timestamp bug were fixed since is not covered.
- Co-presenter names are garbled (UNCERTAIN); only "Holger" is clear.
- Our repro check compares the rootfs tar and rootfs.ext4 (our note); whether it covers the EFI/GRUB pieces, the signed installer and the RAUC bundle is not checked here.

## One line from the talk
"You can only prove that something is not reproducible."
