<!-- SPDX-License-Identifier: Apache-2.0 -->
# Simple Packaging Tutorial with debmake (Malayalam-language session)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=qdYD_bDtuz8 |
| Event and speaker | DebConf20 (from the archive link in the transcript header); the speaker introduces himself by a first name that the transcript renders as "Praveen" (UNCERTAIN) and says he is a Debian developer |
| Length | 105 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible). The talk is in Malayalam mixed with English terms; the header labels it Tamil, which looks wrong (UNCERTAIN). Large stretches of the transcript are garbled loops. |
| Worth for OneMind | 1 — a beginner packaging walk-through; the usable part is short and we already package our own .debs |

## The answer first
This is a hands-on beginner tutorial: take a small JavaScript library tarball and turn it into a Debian package with the `debmake` helper. It teaches the basic shape of a Debian package. It gives OneMind nothing new to build. At most it is a gentle explainer for the founder. Much of the transcript is unreadable (long garbled loops), so only the English terms and short phrases scattered through it can be trusted.

## What the talk says
- [00:29] The tutorial follows the Debian wiki "Packaging Tutorial" page. Work is done in an unstable (sid) environment, because new packages are uploaded to unstable first. The speaker explains stable, testing and unstable.
- [15:28] Start from upstream's source tarball (a small Node.js library, version 7.0.0 is used). Rename it to the Debian pattern `name_version.orig.tar.gz` (this is the "pristine upstream" file) [18:30].
- [30:00] A "source package" is three things: the original tarball, a Debian-changes tarball, and a `.dsc` description file. The `.dsc` lists checksums (MD5, SHA1, SHA256) so anyone can verify the files [38:45].
- [31:03] `debmake` generates the `debian/` folder and its files from the unpacked source (the transcript does not list the files at this point; the speaker later shows `debian/control`, a copyright file and a changelog). The source format is "3.0 (quilt)" [32:20].
- [33:40] Source package and binary package names are normally the same. A pure JavaScript library is "architecture all", so one .deb serves every CPU [56:28].
- [42:03] `dpkg-buildpackage` builds the .deb and a `.changes` file. `dpkg -L` lists what a package installed; `dpkg -i` installs; `dpkg -r` removes [47:16, 56:38].
- [79:23] The copyright file must list the licences of the files. Later the speaker goes through warnings labelled E (severe), W (warning) and I (information) [83:36-83:58]; the tool that prints them is not named in the transcript (probably lintian, UNCERTAIN) and that `debhelper-compat (= 13)` goes in `debian/control` [89:00].
- [90:19] A tool called npm2deb is mentioned for automating packages of Node libraries. The rest of the video (after about 95 min) is garbled or Q&A and could not be used.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Use the "orig tarball + debian/ folder + .dsc" model as the reference for our own .deb packages | Watch | Our own .deb packages | We already build .debs; this is background, not a change |
| Run lintian on every own package in CI | Adapt (our note) | Own .deb packages, CI | The talk shows E/W/I package warnings (tool name not stated); making them a gate is cheap |
| Skip debmake for our work | Not for us | Packaging | Our packages are small and hand-written; the speaker's example is a JS library |

## Debian packages, tools and commands named
debmake, dpkg-buildpackage, dpkg-source, dpkg -i / -r / -L / -l, lintian (UNCERTAIN, inferred from the E/W/I output), debhelper (compat 13), npm2deb, quilt (source format 3.0), `.dsc`, `.changes`, `debian/control`, `debian/copyright`, `debian/changelog`.

## One line from the talk
No quote used; the transcript is too garbled to quote safely.
