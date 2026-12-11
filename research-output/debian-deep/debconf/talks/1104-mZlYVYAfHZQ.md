<!-- SPDX-License-Identifier: Apache-2.0 -->
# An apt talk

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=mZlYVYAfHZQ |
| Event and speaker | DebConf17, per the archive link in the transcript header. The speaker is an apt developer; an audience member addresses him as "Julian" (surname not stated in the talk). |
| Length | 21 minutes |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 2 — a 2017 apt status update; two small lessons (how to add repo keys, how to schedule background jobs) still apply |

## The answer first

This is a short update from an apt developer on what changed in apt around Debian 9 "stretch": the automatic-update timers, built-in HTTPS, the end of apt-key, and a few safety checks. Most of it is now old news and our box does not upgrade itself with apt (we use RAUC image updates).

The two lessons that still matter for OneMind: give each repository its own key file instead of a shared keyring (we already do this with signed-by), and when scheduling background jobs use a systemd timer with a random delay and "catch up after power-off", while knowing that "wait for network" only works at boot, not after a laptop or box wakes from sleep.

## What the talk says

- [00:27] apt is short for Advanced Package Tool. There is now a plain `apt` command, easier than apt-get, with progress display; the speaker urges people to try it.
- [01:05] Porting apt to other systems finds bugs. They run CI (continuous integration, automatic tests on every change) on Travis, which offers Linux and macOS. A macOS port works partly; macOS lacks newer POSIX functions apt uses.
- [02:32] Automatic updates history: before apt 1.2.10 a daily cron job ran around 6-7 am with up to 30 minutes of random sleep to spread load on mirrors. Some Ubuntu cloud mirrors were still overloaded.
- [03:27] In 1.2.10 the cron job became a systemd timer (systemd's scheduled-job feature): two runs a day with a 12-hour random delay, a 24-hour check inside the script, and "persistent" so a missed run happens after boot or resume. A cron wrapper stays for systems without systemd.
- [04:27] Problems: upgrades could happen in business hours (a database restart can take a site down), and the job at boot or resume did not wait for the network.
- [05:15] Fix across apt 1.4.1 to 1.4.6 (UNCERTAIN on the exact list): split into two timers. Downloading the package lists stays random over the day; installing upgrades runs at 6 am give or take an hour. Downside: machines may download at different times and so install different updates.
- [06:26] The timer now depends on network-online.target (a systemd point reached when the network managers report "online"). That only helps at boot; after resume the target is already reached and does not wait again. Planned fix: a script that calls each running network manager's wait-online helper.
- [07:55] HTTPS rewrite: the old curl-based HTTPS method was separate and lacked pipelining and HTTPS-proxy support. HTTPS is now a thin TLS layer inside the normal HTTP method, installed by default.
- [09:20] Stop using apt-key. It was deprecated in stretch so small systems need not carry GnuPG and its agent. GnuPG became only a recommendation, and the bootstrap tool (heard as "bootstrap", debootstrap per our note) skips recommendations, so many systems lack it; the speaker says it is now only a suggestion.
- [10:28] Fetching keys from keyservers with apt-key was risky because GnuPG did not check that the key matched the ID asked for. Instead, drop a key file into trusted.gpg.d (binary since squeeze; ASCII-armoured ".asc" files since stretch). Exported keys work; "gpg keyrings" in the newer keybox format do not and give confusing errors.
- [11:42] Q&A on why apt-key does not just drop the file: without GnuPG apt cannot name the file by key ID or spot duplicates. apt does not validate keys; it joins the files and checks signatures with gpgv (a small verify-only GnuPG).
- [14:17] apt 1.4 is said to build reproducibly (the speaker mentions a source-date setting; wording garbled, UNCERTAIN). SHA1 signatures are now untrusted, with an option to make them only a warning.
- [15:02] apt 1.5 notices when Release file fields such as the codename change (for example "stable" moving to a new release) and asks before following. The auth.conf format (like netrc, for repository passwords) is now documented.
- [16:10] Q&A: most apt-cache and apt-get subcommands (like policy) now work under plain `apt`. Multi-arch "all" package version skew is not on his roadmap. Roadmap: more sandboxing of download methods, opening private files as root and passing them to the unprivileged "_apt" user.
- [19:11] Q&A: an admin with 250 servers asks for scripted major-release upgrades like Ubuntu's do-release-upgrade. No plan; the speaker floats a release-upgrade meta package that removes obsolete packages.

## What OneMind should do with it

| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| One key file per repository, referenced with `signed-by=` in sources | Take (we already do this in the rootfs build for snapshot.debian.org) | Image build, our add-on repo, kits | The talk's main advice: no shared keyring, no apt-key. Apply the same to our own .deb repo. |
| Background jobs as systemd timers with `RandomizedDelaySec` and `Persistent=true` | Take (we already do this for the catalog timer) | Market catalog, update checks, backups | Spreads load on our servers and catches up after the box was off. |
| Do not trust network-online.target after suspend/resume | Adapt | Update service, restic backups, Headscale | Our update service waits on network-online; on laptops or boxes that sleep, add a real reachability check before work. |
| Split "download" from "install" and install in a fixed window | Adapt | RAUC update flow | The talk shows random install times hurt services; our A/B updates should download any time, switch slots in an owner-chosen window. |
| Never accept SHA1-signed metadata | Take | Build pipeline, TUF/repo signing | apt already treats SHA1 as untrusted; keep our signing on SHA-256 or better. |
| Use plain apt with Release-field change checks on any host that still uses apt | Watch | Build hosts, dev VMs | Prevents silently following a renamed suite; our pinned snapshot already avoids this on the box. |
| unattended-upgrades on the box | Not for us | Box root filesystem | Read-only root with RAUC A/B replaces package-by-package upgrades. |

## Debian packages, tools and commands named

- apt — Debian's package tool, including the plain `apt` command — part of Debian.
- apt-get, apt-cache — older apt front-ends — part of Debian.
- apt-key — old key management command — deprecated in stretch per the talk.
- gnupg / gpg — encryption and signing tool — in Debian; demoted to a recommendation of apt.
- gpgv — verify-only GnuPG used by apt — in Debian.
- debootstrap — builds a minimal Debian system; skips recommended packages — in Debian.
- systemd timers, network-online.target — systemd scheduling and network-ready target — in Debian.
- NetworkManager-wait-online, systemd-networkd-wait-online — "network is up" helpers — in Debian.
- curl — old basis of apt's HTTPS method — in Debian.
- auth.conf — apt's password file for repositories — part of apt.
- unattended-upgrades — automatic upgrade tool (implied by the discussion) — in Debian.
- do-release-upgrade — Ubuntu's release-upgrade script — Ubuntu, not Debian.
- Travis — hosted CI service — not Debian.

## Open questions and things to verify

- The exact apt version numbers for the timer fixes were garbled. UNCERTAIN.
- The resume problem with network-online.target: whether apt ever shipped the planned helper script is not covered (our note: check current apt-daily units in Debian 13).
- (our note) Since this talk, Debian moved further: sources can be in deb822 ".sources" files with a Signed-By field, and newer apt drops apt-key entirely. Verify what Debian 13 ships before writing docs for kit repos.
- Which SHA1 uses became untrusted, and the option name to relax it, were not stated clearly. UNCERTAIN.

## One line from the talk

"Stop using apt-key."
