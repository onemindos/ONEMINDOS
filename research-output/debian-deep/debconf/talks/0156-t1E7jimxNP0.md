<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Installer Usability Tests - Take 2

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=t1E7jimxNP0 |
| Event and speaker | Speaker given as "Tassia", a Debian developer and teacher in Canada, with three co-authors named in the talk. The archive link in the transcript header points to DebConf24 (2024). |
| Length | 47 min |
| Area | inst |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — real evidence on what confuses first-time installers; we do not use Debian's installer |

## The answer first
A college team watched 21 volunteers install Debian twice, once with the classic Debian installer and once with Calamares (the graphical installer on the live image). Calamares was clearly easier and faster. OneMind has its own installer image, so the value is a checklist of confusing steps to avoid.

## What the talk says
- [01:50] Second round of a study. Round one (2023) found the download page painful, and the website was changed: the download is now one button that really downloads (28:20).
- [13:00] Last year half of each session went on preparing the USB stick, because the website told people to verify checksums and signatures. Those instructions were removed this year and the step got much easier.
- [22:27] The speaker puts the faster Calamares install down to how it is designed: the classic net install fetches packages from the internet while installing.
- [05:10] Volunteers came from the whole college, helped by posters and a laptop raffle. Ethics-board approval delayed the study to exam week. There were 21 testers, 5 observers, and 10 donated computers.
- [09:40] Method: testers spoke their thoughts aloud, tasks were timed, and help came in three levels (explanation, hint, step-by-step tutorial). Web search was allowed. Half installed with each tool first, to avoid order effects.
- [21:30] Results: the classic installer was rated harder and slower, with p-values under 0.05 (the speaker reads one as about 0.0003; transcript digits are unclear). Median install was about 56 minutes against 35 with Calamares (about 38 percent faster). Disk partitioning took five times longer in the classic installer.
- [23:50] With the classic installer, people with more Linux skill were faster. With Calamares, skill did not matter.
- [28:20] Pain points: finding the live image on the website (a "Try Debian Live" trap), writing a USB stick, "graphical install" versus "install", network setup, hostname and domain, partitioning, and network mirror questions. Translations were sometimes poor.
- [32:30] Advice: bold key words because people do not read paragraphs, ask only when there is no obvious default, put advanced options behind a button, show desktop previews, and offer pictures and video guides.
- [37:00] Limits: small, student-heavy sample, self-reported skill, some data errors. In the questions, a developer noted Calamares installs differ from the classic installer in installed packages.

## What OneMind should do with it
| Action | Verdict | Part of our OS | Why |
|---|---|---|---|
| Ask few questions in our installer: sensible defaults for disk, network, hostname, mirror; advanced screen on request | Take | Signed installer image, first-boot setup | Matches the strongest findings |
| (our note) Test our installer on non-technical volunteers, timing each step and logging help levels | Adapt | QEMU batteries (add human trials), recovery kit flow | Cheap, repeatable method; Zeus is the ideal first tester |
| Use plain words, not terms like "graphical install"; include a one-page "write the USB stick" guide | Take | Docs, installer boot menu | Two top pain points |
| (our note) Keep image signature checks, but make the installer or first-boot flow do them for the user instead of asking Zeus to type checksum commands | Adapt | Signed installer image, recovery kit | Verification steps were the biggest pain in round one |
| (our note) Consider Calamares as a base only if we ever need a desktop-style installer | Watch | Installer, kiosk mode | Debian's own tests favour it, but we have no need yet |

## Debian packages, tools and commands named
- debian-installer (netinst ISO)
- Calamares (Debian Live image)
- Debian Live (GNOME desktop)
- Python with SciPy stats (chi-square and Fisher exact tests, used by the team)
- Checksum and signature verification (removed from the download page instructions)

## One line from the talk
"Users don't read those paragraphs."
