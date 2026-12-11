<!-- SPDX-License-Identifier: Apache-2.0 -->
# PPAs - what's next?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=MULbVLDs_sc |
| Event and speaker | DebConf15 (2015, from the archive path). A BoF (open discussion) introduced by a speaker named Neil, then handed to members of the Debian FTP master team and the wanna-build team (not named in the talk) |
| Length | 44 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: a 2015 status meeting on a Debian archive feature we do not depend on; only its generic repository rules (one version one file, key lists, separate builders) carry over, and that mapping is our note |

## The answer first
In 2015 Debian planned its own "PPAs" (personal package archives, nicknamed "bikesheds" in the room): small extra repositories that developers can create on top of a normal Debian release. The talk is a status meeting, not a finished feature. Its value for OneMind is the design rules that came out of it: one version number must always mean one exact file, each repository has a named owner and a list of keys allowed to upload, less-trusted packages are built on separate machines, and old repositories expire. We should apply exactly these rules to our signed kits and offline packs.

## What the talk says
- [00:49] The idea dates back to DebConf11; a 2013 announcement promised them that year; by 2015 they were still not live.
- [01:49] Purpose: make it easy to build and publish packages without uploading to unstable or experimental, keep the main archive consistent, and limit Debian's legal risk.
- [02:52] They are not the same as Ubuntu PPAs. The room jokingly renames them "bikesheds".
- [03:57] Two kinds were planned. "PPA main" is like a private experimental suite, built against any Debian suite, held to full archive rules including NEW review (Debian's licence and quality check). "PPA ext" sits outside the archive, skips NEW, and its creator accepts terms of service and takes legal responsibility for the content.
- [05:13] Only Debian Developers (maybe Debian Maintainers too) can upload. The work is done by FTP masters, wanna-build (the build scheduler) and DSA (Debian system administration).
- [06:27] Status from the FTP team: dak (the archive software) can already hold many archives with their own suites. Missing: a command interface, likely signed command files uploaded with dput or dcut, to create a PPA from a base suite with a package list and allowed key fingerprints, copy results back into the base suite after version checks, and remove it. The tool is Python.
- [09:27] Build side: the build daemons already use a base chroot plus extra sources-list lines (as for backports and experimental), so most pieces exist. They want one or two real test archives first; wanna-build is Perl.
- [11:53] Another need: rebuild index files only for archives that changed, since rebuilding all would be too slow with many PPAs.
- [12:38] A PPA can be based on any suite, including stable or oldstable, so a developer can make private backports. PPAs stacked on PPAs are possible in theory, but apt's choice between many sources gets hard.
- [14:13] PPAs would not go to the public mirrors, which already carry over 1.5 TB. Following the base suite's new uploads could be an option per PPA.
- [17:06] PPAs would expire after a set time or after a period of no use, with a warning, because space is limited. [23:25] PPAs based on a suite that moves to the archive would go too.
- [18:01] Versions: dak refuses the same version uploaded twice to different places; one file name must always mean identical content so files can be copied into the main archive. Putting the PPA name inside the version was floated [25:28], most likely for the external kind [26:14], and not decided.
- [19:10] Snapshot (the snapshot.debian.org history service) could also hold PPAs.
- [20:17] Security worry from the floor: a stolen key could upload a malicious package that takes over a shared build daemon and taints packages bound for unstable. Throwaway build VMs would help but were not in use. The FTP team answer: PPA main takes only already-checked uploads from known keys, and PPA ext would never touch the normal build network.
- [26:27] Backports would stay: one central, security-watched repo that users enable with one flag beats many personal ones; handing a PPA to a new owner should not force users to change sources lists.
- [31:19] Ownership: the creator is the master and can add uploader fingerprints, possibly several masters. [32:24] Names would start with "ppa-" plus a free suffix. [39:12] PPA main would be signed with the archive key or, worst case, a dedicated PPA key; the PPA ext key was undecided, probably a new one.
- [30:08] A PPA would behave like experimental: it holds only the packages pushed to it, not a copy of the whole base suite. [41:23] Many packages would be built and never used, a known side effect; build capacity was flagged as a worry [20:08].
- [36:13] Caution from the floor: do not split the archive so much that people stop pushing work back into main. Expected uses: preparing library transitions safely, and longer-running backports. The timeline remained "pretty soon now".

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Enforce "one version, one exact file" in our kit and pack repository; reject a re-upload of an existing version with different bytes | Take | Kits, offline packs, TUF metadata | The talk's core rule; TUF hashes back it up, but the publish step should refuse reuse outright (our note) |
| Give every kit channel a named owner and an explicit list of signing keys allowed to publish to it | Take | Kit repository, key ceremony | Mirrors the PPA fingerprint list; limits damage from one stolen key |
| Build third-party or community kits on separate, throwaway builders, never on the runners that build the base image | Adapt | CI, self-hosted runners | The talk's stolen-key scenario: a poisoned package can take over a shared builder |
| Use a separate signing key for community or external kits than for the base image and official kits | Adapt | Signing, TUF roles | The talk leaned toward a new key for the external kind but did not decide; TUF delegations fit this (our note) |
| Expire unused or test channels automatically, and retire packs tied to an OS version we no longer support | Adapt | Kit repository, Market | Same as PPAs going away with their base suite; keeps storage and attack surface small |
| Keep one obvious "official" add-on channel users enable in one step, rather than many personal ones | Take | Market UX | The backports argument: simpler for non-technical owners |
| Do not attempt Debian-hosted PPAs as a dependency | Watch (our note: check whether Debian ever shipped this) | Image build | We build from pinned snapshot.debian.org packages already |

## Debian packages, tools and commands named
- dak — Debian archive kit, the software running the archive — Debian infrastructure.
- wanna-build and buildd — build scheduling and build daemons — Debian infrastructure.
- dput, dcut — upload and archive-command tools — Debian tools (dcut heard as "D-cut").
- aptitude — package manager mentioned for choosing between sources — Debian package.
- snapshot.debian.org — historical archive service — Debian service.
- BTS and tracker.debian.org — bug tracker and package tracker — Debian services.
- dgit — Git-based upload tool; a participant said support for dgit push should be straightforward to add — Debian tool.
- backports — official repo of newer packages for stable — Debian suite.
- people.debian.org — developer web space, mentioned as today's ad hoc place — Debian service.

## Open questions and things to verify
- Speaker names are partial: only "Neil" and a 2013 post by "Jörg" are named; the FTP master and wanna-build speakers are not named.
- The talk is from 2015. Whether Debian ever launched PPAs or "bikesheds" in this form is not stated here (our note: verify before referring to them as available).
- The data archive and the new debug archive were mentioned as test cases; their later state is not covered.
- Versioning rules for PPA ext were left undecided in the room.
- A few words were garbled, for example "Duck" (dak) and "Wunderbuild" (wanna-build); a phrase about the base suite being "Swedish ready" is unclear (UNCERTAIN).
- (our note) How does our TUF setup handle a channel being retired: do boxes get a clear message, or silent failure?
- (our note) Should community kits carry the channel name in their version string, as floated for PPA ext, so files never clash?
- The idea of PPAs that follow their base suite automatically versus freezing it was left as an option, not decided.
- Build capacity for many PPAs was flagged as a real cost; no numbers were given.
- Whether binary packages with the same name from a different source (the cross-compiler case) would be allowed in PPA main was answered only in outline.

## One line from the talk
"We cannot keep them forever. We don't have the space for it."
