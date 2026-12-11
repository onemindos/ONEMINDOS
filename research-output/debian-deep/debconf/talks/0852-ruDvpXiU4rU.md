<!-- SPDX-License-Identifier: Apache-2.0 -->
# One Git to Package them All, and on the Salsa, Find Them

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ruDvpXiU4rU |
| Event and speaker | DebConf19 (from the archive link in the transcript header). A discussion session ("BoF") run by a moderator (called "Sam" by Ian, UNCERTAIN), who refers to the DPL campaign and asks for follow-up at the Debian leader address; "Ian" presents a survey of Git layouts and says he wrote git-debrebase. Audience members named include Holger, "Noodles", Tollef, David, and Sean (heard as "Sean Witten", spelling UNCERTAIN, who sent points over IRC). Other surnames are not stated |
| Length | 38 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a requirements-gathering discussion about how Debian keeps packaging in Git; nothing decided, but a few ideas fit how we version and release our own .debs |

## The answer first

This is not a lecture. It is a room collecting wishes for how Debian should store package source in Git on Salsa (Debian's GitLab). The organisers ban judging: they just write requirements down. Ian shows that Debian teams use about a dozen different Git layouts, and that what matters for teamwork is the shape of the branch you exchange, not the commands each person types.

For OneMind, our .debs are our own code ("native" packages in Debian terms), so most of this pain does not apply. The useful ideas: keep one layout for all our packages, generate the package changelog from Git history, make "push a signed tag" the single act that releases, and keep the review discussion behind every change findable from the commit.

## What the talk says

- [00:10] The moderator (UNCERTAIN: "Sam") called the session after the Debian leader election campaign raised two issues: moving packaging onto Salsa so any developer can fix a package, and the confusion about Git workflows once you find a repository.
- [01:04] Goal: gather requirements and the reasons behind them, without ranking or judging. Conflicting wishes are expected and simply recorded.
- [02:51] Ian says people in Debian do very different things with Git and often talk past each other. He separates "workflow" (the commands you type) from "branch format" (what someone sees when they clone the repository). Two people with different workflows can still collaborate if they share a branch format.
- [05:41] The most common format is "patches unapplied": the debian/ folder plus original upstream files, with every Debian change kept as a separate patch file in debian/patches. People edit these with gbp pq or quilt (tools that manage a stack of patches), among many others.
- [08:10] Other formats: just merging from upstream with changes made directly, often shipped as a single combined patch; git-debrebase (Ian's tool) which keeps a clean patch series inside Git history; git-dpm; formats that never fast-forward; a new branch per upstream release; and branches containing only the debian/ folder, built with git-buildpackage.
- [11:26] Ian thinks most formats solve a real problem for some package or person, and trade-offs differ by package. His table is read into the record as requirements.
- [14:05] Requirements from the room: for Debian-only (native) packages, plain Git should be enough; there must be a clear way to mark "this commit is the release"; Debian derivatives should be able to keep their own changes on top easily; users who know Git should be able to modify and rebuild Debian software with near-standard Git tools.
- [16:26] Someone wants both cherry-picking fixes from upstream and taking merge requests on Salsa. Ian notes that most current formats fail one of these.
- [18:00] Packages in the shared Debian group on Salsa can be changed by any Debian developer; packages in team groups are harder to reach.
- [18:41] The Ruby team (about a thousand packages) values that the Git tree matches the unpacked source package and that all its packages use one layout. Consistency across a team is recorded as a requirement.
- [21:02] Domain experts should be able to contribute and even upload without a "PhD in Debianology" or learning quilt.
- [22:53] One person generates the Debian changelog from Git commit messages and wants to keep that, because hand-written changelog entries cause merge and rebase conflicts.
- [25:22] Discoverability: given any source package name, there should be one obvious place to find its Git repository, both for the archive version and for the maintainer's latest unreleased work.
- [27:06] More wishes: contribute by pushing a feature branch and letting CI test it without knowing the maintainer's workflow; tell programmatically which branch format a repository uses; edit from a web page; let translators work without touching patches.
- [29:41] Sean's points (read out and sent from IRC): review discussions must be archived permanently, like bug reports, and findable starting from a commit, even if Debian later leaves GitLab.
- [30:53] Tollef wants history to tell a clear story and still allow extracting a clean patch set for upstream, including rewriting history when it helps. Others say source packages should eventually go away. The last stated goal: upload a package to Debian by pushing a Git tag.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Treat our .debs as native packages built straight from the main repository, one layout for all | Take | Our own .deb packages | The room agrees native packages should need only plain Git; consistency across a team helps (our note: we already build ours from one repo with a script) |
| Generate each .deb changelog from Git history (for example with gbp dch) instead of hand-writing it | Adapt | Package build, release notes | Avoids merge conflicts; we already collect changes per train (our note) |
| Make "push a signed Git tag" the one act that starts a signed release | Adapt | Release pipeline, TUF/RAUC signing | Matches the "release by tag" goal; one auditable trigger (our note) |
| Keep PR discussion linked from commits (merge commits with PR numbers) | Take | Repo practice | Sean's point: the reason behind a change must stay findable; our merge-commit rule already helps |
| If we ever patch a Debian package, use git-buildpackage with patches unapplied (gbp pq) | Watch | Any forked Debian package | The most common Debian layout; keeps our changes separate from upstream (our note) |
| Adopt Salsa workflows or dgit | Not for us | n/a | We do not upload to the Debian archive (our note) |

## Debian packages, tools and commands named

- Salsa — Debian's GitLab server
- git-buildpackage (gbp), gbp pq — builds packages from Git and manages a patch queue; Debian tools
- quilt — patch stack manager used for debian/patches
- dgit — tool giving a Git view of archive packages (mentioned as the "downstream view")
- git-debrebase — Ian's tool keeping a patch series in Git history
- git-dpm — another patch-in-Git tool
- source format "3.0 (quilt)" with single-debian-patch — one combined patch option (heard as "3.0 with single patch", UNCERTAIN)
- debian/changelog — the package changelog; wish to generate it from Git log
- BTS — Debian bug tracking system, the model for archived discussion
- gitk — Git history viewer (heard as "git-k", UNCERTAIN)
- FreeBSD ports, Gentoo — examples of one-place source trees

## Open questions and things to verify

- Nothing was decided in the room; follow-up was by mailing list. What came of it later (for example tag-to-upload in Debian) is not in this talk (our note: check current Debian status if we care).
- The moderator heard as "Polio" and the note taker heard as "HiveVoltage" cannot be identified (UNCERTAIN).
- Sam and Ian's surnames are not stated; Sam appears to be the Debian leader at the time, from context only (UNCERTAIN).
- For us: do our scripted .debs carry a usable changelog and version scheme that apt and our SBOM can read? Worth a check (our note).

## One line from the talk

"For native packages, you should just be able to use git."
