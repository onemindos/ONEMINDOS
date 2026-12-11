<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Long Term Support BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=7beyxAaZ-jg |
| Event and speaker | DebConf22 (from the archive link); led by Anton Gladky, with LTS team member Utkarsh presenting a survey |
| Length | 37 |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains how long a Debian release gets security fixes and who pays; sets the clock for how long a box can stay on trixie |

## The answer first
This is an informal group session (a "BoF") about Debian LTS (Long Term Support) and ELTS (Extended LTS).
Normal security support covers about three years; LTS adds two more years on Debian's own servers at no
cost to users; ELTS, run by the company Freexian, aims for ten years in total, but only for chosen
packages and architectures and from a separate repository. For OneMind this sets our security clock:
trixie boxes get free fixes for about five years, and we must plan the move to the next Debian before
that. The single thing to do: write down our trixie end-of-support dates and keep our CVE scan gate
reading the Debian security tracker (our note: it should also cover LTS uploads).

## What the talk says
- [01:10] After a Debian release, the security team gives about three years of updates (stable, plus
  about a year as oldstable). After that, without LTS, the release gets no more fixes.
- [02:50] Home users usually upgrade in that window. Companies find upgrades every two to three years
  hard, which made Debian less attractive to them. LTS was created for this.
- [03:24] LTS adds two years of security updates for the old release. At the time, Debian 10 "buster"
  was about to move to LTS (he says around the first of August 2022).
- [03:48] ELTS adds five more years, so about ten years in total per release. Debian 8 "jessie" and
  Debian 9 "stretch" were then in ELTS.
- [04:45] The LTS team has about 12 to 15 members, funded by over 50 companies through Freexian, which
  spreads the money among developers. LTS ships about 30 to 40 updates a month.
- [06:11] LTS uses Debian's normal servers: users just keep running the usual apt update and upgrade
  and get fixes with no change.
- [07:08] ELTS does not use Debian's servers. Packages are built on Freexian's servers; you add their
  repository and signing key to your apt sources. Only some architectures and only the packages that
  paying customers use are covered; the most used get fixed first. Newer kernels are backported.
- [08:52] Regular maintainers lose interest in old releases, which is why a dedicated team exists.
- [10:09] Work includes non-security updates too: refreshing expired certificates and tzdata (the time
  zone rules) in old releases.
- [11:03] Front-desk duty (triage): checking each new CVE (public vulnerability ID) against each package and
  version. They work closely with the security team and sometimes write patches when upstream is dead,
  for any distribution to reuse. Members publish monthly reports.
- [12:33] Freexian also runs a project funding initiative: a pot of money for shared Debian projects,
  such as improving Debian infrastructure or maintaining very complex packages.
- [13:05] The team tries to ship CVE patches fast; the log4j problem of the previous year is given as an
  example of a quick response.
- [15:19] Utkarsh shows early results of an April 2022 survey of Debian Developers: 268 responses, 224
  complete. About 64% would like to spend more time on Debian; 64% are not paid for it; about half did
  not know Freexian offers grants for Debian improvement projects.
- [22:25] Security fixes for old releases are hard: you often work on software you do not know, and the
  upstream patch was written for a newer version, so it must be adapted, with risk of breaking things.
- [24:18] Testing: they use Salsa CI (Debian's GitLab CI) with autopkgtest (package tests) and build for
  several architectures. Regressions still happen and are fixed quickly.
- [25:48] ELTS was extended beyond plans because customers asked. Limits: kernel backports, fewer
  architectures, and backports of some other packages (databases such as MySQL and PostgreSQL are
  named). If a fix is not possible, they talk to the customer or move a package to a newer version,
  testing reverse dependencies. The rule is minimal changes that only fix security issues.
- [29:12] Supporting several old releases at once needed internal infrastructure changes (they went
  from one to two versions in LTS). He says four old releases will run in parallel in two years; the
  split between LTS and ELTS is garbled in the captions (UNCERTAIN).
- [30:08] Audience: packages piling up many security patches are drifting into a fork; would newer
  upstream versions or point releases be cleaner? The team says they discuss point releases, and for
  some packages (ClamAV) they already ship the newest upstream. LTS and ELTS also try to fix "no-DSA"
  issues (known but minor problems the security team does not issue an advisory for).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write the trixie support dates (security team, then LTS) into our release policy and show them to owners | Take | Release policy, update channel | Owners need to know how long a box gets free fixes (our note: check exact dates on the Debian LTS wiki) |
| Plan the move to the next Debian release well before trixie LTS ends, as an A/B image update | Adapt | RAUC A/B updates | LTS fixes come through normal apt, but our boxes take whole images, so we must rebuild often from snapshots (our note) |
| Keep the CVE gate on debsecan and Debian security-tracker data (we already do this) | Take | CVE scan gate, image build | The talk shows the LTS team triages each CVE against package and version; that the tracker records LTS uploads and no-DSA marks is our note |
| Install debian-security-support so owners see packages with limited or ended support | Adapt | Base image, box status screen | Matches the talk's point that not every package is covered for the full term (our note) |
| Do not depend on ELTS; it needs a third-party repository and key, and covers only paid-for packages | Not for us | Image sources, trust chain | Breaks our "Debian archive keys only" trust model and pinned-snapshot builds (our note) |
| Use Salsa CI-style autopkgtest for our own .deb packages | Adapt | Our packages, CI | The LTS team relies on it to catch regressions in security updates |

## Debian packages, tools and commands named
- Debian LTS — two extra years of security support on Debian servers — Debian project
- Debian ELTS — up to ten years total, on Freexian servers — not on Debian infrastructure
- apt (apt-get update, upgrade, dist-upgrade) — package updater — in Debian
- /etc/apt/sources.list — apt repository list — needs a change for ELTS
- tzdata — time zone data — in Debian, updated by LTS
- ca-certificates (implied by "certificates") — trusted root certificates — UNCERTAIN which package
- linux (kernel backports) — kernel — backported for ELTS
- Salsa CI — Debian's GitLab CI pipeline — Debian service
- autopkgtest — package test runner — in Debian
- clamav — antivirus — shipped at the newest upstream in LTS
- mailman — mailing list software — still supported in ELTS
- mysql, postgresql — databases — sometimes moved to newer versions in ELTS
- log4j (apache-log4j2) — Java logging library — example of a fast fix
- CIP kernel — Civil Infrastructure Platform long-term kernel — mentioned by an audience member

## Open questions and things to verify
- The talk is from 2022. Dates, team size, number of sponsors and ELTS terms may have changed. Check the
  Debian LTS wiki for trixie's LTS end date and which architectures LTS covers (our note: arm64
  coverage matters for our Pi 5 and Jetson boards).
- Whether LTS covers every package in main is not stated; the talk only says ELTS is limited.
- Whether LTS point releases were ever started is open.
- Names heard as "Anton Glatky" (likely Anton Gladky) and "Frixion" (Freexian) are corrected; "Edgars"
  at [01:20] is UNCERTAIN.

## One line from the talk
"We are trying to provide plus five years of support."
