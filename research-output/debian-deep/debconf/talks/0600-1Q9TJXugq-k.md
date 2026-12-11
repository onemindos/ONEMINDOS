<!-- SPDX-License-Identifier: Apache-2.0 -->
# Why Point Releases are important and how you can help prepare them?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=1Q9TJXugq-k |
| Event and speaker | MiniDebConf India 2021 (from the archive link). Speaker: Utkarsh, a young Debian developer (since December 2019) in the Ruby and Node teams who writes CVE fixes for Debian LTS and ELTS |
| Length | 21 minutes |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — explains where minor CVE fixes in stable actually come from (point releases, "no-dsa"); good background for our snapshot updates and CVE gate, which already follow this model |

## The answer first
Debian stable gets a point release every two to three months. Serious security bugs are fixed fast through the security archive; the many minor ones are marked "no-dsa" or "postponed" and only get fixed if someone prepares a stable update for the next point release. For OneMind this explains why our CVE scan will always show some open, known, minor CVEs in trixie, and why our pinned snapshot must keep following trixie-updates and point releases, not only trixie-security. We already do both; the useful extra step is to fix a no-dsa CVE upstream in Debian when one matters to us.

## What the talk says
- [00:40] Speaker introduction: Debian developer since December 2019, Google Summer of Code with Debian twice, writes CVE patches for Debian LTS (long term support) and ELTS (extended LTS).
- [01:09] A point release is an update to stable, roughly every two to three months (his example starts from a fresh Debian 10.0 "buster"). It bundles security fixes released so far and fixes for important bugs.
- [01:43] Severe security issues are always handled by the security team right away. Point releases carry the minor ones, plus crashes and other bugs. They are prepared by the SRMs (Stable Release Managers).
- [02:41] Normal flow: the maintainer uploads to unstable (or experimental), it moves to testing, and testing becomes the next stable. A fix for the current stable instead goes to the proposed-updates archive and then into the next point release.
- [03:57] Ways to help include testing, but the most useful help is preparing stable updates that fix pending CVEs.
- [04:29] Point releases mostly carry security fixes the security team tagged "no-dsa" (no Debian Security Advisory needed) or "postponed". A search of the security tracker data on Salsa found 358 packages in buster with such open issues at the time.
- [05:04] Why so many: over 20,000 CVEs appear per year, so the security team fixes urgent ones and defers minor ones on purpose.
- [05:59] Five steps: pick a package, list its no-dsa/postponed issues, tell the maintainer or team (email or the BTS, Debian's bug tracker), backport the upstream fix to the stable source with quilt, then send a debdiff (a diff between two package versions) to the BTS and ask the maintainer to review and upload.
- [07:06] The Developers Reference has the exact procedure; tracker.debian.org now shows no-dsa and postponed issues per package.
- [09:15] Q&A: point updates get less attention because maintainers prioritise unstable and team work; he admits he postpones no-dsa issues himself, with over 200 packages to care for.
- [11:32] For team-maintained packages, announce your intent on IRC, the mailing list or the BTS first to avoid clashes, then send the debdiff and ask for sponsorship.
- [14:38] More uploaders per package may help a little, but the real gap is noticing the bugs; the security team files a BTS bug for each CVE, and UDD-based to-do lists can help.
- [17:01] Not all point updates are security fixes. Example: certbot was updated in buster through a point release because of an ACME v2 API change.
- [18:34] As a past FTP trainee he checked new packages for correct debian/copyright files and for non-DFSG content such as generated files with no source.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep pinning trixie, trixie-updates and trixie-security together at one snapshot timestamp | Take (we already do this) | Image build, RAUC updates | The talk says stable fixes wait in proposed-updates for the next point release, not only the security suite; our pick-snapshot tool (os/update) reads all three suites (our note) |
| Treat no-dsa and postponed CVEs as known, reported but not blocking, with Debian's reason attached | Take (we already do this) | CVE scan gate (Trivy) | The talk shows no-dsa/postponed is Debian's own triage; our debian-vex step maps these states to informational (our note) |
| Schedule an image rebuild soon after each Debian point release | Adapt | Update channel, release process | Point releases are when the deferred fixes land in bulk; a rebuild then gives owners those fixes (our note) |
| When a no-dsa CVE matters for a OneMind role (e.g. exposed on the box), prepare the fix as a debdiff for Debian's stable update instead of patching privately | Adapt | Our patches, community | House rule "Debian native first"; the fix then reaches everyone and we carry no fork |
| Keep our CVE report readable for the owner: show "Debian says minor, fix due in a point release" next to each no-dsa item | Adapt | Box UI, update screen | A non-technical owner should not panic at a list of open CVEs that Debian has triaged as minor (our note) |
| Watch tracker.debian.org for the few packages we depend on most (kernel, systemd, cryptsetup, grub, openssh) | Watch | Security operations | Cheap early signal of what the next point release will fix (our note) |

## Debian packages, tools and commands named
- Debian point release — scheduled update of stable roughly every two to three months
- Debian security tracker (security-tracker data on Salsa) — CVE status per package, including no-dsa and postponed tags
- tracker.debian.org — per-package overview page, now shows pending security issues
- BTS (Debian bug tracking system) — where debdiffs and intent are posted
- proposed-updates — archive where stable fixes wait for the next point release
- buster-security / stable-security — the security archive for urgent fixes
- quilt — patch manager used to backport fixes
- debdiff — diff between two package versions, sent for review
- Developers Reference (devref) — Debian's procedures manual
- UDD (Ultimate Debian Database) — named as a source of to-do lists (heard as "umd", UNCERTAIN)
- certbot — example of a non-security point-release update
- LTS / ELTS — longer support programmes for old releases, where the speaker writes CVE patches
- SRMs (Stable Release Managers) — the team that prepares point releases
- FTP masters / NEW queue — the team and queue that review new packages

## Open questions and things to verify
- Given in 2021 about buster (Debian 10); the 358-package count is from then and says nothing about trixie today.
- The talk says point releases come every two to three months; actual cadence varies (our note: check the trixie point release dates).
- He describes stable fixes going to proposed-updates; the exact path into trixie-updates and when it is visible on snapshot.debian.org was not covered (our note: our pick-snapshot handles an empty trixie-updates).
- The UDD reference ("umd") and the FTP-trainee details are partly unclear in the transcript (UNCERTAIN).
- Not discussed: how LTS/ELTS change this after a release leaves regular support, which matters for how long we can stay on trixie.
- The talk does not say how point releases are announced or how to get notified; for us, the debian-announce list or the release notes would be the trigger (our note).
- Not covered: whether point releases can change behaviour in ways that break a read-only image (e.g. new config file versions); our QEMU boot battery should run on every snapshot bump anyway (our note).
- The speaker's handle and email are given in the talk but are not needed here.
- How long a no-dsa CVE usually waits before a fix lands is not stated; useful to measure from our own VEX reports over time (our note).
- He mentions the NEW queue being nearly empty at one point; that is a 2021 snapshot only.

## One line from the talk
"There are more than 20,000 CVEs in a year."
