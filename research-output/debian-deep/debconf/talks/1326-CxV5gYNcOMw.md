<!-- SPDX-License-Identifier: Apache-2.0 -->
# dgit - treat the archive as a git remote

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=CxV5gYNcOMw |
| Event and speaker | Speaker not stated in the talk (the archive name points to DebConf14); the speaker says the idea began at a DebConf13 session |
| Length | 54 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible; "dgit" is often heard as "dget") |
| Worth for OneMind | 3 — useful background on working on Debian source packages in git; the 2014 limits (Debian-developer only, weak patch handling) are dated |

## The answer first
dgit lets you treat the whole Debian archive as if it were a git server: clone any package, change it, build it and (if allowed) upload it, all with plain git, whatever the maintainer's own workflow is. For OneMind it is a way to patch or fork Debian packages cleanly and keep our changes mergeable. The talk is an early status report, so check what has changed since.

## What the talk says
- [00:22] The Debian archive already works like a version control system (get source = clone, upload = push) but a poor one: no real branches, bad history. Replacing it is too big, so dgit is a gateway between the archive and git.
- [02:12] One uniform set of commands works for every package, even if the maintainer uses other git tools, quilt (a patch-stack tool) or something older. The user never touches the archive directly.
- [03:10] Live demo: edit the changelog, commit, build in a clean build environment (sbuild), then push; dgit checks the upload really builds on top of what the archive has (a "fast-forward").
- [05:25] Best uses: non-maintainer fixes (release-critical or security bugs) without learning the package's own setup, and derivatives or users who keep their own modified branch and merge new Debian versions into it.
- [09:19] How it works: the source package description file (.dsc) carries a git commit hash, and the git tree at that commit must equal the unpacked source package. The git history itself lives on a separate git server, not in the archive.
- [14:47] For packages not uploaded with dgit, it invents a repeatable synthetic commit from the archive contents, so clone always works.
- [16:11] Biggest weakness: "3.0 (quilt)" packages. dgit squashes your changes into one generated patch and shows the patch stack as one commit. Some maintainers dislike that; a two-way gateway to patch-stack tools was still undesigned.
- [11:22] The git tree must match the unpacked source package exactly: a generated file such as configure must be in both or in neither [12:23]. Each suite is its own branch, and each branch must only move forward [35:05].
- [20:10] Only Debian developers can use it yet, because it needs private archive-database access and write access to a git server. Plans: a supported read-only data service from the archive team and a new, more secure git server, with push access checked by signed git tags [26:12]. Debian Maintainers would also need LDAP accounts [25:23].
- [40:02] A fellow developer in the audience said about five or six people had used it for about 50 uploads in roughly a year. Quilt-based packages were named as the main reason for slow uptake [41:11].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use dgit to patch Debian source packages we must modify, keeping our changes as git commits (the talk names derivatives that modify packages; the examples, real-time kernel bits, backports and firmware, are our note) | Adapt | Our own .deb packages, RT kernel variant | Debian native first; we keep a clean diff against Debian and can merge new versions (our note: check the current dgit and git-debrebase for quilt packages, since this talk is from 2014) |
| Copy the trust idea: trust the archive's own view (hashes and suite), not each uploader's signature | Adapt | Pinned snapshot.debian.org build, SBOM, TUF update metadata | Same property as apt; a changed or retired signer key should not break a good package |
| Pushing uploads into the Debian archive | Not for us | n/a | We are not Debian uploaders; we ship our own signed repository |

## Debian packages, tools and commands named
- dgit (clone, fetch, push), git, git format-patch, git am, git merge -s ours
- dpkg-source (-x, --commit), quilt, source format "3.0 (quilt)", .dsc files
- sbuild, debsign, dput, apt-get source, dget (the transcript mixes up "dget" and "dgit", so which one is meant is sometimes UNCERTAIN)
- Debian infrastructure named: the archive database (called Projectb, spelling UNCERTAIN), the UDD database, Alioth git hosting

## One line from the talk
"the same security properties as apt-get does"
