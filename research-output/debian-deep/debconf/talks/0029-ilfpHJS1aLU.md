<!-- SPDX-License-Identifier: Apache-2.0 -->
# cross building BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ilfpHJS1aLU |
| Event and speaker | DebConf25 (from the archive link in the transcript header). Led by a speaker who introduces himself as Helmut (surname heard unclearly; probably Helmut Grohne, UNCERTAIN). A BoF is an open discussion session, so much of it is audience questions |
| Length | 29 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on how far cross building in Debian really goes, with clear warnings for how we build arm64 images and packages |

## The answer first

Cross building means building software for one kind of processor (say arm64) on a different kind (say an Intel PC).
The talk's status: about half of Debian's packages cross build today, and a cross-built package is not bit-for-bit the same as one built natively, and can even be subtly broken.
For OneMind (our conclusion, the talk does not say this in so many words): do not ship cross-built .debs of C-style software as release artefacts. Build our arm64 packages natively (real arm64 machine or VM) and use cross building only as a fast developer and debugging loop.
If a build step truly must run a foreign program, use Debian's `cross-exe-wrapper` instead of switching on emulation for the whole build.

## What the talk says

- [00:10] Status: about 60% of packages have build dependencies that can be installed for a cross build ("satisfiable"), and about 50% of all packages actually cross build. The speaker says this is about the same as for the previous release (heard as "book one", probably bookworm, UNCERTAIN).
- [00:54] Progress per language from meetings at the conference. Perl: a way to work better with pkg-config (the tool that tells a build where libraries are). Ruby: one module that almost everything pulled in was missing a multi-arch marking and blocked every extension; fixed. Go: Go module packages cannot be cross built at present, because the build installs the Go toolchain for the target machine and then cannot run it; there is a plan.
- [01:36] Also: talks with the dpkg maintainer, nothing promised. Fortran policy will change a lot (several compiler vendors and versions), which touches cross building. Python: a discussion about how to express dependencies ended without a clear result. KDE mostly just works.
- [03:14] Upstream projects are usually open to cross-build patches, most of all when the patch is generic. Debian is not alone: Yocto, PTXdist and OpenEmbedded (systems for building embedded Linux) cross build too, and a patch that helps them is likely to be accepted.
- [04:14] The "for-host / for-build" plan. A package must say whether it needs a compiler to build things that go into the package ("host") or to build helpers that run during the build ("build"). Compiler packages now come in `-for-host` and `-for-build` variants, covering gfortran and many other GCC front ends. The speaker says this all works in trixie.
- [05:15] Two rough edges: some package combinations leave GCC unable to find its linker (hoped fixed in forky, the next release), and build-essential (the standard set of build tools) does not use these packages yet. With a for-host package you must call tools with the architecture prefix. dpkg's `buildtools.mk` and debhelper supply the right variables; plain CMake, autoconf or Meson builds default to unprefixed tools, which may stop working one day.
- [06:36] Building a live ISO for another architecture is "cross installation", a different and harder problem. Two routes: lean on QEMU emulation (slow, and not really cross), or dpkg's root-directory mode (heard as "dpackage root"), which the project so far agreed to use only for bootstrapping. Widening it would need project-wide negotiation because maintainer scripts carry the cost.
- [08:16] OCaml does not cross build at all: its debhelper add-on lacks the multi-arch marking, so the whole OCaml set cannot even install its build dependencies. A volunteer offers to look.
- [09:18] Debate: should cross-build failures show on maintainers' dashboards? The speaker has resisted. Perhaps half the remaining failures are caused by a different package, so the maintainer cannot fix them, and he wants at least three active cross-build porters first. At [12:04] one person suggests opt-in. At [15:04] another argues strongly for showing it to everyone, since maintainers quickly learn which columns to ignore.
- [12:34] Which machine pairs? Most problems are generic: fix one pair and the others usually work. If a toolchain pair is missing, file a bug against the cross-toolchain package to ask for it.
- [13:37] Reproducibility: a cross build does not give the same bits as a native build. The cross toolchain has different patches and search paths, and the build ID always differs. Worse, configure-time checks that cannot run turn into guesses, and wrong guesses can produce a package that builds but does not work properly. Bash on one port was given as an example.
- [16:38] Where to look: crossqa.debian.net shows cross-build status per source package, written for porters.
- [20:21] Demo of that site. The top of a package page shows whether the build dependencies can be installed, then past cross builds and known bug numbers. It links to bootstrap.debian.net (a fuller dependency-problem report); a report there older than about a month is stale. A "404" on those links usually means there is no problem. Bugs appear on the page when tagged with the debian-cross mailing list user tags (heard as "ftcbfs" and "cross-satisfiability"). The speaker notes it is getting hard to find packages that do not cross build.
- [17:14] Unofficial architectures: add the ports archive as a source and it may work. `crossbuild-essential` is about to be dropped and replaced by a build-essential that can be installed for several architectures, which should make this easier.
- [23:20] An old problem, rebuilt packages ending up with different version numbers on different architectures (which blocks installing them side by side), is mostly solved now because the release team handles it.
- [24:13] Why cross build at all: about 150 packages must cross build to bring up a new architecture from nothing. The effort now covers thousands of packages. A handy side use: a build failure seen only on an exotic machine can often be reproduced at your desk as a cross build.
- [26:07] `cross-exe-wrapper` (name as heard, UNCERTAIN): a package that runs a foreign-architecture program and pulls in QEMU only when really needed (not for a native build, and not for 32-bit Intel on 64-bit Intel). It solved the long-standing GObject introspection problem. The rule: cross builds must not rely on system-wide transparent emulation, because build machines cannot be assumed to have it; wrap the foreign call explicitly. More packages also offer a build profile to skip introspection.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build release .debs of C-style software and images natively per architecture; do not ship a cross-built .deb of that kind | Take | Image build, our own .deb packages, reproducibility | The talk says cross results differ from native bits and configure guesses can break packages. (our note) The "never ship" rule is our conclusion; our reproducible-image promise depends on identical inputs. It does not apply to our Go binaries, which the Go toolchain cross compiles itself without configure-time guesses. |
| Use cross building only as a fast local loop and for chasing an arm64-only build failure from an x86 machine | Adapt | Developer loop, CI debugging | The speaker's own use case, though he says it fits only some failures (many fail in the test or dependency phase instead). (our note) Saves waiting on slow boards; final proof still runs natively. |
| In our own packages' build rules use dpkg's `buildtools.mk` and debhelper variables, never hard-coded `gcc` | Take | Our own .deb packages (anything with C code, real-time kernel modules) | The talk says these supply the correctly prefixed tool names, and that unprefixed tools may stop working one day. Keeps our packages cross-buildable. |
| Review where our builds lean on whole-system QEMU emulation; replace single foreign calls with `cross-exe-wrapper` where possible | Adapt | Image and rootfs builds | The talk's rule is to keep emulation narrow and explicit. (our note) We already emulate one architecture under qemu-user in some build passes and have hit an emulation crash there (noted in our image docs). |
| Check crossqa.debian.net before planning to cross build any Debian package we rebuild (for example an engine rebuilt from Debian source) | Take | Package rebuilds, local AI engines | One look tells us if it cross builds and what blocks it. (our note) Only useful if we cross build that package at all. |
| Do not use Debian's Go-module packaging route for cross builds of our Go daemon | Watch | Go daemon and CLI | The talk says Go modules cannot cross build in Debian today. (our note) The plain Go toolchain cross compiles on its own, so this only matters if we package Go libraries the Debian way. |
| Cross installation of a whole image without emulation (dpkg root mode) | Watch | Image build | The project only agreed to use it for bootstrapping today. (our note) It would speed up arm64 image builds on x86 if that changes. |

