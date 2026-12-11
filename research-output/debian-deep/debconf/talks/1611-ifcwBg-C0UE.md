<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Packaging with Git

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ifcwBg-C0UE |
| Event and speaker | DebConf11 (named in the archive link of the transcript header); speaker David Bremner, introduced as a computer science professor and a Debian developer for about ten months |
| Length | 50 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a clear 2011 tour of git packaging workflows; the choices still matter for our own .debs, but the tools named are dated |

## The answer first
The talk explains the choices you face when you keep a Debian package in git: how to import upstream code, where to keep the Debian files, and how to manage patches. It gives OneMind a menu, not a verdict. Our own .deb packages are small, so the simple, conservative options fit us best.

## What the talk says
- [02:48] It is a "why", not a "how": it sketches the steps (get upstream source, remove unwanted parts, add the debian directory, patch upstream when needed) and the options at each step.
- [06:08] Keeping the upstream history in the packaging repository lets you pick later upstream fixes and turn them into patches, and lets you search for the commit that caused a bug.
- [07:49] A tool called pristine-tar stores a byte-identical copy of the upstream tarball cheaply inside git, so the exact original archive can be rebuilt. It can fail on rare tarballs; it also works on its own.
- [13:11] git-import-orig (part of git-buildpackage) imports a new release, merges it, tags it and can call pristine-tar. Its habit is to do packaging on the master branch with a separate upstream branch; a commenter prefers a branch named for Debian.
- [21:19] Git does not help with the real packaging work (the rules file, the copyright file). Keeping only the debian directory in git is a valid team choice; one speaker says it makes cooperation easier because everyone uses the standard patch format.
- [26:39] Patches, three styles: the conservative quilt way (works, teams know it); no patch tool at all, just commits in git and a source package that is one big diff; or patches kept as git branches and rebased onto each new upstream, which takes about a second and drops patches upstream accepted.
- [38:25] Tools for the branch style: gbp-pq (import patches from quilt, work in git, export back), git-dpm (keeps patches merged into the main branch), and the speaker's own tool that builds patches from tags. TopGit is called too complex for broad use and mostly given up, though one listener still uses it for a few packages.
- [41:46] The speaker's summary: the most effective way to handle patches in git is a patch branch rebased on the main branch. In Q and A, checking out a whole source package at an older version was called not well solved when many patch branches are used (single branch plus a tag per upload makes it easy); a non-maintainer-upload diff is simply applied on top of the repository.
- [03:50] Source repacking: files that break the free-software rules (DFSG) or are huge are removed from the upstream tarball first. If upstream history is imported, the removed non-free files still sit in the git history (20:23), which Debian tolerates; the speaker calls this a separate issue.
- [14:19] git-dpm keeps a hidden bookkeeping file under debian/ and warns when you imported a release but forgot to merge it; the speaker says it is the only tool of those discussed that sanity-checks like this.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own packages as plain git repos with the debian directory inside and, for upstream code we patch, use the standard quilt patch format | Take | Our own .deb packages | The talk calls quilt the conservative choice that never breaks in strange ways, and says the debian-only layout eases team work |
| Record the exact upstream tarball checksum for anything we repack (pristine-tar idea) | Adapt | SBOM, reproducible image | (our note) We need a provable link from source to package |
| Track removed non-free files when repacking upstream code, and remember they may remain in imported git history | Adapt | Licence tracking (DFSG) | (our note) From the repacking and history remarks in the talk |
| Adopt a full git-buildpackage / git-dpm workflow now | Watch | Package tooling | We have few packages; revisit if the count grows (our note: newer tools such as dgit exist and were not covered in 2011) |

## Debian packages, tools and commands named
- git, git-buildpackage (git-import-orig, gbp-pq), pristine-tar, git-dpm, topgit
- quilt, dpatch, source format 3.0 (quilt), source format 1.0, debian/patches
- lintian, dpkg-source (UNCERTAIN, captions say "package source"), xdelta, git format-patch, git rebase, git bisect
- Debian tarball repacking to meet the DFSG (free software rules), non-maintainer upload (NMU)

## One line from the talk
"It's not a how-to, but a why-to."
