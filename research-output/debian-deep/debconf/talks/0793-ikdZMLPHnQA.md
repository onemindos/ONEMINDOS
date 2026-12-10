<!-- SPDX-License-Identifier: Apache-2.0 -->
# Building a Debian derivative from Git

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=ikdZMLPHnQA |
| Event and speaker | DebConf19 (per the recording's archive address). The chair introduces the speaker as working at Collabora; the name was heard as "Andres Charduro" (spelling UNCERTAIN). He says it is the second version of a talk first given at a MiniDebConf in Hamburg. |
| Length | 38 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clear, tested pattern for keeping our own changed copies of Debian packages in Git and pulling Debian's updates in automatically |

## The answer first

Apertis is a Debian-based system for cars. The talk shows how its team moved every package into Git, with one fixed branch layout, and let a nightly robot pull new Debian versions and open a change request for a human to review.

For OneMind this matters the day we carry a changed Debian package (for example a rebuilt llama.cpp or a patched kernel). The thing to copy: one branch for untouched Debian, one branch for our changes, an automatic nightly merge that ends in a review request, never a silent update.

## What the talk says

- [00:34] Apertis is a "Debian derivative" (a system built from Debian packages plus its own changes) first made for car navigation units and now for many electronic devices in a car.
- [01:15] Its tooling: Open Build Service (OBS, a web service from openSUSE that stores source packages and builds them), a GitLab server for code and review, an image builder based on debos (heard as "devOS"), Jenkins and LAVA for testing, and a bug tracker.
- [01:59] What OBS does well: it builds each package in a clean, freshly made environment, like Debian's sbuild tool, and lets you copy a package to a private area, try a change and send it back.
- [03:03] What OBS does badly: its version history. A copied package loses all earlier history, so after each new release nobody can see who changed what and why. Its comparison view is made for RPM packages and is close to useless for Debian source package files.
- [06:37] Decision: OBS only builds. All history and review move to GitLab.
- [07:24] Why they cannot just reuse Debian's own Git repositories: Debian maintainers use many different Git layouts that do not fit together, the repositories do not always match the package that was really uploaded, and a few maintainers might still use another version control system (he names Mercurial and Bazaar, and adds that this is probably rare). dgit (Ian Jackson's tool that gives every Debian package a consistent Git tree) solves this but few people use it.
- [10:11] They use DEP-14, a Debian proposal that fixes the names of branches and tags for packaging in Git. The layout: an "upstream" branch with the original author's code, a "debian" branch with that code plus the Debian packaging folder, patches stored as files and not applied.
- [11:21] The Apertis version: per Debian release, an upstream branch and a debian branch (for example for "buster"), plus an Apertis branch per Apertis release that holds only the differences from Debian.
- [12:26] A gap: the original source archive (the "tarball") must be the same, bit for bit, as Debian's. Debian's usual tool, pristine-tar, rebuilds the tarball from Git plus a small stored difference. He calls it fragile: it bundles old copies of compression tools, broke for many packages after a change in tar, and works worse with the xz compressor.
- [14:38] Their answer: store the real tarball with Git LFS (a Git add-on that keeps big files in a side store and commits only a small pointer with the file's hash). GitLab, and Debian's own GitLab server Salsa, support it.
- [16:35] He wrote pristine-lfs, a Python tool with the same commands as pristine-tar. It keeps pointers on a separate branch. One trap: checking that branch out by hand downloads every stored tarball.
- [16:50] His own caveats: pristine-lfs runs on top of the standard Go git-lfs program, he calls it a working prototype that may still have bugs, and Git LFS clean-up could one day remove old stored files.
- [19:11] Examples: dash differs from Debian only by the CI settings file; base-files has real local changes; tar is kept as an older GPLv2-licensed version, because car makers refuse GPLv3 software in the images flashed to devices.
- [21:03] The build pipeline: pushing a tag makes GitLab CI rebuild the source package from the Apertis branch and the stored tarball and hand it to OBS. Build dependencies are installed first, because some packages cannot make a source package without running their clean step. That is slow but works for every package.
- [22:43] The pay-off: a nightly job imports new package versions from Debian into the debian branch and tries to merge them into the Apertis branch. It can only resolve changelog conflicts by itself (with dpkg-mergechangelogs). On success it opens a merge request for a person to review. And "git blame" now shows who changed each line and why.
- [24:18] Still open at the time: packages were still being imported; GitLab needs a CI settings file inside every repository, with no way to set it for a whole group.
- [25:37] For Debian: two people from the dgit team (heard as "the Git team") were working on uploading a package by pushing a signed tag, and pristine-lfs was waiting in Debian's queue for new packages.
- [31:07] In questions: a test import of the smallest package set broke pristine-tar for at least five packages, and sometimes the rebuilt tarball had a different checksum. Identical tarballs matter because the repository tool (reprepro) rejects a file with a known name and a different checksum.
- [36:18] Conflicts in the patch list are not solved automatically yet. An older tool, merge-o-matic from Ubuntu and their fork of it, did this, and they planned to port that logic.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| For every Debian package we change, keep a Git repository with a clean "debian/trixie" branch and a separate OneMind branch holding only our differences (DEP-14 naming) | Adapt | Our own .deb packages | Our changes stay small and visible, and "why is this different from Debian" always has an answer. Fits the Debian-native-first rule. |
| Run a nightly job that imports the new Debian version into the clean branch, tries the merge, and opens a pull request for review | Adapt (GitHub Actions, not GitLab) | CI, security updates | A Debian security fix reaches our fork within a day and a human still approves it. Matches our "review every merge" rule. |
| Keep the original source tarball byte-identical to Debian's; store it or fetch it by hash from snapshot.debian.org | Take | Reproducible image build, SBOM | Different bytes under the same name break repositories and reproducibility. We already pin to snapshot.debian.org, so we can fetch and verify by hash and may not need Git LFS at all. (our note) |
| pristine-lfs and Git LFS for tarballs | Watch | Package source storage | Useful only if we keep many forked packages. For a handful, fetching from the snapshot is simpler. (our note) |
| Keep a short written list of every Debian package we fork and the reason | Take | Licence tracking, docs | Apertis forks tar for a licence reason and it is visible in its repository. The written list is our own step; we flag AGPL and track DFSG the same way. (our note) |
| Open Build Service as our build farm | Not for us | CI | A large service to run, and the talk shows its history and comparison tools are weak. Our reproducible snapshot-pinned build and existing CI cover this. (our note) |
| Avoiding GPLv3 in images | Not for us | Licence policy | A car-industry rule. We have no such founder decision. (our note) |

## Debian packages, tools and commands named

- Open Build Service (OBS) and OBS source services — openSUSE's package build service; the talk does not say it is in Debian.
- sbuild — Debian's clean-environment package builder; named for comparison.
- debos — image builder used by Apertis; not stated whether in Debian.
- GitLab, GitLab CI, Auto DevOps — code hosting and CI; Salsa is Debian's GitLab server.
- Jenkins, LAVA — CI server and device test lab software.
- dgit — Git view of every Debian package; a Debian tool.
- git-buildpackage (gbp, "gbp import-dsc") — the common Debian packaging-in-Git tool.
- DEP-14 — Debian proposal for branch and tag names.
- pristine-tar — rebuilds exact tarballs from Git; a Debian tool.
- git-lfs — large file add-on for Git.
- pristine-lfs — the speaker's tool; said to be waiting in Debian's new-package queue at the time.
- dpkg-mergechangelogs — merges two Debian changelog files.
- quilt ("quilt push -a") — applies a stack of patch files.
- reprepro — tool that maintains an apt repository.
- merge-o-matic (MoM) and the fork merge-our-misc — Ubuntu-origin merge helpers.
- dash, base-files, tar, systemd, AppArmor (heard as "Armour"; UNCERTAIN) — packages used as examples.

## Open questions and things to verify

- Speaker name spelling is UNCERTAIN from the speech-to-text.
- The tar version numbers he gives for the GPLv2 fork were heard as 1.16 and 1.17. UNCERTAIN.
- He names a person (heard as "Adam") who had started a discussion about one mandatory Git workflow for Debian. The name is UNCERTAIN.
- All "work in progress" items are from 2019. Whether Debian's upload-by-tag service and pristine-lfs are in Debian 13 must be checked before we rely on them. (our note)
- The talk does not cover signing or who may push the tag that triggers a build. For us that step must sit behind our signing rules. (our note)
- Does OneMind fork any Debian package today? If not, this stays a ready pattern, not work to start now. (our note)

## One line from the talk

"All of them are the correct ones, obviously."
