<!-- SPDX-License-Identifier: Apache-2.0 -->
# Preferred Debian Packaging

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=z2YSX9eZuwc |
| Event and speaker | DebConf15 (2015, per the archive link); speaker not stated in the talk |
| Length | 21 |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a short, practical habit list for keeping our own .deb packages clean, traceable and signature-checked |

## The answer first
One packager shares his personal habits: keep everything in git (including upstream's full history), use git-buildpackage with debhelper, verify upstream release signatures automatically with uscan, manage Debian patches with gbp pq, keep files tidy with wrap-and-sort, and write a machine-readable copyright file.
For OneMind this is a ready-made style guide for our own packages.
The single most useful thing to do: for every upstream we package or pin, check its signed release (debian/upstream/signing-key.asc plus a watch file for .debs, or a signature check in our build), not only a checksum.

## What the talk says
- [00:00] The speaker calls it a personal talk: how he likes to package, so others can work with him, correct him, and ideally share their own habits on the Debian wiki. The content is also on a wiki page.
- [02:04] Revision control is his baseline. Debian work means looking after several versions at once (unstable plus stable), and much of it is cleanup and maintenance, so tracking changes per branch matters. He prefers git, and is happier when upstream uses git too.
- [03:28] He uses git-buildpackage (a tool for keeping Debian packaging in git) with debhelper (the standard helper scripts for building packages).
- [04:05] He keeps upstream source and tarballs in the same repo, so anyone can run debcheckout on a package name and get a tree they can work on and rebuild the tarball from.
- [04:49] He prefers upstreams that use git, tag releases and sign them. A signature ties the code he runs to what the upstream author meant to release; without it, anyone on the network path could alter the download.
- [06:06] How to check: you need not have met the upstream author; just pin the key that signs every release. Put a signature rule in debian/watch (read by uscan, which finds new upstream versions) and put the key in debian/upstream/signing-key.asc. uscan then fetches and verifies the signature for you.
- [08:10] Audience point: some upstreams sign a checksum file instead of the tarball. The speaker believes uscan could not handle that then and invites someone to add it.
- [08:50] Audience question on upstreams without git tags: he asks politely, names the exact commit, and gives the one command to tag it; signed tags (git tag -s) are even better.
- [10:29] He keeps upstream's full git history in his repo. Two benefits: he can cherry-pick an upstream fix before upstream releases it, and his own fixes apply cleanly upstream, which makes sending them back easy.
- [12:15] gbp pq (patch queue) turns the debian/patches stack (used by the "3.0 (quilt)" format, applied in the order of debian/patches/series) into a git branch. On a new upstream version you rebase that branch and git sorts out most small conflicts.
- [14:08] He tags every release and pushes tags quickly, so others can see where releases came from and fix his mistakes easily.
- [14:54] Habits: public repos (he used the shared collab-maint area), branch names that match releases (for example a branch called jessie), push when changes make sense even if not perfect, and commit messages that say why, not what.
- [16:43] He sends patches by git send-email, imports old history when adopting a package, runs wrap-and-sort so build-dependency lists are sorted one per line and diffs stay readable, and writes debian/copyright in the machine-readable DEP-5 format so licences can be scanned.
- [17:56] Feature branches for big changes.
- [18:10] Q&A: an audience member recommends cme (config-model editor), e.g. "cme fix dpkg-control", which also fixes Standards-Version and Vcs fields. gbp pq export writes commits back to debian/patches. A patch queue cannot simply be pulled by upstream, only cherry-picked. He closes by recommending gitk to visualise history.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Verify upstream signatures, not just checksums: debian/upstream/signing-key.asc and a pgpsigurlmangle rule in debian/watch for our .debs; signature or signed-tag checks for pinned upstream binaries (our note on option name) | Adapt | Our own .debs, versions.lock pins (k3s, NATS, RAUC and others) | We already pin tags and sha256 digests; a signature check proves who released it, which a checksum taken by us cannot |
| Write debian/copyright for every OneMind package in DEP-5 machine-readable form | Take | Licence tracking, SBOM | Lets our DFSG and AGPL checks read licences automatically, as the talk says archive scanners do |
| Use git-buildpackage plus debhelper, with gbp pq for any Debian patches we carry | Take | Our own .deb packages | Keeps patches as reviewable git commits and makes upstream rebases cheap |
| Run wrap-and-sort (or cme fix dpkg-control) in CI as a format check (our note) | Take | Packaging CI | Small, readable diffs in pull requests; easy reviews for an Opus-reviewed merge flow |
| Tag and sign every OneMind release (git tag -s), push tags promptly | Take | Release process | Traceability; fits our signed-release and key-ceremony plans |
| Commit messages that explain why | Take — house practice | All repos | Matches what reviewers need |
| Keep upstream full git history in packaging repos | Watch | Only if we package an upstream ourselves | Useful for cherry-picking fixes early; not needed while we use Debian's own packages |

## Debian packages, tools and commands named
- git-buildpackage (gbp, `gbp pq`, `gbp pq export`, patch queue rebase) — Debian packaging in git — Debian tool
- debhelper — standard package build helpers — Debian tool
- debcheckout — fetch a package's packaging repo by name — Debian tool (devscripts)
- uscan and debian/watch — find and fetch new upstream versions, verify signatures — Debian tool (devscripts)
- debian/upstream/signing-key.asc — where the upstream signing key goes
- "3.0 (quilt)" format, debian/patches/series — how Debian patch stacks are stored
- git tag -s, git send-email, gitk — git features and tools
- wrap-and-sort — tidies Debian control files — Debian tool (devscripts)
- DEP-5 — machine-readable debian/copyright format
- cme (config-model editor; the jessie package name was heard as "libconfig model", probably libconfig-model-perl, UNCERTAIN) — `cme fix dpkg-control` — said to be in unstable
- collab-maint — shared area for packaging repos (heard as "ColabMate", UNCERTAIN; Alioth is our note)

## Open questions and things to verify
- The talk is from 2015. Since then uscan has gained more signature options and Debian moved from Alioth to Salsa (our note); check current uscan docs for signed checksum files.
- The speaker never says his name in the transcript; do not attribute without checking the DebConf15 schedule.
- UNCERTAIN: the jessie package name for cme was heard as "libconfig model".
- For OneMind: which upstreams in our pins publish signatures or signed tags, and could our build verify them offline with stored keys?
- The wiki page he mentions is not named in the transcript.
- The speaker rushed through the last habits for time, so some were only listed, not explained.
- Whether keeping upstream tarballs inside git (his preference) conflicts with our repo size limits; pristine-tar is the usual gbp way (our note).
- Who on our side owns the upstream signing keys we would pin, and how a key change is reviewed (our note).

## One line from the talk
Your commit message "should say why you made the change."
