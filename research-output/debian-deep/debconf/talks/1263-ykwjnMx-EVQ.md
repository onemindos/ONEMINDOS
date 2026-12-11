<!-- SPDX-License-Identifier: Apache-2.0 -->
# Automating Architecture Bootstrap

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ykwjnMx-EVQ |
| Event and speaker | Helmut (surname heard as "Kroner"; probably Grohne, UNCERTAIN; introduced by the chair); he says it is his first DebConf talk. The archive link in the transcript header points to DebConf15 (2015). |
| Length | 48 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — deep Debian plumbing for porting Debian to new CPU types; we never do that, but the cross-building basics (build vs host, build profiles, Multi-Arch hints) matter for building our own arm64 packages |

## The answer first

An "architecture bootstrap" is how Debian gets its first packages for a brand-new CPU type, by building them on an existing machine. The speaker's tool, rebootstrap, tries this daily and has turned up about 190 bugs. Most of the talk explains why cross-building (building on x86 for, say, arm64) breaks, and the fixes: Multi-Arch annotations, "build profiles", and calling the right compiler.

OneMind will never bootstrap an architecture. The single most useful thing: when we package our own software as .debs for arm64 boards, cross-build them properly on x86 (dpkg-buildpackage or sbuild with a host architecture, the nocheck profile) and use Debian's conventions, instead of slow full emulation.

## What the talk says

