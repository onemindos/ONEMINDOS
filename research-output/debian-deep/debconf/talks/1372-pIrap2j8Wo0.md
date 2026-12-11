<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reproducible Builds for Debian, a year later

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=pIrap2j8Wo0 |
| Event and speaker | DebConf14, 2014 (from the archive link in the transcript header). Speaker's name not stated in the talk; the speaker says they work on the Tor project and started Debian's reproducible-builds effort a year earlier. Audience voices include Colin, Russ, Paul and Zach (as heard). |
| Length | 44 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — the clearest plain explanation of why builds drift and how to fix each cause; maps straight onto our image and .deb builds |

## The answer first
This talk explains why reproducible builds matter (anyone can check a binary matches its source) and lists the
usual causes of drift: timestamps, build paths, file order, locale, hostname and user name. Debian's early experiment
got 62 percent of 5,151 sampled packages building identically twice. For OneMind, the lesson is to treat every
drift as a bug, fix it at the tool, and make "rebuild from recorded inputs and compare" a release gate.
Our rootfs check already does part of this; the next step is a second, independent builder and a diff tool on failure.

## What the talk says
- [00:00] Reasons for reproducible builds beyond security: proof that packages really build from source, Multi-Arch "same" packages must be byte-identical across architectures, smaller update deltas, and checking that build profiles (reduced builds for bootstrapping new architectures) produce the same files.
- [02:19] Origin: the Tor Browser team made its build deterministic, inspired by Bitcoin. Now one person uploads the large build, others rebuild on their laptops and only upload a signed checksum file. If many people get the same hash, a compromise is very unlikely.
- [04:29] The idea is old: a 2007 Debian mailing list post asked for it and got a cool reception. A last-minute BoF the year before drew about 30 people and started the Debian wiki page.
- [06:23] Three steps: record the build environment, reproduce it, and remove needless variation. Debian records it easily (package names plus versions) and reproduces it with snapshot.debian.org (an archive of every package version ever uploaded).
- [07:51] Timestamps are the main enemy; the build time is not useful information inside software. Useful instead: source version or last commit time.
- [09:12] Build paths leak into binaries; an audience member adds that paths into developers' home folders are sometimes a security hole. File order from readdir (directory listing order) and locale (for example how sort orders accented letters) also leak. Hostname, uname and user name too.
- [11:13] Examples: gzip, ar, tar, zip and jar store timestamps by default; Javadoc writes dates into HTML. DWARF debug info (the debugging data inside programs) stores the source path, which also breaks -dbg packages.
- [13:27] Two approaches: the Tor/Bitcoin "cheat" of giving everyone the same VM (Gitian) plus libfaketime (a library that fakes the clock); the VM tool is heard as "Gitchin", most likely Gitian (UNCERTAIN), or fixing each tool so builds are deterministic anywhere. The speaker prefers the second for Debian and the wider free software world.
- [14:31] Fixes: build binutils with deterministic archives on, add no-timestamp options to tools like Javadoc, call gzip with -n.
- [16:35] The experiment (run on cloud VMs by David Suarez, as heard): build each package twice in a clean chroot, varying only time and build path. Patches: dpkg writes one timestamp for the whole .deb (passed by environment variable) and sorts files; debugedit (a Red Hat tool) rewrites paths in debug info, hooked into dh_strip, with a GCC flag to keep debug strings unmerged; deterministic binutils.
- [19:57] Result: 3,196 of 5,151 random source packages built identically, 62 percent. Main remaining failure: mismatched build IDs in debug info. Others: Haskell, PHP, gzip timestamps, Mono, docbook-to-man.
- [22:23] Idea (credited to a mailing-list contributor): one canonical build path, faked with proot (which uses ptrace and is not on all architectures). Another idea: dpkg-buildpackage exports GZIP=-n by default [24:12]; the speaker admits maintainers disliked the build tool setting compiler flags, and an audience member warns upstream build systems often ignore such variables. An audience member suggests stripping gzip timestamps after the fact in debhelper; the speaker likes it [25:19].
- [28:26] Other distributions: Fedora had a blog post, openSUSE has build-compare, and NixOS is very interested because identical outputs mean fewer rebuilds.
- [30:03] Long-term idea: developers upload the .changes with .deb checksums but not the .deb; a build server rebuilds and only accepts if hashes match. Multiple build servers in different places, or anyone using snapshot, could cross-check. .changes might carry several signatures.
- [33:29] Help wanted: triage with "diffp" (as heard; this became diffoscope, our note), add no-timestamp options upstream, write a script that takes a .changes, fetches exact dependencies from snapshot and rebuilds. The dream command, stated at the end, is a single dpkg-buildpackage option that rebuilds from a .changes file on any Debian system [43:03].
- [34:59] An audience member argues for a standard build environment so independent builds match with no log to replay; the speaker notes such an environment keeps moving as build dependencies change, and that tools like dh-buildinfo already log inputs.
- [40:22] Missing: an agreed definition of "reproducible" and a CI service that tries rebuilds. At [42:23] an audience member argues for documented steps and tools rather than a shared machine image, so each step can be verified.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Record exact inputs and rebuild from them (our note on what we do) | Take — we already do this | Image build | Our image is built from pinned snapshot.debian.org packages and a fixed SOURCE_DATE_EPOCH; the rootfs check builds twice and compares hashes. |
| Fix drift at the tool, not by faking the clock | Take | Image build, our .debs | Matches the talk's preferred route; avoid libfaketime-style workarounds in our pipeline (our note). |
| Add diffoscope output to the repro check on failure | Take | CI | Turns "hashes differ" into "this byte in this file differs"; diffoscope is the successor of the tool the talk calls diffp (our note). |
| A second, independent rebuild (different runner or the lab server) that compares hashes before a release is signed | Adapt | Release ceremony, TUF metadata | The Tor model in the talk: several builders, one upload, everyone signs matching checksums. |
| Publish build inputs with each release (snapshot date, package list, epoch) | Take | SBOM, release notes | Lets an outsider rebuild an image, which is the whole point for a sovereignty product. |
| Use reprotest on our own .debs (our note) | Watch | Package CI | Debian tool that varies time, path, locale and user between two builds, covering the causes the talk lists. |
| Fixed build path via proot | Not for us | — | The talk lists its downsides; Debian later preferred path-independent builds (our note). |

