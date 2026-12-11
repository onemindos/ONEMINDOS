<!-- SPDX-License-Identifier: Apache-2.0 -->
# Using debusine to automate your QA

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=fJmq6hlvLjE |
| Event and speaker | MiniDebConf Toulouse 2024; four people from the consultancy behind the project take the stage, one presents (names garbled in captions, UNCERTAIN) |
| Length | 40 min |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — shows a Debian-native build and QA service we could study; too young and large to adopt now |

## The answer first
Debusine is a Debian-made service that builds packages, runs QA checks (tests, lint) on many architectures, signs for Secure Boot with hardware key modules, and gates uploads on human approval. It fits our Debian-first rule for package QA and signing, but our own CI already works and Debusine has no apt repository feature yet. Watch it; do not adopt it now.

## What the talk says
- [01:27] Debusine is built as possible future Debian infrastructure, written by Debian developers at a company that runs Debian ELTS (extended long-term support). Most of this year's work is funded by the German Sovereign Tech Fund ([27:37]). It is open source (GPLv3, Django, developed on Salsa; [28:34]).
- [03:35] A public instance exists for Debian developers, with five amd64 and eight arm workers (they also do 32-bit builds). It was used for large archive rebuilds (Python 3.13 transition) and for Secure Boot signing in production at its sponsor.
- [06:38] Core ideas: artifacts (typed objects with metadata, stored by hash), work requests (one task, such as an sbuild build), and collections (grouped artifacts such as a suite or build environments).
- [09:45] Builds run on external workers with no database access, in sandboxes (unshare, containers, VMs). Build environments are themselves artifacts, made by debootstrap.
- [13:00] Workflows chain tasks: build on all architectures, then autopkgtest, lintian and piuparts. They are Python code on the server, not a custom language ([13:30]).
- [17:35] The demo ended by waiting for the developer to sign, then uploaded to Debian into the delayed queue (one day). A known bug at that point: it uploaded as soon as the source was signed, not after all checks passed ([19:00]).
- [22:50] Features this year: private workspaces for embargoed security fixes, Secure Boot signing with hardware key modules, human-review wait steps, a reverse-dependency autopkgtest workflow (coming). Keys for Secure Boot kernel and shim signing in the sponsor's ELTS work are kept in hardware key modules ([23:34]).
- [26:40] Plans: apt package repositories (not yet there), cloud workers and worker sizing by build cost ([24:44]), and more polish.
- [30:22] The speakers acknowledge overlap with tag2upload and say they are not trying to compete; they also acknowledge overlap with Salsa CI ([34:30]).
- [33:34] Cloud workers would come in trust tiers, for example Debian security uploads built only on official Debian machines. Debusine can also sign itself on a developer's behalf for non-Debian uses ([33:10]).

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Study its private-workspace and signing-with-HSM pattern for our YubiKey and update signing design | Adapt | Secure Boot and release signing | Matches our human-approval and key-in-hardware rules (our note) |
| Track Debusine until it has repositories and image tasks | Watch | Image build and CI | Speaker says image building from a repository is only a future idea |
| Keep GitHub Actions for now (our note) | Not for us | CI | The speakers call the web interface very alpha ([20:53]) and repositories are not built yet |

## Debian packages, tools and commands named
- debusine
- sbuild, debootstrap, unshare
- autopkgtest, lintian, piuparts, blhc, debdiff
- Salsa CI, tag2upload
- dput-style upload with a delayed queue
- Secure Boot shim and kernel signing, hardware security modules (HSM)

## One line from the talk
"We are building [Debusine] as some potential future infrastructure for Debian."
