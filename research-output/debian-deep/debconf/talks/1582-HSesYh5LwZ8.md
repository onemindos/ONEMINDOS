<!-- SPDX-License-Identifier: Apache-2.0 -->
# Bootstrapable Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=HSesYh5LwZ8 |
| Event and speaker | DebConf11 per the transcript header; the speaker introduces himself by a nickname that sounds like "Wookie" (UNCERTAIN) and works with Linaro |
| Length | 45 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a deep look at how Debian could start a new CPU port from nothing; background for arm64 work, but we use ready-made Debian packages |

## The answer first
The talk explains why Debian cannot easily build itself from nothing: some packages need each other to be built. It proposes "staged" cut-down builds to break those loops. OneMind does not bootstrap a port, so this is background, with one real lesson for our arm64 images.

## What the talk says
- [00:25] Bootstrapping means making a whole new CPU architecture. Debian does this about once a year (the speaker says about 17 times so far) [05:00]. New ports usually start from another distro's files (armhf from a Gentoo-based tarball, armel with Angstrom), which he finds embarrassing for "the universal operating system" [06:18].
- [00:56] The core problem is cyclic build dependencies: package A needs B to build, and B needs A. Many people think of a dependency "tree", but it is really a tangled graph [11:07].
- [03:02] He separates build dependencies (needed to compile) from install dependencies (needed to run). Both matter, because installing a library pulls in what it needs.
- [13:21] Analysis with the cross-building tool xdeb and graph tools (dot, a strongly-connected-components filter) showed the same loops again and again [17:15]: the print library Poppler with Qt and Cups, Kerberos with OpenLDAP, the maths libraries Lapack and Atlas, WebKit, and GObject introspection.
- [17:55] Of about 9,000 packages checked, roughly 2,200 (24 percent) sat in some loop. Yet there are only about 20 distinct loops, so about ten well-placed cuts could fix most of them [25:05].
- [20:44] Proposed fix: a second build-dependency list for a reduced "stage one" build, switched on through the build options variable. Many cuts are small debhelper edits, such as skipping one binary package. He first said these stage builds should not be uploaded to real repositories, but after pushback from the room he agreed a separate repository of them is wanted [21:51-24:03].
- [28:06] Tooling is missing: something that finds the loop, picks the staged package to build first, then rebuilds normally. A Google Summer of Code student started on it. People in the room ask for a regular automatic test bootstrap so the work does not rot [31:28].
- [35:09] Cross-building (building for one CPU on another) is separate but closely linked. A bug tag for cross-build problems exists. Failures were then only wishlist bugs; the speaker argues they should count as normal bugs, with some pushback for hard cases such as language compilers [42:08]. Perl and Python were fixed to cross-build, Haskell still resisted [39:44].
- [07:36] From the audience: cyclic install dependencies can make recovery from a broken upgrade (for example a full disk) fail, leaving an inconsistent system that needs manual forced installs.
- [25:35] A generic no-docs build option and moving documentation to arch-independent build steps (with multiarch) would shrink the loops a lot.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Do not bootstrap a port; consume Debian arm64 binaries from the pinned snapshot | Not for us | Image build | We never need a from-scratch architecture |
| Know that our own .deb packages should build on a clean machine without hidden loops; use Debian build profiles (our note: the idea in this talk became build profiles such as nocheck and pkg.*.stage1) | Adapt | Our own .deb packages, CI | Keeps our packages rebuildable and our SBOM honest |
| Cross-building was uneven in 2011 (talk); our note: check today and prefer arm64 builds in native CI or QEMU | Watch | Pi 5 and Jetson images | Our note: fewer surprises than cross-compiling |

## Debian packages, tools and commands named
- xdeb (cross-building helper; script find-cycles in its examples)
- dot and related Graphviz tools (including a graph-programming language, GVPR)
- debhelper (option to skip a binary package, dh_* with -N)
- cdbs (older packaging helper)
- dpkg-buildpackage, DEB_BUILD_OPTIONS
- debtree (dependency graphing; mentioned as less suitable)
- apt (its install-order logic for cycles is compared)
- multiarch (expected to remove many loops)
- Bug tracker (BTS) cross-build tag

## One line from the talk
"You always thought it was a tree. It isn't."
