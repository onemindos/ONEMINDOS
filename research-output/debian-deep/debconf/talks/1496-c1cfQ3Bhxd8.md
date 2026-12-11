<!-- SPDX-License-Identifier: Apache-2.0 -->
# future plans for dak

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=c1cfQ3Bhxd8 |
| Event and speaker | DebConf12 (2012, per the archive link in the transcript header); speaker is an FTP assistant doing a Google Summer of Code project on dak (name not stated in the talk) |
| Length | 35 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — background on how Debian's own archive works; mainly confirms reprepro is the right tool for a small repository like ours |

## The answer first
dak is the software that runs Debian's official package archive. This talk is a work-in-progress report
on teaching it to run several archives at once, plus a proposal for managing upload permissions.
OneMind will never run dak. The useful part is the audience discussion: for a small, purpose-built
repository, reprepro is simpler, well documented and stops you doing unsafe things. Our plan already
picks reprepro for our own signed apt repository; this talk supports that choice.

## What the talk says
- [00:10] The talk has four parts: the speaker's Summer of Code work adding multi-archive support to dak, Debian Maintainer upload permissions, a remote-control interface for dak, and asking what people want from dak.
- [01:40] Inside dak, packages land in three kinds of place: suites (what users see: unstable, testing, stable, proposed-updates), policy queues (holding areas such as the NEW queue and release-team review), and build queues (incoming.debian.org, which feeds build machines before the next mirror sync).
- [02:48] Each of the three had its own code and its own bugs; for example build queues still used apt-ftparchive while the main archive no longer did. The goal is one implementation.
- [03:32] Goals: fold backports.debian.org into the same dak install (less admin work), and add "developer repositories", a bit like Ubuntu PPAs, so teams such as KDE can stage a big transition without users re-pinning many packages from experimental.
- [04:42] Design: one dak can run several archives, public or private. Private archives replace the special queue code (one for NEW and byhand, one for build queues, one for other policy queues).
- [06:01] Status: a working version exists but is not fully merged. Upload processing, policy-queue processing and NEW handling were largely rewritten.
- [07:06] Why rewrite: the old upload code could fail midway after copying files and changing the database, without undoing anything. The new aim is that files and database always stay consistent.
- [08:11] dak has no test suite, so bugs were found by hand during DebCamp and DebConf. The security archive cannot use the new code yet. Someone in the room was volunteered to write tests (at [11:11]).
- [11:26] Debian Maintainer permissions: today a field in the source package (DM-Upload-Allowed) controls who may upload. The speaker argues this does not belong in the package, ignores team maintenance and relies on matching user IDs. Proposal: control permissions with command files (modelled on dcut's) listing a key fingerprint and packages to allow or revoke, with a reason.
- [16:19] The same command interface could later move packages from experimental to unstable without re-uploading, move packages out of developer repositories, and let repository owners remove packages themselves. An audience member warns that a straight move can skip rebuilding against current libraries; dak does not check dependencies, only britney (testing migration) does.
- [21:06] An audience member who runs dak for a large external archive (about 5,000 packages per suite) asks for an easy install: a package or clear instructions. A setup readme exists, but the config file needs better docs.
- [24:13] Another audience member asks why not reprepro. Audience members who use reprepro praise it as simple, well documented and good at stopping unsafe actions. The speaker replies that dak is needed for Debian scale and for bug-tracker integration (apt-ftparchive did not scale), and notes dak needs PostgreSQL and more. Nobody knew where reprepro's size limits are.
- [28:01] Source-only uploads were refused as policy; the technical issue is building architecture-independent packages. Cross-architecture dependencies are a britney matter; dak only checks the fields parse.
- [30:21] Merging the security archive is hard because embargoed fixes must stay secret, while the archive database is readable by all developers.
- [31:43] No dak package exists yet; the speaker says maybe, but wants maintainer scripts to do most of the setup first. The current dak at least ships its database schema; older versions did not, so a running install was needed to start another.
- [32:00] Closing point from the room: Debian's infrastructure is all free software but very hard to copy for derivatives or companies; packaging and easy first-time setup matter. A participant is working on easy repo-plus-build setups with reprepro and rebuildd.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep reprepro for our own signed apt repository, `+onemind` suffix | Take (we already plan this) | Our .deb packages / kits | The talk's discussion matches our size and needs |
| Do not run dak | Not for us | Packaging | Built for Debian scale; heavy dependencies, hard to set up |
| Make our repo publish step all-or-nothing: build into a staging copy, verify signatures, then swap | Adapt | Our apt repo / update signing | The talk's main bug was half-finished changes leaving the archive inconsistent |
| Add an automated test for our repo build script from an empty start | Take | CI | The talk shows the cost of having no test suite and no clean-setup path |
| Use a separate staging suite (like a developer repository) before promoting packages to the box channel | Adapt | Our apt repo / release | Lets us test a set of packages together before users get them |
| Grant upload rights by key fingerprint, not by name or email | Adapt | Signing / repo access | The talk's argument against matching user IDs applies to our signing keys |
| Use apt-ftparchive only for tiny throwaway repos (for example in tests) | Watch | CI / tests | The talk says it does not scale; fine for small test fixtures (our note) |

## Debian packages, tools and commands named
- dak (Debian Archive Kit) — runs the official Debian archive — in Debian's infrastructure; talk says no Debian package yet
- projectb — dak's database (PostgreSQL) — named
- dak ls — lists where a package is — shown in demo (heard as "darkls")
- apt-ftparchive — builds archive index files — in Debian; said not to scale well
- reprepro — small-to-medium apt repository manager — talk praises it for purpose-built repos
- britney — decides testing migration — named
- dcut — sends command files to the upload queue — named as the model for dak command files (heard as "DCAD", UNCERTAIN)
- buildd / sbuild / rebuildd — package build daemons and tools — named in the closing discussion
- PostgreSQL with the debversion type — needed by dak — named
- incoming.debian.org — early access to new packages for build machines — named

## Open questions and things to verify
- The talk is from 2012. The multi-archive rewrite was later merged and backports moved into the main archive (our note; verify details if needed).
- DM upload permissions later moved to a dcut-based command, as proposed here (our note; verify).
- Where are reprepro's practical size limits? The room did not know. For us (tens of packages) this does not matter.
- Names heard as "PixelPub" and "Jörg" are IRC or audience members; spelling UNCERTAIN.
- "rebuildd" and "sbuild DB" in the closing remarks are UNCERTAIN.
- For us (our note): should the box ever host a local mirror of our repo for offline packs, and does reprepro or a plain static export suit that better?
- How our repo signing key relates to the TUF and update-signing keys is not a topic of this talk; decide it in our own key procedure.

## One line from the talk
"always in a consistent state"
