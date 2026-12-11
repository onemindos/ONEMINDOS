<!-- SPDX-License-Identifier: Apache-2.0 -->
# dgit - treat the Debian archive as a git repository

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=u0k2uKbMoYg |
| Event and speaker | DebConf15 (2015, per the archive link); speaker not stated in the talk (the speaker presents dgit as his own work) |
| Length | 49 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — handy tool if we ever patch a Debian package; not central to how we build images |

## The answer first
dgit lets anyone fetch any Debian source package, in any release, as an ordinary git branch that matches the archive exactly.
For OneMind this matters only when we need to change a Debian package (a fix, a backport, a rebuild for our image): `dgit clone` gives a clean, trustworthy starting point without learning each maintainer's habits.
The single most useful thing to do: when we must carry a patched Debian package, start from `dgit clone <package> trixie`, keep our changes as plain git commits, and build with dgit's build wrappers.

## What the talk says
- [00:24] The speaker frames Debian work by role: package maintainers versus everyone else (people doing NMUs, which are uploads by non-maintainers, sponsors, bug fixers, derivative distros, reproducible-builds and transition teams). He starts with "everyone else".
- [01:17] `dgit clone` works on any package in any suite (unstable, experimental, older releases) and gives a git tree identical to unpacking the source package with `dpkg-source -x`. The operation is the same for every package.
- [01:55] After cloning you use normal git: commit, cherry-pick, reset, clean, interactive rebase. Log and blame are weaker, for reasons explained later.
- [02:31] With upload rights you can `dgit push` to upload. Debian Developers can push any package; Debian Maintainers only the ones they are allowed. You still build binaries yourself (sbuild or similar); dgit adds wrappers for builds.
- [03:25] Without upload rights you can push your dgit branch to any git server. A sponsor can fetch, review and `dgit push` it. A derivative distro could use dgit as its upstream and drop source packages entirely.
- [04:14] How it works: a separate set of git repositories run by Debian's admin team (DSA) sits beside the archive. Each push is a signed git tag plus a normal upload; the .dsc (the source package's description file) gets an extra field holding the git commit hash.
- [05:05] On fetch, if the last upload used dgit, you get that exact commit. If not, dgit imports the source package and stitches it into existing history.
- [05:42] Upstream tarballs (orig tarballs) still matter for uploads; dgit fetches the right one unless you are packaging a new upstream version.
- [06:39] Only dgit pushes update the dgit server, so its history may lag behind non-dgit uploads.
- [07:14] Advice for NMUs: add plain linear commits on top of what dgit gave you. For "3.0 (quilt)" packages (a format that keeps Debian changes as a stack of patch files) do not touch debian/patches; dgit turns your commits into proper patches on push.
- [10:58] If the maintainer does not use dgit, you see a synthetic import commit, not their history. If the package names a maintainer git repo (Vcs-Git field), dgit adds it as a remote but does not rely on it, because such repos vary in layout, may lack upstream code, or may be down or compromised.
- [13:39] For maintainers: using dgit push publishes a history users can rely on, lets you merge contributions as fast-forwards, shows your real history on browse.dgit.debian.org, and checks that the uploaded source matches your git HEAD exactly.
- [17:10] dgit does not replace git-buildpackage or git-dpm and imposes no branch layout. Its main rule: the git tree must equal the unpacked source package.
- [18:45] For 3.0 (quilt), the dgit tree is "patches applied": every Debian change is both in the code and in debian/patches. git-buildpackage prefers "patches unapplied" trees; the speaker describes a plan with its maintainer for dgit to add synthetic commits on push. Both gbp and git-dpm drop .gitignore from the source package, which also needs a workaround.
- [23:13] Gaps: Debian Maintainers had to email a signed SSH key by hand; dgit history does not include the full past upload history (git-import-dscs can make one, but dgit does not run it).
- [25:37] Main friction: source packages often contain files absent from git, mostly autotools output. Fix by regenerating autotools at build time or committing the output. dgit's build wrappers exclude only the .git directory.
- [27:53] A practical win: since git is canonical, dgit can use `git clean` instead of a package's often buggy clean target.
- [28:29] Future plans: support for gbp and git-dpm trees, DELAYED-queue uploads stored out of sight until they land, auto-generated NMU diffs for the bug tracker, simpler source-only uploads, signed pushes, a general Debian git server with archive-equivalent access control, help for rebase workflows (fake merges with `git merge -s ours`), and auto-importing non-dgit uploads.
- [36:34] dgit works read-only for other source-package distros, for example Ubuntu, today; push needs a server run by that distro.
- [39:38] Q&A: history of all uploads as one branch is harder and help is welcome; any build tool works; dgit refuses to push if the tree changed after the build; all archive suites are supported; patches are generated via dpkg-source --commit; .gitattributes in tarballs might cause trouble.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| When we need a patched Debian package, start from `dgit clone <pkg> trixie` and keep our changes as normal git commits | Take | Our own .deb work, kits | Gives an exact, archive-matching base in one uniform way for every package |
| Do not depend on a maintainer's Vcs-Git repo as the source of truth; trust the archive (and snapshot.debian.org) | Take | Reproducible image build | The talk says such repos vary and can be down or compromised; matches our pinned-snapshot approach |
| Keep source and git identical for our own packages (no hidden generated files) | Adapt | Our own .deb packages | Same principle helps reproducibility and SBOM accuracy (our note) |
| Use `git clean` style builds in throwaway containers rather than trusting clean targets | Adapt | CI builds | Avoids buggy clean targets; our CI already builds in fresh containers (our note) |
| Watch Debian's move toward git-based uploads (tag2upload) | Watch | Packaging practice | The talk's signed-push idea later grew into this (our note; verify current state) |
| Run our own dgit push server | Not for us (our note) | — | Only needed for a full derivative archive with uploads |

## Debian packages, tools and commands named
- dgit (`dgit clone`, `dgit fetch`, `dgit push`) — the archive as a git remote — the talk presents it as a Debian tool in use
- dpkg-source (`-x`, `--commit`, `-I`) — unpacks and builds source packages — Debian tool
- sbuild, pbuilder — clean-room package builders — Debian tools
- git-buildpackage (gbp) — popular git packaging tool, patches-unapplied — Debian tool
- git-dpm — another git tool for 3.0 (quilt) packages — Debian tool
- git-import-dscs — builds git history from past uploads — named
- quilt / "3.0 (quilt)" format, "1.0" format, native packages — source formats
- dcut, DELAYED queue — remove or delay uploads — named
- debdiff — diff between package versions — named
- browse.dgit.debian.org — cgit web view of dgit repos
- ftp-master data service API — list of suites dgit uses
- Alioth — Debian's old forge, described as overloaded
- autotools — build system whose generated files cause friction

## Open questions and things to verify
- This is a 2015 talk. Several plans (gbp support, signed pushes, rebase tooling) may now be done; check current dgit docs and whether tag2upload is live in Debian (our note).
- Whether OneMind will carry any patched Debian packages at all; if not, this stays background.
- The speaker never says his name in the transcript; do not attribute it without checking the DebConf15 schedule.
- UNCERTAIN: the place of the "cardboard diagram" design session and the names of the people thanked (heard as Joey Hess, Peter Palfrader, and gbp maintainer Guido Günther; git-dpm author Bernhard Link) are from speech-to-text.

## One line from the talk
"dgit's branches are completely ordinary git branches."
