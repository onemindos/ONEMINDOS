<!-- SPDX-License-Identifier: Apache-2.0 -->
# I no longer do a "make install" on my servers. Why I love apt-get install

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=J4oAuGu6R_A |
| Event and speaker | MiniDebConf Lisbon 2023 (from the archive link in the transcript header). Speaker introduced as José "Caleris" (spelling UNCERTAIN), a sysadmin and Debian developer since 2017. |
| Length | 47 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a beginner lesson that confirms our "everything is a .deb" rule; few new ideas |

## The answer first
The speaker shows that wrapping any software, even a single vendor binary, in a private .deb is easy, and that it beats "make install" because the package manager can list, upgrade and cleanly remove it. It backs our rule that nothing lands on the box unpackaged. It is an entry-level talk with old examples.

## What the talk says
- [03:26] His problem: old Unix servers with software installed by hand. There was no list of what was installed, and no safe removal because upstream uninstallers are unreliable.
- [04:25] A Debian package is an archive of files plus control data: dependencies, recommendations, suggestions, conflicts, and scripts that run on install, upgrade or remove.
- [09:13] Backporting is simple: fetch the source with dget, install build dependencies with apt-get build-dep, mark the version with dch (the changelog helper, backport flag), then rebuild the package (the build command is garbled in the transcript, probably debuild or dpkg-buildpackage; UNCERTAIN). He keeps a private apt archive.
- [10:04] Meta-packages (empty packages that only pull in a list of others) described what each university course needed, and he put them in an invented private section.
- [17:33] A package holding one vendor firmware-update binary, whose install script runs the updater, means firmware updates arrive like security updates.
- [22:11] Vendor RPMs are converted with alien, run under fakeroot (a tool that pretends to be root so you can build as a normal user). He admits rewriting files in debian/ during the build is a shortcut only fine for private packages.
- [29:34] Small examples: a Java jar with a launcher script, a plain binary, a zip with a Windows program that depends on wine, and a C program with its own Makefile. Fill in the control file description or you forget later. A template tool fed with the source tarball can start a package [44:16] (heard as "devmake"; probably dh_make or debmake, UNCERTAIN).
- [41:34] Why removal is safe: dpkg records every file, one file may belong to only one package, and remove runs the pre- and post-removal scripts. In Q&A [45:10] he downloads the vendor file in the build so the source of the file is documented and can be fetched again if his build setup is lost.
- [09:46] Some of his private packages hold non-free software he has no right to distribute, so the archive is private. An audience member [45:58] notes that Debian's own non-free font packages avoid shipping the binary and fetch it at install time, for the same licence reason.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep wrapping every vendor binary or firmware blob in a .deb with a clear control description; never copy files into the image by hand | Take | Our own .deb packages, image build | The talk shows list, upgrade and clean removal come free with dpkg; signing, SBOM and Debian-native-first are (our note) |
| Use meta-packages to define roles (hub, worker, leaf) as dependency lists | Adapt | Role definitions in the image build | His course meta-packages work the same way |
| Fetching vendor files during build: pin a checksum and record the licence, and prefer a stored copy (our note) | Adapt | CVE gate, licence tracking, offline packs | The talk trusts the vendor download, which we should not |

## Debian packages, tools and commands named
- dpkg, apt-get install, apt-get build-dep
- dget, dch (backport option), dpkg-buildpackage
- dh_make or debmake (heard as "devmake"; UNCERTAIN), debian/rules, debian/control, postinst, prerm, postrm
- alien, fakeroot, wine, valgrind, gdb
- find, xargs (null-separated file lists)

## One line from the talk
"Because the software is done by dpkg, it's safe to remove software."
