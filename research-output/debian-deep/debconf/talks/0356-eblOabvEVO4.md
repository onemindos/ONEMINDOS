<!-- SPDX-License-Identifier: Apache-2.0 -->
# Towards collective decision-making and maintenance in the Debian base system

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=eblOabvEVO4 |
| Event and speaker | Debian Reunion Hamburg 2023 (from the archive link in the transcript header). A discussion session led by three organisers (names heard as Jonathan, Helmut and "OSD"/"Olas D"; UNCERTAIN). |
| Length | 46 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a Debian-internal governance debate, little we can act on |

## The answer first
This is an open discussion, not a technical talk. It asks whether Debian needs a steering group for core packages. It ends with no decision. For OneMind it gives only a small hint: how slow cross-package changes are in Debian, which is why we should not count on Debian changing fast for us.

## What the talk says
- [01:30] The organisers say core packages (the base system) have strong individual maintainers, so system-wide changes cause friction. They note nobody has agreed what core means. They point to steering bodies in Fedora and Python, and an RFC process in PHP.
- [04:27] People ask whether such a group would clash with delegated teams. Answer: the Technical Committee only settles disputes after the fact, and Policy only writes down what is already done. A forward-looking group would set direction, like the old release goals.
- [07:33] Fear of flame wars stops people proposing changes. The non-free firmware change is given as an example that should have come years earlier.
- [14:11] Examples of stalled work: turning on link-time optimisation, more hardening flags (open bug reports for two or three years), and many packages still lacking systemd units years after the decision.
- [16:04] The reproducible-builds team filed over 3,000 patches in ten years and did about 300 NMUs (uploads by someone other than the maintainer); about 2,700 of the patches were taken by maintainers. The speaker says they will keep doing NMUs and maintainers who object should reply to the bug.
- [18:24] Ideas: make strong ownership opt-in, promote the shared "Debian" group on Salsa (Debian's git site), use the Debian janitor (a bot that proposes safe fixes), treat packages more like cattle than pets, with mass automated changes, and write down hidden package knowledge.
- [31:16] Some want an elected body with real power, others fear it. Another view: the DEP process (Debian Enhancement Proposals) lacks a way to decide when no consensus is reached; a team could pick a winner.
- [33:34] One start idea for the base system: make every maintainer of the transitively essential package set a co-maintainer of all of them. The proposer admits it is probably not a good idea, only a start.
- [42:18] Closing idea: vote on DEPs more often, perhaps with a lighter vote than a full general resolution.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Do not wait for Debian-wide changes (hardening flags, LTO); set them in our own build flags (our note) | Adapt | Image and .deb build | Talk shows such changes stay open for years |
| Write down "why this package is pinned" for every pin | Adapt | Snapshot pin list, docs/DECISIONS.md | Talk warns hidden knowledge is lost when one person leaves |
| Debian governance reform | Not for us | n/a | Internal to Debian |

## Debian packages, tools and commands named
- dpkg (hardening flags, user merge)
- systemd units vs init scripts
- Salsa (Debian group, collab-maint style)
- Debian janitor
- Debian Enhancement Proposals (DEP)
- low-threshold NMU list
- link-time optimisation (LTO), hardening flags
- autopkgtest (not run on binNMUs, as heard)

## One line from the talk
"Slowness is a feature."
