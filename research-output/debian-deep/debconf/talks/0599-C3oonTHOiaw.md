<!-- SPDX-License-Identifier: Apache-2.0 -->
# Salsa CI - how to automate Debian packages (Telugu)

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=C3oonTHOiaw |
| Event and speaker | Mini DebConf India (2021, from the archive listing); speaker name not reliably stated in the talk (the intro is garbled) |
| Length | 20 minutes |
| Area | test |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — the transcript is mostly garbled; only a thin outline of Salsa CI survives |

## The answer first
The talk is given in Telugu, and the speech-to-text output is mostly nonsense (long loops of repeated phrases). Only a few lines can be trusted. It gives OneMind almost nothing it can act on. Do not rely on this file for details.

## What the talk says
- The title says it teaches, in Telugu, how to automate Debian packages with Salsa CI. Language: Telugu (the transcript tagged it English, wrongly).
- [01:34] It starts with a short look at what Debian packaging is. The text here is too garbled to quote any detail.
- [05:54] It points at GitLab. Salsa is Debian's GitLab site, and CI (continuous integration) means every commit starts an automatic pipeline of checks.
- [06:36] The pipeline has three stages: provisioning (prepare the source package), building (build the .deb), and testing. UNCERTAIN: the exact test tools were not audible.
- [08:18] A YAML file in the package repo switches the pipeline on. The talk shows it on screen, but the file name and contents are lost in the loops.
- [15:28] It mentions the Debian wiki as the place to read more. UNCERTAIN.
- [10:44] to [19:56] Mostly a question and answer session; no usable content could be recovered.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Read a better Salsa CI talk instead | Not for us | CI for our own .deb packages | This transcript is too damaged to learn from. (our note) Debian's Salsa CI pipeline project is a real thing worth a look when we package our own .debs, but use its own docs. |

## Debian packages, tools and commands named
- Salsa CI (Debian's GitLab based package pipeline)
- GitLab CI (a YAML file starts the pipeline)

## One line from the talk
None usable; the transcript is too garbled to quote.
