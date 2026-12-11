<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian Experience & Outreachy Project: Improve yarn package manager integration with Debian

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=AhKVG5pV0p0 |
| Event and speaker | DebConf23 (from the archive link in the transcript header); two former Outreachy interns from Nigeria, who give their first names as Michael and Israel (internship May to August 2022) |
| Length | 35 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — an intern project report on a Node.js tool plugin; little for a Debian image, only a small idea about preferring Debian packages (score checked and kept) |

## The answer first
Two interns built a plugin for the Yarn package manager so a Node.js project takes its libraries from Debian's apt packages first and only falls back to the npm registry. It matters little for OneMind's base image. It matters a bit if we ship Node.js code in .deb packages.

## What the talk says
- [00:50] Outreachy is a three-month fellowship for people new to open source, run in two cohorts a year (May to August and December to March). The speakers say it is gentler for beginners than Google Summer of Code. In the questions they add that selection rests on work done in a one-month contribution period.
- [04:06] They learned Debian packaging and had to ask for sponsorship of their uploads, since they were not yet Debian Developers. They worked with mentors in the Debian JavaScript team.
- [05:36] Goal one: update Yarn in Debian. Debian still carries Yarn version 1, which upstream no longer maintains (called "Classic"). Upstream split version 2 and later (called "Berry") into a separate project; it supports plugins, which the second goal needed.
- [11:18] They did the update only indirectly, through Corepack, a small Node.js tool that fetches the package manager you ask for and runs it. Node.js plans to stop shipping npm and ship Corepack instead. Corepack was still waiting in the Debian new-package queue at that time. Building Yarn Berry from source, to replace and remove version 1, was still in progress.
- [14:20] Goal two: a Yarn plugin that satisfies a project's Node.js dependencies from Debian packages. Yarn works in three steps: resolve, fetch, link. The plugin changes resolve and fetch so it checks whether Debian has a package in the wanted version range, and otherwise uses the npm registry.
- [09:01] Debian's way of using Node.js libraries is to install them in a shared system folder and link them into a project by hand; the plugin does this fetching automatically. The plugin needs pkg-js-tools and a lookup tool for Debian's Node.js packages (name misheard, UNCERTAIN).
- [17:20] The plugin adds three commands: an apt-style add, an apt-style install, and a reset that removes the markers from package.json. A demo shows a library and its sub-libraries all coming from Debian, with a log line for each.
- [07:20] The speakers argue Debian packages are tested and maintained more carefully than registry packages, and that Debian packaging gets less tedious this way.
- [26:12] Still to do: speed (it is slow), packaging the plugin for Debian (it had to be built by hand), and making it opt-in so users can switch it off.
- [28:23] After the internship they helped start a Debian community in Nigeria with fortnightly meetings and packaging work.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| If our Go daemon, Python gateway or UI ever needs Node.js libraries, take them from Debian packages first, not from npm at build time | Adapt | Image build, SBOM, CVE scan gate | The talk argues Debian-packaged libraries get more testing than registry ones; the fit with our house rule, the SBOM and Trivy is (our note) |
| Watch whether the plugin and Yarn 2+ land in Debian 13 or later | Watch | Our own .deb packages (any JavaScript front end) | The plugin was not packaged yet in this talk, so we cannot rely on it |
| Outreachy and sponsorship stories | Not for us | none | Community news, no build lesson |

## Debian packages, tools and commands named
- apt (to satisfy Node.js libraries)
- yarn (Classic 1.x in Debian; Berry 2+ upstream), corepack, npm, pnpm
- nodejs, node-express (a Debian package of the Express web framework)
- pkg-js-tools (Debian JavaScript team helper) and a node path lookup tool (UNCERTAIN: name misheard)
- Debian JavaScript team, FTP masters, Salsa (Debian's GitLab)

## One line from the talk
"Debian package testing is more robust than NPM."