## Debian packages, tools and commands named
- dpkg / dpkg-buildpackage — package build tools; talk describes patches to them.
- snapshot.debian.org — archive of every package version; named as the way to rebuild environments.
- binutils (--enable-deterministic-archives), ar — toolchain; in Debian.
- gzip (-n), tar, zip, jar — archive formats that store timestamps.
- Javadoc, docbook-to-man, Haskell, PHP, Mono — sources of drift named.
- debugedit — Red Hat tool to rewrite debug paths; talk says it was used, not whether it is in Debian.
- dh_strip (debhelper) — strips debug info into -dbg packages; in Debian.
- sbuild, pbuilder, fakeroot, proot — build environment tools.
- libfaketime, Gitian — clock-faking library and the VM-based build used by Tor and Bitcoin.
- dh-buildinfo — records the build environment; mentioned by an audience member.
- dh-python — the speaker sent a reproducibility patch to it.
- "diffp" — diff tool for two .changes files (as heard; UNCERTAIN, later diffoscope).
- build-compare (openSUSE), NixOS — other distributions' efforts.

## Open questions and things to verify
- 2014 state. Since then: SOURCE_DATE_EPOCH became the standard, .buildinfo files are routine, diffoscope and reprotest exist, and Debian tracks reproducibility on its own test infrastructure (our note). Check current figures before quoting.
- The speaker says the earlier BoF was at "DebConf 14 in Switzerland"; Switzerland hosted DebConf13, so this is likely a mishearing or slip (UNCERTAIN).
- Speaker names: "David Suarez", "Stephane" and "Martin Ucker" are as heard (UNCERTAIN spellings).
- The 62 percent figure is from a random, non-representative sample, as the speaker admits.
- Does our CI ever run a rebuild on a second, different machine, or only twice on the same runner? Same-runner checks miss host-dependent drift.

## One line from the talk
"Timestamps in a build process are not a useful information to capture."
