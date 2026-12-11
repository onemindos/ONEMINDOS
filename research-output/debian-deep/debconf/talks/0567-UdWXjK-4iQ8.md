<!-- SPDX-License-Identifier: Apache-2.0 -->
# pristine-lfs: a robust replacement for pristine-tar

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=UdWXjK-4iQ8 |
| Event and speaker | MiniDebConf India 2021 (named in the archive link of the header). Speaker introduced as a Debian developer working for Collabora; first name given as Andrey, surname garbled (UNCERTAIN) |
| Length | 35 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good background on keeping upstream source archives safe in git, but we do not keep Debian source in git workflows yet |

## The answer first
The talk explains why pristine-tar (a tool that rebuilds an upstream source archive from git) is fragile, and offers pristine-lfs, which simply stores the original archive as a large file in git. For OneMind it is mostly background. It does match our need to prove which exact source went into an image.

## What the talk says
- [00:57] Context: the speaker's company built a Debian-based system for embedded devices (called Apertis, about 2000 source packages in 2018, built for amd64, arm64 and armhf). In 2019 it moved to follow Debian directly, to stop being a derivative of a derivative, and imported every package into git [01:53], using the "DEP-14" branch layout [06:50], a standard naming scheme for packaging branches. GitLab CI then ran on every package, mainly to check it builds and for licence compliance [03:08].
- [05:00] Their old build service showed poor history and poor review for Debian source packages, because it could not look inside the packed archives. Git fixed that.
- [07:30] They wanted to keep the original upstream archive for a paper trail: proof the source was not changed, easier reproducibility, and a way to see local changes against Debian.
- [09:00] pristine-tar failed on some archives. It has to recreate byte-for-byte every tar and compressor output ever used, and it ships old compressor copies to do so (nicknamed the "Frankenstein compressor"). xz is the worst, since output can differ between runs.
- [12:00] pristine-lfs uses Git LFS (large file storage) instead. The archive is stored as is, and git only holds a small "pointer" file with its hash and size. GitLab (so Debian's Salsa) already supports it.
- [13:12] It is written in Python, mostly option-compatible with pristine-tar, tested two years in production. At [18:00] it adds a command to import everything named in a .dsc file, and a way to pick the right archive from the changelog version.
- [19:45] The same-checksum trick: after a source package is built once, they commit the generated archives back to a branch, so other releases reuse identical files instead of rebuilding with different checksums.
- [23:20] Trade-offs: needs an LFS-capable server, and does not work fully offline since archives must be downloaded first. No git-buildpackage integration yet. In the Q&A: migrate new archives only, or re-import old ones from snapshot.debian.org with a short script.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Store upstream source archives as-is with a hash, never rebuild them | Adapt | Reproducible image build, SBOM, our own .deb packages | The talk gives this as its paper-trail reason; applying it to image builds is our note |
| Pull original source archives from snapshot.debian.org when needed | Take | Pinned snapshot builds | (our note) A Q&A voice suggested pulling tarballs from "snapshots" so they match what was sent to the archive; we already pin to snapshot.debian.org |
| Adopt pristine-lfs for our own packages | Watch | Our .deb packages | Only worth it if we keep packaging in git with Salsa-like tooling |

## Debian packages, tools and commands named
- pristine-tar, pristine-lfs, git-lfs, git-buildpackage (an integration was planned but not written)
- DEP-14 branch scheme, .dsc files, snapshot.debian.org
- Salsa and GitLab CI, Open Build Service, xz, gzip, bzip2

## One line from the talk
"The protocol is quite simple and can be easily re-implemented."
