<!-- SPDX-License-Identifier: Apache-2.0 -->
# ReproducibleBuilds for Bullseye, Bookworm and beyond - where we come from and where we are going

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=mE2qoC5cUXw |
| Event and speaker | DebConf22 (archive file name; the speaker greets people in Kosovo). Talk by Holger Levsen (pre-recorded, remote); live Q&A with Mattia Rizzolo |
| Length | 45 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — confirms our build-twice check is right, and names the gaps (snapshot scale, kernel/GCC, rebuilders) that hit us too |

## The answer first
A reproducible build means anyone can rebuild the same source and get the exact same bytes. That is how you prove a binary really came from its source.
Debian in 2022 was about 96% reproducible in its own test builds, but not yet when checked against what it actually ships. The blockers were snapshot.debian.org not coping with mass downloads, and key packages like the Linux kernel and GCC.
Most useful for OneMind: keep our "build the image twice and compare hashes" check, add diffoscope so a mismatch explains itself, and have a second, independent machine rebuild each release.

## What the talk says
- [02:20] The problem: free software ships its source, but people install ready-made binaries (compiled programs). Nobody can easily check the binary matches the source, which opens the door to supply-chain attacks (tampering somewhere between source and user).
- [03:34] Their definition: same source, same build environment, same instructions, so any party gets bit-for-bit identical results. The full definition is documented at a web address shown on the slide.
- [04:44] Other projects: Tails is easy because it is a single ISO, but rebuilding is not done systematically; Arch has rebuilders but lacks user tools; NixOS and Guix (UNCERTAIN, heard as "Geeks") are reproducible by design, with a minimal NixOS image reproducible; Yocto supports it but gives no overview of which packages are reproducible. The German Corona contact-tracing app could not ship an update because it was not reproducible, and F-Droid's user-interface problems were mentioned next (06:28).
- [07:32] Many projects "support" reproducibility, but users cannot tell what it means or whether it is enforced. Without close to 100%, you cannot build a sensible user warning.
- [08:21] Learning resources: a short guide by an Arch developer on reproducing a Rust binary, a Docker image and an Arch package; and a test package that collects every known cause of non-reproducibility.
- [09:31] History: first discussed at DebConf13; automated tests from late 2014; diffoscope (a tool that shows exactly how two files differ) started in 2015 under another name.
- [11:50] Stretch was reproducible only in theory: the dpkg support landed too late. Bullseye came close but still lacked .buildinfo files (a record of the exact packages used to build each binary) and a working snapshot archive.
- [13:09] The 93% figure is a CI number (their own test builds), not a check against the real archive. Still useful: about 20,000 bugs filed, mostly fixed. Bullseye reached 96% in CI. Bookworm dipped to about 94.8% because a Haskell transition broke many builds.
- [16:04] Two blockers for real rebuilders (machines that rebuild the official packages and compare): thousands of packages had no .buildinfo file, which he fixed by re-uploading them; and snapshot.debian.org could serve one old package but not whole base systems or mass downloads.
- [18:00] A proof-of-concept rebuilder (run by a volunteer, on a partial amd64-only snapshot mirror back to 2019) found Bookworm build-essential about 81% matching the shipped archive, 11% pending. Linux and GCC were the main misses (glibc was also named as a blocker at 23:41).
- [20:48] Plan: move a snapshot mirror to hardware at Oregon State University's Open Source Lab and add arm64. One rebuilder is not enough.
- [23:00] Signing .buildinfo files with GnuPG keys was dropped in practice because keys expire. The source and the archive are already signed, so that is enough for them.
- [23:41] Debian installer and live images were not reproducible in released form, though installer images built from git are reproducible on amd64, and live images built with live-build can be. Work started on testing images for function with openQA (automated screen-driven install tests).
- [26:24] Release and policy ideas: he is happy that testing migration is already blocked for binary-only uploads and likes the idea of speeding migration for reproducible packages; a "must" rule is too early, but maybe a "must not regress" rule for Trixie (with the open question of security fixes that break reproducibility).
- [27:44] Goals for Bookworm: no packages without .buildinfo, build-essential reproducible (Linux, GCC, glibc), installer and live images reproducible, a second rebuilder, and a snapshot service usable for mass rebuilds. For Trixie: apply all 292 waiting patches via about three NMUs (uploads by non-maintainers) per week, and an apt warning when installing unreproducible packages (30:18). For Trixie plus one: all images reproducible. He says plainly Bookworm will not be fully reproducible.
- [33:35] Q&A: a listener asks whether a stable release could be rebuilt without old binaries from snapshot; the answer is that Debian has never done mass rebuilds inside the archive but could try rebuilding with current tools and compare (34:41). A testing-migration check for reproducibility regressions is being worked on. The build-path variation alone drops unstable to about 81% versus 93% for testing. The usr-merge change once broke many packages by moving embedded paths. A listener notes GnuPG checks whether a key is valid now, not when the signature was made; checking at signing time would solve the expiry problem.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the build-twice-and-compare-hashes check on every image change (we already do this: a repro check builds the rootfs twice with a pinned SOURCE_DATE_EPOCH) | Take | Image build, CI | This is exactly the talk's definition, applied to our own output |
| Add diffoscope to the repro check so a failed comparison prints a readable explanation, not just a tar listing (our note) | Take | Image build, CI | The talk's main debugging tool; it is packaged in Debian |
| Run a second, independent rebuild of each release (different machine or runner) and publish both hashes next to the TUF metadata (our note) | Adapt | Release, update signing | The talk asks for more rebuilders rather than more CI builders |
| Keep our own cache of every pinned snapshot.debian.org package we use, rather than refetching from snapshot each build (our note) | Take | Image build | Snapshot did not scale for mass rebuilds; our builds should not depend on it staying up |
| Treat the kernel and our installer image as the hardest pieces to make reproducible and test them explicitly (our note) | Watch | Kernel, installer | Linux and installer images were the named blockers |
| Ship .buildinfo-style records for our own .deb packages and kits (our note) | Adapt | Our .deb packages, kits | Lets anyone rebuild our packages and check them |

