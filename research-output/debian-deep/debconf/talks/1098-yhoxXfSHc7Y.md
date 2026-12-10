<!-- SPDX-License-Identifier: Apache-2.0 -->
# Techniques for using git for Debian packaging

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=yhoxXfSHc7Y |
| Event and speaker | DebConf17 (from the archive link in the transcript header). A discussion session ("BoF") with two hosts, addressed as Sean and David; surnames are not stated in the talk |
| Length | 42 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background for the few Debian packages we patch; most of it is about uploading to Debian, which we do not do |

## The answer first

This is an open discussion about keeping Debian packages in git, centred on one tool: **dgit**.
dgit lets you treat the Debian archive as if it were a git repository, so you can fetch, compare and share any Debian package with plain git commands.
For OneMind the one useful idea is this: when we must carry our own patch on a Debian package, start from `dgit clone`, keep the patch as git commits, and review changes with `git diff` against what Debian ships.
Everything about uploading to Debian's servers is not for us.

## What the talk says

- [00:00] This is a yearly discussion session on packaging in git. The hosts want questions, not a lecture, and focus on dgit, which they say is widely misunderstood.
- [01:30] There are two kinds of git workflow: one for the maintainer of a package, and one for everybody else who just wants to change it. The demo is of the second kind.
- [02:00] The demo: a contributor asks a Debian developer to upload a fix on someone else's package (an "NMU", a non-maintainer upload). The contributor's repository is not trusted, so the developer must compare it with what is really in Debian.
- [03:00] Without git this takes many steps: build a source package (the bundle of source code and packaging files), download the official one, then compare the two with debdiff, which only gives one flat comparison.
- [03:50] With dgit it is two steps: `dgit fetch sid` turns the current archive version into a git commit, then `git diff` compares it with the contributor's work. The package name is read from the changelog file. The commit dgit makes from an archive version is always the same, so the result can be repeated.
- [05:30] Because it is git, the comparison can be narrowed to one file. Doing that on the changelog shows the fake contributor trying to take over the package, so the upload is refused.
- [06:30] One slide sorts the maintainer workflows into three groups: git or dgit plus a helper tool (git-buildpackage, git-dpm, and a third heard as "git package", most likely gitpkg — UNCERTAIN); layouts dgit cannot handle, which the host says are on the way out except in the Haskell team (several packages in one repository, git submodules, repositories that hold only the `debian/` folder without the upstream source); and new "pure" workflows needing only git and dgit — a merge-based one that works today and a rebase-based one not yet finished.
- [09:40] dgit is not a workflow tool like the helpers. It has one rule: if you pack your git tree into a source package and unpack it again, you must get the same thing (and it must build). That is why a `debian/`-only repository cannot work.
- [12:30] An attendee saw extra history after the first dgit upload. Answer: dgit joins your history to the archive's history with an empty merge. It happens the first time, and again whenever someone uploads without dgit.
- [16:10] For a package with a large, long-lived set of changes ("patches" kept with the quilt tool), the choices were: keep patches applied and use git-buildpackage, or wait for the rebase workflow. `gbp pq` helps refresh patches one by one.
- [22:30] Benefits for a maintainer: extra safety checks before upload (for example a mismatch between the changes file and the changelog), and the full git history is shared with users, so patches they send are based on it.
- [28:00] History on the dgit server only moves forward and cannot be overwritten. dgit refuses to push if you may have missed someone else's upload; the "overwrite" option is how you tell it you have included everything.
- [24:00] `dgit clone` always gives the same kind of result for every package. Looking up the maintainer's own repository (debcheckout) gives a different layout per team, and may be out of date or missing.
- [26:20] For a user: clone a package, commit a fix, push it anywhere and share it. Debian promises users can change and rebuild any package, but until now only through `apt-get source`, which is hard to share. At the time, a clone of a package never uploaded with dgit gave only the latest version, not older history.
- [32:00] A company carrying local patches: dgit gives a git starting point whatever the Debian maintainer does. dgit is only needed where source packages are involved; the rest is plain git. [34:00] It can be configured to pull from Debian and push to your own archive if that archive offers a matching server. Merging a derivative's history with Debian's was said to be unsolved for Ubuntu.
- [36:50] The planned rebase workflow: each patch is one git commit; for a new upstream version you rebase the patches and merge the result on top of the old set. In the source package the patches may simply be squashed into one.
- [38:30] Open ends: no plan for very large packages such as game data; [39:30] an idea to link bug reports to the exact git commit that fixed them, perhaps with git notes; and [41:30] `dgit clone` as a quick way to leave an old Subversion repository (losing its history).

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| When we must patch a Debian package, start with `dgit clone <package> trixie` and keep each change as a git commit | Adapt | Our own .deb packages; any forked Debian package | Same starting point for every package, no quilt knowledge needed. (our note) Check that dgit works against our pinned snapshot date, or note the exact Debian version cloned. |
| Review any outside packaging change with `git diff` against the archive version before building | Take | Package review; the Opus/Codex review step | It is the same trust question as in the demo: does the change hide anything beyond what it claims? |
| Keep the rule "git tree equals source package" for our own packages | Take | os/ package sources | Makes builds repeatable and lets standard Debian tools work on our packages. (our note) |
| Avoid `debian/`-only repositories, submodules and many-packages-in-one layouts for forked packages | Take | Repo layout for forked packages | The talk names these as the layouts the tooling cannot handle. Our own small packages living inside the monorepo are a separate case. (our note) |
| The rebase workflow for long-lived patch sets | Watch | A forked kernel or other package with a standing patch set | Unfinished at the time of the talk. (our note) It later shipped as git-debrebase; verify it is in Debian 13 before relying on it. |
| Running our own dgit server and `dgit push` | Not for us | — | We ship images from pinned packages, not uploads to an archive. Too much machinery for a handful of patched packages. |

