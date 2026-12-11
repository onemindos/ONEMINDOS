<!-- SPDX-License-Identifier: Apache-2.0 -->
# FreedomBox BoF

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=bQpeRHLiKBk |
| Event and speaker | DebConf21 (from the archive link in the transcript header). An open discussion led by FreedomBox developers; the lead speaker is not named in the transcript. |
| Length | 44 min |
| Area | build |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — FreedomBox is the closest Debian-native cousin of our home box; it confirms several of our choices and shows its weak spots, but brings no new technique |

## The answer first
FreedomBox is a Debian home server you run with a simple web page, no command line. This meeting reviews a year of work and takes user questions.
Its lessons for OneMind: install apps from Debian packages where possible and use upstream containers only for apps too hard to package (Nextcloud); upgrade the whole system automatically while the owner sleeps, with a snapshot to roll back; use compressed RAM swap on small boards; protect the first-boot setup page with a secret.
We already do zram, coturn, snapshots and a stronger A/B update. The most useful thing to copy: their user feedback. Even a well-made box is not yet an appliance, a user said, when storage, permissions and calls get fiddly.

## What the talk says
- [00:30] New since last year: scheduled backups (daily, weekly or monthly), choosing which apps to include, to a local disk or a remote server over SSH. The box nags the owner until backups are set up.
- [01:09] A photo organiser app (heard as "Zoff", probably Zoph) was added once it became available in Debian; WordPress is likewise integrated because it is packaged in Debian [39:19].
- [01:36] zram (compressed swap held in RAM) is now on in all images. It helps most on boards with 0.5 to 1 GB of RAM.
- [02:10] coturn (a TURN server that relays calls through firewalls and NAT) is integrated with Matrix Synapse and ejabberd, so audio and video calls over Matrix or XMPP "just work".
- [03:04] Automatic upgrade from Debian 10 (buster) to Debian 11 (bullseye) went mostly smoothly, with a few people losing contact with their box. unattended-upgrades could not do it alone; they had to remove some old packages and call apt full-upgrade. It runs in the background by default; a setting turns it off.
- [04:15] A Google Summer of Code student built an email server feature; it was merged but hidden until domain and Let's Encrypt certificate setup were finished.
- [05:11] "Blend" packages (Debian metapackages, here fbx-all and fbx-tasks) install FreedomBox plus suggested packages, and help the team track Debian packages that could become apps (names UNCERTAIN).
- [09:40] A user who bought the hardware found his upgrade broke because the package sources were reset to the old release. Another user turned off the web interface; the team says you must also stop the plinth service (the FreedomBox web app), not only its Apache config.
- [12:04] Images exist for many boards (Raspberry Pi, Olimex boards such as the Lime 2 (heard as "Alamex"/"Olinux"), Pine64, Rock64, x86). The only box on sale is the Olimex "Pioneer" kit, made by a separate company. Any hardware Debian supports works by installing Debian, then FreedomBox.
- [13:05] Rollback: official images use Btrfs, and the web interface can take and restore Btrfs snapshots.
- [16:56] A self-described non-technical user: the box is easy to set up but still "aspirational" as an appliance. Pain points: using a USB drive for music and photos, Unix permissions versus FreedomBox users, and getting friends onto video calls. Good docs that admit quirks save people's time.
- [22:26] Plans: package the Jitsi Videobridge back end (the front end is hard because of its JavaScript dependencies); rebuild all images for bullseye; add WordPress (packaged in Debian) behind an Apache reverse proxy; a SearX admin tool.
- [24:49] Nextcloud is too hard to package (JavaScript again), so the plan is to run upstream's Docker container, accepting weaker reliability guarantees than Debian-packaged apps.
- [28:01] Security: a firewall page shows open ports; fail2ban bans IPs that guess passwords. Most users want outside reachability, and reaching the box from outside is the more common problem than keeping it private.
- [30:46] The interface is a simple Python Django app; Cockpit is offered for advanced users. No Ansible, no Kubernetes; typical use is one home with a few users.
- [39:45] Flatpak was dismissed as meant for desktop apps, and Snap as tied to Canonical's servers; Docker containers are the only alternative to Debian packages they plan.
- [32:53] On plain Debian, it is just "apt install freedombox", best with the non-interactive debconf front end. A first-boot wizard secret is written to a file, so a stranger cannot claim a box on a public cloud.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Prefer Debian-packaged apps; use upstream containers only for apps too hard to package, and label them as less guaranteed | Take (matches our "Debian native first" rule; Market apps on k3s are the container lane) | Market, k3s | FreedomBox draws the same line, and says openly that containers carry weaker guarantees |
| Compressed RAM swap on small boards | Take (we already do this: systemd-zram-generator is in our package list) | Image, arm64 boards | Confirmed useful on 0.5-1 GB boards |
| coturn for calls through NAT | Take (we already ship coturn) | Calls feature | Same choice as FreedomBox |
| Protect first-boot setup with a one-time secret shown only to the owner | Take (check our box code covers the claim-from-network case) | Setup wizard, onboarding | Stops a stranger on the same network from claiming a fresh box |
| Keep major-release upgrades image-based (RAUC A/B) instead of in-place apt dist-upgrades | Take (we already do this) | Updates | FreedomBox needed hacks around unattended-upgrades and some boxes lost contact; A/B with rollback avoids that |
| Nag the owner until backups are set up | Adapt | restic backups, dashboard | Simple, proven nudge for non-technical owners |
| Make USB storage and per-user permissions simple from day one | Adapt | Files, storage | Named as a top real-user pain point |
| Learn from their user docs that state quirks plainly | Watch | Docs, learning pack | Saves owners' time; fits our plain-language rule |

## Debian packages, tools and commands named
- freedombox (web app called plinth) — the FreedomBox package and service — in Debian; "apt install freedombox" per the talk.
- fbx-all, fbx-tasks — FreedomBox blend metapackages — named (exact names UNCERTAIN).
- zram swap — compressed swap in RAM — enabled on their images; the package used is not named.
- coturn — TURN relay server — named, integrated.
- matrix-synapse — Matrix chat server — named; in buster-backports per the talk.
- ejabberd — XMPP chat server — named; integrated in bullseye.
- unattended-upgrades, apt full-upgrade — automatic and full upgrades — named.
- Btrfs — file system with snapshots — named; selectable in the Debian installer.
- Cockpit — advanced web admin tool — named, offered as an option.
- fail2ban — bans IPs after failed logins — named.
- Apache — web server and reverse proxy — named.
- WordPress — blog system packaged in Debian — named.
- searx admin — admin tool for the SearX search app — named as in the NEW queue.
- Jitsi Videobridge — video call back end — being packaged per the talk.
- Nextcloud — file cloud, planned via Docker — not packaged.
- Django — Python web framework of the UI — named.
- flash-kernel, U-Boot — ARM boot tools — named when discussing board support.
- debconf non-interactive front end — avoids install prompts — named.

## Open questions and things to verify
- The talk is from 2021 (bullseye). Whether FreedomBox later shipped Nextcloud via containers, or Jitsi, is not covered (our note: check current FreedomBox docs).
- How FreedomBox stores and shows the first-boot secret is only sketched; worth reading their code before we finalise our box-code flow.
- Which zram package they used is not stated.
- The bug where package sources reverted to the old release was not explained.
- Names heard as "Zoff" (photo app), "Sunil", "Fred", "Bo" are UNCERTAIN.

## One line from the talk
"It's not an appliance yet, but it's definitely usable."
