<!-- SPDX-License-Identifier: Apache-2.0 -->
# You, the FTP Team and the NEW queue

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=zx1d-FBMPEc |
| Event and speaker | DebConf11 (from the archive link of the recording); speakers are Mark Hymers (names himself) and a colleague the transcript renders as "Alexander Reicherschmähl" (spelling UNCERTAIN), both of the Debian FTP team |
| Length | 45 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — clear list of why Debian rejects packages (licences, missing source) and how the archive is built; good background for our licence gate and our own apt repository |

## The answer first
The FTP team runs the Debian archive: they check every upload is signed, legal and sane, then publish it.
Every brand-new package passes through the "NEW queue", where a human reads its copyright file.
The common reasons for rejection are the same risks we carry when we ship third-party code in OneMind images and kits.
Most useful step: make our licence gate check the things the FTP team checks by hand, starting with "every licence listed" and "real source for minified files and PDFs".

## What the talk says
- [00:21] The FTP team has two groups: FTP masters (who own the archive) and FTP assistants (who review new packages). The talk names several members.
- [01:05] Their jobs: keep the archive software running, check uploads against the GPG keyring (the list of trusted developer keys), keep the archive legal (licences, now also trademarks and patents), and support the release and security teams.
- [02:12] They do not decide what goes into testing (the release team does) and do not run the build servers (the buildd team does).
- [02:49] The NEW queue was almost empty at the time; about 900 new packages piled up during the squeeze freeze and were cleared after release.
- [05:49] Why NEW exists: check the package is legally distributable, meets the DFSG (Debian Free Software Guidelines), follows Debian Policy, and makes sense in the archive. Free and distributable are different things; GPL code combined with OpenSSL-licensed code was the example.
- [07:32] Most common rejection: the copyright file lists only one licence when the source has several. The licensecheck helper in devscripts helps list them.
- [08:26] Other rejections: non-free content (a file copyrighted by Microsoft), PDFs shipped without their source (TeX or office files), and minified JavaScript, which counts as missing source because nobody can edit a one-line file.
- [09:42] With the 3.0 source format, source for documentation may live in the Debian part of the source package, but say so in the copyright file or a reviewer may reject it by mistake.
- [12:19] For strange data files, the team asks what they are and how to edit them. Explaining this in the copyright file saves a round trip.
- [14:47] Old versions are removed automatically ("domination"). A "cruft report" suggests other removals, but a human decides, because blindly removing old kernel binaries would have broken installs.
- [17:19] "Overrides": the archive database, not the package's own control file, decides the section and priority written in the published package lists. This stops a big package from becoming "required" by accident.
- [18:35] dak (Debian Archive Kit) is the software that runs the archive. Its database ("projectb") was shaped around the files apt expects, such as the Release file. It had about 20 tests; the speaker thinks it needs thousands.
- [22:09] process-upload runs lintian, checks the signer's key, and runs sanity checks that were each added after something once broke. Testing is fully reset each run from the release team's list; once an empty list emptied testing.
- [24:51] dak now writes package lists straight from its database instead of using apt-ftparchive; small field-order changes broke the Debian CD tools for a while.
- [27:48] Work in progress: xz-compressed binary packages, merging several archive copies (security, backports), better queue tracking, throwing away architecture-specific binaries that arrive together with source (arch-independent ones stay for now) so build servers rebuild them cleanly, and moving packages from experimental to unstable without re-upload.
- [26:20] The archive run publishes four times a day (UTC). [34:08] Asked about running it more often: mirror bandwidth, CD builds and extra snapshot load are the objections.
- [36:44] The dists tree is hundreds of megabytes per mirror run, and the snapshot service stores a copy of it on every run. This is why snapshot.debian.org points in time line up with archive runs (our note on what it means for pinning).
- [42:04] A downstream distribution asks for a changelog of new archive features; the answer is only the git log. [43:32] A speaker says the "bootstrap" (heard; probably debootstrap, UNCERTAIN) would only cope with gzip-compressed package data at that time, so xz or bzip2 packages must be avoided where bootstrap needs them.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run licensecheck (devscripts) over our own source and vendored code; fail if a licence is found that is not recorded | Adapt | Licence tracking gate | Most common NEW rejection is a missing licence; our gate already reads Debian copyright files for Debian packages (we already do part of this) |
| Rule: no minified JS, built PDFs or opaque data files in our .debs or kits without the editable source next to them | Take | Our .deb packages, kits, web UI | Same DFSG reasoning; also needed for AGPL and SBOM honesty (our note) |
| Keep section/priority in our repo config, not trusted from each package | Adapt | Our apt repository for .debs and kits | The override idea stops one bad package from changing what installs by default (our note) |
| Build our package lists from a fixed manifest and fully regenerate them, and guard against an empty manifest | Take | Update metadata, TUF signing | The "empty list wiped testing" story is exactly the failure a signed update channel must refuse (our note) |
| Use Debian tools (reprepro or apt-ftparchive) for our own small apt repo, not dak | Watch | Our apt repository | dak grew by accretion, has few tests, and the only major install is Debian's own (talk); reprepro/apt-ftparchive as the smaller choice is our note |
| Rebuild every binary we ship from source in CI, never ship a developer's local build | Take | Image build, kits | Same idea as the FTP team throwing away uploaded binaries (our note) |

## Debian packages, tools and commands named
Names are as heard and corrected; the talk gives no Debian 13 versions.
- dak — Debian Archive Kit, the software that runs the archive — the speaker says it was not really usable as a Debian package then.
- licensecheck (in devscripts) — lists licences and copyright holders in source files — named as in devscripts.
- lintian — package checker, run on every source upload — named.
- apt-ftparchive — tool that writes package lists — named as replaced inside dak.
- britney — the release team's tool that decides testing — named ("Brittany" in the transcript).
- reportbug — tool to file bugs, used for removal requests — named.
- debootstrap — builds a minimal Debian system — heard as "bootstrap" in Q&A, UNCERTAIN.
- buildd — the Debian build servers — named.
- GnuPG keyring — trusted developer keys used to check uploads — named.
- projectb — dak's PostgreSQL database — named.
- Source format 3.0 — modern Debian source package format — named.
- Multi-Arch — installing packages of several architectures together — named in Q&A.

## Open questions and things to verify
- The talk is from 2011. Since then (our note) Debian requires source-only uploads in many cases, and binary packages commonly use xz; check current rules before copying any process.
- The debootstrap gzip-only limit was true then; it is long fixed (our note), so it does not affect our mmdebstrap build.
- Which tool should serve our own .deb and kit repository: reprepro, aptly, or plain apt-ftparchive plus our TUF layer? Not covered by the talk (our note).
- Does our licence gate check our own vendored web assets (minified JS in the UI) or only Debian packages? Verify in the gate code (our note).
- Team member names beyond the two speakers were hard to hear; spellings UNCERTAIN.
- The "partial architectures" idea in Q&A was not settled in the talk.

## One line from the talk
"You might not know it, but the FTP team actually reads your copyright file."
