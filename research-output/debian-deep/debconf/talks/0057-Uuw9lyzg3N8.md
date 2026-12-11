<!-- SPDX-License-Identifier: Apache-2.0 -->
# Kali Linux: Delivery of a rolling distro at scale with Mirrorbits

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=Uuw9lyzg3N8 |
| Event and speaker | DebConf25 (from the archive link); speaker Arnaud, a paid Kali Linux developer and Debian Developer since 2021 (surname not stated in the talk) |
| Length | 48 min |
| Area | update |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 3 — real-world lessons on serving updates through mirrors: metadata that changes in place, lag, and deleting files too early |

## The answer first
Kali serves its rolling Debian-based distro through about 70 volunteer mirrors and one redirector server running
Mirrorbits (a Go program that sends each user to a nearby mirror that has the file). The hard parts were not
the software but timing: index files that change in place, mirrors that lag hours behind, and old packages
deleted before every mirror caught up. For OneMind the key lesson is this: if boxes ever fetch updates from
mirrors or LAN caches, keep old files around after a release and make the metadata safe to serve while stale.

## What the talk says
- [00:52] Big projects such as Debian get a free CDN (content delivery network); deb.debian.org points to Fastly.
  Most projects cannot, so they rely on community mirrors plus a redirector that picks a close mirror.
- [05:02] Kali is a Debian derivative, rolling on Debian testing since 2016, aimed at security work. It ships a
  package archive and an image archive on separate hosts, about 70 mirrors, Mirrorbits, and a Cloudflare
  sponsorship since 2019 (not covered).
- [07:22] How it works: the download link points at the redirector, which answers with an HTTP 302 redirect to
  a nearby mirror; the client then downloads from that mirror.
- [08:23] A mirror only needs an rsync client syncing from the "tier zero" master. Because Kali's package repo
  updates four times a day, mirrors also allow a locked-down SSH login used only to trigger an immediate sync.
  Images change slowly, so a daily sync is enough.
- [09:51] The redirector uses rsync to list each mirror's files about hourly, sends an HTTP HEAD request every
  minute to check each mirror is up, and drops a dead mirror within a minute. It also keeps its own local copy.
- [11:29] Kali moved from MirrorBrain (abandoned since 2015, stuck on Python 2 and the old MaxMind GeoIP format,
  the database that maps an IP address to a location) to Mirrorbits in 2023.
- [13:13] Mirrorbits: started in 2014 for VideoLAN (VLC), written in Go, stores data in Redis (an in-memory
  database). Used by many projects, but even VLC, the main user, has only about 16,000 files against Kali's roughly 500,000.
- [15:33] Development had stalled around 2020 (one-person project). Kali forked it, sent patches, and at the end
  of 2023 ownership passed to the head of VideoLAN. Release 0.6 came out in April 2025.
- [18:12] Rolling distro problems: scale, updates every six hours, and files changed in place (the Release and
  Packages index files).
- [18:51] Problem 1, memory: Redis keeps everything in RAM. Usage was 3.5x MirrorBrain, then doubled by running two
  instances (one for HTTP mirrors, one for HTTPS), peaking at 26 GB. Fixes: removing orphaned packages from the
  pool (1 million files down to 500,000) halved RAM; adding mixed HTTP+HTTPS mirror support (now in 0.6) halved
  it again. RAM grows with files times mirrors.
- [21:48] Problem 2, in-place metadata: Mirrorbits only redirects when a mirror's file matches its local size and
  date. After each update, mirrors take up to about an hour to be rescanned, so for roughly two hours of every
  six-hour cycle a large share of `apt update` traffic fell back to the fallback mirror. Fix: a setting that allows serving known-outdated files for chosen paths (Kali allows the
  `dists/` index folder to be up to 12 hours stale).
- [24:41] Problem 3, deletions: Mirrorbits returns 404 if the file is gone locally, even if mirrors still have
  it. A client with old indexes then fails on install. Fix outside Mirrorbits: reprepro (the repo tool) keeps
  dropped packages in the pool for three days.
