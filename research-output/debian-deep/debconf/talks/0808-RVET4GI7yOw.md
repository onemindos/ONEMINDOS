<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian LTS, the good, the bad and the better

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=RVET4GI7yOw |
| Event and speaker | DebConf19 (from the archive link). Opening line names Hugo Lefeuvre, Holger Levsen and Chris Lamb, all Debian developers (names misheard in the transcript; corrected spelling). The main presenter of part one is not named. |
| Length | 48 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains how Debian old releases get security fixes and what the security tracker labels mean; we read those labels to pick update snapshots |

## The answer first
Debian LTS (Long Term Support) is a paid team that keeps fixing security bugs in a Debian release after the
normal security team stops, so each release lives at least five years. For OneMind this matters in two ways:
our box will run Debian 13 for years, so we will depend on LTS later (our note); and our update tool reads the Debian
security tracker (our note), whose labels no-dsa, postponed and ignored mean "known but not fixed by a security update
yet" (unimportant means the bug does not reach the binary users run). The single most useful thing: make sure
our security check treats no-dsa, postponed and ignored as open risk, not as "fixed", and plan our support dates
around LTS, not just the normal security window (our note: reading of the talk).

## What the talk says
- [04:01] Before 2014 Debian stable got about two years of security support, plus about a year for users to upgrade. Volunteers did not want to do the
  dull work of fixing old releases, so in 2014 an LTS effort started. The security team supported it but chose
  not to run it.
- [05:17] Goal: at least five years of life for every stable release. At the time, Debian 8 "jessie" was in LTS
  until June 2020, on amd64, i386, armel and armhf. a 64-bit ARM port was hoped for with Debian 9 "stretch" (heard only as "64"; arm64 UNCERTAIN).
- [05:59] Because volunteers were missing, a company (Freexian, misheard as "free son") collects money from
  sponsors and pays Debian developers to do the work.
- [06:25] Workflow: one person is "front desk" for a week, triaging new CVEs (public security bug IDs) and
  noting which affect the LTS release. Others then pick packages and fix them. They rely a lot on the security
  team's first triage.
- [07:45] Main job: prepare and publish security updates, usually by back-porting upstream patches (copying a
  fix into an older version), sometimes writing their own. Every paid contributor publishes a monthly report.
- [09:58] They also improve the security tracker with scripts, are looking at Salsa CI, and want a
  "proposed updates" suite for LTS so users can test fixes before release. They sometimes turn on hardening
  compiler flags.
- [11:07] Graphs show CVEs fixed rise with funded hours. Early on they had to limit which packages were covered;
  now most are, except games. A CVE count alone hides how hard each fix is.
- [12:39] Tracker labels explained: unimportant (bug in source that does not reach the binary users run);
  no-dsa (not worth a security advisory; maintainers are encouraged to fix it in a point release); ignored (fix not feasible, too much
  back-porting, better to upgrade); postponed (minor, bundled into a later update).
- [14:20] LTS has no point releases (unlike stable), so each fix either ships soon or is postponed and bundled
  into a later update through the single security suite.
- [15:05] Examples of wider impact: they wrote a libtiff fix that upstream merged and other distros reused; they
  noticed live555 (an RTSP streaming library) CVEs that upstream had not seen and reported them properly.
- [18:06] Being paid is defended: no volunteer was doing five-plus years of support anyway.
- [19:44] ELTS (Extended LTS, beyond five years) runs on a separate archive and mailing list, outside Debian,
  so it does not burden Debian teams. Users must change their APT sources to reach it. The room is split on
  whether it should move into Debian. ELTS covers only packages sponsors ask for.
- [27:15] Plan: keep five years for the next releases too, but it depends on sponsors.
- [31:52] Complaints: jessie-backports was archived without enough warning and broke production; and in jessie
  LTS only the 4.9 kernel was supported, but it was not the default, so users had to install it by hand.
- [38:09] Turning an exploit into an autopkgtest test is a useful way to fix CVEs (said by a participant).
- [39:23] How maintainers can help: test LTS updates, fix newer releases at the same time, backport newer
  autopkgtest tests to old releases, and write tricky build or test knowledge into README.source (41:34).
- [43:03] Any Debian developer may volunteer; the workflow is on the LTS development wiki page. Uploads show on
  tracker.debian.org and are announced as DLAs (Debian LTS Advisories).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat tracker labels no-dsa, postponed and ignored as "still vulnerable" in our security check | Take | Update tool (security check, snapshot picker) | These labels mean the bug is known but not fixed in a security update yet; we already read the tracker JSON (our note) |
| (our note) Install debian-security-support so the box can list packages with limited or ended support | Take | Base image | Not in the talk; Debian's own end-of-support list, already in our native plan |
| Publish a support calendar per OneMind release tied to Debian security plus LTS dates | Adapt | Release policy, docs | Our users need to know how long a box is safe; LTS gives about five years (our note) |
| Make sure our default kernel package is the one Debian actually supports | Take | Kernel, boards | The jessie 4.9 story: a non-default supported kernel left users exposed |
| Add autopkgtest-style tests that reproduce past security bugs in our own packages | Adapt | Go daemon, gateway, CI | The talk's idea of turning an exploit into a regression test |
| Watch ELTS (separate archive, paid) for boxes in the field beyond five years | Watch | Long-life field boxes | It is outside Debian and package lists depend on sponsors (our note) |
| Watch backports being archived without warning | Watch | Any package we pull from backports | Backports are not covered by LTS and can vanish (our note) |

## Debian packages, tools and commands named
- Debian LTS — paid long-term security support for old releases — Debian project
- ELTS (Extended LTS) — support beyond LTS, separate archive — outside Debian, says the talk
- Debian security tracker — CVE status per package and release — Debian service
- DLA (Debian LTS Advisory) — LTS security announcement — Debian
- Salsa CI — CI for Debian packages — Debian service
- autopkgtest — package test runner — in Debian
- tracker.debian.org — package news and status — Debian service
- linux-latest 4.9 (jessie LTS kernel) — supported kernel meta package — in Debian (jessie)
- libtiff, live555 (liblivemedia), Redis, PostgreSQL, MySQL/MariaDB — packages given as examples
- README.source — packaging note file for build quirks — Debian convention
- popcon (misheard "popcorn") — popularity contest stats — in Debian

## Open questions and things to verify
- The talk is from 2019 (jessie in LTS). Check today's LTS and ELTS dates and architectures for Debian 13 before
  promising anything to users (our note).
- Which architectures LTS will cover for trixie, especially arm64 and armhf boards we care about. Not stated for
  trixie in the talk.
- Whether our security check already handles no-dsa, postponed and ignored entries correctly. Needs a look at the
  security check script (our note).
- "Free son" is most likely Freexian; "VZ" is wheezy; "Linux latest 4.9" is likely linux-latest-4.9. UNCERTAIN wording.
- The name of the main part-one speaker is not given in the transcript.

## One line from the talk
"extend the lifetime of all Debian stable releases" (the goal: at least five years).
