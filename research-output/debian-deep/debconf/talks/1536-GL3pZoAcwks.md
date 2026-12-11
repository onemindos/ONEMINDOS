<!-- SPDX-License-Identifier: Apache-2.0 -->
# Multiarch crossbuilding

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=GL3pZoAcwks |
| Event and speaker | DebConf12 (from the archive link in the transcript header); speaker name not stated in the talk (works on cross-building, paid by Linaro as they say) |
| Length | 37 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — background on cross-building for another CPU type (our arm64 boards); the 2012 status is badly dated and trixie has since matured this (lowered from 3) |

## The answer first
The talk explains how Debian builds software for one kind of CPU while running on another ("cross-building"), and how multiarch made it far more reliable. For OneMind this is background for building arm64 packages (Raspberry Pi 5, Jetson) from x86 CI machines. The talk's state of play is from 2012, so check what works today before relying on it.

## What the talk says
- [02:05] Terms: "build" is the machine you build on, "host" is the machine you build for, "target" matters only for compilers. Most confusion comes from this naming.
- [02:39] Cross-building in Debian is old (a script from 1997), with several tool generations since: dpkg-cross, apt-cross, xapt, pdebuild-cross and a tool from Ubuntu later renamed xdeb. apt-cross in particular was complicated and mostly broke.
- [05:14] Multiarch (installing libraries of several CPU types side by side) changed this. sbuild can now install cross dependencies itself, and new multiarch-style cross compilers (a student project that summer) no longer need hacked "cross" library packages.
- [05:52] The speaker runs a cross-build daemon (reprepro plus rebuildd plus sbuild) over about 300 packages.
- [09:14] Of 99 basic packages, 65 failed just because dependencies could not be installed; each fix is a one-line package change.
- [20:29] Each package is labelled for multiarch: "same" (libraries that can sit side by side), "foreign" (tools that run on the build machine, like make), or unmarked. Too many tools lacked the foreign label, which is the main blocker. A proposal: treat architecture-independent build dependencies as foreign by default.
- [10:46] Test programs cannot run on a foreign CPU, so answers are cached from a shared list (autoconf cache files); wrong answers can build fine but behave wrongly (the example [14:32]: a shell without job control). The speaker says he has cross-built a lot but tested very little of it [14:56].
- [24:51] Remaining breakage: builds that run their own freshly built tools, helper "config" scripts, install scripts that fail on a foreign CPU, rpath editing, and GObject introspection. QEMU hides many of these, but the speaker notes it did not exist yet for the new arm64 port.
- [30:08] Bootstrapping a new CPU: analysis tools (libdose, OCaml) compute how few packages must be cross-built before native building can take over. One analysis said 158 packages; another said 55 [34:06]. The speaker warns these tools are brand new and may not yet work right.
- [17:58] Tools that depend on the CPU must be called with a CPU-prefixed name (for example the prefixed pkg-config wrapper), and a cross-gcc defaults package is needed so the prefixed compiler name exists; which package should provide these links was still open.
- [29:15] Packager advice: include dpkg's cross-build variables file and use debhelper, pkg-config, autotools or CMake; then cross-building mostly works, and anything clever makes it harder.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Build arm64 images with native arm64 runners or QEMU first; treat true cross-building as a later option | Adapt | CI, image build for Pi 5 and Jetson | Cross-building still hits the failure classes listed here (our note: QEMU-user and native runners are far easier today) |
| Test any cross-built package on a real board before shipping | Take | Hardware lab, T1-T5 boot tests | Speaker admits most cross-built output was never tested |
| Label multiarch correctly in our own .debs and build them with debhelper, pkg-config and CMake or autotools | Adapt | Our own .deb packages | The talk says these make cross-building mostly work; installing on any board is (our note) |
| Study the bootstrap analysis idea only if we ever add a new CPU type | Watch | Next-major-release plan | Not needed for Debian's existing arm64 port (our note) |

## Debian packages, tools and commands named
- dpkg-cross, apt-cross, xapt, pdebuild-cross, xdeb
- sbuild, reprepro, rebuildd, buildd
- apt-get build-dep with a foreign architecture, multiarch (same, foreign)
- autoconf cache files, pkg-config (triplet-prefixed wrapper), build-essential, cross-gcc defaults
- debhelper, CMake, QEMU
- libdose (dependency analysis), debootstrap

## One line from the talk
"The terminology is incredibly confusing."
