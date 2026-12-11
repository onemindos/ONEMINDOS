<!-- SPDX-License-Identifier: Apache-2.0 -->
# The state of the bootstrap

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=_bvVpoo3aeE |
| Event and speaker | DebConf14 (named in the transcript header); a Debian developer reporting on a bootstrap and cross-building sprint held in Paris just before; name not stated in the talk |
| Length | 45 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 - a 2014 progress report on cross-building and bootstrapping Debian; most of it is now solved, and we build images from existing packages rather than from nothing |

## The answer first
This is a status update from people trying to make Debian buildable from nothing and cross-buildable for other CPU types. It gives us background on why cross-building is hard and which Debian features came out of it (build profiles, multi-arch, cross toolchains). We do not need to act on it today.

## What the talk says
- [02:11] "Bootstrapping" Debian (building it from zero on a new CPU type) is hard mainly because of circular dependencies between packages. A script called rebootstrap cross-builds the core set; at the time it got about 40 packages in before breaking.
- [04:37] Small archive problems block it: the list of essential packages is only known after building, build-essential needs are not written down, and virtual packages hide which real package provides what.
- [07:05] Packages say which ABI (for example armhf) they use, not which exact CPU level (v6 or v7). That is why Raspbian kept a separate repository. Nobody had volunteered to add the metadata, and the dpkg maintainer would accept it only if it stayed out of dependency solving.
- [09:49] Cross-compilers in the main archive (details at 21:00 to 23:20): only a few "fast to many" pairs make sense, one target per source package is the safer plan, and a bare-metal toolchain for small ARM chips already exists. Two ways to build GCC cross-compilers were compared: reuse the multi-arch libraries already in the archive, or the older bootstrap method.
- [24:04] Ideas: split pkg-config so a tiny multi-arch part supplies the triplet name; write build dependencies on "gcc for host" versus "gcc for build" using multi-arch; let each package ship its own autoconf cross settings in a .d directory so the old dpkg-cross helper can go away.
- [32:00] Packages that need foreign dependencies cannot migrate to testing without release-team help (a "faux package" entry in the migration tool).
- [34:20] Tools that run the built program to make docs (like help2man) annoy cross-builders, and the result can differ from a native build.
- [35:43] Libtool was only half split into script and binary parts; the fix was still unfinished and had blocked multi-arch builds for two years.
- [40:06] Build profiles (a way to mark build dependencies as optional, such as for a cross or stage-one build) were redesigned at the sprint: the profile namespace prefix was dropped. Also: botch (bootstrap ordering tools) was in the new queue, and dpkg gained a "target architecture" (43:30). The "nodoc" build option was to be made official, usable as a build option or a profile (42:42).
- [22:33] sbuild now handles multi-arch build dependencies (the previous night's work), and each cross-toolchain source package targets one architecture.
- [17:07] Many -dev packages still put headers in /usr/include instead of the per-architecture directory, which gives wrong headers in cross builds; a Lintian check was suggested. This matters for our own .deb packages (our note).
- [14:17] Firmware for QEMU systems and similar boot code needs a cross compiler; today it is done by building a compiler inside the package, which is ugly but lets users rebuild it.
- [43:41] Still unsolved: multi-arch with interpreted packages such as Perl modules, about 300 affected packages.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Know that arm64 images built on x86 use emulation or cross-builds; keep our arm64 image built from native arm64 packages (our note) | Watch | Image build for Pi 5 and Jetson | Cross-building a package is still fragile |
| Use build profiles (such as nodoc) for our own .deb packages (our note) | Adapt | Own .deb packages | The talk shows where this feature came from; check how Debian 13 supports it before relying on it |
| Rebuilding Debian from scratch | Not for us | Image build | We pin snapshot packages instead (our note) |

## Debian packages, tools and commands named
- rebootstrap, botch, sbuild, debootstrap, dpkg-cross, pkg-config
- gcc, binutils, libtool, multi-arch, build profiles, build-essential
- autoconf (config.site), lintian, britney (release-team migration tool), help2man
- QEMU firmware example, GRUB EFI

## One line from the talk
"This is a super low-tech presentation."
