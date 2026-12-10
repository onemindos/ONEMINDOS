<!-- SPDX-License-Identifier: Apache-2.0 -->
# News from the APT team

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=TnxTmPRpIHw |
| Event and speaker | DebConf18, 30 July 2018 (from the archive address in the transcript header). The speaker's name is not stated in the talk. The recording starts after the talk has begun. |
| Length | 21 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2018 status report; most items are either long finished or never shipped, but three small rules are still worth keeping |

## The answer first

This is a short news round from the people who maintain APT, the tool that downloads and installs Debian packages.
Most of it is history now. Three points still matter for OneMind: never read dpkg's internal database folder directly, hold the "frontend lock" if our own tools ever call dpkg, and package unpacking time is mostly spent on decompression and disk syncing.
The most useful thing to do: make sure nothing in our scripts or daemon reads the dpkg database files directly; use the dpkg and APT commands.

## What the talk says

- [00:00] Unpacking packages is the slow part of package builds, automatic package tests, image builds and cloud machine setup. Decompressing xz (the compression format used inside Debian packages) takes about 40% of unpack time when disk syncing is switched off with eatmydata (a helper that skips the "write to disk now" calls), and about 10% with normal syncing.
- [00:38] Switching to zstd (a newer, faster compression format) halves the processor time. At its highest normal level (19) files are only about 6% larger. Slow connections pay for that; delta packages (downloading only the changed parts) could make up for it on upgrades.
- [01:28] Support is in APT 1.6 and in the dpkg shipped in Ubuntu 18.04, as an experiment. It is not in Debian. If it does not work out it will be dropped.
- [01:51] Locking. The familiar error saying the dpkg status database is locked by another process comes from a gap: APT takes the dpkg lock, must release it just before starting dpkg, and take it again afterwards. In those gaps another program can jump in.
- [02:54] The fix is a second lock file, the frontend lock. APT holds it for the whole operation and tells dpkg not to take it. A dpkg started separately sees the frontend lock and refuses to run. It is in dpkg's development branch, expected in dpkg 1.19.1; patches for APT, python-apt and PackageKit are to follow.
- [04:25] Question: can a non-root user still run read-only queries during an upgrade? Yes, as before; results may sometimes be inconsistent.
- [05:00] Sandboxing. The year before, the team put APT's download helpers in a seccomp sandbox (a kernel feature that limits which system calls a program may make), because they parse untrusted network data. It broke in practice: the C library's name lookup plug-ins can make unexpected system calls, and APT then crashed and could not download. It was turned off again. The likely plan is to return a permission error for blocked calls instead of crashing, so programs can carry on. The drawback he names: it is then harder to see which calls were blocked.
- [07:45] Network fallback. APT used to try each server address one after another, IPv6 first, with a two-minute timeout each, so falling back to IPv4 could take many minutes. Some cloud images disabled IPv6 in APT because of this. Since 1.6 APT uses a "Happy Eyeballs" style method: it alternates IPv6 and IPv4 addresses and starts a new attempt every 250 milliseconds in parallel; the first to connect wins. Fallback to IPv4 then takes about 250 milliseconds; if nothing connects there is a final 30-second wait.
- [10:20] New hooks. APT can now call helper programs over a socket using JSON-RPC (a simple message format), giving them the command, the search terms, unknown package names and the chosen packages. The use shown is a hook that prints a suggestion for an available snap; the stated aim is to let other package managers (snap, flatpak) suggest their own packages. Future ideas: let hooks change the plan (for example hold back an upgrade with a release-critical bug), and a small service so other programs can drive APT without a library.
- [14:27] A new dependency solver is being written, because the current one sometimes fails to find a solution that exists (often seen in unattended upgrades). External solvers work better but are slow because of data conversion. The new one builds on the clasp solver and tries to behave like today's APT while always finding a solution if one exists. It prefers the normal candidate versions and takes other versions only where needed, for example the fewest possible packages from unstable in package tests.
- [16:51] python-apt now raises a clear error when a package object from an old cache is used after the cache was reopened, instead of crashing, and has static typing.
- [17:48] A message from the dpkg maintainer: stop reading dpkg's database directory directly. Its format will change; the per-package file lists and MD5 files are to be replaced by mtree files.
- [18:07] Short notes: a new aptitude release that builds faster; PackageKit can now remove no-longer-needed dependencies; a separate talk on delta packages later in the week.
- [19:07] Question on why apt and apt-get behave differently: they are the same program with different default settings, which can be overridden in configuration, though this is poorly documented.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Never read dpkg's database directory directly; use dpkg-query, dpkg and APT commands | Take | SBOM generation, CVE scan, daemon, build scripts | The dpkg maintainer says the file layout will change. (our note) Check our package-listing code for direct file reads. |
| If any of our tools calls dpkg itself, take the frontend lock first, or better, call APT | Take | Kits and offline pack installer, Go daemon | The talk explains it stops a second dpkg run from cutting into a running install. (our note) The frontend lock has long been standard in Debian; confirm on Debian 13. |
| Use eatmydata only inside throwaway build environments to speed package unpacking | Adapt | Image build, CI | The talk's figures (xz is 40% of unpack time without syncing, 10% with) show syncing dominates. (our note) Safe in a build container that is discarded; never on a real box. |
| Consider zstd compression for our own .deb packages | Watch | Our .deb packages, kits | Faster unpack for a small size cost. (our note) Debian's own archive still uses xz; verify that Debian 13 dpkg reads zstd packages before using it, and keep xz as the safe default. |
| Do not add settings that disable IPv6 in APT | Take | Image defaults, cloud images | The reason for that old workaround was fixed in APT 1.6. |
| Use APT's JSON-RPC hooks to suggest a Market app or kit when a package is not found | Watch | CLI, Market | (our note) A neat fit for "Debian native first", but our root is read-only and users rarely run apt on the box. Low priority. |
| Follow the new APT solver | Watch | Image build | (our note) APT in Debian 13 ships a newer solver option; relevant only if our build hits unsolvable-dependency errors. |
| Snap suggestions | Not for us | — | (our note) We do not ship snaps. |

