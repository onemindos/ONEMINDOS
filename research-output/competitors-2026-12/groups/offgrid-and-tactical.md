# Off-grid, preparedness and tactical systems: who we are dealing with

**Date read:** 2026-12-07 (every "read" date below is this day unless stated). **Group:** off-grid, preparedness, tactical. **Feeds:** D-032 (TAK native), D-033 (Sync), D-044 (mesh engine), the "doomsday-ready" position.

## The answer first

1. **Nobody in this group is an operating system.** They are radios (Meshtastic, MeshCore, Reticulum, goTenna, Beartooth), a tactical map (TAK), servers on top of Linux (OpenTAKServer, FreeTAKServer, CloudTAK), content boxes (Kiwix, PrepperDisk, Internet-in-a-Box, NOMAD) or one-job images (DigiPi). Today a family or field team has to glue 4 to 6 of them together by hand.
2. **The nearest rival is Project NOMAD** (Apache-2.0, about 45,000 stars): a one-command "survival computer" on Ubuntu with offline Wikipedia, maps and a local AI. It is a Docker app, not an image: no A/B slots, no OS-level rollback and no login (README: "includes no authentication", re-read 2026-12-07). It does have opt-in automatic updates for its core, apps and content, so "no updates" would be wrong; signed updates are **UNVERIFIED**.
3. **The most dangerous long-term mover is the TAK world.** TAK is the free US-government map used by field teams. The server and the Android client are now public on GitHub under GPL-3, and independent servers are growing. If OneMind's TAK bridge (D-032) is late or weak, a TAK-first team will pick OpenTAKServer on a Pi and never look at us.
4. **Our gap is real:** the TAK bridge (#1260), mesh radio support and the offline content bundle are designed but not finished. Our edge (signed read-only image, rollback, AI approval gate, accounts, backups) is mostly built or on the road map, but several items in STATUS.md are still "todo" (see section 5).

Plain terms used below: **LoRa** = very-long-range, very-low-speed radio that needs no licence (texts and positions, not photos or voice). **Mesh** = radios that pass each other's messages along. **CoT (Cursor on Target)** = the small message format TAK uses for dots on the map. **Flooding** = every node rebroadcasts every message.

---

## 1. Profiles

Each profile uses the same 14 headings, written as one line each. Sources are named at the end of each profile.

### 1.1 TAK clients: ATAK-CIV (Android), iTAK (iPhone), WinTAK (Windows)

- **What it is:** The Team Awareness Kit: a map app that shows your team, routes, drawings and chat in real time. Used by US military, police, fire and search-and-rescue. Civilian versions are free.
- **Who / money:** Built by the US government TAK Product Center, distributed through tak.gov; civilian use is free. Money comes from government funding, not sales. tak.gov itself would not load for me (HTTP 421), so distribution rules, WinTAK and iTAK licence terms are **UNVERIFIED** here.
- **Base OS / build:** Apps, not an OS. ATAK-CIV is an Android app with a plugin SDK. Update model: store or sideload; no OS rollback concept.
- **Hardware:** Runs on ordinary Android phones and tablets; iTAK on iPhone. Specs not published on pages I could read: **UNVERIFIED**.
- **Apps / extensibility:** Strong plugin ecosystem (Android plugins for radios such as goTenna, Beartooth, Meshtastic). Plugin count: **UNVERIFIED**.
- **AI:** None shipped by the core project that I could confirm.
- **Offline / sovereignty:** Works offline with local maps; talks to a TAK Server or directly peer to peer. Account at tak.gov needed to download official builds (**UNVERIFIED** for today).
- **Security / privacy:** Client certificates and TLS to the server. Details **UNVERIFIED**.
- **Community:** Very large in public safety and military, mostly closed communities. ATAK-CIV GitHub repo: 316 stars.
- **Licence:** GPL-3.0 text in LICENSE.md (GitHub shows "NOASSERTION" because of extra files) [github.com/TAK-Product-Center/atak-civ, read 2026-12-07].
- **Price:** Free.
- **Love / complain:** Love: the standard everyone's gear already speaks. Complain: steep learning curve, account-gated downloads, iOS lags Android (the last two **UNVERIFIED**, widely repeated but not confirmed in primary sources today).
- **Latest release:** atak-civ 5.5.1.8, 2025-10-28 (GitHub releases API).

### 1.2 TAK Server (official)

- **What it is:** The hub that shares one map between many TAK clients, with groups, data packages and missions.
- **Who / money:** Same US government product centre; free to download.
- **Base OS / build:** Java 17 services plus PostgreSQL/PostGIS, packaged as RPM and DEB-style installs; three processes (config, messaging, API) [GitHub README, read]. Not an image; no rollback model.
- **Hardware:** RAM minimum not published on the README: **UNVERIFIED**.
- **Apps / extensibility:** Plugins and a Mission API; data feeds in/out.
- **AI:** none.
- **Offline / sovereignty:** Fully self-hosted, offline-capable. Owner holds certificates.
- **Security:** Mutual TLS with client certificates; federation between servers.
- **Community:** Repo 722 stars, 210 forks; the repo points its docs and CI to an internal tak.gov git, so outside contribution is limited.
- **Licence:** GPL-3.0 text in LICENSE.md/LICENSE.txt (GitHub reports "NOASSERTION").
- **Price:** Free. **Love:** the real thing, interoperates with every client. **Complain:** heavy install, Java and Postgres to babysit; the GitHub API lists 14 releases (5.7-RELEASE-14 newest) but with zero downloadable files attached, so the real download path (tak.gov) is **UNVERIFIED**.
- **Latest release:** 5.7-RELEASE-14, 2026-04-03 (GitHub API).

### 1.3 OpenTAKServer (OTS)

- **What it is:** A Python TAK server one person can install on Ubuntu or a Raspberry Pi with a script; includes a web map, video (MediaMTX) and mission features.
- **Who / money:** Mostly one maintainer (brian7704); tip jar (Buy Me a Coffee). No company found.
- **Base OS / build:** Installer script on Ubuntu/Pi, or Windows via WSL; needs RabbitMQ, nginx, openssl, MediaMTX. Package-based; no signing or rollback.
- **Hardware:** "Servers and SBCs (Raspberry Pi)".
- **Apps / extensibility:** Plugin for ATAK update server, optional Mumble auth; LDAP/Active Directory; talks to ATAK, WinTAK, iTAK, TAKAware, TAKX, CloudTAK, PyTAK.
- **AI:** none. **Offline:** yes, self-hosted, no outside account.
- **Security:** TLS, client-certificate enrolment, LDAP. Open issue #460 reports read-only missions not enforced for content writes (a real permission bug, read 2026-12-07).
- **Community:** 405 stars, 114 forks; active (last push 2026-12-03). Open issue #459 asks for MeshCore support.
- **Licence:** GPL-3.0. **Price:** free. **Love:** easy install, Pi friendly, fast releases. **Complain:** thread-safety and message-drop bugs (issue #438), single-maintainer risk.
- **Latest release:** 1.8.4, 2026-12-02.

### 1.4 FreeTAKServer (FTS)

- **What it is:** The older open-source Python TAK server, with web admin and federation.
- **Who / money:** FreeTAKTeam organisation; money model **UNVERIFIED**.
- **Base OS / build:** pip, Docker or source; Python 3.11. No image, no rollback.
- **Hardware/Apps/AI:** Not published beyond "runs Python"; ExCheck plugin for WinTAK; no AI.
- **Offline/security:** Self-hosted; SSL support.
- **Community:** 969 stars, 215 forks, 146 open issues; **last commit 2024-10-29** (GitHub API), so effectively stalled for about 25 months (to 2026-12-07).
- **Licence:** EPL-2.0. **Price:** free. **Love:** was the first free server. **Complain:** stagnation; users moved to OpenTAKServer (inference from activity, not a poll).
- **Latest release:** v2.2.1, 2024-05-10.

### 1.5 CloudTAK

- **What it is:** A TAK client in the web browser, plus a way (ETL) to pull non-TAK data into TAK.
- **Who / money:** The dfpc-coe GitHub organisation (a US state public-safety team, per the org name; exact owner **UNVERIFIED**).
- **Base OS / build:** Docker, Compose, and AWS CloudFormation; "a full AWS deployment is still required for the complete optional ETL infrastructure" (README), so the full feature set is cloud-tied.
- **Hardware / apps / AI:** Browser only; no AI.
- **Offline:** Core map works with local Docker; full version leans on AWS.
- **Community:** 142 stars, very active (release 2026-12-05). **Licence:** AGPL-3.0. **Price:** free. **Latest release:** v14.10.0, 2026-12-05.
- **Love / complain:** No phone app needed. The AWS tie is the contradiction with "sovereign" (our reading).

### 1.6 Meshtastic

- **What it is:** Cheap LoRa radios (about $20 to $100 each) that send encrypted texts and positions across a self-healing mesh, paired to a phone app. No licence or subscription.
- **Who / money:** Open-source community; Meshtastic LLC holds the trademark; donations via OpenCollective. Hardware sold by many vendors (Heltec, RAK, LilyGo and others; names from the project's device list).
- **Base OS / build:** Firmware for ESP32, nRF52, RP2040/RP2350 and Linux boards. Not an OS. Update by re-flashing; no signing found.
- **Hardware:** Many third-party boards; Linux "native" nodes supported.
- **Apps:** Android, iOS/macOS, web, Python/CLI clients. An ATAK plugin exists (project docs, not re-read today).
- **AI:** None. **Offline:** total; no account. **Telemetry:** none found.
- **Security:** AES channel encryption with a shared key; the docs mention direct-message public-key crypto in newer versions (**UNVERIFIED** details).
- **Community:** firmware 8.7k stars; Android app 1.97k; Apple app 986. Largest community in this group.
- **Licence:** GPL-3.0. **Price:** free firmware; hardware $20 to $100 range (**UNVERIFIED** today; no shop page read).
- **Love:** cheap, huge network, easy. **Complain:** flooding does not scale; congestion issues are open in the tracker (firmware #8763, #8115); hop limit default 3, hard ceiling 7 (secondary sources: irab.github.io/mesh, circuitdigest.com).
- **Latest release:** firmware v2.7.26 on 2026-06-24 (API "latest"; newer pre-releases may exist); Android v2.8.5, 2026-11-27; Apple v2.7.30, 2026-11-27.

### 1.7 MeshCore

- **What it is:** A newer LoRa mesh that learns paths through fixed repeaters instead of flooding, so it handles bigger networks better.
- **Who / money:** Created by Scott Powell in 2024; web/mobile clients by Liam Cottle (Wikipedia). "MeshCore community", no company named.
- **Base OS / build:** C++ library and firmware (companion, repeater, room-server roles); flashed with a web tool. Not an OS.
- **Hardware:** Heltec, RAK and similar LoRa boards.
- **Apps:** Web, Android, iOS, Node and Python clients.
- **AI:** none. **Offline/sovereignty:** full. **Security:** details **UNVERIFIED**; an open issue (#4040) describes corrupted packets passing the radio CRC and being re-flooded.
- **Community:** 4.2k stars, very active (push today). **Licence:** MIT. **Price:** free; hardware as above.
- **Love:** scales better, repeater model (opinion posts: hackaday.com/2025/12/06, xebia.com/blog/meshtastic-to-meshcore). **Complain:** smaller community, and not compatible with Meshtastic (simeononsecurity.com comparison).
- **Latest release:** companion-v1.19.0, 2026-12-03; new 1.19.0 report of LED/OLED fault (#4044).

### 1.8 Reticulum, NomadNet and Sideband

- **What it is:** A network stack that carries encrypted messages over almost any link (LoRa, Wi-Fi, packet radio, internet) with no central servers; NomadNet is text pages and chat on it; Sideband is the phone/desktop messenger.
- **Who / money:** Mark Qvist; donations (crypto, Liberapay, Ko-Fi). Development happens off GitHub; GitHub is a mirror.
- **Base OS / build:** Python, userland, any OS. Not an OS. Update by pip/app.
- **Hardware:** Any host with Python; RNode LoRa hardware for radio.
- **Apps:** Sideband (Android, Linux, macOS, Windows; messages, files, voice, plugins), NomadNet, community tools.
- **AI:** none. **Offline:** total, no accounts, no phone numbers.
- **Security:** Cryptography is the core design: end-to-end, anonymous-by-default addressing, forward secrecy (stated in project docs; not re-read today).
- **Community:** Reticulum 7.8k stars, Sideband 1.9k, NomadNet 2.7k.
- **Licence:** Custom "Reticulum License": MIT-style, but **forbids use in systems able to purposefully harm humans and forbids use for AI training datasets** (LICENSE read 2026-12-07). Not OSI open source. This conflicts with D-001/D-007 style "open licence" policy and with our Apache-2.0 plus AI features; the protocol itself is public domain (README). Patterns only, never code, until Zeus decides.
- **Price:** free. **Love:** the "best-engineered" design. **Complain:** one-person project, odd licence, steep for non-experts (**UNVERIFIED**, general community view).
- **Latest release:** Reticulum 1.6.2 (2026-12-02); Sideband 2.3.2 (2026-12-02); NomadNet 1.5.2 (2026-12-02).

### 1.9 goTenna (now Forterra)

- **What it is:** Rugged off-grid radios for defence and public safety, with a TAK plugin. The consumer "goTenna Mesh" is not offered on the product page I read.
- **Who / money:** Now sold under Forterra; hardware plus software sales to military, police, fire and agencies. Prices are by quote only (page lists none).
- **Base OS / build:** Closed firmware and "Aspen Grove" mesh protocol (vendor term). No public update/signing detail.
- **Hardware:** Pro-X2 (100 g, VHF/UHF, text/position, no voice; may need an FCC Part 90 licence), Pro-X2m module (the page's 55-mile line-of-sight figure is for a Pro-X2 with an elevated ground relay; the X2m figure is **UNVERIFIED**; the page also claims 100+ miles with an aerial relay), EdgeRelay family (IP65), goKit 2 briefcase.
- **Apps:** goTenna Pro app and ATAK plugin (v1.6+). **AI:** none seen.
- **Offline:** yes. **Security:** encrypted keys distributed from the deployment kit. Details **UNVERIFIED**.
- **Community:** commercial; no open community. **Licence:** proprietary. **Price:** quote only.
- **Love/complain:** No consumer-forum evidence collected: **UNVERIFIED**. **Latest release:** not stated.

### 1.10 Beartooth

- **What it is:** Paired radio devices that link phones into a mesh with texts, voice and map positions, with an ATAK plugin.
- **Who / money:** Beartooth (US); hardware sales. Page says no subscriptions.
- **Base OS / build:** Closed hardware and app. **Hardware:** MK II Plus, $2,498 per pair (listed as sold out); kits $5,000 (2 operators), $10,000 (4), $25,000 (10). Claims: up to 30 miles line of sight per hop, 2+ day battery, AES-256, license-free ISM bands.
- **Apps:** Beartooth app (iOS 16+, Android 11+) and ATAK plugin. **AI:** none seen.
- **Offline:** yes, no towers. **Licence:** proprietary.
- **Love/complain:** no forum evidence collected: **UNVERIFIED**. **Latest release:** not stated.

### 1.11 Garmin inReach (satellite messenger)

- **What it is:** Handheld satellite texting and SOS that works anywhere with sky view; needs a paid plan.
- **Who / money:** Garmin; device sales plus monthly plans.
- **Base OS / build:** Closed. **Hardware:** Mini 3 about $449.99 and Mini 3 Plus about $499.99 (retailer figures); plans reported from $7.99 to $39.99+ a month, one source says a $59.99 top tier (Garmin's own pages did not give prices when fetched: all prices **UNVERIFIED**).
- **Apps:** Garmin Messenger/Explore; Garmin account required. **AI:** none. **Offline:** works with no internet or cell but needs the satellite service and a Garmin account. **Privacy:** Garmin holds the account and message relay.
- **Licence:** proprietary. **Love/complain:** subscription cost (retailer notes); other forum evidence not collected.

### 1.12 Starlink as backhaul

- **What it is:** Satellite internet; for a field box it is the "get back online" link, not a local system.
- **Who / money:** SpaceX; hardware plus monthly plans.
- **Hardware/price (secondary sources, Nov 2026):** Mini at $149 to $199; Roam about $55 (100 GB), $80 (300 GB), $175 (unlimited); a Mini 2 bundle reported at $999 (notebookcheck.net, keeptrack.space, rvmobileinternet.com). Starlink's own page returned no prices: **UNVERIFIED**.
- **Sovereignty:** Needs an account and the vendor's network; owner holds nothing. Treat as an optional uplink, never a dependency.
- **Licence/AI/apps:** n/a, proprietary.

### 1.13 Internet-in-a-Box (IIAB)

- **What it is:** A free "learning hotspot" for schools and villages: Wi-Fi in a box serving Wikipedia, Khan Academy-style content, Kolibri, Moodle, Nextcloud, WordPress.
- **Who / money:** Volunteer community and the Wikipedia/education world; Zero 2 W units sold via the Wikipedia Store ($58).
- **Base OS / build:** An installer (Ansible-style) that turns Raspberry Pi OS, Ubuntu, Debian and some others into the box; Raspberry Pi image or `download.iiab.io` on a Linux PC. Package-based; no signing or rollback story found.
- **Hardware:** Raspberry Pi mainly (about $35), Linux PCs.
- **Apps:** "almost 40" apps (site); plug-in model through its installer roles.
- **AI:** none seen. **Offline:** designed for it, no account.
- **Community:** iiab/iiab 2.1k stars, push 2026-12-06; FAQ with 50+ answers.
- **Licence:** GPL-2.0 (GitHub). **Price:** free. **Love:** broad content, proven in schools. **Complain:** not evidenced today.
- **Latest release:** release-8.2, 2025-01-01 (GitHub API; nearly two years old, though the repo is active).

### 1.14 Kiwix and Kiwix Hotspots

- **What it is:** The offline reader that powers most of this category (Wikipedia and many libraries as ZIM files), plus ready-to-run Pi images and a Pi hotspot shop.
- **Who / money:** Kiwix (Swiss non-profit; donations and shop sales).
- **Base OS / build:** Raspberry Pi image with content; Kiwix tools are GPL-3.0 (kiwix-tools 3.8.2, 2026-03-02; libkiwix 14.2.1, 2026-05-11).
- **Hardware/price (CHF, shop read 2026-12-07):** Hotspot bundles (hardware plus content) CHF 280 to 330; no empty-hotspot listing found on the shop page; OS-only images CHF 25 to 40 (Preppers Premium 512 GB: CHF 40; Computer, Medical and Preppers images CHF 25), page re-read 2026-12-07.
- **Apps:** Reader only, content bundles. **AI:** none. **Offline:** total, no account.
- **Licence:** GPL-3.0 (software); content licences vary per ZIM. **Love/complain:** not collected.

### 1.15 PrepperDisk

- **What it is:** A pocket Raspberry-Pi-class Wi-Fi hotspot with a 512 GB offline library (Wikipedia, medical, repair manuals, maps, about 60,000 books).
- **Who / money:** Small US company; hardware sales, optional warranty ($27).
- **Base OS / build:** Not stated on the site (**UNVERIFIED**); the SD-card version needs a Pi 3B or newer. Content updates download when online; no signing detail.
- **Hardware / price:** Premium $297; preloaded SD card $169; solar and EMP-bag add-ons $23 to $125. Claims 4.8 stars from 145 reviews and "more than 8,100 households" (vendor claims).
- **Apps:** Browse-only library plus your own files over USB. **AI:** none. **Offline:** yes, no cloud account, no monthly fee.
- **Licence:** software licence not stated. **Love:** works as described, battery life. **Complain:** one Reddit commenter says most content is free to build yourself (search result summary); the site banner says orders ship in January.

### 1.16 Project N.O.M.A.D. (Crosstalk Solutions)

- **What it is:** Paste one command on Ubuntu and get a web dashboard that installs offline Wikipedia, maps, courses, notes and a local AI.
- **Who / money:** Crosstalk Solutions (US networking firm); the site says it is free, with no subscriptions or paywalls, funded by donations (projectnomad.us, read 2026-12-07); creator pack videos sold under a non-commercial licence.
- **Base OS / build:** Docker apps on Ubuntu 26.04/24.04 or Debian 12; no image, no A/B; README says it "includes no authentication" and installs on any Debian-based OS (Ubuntu 26.04 recommended; 24.04 and Debian 12 supported) [raw.githubusercontent.com/Crosstalk-Solutions/project-nomad/main/README.md, 2026-12-07]; update signing **UNVERIFIED**.
- **Hardware:** README minimum 4 GB RAM (the stack without AI runs under 1 GB, about 5 GB disk); with the AI Assistant about 25 GB disk, 32 GB RAM and an RTX 3060-class GPU recommended. "x86 only" from the earlier profile is **UNVERIFIED** (the README only says Debian-based).
- **Apps:** Kiwix, Ollama, Qdrant, Kolibri and more; Supply Depot for extra apps.
- **AI:** Shipped: local chat via Ollama (or any OpenAI-compatible local server such as LM Studio or llama.cpp) with retrieval over the library (open issue #1546 on wrong answers with cited archives). Local only.
- **Offline:** yes after downloads; no account. **Security:** no login by design (README), so anyone who can reach the port can use it; the "install or delete apps" detail is from the earlier profile, not re-tested.
- **Community:** 45,043 stars, push 2026-12-07. **Licence:** Apache-2.0 (software). **Price:** free.
- **Love:** zero to usable in minutes. **Complain:** open issues are about indexing speed and answer quality (#1595, #1546).
- **Latest release:** v1.35.2, 2026-11-24.

### 1.17 DigiPi and HamPi (ham-radio images)

- **What it is:** Ready-made Raspberry Pi images for amateur radio: digital modes, APRS, Winlink email, AX.25 networking.
- **Who / money:** DigiPi by KM6LYW Radio; the full bootable image goes to Patreon supporters and the maker asks it not be reposted. HamPi: not researched, **UNVERIFIED**.
- **Base OS / build:** Linux SD image (base distro not stated on page). **Hardware:** Pi 3B+, 3A+, 4, 5, Zero 2 W; radios via USB or audio boards (DigiRig, AIOC and others).
- **Apps:** APRS WebChat, digipeater, iGate, Winlink, FT8, JS8Call, FLDigi, SSTV, Hamlib. **AI:** none.
- **Offline:** radio-only; **a radio licence is generally needed** to transmit.
- **Licence:** bundled software open; the image is paywalled. **Price:** Patreon tier (amount not read). **Latest release:** 2.2-1 (stable, Sept 2026 per site); 2.3-Beta5 available.

### 1.18 Sahana Eden (disaster response)

- **What it is:** Open-source software for aid groups to manage people, shelters, supplies and cases; moved toward case management and a developer toolkit.
- **Who / money:** Sahana Software Foundation and implementing groups in Germany, Sweden, Poland; donation link. The money model is **UNVERIFIED**.
- **Base OS / build:** Python web app; install is your job. No image. **Hardware:** server-class; not published on page.
- **Apps:** Templates and modules; Eden ASP is "a base for professional teams" (site). **AI:** none. **Offline:** self-hostable.
- **Community:** the GitHub repo `sahana/eden-asp` shows 38 stars (the main codebase may be elsewhere, **UNVERIFIED**); release 6.3, 2026-11-10.
- **Licence:** MIT. **Price:** free. **Love/complain:** not collected.

---

## 2. Comparison table

| Name | Kind | Base / build | Open licence | Price (verified?) | AI shipped | Offline, no account | Update + rollback | Size signal | Latest (date) |
|---|---|---|---|---|---|---|---|---|---|
| TAK clients | map apps | Android/iOS/Windows apps | GPL-3 (ATAK-CIV) | free | no | yes (account for download UNVERIFIED) | store | atak-civ 316 stars | 5.5.1.8 (2025-10-28) |
| TAK Server | server | Java 17 + Postgres | GPL-3 text | free | no | yes | package, none | 722 stars | 5.7-14 (2026-04-03) |
| OpenTAKServer | server | Python script on Ubuntu/Pi | GPL-3 | free | no | yes | script, none | 405 stars | 1.8.4 (2026-12-02) |
| FreeTAKServer | server | pip/Docker | EPL-2 | free | no | yes | none | 969 stars, stalled | v2.2.1 (2024-05-10) |
| CloudTAK | web client | Docker/AWS | AGPL-3 | free | no | partly (AWS for full) | n/a | 142 stars | 14.10.0 (2026-12-05) |
| Meshtastic | LoRa mesh | firmware | GPL-3 | free; radios ~$20-100 (UNVERIFIED) | no | yes | re-flash | 8.7k stars | v2.7.26 (2026-06-24) |
| MeshCore | LoRa mesh | firmware | MIT | free | no | yes | re-flash | 4.2k stars | 1.19.0 (2026-12-03) |
| Reticulum stack | net stack | Python | custom, bans AI-training and harm | free | no | yes | pip | 7.8k stars | 1.6.2 (2026-12-02) |
| goTenna (Forterra) | radios | closed | proprietary | quote only | no | yes | unknown | commercial | n/a |
| Beartooth | radios | closed | proprietary | $2,498 pair (sold out) | no | yes | unknown | commercial | n/a |
| Garmin inReach | satellite | closed | proprietary | ~$450-500 + plan (UNVERIFIED) | no | needs Garmin account | vendor | n/a | n/a |
| Starlink | uplink | closed | proprietary | $149-199 + $55-175/mo (secondary) | no | needs account | vendor | n/a | n/a |
| Internet-in-a-Box | box installer | Pi OS/Debian/Ubuntu | GPL-2 | free | no | yes | none found | 2.1k stars | 8.2 (2025-01-01) |
| Kiwix hotspots | content box | Pi image | GPL-3 | CHF 15-330 | no | yes | image swap | non-profit | tools 3.8.2 (2026-03-02) |
| PrepperDisk | content box | Pi, OS not stated | not stated | $169-297 | no | yes | content refresh | 8,100 households (claim) | n/a |
| Project NOMAD | content + AI | Docker on Debian-based OS | Apache-2 | free | yes, local | yes | opt-in auto-update, no OS rollback | 45k stars | v1.35.2 (2026-11-24) |
| DigiPi | ham image | Pi Linux | mixed, image paywalled | Patreon | no | yes | image | small | 2.2-1 (2026-09) |
| Sahana Eden | aid software | Python web app | MIT | free | no | self-host | none | small | 6.3 (2026-11-10) |

---

## 3. Patterns worth taking (copy the idea, never the code)

1. **One-line "tactical server on a Pi" install** (OpenTAKServer, installer scripts, github.com/brian7704/OpenTAKServer): make our TAK bridge on by default on a Pi image with one switch. Matches D-032.
2. **Role-based mesh nodes** (MeshCore: companion vs repeater vs room server, github.com/meshcore-dev/MeshCore): model radio nodes by role in the OneMind map, not "all nodes equal". Feeds D-044.
3. **Radio-agnostic transport layer** (Reticulum: one stack over LoRa, Wi-Fi, packet radio, internet, github.com/markqvist/Reticulum): design the OneMind radio gateway as pluggable links. Use as a design reference only; licence blocks code reuse.
4. **Content bundles by purpose and size** (Kiwix: Preppers 200 GB, Medical 64 GB, Computer 200 GB; get.kiwix.org/en/shop): "kits" for the Market with sizes shown up front. PrepperDisk shows people will pay $169-297 for exactly that.
5. **"Works with no account, no monthly fee, no end-of-life date"** as a printed promise (prepperdisk.com): put it on our site as a checkable commitment.
6. **Power story is part of the product** (PrepperDisk: runs from power bank, car, solar, hand crank): publish watts and runtime for each box image.
7. **Bridge into TAK from plain data** (CloudTAK ETL: bring non-TAK feeds in): let OneMind devices and sensors appear as CoT dots.
8. **Per-app rename-aside, health check, roll back** (NOMAD, earlier profile): already in our plan (CORE-UPDATE-6); keep it.
9. **Ham-radio app bundles** (DigiPi: APRS, Winlink, FT8 on one image): a "Radio kit" Market bundle for licensed users.

## 4. Where OneMind is already stronger (checked against the repo)

Only claims I could tie to the repo are listed. STATUS.md has many "todo" rows, so "stronger" means built or designed with working code, as stated.

| Claim | Evidence | How far along |
|---|---|---|
| A/B image with health-gated rollback on Debian 13 (RAUC) | docs/leap/STATUS.md row for PR #10 "OS image build (BM0/BM1): Debian 13, RAUC, health gate, QEMU battery"; os/secureboot/README.md describes the health gate | merged and tested in QEMU. **Downgraded:** "signed" is not yet true in practice, since the real signing keys come from the founder's ceremony (os/secureboot/README.md, "What the founder's signing ceremony must add"); Pi 5 signed image (PLAN-E10) is todo |
| Mesh with our own coordinator (Headscale + DERP) and NATS leaf | STATUS.md CORE-NET-P1 (PR #37) done | Done for IP mesh; radio mesh is separate (see section 5) |
| Decision to be TAK native, with TAK Server as an optional app | docs/DECISIONS.md D-032; design in docs/architecture/TAK-NATIVE-COT-BRIDGE.md | Design only; PLAN-E14 "TAK field kit preview" is parked and the bridge (#1260) still needs real work |
| AI never acts without human approval | locked in D-027/D-028 and repo rules | Policy locked; every competitor here has either no AI or no approval layer (NOMAD has none stated) |
| Accounts and sign-in (passkeys optional) | D-034; UMB-ACCT rows | Largely todo in STATUS.md |
| Radio code exists in the gateway | core/tests/test_oneradio.py and test_radios.py exist | Only test files (198 and 168 lines) were confirmed; maturity UNVERIFIED |

Against these specific competitors we beat on: **A/B rollback with a health gate** (no one here has it; image signing is designed and rehearsed but not live until the key ceremony), **an approval gate on AI**, **one account and permission model** (designed only: the UMB-ACCT rows are still todo in STATUS.md, so this is a planned edge, not a built one; NOMAD has none; OTS has certificates only) and **one box instead of six gadgets** (once the radio and TAK pieces ship).

## 5. Where they are ahead of us (honest)

- **TAK interoperability today.** OpenTAKServer already speaks to ATAK, WinTAK, iTAK, TAKAware, TAKX and CloudTAK, with 1.8.4 shipped five days ago. Our bridge is a design plus an unfinished PR.
- **Radio hardware and community.** Meshtastic has 8.7k stars and a large node base; MeshCore 4.2k and fast releases. We have neither a firmware nor a vendor-approved radio list in the repo that I could verify.
- **Content boxes you can buy now.** PrepperDisk ($169-297) and Kiwix hotspots (CHF 280-330) ship, with content curated and a power story. Our offline-content bundle ("Market kits and one-step image installs") is listed as not built.
- **Mindshare for offline-AI-in-a-box.** NOMAD got to about 45k stars in about 17 months (repo created 2025-06-24) with a single install command; we have no public install today.
- **Field-proven radios and satellite.** goTenna/Forterra, Beartooth, inReach and Starlink are used in real emergencies; we can only integrate them.
- **Old hardware.** Pi and x86 PCs are covered by most competitors; our Pi 5 image is not done (PLAN-E10) and "run on almost any machine" is a claim to prove.

## 6. Threat rating (0 = ignore, 5 = could take our users)

| Competitor | Rating | One-line reason |
|---|---|---|
| Project NOMAD | **4** | Same promise (offline + local AI), huge momentum, Apache licence means they can copy us too; weak on security so we can beat it with proof. |
| OpenTAKServer + TAK Server | **4** | TAK users get a full tactical stack on a Pi today; if our bridge is late we lose the field-team market. |
| Meshtastic | 3 | Defines "off-grid radio" for hobbyists; we should integrate, not compete. |
| MeshCore | 3 | Likely the better mesh at scale and growing fast; a risk if we pick the wrong radio base. |
| PrepperDisk | 3 | Real product, paying customers, simple; we need a content kit to answer it. |
| Kiwix hotspots/images | 2 | Supplier and partner more than rival; our offline library should use Kiwix. |
| Reticulum stack | 2 | Best design, but custom licence and one maintainer keep it niche. Study, don't depend. |
| Internet-in-a-Box | 2 | Broad education content; slow release pace (8.2, Jan 2025) and Pi-first. |
| CloudTAK | 2 | Good browser client, but AWS-tied. |
| Beartooth | 2 | Very expensive ($2,498 pair); a hardware partner via the ATAK plugin. |
| goTenna (Forterra) | 1 | Defence-only, quote pricing; not a family product. |
| Garmin inReach | 1 | Complementary: SOS and texting. Subscription and account contradict sovereignty. |
| Starlink | 1 | Complementary uplink, never a dependency. |
| FreeTAKServer | 1 | No commit since 2024-10-29. |
| DigiPi / HamPi | 1 | Niche for licensed hams; a Market bundle idea, not a rival. |
| Sahana Eden | 1 | Different customer (aid organisations). |

## 7. What to watch next year

- **TAK Server and ATAK releases on GitHub** (TAK Product Center): a public, GPL-3 server means a TAK-native competitor can bundle it. Watch for a ready-to-run image.
- **MeshCore vs Meshtastic**: which one OpenTAKServer and ATAK plugins pick up first (OTS issue #459 asks for MeshCore); decide our radio default after that.
- **NOMAD**: whether it adds an image, a login, Arm and Pi support, or a mesh/TAK module. Any of them closes our gap.
- **Reticulum 1.x**: licence changes, a second implementation (microReticulum, Reticulum-Go) under a standard licence would unlock reuse.
- **PrepperDisk and Kiwix**: new hardware (Pi 5 NVMe), prices, and any AI search added to the library.
- **Satellite-to-phone services** (Starlink direct-to-cell, Garmin): they erode the need for local radios for casual users (opinion, not sourced).

## 8. Items not confirmed (UNVERIFIED list)

tak.gov distribution terms and WinTAK/iTAK licences (site refused my fetch); TAK Server RAM minimum; Meshtastic hardware prices and security details; goTenna/Beartooth user complaints; Garmin and Starlink official prices (their pages returned no figures); HamPi (not researched); PrepperDisk base OS and software licence; Sahana Eden's main repository and funding; FreeTAKServer's money model; CloudTAK's owner; whether our radio code is production-ready. Any decision touching these should re-check first.

## 9. Sources (all read 2026-12-07)

GitHub repos and API: brian7704/OpenTAKServer; FreeTAKTeam/FreeTakServer; TAK-Product-Center/Server and atak-civ; dfpc-coe/CloudTAK; meshtastic/firmware, Meshtastic-Android, Meshtastic-Apple; meshcore-dev/MeshCore; markqvist/Reticulum (and LICENSE), Sideband, NomadNet; iiab/iiab; kiwix/kiwix-tools, libkiwix; Crosstalk-Solutions/project-nomad; sahana/eden-asp. Websites: get.kiwix.org/en/shop; prepperdisk.com; forterra.com/gotenna; beartooth.com; digipi.org; internet-in-a-box.org; meshtastic.org/docs/introduction; sahanafoundation.org/eden; en.wikipedia.org/wiki/MeshCore. Secondary (prices, opinion): notebookcheck.net, keeptrack.space, rvmobileinternet.com, rei.com, irab.github.io/mesh, hackaday.com/2025/12/06, xebia.com/blog/meshtastic-to-meshcore, simeononsecurity.com. Earlier profile: research-output/02-competitors/project-nomad.md (2026-11-11).

Fact-check 2026-12-07: 25 claims re-checked, 11 corrected.