- [26:43] Problem 4, Redis stalls: committing a 500,000-file scan blocks single-threaded Redis. A Kali patch
  removed 5-second stalls (not upstreamed, unsure it is correct); 500 ms stalls about 100 times an hour remain.
- [30:24] Operations: high learning cost up front, then Mirrorbits itself needs almost no care. The real work is
  the mirror network: with 70 mirrors, two or three need attention each week; 20% of mirrors cause 80% of the
  work. They use Debian's mirror traces dashboard plus Mirrorbits' own, and admit blind spots.
- [35:18] Could Debian use Mirrorbits again? Rough estimate: around 270 GB RAM for everything, so you would pick a
  subset of good mirrors; Redis stalls might grow to about 2 seconds. Redis clustering might help; he is unsure.
- [39:11] Kali numbers: up to 50 million requests a day on one cheap OVH bare-metal server with 32 GB RAM (14 used).
- [40:26] Q&A: regional tier-one mirrors would speed sync; redirects carry backup mirror links, and dead mirrors
  drop out automatically; Kali images go out over BitTorrent with Cloudflare as the web seed; one redirector in
  Canada is fine even from Vietnam because it is a single small request.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep superseded update files on the server for days after a new release | Take | Update channel (RAUC bundles, TUF targets) | Same as Kali's 3-day reprepro grace: a box with older metadata must still find its file. (our note) Our channel keeps the newest 3 versions per board, which already covers this. |
| Before adding mirrors or LAN caches, revisit TUF `consistent_snapshot` (now false) | Adapt | TUF metadata | (our note) Fixed-name metadata changed in place is exactly Kali's problem 2; version-prefixed names avoid mixed old/new sets on lagging mirrors. |
| Upload new files first and index/metadata last | Take | Update publishing | We already do this (targets first, timestamp last), matching the talk's propagation lessons. |
| Prune unreferenced packages from our own apt pool and snapshot store | Adapt | Our own .deb repo, offline packs | Kali halved server memory by removing orphans; it also shrinks our offline kits. |
| Use plain static hosting or a CDN; avoid running a mirror network | Not for us (for now) | Release hosting | (our note) The talk shows the hidden weekly cost of volunteer mirrors. |
| Consider BitTorrent with a web seed for large installer images | Watch | Signed installer image distribution | Kali does this; trust stays in our signatures, not the transport. |
| Learn Mirrorbits if a community mirror network ever forms | Watch | Field and village distribution | Written in Go, low upkeep once tuned, version 0.6 is current per the talk. |

## Debian packages, tools and commands named
- Mirrorbits — Go redirector that sends clients to a nearby mirror — talk does not say if it is in Debian.
- MirrorBrain — older redirector, abandoned — not current.
- Redis — in-memory database used by Mirrorbits.
- rsync (client and daemon) — used for mirror syncing and file listing.
- SSH push trigger — locked-down SSH used to start a mirror sync.
- reprepro — Debian repository manager; its snapshot feature keeps old packages ("RepRepro" in transcript).
- MaxMind GeoIP database — IP-to-location data.
- Mirror traces — Debian's mirror freshness dashboard.
- deb.debian.org / Fastly — Debian's CDN-backed default mirror.
- apt, sources.list, Release and Packages files — standard apt client and index files.
- BitTorrent with web seed — image distribution method.

## Open questions and things to verify
- Whether Mirrorbits is packaged in Debian; the talk does not say. (our note) Check before relying on it.
- Whether the Redis latency patch or clustering work has since landed upstream.
- The 270 GB Debian estimate is the speaker's rough extrapolation, which he himself qualifies.
- (our note) Whether our TUF client tolerates stale `snapshot.json` served by a lagging LAN mirror without
  failing, or only rejects it as expected; worth a test in the QEMU battery.
- Kali's Cloudflare setup was explicitly skipped, so its details are unknown.

## One line from the talk
"the 80-20 rule applies"
