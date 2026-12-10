<!-- SPDX-License-Identifier: Apache-2.0 -->
# Rust packaging in Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=8hk8SLwR-Fc |
| Event and speaker | A DebConf (year not stated in the talk). Speaker: Fabian, a Debian Developer, member of the Debian Rust team, main maintainer of the Rust toolchain packages and upstream maintainer of debcargo; he says he works at Proxmox. |
| Length | 46 minutes |
| Area | pkg |
| Transcript source | YouTube auto-captions (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on why Rust is unavoidable in Debian 13 and what static linking means for security fixes and SBOMs |

## The answer first

Rust is now inside core parts of Debian 13: browsers, desktops, parts of the kernel on some hardware, and the signature check in APT. You cannot build a modern Debian image without it.

The lesson that matters to us is static linking. A Rust program carries a private copy of every library it uses. When one of those libraries gets a security fix, every program built with it must be rebuilt. Debian tracks this with a "Built-Using" record. OneMind should do the same for its own Rust binary (the desktop app): list the crates in the SBOM and scan that list, because a package-level scan cannot see inside.

## What the talk says

- [01:44] Why Rust matters to Debian: no major browser or desktop environment is free of it; some hardware needs Rust code in the Linux kernel; APT now uses the Rust OpenPGP tool Sequoia on most architectures; QEMU, Mesa and LibreOffice are adding Rust parts.
- [03:20] Numbers: trixie has almost twice as many source packages with Rust code as bookworm. About 3,000 source packages ship Rust library source, but only about 150 ship compiled Rust programs. That ratio is the reverse of other languages.
- [04:09] The toolchain (the set of build tools): the compiler rustc, which uses LLVM to produce machine code; cargo, the build driver and dependency manager; and helpers such as rustdoc, rustfmt, rust-analyzer and clippy. The upstream toolchain installer (rustup; the name is not spoken in the talk) is packaged too but conflicts with the normal packages.
- [05:29] Architecture support is uneven. Rust upstream ranks platforms in tiers. Some Debian release architectures sit in low tiers: armel has no ready-made upstream compiler, and 64-bit MIPS is in the lowest tier with no guarantees. On 32-bit x86 the Rust baseline was raised in trixie above the general Debian baseline, to a Pentium-class CPU with SSE or SSE2 (a CPU feature; exact level UNCERTAIN in the captions), because of an LLVM floating-point problem.
- [08:43] Cross-building (building for another CPU type) is built in: name the target and have that target's standard library installed. No separate cross compiler is needed. The toolchain is almost all Apache and MIT licensed.
- [09:23] The biggest problem: Rust has no stable way to share compiled libraries between programs across compiler versions, and nothing on the horizon will make it automatic. So Debian links Rust statically: every program contains its own copy of its libraries.
- [11:14] Packaging the compiler is heavy. The upstream source archive is about 3.5 GB unpacked and bundles LLVM and over 1,500 crates; Debian prunes it and uses the system LLVM. A full build with tests takes about a day on riscv64. A new compiler arrives every six weeks and can only be built with the previous one, so falling behind means re-bootstrapping (starting again from a compiler built elsewhere).
- [15:25] The same escape hatch is used for stable: a special backport of the compiler exists so that browsers in a stable release can keep getting updates, and it usually has to jump several compiler versions at once.
- [17:52] What is hard for a distribution: constant new incompatible releases of crates; crates that bundle C library source which Debian must strip out; very large dependency trees (a complex program easily has a few hundred); long compile times and high memory use; large binaries.
- [21:06] Two GCC-based alternatives exist: gccrs (a Rust front end for GCC, far from ready) and a GCC code-generation back end for rustc (further along). Neither is packaged in Debian.
- [25:03] How Debian packages a Rust library: a `-dev` package that contains only patched source code. Crate name, part of the version and optional features are encoded into package names so dependencies between crates mostly generate themselves. Many Debian people dislike the metadata bloat.
- [27:09] Two workflows: the Rust team's (crates from crates.io, the tools debcargo and dh-cargo, one crate per source package, all tracked in one shared repository) and an alternative (from git, with the dh-rust fork, one upstream project per package).
- [33:59] `dh-cargo-built-using` runs after a program is built, works out which crate packages went into it, and writes the Built-Using / Static-Built-Using fields. That is what lets the release team rebuild stale programs. He says it might also allow proper security support and security uploads for Rust programs at some point, but infrastructure blockers remain, so that is not in place yet. He asks everyone shipping compiled Rust to run it.
- [31:53] Static linking also breaks much of Debian's usual tooling for finding what must be rebuilt, including release team tools; the Rust team uses its own. Transitions that touch 50 or more crates are common and hard to finish on time.
- [34:40] The Debian cargo wrapper: a small script that every Debian build should call instead of plain cargo. It sets release mode, debug symbols, cross-build settings, path remapping and link-time optimisation in one place.
- [36:07] Plans for the forky cycle: generate routine patches automatically, strip Windows and macOS dependencies automatically, support several crates in one source package, better support for C-compatible libraries written in Rust, a configurable linker, and fixing cross-builds that involve LLVM bindings.
- [40:36] An audience member stresses a safety point: plain `cargo` from Debian will still download unreviewed code from the public crate registry and run it during the build. Use the wrapper or local configuration to stop that.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the desktop app's Rust build pinned: exact toolchain, committed lock file, `--locked` | Take (we already do this) | Desktop app (Tauri), CI | The repo pins the toolchain in a toolchain file and the versions lock, and CI runs cargo with `--locked`. This is our answer to the risk raised at 40:36 of cargo fetching unreviewed code at build time; the lock file fixes versions and checksums but the crates still come from the public registry. (our note) |
| Put the crate list of every Rust binary we ship into the SBOM and scan it for CVEs | Take | SBOM per image, Trivy gate | Static linking hides crates from a package-level scan. Scanning the lock file gives the same visibility Debian gets from Built-Using. (our note) |
| Read `Built-Using` and `Static-Built-Using` fields of Debian packages into our SBOM | Adapt | SBOM, licence tracking | Debian already records which library sources are baked into each Rust program; using it is Debian-native and costs little. (our note) |
| Do not package OneMind's own Rust code through debcargo/dh-cargo | Not for us | Our .deb packages | That workflow needs every crate to be a Debian package first. Our Go daemon and Python gateway are unaffected. (our note) |
| Treat Rust as a fixed part of the base image, and budget build time for it on arm64 if we ever compile Rust there | Watch | arm64 boards (Pi 5, Jetson), CI runners | Compile time and memory are high; the talk reports weak architectures needing special settings. Cross-building from x86 is well supported. |
| Old 32-bit x86 PCs below the raised baseline (exact CPU level UNCERTAIN) cannot run Debian 13's Rust code | Not for us | Hardware support list | We build for x86_64 and arm64; worth one line in the hardware notes so nobody tries a 32-bit port. (our note) |
| Watch Rust in the Linux kernel for the real-time kernel variant | Watch | Kernel builds | The speaker expects a future where the kernel cannot be built without Rust; our kernel build recipe would then need the Rust toolchain. |

## Debian packages, tools and commands named

- rustc — the Rust compiler; in Debian.
- cargo — build driver and dependency manager; in Debian.
- LLVM — the code-generation library rustc uses; Debian builds rustc against the system copy.
- rustdoc, rustfmt, rust-analyzer, clippy — documentation, formatting, editor support, lint tools; shipped with the toolchain in Debian.
- rustup — upstream toolchain installer; packaged in Debian, conflicts with the regular toolchain packages.
- debcargo — turns a crate plus a config file into a Debian source package; Rust team tool.
- dh-cargo — the debhelper integration for Rust builds; in Debian.
- dh-rust — a fork of dh-cargo used by the alternative workflow; in Debian.
- dh-cargo-built-using (and the dh-rust equivalent) — writes Built-Using fields; in Debian.
- the Debian cargo wrapper — Python script shipped with the toolchain that sets Debian build defaults.
- debcargo's dependency helper — prints build dependencies from a Cargo.toml (exact command name UNCERTAIN).
- uscan — Debian's tool for fetching upstream releases; too slow for the Rust source archive, so a custom script is used.
- gccrs and the GCC back end for rustc — alternative compilers; not packaged in Debian per the talk.
- Sequoia — Rust OpenPGP implementation now used by APT.
- sudo-rs — Rust rewrite of sudo, given as an example of a project with few dependencies.
- python-cryptography, Mercurial, Matrix Synapse — examples of mixed-language packages with Rust parts.
- QEMU, Mesa, LibreOffice — projects adding Rust components.

## Open questions and things to verify

- The architecture table was on a slide; the captions give only parts of it. The standing of arm64 was not read out. Check the Rust platform support page for the tier of our two targets.
- Which packages in our image carry Static-Built-Using fields today? A quick query over the image package list would answer it. (our note)
- The numbers (3,000 and 150 source packages, 3.5 GB archive, one day on riscv64) are as heard; treat as approximate.
- The i386 baseline detail was garbled in the captions ("Pentium" and SSE mentioned); UNCERTAIN on the exact CPU level.
- A stable Rust library interface is being specified upstream but will be opt-in; an audience note mentions a recent conference talk on dynamic linking. Status may have moved.
- The forky plans depend on volunteers; the speaker says most of the tool work is done by him alone.

## One line from the talk

"So at the moment we are stuck using static linking."
