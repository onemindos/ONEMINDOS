<!-- SPDX-License-Identifier: Apache-2.0 -->
# Policy Team BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=gEWMH8QFAHw |
| Event and speaker | DebConf17 (named in the archive link of the transcript header); two Policy team members present, names garbled in the captions (heard as "Sean Witten" and "Ross Albury", UNCERTAIN) |
| Length | 58 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on how Debian rules are written and checked, little we can build directly |

## The answer first
This is a discussion session with the Debian Policy team (Policy is the written rulebook for how Debian packages must behave). It explains how rules change and why Debian upgrades work. For OneMind it gives a useful idea: write a rule down and add an automatic check, and most people follow it. It adds no new tool we need.

## What the talk says
- [00:49] How a rule changes: someone opens a bug against the policy package, people discuss, wording is proposed, and three Debian developers must agree before it goes in. Objections stop the process; it runs on consensus.
- [03:55] Two meta rules: policy is not a stick to beat maintainers with, and it should not make many packages buggy overnight. Fix the archive first, then change the text.
- [05:46] Lintian (the Debian package checker) usually comes first. A new check shows how many packages fail, and many maintainers fix their packages as soon as it complains.
- [09:00] Policy lags behind reality. systemd needed new documentation (some of it was added the day before); [10:29] multi-arch (installing packages for several CPU types) and triggers (how packages react to each other's changes) are still thin or missing.
- [46:13] Timer units: Debian still supports non-systemd init, so a package using a systemd timer must also work under cron. The idea is to solve it once with helper scripts, like init-system-helpers does for init scripts and unit files.
- [11:52] One speaker argues policy is an underappreciated reason Debian can upgrade from one release to the next; the other says testing deserves most of the credit and written rules are the second half.
- [14:38] Writing a rule down plus a Lintian check gets people to follow it about 90 percent of the time, with the rest mostly misunderstandings.
- [15:38] Debhelper (the helper tool nearly everyone uses to build packages) is mentioned but not required by policy. Policy acts as the spec behind it.
- [20:59] Someone is working on building policy with Sphinx and reStructuredText instead of DocBook.
- [22:24] Lintian levels combine how serious a problem is with how sure the check is. An override can carry a written comment, which then shows on the Lintian website; the speakers say such comments are useful.
- [31:29] Long debate on shipping upstream changelog files: they can be huge and get duplicated across split packages; others want them for offline use.

- [55:30] Filesystem layout: policy follows FHS 2.3 with many Debian exceptions. A bug asks to move to FHS 3.0, mainly to allow /usr/libexec; the speakers say FHS looks dead upstream and an exception would be the easy fix.
- [38:44] Sharing doc directories between split packages is hard: a binary-only rebuild on one architecture changes the version, which breaks a version rule on the copyright file. The speaker calls it trading disk space for release-critical bugs.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every .deb we build and write a reason beside each override | Adapt | Our own .deb packages, CI | The talk shows lintian checks plus written reasons give cheap, lasting quality (our note: make it a CI gate) |
| Read the systemd timer and cron guidance when it lands in policy | Watch | Go daemon, backup timers (restic) | Our box is systemd only, so we can use timers freely (our note) |
| Copy the "rule plus automatic check" habit for our own decisions file | Adapt | Repo docs and CI gates | (our note) Our house rules are stronger if each has a test |

## Debian packages, tools and commands named
- debian-policy (the package holding the rulebook), lintian, lintian.debian.org
- debhelper, a doc-symlink option heard as "DH link doc" and "DH installs changelogs" (UNCERTAIN exact names, likely dh_installdocs --link-doc)
- autopkgtest, systemd, init-system-helpers, cron, dget (UNCERTAIN, maybe dgit)
- multi-arch, triggers, FHS (filesystem layout standard), LSB
- Sphinx, reStructuredText, DocBook

## One line from the talk
"Policy is not a stick to beat maintainers with."
