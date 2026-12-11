<!-- SPDX-License-Identifier: Apache-2.0 -->
# Packages not using the default build flags: a taxonomy

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Ld-p_RQKtGs |
| Event and speaker | DebConf25 (from the archive link), academic-track talk with a short paper; speaker's name is not clearly stated (heard as "an arrow rocker" and "Emmanuel"; UNCERTAIN) |
| Length | 19 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a cheap, proven way to check that every binary in our image really got Debian's hardening flags |

## The answer first
Debian sets security "build flags" (compiler options that harden programs) for every package through
dpkg-buildflags. After turning on arm64 branch protection archive-wide, a rebuild showed about 600 packages
still missed it. The causes fall into four groups: hand-written Makefiles, misconfigured build systems, old
debhelper styles, and maintainers who overwrite the flags. For OneMind: build our own C/C++ code through
dpkg-buildflags, and add a gate that scans the ELF files in each image for hardening markers. The speaker did
the whole-archive scan in about half an hour on an 8-core VM.

## What the talk says
- [00:29] The talk comes with a short paper. The question: why do some packages skip the default flags when
  they should use them?
- [01:41] Build flags are command-line options for the compiler, assembler and linker, for example all
  warnings, optimisation level, and debug symbols (`-g`).
- [02:28] Why set them: security hardening (the main reason in Debian), performance, reproducible builds
  (mostly not embedding the build folder path), language standard, and how strict warnings are.
- [04:05] The convention is a set of environment variables documented in the GNU Make manual: CFLAGS (C),
  CPPFLAGS (the C preprocessor, not C++), CXXFLAGS (C++), FFLAGS for Fortran, plus separate flag variables for the assembler and linker
  (our note: LDFLAGS is the usual linker one; Fortran heard as FFLAGS, not spelled out).
- [05:25] History: in 2008 the security team proposed hardening flags by default; it began as opt-in, and in
  2011 dpkg-buildflags started returning hardening flags by default.
- [06:36] dpkg-buildflags is the tool that holds and shows Debian's default flags. Admins can change them
  system-wide (for example to rebuild the archive with an experimental flag); maintainers adjust per package
  with append/set/strip variables; users have their own variables for local rebuilds.
- [08:09] Origin of the study: arm64 has two control-flow attack defences switched on by
  `-mbranch-protection=standard` (our note: these are PAC and BTI). Built with it, a program gets a special
  ELF note, so you can prove the flag was used, which is rare.
- [09:20] Debian enabled the flag by default and rebuilt the archive; not every package got the note.
- [09:58] Many packages are out of scope: architecture-independent ones (docs, game data), arch packages with
  no ELF files, and ELF files made by compilers without the feature (Haskell, Go, OCaml and others).
- [10:50] Method: snapshot.debian.org's JSON API lists archive timestamps; fetch the Packages index for one,
  download every arm64 .deb, unpack it and look for the note in each ELF file. Download took about 20 minutes,
  analysis about 30 minutes on an 8-core VM.
- [12:37] Results: about half of binary packages are architecture independent; about 24,000 ship ELF files;
  about 600 should have had the feature and did not. (Total heard as "about 72", likely 72 thousand; UNCERTAIN.)
- [13:37] Four causes. Upstream: hand-written Makefiles that ignore the variables, and build systems (CMake,
  Meson, rarer ones) misconfigured the same way. Debian: packages not on a recent debhelper style, and
  maintainers hard-coding flags.
- [15:05] Example: a Makefile that sets CFLAGS unconditionally (with a joke comment). The fix is make's
  conditional assignment `?=` or appending with `+=`.
- [16:23] The dh sequencer (short `debian/rules` files) arrived about 17 years ago and since 2012 passes default
  flags automatically; very old-style rules files must include a file by hand to get them.
- [17:22] Subtle trap: `CFLAGS += ...` in `debian/rules` sets the variable, so debhelper thinks it is already set
  and skips the defaults. Use dpkg-buildflags' own variables instead.
- [18:02] Conclusion: the tooling is excellent; normal packages are fine; the remaining fixes are easy.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Add an image gate that scans every ELF file for hardening markers (BTI/PAC notes on arm64, plus PIE, RELRO, stack protector, CET on amd64) | Adapt | Image build gate, next to the Trivy CVE gate | The talk shows the scan is fast and finds packages that silently miss flags. (our note) We found no such check in the repo today. |
| Build any C/C++ code in our own .debs with the dh sequencer and `DEB_BUILD_MAINT_OPTIONS = hardening=+all`, never plain `CFLAGS=` | Take | Our own .deb packages | (our note) The exact option name is not in the talk. Gets Debian's defaults; avoids the `+=` trap the talk describes. |
| Run `hardening-check` (devscripts) on our package outputs in CI | Take | Package CI | (our note) A ready-made per-binary check matching the talk's goal. |
| Reuse the talk's method with our pinned snapshot.debian.org timestamp to audit the exact package set in our image | Adapt | Image build, SBOM | We already pin to snapshot timestamps, so the same API gives us a repeatable audit. |
| Treat Go binaries (our daemon, CLI, k3s, NATS) as out of scope for these C flags and harden them through Go's own options | Watch | Go daemon and CLI | The talk notes Go's compiler lacks the arm64 feature; (our note) check Go's PIE and BTI support separately. |
| Report packages we ship that miss flags upstream to Debian | Adapt | Debian native first | (our note) Fixing it upstream benefits everyone and keeps us on stock packages. |

## Debian packages, tools and commands named
- dpkg-buildflags (dpkg-dev) — reports and controls Debian's default build flags — core Debian tool.
- debhelper and the dh sequencer — standard packaging helper; default flags since 2012 per the talk.
- snapshot.debian.org — archive time machine with a JSON API — Debian service.
- GCC (`-Wall`, `-O`, `-g`, `-mbranch-protection=standard`) — GNU compiler and flags named.
- GNU Make (`?=`, `+=`) — build tool; its manual documents the flag variables.
- CFLAGS, CPPFLAGS, CXXFLAGS, FFLAGS, LDFLAGS — standard flag variables.
- CMake, Meson, Autotools/autoconf — build systems named.
- Packages.gz — archive package index.
- ELF notes — markers inside binaries recording features such as branch protection.
- Haskell (GHC), Go, OCaml — compilers named as lacking the arm64 feature.

## Open questions and things to verify
- The exact package totals; "about 72" binary packages is surely a mis-hearing (likely about 72,000). UNCERTAIN.
- Which Debian release the 600 figure applies to and how many have been fixed since; not stated.
- Whether arm64 branch protection is on by default in Debian 13's dpkg-buildflags; the talk implies it was
  enabled, but does not name a release. Verify before relying on it for our Raspberry Pi 5 and Jetson images.
- The paper's title and where it is published were not stated in the talk.
- (our note) Whether our real-time kernel variant or board vendor packages (non-Debian) carry these markers.

## One line from the talk
"the tooling is excellent"
