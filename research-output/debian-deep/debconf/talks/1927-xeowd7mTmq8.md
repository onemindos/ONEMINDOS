<!-- SPDX-License-Identifier: Apache-2.0 -->
# dak future direction BOF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=xeowd7mTmq8 |
| Event and speaker | DebConf7 (2007) per the archive path in the transcript header; led by a speaker who introduces himself as Anthony (AJ), an FTP master, with many voices from the room |
| Length | 103 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a feature brainstorm for the Debian archive software (dak); we only consume the archive, we do not run one |

## The answer first
A birds-of-a-feather (open discussion) session on what to add to dak, the program that runs the Debian archive. It is very specific to Debian's own infrastructure and gives OneMind almost nothing to act on. Small items touch us: old source retention, code names instead of "stable", and why weak checksums matter.

## What the talk says
- [03:20] Wish list for the upload queue: stop library packages whose symbols changed from sliding through, catch empty or wrongly renamed packages, and stop "by hand" items (such as installer pieces) waiting on a person.
- [11:50] Should release managers be able to block uploads for a few days during a big library transition? Mixed views: some call it a power grab, others see it as a useful pause; experimental is the suggested place to work meanwhile.
- [22:22] Archive runs happen every 12 hours. Wish for more frequent runs, but mirror pushes can break things, and the testing-migration tool takes hours, so two to four a day is the realistic range [27:54].
- [32:11] "Staging areas": separate temporary suites for a big transition (GNOME, KDE, Python), merged one at a time into unstable. Hard parts are version naming [37:56], separate builders [40:32], and merge order [48:30].
- [51:40] Idea: when a source builds both architecture-independent and per-architecture packages, keep the old version visible until every architecture has built the new one.
- [62:51] Idea: run automatic checks at upload time and reject at once rather than filing bugs weeks later; the rebuild test of the whole archive takes about 8 hours.
- [74:11] A "morgue" holds old sources and recent old binaries. Making it public (sources from the last five years) would help GPLv3 source offers and let derivatives skip re-hosting everything. Snapshot.debian.org is mentioned as having been unavailable at times (heard as "taught", UNCERTAIN).
- [78:35] The .changes file still carries only MD5 hashes, the only check that uploaded files are the signed ones; a broken MD5 would let someone reuse a valid signature on a swapped package. Options: add new hash fields, update the tools first, then allow SHA-based uploads.
- [93:38] Proposal to use release code names for stable and oldstable in the archive and build config, to avoid roll-over work at each release.
- [100:15] Building in a clean chroot with pbuilder, kept up to date, is argued to be cleaner than the build daemons' environment, which skip some clean-up for speed.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep our own mirror or cache of every pinned source package we ship, not only snapshot.debian.org | Adapt | Reproducible image build, licence tracking | The talk notes snapshot.debian.org was unavailable at times and source retention was a legal and practical worry; the mirror idea is our note |
| Use code names (trixie), never "stable", in sources and pins | Take | Pinned apt sources | Debian's stated reason: code names avoid roll-over work at release; the pin advice is our note |
| Nothing on dak, staging suites or migration rules | Not for us | n/a | We do not run an archive |

## Debian packages, tools and commands named
- dak (Debian archive kit), dak ls, dak new queue, britney (testing migration, heard as "Brittany"), wanna-build, buildd
- dpkg-source, dpkg-genchanges, dh_makeshlibs (heard as "DHMixlips", UNCERTAIN) and symbols files, devscripts, pbuilder
- snapshot.debian.org, debian-installer udebs, experimental suite, a version-control repo for dak code (Bazaar or Mercurial, UNCERTAIN)

## One line from the talk
"Keying on contents of changelogs is a bad taste."
