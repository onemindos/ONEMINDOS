<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building a busybox-based Debian rootfs with mmdebstrap

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=UrDlUWNNkDY |
| Event and speaker | A Debian conference (the transcript's archive link points to DebConf22, 2022). A pre-recorded talk by Nobuhiro Iwamatsu (Toshiba, Debian developer) and Kazuhiro Hayashi, with live questions after. |
| Length | 24 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — we already use the tool; one size trick is worth taking, and the busybox route is clearly not for our main image |

## The answer first

The talk shows how to make a very small Debian system with mmdebstrap, the same tool we use to build our base. Two tricks are shown. Dropping manuals and documentation at install time cut their image by about a third. Swapping the usual core tools for BusyBox (one small program that stands in for hundreds of basic commands) cut it to about 31 MB, but broke the normal behaviour of Debian packages.

The single most useful thing for OneMind: test the documentation-exclude option in our base build, keeping the licence files. Leave BusyBox out of the main image.

## What the talk says

- [01:19] The speakers build products on Debian, from servers to small embedded devices. Some need a system of 64 MB or less to fit in small flash chips, and small images also help over-the-air updates and containers.
- [02:01] A default Debian image brings systemd (the system and service manager), the dash and bash shells and everything they depend on. The idea: leave those out, or replace them with BusyBox.
- [02:39] debootstrap, the classic tool for creating a Debian tree, needs manual work for this kind of trimming. So they chose mmdebstrap.
- [03:22] mmdebstrap stands for "multi-mirror debootstrap". It can read several package sources at once, has many options, and offers "variants" (preset package selections). When the target processor differs from the build machine it uses QEMU (a processor emulator) behind the scenes. Authors are named as Johannes Schauer and a second person (name unclear, UNCERTAIN).
- [04:29] Speed: about twice as fast as debootstrap. For the smallest standard variant, 27 seconds against 12. A second comparison for the package-building variant is also "half the time" (exact figures garbled, UNCERTAIN).
- [05:34] Basic use needs a suite (which Debian release) and a target (a folder or archive file). More than one mirror may be given. Options exist to choose the variant, pass settings to apt and dpkg, and run hooks (your own commands at fixed points before and after installing).
- [07:13] Example 1: smallest standard variant of unstable. About 12 seconds, 127 MB.
- [07:41] Example 2: tell dpkg to skip manual pages, documentation and similar files while installing (a path-exclude setting passed through mmdebstrap's dpkg option), with a matching path-include so copyright files stay. About 15 seconds, 82 MB.
- [08:39] Example 3: add the nginx web server with the include option. Size rises to 146 MB because of what nginx depends on.
- [09:21] BusyBox image: use the "custom" variant, which installs only the packages you list and their dependencies. Files and folders that the left-out packages would have created must be made by hand in hooks.
- [10:32] The listed packages are dpkg, busybox, libc-bin (heard unclearly, UNCERTAIN), base-files, base-passwd and debianutils. mmdebstrap ships a ready hook folder for BusyBox with two scripts: one creates the user and group files at the start, the other installs BusyBox's command links during the first unpack. Their own hooks add the startup table and startup script.
- [13:02] Result: about 4 seconds and about 31 MB (package count heard unclearly, UNCERTAIN).
- [13:19] BusyBox plus nginx: they also need init-system-helpers, sysvinit-utils and a hand-made web-server user. Result about 111 MB, which is 35 MB less than the standard build, with 87 packages against 141.
- [15:28] Problems. They tested only the minimum. Debian's BusyBox lacks features a full system expects, so some packages fail to install or set up. Commands exist but reject options (the example is an SELinux option of the copy command). BusyBox's shell is not fully compatible with scripts written for dash. The user must write the hooks. Bugs are reported but may never be fixed.
- [17:50] Comparison with Alpine Linux, the well-known BusyBox-based system: its nginx image is about 27 MB. The main reason given is musl, a much smaller C library (the base library every program uses) than Debian's glibc, plus fewer dependencies.
- [19:17] Ways to shrink further: rebuild Debian packages against musl (rejected: too costly to maintain); use gcompat, a layer that lets glibc-built programs run on musl (still being tested); trim dependencies.
- [21:00] Summary: a BusyBox image is about half the size of the smallest standard one, but many problems remain. In questions, an audience member asks why not build against musl directly; the speakers have no answer yet. The host calls it closer to a research project.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep mmdebstrap for the base tree. | Take (we already do this) | Image build | The talk confirms it is the fast, flexible, Debian-native tool. |
| Trial dpkg path-exclude for manual pages, documentation and unused translations in the base build, with path-include to keep every copyright file. Measure the saving. | Adapt | Image build, update bundle size | It saved about 45 MB in the talk's example. Smaller images mean smaller updates for field boxes. Copyright files must stay for our licence tracking and SBOM. The repo shows no such exclude today. |
| Record image size and package count for every build and show the change in CI. | Take | CI, release report | (our note) The talk reports size and package count after each change; doing the same in CI makes size growth visible before it ships. |
| BusyBox as the base of the main image. | Not for us | Root filesystem | We need systemd for updates, health checks, add-ons and the desktop. The talk itself says package scripts break and testing was minimal. |
| A tiny BusyBox-based tree (custom variant plus mmdebstrap's BusyBox hooks) for the rescue system only. | Watch | Recovery and rescue system | A rescue system runs few packages, so the talk's problems matter less there. (our note: compare against what the rescue build does today before changing anything.) |
| Use mmdebstrap hooks (setup and customize) for small fixed changes to the base, rather than extra build stages. | Watch | Image build | Keeps changes inside one reproducible step. Only worth it if it removes a stage we have now. |
| musl or gcompat on Debian. | Not for us | Whole OS | Unfinished even for the speakers; it would leave the Debian-native path. |

## Debian packages, tools and commands named

- mmdebstrap — builds a Debian tree from one or more mirrors — a Debian tool; the talk uses its hook folder shipped with the package.
- debootstrap — the classic tool for the same job — a Debian tool.
- mmdebstrap options named: variant (including custom), include, dpkg option, apt option, hook folder, setup hook, customize hook — as described in the talk.
- dpkg path-exclude and path-include — skip or keep files by path at install time — dpkg settings.
- busybox — one small binary providing many basic commands — the talk uses Debian's package.
- dpkg, libc-bin, base-files, base-passwd, debianutils — the minimal package list for the BusyBox image — Debian packages.
- init-system-helpers, sysvinit-utils — extra packages needed for nginx on the BusyBox image — Debian packages.
- nginx — web server used as the test payload — Debian package.
- systemd, dash, bash — parts of a default image the speakers try to avoid — Debian packages.
- QEMU — emulator used by mmdebstrap for other processors — named as the back end.
- Alpine Linux — BusyBox and musl based distribution — used for comparison only.
- musl — small C library — the talk compares Debian's musl package with glibc.
- gcompat — glibc compatibility layer for musl — the talk says it is still being tested in Debian.

## Open questions and things to verify

- The talk is from 2022 and used Debian unstable of that time. (our note) Sizes and package counts differ on Debian 13; measure on our own pinned snapshot.
- Several numbers were unclear in the recording: the second speed comparison, the nginx build time, and the package count of the bare BusyBox image. All UNCERTAIN.
- The claim that musl is "about 30 times" smaller than glibc is as heard; it is unclear what exactly was compared. UNCERTAIN.
- (our note) Removing documentation can break a few packages that read their own doc folder; test first boot and the full battery once before adopting.
- (our note) Check whether excluded files change what the SBOM and CVE scanners see; they read the dpkg database, which should be unaffected, but verify.
- The second mmdebstrap author's name was not clear. UNCERTAIN.

## One line from the talk

"However, we think there are still many problems."