## Debian packages, tools and commands named
- diffoscope — shows in depth how two files or images differ — Debian project tool (talk says it reached version 119 or so; UNCERTAIN number)
- reprotest — builds a package twice with varied environment — used by Salsa CI; said to be barely maintained upstream
- dpkg — Debian package tool; gained reproducibility support just before Stretch
- .buildinfo files — record the build environment of each upload — in Debian
- snapshot.debian.org — archive of every past Debian package — Debian service; did not scale for mass rebuilds
- buildinfos.debian.net — proof-of-concept store for .buildinfo files — not official
- dak — Debian archive software; stores .buildinfo but does not publish them (heard as "Duck"/"DACA")
- live-build — tool to make Debian live images — in Debian
- debian-installer (d-i) — Debian installer; images reproducible when built from git on amd64
- openQA — automated install and screen testing — used for image testing (talk does not say if packaged)
- Salsa CI — Debian's GitLab CI pipeline
- GnuPG — OpenPGP signing tool, mentioned for .buildinfo signatures
- guix challenge — Guix command to check builds (heard as "Geeks Challenge"; UNCERTAIN)

## Open questions and things to verify
- The talk is from 2022. Bookworm and Trixie have since been released; check current reproducibility numbers on reproduce.debian.net and tests.reproducible-builds.org before quoting them (our note).
- Whether snapshot.debian.org now scales for mass rebuilds, and whether an arm64 mirror exists today (our note).
- Whether Debian now blocks testing migration on reproducibility regressions, as the Q&A said was being worked on.
- Our repro check builds twice on the same runner type. Does it vary the build path, the clock, the user and the locale the way reprotest does? (our note)
- Names heard as "Geeks", "Duck", "DACA", "Frederic Perrier" and "Roland Kloombs" are probably Guix, dak, Frédéric Pierret and Roland Clobus; UNCERTAIN.
- The speaker says live images had two tools, one in bash and one stuck on Python 2; which tools these are is not clear.
- The talk proposes an apt warning for unreproducible packages; whether anything like that exists today is unknown (our note).
- Our kernel and any real-time kernel variant should be checked separately for reproducibility, since Linux was a named blocker (our note).

## One line from the talk
"Reproducible builds are an important building block in making supply chains more secure."