## Debian packages, tools and commands named

- crossqa.debian.net — website with cross-build status per source package — Debian service.
- bootstrap.debian.net — fuller report of unsatisfiable build dependencies — Debian service.
- dose (heard as "doze") — dependency solver and checker behind those reports — named as a Debian tool.
- gcc-for-host, gfortran-for-host and the `-for-build` variants — compiler packages that say which side of a cross build they serve — the talk says they work in trixie.
- build-essential — the standard build tool set — in Debian; to become installable for several architectures.
- crossbuild-essential — today's cross tool set — in Debian; about to be dropped.
- dpkg `buildtools.mk` — makefile snippet giving prefixed tool names — part of dpkg.
- debhelper — the standard packaging helper — in Debian.
- dpkg root-directory mode (heard as "dpackage root", probably `DPKG_ROOT`, UNCERTAIN) — install packages into another tree without emulation — part of dpkg, limited to bootstrapping.
- qemu — processor emulator — in Debian.
- cross-exe-wrapper — runs a foreign program, using QEMU only when needed — the talk says it is a Debian package.
- pkg-config — tells builds where libraries are — in Debian.
- dh-ocaml — OCaml packaging helper; blocks OCaml cross builds — in Debian.
- GObject introspection and its skip profile (heard as "no GRR", probably `nogir`, UNCERTAIN) — build-time step that runs target code — in Debian.
- DDPO — the per-maintainer package overview dashboard — Debian service.
- debian-cross mailing list — where to report problems.
- Yocto, PTXdist, OpenEmbedded — other cross-building distributions — not Debian.

## Open questions and things to verify

- The speaker's surname and the name of the earlier release ("book one") were not heard clearly. UNCERTAIN.
- The 60% and 50% figures are as heard; check crossqa for current numbers.
- The user tag names for bugs ("ftcbfs", "cross-satisfiability"), the package name `cross-exe-wrapper` and the profile name for skipping introspection are UNCERTAIN spellings.
- Has the build-essential change landed, and is crossbuild-essential gone? The talk describes it as upcoming.
- Is the GCC "cannot find its linker" problem with for-host packages fixed after trixie?
- The Go cross-build plan was mentioned without detail. (our note) Check before we package any Go library the Debian way.
- (our note) Which of our own build steps run under whole-system emulation today, and do they affect the bits we ship? Worth one measured comparison of an emulated build against a native one.
- The speaker points to earlier talks (one in Kosovo on cross installation, one in Toulouse on cross-building status) for detail not repeated here.

## One line from the talk

"Just having something cross-buildable does not mean it works."
