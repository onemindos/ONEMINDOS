<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reproducible builds roundtable - Discussing the changes needed for officially reproducible builds

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=s0fUpIzJ_Ro |
| Event and speaker | DebConf15 (from the archive link). A roundtable; no speakers are introduced. First names Holger, Helmut, Chris and Lunar come up in passing (spellings UNCERTAIN). |
| Length | 44 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — the history behind .buildinfo files and fixed build paths; useful for our SBOM and build records, little new to build |

## The answer first
This is a 2015 working session between the Reproducible Builds team and the dpkg, sbuild/buildd and ftpmaster people. (Reproducible means the same source always gives the same bytes.) They argue over what blocked "official" reproducibility then: file order and timestamps in .deb files, a new .buildinfo record, and a fixed build path.
For OneMind the lesson is the design behind the .buildinfo file. Each build should keep a signed record of the source checksums, the output checksums and the exact packages installed during the build.
Most useful step: publish such a record with every OneMind image and .deb, beside the SBOM. Build in one fixed path so the outputs match.

## What the talk says
- [00:00] Opens by recalling the previous year's roundtable, which kicked off a year of work. The goal now: list what still blocks reproducible packages in Debian.
- [01:45] The blockers sit in four places: dpkg (the package tool), debhelper, sbuild/buildd (Debian's build machines and their build path), and ftpmaster archive support for the new build record files.
- [02:32] One participant (likely the dpkg side, UNCERTAIN) will not yet clamp file times inside the .deb (the ar container). Today those timestamps are the only clue to when and how a package was built. He wants .buildinfo files in the archive first.
- [04:19] Another person says file ordering is the bigger pain. Unordered files flood the diff (comparison between two builds) and hide the real differences. A dpkg patch for ordering exists but needs a full-archive test run first.
- [06:01] Long term, dpkg may get its own tar writer. That would let it clamp file times to SOURCE_DATE_EPOCH (a fixed "build date" taken from the source), and also build packages without root, using a manifest of owners and permissions.
- [08:02] Privacy worry: a .buildinfo that records the build path could leak a home folder or project name. Proposal: record the path only if it is a known, agreed path.
- [10:04] What a .buildinfo holds: the build path, checksums of the source, checksums of every binary made, and the list of packages installed during the build.
- [11:44] Storage: one file per build would add about 200,000 files to the archive. Joined per architecture they came to about 140 MB before compression. Big joined files could go on mirrors; single files on ftpmaster and snapshot.debian.org.
- [13:50] Why not use .changes files (the upload record)? Names are not fixed, source-only uploads have no binaries, they record a moment of upload not a lasting fact, and their inline signature allows only one signer. The aim is several independent signatures on one build record.
- [15:14] Debate over putting the build record inside the .deb. Against: you could no longer test whether a package rebuilds the same with slightly different build tools. An openSUSE person notes their build service rebuilds when dependencies change, often with identical results.
- [24:46] Idea: record a cryptographic hash (a fingerprint) of each installed build dependency, beside or instead of its version. That makes it easy to fetch from snapshot. At least one participant wants to keep the version too, as it is easier to reason about.
- [26:03] Should the binary package be the unit of reproducibility? Embedded signatures (for example GRUB and Linux signing) clash with that. One fix: store the signature in the build record and re-attach it after a rebuild, then compare hashes.
- [29:36] Build path: no tool can yet rewrite paths inside DWARF and ELF debug data cleanly. The tool debugedit breaks because of hash-table ordering. So the near-term answer is one fixed build path on buildd and in sbuild.
- [32:15] Where to build? /build is not in the FHS (the standard Linux folder layout). Options floated include a folder under /usr/src or /var, with worries about shared tmp folders and races between users. The buildd side says any path is fine if it is always the same.
- [41:58] Rough agreement: a fixed path for buildd and sbuild now, record it in .buildinfo, drop it once compilers stop embedding paths. A last question: whether a tool to strip non-deterministic bits (strip-nondeterminism) may become a build dependency of thousands of packages. It pulls in only a few Perl modules.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep deriving SOURCE_DATE_EPOCH from the pinned snapshot | Take — we already do this | Image build (rootfs) | The repo already has a source-date-epoch script and a reproducibility check in os/rootfs (our note) |
| Ship a .buildinfo-style record per image: source checksums, output checksums, exact installed build packages | Adapt | Image build, SBOM, TUF metadata | That is the purpose the talk gives the file; it fits beside our SBOM |
| Let more than one party sign the build record (builder plus an independent rebuilder) | Adapt | Release signing, TUF | Talk wants several signatures so no single key must be trusted |
| Build in one fixed path in CI and on rebuild machines | Take | CI runners, our .deb builds | Paths in debug data break byte-for-byte matching |
| Re-attach Secure Boot signatures after a rebuild, then compare hashes | Watch | Signed shim/GRUB/kernel, RAUC bundles | Signed boot files are not reproducible unless signatures are separated |
| Run strip-nondeterminism (via debhelper) and compare with diffoscope when builds differ (our note) | Take | Our .deb packages | Standard Debian tools for this problem today |

## Debian packages, tools and commands named
- dpkg — Debian's package tool; maintainer discusses ordering, timestamps, own tar writer — in Debian
- debhelper — packaging helper — in Debian
- sbuild and buildd — Debian's build tool and build machines — Debian infrastructure
- .buildinfo — proposed build record file (then still being designed)
- .changes — upload record file — Debian format
- SOURCE_DATE_EPOCH — fixed build date variable — named as the basis for clamping
- tar, ar — archive formats inside a .deb
- snapshot.debian.org — archive of all past packages — Debian service
- debugedit — rewrites paths in debug data; used by Fedora and openSUSE via RPM, talk says
- gcc, gdb — compiler and debugger; path in debug info discussed
- strip-nondeterminism — removes non-deterministic data; depends on Perl and libarchive-zip-perl (talk says "Libarchive SIP Perl", our reading)
- Open Build Service (openSUSE) — mentioned as a comparison

## Open questions and things to verify
- This is a 2015 snapshot of debates. Since then Debian adopted .buildinfo files, dpkg clamps times, and many questions were settled (our note). Check current Reproducible Builds docs, not this talk, before acting.
- Whether the final .buildinfo format includes the build path is not settled in this talk.
- The joined-file size (about 140 MB per architecture) is what the speaker heard from a test; context UNCERTAIN.
- How our RAUC bundles and signed boot files can be compared byte for byte after signatures are removed (our note).
- The transcript is noisy; who said what is often unclear, so speaker roles here are UNCERTAIN.
- Whether our CI already records the exact list of build-time packages, or only the SBOM of the final image (our note).
- Which fixed build path our builders use today, and whether it is the same on every runner (our note).
- Whether a second, independent rebuild of each release is affordable on our runners (our note).
- What the current Debian policy is on embedding build paths in debug data (our note).

## One line from the talk
"Can we agree on just, like, have a fixed path for build D"
