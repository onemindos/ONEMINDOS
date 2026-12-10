<!-- SPDX-License-Identifier: Apache-2.0 -->
# Long Term Support starts in unstable

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=0aUMhorKmdw |
| Event and speaker | Roberto Sanchez and Santiago Ruano Rincon (introduced by the chair). The event is not named aloud; the archive link in the transcript header points to MiniDebConf Cambridge 2023. |
| Length | 58 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on how long Debian 13 will get security fixes and how they arrive; a few habits to copy for our own packages, nothing that changes the build |

## The answer first

Debian LTS ("Long Term Support") is a paid team inside Debian that keeps every stable release
patched for security for five years in total. Its fixes arrive through the normal security archive,
so a box built on Debian 13 gets them without any extra setup.
The talk's message to package maintainers is: think about year five on day one. For OneMind the most
useful thing is to write down our own support window per release, and to pick upstream "LTS"
versions (k3s, NATS, kernel and the like) for anything we package ourselves, with tests that run
again on every security update.

## What the talk says

- [00:24] The aim: stop treating LTS as something that begins years after a release. Treat it as one
  line running from "unstable" (the place where new package versions first enter Debian) to the end
  of a release's life.
- [02:12] History: LTS was started in 2014 through the company Freexian and Raphaël Hertzog
  (names corrected from the captions). The goal is timely security updates for five years after a
  stable release. Spare sponsor money goes to wider Debian security work.
- [04:12] Who pays and who works: dozens of public sponsors (hardware vendors, cloud providers,
  consultancies, universities, governments). At the time of the talk there were 23 paid contributors.
  The team works in the open in Debian's security tracker (the public list of known flaws per
  package) and publishes monthly reports.
- [06:43] Scale: 3,654 DLAs (Debian LTS Advisories, the LTS version of a security notice) published,
  about 3,800 counting roughly 150 follow-up fixes for regressions (an update that breaks something),
  covering more than 11,900 CVEs (numbered public security flaws).
- [08:45] What LTS is: part of the life of every Debian release, not a special edition. The speakers
  contrast this with Ubuntu, where only some releases are LTS, and compare it to Red Hat's fixed
  long support per release.
- [11:47] What LTS is not: a place for big changes, with exceptions. Sometimes a fix cannot be
  backported (copied into the older version), so the team ships a whole newer upstream version or
  narrows what is supported. Node and Go are named as hard ecosystems; for Samba the Active
  Directory domain controller part is dropped from support rather than the whole package.