## Debian packages, tools and commands named

- apt (and apt-get) — Debian's package download and install tool — in Debian; version 1.6 named
- dpkg — the low-level package installer — in Debian; version 1.19.1 named for the frontend lock
- xz — current compression inside .deb files — in Debian
- zstd — faster compression — dpkg support stated as Ubuntu-only at the time
- eatmydata — skips disk sync calls to speed installs — named as in use
- delta debs — packages containing only changes — subject of another talk
- seccomp — kernel system-call filter — used, then disabled, in APT's download helpers
- Happy Eyeballs (version 2) — method for fast IPv6/IPv4 fallback — implemented in APT 1.6, not fully to the standard
- JSON-RPC hooks — new APT hook interface — new at the time
- apt-listbugs — warns about serious bugs before install — given as an example hook user
- aspcud, clasp — external dependency solver and the solver engine behind it — named
- EDSP, CUDF — data formats for external solvers — named (CUDF heard unclearly)
- python-apt — Python library for APT — in Debian
- aptitude — text-mode package manager — new release mentioned
- PackageKit — package service used by desktop software centres — named
- unattended-upgrades — automatic security updates — named
- snap, flatpak — other packaging systems — named as hook examples

## Open questions and things to verify

- All of this is 2018 status. (our note) Verify on Debian 13: zstd support in dpkg, whether the seccomp sandbox for download methods is on, and which solver APT uses by default.
- The mtree change to dpkg's database was announced as "soon"; the talk gives no date. (our note) We believe it has not fully happened, but the advice not to read the files directly stands either way.
- The talk does not say whether the experimental zstd packages would ever be accepted by the Debian archive.
- UNCERTAIN: "CUDF" and "aspcud" were garbled in the transcript; corrected from context.
- UNCERTAIN: the recording begins mid-sentence, so an introduction and possibly earlier topics are missing.

## One line from the talk

"stop accessing [the dpkg database] directly, because the format will change"
