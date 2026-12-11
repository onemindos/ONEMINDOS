<!-- SPDX-License-Identifier: Apache-2.0 -->
# Desmitificando Transições (Demystifying Transitions)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=MC-NYJBV0JY |
| Event and speaker | MiniDebConf Belo Horizonte 2024 (from the archive link in the transcript header). Speaker name not stated in the talk; he says he is a software engineer on the Ubuntu Server team at Canonical, an Ubuntu Core Developer and a Debian Maintainer. |
| Length | 27 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible). The talk is in Portuguese. |
| Worth for OneMind | 2 — good background on how Debian moves a library change through the archive; we only consume the result. |

## The answer first
A "transition" is what Debian does when a shared library changes in a way that forces every program using it to be rebuilt. The talk explains the steps and tools. For OneMind this is background: we pin a snapshot of Debian, so we meet the result of transitions, not the work itself.

## What the talk says
- [03:30] The talk is about shared libraries: code in .so files that programs load when they start, instead of copying the code into each program (static linking).
- [05:37] The main reason distributions prefer shared libraries is security. If a library has a CVE (a published security hole), you fix one package, not every program that bundled it.
- [06:37] API means the source-level contract between programs. ABI means the binary-level contract (how arguments are passed, calling conventions), which depends on the platform.
- [07:40] Each library has a "soname", a name with a version number, which the dynamic linker uses to load it. [10:02] Changing a parameter or return type, or adding a field to a struct, breaks the ABI, and the library author should raise the soname. [10:57] Adding a new function does not break anything, so no bump is needed.
- [09:06] "Reverse dependencies" are all packages that depend on a given package. [11:23] If the soname changes, all of them must be rebuilt (even if no signature changed), because the soname is written into each binary at build time, so you need the list.
- [12:07] Debian's release team defines a transition as an upload that needs changes or rebuilds in the packages depending on it. Two tools help: the transition tracker (progress per package) and Britney (the software that moves packages from unstable to testing and checks installability and autopkgtest results).
- [14:30] The process: upload to experimental first, get new binary packages approved by the FTP masters, rebuild the reverse dependencies, file bugs for those that break, get release team approval, upload to unstable, rebuild with binNMUs (rebuilds with no source change), remove old packages, then the release team closes the tracking bug.
- [14:47] Transitions can get tangled: one package depending on two libraries in transition is stuck until both finish. The release team schedules them to avoid this. [02:25] The "time_t" transition (then under way) is named as probably the largest ever in the archive.
- [20:06] Tools named: a reverse-dependency checker from the Ubuntu archive admins (the speaker patched it for Debian), a mass-rebuild script from the Ruby team, and a tool by Lucas Nussbaum that files bugs from rebuild results.
- [24:10] In Q&A: downgrading a package is hard because the old .deb was built against older libraries (for example an older glibc), so dpkg refuses it or the ABI breaks. A local rebuild of the old version works.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat a Debian library transition as a reason to delay moving our pinned snapshot date | Adapt | Reproducible image build (snapshot pinning) | Mid-transition snapshots can have uninstallable or half-rebuilt packages; pick snapshot dates when testing is calm (our note). |
| Rebuild our own .deb packages when a library they link to changes soname | Take | Our own .deb packages | Our packages are reverse dependencies of Debian libraries; a soname bump means a rebuild (follows from the talk; applying it to our kits is our note). |
| Never roll back a package by installing an old .deb on a newer base | Take | RAUC A/B updates | The speaker shows the old .deb breaks on newer libraries; whole-image rollback avoiding this is our note. |

## Debian packages, tools and commands named
- Britney (testing migration), transition tracker (ben files), autopkgtest
- binNMU, experimental, unstable, testing, release.debian.org bug tracking
- dpkg, glibc, shared libraries (.so, soname, -dev symlinks)
- check-reverse-depends (Ubuntu archive tools), mass rebuild script (Ruby team), a bug-filing tool from Lucas Nussbaum (name UNCERTAIN, heard as "collab queue tools")
- ICU used as an example library; PHPUnit used as an example of a big rebuild test

## One line from the talk
"Falta documentação sobre esse assunto." (Documentation on this subject is missing.)
