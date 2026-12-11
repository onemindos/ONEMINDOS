<!-- SPDX-License-Identifier: Apache-2.0 -->
# git-buildpackage skillshare

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=4BTP6wkunHQ |
| Event and speaker | DebConf15 (from the video archive link); a group session run by a facilitator who, at 08:19, calls it a "teach DKG session" (so the facilitator is probably DKG, UNCERTAIN); other speakers are not named |
| Length | 44 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a rambling group session; gbp is the standard way to keep a Debian package in git, useful only the day we patch or rebuild one (lowered from 3: no patched Debian package is known today) |

## The answer first
This is a group discussion, not a lecture, about git-buildpackage ("gbp"): the Debian tool that keeps a package's upstream code, Debian changes and patches in one git repository and builds from it.
For OneMind it matters when we carry a patched Debian package or turn our own tools into proper Debian source packages. Our CLI .deb is built by a script in CI, not from a Debian source package (our note, verify).
The single most useful thing: if we ever patch a Debian package, keep it in a gbp repository (upstream branch, debian branch, patch queue, debian/gbp.conf) instead of loose patch files.

## What the talk says
- [00:00] The facilitator says the goal is to share workflows, not to teach one right way. Many in the room package already; some plan to start.
- [02:28] What people value: gbp ties git tags to clean builds in sbuild or cowbuilder (tools that build a package in a fresh, isolated system). It refuses to build with uncommitted changes unless told to.
- [04:08] It can make the upstream tarball from a git snapshot and put the git commit into the version. It handles pristine-tar (stores a small delta so the exact upstream tarball can be rebuilt from git) and runs uscan (checks the debian/watch file for new upstream releases).
- [06:04] Commands follow git's style: "gbp import-orig" brings in a new upstream tarball (with an option to fetch it via uscan first), and "gbp buildpackage" builds.
- [07:04] "gbp import-dsc" imports an existing Debian source package. With a snapshot option it can pull a package's whole history from snapshot.debian.org into a new repository. Handy when taking over an old package.
- [08:44] Problems raised: the PHP team sees upstream imports go wrong with version conflicts. A newer "merge mode replace" option ignores history and dumps the whole upstream tree into the Debian branch, keeping only debian/, so no merge is needed.
- [10:09] One person was caught out by building from the last commit instead of the working copy; an "export = WC" setting fixed it. That led to a long debate: always commit before building (and amend later), or test first.
- [13:17] A typical new-package workflow: new git repo, "gbp import-orig" (makes an upstream branch and an upstream/<version> tag), create debian/ with a helper (dh-make-ruby for Ruby), commit, build. Then fix the copyright file and so on.
- [15:11] New upstream versions are imported to the upstream branch and merged into the Debian branch, which gives a "ladder" history. The facilitator recommends a visual history viewer such as gitk.
- [17:01] The "--upstream-vcs-tag" option links each imported tarball to the real upstream git history, so one repo holds upstream commits, tarballs and Debian work.
- [18:49] debian/gbp.conf stores a project's usual options. A sample ships in /etc/git-buildpackage. Per-machine settings can live in .git/gbp.conf instead.
- [24:40] Discussion of honest "messy" history versus clean history. Untested commits make git bisect (finding which change broke something) hard; write history for the next person.
- [26:41] Merge conflicts in debian/changelog between a main and a backport branch: dpkg-mergechangelogs, set up through .gitattributes, merges changelogs automatically. One person (apparently from the gbp team) welcomes bug reports if a repo to reproduce is attached.
- [30:02] Three layouts: only debian/ in git, upstream tarballs plus debian/, or full upstream history plus debian/. gbp works with debian/ alone too. When you are upstream yourself, a separate debian branch works.
- [33:39] A Bazaar user wants a "split" feature (make the orig tarball from a combined repo) before switching; part of this exchange is lost in the recording.
- [35:45] Removing non-free files (DFSG): use uscan's Files-Excluded so the upstream branch is clean, or keep a "cleaned upstream" branch. Merging full upstream history can still bring non-free files into the repo. The room concludes that hosting such a repo is fine; the only real problem is code that may not be redistributed at all.
- [40:05] "gbp pq" (patch queue) turns the debian/patches folder into a git branch. You edit it like normal code, then export back. "Rebase" updates all patches for a new upstream version. Main subcommands: import, export, rebase.
- [42:33] Further talk goes to the gbp mailing list, the bug tracker and a follow-up session on enhancements.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Any Debian package we patch lives in its own gbp repo with a patch queue ("gbp pq") and debian/gbp.conf | Take | Our patched Debian packages, image build | Patches stay reviewable and rebase cleanly on Debian updates (our note) |
| Build our packages in a clean chroot (sbuild) rather than on a dev machine | Adapt | Our .deb packages, CI | Speakers in the room name sbuild/cowbuilder integration as a main value; fits our reproducible-build goal (our note) |
| Keep a proper Debian source package (debian/ folder) for the Go daemon and CLI, not only a script-made .deb | Watch | Go daemon and CLI packaging | Our CLI .deb is written directly by a Python script today; a source package would let Debian tools (lintian, autopkgtest) check it (our note) |
| Use "gbp import-dsc" with snapshot.debian.org history when we take over or fork a Debian package | Take | Package maintenance | Gets the full past history in one step |
| Use uscan Files-Excluded to strip non-DFSG files at import | Take | Licence tracking (DFSG, AGPL flagged) | Keeps the clean upstream branch free of files we cannot ship |
| Use dpkg-mergechangelogs via .gitattributes for any branch carrying debian/changelog | Adapt | Our packaging repos | Removes a common merge pain the talk describes |

## Debian packages, tools and commands named
- git-buildpackage (gbp) — keep and build Debian packages from git — in Debian.
- gbp import-orig, gbp import-dsc, gbp buildpackage, gbp pq — its main subcommands.
- sbuild — clean-chroot package builder — in Debian.
- cowbuilder / pbuilder — clean-chroot package builder — in Debian.
- pristine-tar — rebuild exact tarballs from git — in Debian.
- uscan (devscripts) — watch for new upstream releases — in Debian.
- debian/watch, debian/gbp.conf, debian/patches — package files.
- quilt / "3.0 (quilt)" source format — patch series format — in Debian.
- dh-make-ruby (spoken "dhmakeRuby") — makes a debian/ folder for Ruby gems — in Debian.
- gitk — graphical git history viewer — in Debian.
- dpkg-mergechangelogs (dpkg-dev) — merges debian/changelog in git — in Debian.
- bzr-builddeb ("bazaar build package", split mode) — Bazaar packaging tool — mentioned.
- snapshot.debian.org — archive of every past package version — Debian service.
- Alioth (spoken "ARIA"/"Alias") — Debian's code hosting at the time — Debian service.

## Open questions and things to verify
- The facilitator is only called "DKG" in the room; full name not stated. Other speakers, including someone from the gbp team, are unnamed.
- Option names as heard: "merge mode replace", "export = WC", "--upstream-vcs-tag" and the import-dsc snapshot option; check exact spelling in current gbp docs (UNCERTAIN).
- About 34:35 to 35:20 and 38:10 to 39:45 the recording is mostly lost; the tool name spelled out letter by letter there is UNCERTAIN.
- 2015 session: Alioth has since been replaced by salsa.debian.org, and gbp has gained features since (our note).
- Do we patch any Debian package in our image today? If yes, where do the patches live? Worth checking (our note).

## One line from the talk
"Git as cognitive prosthesis."
