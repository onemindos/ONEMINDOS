<!-- SPDX-License-Identifier: Apache-2.0 -->
# What is DPKG_ROOT? And what is it not?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=_N_al1VK-WM |
| Event and speaker | A Debian conference (the transcript's archive link points to DebConf22, 2022). The speaker is introduced as Helmut; no surname is given in the talk. |
| Length | 19 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 4 — our base image is built in the exact mode this talk explains, and the talk states the limits of that mode |

## The answer first

DPKG_ROOT is a small switch inside Debian's package installer. It lets packages be installed into a folder without "entering" that folder first. Our image build uses this: it runs mmdebstrap in "chrootless" mode because that is the mode that works inside a container build.

The key lesson: Debian only promises this mode for a small core set of packages, and only for a fresh install. So keep the chrootless step limited to the minimal base, install everything else the normal way, and add a check that the result matches a normal build.

## What the talk says

- [00:54] DPKG_ROOT is an environment variable (a named value handed to a program). dpkg, Debian's low-level package installer, sets it whenever it runs a maintainer script (a small script a package runs when it is installed, for example to create a user). A script is meant to put the variable in front of every file path it touches.
- [01:19] It has always been set since Debian "stretch", so there is no old-version worry. Almost always it is empty. It is a niche feature, meant for architecture bootstrap (bringing Debian up on a new kind of processor).
- [02:02] Normal install: dpkg unpacks files and runs the script on the same system. The variable is empty.
- [02:58] Install inside a chroot (a folder treated as if it were the whole system) or a container: everything runs inside. Still empty.
- [03:27] dpkg run from outside with a target folder: dpkg itself enters the folder before running each script, so the script and its tools come from inside the folder. Still empty. This has worked for a long time.
- [04:22] The new part is a dpkg flag, --force-script-chrootless. Now dpkg does not enter the folder. The script, its interpreter and its tools all run from the outside system and must work on the target folder. Only now is DPKG_ROOT filled in, with the target folder's path.
- [05:05] Why: to install packages built for a processor the build machine cannot run. The usual answer is QEMU (a program that imitates another processor), but QEMU often fails early in the life of a new architecture. This mode needs no QEMU. It is also much faster, but speed is not the goal, because keeping the mode working across many packages costs real effort.
- [06:06] Scope: only the packages needed to build other packages (the "build-essential" set). That is about 50 maintainer scripts and about 150 binary packages. Only installation is covered, not upgrade or removal. Most maintainers have applied the patches; three were still open.
- [07:06] How a script supports it: add the variable in front of paths when using general file tools. Leave Debian's own helpers alone, because they already read the variable: dpkg triggers, dpkg-maintscript-helper and update-alternatives are named.
- [07:57] It is tested. A demo repository regularly builds a system both ways and checks that the chrootless result is identical to the normal one. If a maintainer breaks it, the team notices.
- [08:33] Why it is a "force" flag: a package has no way to declare that it supports the mode, and the mode needs the right tools on the outside system. The working rule today: install the same set of packages, same versions, on the outside system for the build machine's own processor.
- [09:40] A possible future: split package dependencies into "needed to run" and "needed by the maintainer scripts". The RPM world has a limited form of this. The speaker is unsure whether it is a good idea; it might also make stable-to-stable upgrades easier by breaking dependency loops.
- [11:42] Question: which patches remain? The speaker does not know offhand: one important package (heard unclearly, possibly PAM, UNCERTAIN) and two less important ones.
- [12:28] Question: can a script run the program it just installed? No. Programs inside the target folder cannot be run in this mode. The script must use the copy from the outside system.
- [14:08] Question: how is it kept working? A scheduled job, about weekly, runs mmdebstrap in both modes and compares the output. There is no per-package test and no plan to widen the supported set. The risk to normal installs is close to zero, since the variable is empty there.
- [16:44] Question: where is this useful? It is one step of bringing up a new architecture: after the core packages are cross-built (built on another kind of machine), this turns that set of packages into a first system that can build packages natively.
- [17:35] Question: is editing every path error-prone? Yes. The better fix has been deleting old maintainer scripts and moving to declarative packaging (the package states what it needs, such as a user account, and a standard tool does it).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep the chrootless mmdebstrap step limited to the minimal base (variant minbase). Never add extra packages to that step. | Take (we already do this) | Image build (base tree script) | The talk promises the mode only for a small core set. Our base script already uses chrootless with minbase; write the rule down next to it so nobody adds an include list later. The talk's working rule also asks for the same packages in the same versions on the outside system, so the build container should come from the same pinned snapshot as the target (our note: verify). |
| Install every later package (desktop, k3s helpers, our own .deb packages) the normal way, inside the tree, not chrootless. | Take | Image build (later layers) | The talk limits support to the core set and has no plan to widen it. (our note) A script that ignores DPKG_ROOT would act on the build machine, not on the image. |
| Add a periodic check: build the base once chrootless and once in a normal mode on a Linux runner, and compare. | Adapt | CI, hardware lab runners | This is how Debian itself guards the mode. It catches a Debian package update that breaks chrootless before it lands in a release. |
| Write our own .deb packages with no maintainer scripts where possible: use sysusers.d for accounts, tmpfiles.d for folders, dpkg triggers for the rest. | Take (we already do parts of this) | Our .deb packages and kits | The talk's preferred fix. The repo already ships sysusers.d and tmpfiles.d files. Fewer scripts also means a more reproducible image. |
| If one of our packages must have a maintainer script and could ever be installed chrootless, prefix paths with "$DPKG_ROOT" and never run a binary from the target tree. | Adapt | Our .deb packages | Costs nothing in a normal install (the variable is empty) and keeps arm64 images buildable on x86 without QEMU. |
| Consider chrootless for cross-building the arm64 base (Raspberry Pi 5, Jetson) on x86 runners. | Watch | arm64 image builds | The mode exists for exactly that and is faster than QEMU, but the outside system must hold the same package versions. Test before relying on it. |

## Debian packages, tools and commands named

- dpkg — Debian's low-level package installer — core of Debian.
- DPKG_ROOT — variable dpkg hands to maintainer scripts — set since Debian stretch, per the talk.
- dpkg --root — install into a target folder — long-standing dpkg option.
- dpkg --force-script-chrootless — run maintainer scripts from outside the target folder — the newer dpkg flag the talk is about.
- maintainer scripts (postinst and others) — scripts a package runs at install time — part of every Debian package format.
- dpkg triggers, dpkg-maintscript-helper, update-alternatives — dpkg helpers that already respect DPKG_ROOT — part of dpkg.
- mmdebstrap — tool that builds a Debian tree; used to test both modes — the talk uses it in Debian's own test job.
- QEMU — processor emulator — the thing this mode avoids.
- build-essential — the package set needed to build packages — defines the supported scope.
- rpm — the other major package manager — named for its split of dependency types.

## Open questions and things to verify

- The talk is from 2022. (our note) The three open patches have probably landed since; check the current list on the Debian wiki page for this feature before trusting any one package.
- Is everything in mmdebstrap's minbase variant inside the supported set? The talk frames the set as "build-essential"; our base is smaller than that, so it should be, but our own compare job would prove it.
- The name of the one important unpatched package was not clear in the recording (possibly PAM). UNCERTAIN.
- The talk does not cover upgrades or removals in this mode. That does not affect us: we build fresh images and update by whole-image swap.
- (our note) The talk does not mention fakeroot; our build wraps the chrootless step in it so file owners are recorded correctly. Keep that in the compare job.

## One line from the talk

"the risk of breakage is fairly low"
