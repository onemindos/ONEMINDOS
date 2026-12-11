<!-- SPDX-License-Identifier: Apache-2.0 -->
# When Free Software Communities Unite: Tails, Tor, and the Fight for Privacy

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=5cGcNPU0KS4 |
| Event and speaker | DebConf25; speaker introduced as Intrigeri (spelling UNCERTAIN), on the Tails team at the Tor Project, Debian member since 2011 |
| Length | 41 min |
| Area | sec |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — good ideas on protecting user data and metadata, but little that changes our build |

## The answer first
This is a project update on Tor and Tails (a privacy-focused live operating system built on Debian). It gives OneMind a few design lessons: protect metadata and not only content, spread trust so no single party knows everything, and warn users early before their storage fails. It gives no new Debian tooling for our image.

## What the talk says
- [02:48] Encryption hides content but not who talks to whom. Metadata (the social graph, who visits what) needs protecting too.
- [07:44] A single-relay VPN rests on a promise. Tor sends traffic through about three relays so no single relay sees the whole story. The speaker calls this privacy by design, not privacy by promise.
- [09:07] Hiding the network address is not enough. Fonts, scripts and browser settings can make a user unique, so Tor also ships a hardened browser. Private browsing mode does not defend against a network observer.
- [11:36] Tails is a portable, amnesic OS (it forgets everything at shutdown) that boots from a USB stick, uses Tor for all traffic, and has been based on Debian from the start. It has an optional encrypted "persistent storage" area.
- [15:20] Tails merged into the Tor Project in September 2024 (as the speaker says) to share fundraising, staff and censorship response.
- [25:03] Tor says US government funding fell from about half of its budget to about a fifth.
- [20:03] Tor work: easier connection setup on Android, a beta VPN mode for mobile, censorship-bypass tools (Snowflake, WebTunnel), a new bridge distribution system (name garbled, UNCERTAIN; likely rdsys) that limited how many bridges a censor could list by creating many new accounts.
- [26:41] Tails storage safety: scan logs live for disk errors and show a warning, repair filesystems automatically when safe, give manual recovery guides, and a backup feature is designed but unfunded.
- [29:24] User research showed Signal is by far the most needed app, so Tails wants to support it (and other messengers later). It is still seeking funding.
- [26:56] Cheaper USB sticks fail earlier and most users have no backups, so data loss hits poorer users hardest.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Watch the disk with live log scanning and show a plain warning before failure (the Tails approach) | Adapt | Box health checks, backups (restic) | Small drives and USB media fail; early notice beats recovery |
| Keep node-to-node metadata minimal in our mesh design | Watch | WireGuard mesh via Headscale | The "no single party knows everything" idea matches our approval-first stance (our note) |
| Do not build an amnesic or Tor-routed mode (our note) | Not for us | Image roles | Different product; Tails already exists |

## Debian packages, tools and commands named
- tor
- tails (Debian-based live system)
- Tor Browser
- snowflake (proxy add-on)
- puppet-server (said to be maintained by Tails staff)
- signal (messaging app, as a future Tails feature)

## One line from the talk
"Encryption only protects the contents, but it does not protect who's talking to whom."
