<!-- SPDX-License-Identifier: Apache-2.0 -->
# Onwards to Stretch (and other items from the Release Team)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=rbmZivm2F1g |
| Event and speaker | DebConf15 (from the archive link in the transcript header); the speaker gives a first name that sounds like Nils or Niels (UNCERTAIN), speaking for the Debian release team |
| Length | 39 minutes |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — explains how Debian testing becomes stable and how long a freeze takes; useful for planning our own release rhythm, but the dates and rules are about Debian 9 |

## The answer first
This is the Debian release team looking back at Debian 8 ("Jessie") and forward to Debian 9 ("Stretch"). It is not about updating a box. For OneMind it explains why Debian freezes, and why packages vanish from testing, which matters when we pin a snapshot. The Stretch dates are old and do not apply to us.

## What the talk says
- [00:40] Looking back: automatic removal of broken packages worked well, and the freeze was much shorter than for the release before. Problems: too many "may I upload this?" pre-approvals, and uploads that mix in unrelated changes.
- [03:23] Even "harmless" changes sometimes break things, so the team reviews everything. Maintainers are asked to cherry-pick only the needed fix and send a filtered diff for noisy generated files and translations.
- [07:24] If 2 percent of packages are not ready at freeze, that is at least 500 unblock requests, which burns out the team and lengthens the freeze. Maintainers should fix packages before the freeze, even ones they do not maintain.
- [10:05] Planned timeline for Stretch: a transition freeze in early September 2016, a freeze on new packages on 5 November, and the full freeze on 5 December. After the new-package freeze, a package removed from testing does not return on its own.
- [12:39] Proposal: remove from testing any package that has been out of sync with unstable for three months, with exceptions for key packages and for transition periods. One stated worry (13:48) is that a security issue in the testing version has no clean update path. Reason: testing exists to become stable, unstable exists to become testing.
- [16:06] Autopkgtest results (package self-tests) are close to blocking migration from unstable to testing. An old idea of a shorter wait for packages with tests is not ready. Release media may be built a week ahead, and release candidates may appear during the freeze.
- [18:35] A very large GCC transition was under way; helping with uploads was requested. In the Q&A at [32:14] the speaker estimated it was about halfway and hoped to finish within two to three months.
- [25:03] Reproducible builds: the plan was to fetch the build environment from snapshot.debian.org, but some argued the build environment should be the release itself, which might mean rebuilding nearly everything after the freeze. Not settled; maybe not for Stretch.
- [26:40] A questioner noted that Britney does not ensure build dependencies are present in testing; the speaker agreed it matters and said the new-package freeze is the point to work on making testing self-contained.
- [28:50] The team has an unfinished idea of using an extra suite (PPA-like) for transition work so breakage stays out of unstable. At [29:48] the speaker said new upstream releases are usually accepted during the freeze only for browsers and the Linux kernel; the full list was not ready.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Re-pin our snapshot date after a Debian point release or freeze milestone, not in the middle of a transition | Adapt | Image build from snapshot.debian.org | Mid-transition snapshots can have half-moved libraries. (our note) |
| Treat autopkgtest as a gate for our own .deb packages | Adapt | Our own .deb packages, CI | Debian itself is moving to block on failing tests; we can do the same cheaply. |
| Follow the reproducible-build question: snapshot versus final release as build environment | Watch | Reproducible image build, SBOM | Our design chose snapshots; the talk shows the open argument against it. |
| Debian freeze and unblock process | Not for us | none | We consume Debian 13 and do not upload to Debian. |

## Debian packages, tools and commands named
- Britney (testing migration tool)
- autopkgtest and ci.debian.net
- snapshot.debian.org
- filterdiff (from patchutils)
- dpkg, systemd, apt (named as packages with many freeze uploads)
- lintian (auto-reject checks)
- Debian Developer's Reference section on point releases (heard as "551"; UNCERTAIN)

## One line from the talk
"the project will file at least 500 unblocked requests"
