<!-- SPDX-License-Identifier: Apache-2.0 -->
# Why running a Blend?

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=dIWmmKU9TVM |
| Event and speaker | DebConf13 (per the archive link in the transcript header). Speaker is the lead of the medical Debian Pure Blend; the name is spoken near the end as Andreas (surname heard as "Tille", UNCERTAIN). |
| Length | 45 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — a clean model for shipping a themed bundle of Debian packages without forking Debian |

## The answer first
A "Debian Pure Blend" is a topic-focused slice of Debian (medical, science, education) delivered as meta-packages plus web pages that show what exists and what is missing. It is the Debian-native way to build something like OneMind's role bundles (hub, worker, leaf) and kits. The social lessons (sprints, mentoring) matter less for us.

## What the talk says
- [03:50] A blend is pure Debian, not a fork: a set of packages for one user group, so that someone asking which distribution suits their field gets the answer Debian. The medical blend is the example.
- [08:20] The name was argued over for years. "Custom Debian distribution" confused people into thinking it was a derivative, so the group settled on "Blend".
- [14:00] Blends are pitched as the least-work base for a company that wants to derive: take the prepared package sets and tooling, then add the local part. A bio-focused Ubuntu derivative already shares the blend's version control and sprints.
- [19:00] Meta-packages: one package whose only job is to depend on many others, so installing the one imaging package pulls in everything. The generator tool (name heard as Blendstaff, probably blends-dev, UNCERTAIN) came from the Debian Edu project and was being rewritten.
- [19:50] Task pages: auto-made web pages that list every package of a topic with screenshots, translation state and status. Green means in Debian, yellow means being packaged or not yet in Debian. Users can help by translating or adding screenshots.
- [23:00] All pages and meta-packages come from one shared "task file". If a listed package is not in Debian, its dependency is downgraded to a suggestion so the meta-package still installs.
- [24:40] Extra dashboards: bug pages per topic, a "thermometer" that compares versions in stable, testing and unstable, and citation info. They read the Ultimate Debian Database (UDD).
- [29:00] Community tricks: a one-month mentoring offer, sponsoring packages that fit a blend, and in-person sprints. The speaker says ten developers joined Debian because of the blend, and sprints visibly raised activity.
- [41:40] A blend install image is easy in principle: use Debian Live and add the blend's meta-packages. The speaker says nobody had done it yet, so no blend DVD existed.
- [42:40] A new blend can be started by copying an existing one and swapping the dependency names; a Python script then makes the task pages from the task file and UDD within minutes.
- [44:00] A task-selection entry for the installer (tasksel) was wanted so every blend could be picked at install time; an old request for it was closed as won't fix.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Define hub, worker and leaf as meta-packages (one .deb that only depends on the right packages) and keep the lists in one file | Take | Image build, own .deb packages | (our note) Debian-native, reproducible, and the image build can read the same list. |
| Look at the blends tooling and its generated task pages as a model for a Market "what is included" page | Watch | Market, kits | (our note) Generated, always-current package lists with status could inform our kit catalogue. |
| Use the "missing package becomes a suggestion" idea for optional kit parts | Adapt | Kits, offline packs | (our note) The talk describes the mechanism; applying it to kits is our idea. Lets a bundle install cleanly even when one piece is absent. |
| Mentoring and sprint advice | Not for us | n/a | We are a small team, not a volunteer project. |

## Debian packages, tools and commands named
- blends-dev (UNCERTAIN, heard as "Blendstaff"), meta-packages, task files
- tasksel (task selection menu in the installer)
- apt-get install with --install-suggests
- Ultimate Debian Database (UDD), debtags
- Debian Live (suggested as the way to make a blend DVD)
- Debian Edu, Debian Science, Debian Games, Debian Junior (other blends named)
- popcon (package usage statistics, heard as "popcorn")

## One line from the talk
"Debian Pure Blends is pure Debian."
