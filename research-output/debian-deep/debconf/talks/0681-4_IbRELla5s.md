<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Debian Janitor

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=4_IbRELla5s |
| Event and speaker | DebConf20 (from the archive link); Jelmer (transcript spells the surname "Vernoy"; the usual spelling Vernooij is from outside knowledge, UNCERTAIN) |
| Length | 19 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — two cheap habits: run Lintian on our own .debs, and the rules for a trustworthy fix-it bot fit our human-approval culture |

## The answer first
The Debian Janitor is a bot that finds packaging problems Lintian reports, fixes the safe ones with lintian-brush, proves the package still builds and passes its tests, and opens a merge request a human approves. For OneMind, the direct win is to run Lintian (and lintian-brush where it helps) on every .deb we build. The bigger lesson is the bot's rules: only act when certain, test before and after, one request at a time, and back off when ignored. Those same rules suit our own automation and AI agents.

## What the talk says
- [00:20] The work spans about two years across three projects: the Janitor, lintian-brush, and silver-platter (UNCERTAIN, heard as "Silverbladder").

- [00:35] Lintian is Debian's package checker. It reports problems as "tags", and for many tags its documentation even gives the command to fix them.

- [01:15] lintian-brush runs those fixes for you: about 125 fixer scripts plus a framework that handles the Git repository and the debian/changelog entry. It exits in a second or two when there is nothing to do.

- [02:41] A fixer runs on a clean copy of the package. Its changes are kept only if it exits with success and reports what it changed; otherwise they are thrown away. Fixers can be any language, mostly Python or shell. The example replaces the old "Priority: extra" with "optional", using the debmutate library, which refuses to edit if it cannot keep the file's formatting.

- [04:08] Debian has about 30,000 source packages; over 20,000 live on Salsa, Debian's GitLab. The Vcs-Git field says where each package's repository is, and GitLab's API can open merge requests.

- [05:40] The Janitor clones each Salsa package, runs lintian-brush, and opens a merge request if anything changed. It records which fixers fail where, which also finds bugs in lintian-brush.

- [06:20] A wrong change wastes more time than it saves and makes maintainers ignore the bot. So it only fixes problems with one obvious answer, only uses fixes marked with the highest certainty, and backs off when unsure.

- [08:03] Safety checks: unit tests for every fixer (plus a new test for each bug found); the package is built with and without the change; autopkgtest (Debian's installed-package tests) runs on both; any failure discards the change. Then a human reviews the source diff.

- [09:22] Respect for maintainers: one merge request per package, updated rather than duplicated; at first one request per maintainer, then two, then four after merges, up to about 20; none more if ignored or closed. The bot says it is a bot, and the speaker answers comments himself.

- [09:00] The human QA step on source diffs was useful early on, but found no issues in the last couple of thousand merge requests.

- [10:32] Each request shows the binary debdiff (what changes in the built packages) and a diffoscope link (a deep file-by-file comparison), which is noisy for non-reproducible packages.

- [10:56] Upkeep is low: true rejection rate about 1 percent, one or two comments a week, but hundreds of QA reviews a week. A bad fixer is disabled and its earlier changes are traced.

- [12:05] Results since the end of 2019: about 5,000 merge requests opened, about 4,000 merged.

- [13:40] Problems: about 80 percent of merged changes never reach the archive because nobody uploads them; efforts like tag2upload had stalled (UNCERTAIN, heard as "text upload"). Over 600 packages still point to the old Alioth host, dgit has no merge requests, and big Salsa teams mean nobody gets notified.

- [15:59] Plans: multi-arch fixes, and importing new upstream releases with uscan into the upstream and pristine-tar branches.

- [16:35] It depends on existing Debian infrastructure: Vcs-Git headers, vcswatch, Salsa, archive-wide Lintian runs, UDD (the Ultimate Debian Database), autopkgtest and jenkins.debian.net.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run lintian on every .deb we build, as a CI gate | Take | Our .deb packages, CI | Debian's own checker; we do not run it today as far as the repo shows (our note) |
| Try lintian-brush on our packaging to auto-fix simple Lintian tags | Adapt | Our .deb packages | Saves minutes per issue; review its diffs like any PR (our note) |
| Copy the Janitor's bot rules for our own automation: highest-certainty changes only, build and test before and after, one open PR per area, back off when ignored | Adapt | CI bots (Renovate already used), AI agent PRs, capability gateway | Matches our "AI never acts without human approval" rule; wrong bot changes destroy trust |
| Show a debdiff and a diffoscope report for every image or package change in update PRs | Adapt | Reproducible image build, RAUC bundles | Lets a human see what really changes; also pushes us toward full reproducibility (our note) |
| Use uscan watch files to spot new upstream releases of anything we package ourselves | Watch | Own apt repo (llama.cpp, whisper.cpp rebuilds) | The Janitor's planned upstream-import idea; cheap way to know when to rebuild (our note) |
| Ship the change, not just merge it: track merged-but-unreleased fixes | Take | Release trains | The talk's 80 percent "merged but never uploaded" warning applies to our release trains too (our note) |

## Debian packages, tools and commands named
- lintian — Debian package checker — in Debian
- lintian-brush — auto-fixes Lintian issues — runs Lintian's fixes automatically; the talk describes it as the engine the Janitor uses
- debian janitor — bot that opens fix merge requests on Salsa — Debian service
- silver-platter — tool for making changes across many repositories — UNCERTAIN name
- debmutate — Python library to edit Debian control files safely — named
- gbp dch (git-buildpackage) — writes changelog entries from Git — named
- autopkgtest — tests of installed packages — in Debian
- debdiff — compares two package versions — named
- diffoscope — deep file comparison — named
- uscan — finds new upstream releases from a watch file — named
- pristine-tar — rebuilds exact upstream tarballs from Git — named
- dgit — Git view of the Debian archive — named
- tag2upload — upload from a signed Git tag — UNCERTAIN, said to be stalled at the time
- vcswatch, udd, salsa, jenkins.debian.net — Debian infrastructure services — named

## Open questions and things to verify
- The talk is from 2020. Numbers (125 fixers, 5,000 merge requests) will have changed, and whether the Janitor and lintian-brush still run, and in what form, is not covered here; check before relying on them.

- tag2upload's status has likely moved on since 2020; verify (our note).

- The Policy version that deprecated "Priority: extra" was heard as "401" (likely 4.0.1), UNCERTAIN.

- How fix "certainty" levels are defined was not explained.

- (our note) Whether lintian-brush works on packages built without a full debian/ directory, as our CLI package is assembled by a script.

## One line from the talk
"it will just back off" (said of what the bot does when it is unsure)
