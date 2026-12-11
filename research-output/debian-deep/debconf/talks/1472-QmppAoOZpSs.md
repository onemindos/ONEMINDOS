<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian derivatives BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=QmppAoOZpSs |
| Event and speaker | DebConf13 (per the archive link in the transcript header). Open discussion led by the person who started the Derivative Census; people from Ubuntu, Kali, Debian-based embedded and city-IT projects also speak. |
| Length | 47 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — useful background on how a derivative should treat Debian, but little that changes what we build |

## The answer first
OneMind is a Debian derivative. This talk is a room full of derivative makers explaining what keeps a derivative healthy: stay close to Debian, send your patches back, and watch how far you have drifted. It gives us a few habits, not a tool to adopt.

## What the talk says
- [03:00] Debian runs a few helpers for derivatives: a "front desk" for questions, written guidelines on how to be a good derivative, and the Derivative Census (a wiki list of about 30-40 derivatives).
- [04:30] The census feeds data back into Debian: a blog aggregator, and generated patch sets showing what each derivative changed against Debian packages, meant to appear on the package tracking page (PTS).
- [07:30] Ubuntu's rule: patches made to Debian packages should be offered back to Debian. One speaker recalls that most get taken; another remembers about a thousand Ubuntu patches left unapplied in the Debian bug tracker, and new packages stuck for years.
- [16:00] Derivatives use different Debian suites as their base (stable, testing, unstable, or a mix). Some in the room warn that testing is not truly "rolling" if few people care about it.
- [23:00] One embedded derivative spent ten years pushing its own changes back into Debian until almost nothing was left to carry. Changes that were hard to upstream were dropped.
- [26:00] A Raspberry Pi style case: a Debian "architecture" is really a binary interface (ABI), not a chip instruction set (ISA). Supporting a slightly different chip level would mean extra builds and work, so it was not done.
- [28:50] Even with a new architecture, the Raspberry Pi could not be fully supported in Debian: it cannot boot without non-free boot code, because the graphics processor is closed and runs first.
- [42:50] The Kali speaker says problems in tools such as live-build and the simple-CDD tools are found too late, because Debian itself does not exercise them until a derivative starts using them.
- [34:00] Patch-diff pages are made by matching each derivative package to its Debian source using snapshot.debian.org. The Kali speaker wants to run their own tracker to see which packages need merging from Debian.
- [40:00] Merging back is easy if the derivative follows unstable, and painful if it sits on old stable: patches are many versions behind and the derivative will not re-sync until the next release.
- [44:00] Idea: for each derivative, show how long ago each package was last merged from Debian, so maintainers can see who is falling behind.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep a short list of every place we differ from Debian (patched packages, own .debs) and review it each release | Adapt | Image build, own .deb packages | Small, tracked differences keep upgrades to the next Debian cheap, (our note: the room agreed on the general point, the list itself is our idea). |
| Offer fixes upstream to Debian when we patch a package | Watch | Own .deb packages | (our note) Cuts what we must carry; low priority while the image is small. |
| Do not copy the "one architecture per chip level" idea | Not for us | x86 and arm64 targets | (our note) We use Debian's stock architectures; our Pi 5 and Jetson work is board support, not a new architecture. |

## Debian packages, tools and commands named
- snapshot.debian.org (used to match derivative packages to Debian sources)
- Package Tracking System (PTS), Debian bug tracker (BTS), user tags
- Ultimate Debian Database (UDD)
- britney (migration reports, heard as "Brittany", UNCERTAIN)
- WNPP (adopt-a-package process), RFA (request for adopter)
- dpkg, apt (architecture and ABI discussion)
- live-build, simple-CDD (named as tools used by derivatives; speech-to-text for the second is UNCERTAIN)
- debdiff (heard as "devdiv")

## One line from the talk
"An architecture is an ABI. It is not an ISA." (the transcript writes ISO, ISA is clearly meant)
