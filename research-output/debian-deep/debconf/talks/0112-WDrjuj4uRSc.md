<!-- SPDX-License-Identifier: Apache-2.0 -->
# Upgrading a thousand Debian hosts in less than an hour

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=WDrjuj4uRSc |
| Event and speaker | MiniDebConf Toulouse 2024 (from the archive file name). Two sysadmins from a server-management company heard as "Evelix" (UNCERTAIN, likely Evolix; the summary uses that spelling); names heard as "Gregory Colpin and LeCour" (UNCERTAIN, likely Grégory Colpart and Jérémy Lecour) |
| Length | 31 min |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — good habits for rolling updates out in waves; their apt-on-every-host method itself is not how our boxes update |

## The answer first
A small company keeps about 1,000 Debian servers patched with a few home-made shell scripts, a fixed weekly rhythm and humans watching every batch.
For OneMind the value is the operating habits, not the tools: freeze the exact change list early, try it on low-risk machines first, go in waves, watch monitoring closely during the window, and keep an emergency stop.
The single most useful thing: copy their "early wave on non-critical machines, two days before the big wave" rhythm into our staged rollout plan for RAUC bundles, and add a "watch closely" monitoring mode while a wave is going out.

## What the talk says
- [00:30] Evolix has run Debian servers for about 20 years and maintains roughly 1,000 of them. Their method is a few shell scripts improved bit by bit. The talk covers security and point-release updates only, not major release upgrades.
- [01:24] Their fleet spans Debian 6 to Debian 12. Stable and oldstable are over half. Very old hosts (6 to 8) will just be retired; 9 and 10 are being moved up or reinstalled.
- [02:14] They run an internal Debian mirror, their own public package repository, the official security and archive services, a mirror of the paid Extended LTS service from Freexian (heard as "Frixian"), and some third-party repositories (Elastic, Docker, PostgreSQL, hardware RAID tools).
- [04:09] Options they rejected: logging in to each server by hand (does not scale), unattended-upgrades (an automatic Debian update tool; too risky to run blindly), and fully automated Ansible runs (too disconnected to react fast). Their rule: a human must already be on the server when something goes wrong.
- [05:28] What they do automate: refreshing package lists, downloading packages, and safety checks such as free disk space before new kernels. LXC containers (lightweight system containers) on a host get the same treatment.
- [06:24] Real life is messy: third-party services that fail to restart, clients who must drain a server from a pool first, and ordering between servers (stop the app before the database). So clients are told in advance by email: which packages will change and which services will restart, and they can ask to hold a server.
- [07:40] A fixed weekly rhythm builds habits: Tuesday morning prepare and email; Tuesday afternoon about 200 to 250 non-critical servers (for example pre-production); Thursday evening the big wave of about 700 including the most critical; Friday morning 50 to 100 special cases (clients who want after-night-jobs timing, North American time zones). In practice one to three times a month, avoiding holidays.
- [09:27] The early wave pays off: in August a kernel regression showed up on the Tuesday group, so they paused before the big wave and waited for a fix.
- [11:12] The preparation script (called "listupgrade") runs on every server on Tuesday morning. It first reads a small central text file that switches updates on or off for the week and holds allow/deny lists of releases and packages. Off is the default; any error disables updates for that server that week.
- [12:30] To guarantee the list emailed to clients is exactly what gets installed, apt stores its package state in a custom location, and that saved state is reused at upgrade time. Packages are downloaded in advance. Start times were spread randomly between 6 and 10 a.m. because 1,000 hosts hitting one mirror at the same minute caused errors.
- [13:52] On upgrade day a script reads the weekly notification emails that each server sent to a dedicated mailbox and builds the batch lists from the host names; if a client wants a server held back, the matching message is simply deleted from that mailbox. They drive 18 servers per window with a terminal multiplexer: ClusterSSH (one window per server, one shared input) or xpanes (tmux-based, one window with many panes). Up to eight batches are launched back to back, then they pause, check monitoring and fix issues; in five years they stopped a session completely once or twice.
- [18:35] During the window monitoring runs in a special mode: checks more often, and alerts go to the person doing the upgrade instead of the on-call team.
- [19:07] The per-server script (called "maj", French for update) runs apt non-interactively, logs everything, keeps copies of apt's term.log and history.log, and uses colours and short output. It first cleans old kernels (keeping the running and newest one) after checking disk space, then upgrades the host, then each LXC container, all from the saved state and with no new downloads and no removals.
- [21:44] needrestart (a Debian tool that finds services still using replaced libraries) runs in batch mode; the script restarts those services itself and shows their status. Afterwards it emails clients and admins and commits /etc changes with an etckeeper-like home-made tool.
- [25:33] Weak spots they admit: no strategy for reboots yet, too little information about what changed inside containers, mostly a one-person workflow, a batch is as slow as its slowest server, and hidden apt logs must be fetched when needed. Q&A (from 27:03): containers are handled as part of the host for history reasons and to avoid flooding clients with emails; scripts were not yet published.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Fixed rhythm: early wave on test or low-risk boxes, big wave about two days later | Adapt | Update channel, staged rollout | We already have percent-based staged rollout with pause in the signed TUF metadata (our note). Add a named "canary wave" step (lab R530 VMs and our own boxes first) before raising the percent. |
| Freeze the exact change list when the release is announced, and install exactly that | Take (we already do this) | RAUC bundles, TUF metadata | A signed, content-addressed bundle is the strongest form of their "saved apt state" trick (our note). Keep release notes generated from the same frozen package list. |
| Central on/off switch plus "any error means skip this round" | Take (we already do this in part) | Updater daemon | Our `paused` flag and "unreadable rollout holds the release" match it (our note). Make sure a box that fails pre-checks simply waits, never half-applies. |
| Pre-flight checks: free disk space, before installing | Adapt | Updater daemon, health checks | RAUC writes a whole slot, but the data partition and download cache can still be full (our note). |
| Spread download start times randomly | Take | Updater timer | Avoids every box hitting our mirror or CDN at once; a systemd timer `RandomizedDelaySec=` does this natively (our note). |
| Higher-frequency monitoring and alerts to the release owner during a wave | Adapt | Fleet heartbeat, alerting | (our note) Catch a bad release while it is still at a small rollout percent. |
| needrestart in batch mode after apt upgrades | Take (we already do this) | Developer installs (deploy script) | (our note) Our developer install path already sets needrestart to restart services without asking. Not relevant on image-based boxes, which reboot into the new slot. |
| ClusterSSH / xpanes driving hundreds of hosts by hand | Not for us | — | (our note) Our boxes are owned by their users; we never log in to them, and A/B images replace per-host apt runs. |

