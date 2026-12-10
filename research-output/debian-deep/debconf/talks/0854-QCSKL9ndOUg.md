<!-- SPDX-License-Identifier: Apache-2.0 -->
# Reproducible Builds - aiming for bullseye

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=QCSKL9ndOUg |
| Event and speaker | DebConf19 (from the archive link in the transcript header); three speakers who introduce themselves as Chris Lamb, Vagrant Cascadian and Holger Levsen (names garbled in the transcript, spellings UNCERTAIN) |
| Length | 39 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — it separates "reproducible in a test" from "someone really rebuilt the shipped file and it matched", which is the gap in our own claim too |

## The answer first

A reproducible build means anyone can rebuild the software from its source and get exactly the same file, bit for bit, so a tampered build is caught. This 2019 status talk gives OneMind two things. First, a tool: diffoscope, which shows exactly where two builds differ. Second, a warning: Debian's headline number (93% in tests) fell to about a third when they checked the packages actually shipped, because nobody was rebuilding the real ones. The most useful step for us is to rebuild our release image a second time on a different machine, compare checksums, and run diffoscope when they differ.

## What the talk says

- [01:25] The problem: free software lets you read the source, but almost everyone installs ready-made binaries (compiled files). Nothing proves the binary really came from that source. A builder's machine could be hacked, or the builder could add something on purpose.
- [02:50] The answer: the same source must always give the identical result. If many independent people in different places rebuild and all get the same file, either all were compromised the same way or none were. The more varied the rebuilders, the stronger the proof.
- [04:00] A short video is played (partly in German; the speech-to-text of it is garbled). Its point: "identical" means every single bit is the same, not just "does the same thing".
- [06:11] News since the previous DebConf: a logo; a fourth summit in Paris with about 50 people from about 25 projects; the project joined the Software Freedom Conservancy. Other systems: Arch Linux about 80% in its tests, openSUSE 93% (with a setting not used in its real packages), Alpine now tested, the NetBSD and FreeBSD base systems 100%, Tails producing fully reproducible ISO images, OpenWrt and coreboot mostly reproducible.
- [08:44] The Debian installer images are being made reproducible. This needed fixes in helper tools, for example mtools (which edits FAT partitions) wrote random or unordered entries, and file lists inside the image were in file-system order instead of sorted. It worked on one developer's machine; central testing was blocked on one bug.
- [10:18] diffoscope: a deep comparison tool. It unpacks archives inside archives all the way down, turns binary formats such as PDF into text, and shows the exact line that differs. Much faster and improved over the year.
- [12:28] strip-nondeterminism: a clean-up step run during Debian package builds that removes known random bits (timestamps and the like) left by tools not yet fixed, such as Java. The speakers call it a stopgap they hope to retire.
- [13:19] Communication: reports moved from weekly to monthly; a redesigned cross-distribution website; clear step-by-step joining instructions on Salsa (Debian's GitLab).
- [15:01] Debian policy now says packages should be reproducible. About 400 submitted patches were still waiting to be applied by package maintainers.
- [16:26] Build paths (the folder a build runs in) still leak into binaries, so they are left out of the promise. GCC 8 has options to rewrite paths (macro prefix map, file prefix map) but dpkg's build flags do not turn them on by default: some build systems record the whole compiler command line, some test suites need full paths, and other compilers lack the option. The workaround: rebuild in the same path, which is recorded in the .buildinfo file (a record of the exact packages and environment used for a build). A wider proposal using an environment variable was turned down by the GCC maintainers.
- [21:14] The honest number. 93% is only "reproducible in theory" on the test machines. Comparing real pairs of .buildinfo files gave 54% in March 2018, and a check at the time of the talk gave 31% for buster. About 6,800 packages were uploaded before December 2016 and have no .buildinfo at all; roughly half can be rebuilt automatically, about 3,000 need a fresh source upload. The speaker puts the reachable ceiling at about 69% (UNCERTAIN, the arithmetic is unclear in the transcript) until that is fixed.
- [23:30] Infrastructure gaps: .buildinfo files are not published to the public from the main archive server; security updates' records sync only at point releases; two unofficial websites serve them with different rules (one accepts submissions from anyone, signed with many different keys; one mirrors the official set). About one million files, about 12 GB.
- [26:42] Wishes: APT should warn about, or refuse, packages that are not reproducible (expected to take longer than one release). in-toto, a New York University project, lets you demand that named parties rebuilt and signed a package; good but a lot of work to integrate.
- [27:42] The test site only runs CI tests (build twice with changes, compare). It does not rebuild the real Debian packages in the same environment. Debian has no official rebuilders; a university proof of concept exists.
- [29:33] Policy levers: the release team now blocks uploads built on a developer's own machine from moving into testing. Ideas floated: faster migration for reproducible packages, a delay for unreproducible ones, or at least "must not get worse". The speaker asks the audience for feedback; nothing was decided.
- [32:13] Questions: build details are not put inside the package, because that data is itself not reproducible; they live in the separate .buildinfo so the package can be checked with one simple checksum. A maintainer worried that rebuilding a generated file from source made his package unreproducible; the answer was that building from source is right and the fix belongs in the tool.
- [34:46] In questions, a speaker says a delay for every unreproducible package is too early: about 200 packages in the core build set (build-essential and what it depends on) are still not reproducible, including GCC 8, Perl and APT (heard as "up", UNCERTAIN). Better to start by holding back only packages that were reproducible and then stopped being so.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Rebuild each release image on a second, different machine (lab VM vs CI runner) and compare checksums before signing | Take | Image build, release gate | The talk's core lesson: a test-farm number is not proof; only an independent rebuild of the shipped artifact is. We already have a reproducibility check script and a fixed build date in the root file system build; the second-machine rebuild is the step to add. |
| Add diffoscope to the build tooling and run it automatically when two builds differ | Take | CI, image build | It points to the exact file and line. Without it a mismatch is hours of guessing. We do not use it yet. |
| Publish a build record with each image: exact package list, snapshot date, build path, tool versions | Adapt | SBOM, update metadata | This is our equivalent of Debian's .buildinfo. Our snapshot pin plus the SBOM is most of it; add the build environment so an outsider can repeat it. |
| Build in a fixed path and sort every file list; set the path-rewrite flags in our own .deb builds | Take | Our .deb packages, Go and Python builds | Build paths and unordered lists were the talk's most common leaks. (our note: later dpkg versions enabled the path fix by default; Go has its own trim-path flag. Verify both.) |
| Use strip-nondeterminism only as a last resort and list each use | Adapt | Our .deb packages | The speakers themselves call it a hack that hides the real bug. |
| Make boot partition and disk image assembly deterministic (FAT contents, file order; partition IDs too) | Take | Installer image, arm64 board images | The installer work in the talk shows where disk images go random: FAT tools and manifest order. (our note: partition IDs are our addition, not from the talk.) |
| Require signed rebuild statements from more than one builder before release (in-toto style) | Watch | TUF update metadata, key ceremony | Powerful fit with our signing chain, but the talk says it is heavy. Revisit after the first signed release. |
| "Never get worse" rule: a pull request that makes the image unreproducible fails | Adapt | CI gates | The talk's most practical policy idea; cheaper than demanding 100%. |

## Debian packages, tools and commands named

- diffoscope — deep, recursive comparison of files and archives; presented as the project's own tool, not Debian-specific.
- strip-nondeterminism (dh_strip_nondeterminism) — removes random bits after a build; described as somewhat Debian-specific and part of package builds.
- mtools — edits FAT partitions; patched for deterministic output.
- debian-installer — the Debian installer; images being made reproducible.
- gcc (GCC 8) — compiler with the macro and file prefix map options.
- dpkg and its build flags — where the path options could be turned on.
- .buildinfo files — per-build record of the environment; produced since December 2016.
- apt — wished-for warning or block on unreproducible packages.
- in-toto — supply-chain attestation framework from New York University.
- LLVM, Qt toolchain, Java JDK, Perl — named as places still needing fixes.
- piuparts — used only as an example package name (heard garbled, UNCERTAIN).
- Salsa — Debian's GitLab service; the Debian bug tracker; tests.reproducible-builds.org — the test site.
- NMU / binNMU — an upload by someone other than the maintainer / a rebuild without source change.

## Open questions and things to verify

- All figures are from 2019 and about buster and bullseye. Debian 13's real numbers, rebuilder services and policy have moved on (our note: check the current state before quoting any percentage).
- The 69% ceiling and how it was computed are unclear in the transcript — UNCERTAIN.
- Whether the path-rewrite flags are now on by default in Debian 13's dpkg must be checked (our note).
- Speaker names, the installer bug number and several package names are garbled — UNCERTAIN.
- The video segment could not be summarised in detail; its transcript is mixed German and noise.
- For us: does our current reproducibility check cover the whole signed installer image, or only the root file system? The talk suggests the outer image is where randomness hides.

## One line from the talk

"It works on my machine."
