<!-- SPDX-License-Identifier: Apache-2.0 -->
# Derivatives Round Table

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=QcPQB3Dg6o4 |
| Event and speaker | DebConf7, 2007 (from the archive link in the transcript header); a panel led by a facilitator named Benjamin (surname garbled in the transcript), with speakers from several Debian derivatives (Ubuntu, Debian Edu, Debian Med, a web-kiosk project and two government projects, Venezuela and Extremadura in Spain) |
| Length | 53 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — OneMind is a Debian derivative, and these are the lessons of earlier ones: keep the diff small, send changes back, file bugs with patches. |

## The answer first
Panel talk by people who run Debian-based distributions. The shared advice: stay as close to Debian as you can, use preseeding (pre-answered install questions) instead of forking, and send patches back one bug at a time. This is a good checklist for our "Debian native first" rule.

## What the talk says
- [01:00] The facilitator counts about 200 Debian-based distributions. He expects most Debian users soon to run Debian indirectly, through derivatives.
- [05:00] One speaker built two derivatives. The first was a secure-by-default desktop using SELinux (strict policy); Debian was not ready for SELinux, and the change needed edits to essential packages. The second was an unattended installer based on preseeding. Bug reports and a packaging request sat unanswered for years (about 08:18), and a safe default (automatic disk repair, fsckfix) never got a Debian config option (about 09:35).
- [10:18] The Venezuelan government distribution changed very little: only the desktop-base package, installer preseeding and Debian Live. It uses its own name so that people do not reject it as "not invented here" (the speaker's words, about 11:34). The speaker adds that some packages (such as the LDAP login package) cannot be preseeded fully.
- [14:30] The Extremadura (Spain) regional government distribution used a separate installer (Anaconda) because Debian lacked a graphical installer then, and packaged its own kernels and a newer GNOME for hardware support. Goal: move everything into Debian repositories.
- [18:35] Debian Edu (school Linux): focus on deployment, not new software. Their special packages shrank from about 40 to about 8 by pushing changes back into Debian. Pain: few packages configure themselves at install or upgrade cleanly.
- [26:00] Ubuntu: about 2000 modified and 9500 unmodified source packages. They wanted a separate release schedule. They say big cross-package changes in Debian need each maintainer persuaded one by one.
- [32:00] Debian Med stayed inside Debian using meta-packages (one package that pulls in a set), with no fork.
- [35:40] A web-kiosk derivative: just Debian plus a locked-down browser, a small own repo and Debian Live, with almost no modified packages.
- [44:54] Bug handling: a Debian bug-tracker maintainer asks derivatives to send patches to a specific bug each, so your diff shrinks as fixes land (about 46:30). One derivative tags its bugs with user tags in the Debian system instead of running its own tracker (about 50:54).
- [51:40] A university admin worries that Debian kernel upgrades keep one package name, so there is no fallback kernel to boot. Reply: big changes usually change the ABI name anyway.
- [41:11] Changes that touch hundreds of packages are slow: the dependency-based boot system needs edits in about 300 to 400 packages, and boot progress-bar support meets some unwilling maintainers. Release goals with zero-day NMUs (non-maintainer uploads) are the existing route (about 42:48).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own changes in small .deb packages and config, not forks of Debian packages | Take | Image build, our own .deb packages | Matches the kiosk and Debian Med examples: a small diff is cheap to maintain |
| Use preseed/debconf answers and meta-packages for roles (hub, worker, leaf; the role mapping is our note) | Adapt | Installer, role selection | Both are the tools the panel used to avoid forking |
| Keep a fallback kernel entry, which RAUC A/B slots already give us | Watch | RAUC A/B updates, GRUB | The Oslo admin's worry is solved by A/B (our note) |
| Report fixes upstream to Debian with patches | Adapt | Release process | Lower long-term diff, fewer rebases |

## Debian packages, tools and commands named
- debian-installer, preseeding, debconf, Debian Live
- reportbug, reportbug-ng, Debian bug tracking system, user tags
- meta-packages, debian-edu, debian-med, desktop-base
- selinux, kde, gnome, udev, hal, bzr, debian-cd

## One line from the talk
"one size does not fit all"
