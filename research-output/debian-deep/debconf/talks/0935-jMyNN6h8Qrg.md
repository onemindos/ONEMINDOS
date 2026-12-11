<!-- SPDX-License-Identifier: Apache-2.0 -->
# Delta upgrades revisited

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=jMyNN6h8Qrg |
| Event and speaker | DebConf18 (from the archive link in the transcript header, 2018). Speaker not stated in the talk; he mentions a plan to ship first in Ubuntu. |
| Length | 20 |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good ideas for smaller downloads, but it is per-package and we ship whole signed images |

## The answer first
The talk proposes a new "delta .deb": a normal .deb where each file is stored as a
difference against the old version, giving about 80% smaller upgrade downloads in one test.
OneMind does not upgrade packages on the box (read-only root, A/B image updates), so the
format itself is not for us. The useful ideas are: check the old content's fingerprint
before applying a delta, fall back to the full download when it does not match, and do not
ship a delta when it is nearly as big as the full file. Apply them when we add delta
updates to our RAUC image updates, which our roadmap lists as not done yet.

## What the talk says
- [00:07] Why deltas: less to download on slow or capped connections, and less load on mirrors (servers that copy Debian's archive).
- [00:44] The existing "debdelta" format has metadata, numbered patch files, a signature and a shell script. The script is the problem: it can do anything and cannot be checked as safe.
- [01:37] His new idea: a "delta deb" is an ordinary .deb whose data part holds per-file deltas instead of whole files. Configuration files are stored whole. A small change to dpkg (Debian's low-level installer) lets it be installed with a normal `dpkg -i`.
- [02:35] Each file delta uses a reworked bsdiff (a binary diff tool) format he calls ddelta. Plain bsdiff stores data at the end of the file and gzips it, which forces seeking and is slow.
- [03:28] ddelta puts each block's data right after its control header, so it can be read in one pass from a pipe. Unchanged bytes become zeros, and the whole .deb is then compressed with xz, zstd, gzip or bzip2.
- [05:40] Compared with bsdiff, making a ddelta needs about half the memory, and applying one needs constant memory. Only the old file needs random access; the new file is written straight through.
- [06:44] Safety: deltas only work if the files on disk are exactly what is expected. He proposes a "package ID": a hash over the list of files and their hashes. If it matches, fetch the delta; if not, fetch the full .deb. Checking the real files is optional.
- [07:56] A full index of all deltas would be as big as the normal package lists, so instead deltas get predictable names and apt just tries to download one. Progress simply jumps ahead when a delta is found.
- [09:14] Signing: per-delta GPG signatures would be slow, so he suggests a small "InRelease"-style list of hashes per source or binary package. Many small downloads are fine because mirrors already handle pipelining for pdiffs.
- [10:42] Numbers: updating a GNOME live image through stretch point releases fell from about 1165 MB to 240 MB, roughly 80% less. Across the whole archive his format needs about 60% of full size versus about 50% for debdelta.
- [12:23] Cost: each delta adds about 11% of the package size to the archive. Building all deltas took about 20 minutes per architecture on a 32-core cloud machine.
- [14:06] Q&A: it is a prototype. dpkg works roughly; nothing in apt yet; it needs dpkg maintainer acceptance. Target was the following April, probably in Ubuntu first.
- [15:50] Deltas do badly on already-compressed or non-reproducible files and on major upgrades like browsers; when a delta is over about 60% of the full size, drop it and send the full .deb.
- [16:43] Tested on stable only; for unstable it is unclear how many deltas to make. [17:55] Machines on different versions need different deltas, so full packages may be better there. [18:59] Generating deltas on demand would need a central server and break mirroring.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Do not use debdelta or delta debs on the box | Not for us | Update system | Root is read-only; packages are never upgraded in place, we ship whole RAUC bundles |
| When adding delta updates, use RAUC's own adaptive update (block-hash index) or casync chunking, not a home-made format | Adapt | RAUC A/B updates | Debian native first: RAUC already offers it (our note, verify on trixie's rauc version); "Delta updates" is still listed as open in our update roadmap |
| Verify the running slot's hash before applying any delta; fall back to the full bundle on mismatch | Take | RAUC, onemindd updater | The talk's "package ID" idea; a field box may have a damaged slot |
| Skip a delta when it is more than about 60% of the full size | Take | Release pipeline | Saves storage and build time for little gain, as the talk says |
| Keep images reproducible so deltas stay small | Take (we already build from pinned snapshots) | Image build | The talk says non-reproducible files make deltas worse |
| Keep deltas covered by the same signed metadata (TUF targets) as full bundles | Adapt | TUF, update channel | The talk's per-package hash list maps to our TUF targets file (our note) |

## Debian packages, tools and commands named
- debdelta — older Debian delta format and tool — in Debian (talk calls it the existing format)
- ddelta — the speaker's bsdiff variant — prototype, not in Debian per the talk
- bsdiff — binary diff tool — talk does not say if in Debian
- dpkg — Debian's low-level package installer — in Debian
- apt / aptitude — package managers — in Debian
- gpg — signing tool — in Debian
- xz, zstd, gzip, bzip2 — compression formats dpkg can use — talk says dpkg supports them
- pdiffs — incremental package-list downloads apt already uses — in Debian

## Open questions and things to verify
- Did delta debs ever ship in Ubuntu or Debian after 2018? The talk only gives a plan. (our note: verify)
- Does Debian 13's rauc package support adaptive updates and casync, and on which boards? Not checked.
- How big would a block-level delta be for our image when the root filesystem is compressed (squashfs/erofs)? Compressed data gives poor deltas, as the talk warns.
- The "60% vs 50%" archive-wide comparison: the speaker had not found the cause.
- The 11% archive growth figure and "15%" mentioned in Q&A differ; it is unclear which is right.
- The talk does not say how delta debs would deal with configuration files a user has changed beyond "store them whole".
- For offline "sneakernet" updates (USB disk), the talk suggests full packages are simpler when machines run different versions. That fits our offline packs: ship full bundles there. (our note)
- Who signs the per-package hash lists, and how they chain to the archive's main signature, is left open in the talk.
- Whether hard-disk boxes (old PCs) apply deltas slowly because of seeking: the speaker only guessed.

## One line from the talk
"the script could do anything"