## Debian packages, tools and commands named

- dgit — treats the Debian archive as a git remote (`dgit fetch`, `dgit clone`, `dgit push`) — a Debian tool; the talk assumes it is in Debian
- git-buildpackage (`gbp`, `gbp pq`) — helper for building packages from git and managing patches — used in Debian
- git-dpm — another git packaging helper, keeps patches applied — used in Debian
- gitpkg — a git packaging helper named on the slide (UNCERTAIN, heard as "git package")
- git-debcherry — extracts a quilt patch series from a patches-applied repository; said to be shipped inside gitpkg (UNCERTAIN, heard as "get deb cherry" in "get package")
- debdiff — compares two source packages — Debian tool (devscripts)
- dpkg-buildpackage, dpkg-source — build a package / pack and unpack source packages — Debian core tools
- apt-get source — download a package's source — Debian core tool
- debcheckout — fetch the maintainer's own repository — Debian tool
- quilt and the "3.0 (quilt)" source format — the patch-stack tool and the usual source package layout
- filterdiff — narrows a diff to chosen files — named by an attendee
- git notes — git's way to attach notes to commits — described as only partly finished
- script — records a terminal session to a file — used to log the demo

## Open questions and things to verify

- Is the rebase workflow (git-debrebase) available and mature in Debian 13? The talk only says "coming soon". (our note)
- Does `dgit clone` now return more than the latest version for packages never uploaded with dgit? At the time it did not.
- Can dgit fetch from snapshot.debian.org at a pinned date, to match how we build? Not covered. (our note)
- The talk mentions Alioth, Debian's old hosting service. (our note) It has since been replaced by Salsa.
- UNCERTAIN: the dgit option for "patches unapplied" is not named in the talk; the one for the missed-upload check is only called "overwrite". Check the exact spelling in the dgit manual.
- UNCERTAIN: the demo package is heard as "not much" (most likely notmuch).

## One line from the talk

"DGit clone always gives you the same thing."
