<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building packages on top of Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=UhP2hjSFD3M |
| Event and speaker | MiniDebConf Regensburg 2021 (from the recording's archive path and the host's intro); Philipp Hahn of Univention GmbH |
| Length | 19 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a real company's lessons on carrying ~125 own packages on top of Debian; directly like our own .deb work |

## The answer first
Univention ships a product (Univention Corporate Server) made of Debian plus about 60 patched Debian packages plus about 125 of their own.
Their main lessons: do not rebuild what you do not change, build your own packages in dependency order, make every build reproducible, and use reproducibility to skip rebuilds whose output would not change.
For OneMind, the most useful thing: reuse Debian's binary packages untouched from our pinned snapshot, rebuild only what we patch, and give our own .deb builds a fixed timestamp so they come out identical every time.

## What the talk says
- [00:24] The speaker works for Univention GmbH, a German open source company of about 70 people. Their focus is identity and access management for companies and schools, and digital sovereignty (not depending on big cloud providers).
- [03:33] Their main product, Univention Corporate Server (UCS), is based on Debian. UCS 5.0 was released while Debian 10 "buster" was current; moving from Python 2 to Python 3 delayed it by about a year.
- [04:32] They patch about 60 Debian packages, mostly for branding or to fit their LDAP-based management (LDAP: a central user directory). For some, like OpenLDAP and Samba 4, Debian's version was too old for them.
- [05:26] On top come about 125 packages of their own: a web management interface and integration packages such as backup.
- [05:53] Until about 2016 they imported and rebuilt every Debian source package. Looking back, a big waste of time, though it did find some packages that failed to build, which they reported to Debian.
- [06:40] Now they rebuild only the ~60 packages they patch; all other Debian binaries are simply mirrored as they are.
- [07:20] Their older build setup used pbuilder (builds packages in a clean chroot) and apt-ftparchive (writes the index files of a package repository) over NFS. With tens of thousands of files, NFS made index generation take two to five hours.
- [09:03] The old setup could not handle feature branches (side branches of the code). They moved from tar files to CVS, Subversion and now Git, with one big repository (a "monorepo") for all 125 packages.
- [10:14] Pushing a new branch made GitLab rebuild all 125 packages. A colleague made the system work out which packages changed against the base branch and build only those, storing results with reprepro (a repository manager). It ran on one VM, so branches queued up. Rewriting the Debian changelog to mark branch builds also caused trouble.
- [11:40] Next step: containers. A minimal UCS base made with debootstrap goes into a Docker image that all builds reuse.
- [12:04] An internal tool reads the monorepo and computes the build order as a graph (which packages must be built before others), handling circular dependencies, in waves until all 125 are built.
- [12:59] Git does not keep file timestamps, so building straight from a Git checkout makes packages non-reproducible (each checkout gets new times). Normal Debian builds avoid this because the source tarball stores times. Fix: set stable timestamps yourself.
- [14:06] They moved to aptly (another repository manager with a remote API). It has a bug when the same package version is uploaded again; the "force" option does not work for them. GitLab has a new built-in Debian package repository, but when the speaker tried it, it was still behind a feature flag and did not work.
- [15:19] Current work: since builds are now reproducible, a change to package B rebuilds B and its direct dependants. If a dependant's output comes out identical to before, its own dependants can be skipped. Half finished at the time.
- [17:42] Q&A: the build-order tool is internal, but the speaker offered to share the code with the slides.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use Debian binaries untouched; rebuild only packages we must patch | Take — we already pull pinned snapshot binaries | Image build (snapshot.debian.org pin) | Univention lost years rebuilding everything; keep our patched list tiny and written down |
| Give our own .deb builds a fixed SOURCE_DATE_EPOCH and normalised file times, even when built from Git | Take | Our .deb packages, CLI package workflow | The talk's Git timestamp trap; (our note) our rootfs repro check already uses a fixed epoch, extend the same to our .debs |
| Rebuild our .debs twice in CI and compare the bytes | Adapt | CI | Makes the "skip unchanged dependants" trick possible later and catches drift |
| Pick one repository tool for our own apt repo (reprepro or aptly) and test re-uploads of the same version | Watch | Package repository, kits | (our note) Both are in Debian; the talk warns aptly mishandles re-used version numbers, so never reuse a version |
| Build our packages in a clean, pinned container based on our own snapshot, as Univention does with debootstrap | Adapt | CI build environment | Same base for every build means repeatable results; (our note) Debian-native options are sbuild or mmdebstrap-made chroots |
| Compute build order from dependencies only if our own package count grows large | Watch | Our .deb packages | With a handful of packages it is not worth it yet |
| Avoid NFS-backed repository storage for index generation | Not for us | Infrastructure | We do not use NFS for this; noted only as a known pitfall |

## Debian packages, tools and commands named
- pbuilder — builds a package inside a clean chroot — Debian tool (talk implies Debian use)
- apt-ftparchive — creates apt repository index files — part of apt; talk notes a slow-stat bug
- reprepro — manages a Debian package repository — used by Univention; Debian status not stated in the talk
- aptly — repository manager with a remote API — talk notes a bug with re-used versions
- debootstrap — builds a minimal Debian system — transcribed as "dbootstrap", corrected
- Docker — container tool — used for their build base image
- GitLab Debian package registry — GitLab feature, not Debian — behind a feature flag at the time
- OpenLDAP, Samba 4 — directory server and Windows-compatible file/domain server — Debian versions were too old for Univention
- Python 2 to Python 3 — language migration that delayed their release
- debian/changelog — the package's version history file — they rewrite it to tag branch builds

## Open questions and things to verify
- The internal build-order tool is called something like "deb builder" in the transcript; the exact name is UNCERTAIN, and whether it was ever published is not stated.
- The speaker mentions about 60,000 source and binary package files on NFS; the exact figure may be misheard. UNCERTAIN.
- The talk does not say whether they use SOURCE_DATE_EPOCH specifically; it only says to make timestamps stable. (our note) SOURCE_DATE_EPOCH is the standard way in Debian.
- The aptly re-upload bug and GitLab's Debian registry status are from 2021 and may have changed. (our note) Check current state before choosing.
- (our note) Open: do we need our own signed apt repository at all, or do kits and RAUC bundles replace it? See our decisions log before adding one.

- The "skip unchanged dependants" idea was half finished; the talk gives no results on how much time it saves.
- The talk does not cover package signing or how their repository is signed. (our note) For us, repository signing must tie into our key ceremony.
- (our note) Debian also has debusine and the reproducible-builds tools (diffoscope) that could replace parts of a home-made pipeline; worth a look before we build our own.

## One line from the talk
"This was a major waste of time looking back."
