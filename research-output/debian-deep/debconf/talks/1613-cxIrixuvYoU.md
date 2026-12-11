<!-- SPDX-License-Identifier: Apache-2.0 -->
# Backports improvements

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=cxIrixuvYoU |
| Event and speaker | DebConf11 (named in the archive link of the transcript header); speaker not stated in the talk |
| Length | 22 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2011 status talk about the Debian backports service; only a policy lesson survives |

## The answer first
This is a small, old talk about how the Debian "backports" service (newer package versions rebuilt for the stable release) fits into Debian's bug tracker, package site and upload tools. It gives OneMind almost nothing technical. One idea is worth keeping: backports are for new features, not for working around bugs in stable.

## What the talk says
- [01:00] Backports offer newer versions taken from testing, rebuilt on stable, so a stable system can get new features. Stable itself only gets security and bug fixes.
- [01:30] Since the year before, backports are an official service, using the official build machines and mirrored on the main FTP servers.
- [02:30] The bug tracker can only hold one maintainer per package, and does not know backports versions. Multiple maintainers are needed; version tracking could treat backports like another release, as it does for experimental.
- [05:04] The package website does not yet show changelogs. The archive team already provides extracted changelog and copyright files for main, backports and security. A volunteer with Perl and Template Toolkit was sought.
- [06:06] Uploads are rejected if the first backports upload lacks the original source tarball (the "orig" file), because backports is a separate archive. The speaker wants the upload tools (dpkg-genchanges) to include it automatically.
- [11:21] Merging the backports and security archives into the main archive is planned, with no date; it needs coding work. That merge would reduce or remove the orig-source problem.
- [08:25] Idea: a delayed upload queue that holds a backport until the package reaches testing, then pushes it on its own.
- [13:05] The service is for having new features available in stable, not a way around bugs. If a bug annoys you in stable, get it fixed in stable instead.
- [10:24] Backports are covered by the Debian security tracker, so one can list issues that may affect backported packages, though there are false positives and no way yet to mark an issue as backports-specific.
- [14:09] A backports policy requiring the changes file to list all changes since the last upload is to be dropped, since changelogs can be read via aptitude or the package website.
- [15:52] A package that can be installed straight from unstable may still go to backports if users want it, but keep the set small, because libraries can affect other packages.
- [21:15] Upload rights to backports for Debian Maintainers: no change, on hold.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own add-on list small and justified, as backports does | Adapt | Market kits and our own .deb packages | Every extra newer package can break others; a clear "why is this here" rule helps |
| Use bookworm-backports style sources only when a needed feature is missing in trixie (our note) | Watch | Image build, pinned snapshots | If ever used, pin backports explicitly and keep them in the snapshot list (our note); the talk only says backports users expect stability |
| Add a rule: no backport just to fix a bug that stable should fix | Take | DECISIONS and package policy | Keeps the image close to plain Debian 13 |

## Debian packages, tools and commands named
- backports service (Debian), bug tracking system (BTS), Package Tracking System (PTS)
- Lintian (warnings such as the NMU check)
- dpkg-genchanges (include original source)
- dput or dupload (UNCERTAIN, speech was unclear)
- aptitude changelog
- security tracker, packages.debian.org
- dak (archive software)

## One line from the talk
"There is no new code allowed into a stable release"
