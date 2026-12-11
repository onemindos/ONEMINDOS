<!-- SPDX-License-Identifier: Apache-2.0 -->
# Laniakea - An approach at making building Debian derivatives easy

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=IIWx7RM5mWs |
| Event and speaker | DebConf17, per the archive link in the transcript header (blends track, per a question from the room). The speaker does not say his name; he says he made the Tanglu derivative and helps Purism with PureOS. |
| Length | 22 minutes |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — lowered from 3: an honest 2017 list of what a full-rebuild derivative costs; it only confirms our "small add-on repo, no full rebuild" choice, and the tool itself is not for us |

## The answer first

This talk is a field report from someone who rebuilt all of Debian as his own distribution (Tanglu), found it very hard, and started a tool (Laniakea) to glue the pieces together. The tool was early-stage in 2017 and he said anyone with existing infrastructure should wait.

For OneMind the value is the warning list: a full rebuild needs a build farm, package-migration tooling, transition tracking and many hand-tuned cron jobs, and a derivative team of about four people finds it hard to run all of it. The single most useful thing: keep our plan of taking Debian's binary packages as they are (pinned snapshot) plus one small signed repo for our own packages, and add an automatic installability check and an image test (openQA-style) to it.

## What the talk says

- [00:14] Tanglu started in 2013 to show a Debian-based system built around systemd (the service manager) during the init-system argument, with timed releases and a desktop focus. It tried to copy Debian's own infrastructure closely.
- [02:00] What a derivative (a distribution built on Debian) needs: repository management (dak, the Debian archive kit), a build system, transition tracking (rebuilding packages in the right order when a library changes), britney (the tool that moves packages from unstable into testing), syncing and merging with Debian, ISO building, bug tracking, a wiki and app metadata for software centres.
- [03:07] Tanglu rebuilt about 28,000 source packages on two architectures. Debian's own build daemon system (probably wanna-build/buildd, heard as "one build", UNCERTAIN) was nearly impossible to set up outside Debian.
- [03:46] The Open Build Service (openSUSE's build farm, OBS) was not an option then because it wants to own repository management too. He notes Collabora later did much work to make OBS fit Debian.
- [04:12] They tried Jenkins with 28,000 jobs; the config grew to roughly a gigabyte and a restart took about 40 minutes. Jenkins is fine for CI, not for mass package builds. They moved to debile (heard as "Debal"), a build system by Paul Tagliamonte, plus custom glue.
- [05:05] Debian's infrastructure runs on timed cron jobs, so one upload passes through many steps with waits between them. Reordering crons only softens this.
- [05:52] How the tools fit together is not written down. Example: britney writes a text file that dak imports straight into its database to update testing; even archive admins he asked did not know this at first.
- [06:31] dak and britney have since become much easier to use, partly through Tanglu's work removing hard-coded "unstable" names.
- [06:53] Staffing: Debian has separate expert teams (release team for britney, FTP masters for dak). A small derivative must know and run everything, each tool with its own config, adjusted again for every release.
- [07:44] Earlier fixes: fedmsg (Fedora's message bus) and "Rapidumo", a set of Python glue scripts. They worked but were not great, and did not carry over to PureOS.
- [08:49] Laniakea's design: one central database holds all configuration; components talk only to it; humans step in as little as possible (an upload should trigger needed rebuilds automatically); a web interface with fine-grained permissions instead of SSH logins; native Flatpak and OSTree support planned.
- [10:36] It wraps existing tools: britney for migration ("Spears" module), germinate (builds meta packages from seed lists), and an installability checker (heard as "those", probably dose3, UNCERTAIN). It writes their config from the database, reads their results back and triggers them over ZeroMQ messages.
- [11:28] A job-runner pool runs long tasks (builds, images, git imports) over encrypted links, because some Tanglu builders sit in volunteers' basements. Package building was still work in progress.
- [13:16] Written mostly in the D language (heard as "deprogramming language", UNCERTAIN), some Python, with MongoDB at the time (he expected the database to change).
- [13:32] Future plans: finish package builds and transition tracking, use openQA (openSUSE's automated install and image testing) on final images, and package Laniakea for Debian. He advised existing derivatives to wait.
- [14:51] Q&A: for a package browser, use the packages.debian.org code short term (needs Apache, database regeneration). Partial derivatives work by mirroring Debian binaries without rebuilding, as PureOS did, though the installability-check module assumes a full repo. Use OBS if you only need builds plus basic repos; Laniakea for transition tracking and automatic rebuilds. Derivatives make sense for things Debian should not do, like systemd-first in 2013 or PureOS's fully free goal.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Do not rebuild Debian; use its binaries from pinned snapshot.debian.org | Take (we already do this) | Image build | The talk shows a full rebuild needs a build farm and teams we do not have. |
| Keep our own packages in one small signed repo (reprepro is our note, not named in the talk) | Take (already the plan in our native master plan) | Our .deb packages, kits | A partial derivative avoids dak, britney and transition tracking entirely. |
| Run an installability check (dose-debcheck, our note) on our repo plus the pinned snapshot in CI | Adapt | CI, package repo | The talk lists installability checks as core; it catches broken dependencies before an image is built. |
| Trigger repo and image steps from events (CI jobs), not timed cron jobs | Take | CI, release pipeline | The talk's cron-chain delays are exactly what to avoid. |
| Look at openQA for screen-level install tests on top of our QEMU batteries | Watch | Testing (T1-T5, installer) | The speaker planned it for checking that shipped images install and run. (our note: openQA is in Debian; verify effort first) |
| Use Laniakea or OBS | Not for us | Build system | Built for full-rebuild derivatives; far more than our small add-on repo needs. |

## Debian packages, tools and commands named

- dak — Debian archive kit, runs the package archive — Debian's own tool; talk says it is getting easier for derivatives.
- britney — moves packages from unstable to testing — used by Debian; talk calls it easy to use now.
- wanna-build / buildd — Debian's build daemon system (heard as "one build", UNCERTAIN) — Debian infrastructure, hard to set up elsewhere.
- Open Build Service (OBS) — openSUSE's build farm — talk says it is now packaged in Debian.
- Jenkins — CI server — not said.
- debile — distributed build system by Paul Tagliamonte (heard as "Debal", UNCERTAIN) — not said.
- germinate — makes meta packages from seed lists — not said.
- dose3 / dose-debcheck — installability checker (heard as "those", UNCERTAIN) — not said.
- fedmsg — Fedora message bus — not said.
- ZeroMQ — messaging library — not said.
- Flatpak, OSTree, Snappy — app and system image formats — not said.
- openQA — automated image and install testing from openSUSE — not said.
- packages.debian.org code ("packages" web app) — package browser — open source, runs under Apache.
- Laniakea — the speaker's tool — he was working on packaging it for Debian.

## Open questions and things to verify

- The talk is from 2017. Laniakea has moved on since (our note: PureOS uses it); check its current state before ruling it in or out.
- The installability tool name was misheard; dose3 is a guess. UNCERTAIN.
- Whether OBS for Debian is still maintained in Debian 13 is not covered (our note: verify).
- The talk gives no numbers on how much effort openQA takes for a small team; we should test that on our hardware lab before committing.
- The speaker is not named in the recording.

## One line from the talk

"Shell scripts are terrible", as he put it: they show something went wrong.
