<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Debian sponsoring process

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Pn6Br5ixKmM |
| Event and speaker | DebConf11 (from the archive link in the transcript header); led by David Bremner, with other developers speaking from the floor |
| Length | 44 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a 2011 discussion of how to make Debian's package sponsoring fairer and faster; nothing here changes what we build |

## The answer first
This is a discussion among Debian developers about why sponsoring is slow and uneven, and how a web tool could help. It gives OneMind little. The one transferable idea is automated quality checks on every submitted package before a human looks at it.

## What the talk says
- [01:48] Why sponsor at all? To train newcomers who cannot get upload rights without experience, to get useful software in, and sometimes simply to help friends. Sponsoring is seen as a mentoring chance, not just a favour.
- [06:33] Should newcomers be pushed into packaging teams? Opinions were positive but mixed: teams often share the same delays and uneven rules, and newcomers do not know which team to join.
- [09:40] The sponsored person's biggest pain is uncertainty: they cannot tell whether the request is progressing or being politely ignored. One sponsor solves this by asking for contact on IRC only.
- [12:03] Sponsors apply different standards. The room agreed this is partly unfair but unavoidable while sponsoring is done by individuals.
- [15:22] A dedicated "mentors team" was floated and met doubt: one speaker said Debian already has too many half-working teams and it is better to point people at working ones. [24:19] A rotating on-duty reviewer on IRC, as another project does, was suggested; reaction was lukewarm.
- [19:03] The new Debexpo site (a replacement for the old mentors site) shows automatic checks on each upload, such as lintian warnings and whether the packaging watch file is current. It does not build the package yet; adding a clean build check was proposed.
- [27:12] Ideas: email reminders telling uploaders what to do after some days; ask why they want the package in Debian; a public list of willing sponsors and their requirements.
- [33:32] Sponsors prefer applicants who plan to keep maintaining the package, because the archive is "not a dumping ground" and one-off packagers leave the sponsor with the work. [35:12] Repeat updaters should be nudged toward Debian Maintainer status.
- [31:46] A matching system: describe each package by traits (uses debhelper, has a watch file, lintian errors, native or not) and match it to what each sponsor will accept.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Run automatic quality checks (lintian, clean build in a chroot) on every .deb before a human reviews it | Adapt | Our own .debs, CI on GitHub Actions | The talk's best idea: machines reject early, humans see only checked work |
| Tell kit contributors exactly what happens next after they submit | Adapt | Market kits, signed add-on kits | Uncertainty after submission was the sponsored people's biggest complaint (applying it to kits is our note) |
| Debian sponsoring process itself | Not for us | none | We publish from our own repository and need no sponsor |

## Debian packages, tools and commands named
- lintian
- debhelper (heard as "dev helper")
- cdbs (heard as "CDBS")
- pbuilder
- debexpo (the site behind the mentors web page)
- the watch file (checked for new upstream releases)
- Gobby (shared notes)

## One line from the talk
"It's supposed to be an integrated and well-polished distribution."
