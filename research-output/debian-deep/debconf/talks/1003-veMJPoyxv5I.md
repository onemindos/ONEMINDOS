<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reproducible Builds - A tale of three developers

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=veMJPoyxv5I |
| Event and speaker | MiniDebConf Curitiba 2018 (from the archive link). Speaker introduces himself as Holger, a Debian developer since 2007 who runs jenkins.debian.net and helps run piuparts.debian.org. He uses slides by Chris Lamb (heard as "Chris Lump"). |
| Length | 58 minutes |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — explains exactly why our image must rebuild bit-for-bit and names the tools (reprotest, diffoscope, disorderfs) that would make our existing check much stronger |

## The answer first

Reproducible builds means: same source plus same build environment always gives the exact same bytes, so anyone can rebuild and compare hashes. That catches a blackmailed developer, a hacked build server, or a tampered laptop. The talk explains the threat, the usual causes of differences (time, file order, locale, build path, user names), and Debian's tools.

The single most useful thing for OneMind: our image already has a "build twice, compare hashes" check, but it only changes the clock between builds. We should vary more things the way Debian's test farm does (time zone, locale, umask, build path, file order, user), and run diffoscope automatically when hashes differ so the cause is shown, not just the failure.

## What the talk says

- [01:10] Speaker background: Debian user for about 23 years, worked on DebConf organising, the video team, Debian Edu, piuparts (tests install, upgrade and removal of packages) and jenkins.debian.net (a test farm with about 1,300 jobs, about 200 for reproducible builds).
- [04:22] Three stories. Alice, a developer, is blackmailed into shipping binaries that do not match her public source. Bob runs build servers that get hacked. Carol's laptop is tampered with while left alone (an "evil maid" attack). In each case people review clean source but install poisoned binaries.
- [08:21] The fix: build from the same source in the same environment and demand bit-for-bit identical output. If independent builders get the same hash and one does not, that one is compromised. Knowing tampering will be caught also discourages attacks.
- [10:11] It is not just "can build again"; the whole package (binaries, docs, scripts, images) must be identical, because writing code to ignore parts does not scale and can be buggy.
- [11:20] Common causes of differences: random hash or dictionary order, parallel builds, timestamps, the build folder path leaking into binaries, file systems listing files in different orders, user and group names, environment variables.
- [12:32] Side benefits: tiny, reviewable diffs for security updates; better build caches (Google does it to save compile time); spotting broken build environments; finding unused build dependencies.
- [13:58] Bugs found along the way: a "secret" that was the same on every install, man pages that changed with locale, and a test that failed randomly about 0.46% of the time.
- [15:46] Debian's "torture test" since 2014: two builds that differ in date (one a year and a month in the future), host and domain name, file system, file order via disorderfs (a FUSE file system that shuffles directory order), time zone, locale, user and group IDs, kernel and CPU type.
- [17:10] Results: about 24% of packages reproducible at the start, about 93% of roughly 25,000 now in testing (about 88% in unstable, where the build path is also varied). He wants real fixes rather than forcing UTC and one locale for everyone.
- [20:17] The farm also tests coreboot, OpenWrt, NetBSD, FreeBSD, Arch Linux and F-Droid; it is now a cross-distribution project. Tails went further to reproducible installation: package install scripts create folders with timestamps and users whose IDs depend on install order, which Tails fixed.
- [22:35] .buildinfo files record the exact list of packages used for a build so the environment can be recreated later. Actually re-checking archive packages in practice is still mostly undone.
- [24:32] diffoscope: a deep diff tool that unpacks nested formats (a .deb, its tar files, a PDF inside, a PNG inside that) and shows where they differ, in text, HTML or JSON. It handles ISOs, file systems, directories, RPMs and more; a full install pulls in about 1.5 GB of helpers; there is an online version. A plain hash comparison decides "reproducible"; diffoscope explains why not.
- [28:32] Limits: it does not prove source code is safe. Prompting users to install unreproducible packages is a poor interface; better to make everything reproducible.
- [29:49] To do: toolchain issues (GCC leaking build paths, documentation tools), stronger Debian policy (since DebConf17 it says packages "should" be reproducible; they want "must", though release-critical packages like the kernel would be waived anyway), and beating "trusting trust" (a compiler hiding a backdoor in itself) with two small compilers that build each other.
- [32:30] Tips: gzip needs the -n flag to drop timestamps; an example package of common problems exists; weekly blog, IRC channels. About 2,000 patches merged, 800 still waiting.
- [34:26] The Linux kernel itself is reproducible, but the Debian kernel package was not at the time because of documentation-generation problems (speaker's recollection, hedged).
- [18:22] The build path is the biggest open cause: it leaks into compiled objects and man pages. Debian's testing results do not vary it (93%) while unstable does (about 88%); the easy fix is to always build in the same fixed path.
- [39:15] Time zones are varied by a full day (GMT-12 versus GMT-14), so a build date that differs by exactly one day points at the time zone.
- [34:49] Q&A: reprotest (in Debian) runs builds with the variations and can narrow down which variation causes a difference; every upload is also tested automatically and shown on tracker.debian.org. Reproducibility cannot tell you whether your own running system is compromised. Answers also cover non-maintainer uploads (fixes uploaded by someone other than the maintainer) to unblock patches, and why results can differ by architecture (for example a 32-bit versus 64-bit kernel on i386).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the double-build hash check for the rootfs and ext4 image | Take (we already do this) | Image build, CI | `repro-check.sh` builds twice with no cache from a pinned snapshot and SOURCE_DATE_EPOCH, and compares hashes |
| Vary more between the two builds: time zone, locale, umask, build path, host name, user | Adapt | Image build, CI | Our check only changes the clock; the talk shows most hidden differences come from the other variations |
| Run diffoscope on the two outputs when hashes differ and save the HTML report as a CI artifact | Take | CI | A hash only says "different"; diffoscope says where and why |
| Build our own .deb packages with reprotest before publishing | Take | Our .deb packages and kits | Same tool Debian maintainers use; finds which variation breaks the package |
| Check "reproducible installation": fixed user and group IDs and no install-time timestamps in the image | Adapt | Rootfs layers | Tails found install scripts create users in random order; a read-only image must be identical every build (our note: sysusers or fixed UID tables) |
| Keep a full package manifest per image as our ".buildinfo" | Take (partly done) | SBOM, release | Lets anyone recreate the exact environment; pinned snapshot plus SBOM already covers much of this |
| Use gzip -n (or equivalents) anywhere our own scripts compress files | Take | Build scripts | Named directly in the talk as a common cause |
| Invite an outside rebuild of release images and publish matching hashes | Watch | Release, signed images | Independent rebuilders are the whole point; useful once releases are signed (our note) |

## Debian packages, tools and commands named

- diffoscope — deep, format-aware diff tool — talk implies it is in Debian and other distributions
- reprotest — builds a package twice with varied environment — talk says it is in Debian
- disorderfs — FUSE file system that shuffles directory order — written by the team (Debian packaging not stated)
- .buildinfo files — record of build environment packages — Debian format
- piuparts — tests package install, upgrade, removal — run at piuparts.debian.org
- jenkins.debian.net — Debian test farm — Debian infrastructure
- tracker.debian.org — package status page showing reproducibility — Debian infrastructure
- gzip -n — compress without storing name and time — standard tool
- debhelper (heard as "stephelper") and CDBS — packaging helpers mentioned in passing
- Bazel — Google build tool designed for reproducible builds — Debian status not stated

## Open questions and things to verify

- Numbers (93% testing, 25,000 packages, 2,000 patches) are from early 2018. Current Debian figures differ; check the reproducible-builds site before quoting (our note).
- The talk says re-checking archive packages in practice was still mostly undone; since then Debian has added independent rebuilders (our note, verify the current service names).
- Whether Debian policy now says "must" instead of "should": not stated in the talk; verify.
- Speaker names: "Luna" is most likely Lunar, who started the effort; "Lumbee" UNCERTAIN; "Mattia" likely a team member. The Debian Edu and piuparts roles are as he said them.
- Whether our repro-check can add build-path and locale variation inside Docker buildx without breaking the cache design (our note): needs a trial.

## One line from the talk

"Diffoscope is the tool to investigate why something is not reproducible."
