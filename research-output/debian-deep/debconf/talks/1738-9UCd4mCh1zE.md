<!-- SPDX-License-Identifier: Apache-2.0 -->
# Keynote from the Release Team

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=9UCd4mCh1zE |
| Event and speaker | DebConf9 (2009, per the archive link in the transcript header). A Debian release team member presents; the first name heard is "Luke" (UNCERTAIN, may be misheard). The talk was first planned as another member's (name heard as "Dato", UNCERTAIN) and became a team effort; the presenter says one person prepared the slides and another the notes. |
| Length | 37 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2009 policy debate on freeze dates and release cycles; the release rhythm lesson is useful background only |

## The answer first
The Debian release team proposes a fixed freeze date (December of every odd year) instead of a floating one, with quality still deciding the actual release day. The talk gives OneMind an idea for planning our own rebase on each Debian release, but little technical content.

## What the talk says
- [00:34] The release team adds new "release assistants" so the release managers can spend their time on coordination, not groundwork. Release goals will be tracked on wiki pages open to everyone, with status, open issues and milestones [02:34].
- [03:43] Goals under consideration: basic multiarch (installing libraries of several CPU types side by side), faster boot (helped by switching the default system shell to dash), higher package quality (clean install/upgrade/removal, no package in main recommending a package outside main, rebuilding twice in a row works) [05:19]. Multiarch would be only basic, not complete, for the next release [04:12].
- [05:48] Also planned: support for new package formats (probably not ready for the then-current release), early warnings about new compilers breaking builds, removing old libraries such as GTK 1.2, and still aiming for zero release-critical (RC) bugs; over 1,000 were open [07:04].
- [07:51] The big proposal: a time-based freeze, not a time-based release. Everyone knows the freeze date in advance, so developers can plan disruptive changes. The freeze would not collide with the yearly Debian conference.
- [11:03] A gap of about two years between freezes is argued best: one year is too short, three years makes security support too long. For the next release, an exception of one year was proposed to start the habit and line up with Ubuntu's long-term releases in even years [13:08].
- [17:12] A freeze of three to four months was hoped for, with one single total freeze rather than staged freezes, which confused people [20:30]. One audience member asked how to cut freeze time by 30 percent; the answer was that a real freeze discipline should do it [23:35].
- [19:11] Audience worries: yearly upgrades are too frequent for large organisations that take a year to evaluate a release. Ideas: extend security support, or support skipping a release (needs old transition packages kept, and package-tool updates for new formats) [25:07, 26:00, 31:20].
- [14:53] An audience member noted that the boot rewrite (dependency-based, event-driven start-up) is meant for reliability and bug fixes; speed is only a side effect.
- [31:20] Skipping a release in an upgrade is complicated by multiarch: the new package-list syntax cannot be read by the old package manager, so package-tool backports would be needed.
- [28:08] One speaker asked the project to trust the release team to decide and to object only when strongly needed. A specific day (not just a month) would be fixed within about a month [33:21].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Pin and plan our base-image rebase around Debian's freeze and release calendar (our note) | Adapt | Image build (pinned snapshot packages), NEXT-MAJOR-RELEASE plan | A known freeze date tells us when to stop experimenting and when to test upgrades. |
| Give our own releases a fixed "stabilise" date, keeping quality as the gate (our note) | Adapt | Release process, RAUC A/B updates | Same idea at small scale: date-driven freeze, quality-driven ship. |
| Keep skip-upgrade in mind for boxes that sit offline for long periods (our note) | Watch | Update path, TUF metadata, field "leaf" boxes | The talk shows skipping releases is feasible but needs planning. |

## Debian packages, tools and commands named
- dash (default system shell, for boot speed)
- multiarch
- source format 3.0 (new source package format)
- release-critical (RC) bugs
- release.debian.org and wiki pages for release goals
- GTK 1.2 (old library to remove)
- gcc, python, perl (new versions tested ahead of release)

## One line from the talk
"Quality is more important than the timing of the release."
