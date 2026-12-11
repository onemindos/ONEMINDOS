<!-- SPDX-License-Identifier: Apache-2.0 -->
# branch2repo -- enabling casual contributions to debian-installer

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=k_DPsBlGiVg |
| Event and speaker | DebConf21 (named in the archive link of the transcript header). Speaker is probably Philip Hands (UNCERTAIN: the Q&A host's spoken name is garbled) |
| Length | 37 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a neat CI pattern for testing installer changes, but it targets Debian's own installer, which we do not use |

## The answer first
The talk shows a way to test a change to debian-installer without releasing anything. You push a branch, CI builds a private package repository, builds a tiny boot image, and runs an automated install test on it. OneMind does not ship debian-installer, but the same idea (branch in, bootable image and test out) fits our own installer image pipeline.

## What the talk says
- [01:55] Debian-installer (DI) is made of about 850 small installer packages called udebs. A "udeb" is a stripped-down .deb used only inside the installer.
- [03:00] A "mini ISO" is the smallest bootable image: a kernel plus an initrd (a first-boot RAM disk). It fetches everything else from the network. DI builds several initrd flavours: network, CD and hard-drive.
- [06:20] The pain: to test a change to one installer package, you normally need to release it. The booted installer only pulls released packages from the main archive.
- [09:00] branch2repo is a few CI files. A package's Salsa (Debian's GitLab) pipeline triggers it. It keeps a private list of every package built on the same branch name, and builds one package repository from them.
- [12:00] It then triggers the DI build, adding that repository to the sources list, so the mini ISO contains your changed packages. Some DI tools cannot use two repositories, so those are forked and listed too.
- [14:00] Several packages on one branch name are collected together. This matters because one installer fix usually needs changes in more than one package.
- [17:00] Demo: a 2018 feature request, "power off instead of reboot at the end of install", fixed in about half an hour in the finish-install package. The pipeline's lintian job (Debian's package checker) flagged a shell syntax slip [23:30], which was fixed with one more commit.
- [26:00] Mini ISO builds on the default branch only start by hand (a play button), so a mass update of 20 packages does not start 20 builds; feature branches build automatically.
- [27:30] The ISO is then handed to openQA (Debian's screenshot-based test robot), which runs a full GNOME install. The test failed because it did not recognise the new screen (shutdown choices that never existed before), which the speaker counted as a successful demo [30:30]. He did not make openQA failures fail the pipeline, because some tests are unreliable [29:30].
- [11:30] Version ordering matters: the branch build must have a higher version than the released package so it overlays it. Salsa CI adds a suffix to the version; epochs could be abused if someone uploads meanwhile.
- [34:00] Security caveat from the Q&A: these images come from unreviewed patches, so do not trust them for anything important.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Copy the pattern: every feature branch builds a throwaway image and runs a boot test | Adapt | CI, signed installer image, QEMU T1-T5 batteries | Lets a contributor see a working image without a release (our note on where it fits) |
| Keep a per-branch private apt repository for our own .debs | Adapt | Our own .deb packages, reproducible image build | Test unreleased packages in an image without touching the main repo (our note) |
| Use debian-installer itself | Not for us | Installer image | We build our own signed installer; this tool is specific to DI |
| Treat branch-built images as untrusted | Take | CI policy, Secure Boot | Never sign or boot such images on real keys (our note) |

## Debian packages, tools and commands named
- debian-installer, udeb, mini.iso, initrd
- anna (installer package fetcher), net-retriever and retriever (installer download modules)
- finish-install (installer package)
- Salsa CI pipeline, aptly (builds a private apt repository), lintian
- openQA, GitLab CI multi-project triggers

## One line from the talk
"It didn't take me more than about half an hour to write this."