## Debian packages, tools and commands named
- apt / apt-get — Debian package manager; used non-interactively with a custom state directory. In Debian.
- unattended-upgrades — automatic update tool; rejected by the speakers as too blind. In Debian.
- needrestart — finds and restarts services using old libraries; used in batch mode. In Debian.
- clusterssh (cssh) — one terminal per host with shared typing. The talk does not say whether it is in Debian (our note: it is).
- xpanes (tmux-xpanes) — tmux-based multi-pane tool. Not stated whether in Debian.
- tmux — terminal multiplexer. Not stated.
- etckeeper — keeps /etc under version control; they use a home-made clone. Not stated.
- Ansible — configuration automation; rejected for this job. Not stated.
- LXC — system containers. Not stated.
- Debian Extended LTS (Freexian) — paid long-term security support. External service.
- listupgrade, maj — Evolix's own scripts (not packaged; not published at talk time).
- A kernel clean-up script they adapted from a public one; its name was garbled (UNCERTAIN).

## Open questions and things to verify
- Speaker names are uncertain; the event line comes from the archive file name, and the opening mentions a venue heard as "Capital de Lisbon" (UNCERTAIN, probably Capitole du Libre in Toulouse).
- The exact apt options for the custom state directory and "no download, no remove" were not spelled out; check before copying (our note: likely `Dir::State` and `--no-download`).
- Evolix said they might publish the scripts after the talk; check whether they did.
- How should our fleet view treat a release that a few boxes fail to apply? They rely on a human per batch; we need an automatic pause rule.
- Reboots were their open problem; for us a reboot into the new slot is the whole point, so the question becomes when the owner allows it (maintenance window per box).
- The talk is from 2024 and about bookworm-era fleets; nothing in it is specific to Debian 13 (our note).

## One line from the talk
"We need to be aware and in control."
