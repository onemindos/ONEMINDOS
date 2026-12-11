<!-- SPDX-License-Identifier: Apache-2.0 -->
# Merge Request based Collaboration for Debian packages

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=82v4KKLEGeM |
| Event and speaker | DebConf25 (the host names the event). Speaker introduced as Otto, a long-time Debian developer and one of the main Salsa CI maintainers. Format: a BoF (open discussion). |
| Length | 46 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a Debian-internal process debate; the useful bits are small habits for our own packaging repos |

## The answer first
This is a discussion session about how Debian people should review each other's package changes. The proposal: keep every package in Git on Salsa (Debian's GitLab), accept merge requests, and run Salsa CI before uploading. For OneMind it is mostly background. The one thing worth taking: for our own .deb packages, every change goes through a reviewed merge request with an automatic build-and-test pipeline, and nobody is left unaware that a request is waiting.

## What the talk says
- [00:52] The speaker says he favours code review and thinks nobody should maintain a Debian package entirely alone. A merge request (MR) is a proposal to merge one branch into another, with review comments.
- [01:56] About 90% of Debian source packages live on salsa.debian.org, Debian's own GitLab server. Anyone can sign up, fork a package and open an MR; you do not need to be a Debian developer.
- [03:00] The Debian group on Salsa has had over 10,000 MRs, and about 800 are open. By default, maintainers get no email when someone opens an MR. He asks everyone to set the project bell icon to "watch".
- [04:39] How it works: the submitter updates the branch (he prefers rebasing and force-pushing so the MR is always mergeable as is). Salsa CI, the shared pipeline, gives an automatic review: did the build pass, did autopkgtest (Debian's installed-package test runner) pass.
- [06:34] Debian Policy never mentions Salsa. The Developers Reference describes contributing by uploading a new version, which he finds not collaborative. He suggests an open MR left for some months, with no answer, as a gentler path before acting.
- [08:31] He drafted DEP-18 (a Debian Enhancement Proposal): packages should by default be in Git on Salsa, MRs enabled, Salsa CI run at least once before upload. The aim is a clear default for newcomers, not a rule forced on everyone.
- [11:06] Audience: newcomers face two paths (Salsa MR or a patch mailed to the bug tracker, BTS) and maintainers each prefer one. That is confusing.
- [12:04] Big thread on notifications. The BTS emails whoever is in the package's Maintainer field; Salsa does not read that field. Team-maintained packages use mailing lists, so mapping is hard. At [26:45] a Salsa admin says notifying the repo owner by default is easy for new repos; changing existing ones needs code, with opt-out.
- [20:23] Other ideas: show open MR counts on tracker.debian.org (UDD and vcswatch already have the data); group-level notifications for teams; command-line tools to list MRs for people who avoid the browser.
- [22:23] Fast-forward vs merge commits: he prefers linear history but will not mandate it, since signed commits cannot be rebased.
- [25:30] Packages hosted on GitHub or Codeberg are a small minority; most packages not on Salsa use no version control at all. Salsa can mirror other repos automatically.
- [29:29] A long side debate: a speaker argues for a "patches applied" Git layout. Their worst case: someone builds from a "patches unapplied" Salsa checkout with plain make and gets a binary without Debian's security patches. Others defend the usual gbp pq / quilt layout because all tooling assumes it.
- [32:27] Another view: an MR left unanswered is still useful, because other affected users can find each other there and work together. Turning MRs off would hide that.
- [38:05] Some teams keep only the debian/ folder on Salsa, without upstream code, and find that simpler.
- [39:44] For a new upstream version with git-buildpackage, he suggests one MR for the Debian branch only; the upstream and pristine-tar branches are mechanical copies of upstream, and a newcomer pushes them to their own fork for the merger to pull.
- [41:29] A maintainer complains that changes uploaded straight to the archive (for example NMUs, non-maintainer uploads) never reach Git. dgit is pointed out as 12-year-old tooling that addresses this. Time runs out.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Every change to our own .deb packaging goes through a pull request with an automatic build plus autopkgtest run before merge (our note) | Adapt | Our own .deb packages, CI on GitHub Actions | Same idea as Salsa CI giving an automatic first review; we use GitHub, not Salsa |
| Make sure someone is notified of every incoming PR/issue on our package repos; no "black hole" requests (our note) | Take | Repo settings, CI | The talk's main pain point was MRs sitting unseen for months |
| Keep our packaging in a layout where a plain build of the checked-out tree already includes our patches, or make the build fail loudly if not (our note) | Adapt | Own .deb packages, image build | The "unapplied patches" worst case is a binary silently missing security fixes |
| If we ever patch a Debian package, look at dgit to keep Git and the archive in sync (our note) | Watch | Packaging, mirror of pinned snapshot packages | Talk cites dgit as mature tooling for exactly this gap |
| Watch DEP-18's outcome | Watch | Packaging practice | If accepted, it becomes the documented Debian default for newcomers |
| Contribute fixes upstream to Debian through Salsa MRs rather than carrying private patches (our note) | Take | Debian-native-first rule | Fits our house rule; anyone can open an MR without being a DD |

## Debian packages, tools and commands named
- Salsa (salsa.debian.org) — Debian's GitLab server — Debian infrastructure.
- Salsa CI — shared CI pipeline for Debian packages — Debian project.
- autopkgtest — runs tests against the installed package — Debian tool (heard as "auto package test").
- Debian BTS — Debian bug tracking system — Debian infrastructure.
- DEP-18 — draft proposal to make Salsa + MRs the default — status: draft, MR open to make it "candidate".
- tracker.debian.org, DDPO, UDD, vcswatch — package dashboards and data sources — Debian infrastructure.
- git-buildpackage (gbp, gbp pq) — tool to manage packaging in Git with a patch queue — talk says most people use it.
- quilt — patch-series tool used by the 3.0 (quilt) source format — Debian.
- dpkg-buildpackage — builds a package from source — Debian.
- dgit — keeps Git and the Debian archive in step — talk says it has existed about 12 years.
- git-debrebase — patch-queue tool, said to be used by a large-package team (heard as "GitRebRebase" and "Zen team"; tool name and team UNCERTAIN).
- salsa command-line tool and a generic GitLab CLI — list MRs from the terminal — names not given precisely.
- Lintian — package checker — mentioned in passing.

## Open questions and things to verify
- Whether DEP-18 was accepted after DebConf25 (the talk only says it is a draft with a "candidate" MR open).
- Whether Salsa's default notification settings changed after this session.
- The tool heard as "GitRebRebase" is most likely git-debrebase (UNCERTAIN).
- The "Apache's applied Git branch format" phrase is almost certainly a mishearing of "patches-applied Git branch format" (UNCERTAIN wording, meaning clear from context).
- The 10,000 / 800 MR numbers and the 90% Salsa share are the speaker's figures for mid-2025; they will have moved since.
- Who exactly spoke in the audience is mostly not stated; one person gives the name Antonio only for the session notes.
- (our note) The patches-applied vs unapplied debate is about Debian's own source-package layout. It matters to us only if we start patching Debian packages ourselves, which our house rule tries to avoid.
- (our note) We have not checked how OneMind's own .debs are built; the table rows on packaging layout assume we keep source packages in Git.

## One line from the talk
"I don't think it's good for a merge request to be a black hole."
