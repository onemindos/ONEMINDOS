<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian derivatives BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=5IjB_B-lGRc |
| Event and speaker | DebConf13 (from the archive link in the transcript header); a discussion session led by the organiser of the Debian derivatives census (first name given as "Paul"); speakers from Ubuntu, Kali, Emdebian and others take part |
| Length | 45 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — OneMind is a Debian derivative, but this 2013 talk is mostly community process; only the drift-tracking and stable-base lessons carry over (lowered from 3) |

## The answer first
This is an open discussion about how Debian and its derivatives (distributions built on Debian) work together. OneMind should treat itself as a derivative: keep the difference from Debian small, push fixes back, and track every patch we carry. The rest is mostly Debian community process.

## What the talk says
- [03:01] Debian runs several derivative-friendly efforts: a "front desk" for questions, written guidelines on being a good derivative, and a census wiki that lists 30 to 40 derivatives and which Debian release each is based on.
- [05:04] A planet blog feed for derivatives exists, and the speaker is generating patches from all derivatives against Debian source packages to show them on the Debian package tracking system. Nobody in the room read the feed [15:20].
- [07:56] Ubuntu has a rule to send its patches to Debian. Nobody has good numbers on how many are still unapplied; one memory is about a thousand waiting in the bug system. New packages that start in a derivative often get stuck for years.
- [12:00] Suggested route for such packages: file an "adopt" request in Debian so a maintainer takes over the existing packaging. Shared team work and joint sprints raise the chance.
- [15:53] Derivatives differ on the base: stable, testing or unstable. Ubuntu generally uses unstable; it tried testing during Debian freezes and mostly that did not work out for them [16:50].
- [40:24] A derivative on old stable is hard for Debian people to help, because its patches are many upstream versions behind and the derivative rarely re-syncs before the next stable release.
- [23:25] Emdebian stopped the parts that differed too much (a really small Debian was not worth the effort) and kept what could be automated and pushed back into Debian.
- [25:25] Raspbian case: the Raspberry Pi's older ARM variant fell between Debian's two ARM ports. Debian counts an architecture as an interface (ABI), not an instruction set. Booting the (original, 2013-era) Pi needs closed boot code [28:56].
- [34:04] The patch tool uses snapshot.debian.org and a diff to find which Debian source each derived package came from. Idea [35:47]: derivatives run their own tracking system, and a "how long since last merge from Debian" figure [44:00] works as a warning light.
- [30:58] The minimum CPU level is a real issue: Debian's 32-bit x86 build required a 586-class CPU while Ubuntu's required 686, and Debian never added a separate port for it. One idea was to mark in each package which CPU level it was built for.
- [42:52] Kali found bugs in live-build and simple-cdd (image-building tools) late, because Debian itself uses them little and so does not notice problems until a derivative does.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Publish a list of every package we patch or rebuild and its difference from Debian (our note) | Take | Our own .deb packages, SBOM, licence tracking | Gives the drift warning light the talk describes |
| Prefer Debian's own packaging; send fixes upstream to Debian when possible | Adapt | Debian-native-first rule | Smaller delta means cheaper updates and security fixes |
| Base on stable with pinned snapshots, and plan the next-release jump early (our note) | Adapt | Image build, next-major-release plan | Talk shows stable-based derivatives lag and are hard to merge |
| Test our image-building tools against Debian early, not just at release time | Adapt | Image build (mmdebstrap-style) | Kali's late discovery of image-tool bugs (our note) |
| Idea: a derivatives patch/diff view built on snapshot.debian.org | Watch | Reproducible build checks | Same archive we already pin to (our note) |

## Debian packages, tools and commands named
- snapshot.debian.org, package tracking system (PTS), UDD, bug tracker user tags
- debdiff, WNPP (adopt/orphan requests), proposed-migration (britney) reports
- live-build, simple-cdd
- dpkg, apt, Launchpad (Ubuntu)
- openjdk, bootchart (as examples)

## One line from the talk
"An architecture is an ABI. It is not an ISA."
