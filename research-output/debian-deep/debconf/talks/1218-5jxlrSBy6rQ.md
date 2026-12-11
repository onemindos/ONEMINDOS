<!-- SPDX-License-Identifier: Apache-2.0 -->
# GBP skills exchange

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=5jxlrSBy6rQ |
| Event and speaker | DebConf15 (2015, from the archive path). An open discussion session; the moderator and participants are not named in the talk. The git-buildpackage developer takes part and answers questions |
| Length | 41 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a loose Q&A on git-buildpackage habits; useful only if we move our own .debs to real Debian source packages |

## The answer first
This is not a lecture but a round-table on git-buildpackage (gbp), the Debian tool that keeps a package's upstream code and its Debian packaging together in one Git repository. It has no single thesis. For OneMind the useful takeaways are small: if we ever package our own software the Debian way, keep the upstream history in Git, verify and ship upstream signatures, regenerate autotools files instead of trusting shipped ones, and record where upstream's source lives in a standard file. Today we build our CLI .deb with our own script, so this is background.

## What the talk says
- [00:00] The moderator opens a follow-up to an earlier gbp skill-share and polls the room on who uses Git for packaging, with or without gbp (the answers are not audible in the transcript).
- [03:03] Problem: an upstream tags releases with dates, or with odd names, so gbp's automation cannot find the matching tag. One packager keeps his own extra tags; the moderator's advice is to ask upstream to fix their tag naming, as he once did with an upstream still using old CVS-style underscore tags.
- [06:58] Complaint: there are several gbp tutorials, each slightly different and not compatible, mostly about converting old packages rather than starting fresh. They rarely say which steps are personal taste and which are required.
- [10:06] Should gbp have one canonical workflow? The room is split. A participant described as the gbp developer says the tool should support a main workflow and some sensible variants; things outside that (other version control systems, mass build farms) belong in other layers.
- [13:14] How `gbp dch` (the changelog helper) finds the upstream version: it looks for the last merge from the upstream branch, so the tag format matters. `gbp import-orig` sets this up automatically; when upstream uses Git, you tell gbp the tag format.
- [16:00] gbp's config files live at several levels (system, user, per repository, per package). Later, more specific files override earlier ones, so a repository can fix a bad shared setting.
- [18:12] New repository question: track upstream Git tags but still import upstream tarballs? Two schools. If upstream is sane, skip tarballs and build from Git history. Keep tarballs when they hold generated files (for example version files) or when only the tarball is signed.
- [20:43] The moderator urges everyone to verify upstream signatures. If upstream signs its tarball and Debian does not alter it, the signature can be shipped with the source package and the archive now accepts that. A signed Git tag cannot be passed on the same way, since it would mean redistributing all history.
- [21:35] Autotools: tarballs made with `make dist` carry pre-generated build files. The room leans toward regenerating them with dh-autoreconf, using Debian's own autotools, because those files are not the real source. Removing shipped files cleanly is still awkward.
- [23:50] If a gbp operation fails midway, people clean up by hand (this part of the transcript is garbled). A speaker suggests noting the old commit IDs and resetting branches, and that gbp builds most changes out of sight first and then moves them in.
- [25:30] Removing unwanted files (such as a stray Windows binary) from upstream: use the Files-Excluded field in debian/copyright with uscan when importing tarballs, or filter when generating a tarball from Git with git archive.
- [27:21] Keeping upstream's full Git history on Alioth (Debian's code hosting then) is fine under the machine usage policy, unless something in it is legally risky.
- [28:34] Patch-queue (`gbp pq`) question: a team wants patches that are applied only when running autopkgtest kept out of the normal patch series. [38:02] Separately, preserving DEP-3 patch headers (bug numbers, origin) through import and export was not handled by gbp pq then.
- [31:16] No standard place says where upstream's Git lives. Ideas: a field in gbp.conf, README.source, or the DEP-12 upstream metadata file; the debian/watch file and uscan tell where tarballs come from.
- [37:20] Feature request: an option to drop the patch-name markers gbp now adds to commits. Session closes with an invitation to write up a DEP-3 plus gbp pq method for the mailing list.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep building our CLI .deb with our own packaging script for now; move to gbp only if we start maintaining many Debian source packages | Watch — today we use our own script plus a dpkg install smoke test in CI | Our .deb packages | gbp solves upstream-plus-packaging history, which we do not yet have |
| When we pull third-party upstream code into an image, verify upstream signatures (tags or tarballs) and record the result in the SBOM | Adapt | Image build, SBOM, supply chain | The talk's push on signature checking fits our pinned, signed pipeline |
| For any C/autotools code we build, regenerate build files (dh-autoreconf style) rather than trust shipped ones | Take | Image build, reproducibility | Generated files are not real source and can hide changes (our note: the xz incident later proved this) |
| Use a debian/upstream/metadata (DEP-12) style record of where each upstream lives, for every source we build | Adapt | Kits, licence tracking | Makes "where did this come from" answerable, which the room said was missing |
| Use Files-Excluded and uscan if we ever repack upstream tarballs to drop non-free or binary files | Watch | Licence tracking (DFSG) | Standard Debian way to strip unwanted files |
| Write one OneMind packaging guide that marks required steps versus personal taste | Take | Docs, contributor onboarding | The room's main complaint was many conflicting tutorials |

## Debian packages, tools and commands named
- git-buildpackage (gbp) — keeps upstream and Debian packaging in Git — Debian tool, central to the session.
- gbp import-orig, gbp dch, gbp pq — import tarballs, write changelog, manage patch queue — parts of git-buildpackage.
- gbp.conf — git-buildpackage settings at several levels — part of git-buildpackage.
- uscan and debian/watch — find and fetch new upstream releases — Debian tools.
- dh-autoreconf — regenerates autotools files at build time — Debian tool (heard as "DH autoreconf").
- debian/copyright Files-Excluded (DEP-5 copyright format) — list of files to strip on repack — Debian convention.
- DEP-3 — patch header format — Debian proposal.
- DEP-8 — the autopkgtest test format — Debian proposal (a participant said "DEP-8" about the test-only patches; a later question about patch headers was about DEP-3).
- DEP-12 — upstream metadata file — Debian proposal.
- git archive — makes a tarball from Git — Git tool.
- make dist, autotools — upstream tarball and build-file generation — general tools.
- Alioth — Debian's code hosting at the time — Debian service (since replaced).

## Open questions and things to verify
- Speakers are not named. The moderator and the gbp developer could be identified from the video but are not stated in the transcript.
- Many details are from 2015: gbp has since gained features (our note: for example DEP-3 header handling and upstream-signature support may now exist); check current gbp docs before relying on any limitation named here.
- "The archive now accepts upstream signatures" was said as "DAC is now supporting that" (UNCERTAIN; likely the Debian archive software, dak).
- Large parts of the middle (about [23:50] to [25:00]) are garbled in the transcript; the failure-recovery discussion may be incomplete.
- Whether gbp config order is "last wins" was debated in the room; the developer's explanation is that the repository file can override shared ones.
- (our note) If we start packaging third-party code ourselves, compare gbp with dgit and with our current script before choosing.
- (our note) Check whether current Debian tooling verifies upstream signing keys automatically via debian/upstream/signing-key.asc and uscan.
- (our note) DEP-12 metadata is used by some Debian services; confirm its current field names before copying the idea.
- The patch-queue test-only patches question was not resolved in the session.
- Several speakers in the room are hard to tell apart in the transcript; attributions of who said what are approximate.

## One line from the talk
"At Debian, we like sane packaging practices." (transcript reads "same", likely "sane")
