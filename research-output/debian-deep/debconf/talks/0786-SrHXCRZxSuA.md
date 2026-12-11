<!-- SPDX-License-Identifier: Apache-2.0 -->
# Using git for Ubuntu packaging

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=SrHXCRZxSuA |
| Event and speaker | DebConf19 (from the archive address in the transcript header); speaker's name is garbled in the captions (UNCERTAIN, sounds like "Andres Salsnak"), a Canonical/Ubuntu developer |
| Length | 46 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a neat way to carry and re-apply our own changes on top of Debian packages, only relevant if we start patching Debian sources |

## The answer first
Ubuntu keeps every Debian and Ubuntu source upload in git so it can manage its "delta" (its own changes on top of Debian) and re-apply it with a plain git rebase when Debian releases a new version. OneMind does not patch Debian packages today, so this is a pattern to keep in mind, not something to build now.

## What the talk says
- [01:03] Ubuntu is a Debian derivative. Taking Debian's new package and re-applying Ubuntu's changes is easy for one patch and painful for fifty.
- [01:28] A tool called the importer reads every uploaded source package and loads it into git. Each cloned package has branches per release (Ubuntu and Debian), plus "applied" variants where patches are already applied. A helper tool wraps cloning and remotes, but plain git also works [03:11].
- [03:51] For Debian uploads there is one commit per version. For Ubuntu uploads, if the uploader pushed a special "upload tag" matching the uploaded files exactly, the full history is kept; otherwise it is one commit [04:07].
- [05:12] The real goal was merging from Debian. The delta is cleaned into one commit per logical change, with no changelog or maintainer-line noise, then rebased onto the new Debian version [05:57]. Git range-diff checks nothing was lost [07:02].
- [07:44] Tools produce the changelog and maintainer-line commits automatically (dpkg-mergechangelogs and similar). Changes can be cherry-picked to Debian's Salsa forge to send them upstream [08:41].
- [12:10] Proof of value: a database package with 120 delta commits had been abandoned because merging took days; after the workflow it shrank to a handful, some went to Debian, and it became a plain sync [12:14].
- [28:00] Live demo: splitting an old one-lump import commit into separate commits per patch, dropping fixes that are now in Debian, and recording drops as empty commits so the generated changelog explains them [22:48].
- [16:21] Because the workflow splits each upload into per-patch commits, it exposes mismatches: changes in the code that the changelog never mentions, or changelog claims with no matching code [42:27]. Complicated merges are where patches get dropped by mistake.
- [18:40] Building from a git checkout has traps: pristine-tar (rebuilding the original tarball from git) fails often, so the team falls back to downloading the source tarball from Launchpad. Some packages also behave differently when a .git directory is present in the build tree [19:17].
- [13:39] There is still no agreement in Debian on how packages are kept in git (patches applied or not, whole tree or only debian/); the importer ignores that and treats each Debian upload as a base. It borrows tag escaping from DEP-14 (the captions write "dev 14") [11:40].
- [39:26] Limits: huge packages (kernel, LibreOffice) are not imported; empty directories cannot live in git; the upload tag is pushed by hand; reviewer choice is manual; only some Ubuntu teams use it [39:26].

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| If we ever patch Debian packages (kernel config, firmware, k3s deps), keep the patches as small documented quilt patches with DEP-3 headers, one per change | Adapt | Our own .deb packages, pinned snapshot | Makes re-applying on the next trixie point release cheap (our note: the examples of kernel, firmware or k3s are ours, not the talk's) |
| Do not adopt the Ubuntu importer or its tooling | Not for us | Image build | (our note) We pin snapshot.debian.org and are not a distribution; no need for a git mirror of every package |
| Record why each patch exists and when it can be dropped | Take | docs/DECISIONS.md style notes | Same lesson the talk stresses: dropping delta is a win |

## Debian packages, tools and commands named
- git (rebase, cherry-pick, range-diff), git-buildpackage (gbp), pristine-tar
- dpkg-mergechangelogs, dpkg-source, dput
- sbuild, LXD (used by the helper for throwaway build containers)
- quilt patches, DEP-3 patch headers
- Salsa (Debian GitLab), Launchpad, Merge-o-Matic (Ubuntu merge tracker), DEP-14 git layout (captions: "dev 14")

## One line from the talk
"Delta without noise, that's the goal."
