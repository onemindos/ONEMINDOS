<!-- SPDX-License-Identifier: Apache-2.0 -->
# Dpkg: The Interface

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Y22RanNi5pw |
| Event and speaker | DebConf15 (from the archive link in the transcript header). The speaker introduces himself as the current dpkg maintainer; name heard as "Guillem Giovet" (most likely Guillem Jover) |
| Length | 34 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good background on why Debian packaging is the way it is, plus design lessons that apply directly to our own kit format and APIs |

## The answer first

dpkg is the low-level program that installs `.deb` packages on every Debian system. Its maintainer explains the three early design choices that still shape Debian, why changing dpkg is so hard, and what it is still missing.
For OneMind the value is two-fold. First, facts: dpkg itself does not check package signatures and does not remember file details after install, so our trust must come from signed repositories and signed images. Second, a design lesson for our kit format and gateway API: everything you expose becomes something others depend on, and "temporary" fixes stay forever.

## What the talk says

- [00:45] History: Debian started in 1993. dpkg's first changelog entry is from 1994. The tool for source packages arrived only in 1996; before that, maintainers handled sources by hand.
- [02:40] Pillar one: only standard Unix tools are needed. A `.deb` file is an `ar` archive holding `tar` archives, with no Debian-only extensions. So packages can be opened on other systems and during recovery of a broken machine. The price: these formats are not the most efficient, and the `ar` container imposes a hard limit.
- [04:05] Pillar two: package information is plain text, mostly in one simple "field: value" format (heard as "822"; the RFC 822 mail-header style). One parser reads everything and any text editor works. dpkg's own database is text too, on purpose, so an administrator can repair it.
- [05:30] The cost of text: people do edit the database by hand, so dpkg must expect bad data from there as well as from packages. The format has no built-in meaning, so lists and richer data need rules written elsewhere.
- [06:25] Pillar three: dpkg does very little by itself ("thin plumbing"). That is why Debian has so many helper tools on top (debhelper, CDBS, devscripts, git-buildpackage). It allowed experiments and gives maintainers freedom, but there is no single Debian-wide way of working, which hurts anyone working across the whole distribution.
- [08:55] dpkg's "interface" — what others depend on — is huge: the file formats, the control files and maintainer scripts (small programs a package runs at install or removal) and how they are called, the command-line tools, the Perl modules, a semi-private C library, and even the internal database. Much of it carries no version number.
- [10:15] Even hidden behaviour is depended upon. A fix to the order in which dpkg handles packages that depend on each other in a circle broke packages that should not have been affected.
- [12:15] dpkg is the glue between upstream software and Debian: build systems, linking, cross-building, new processor types, archive features, policy. Glue holds things together and also makes them hard to move.
- [14:05] dpkg is used well beyond Debian and its derivatives, including on other Unix systems and phones. The speaker treats Debian as one user among several, so generality and portability matter.
- [15:45] Each change needs a decision on who may decide: dpkg alone, several teams together, or the whole project. Correct changes still break things. The usual plan: announce, add a check to Lintian (Debian's package checker), rebuild the whole archive to see what breaks, and print warnings. Sometimes the only option is to revert.
- [18:50] The test suite (unit and functional tests) has made changes less risky, but coverage could be better.
- [19:10] "Temporary" solutions cost a lot: they become interfaces, others adopt them, and removing them later needs a full transition. Most effort goes into design, corner cases and tests, not into applying patches.
- [21:05] Example: a packaging variable whose meaning was confusing was replaced around 2007. The speaker pushed nobody, to see what would happen. After an early drop thanks to Lintian and because it affected binary-only rebuilds, a long tail remained; years later 30–40 packages still used the old one. Changes that are not actively pushed stall.
- [22:50] People ask for distribution-specific behaviour in dpkg. Its "vendor" support now lets such behaviour be set aside per distribution instead of being built in for everyone.
- [24:20] Biggest gaps: dpkg keeps no record of file details once unpacked (which blocks fixes such as a link becoming a folder); it does not keep the original content of configuration files, so it cannot merge your edits with a new version automatically; package signatures are not built in (debsig-verify exists and he recently took it over); and too much is done in scripts instead of being declared in a file (alternatives, diversions).
- [26:40] Open problems: learning packaging means learning many layers; how source code should be distributed (dgit, new source formats, straight from version control); and how app stores and containers fit Debian's model.
- [30:10] Questions: de-duplicating documentation files as package metadata is technically possible but needs the project to agree. He has code in progress for the configuration-file database and file metadata, with no dates promised. He also wants dpkg to build its own `tar` archives so packages can be built without root rights or fakeroot.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Never read or edit dpkg's database files directly; use `dpkg-query` and other public commands | Take | SBOM generation, CVE scan gate, licence tracking, image build scripts | The talk says the internals are depended on by accident and may change. (our note) Check our SBOM and scan steps for direct reads of `/var/lib/dpkg`. |
| Do not rely on signatures inside single `.deb` files; trust comes from the signed repository and signed image | Take (we already do this in principle) | Kits and offline packs, TUF metadata, RAUC bundles | dpkg has no built-in signature check. (our note) Our kits should be verified as a whole before any package in them is installed. |
| In our own packages, declare instead of scripting: systemd units, sysusers, tmpfiles, debhelper defaults; keep maintainer scripts empty where possible | Take | Our own .deb packages | The talk names scripts-instead-of-declarations as a main source of difficulty; its own examples are alternatives and diversions. (our note) The systemd examples are ours. Fits our read-only root, where install-time scripts run at image build, not on the box. |
| Put a format version in everything we publish: kit manifests, plugin sockets, gateway API, update metadata | Take | Kit format, plugin sockets E1–E10, capability gateway API | dpkg's unversioned parts are the hardest to change. |
| Treat "temporary" workarounds in public formats as permanent; when we replace something, add a lint check and push the migration to the end | Adapt | Kit validation (`validate-apps`), CI lint | The variable example shows that unpushed changes never finish. |
| Ship our settings as separate drop-in files, never by editing a Debian package's configuration file | Take | Image layers under `/etc` and `/usr/lib` | dpkg cannot merge configuration changes automatically. Drop-ins avoid the question on package updates during image builds. (our note) |
| Building packages without root or fakeroot | Watch | Reproducible image build | Was a plan in 2015. (our note) Debian later added a "no root needed" declaration for packages; confirm our own packages use it. |

## Debian packages, tools and commands named

- dpkg — the low-level package installer; core of Debian
- dpkg-source — packs and unpacks source packages; part of dpkg since 1996 per the talk
- dpkg-buildpackage — builds a package; part of dpkg
- libdpkg — dpkg's C library, semi-private and not stable
- dpkg's Perl modules — used by packaging tools; a mix of public and private
- ar, tar — the standard archive tools a `.deb` is made of
- debhelper, CDBS — helper layers for writing package build rules; in Debian
- devscripts — extra packaging tools; in Debian
- git-buildpackage — builds packages from git; in Debian
- Lintian — checks packages for mistakes; in Debian
- debsig-verify — verifies signatures placed inside `.deb` files; exists as a separate package, recently adopted by the speaker
- dgit — git view of the Debian archive; named as one option for source distribution
- fakeroot — pretends to be the administrator during package builds
- Substitution variables `${binary:Version}` and `${source:Version}` — the replacements for the obsolete `${Source-Version}`
- Fink — a package system for another OS that uses dpkg
- dpkg vendor support — lets a distribution keep its own behaviour separate (the command name is not stated in the talk)
- RPM, Gentoo — other packaging worlds, for comparison

## Open questions and things to verify

- Which of the 2015 gaps are closed in Debian 13's dpkg: file metadata tracking, configuration-file content tracking, built-in signatures? The talk gives no dates. (our note) Verify before designing around any of them.
- Do our own packages build without root, and do they contain any maintainer scripts we could replace with declarations? (our note)
- Do any of our tools parse `/var/lib/dpkg` directly? (our note)
- UNCERTAIN: the exact `ar` limit was not stated (our note: likely a member size limit; verify).
- UNCERTAIN: the list of non-Linux systems dpkg runs on was garbled (heard as HP-UX and AIX).
- UNCERTAIN: the year of the variable change was given as "around 2007".
- The last minutes of the recording contain no speech.

## One line from the talk

"that temporary solution will become an interface and that interface will stick forever"
