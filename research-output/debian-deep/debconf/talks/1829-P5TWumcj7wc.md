<!-- SPDX-License-Identifier: Apache-2.0 -->
# Managing 666 packages, or how to tame the beast

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=P5TWumcj7wc |
| Event and speaker | The archive link in the header names DebConf8 (2008). The speaker's name is not stated in the talk. |
| Length | 35 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a Perl team's 2008 dashboard tool; only the "one screen of what needs work" idea carries over |

## The answer first
The talk presents PET (Package Entropy Tracker), a tool that watches a team's packaging repository and shows on one page which packages need work. It gives OneMind little directly. The idea of a single "what is stale" view is useful once we ship many of our own packages and kits.

## What the talk says
- [00:56] A team with hundreds of packages cannot see which ones need a new upstream version, have bugs or are ready to upload, when the facts are spread over many Debian web pages.
- [03:50] Existing Debian pages show one package in detail, or all packages without filtering. They also do not know what is in the team's own repository, only what is in the archive.
- [05:01] Core idea: the team's version-control repository is the source of truth, not the maintainer email. Every commit triggers an update, so the report is near real-time.
- [05:56] PET only gathers data. Separate small scripts make the web page, RSS feed or text report, so others can restyle it without touching the logic.
- [08:58] It pulls from the Debian archive indexes, the bug tracker, the debian/watch files (to see new upstream releases), and the repository's changelog and tags.
- [12:52] Three habits make it work: use the changelog as a team note board, mark unfinished work with the "UNRELEASED" distribution (the captions garble the word, UNCERTAIN), and tag every upload.
- [16:26] The report sorts each package into one group only (new upstream, ready for upload, tagged but not in archive, release-critical bugs, work in progress). It shows only packages needing attention.
- [29:47] Q&A: the main difference from DDPO (the Debian developer's package overview) is that PET reports the state of the team's repository, not only the archive. The speaker agreed that merging the two would be a good idea.
- [27:24] Plans: drop the Subversion dependency so Git and others work, and add a report across many repositories. At [31:51] he says he may release his own watch-file checker as a replacement for uscan, which he calls hard to understand, plus a new watch-file format.
- [33:16] Setup takes about an hour, needs a commit hook and a cron job on the same server as the repository, and was not yet packaged in Debian. Around ten installations existed.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep an "UNRELEASED means not ready" habit in our own packages' changelogs | Adapt | Our own .deb packages | Cheap rule that stops half-done work reaching a release |
| Use debian/watch files so we learn when upstream releases | Adapt | Our own .deb packages, CVE scan gate | Early warning for new versions of what we ship (our note) |
| Run PET itself | Not for us | n/a | Perl, Subversion-bound, 2008; Debian now has newer tracker pages (our note) |

## Debian packages, tools and commands named
- PET (Package Entropy Tracker, UNCERTAIN spelling of the expansion)
- uscan and debian/watch files (devscripts), debian/changelog, debian/control
- Debian bug tracking system (BTS), DDPO (Debian Developer's Package Overview), QA package pages
- Subversion, cron, the "DM-Upload-Allowed" control field, popularity contest, buildd status pages

## One line from the talk
Not used; the talk gives no short quotable line worth copying.