- [13:54] LTS does not replace maintainers or dictate how they work. Team members put effort into
  shared tools instead; one speaker maintains Salsa CI (the test pipeline on Debian's GitLab).
- [16:14] Unstable is where the big transitions happen, and it is not meant for people who need
  security. No team owns security fixes in unstable; it is left to each maintainer. The speakers
  suggest a dedicated team and policy might be worth having.
- [21:04] Advice to maintainers: when the upstream project has LTS branches, upload only those to
  unstable and put anything else in experimental (MariaDB given as a rough example). In the Q&A this
  was softened: what matters is that the LTS version is the one frozen into the stable release.
- [22:18] Working habits the LTS team asks for: keep packaging on Salsa, use the DEP-14 branch layout
  (a standard naming for git branches per release), tag releases, and document anything unusual in
  the package's README.source.
- [26:05] Maintainers can also ask upstream to time releases to Debian's cycle, for example a couple
  of months before the freeze, and can review the team's backported patches. In return the LTS team
  offers help with tests, repository layout, testing backports and the paperwork of an update.
- [23:01] Tests are the safety net: well-kept autopkgtest suites (tests that run against the
  installed package) written now pay off in stable updates and again in the LTS years. LTS has no
  point releases (the bundled stable updates), so every fix goes out as a security update.
- [24:53] Maintainers can say whether they want to be involved in LTS updates; the team records
  this in files in the security tracker's repository. The best way to tell them is the debian-lts
  mailing list.
- [28:50] Project-level ideas: align Debian and Ubuntu LTS release dates so upstreams time their
  long-lived branches for both and security teams share work (Samba given as the bad example today);
  offer newer major versions in an extra repository for users stuck on an old release (MariaDB 10.3
  on Debian 10 "buster" had lost upstream support); publish criteria for upstreams whose point
  releases Debian takes whole (Firefox, MariaDB, PostgreSQL).
- [32:18] Q&A on quality checks: there is no uniform QA rule; it depends on the experienced
  contributor, peer review on the list, autopkgtest and Salsa CI. An audience member reports that
  security updates restarting services (systemd-networkd, Apache, Docker) cause trouble in
  production.
- [35:17] A release team member refines the advice: the LTS branch matters at freeze time, not all
  cycle long, and describes a proposal for a list of trusted upstreams whose LTS point releases
  could be let in late in the freeze with less process.
- [40:11] Pushback: a maintainer objects to aligning release dates with Ubuntu, says the paid LTS
  effort should not set the volunteers' timetable (he recalls pressure around the bullseye freeze),
  and notes that some maintainers did not sign up to review patches for five years. The speakers
  answer that nothing is forced and that their main ask is tests and CI.
- [48:48] The same person, who maintains a derived distribution, asks that a flaw never be reported
  fixed in LTS while marked "no-dsa" (no separate security advisory planned) in stable, because it
  confuses customers. The speakers say contributors are now told to prepare the stable fix alongside
  the LTS one and land both together, and admit this does not always happen yet.
- [50:37] What "no-dsa" means, from the floor: not "won't fix" but "does not merit its own security
  update"; it may still be fixed in a point release. As LTS has no point releases, it should be low
  priority there.
- [52:32] LTS has no separate repository: a system set up on a stable release with the regular
  security repository receives the LTS fixes for the whole five years, free of charge. Sponsors fund
  the work but do not dictate its priorities.
- [54:40] Regression risk: an audience member notes that the older the code a fix is backported to,
  the likelier it breaks something. The speakers say "no-dsa" often reflects lack of resources, and
  that they do not push a fix the maintainer and security team judged too risky.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Write a one-page support promise per OneMind release: how long it gets security updates and where they come from (Debian security archive, later Debian LTS) | Adapt | Release process, update docs | The talk shows users choose a system by its support window. We already build from pinned snapshots of debian and debian-security, so the source is in place; the promise is not written down. (our note) |
| For software we package ourselves, track the upstream long-support branch where one exists, not the newest | Take | Our own .deb packages and kits (k3s, NATS, kernel variant) | The talk's main advice to maintainers (it also notes that not every upstream has such a branch). Which of our components have one is ours to check. (our note) |
| Keep a test per package that runs again on every security refresh (autopkgtest style) | Adapt | Our .deb packages, QEMU boot batteries, CI | The LTS team relies on these tests to avoid regressions. Our T1-T5 batteries cover the image; per-package tests are the gap. (our note) |
| Test that a security update which restarts network or container services does not break a running box | Take | RAUC update health checks, k3s, WireGuard mesh | An audience member reported outages from service restarts on security updates. Our A/B image update avoids in-place restarts, but kits and add-on packages may not. (our note) |
| When reading the CVE scan gate, treat Debian's "no-dsa" as "low priority, may be fixed in a point release", not "ignored" | Take | Trivy CVE gate, SBOM | The talk explains exactly what the marker means; it helps us set sensible gate exceptions. |
| Document any unusual packaging step in each package's README.source and use the DEP-14 branch layout | Adapt | Our packaging repos | Cheap habit that lets someone else patch our package years later. |
| Follow the idea of aligned Debian/Ubuntu release dates and a late-freeze list for trusted upstream LTS releases | Watch | Base OS planning | Both were only proposals in the talk and met resistance. |
| Paid extended support beyond five years | Not for us | — | The talk mentions users who want Red Hat-style ten-year support but gives no detail; not needed at alpha. (our note) |

## Debian packages, tools and commands named

- Debian LTS — the five-year security support effort — a Debian team; fixes ship in the normal security archive.
- DLA / DSA — LTS advisory and regular security advisory — Debian notices, not packages.
- Debian security tracker — public database of flaws per package — Debian service.
- Salsa and Salsa CI — Debian's GitLab and its ready-made test pipeline — Debian service.
- autopkgtest — tests run against an installed package — in Debian (the talk treats it as standard).
- DEP-14 — recommended git branch layout for packaging — a Debian proposal, not a package.
- README.source — the file in a package that documents unusual packaging steps — Debian convention.
- MariaDB, PostgreSQL, Firefox (ESR), Samba, Tomcat, Node, Go, PHP, systemd-networkd, Apache, Docker — named as examples of packages that are easy or hard to support long term — all discussed as Debian packages.
- AlternC — old hosting control panel used by small non-profit hosts — mentioned by an audience member; Debian status not stated.
- debian-lts mailing list — where to reach the team — Debian list.

## Open questions and things to verify

- The talk is from 2023. Sponsor counts, contributor counts and advisory totals have moved since. Check the current end dates for Debian 13 security support and LTS before we promise anything. (our note)
- Whether there is paid support beyond five years for Debian 13, and at what cost, is not covered in the talk.
- The proposal to align Debian and Ubuntu release dates, and the release team's "trusted upstream" list, were ideas only; verify whether either happened.
- The "no-dsa in stable but fixed in LTS" mismatch: the speakers said they were improving. Worth a spot check against our CVE scan results.
- UNCERTAIN: two security team members are named as helpers; the captions are unclear, probably Salvatore Bonaccorso ("carnil") and Moritz Mühlenhoff.
- UNCERTAIN: a remark about CERN and long-lived accelerator hardware includes a phrase the captions garbled; the point was only that some users run hardware for more than ten years.
- UNCERTAIN: one sentence about MariaDB 10.3 on buster is garbled; the meaning (upstream support ended while LTS users still need it) is clear from context.

## One line from the talk

"LTS is not a separate and distinct product lifecycle."
