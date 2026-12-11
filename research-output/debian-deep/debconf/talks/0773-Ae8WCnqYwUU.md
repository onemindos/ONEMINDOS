<!-- SPDX-License-Identifier: Apache-2.0 -->
# Inclusion and development - the Meilix Internet kiosk

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Ae8WCnqYwUU |
| Event and speaker | DebConf19 (2019); speaker introduces himself as Tarun (surname not stated in the talk) |
| Length | 13 min |
| Area | desk |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a student project for custom live ISOs; the web-form-to-image idea is the only thing we can borrow |

## The answer first
Meilix is a small Debian-based live system for events, labs and kiosks. A web form builds a custom ISO and emails a download link. It gives OneMind little: we already have a reproducible image build, and the talk is about older tooling (Travis CI, Heroku, LXQt, SquashFS unpacking). It is mainly a reminder that non-technical people want to "fill in a form and get an image".

## What the talk says
- [00:46] Meilix is a Debian derivative (Ubuntu-style boot menu). The name means roughly "beautiful, loved" (the speaker's explanation).
- [01:18] Use cases: a conference laptop (light, no pop-ups, no sleep during slides) and a workshop with about a hundred PCs, where you build one ISO and put it on all of them instead of configuring each.
- [03:11] The project is "user-driven": each build is shaped by what the user needs, and only wanted packages are included.
- [03:35] A web form (Flask app on Heroku) asks for email, event name, home page, wallpaper. Later versions add distribution name, search engine, 32 or 64 bit, optional packages, logo and desktop file. The first versions used the LXQt desktop.
- [06:36] Behind the form: the inputs go to the Travis CI build service through its API. The built ISO is published as a GitHub release, and the link is emailed through SendGrid, in about 10 minutes.
- [08:06] Hard part: changing system files from a web form, since users cannot edit code. They also stress documenting as you code and running CI checks on every pull request.
- [09:11] Two ways to customise: build a fresh image with changes, or unpack an ISO with SquashFS, edit it and repack. Meilix uses the first.
- [12:00] The project runs under the FOSSASIA umbrella and has separate repositories for the OS, the web-form generator and the system-lock add-on.
- [09:46] Add-ons: a "system lock" that freezes the home folder at one point and restores it on reboot (for school labs), and a translator that turns yum or pacman commands into apt.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Idea of a form that triggers a CI image build and returns a link, for owner-specific installer images | Watch | Installer image and release pipeline | Our images must stay signed and reproducible, so any form would only pick options, not edit files (our note) |
| Home-folder reset on reboot for kiosk or lab boxes | Watch | Kiosk mode, read-only root | Our read-only root plus snapshots may already cover this (our note) |
| Package-manager command translation | Not for us | Desktop | Adds confusion; we want one clear tool (our note) |

## Debian packages, tools and commands named
- squashfs (SquashFS image unpacking and repacking)
- apt (and yum, pacman as the translated commands)
- LXQt desktop
- Travis CI, Heroku, Flask, SendGrid, GitHub releases (services, not Debian packages)

## One line from the talk
"Melix stands on the shoulder of giants."
