<!-- SPDX-License-Identifier: Apache-2.0 -->
# Healthy CDDs

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=naAf-qMYBkU |
| Event and speaker | DebConf8 in Mar del Plata (2008). Speaker: Andreas Tille (introduced as Andrea Stille in the captions). |
| Length | 46 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a health check for Debian sub-projects; one useful idea (the "bus factor") and a clear rule to build inside Debian, not beside it |

## The answer first
A CDD ("Custom Debian Distribution") is a Debian sub-project that serves one field of users, such as medicine, schools or lawyers. The talk asks how to tell a healthy one from a dying one. For OneMind the main takeaways are: stay as close to plain Debian as possible, and never depend on one person.

## What the talk says
- [04:19] The CDD idea began in 2000 (a children's games set) and the name was agreed at DebConf3 in Oslo to split user-oriented projects from technical ones. The speaker dislikes the name because it sounds like a fork.
- [06:16] The goal is the opposite of a fork: integrate as much as possible into Debian itself so maintenance stays small, and keep the install medium close to plain Debian.
- [09:20] Some groups only package software. The speaker says a real distribution also needs contact with users and a framework people want, not just packages in the archive.
- [10:38] Hard-to-use health measures: user counts (the popularity-contest survey is skewed for special users, and a meta-package, an empty package that only pulls others in, shows installs, not use), mailing-list subscribers (they stay even when nobody posts), and post counts (spam, robots and commit mails add noise).
- [17:47] A better measure: how the dependency list of each meta-package grows over time, read from old archive snapshots. Few CDDs used meta-packages then, so it is hard to compare.
- [24:30] The best measure found: who the top ten posters are each year. The "run over by a bus" factor asks if the list would die if the main person vanished. Debian Med and Debian Edu had two or more strong people and a user voice, so they were healthy.
- [31:14] Dying projects: Junior (founder moved on), Lex, Non-profit, Enterprise, Desktop. Typical signs are one poster, endless debates on language choices (Python versus Perl) instead of user needs, and a leader who left.
- [42:20] A tool called SimpleCDD builds something that lives outside Debian; the speaker calls its use of the CDD name a misreading of what a CDD should be.
- [43:43] Conclusion: most CDDs hang on one person, and two or three active people are needed. Better coordination between CDDs is needed too.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep OneMind a thin layer on Debian (packages, config) instead of a fork of Debian parts | Take | Whole image, house rule "Debian native first" | The talk shows forks cost endless upkeep |
| Track a "bus factor": at least two people who can run the key ceremony, release signing and image build | Adapt (our note) | Release process, YubiKey ceremony, update-signing | Single-person dependency is the main failure the talk found |
| Use meta-packages to define the box roles (hub, worker, leaf) and watch their dependency lists | Adapt (our note) | Our own .deb packages, role images | Same technique the talk uses to define a distribution |
| Copy the community-health statistics | Not for us | none | A mailing-list analysis for volunteer projects |

## Debian packages, tools and commands named
- meta-packages (empty packages that depend on a set)
- popularity-contest (popcon)
- snapshot.debian.org (old archive snapshots; spoken as ".net", UNCERTAIN)
- "task pages" (web pages for CDDs that the speaker showed in an earlier talk; not described here)
- debian-installer
- SimpleCDD (tool that builds a CDD outside Debian)
- Debian Med, Debian Edu, Debian Junior, Debian GIS, Debian Chem, Debian Accessibility

## One line from the talk
"We want to make a system as much integrated as possible in Debian."