- [01:11] Definition: a bootstrap fills the Debian archive for a new architecture with its first packages. The talk stops once the "build-essential" base (the minimum needed to build packages) exists; native building takes over after that.
- [02:05] Why care: Debian does this about once a year (recent ones: arm64, ppc64el; out-of-archive OpenRISC; candidates mips64el, RISC-V, and musl-based ports). It also restores the freedom to rebuild the base from source, could make optimised variants like x32 practical, and helps embedded uses (Emdebian is mentioned).
- [04:13] His script grew into rebootstrap, a QA tool that tries to build an architecture from scratch using only binaries from an existing one. It runs on jenkins.debian.net for 20 architectures and cross-builds about 100 packages, not yet the full base. 190 bugs filed, 120 fixed by maintainers.
- [06:18] Terms (GNU naming): "build" is the machine you build on, "host" is where the result will run, "target" only matters for compilers. If unsure which one a package needs, it is usually "host".
- [07:13] Cross toolchains (compilers that run on one architecture and produce code for another) are now in unstable and work. Building them in a bootstrap is a back-and-forth between GCC and glibc stages. A few glibc patches still need upstreaming (from cross-toolchain-base or the bug tracker); some architectures still fail.
- [08:58] Cross-building works with sbuild (better with the experimental version, still needing many flags) or simply dpkg-buildpackage with an architecture flag. The bigger issue is installing build dependencies: of about 22,000 source packages, only about 3,000 have cross build-dependencies that can be installed. The botch tools (by Johannes Schauer) show why.
- [10:43] Problem one: toolchain dependencies. A build-dependency on g++ resolves to the host's native compiler, which cannot run on the build machine. A proposed "g++ for host" package in gcc-cross-support (UNCERTAIN name) would pull in the right cross compiler; experimental, not to be used in unstable yet.
- [12:18] Problem two: Multi-Arch (Debian's way to install packages from several architectures side by side). Some needed packages still lack Multi-Arch markings. A harder case: an application depends on a Perl module (architecture "all") that depends on a compiled Perl extension; "all" counts as native, so a foreign-architecture app cannot be satisfied. Workaround: make such modules "any" with "Multi-Arch: same"; up to about 1,600 packages might need it.
- [15:31] Experiment: about 1,000 popular packages (picked by popcon) cross-built from amd64 to arm64; less than half succeeded. Main causes: calling plain gcc instead of the host-prefixed compiler (fix: set CC; autotools packages often just work); listing Python or Perl as build-dependencies without ":any" so the wrong architecture is chosen; running freshly built programs during the build (help2man for man pages is the example); packages needing themselves; and configure checks that cannot run cross, which are pre-answered in a shared config.site in dpkg-cross, a possible maintenance burden.
- [20:10] Bootstrap flow: build the cross toolchain, then the Essential and build-essential packages and their dependencies, switch to native building as soon as possible, and break dependency cycles along the way. The full closure is over 500 source packages (later he says nearer 600).
- [22:10] Build profiles: extra markings in debian/control that let a package build in different flavours, like Gentoo USE flags. They can add or drop binary packages and make build-dependencies conditional. All known tools support them from jessie on.
- [23:27] Profile examples: a "cross" profile for dependencies only cross builds need; "nocheck" (pairs with the nocheck build option) to drop test-only dependencies; "stage1" style profiles to build part of a package and break cycles (OpenLDAP and Cyrus SASL depend on each other; building only the LDAP library first breaks the loop). Moving things to architecture-independent packages also helps, since Build-Depends-Indep can be ignored.
- [25:01] Cross builds are always run with the nocheck build option, so test suites do not run; the "nocheck" profile then drops test-only build-dependencies.
- [26:44] musl: Debian can swap kernels, graphics and init systems but not the C library. A new libc means a new architecture (the libc is part of the ABI, the binary interface). musl's strict POSIX stance exposes real bugs, such as missing header includes.
- [28:36] Unsolved: toolchain dependency translation; the Multi-Arch interpreter issue; apt silently picking a host-architecture package when a Multi-Arch foreign package is uninstallable for the build architecture; and Perl, whose cross build expects SSH access to a real machine of the target type.
- [30:42] Q&A: a ":native" qualifier exists, but restrictions vanish once a dependency crosses a "Multi-Arch: foreign" package; whether the spec should change is debated. bootstrap.debian.net shows which packages would unblock the most others. A debhelper patch fixes CMake ignoring the host architecture. Docs should move to architecture-independent packages rather than be disabled. Built packages record their profiles in a control field. Maintainers should usually wait for bug reports and not add stage profiles on their own. A follow-up BoF splits into Multi-Arch and cross-building parts.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Cross-build our own .debs for arm64 on x86 runners with sbuild (host arch arm64) or dpkg-buildpackage -a arm64, plus the nocheck profile | Adapt | Package CI, arm64 boards | Faster and more reliable than full QEMU emulation; today our image build runs some arm64 steps under qemu-user and notes a crash there (our note) |
| Mark build-time tools like python3 as ":native" or ":any" and set CC to the host-prefixed compiler in our packages | Take | Own .deb packages | These were the top causes of cross-build failure in the talk; cheap to get right from the start |
| Run real tests for arm64 packages on arm64 (a Pi 5 runner or autopkgtest in a VM), since cross builds skip tests | Adapt | Testing, hardware lab | nocheck cross builds do not prove the code works; we have no real-board tests yet |
| Keep Go cross-compiling statically outside dpkg | Take | Go daemon and CLI | Go sidesteps all the C toolchain issues here; we already build the Go binaries statically per architecture (our note, not from the talk) |
| Bootstrap a new architecture or a musl variant | Not for us | n/a | Only relevant if we ever target a CPU Debian lacks; arm64 and amd64 are official Debian ports |
| Follow rebootstrap and bootstrap.debian.net only if RISC-V boards enter our hardware list | Watch | Hardware support | Shows how ready a port is (our note: riscv64 has since become an official Debian architecture; verify) |

## Debian packages, tools and commands named

- rebootstrap — speaker's QA tool that tries an architecture bootstrap — runs on jenkins.debian.net.
- jenkins.debian.net — Debian's CI/QA service — Debian.
- botch — Johannes Schauer's bootstrap and dependency analysis tools — Debian QA tooling.
- bootstrap.debian.net — web pages showing cross and bootstrap problems — Debian.
- sbuild — clean-chroot package builder, supports cross builds — Debian.
- dpkg-buildpackage (with an architecture flag) — standard package build command — Debian.
- cross-toolchain-base — source of cross compiler packages and glibc patches — Debian.
- gcc-cross-support (UNCERTAIN) — home of the proposed "g++ for host" helper — experimental.
- dpkg-cross — holds the shared config.site answers for cross builds — Debian.
- debhelper — packaging helper; got a CMake cross fix — Debian.
- build profiles: cross, nocheck, stage1 — conditional build flavours — Debian, tools support them from jessie.
- DEB_BUILD_OPTIONS=nocheck — skip test suites — Debian.
- Multi-Arch: same / foreign / allowed, ":any", ":native" — multi-architecture install markings — Debian.
- help2man, autoreconf (autotools), CMake — build helpers that cause cross issues — talk does not say.
- popcon — Debian's popularity contest data — Debian.
- glibc, GCC 4.8 and GCC 5, libstdc++6 transition — toolchain pieces — Debian.
- musl — small POSIX C library, possible new ports — not in the archive as a port then.
- crosstool-ng — external cross toolchain builder (from a questioner) — not stated.
- OpenLDAP, Cyrus SASL — example dependency cycle — Debian.
- "Dappomatic" (UNCERTAIN, possibly debomatic) — build service used for the 1,000-package test.

## Open questions and things to verify

- From 2015. Cross-building in Debian has improved a lot since (our note: crossbuild-essential packages and sbuild host-arch support are routine now). Re-check current sbuild cross options before writing CI.
- The "g++ for host" proposal name and its final form are UNCERTAIN; check what Debian settled on.
- Numbers (22,000 vs 3,000 installable; 1,000 packages, under half built; 190 and 120 bugs) are as heard and dated.
- Whether to replace our qemu-user arm64 image steps with cross builds needs a separate look at what actually runs there (our note).
- Speaker surname is reconstructed (Grohne) from the captions; UNCERTAIN spelling.

## One line from the talk

"Host is most often right, with some exceptions."
