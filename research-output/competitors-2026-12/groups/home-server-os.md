<!-- SPDX-License-Identifier: Apache-2.0 -->
# Home server and personal cloud operating systems: competitor group report

**Read on:** 2026-12-07 (all "read" dates below are this day unless stated) · **Group:** 11 products · **Builds on:** `research-output/02-competitors/*.md` (Nov 2026 teardowns; not repeated, only updated) · **Locked decisions respected:** D-001 (Apache-2.0), D-007 (Debian 13 base).

> ### The answer first (for Zeus)
> 1. **Nobody in this group has what OneMind is building as a whole.** Each has a slice: umbrelOS has the best polish and now a real AI-agent door (MCP); Olares has Kubernetes and local AI; StartOS has signed everything and owner-chosen keys; ZimaOS has the A/B updates; YunoHost/FreedomBox/OpenMediaVault have the long Debian track record. None of them combines signed A/B image + health-gated rollback + app scan gate + human approval for AI + offline map + mesh/TAK.
> 2. **The closest threat is umbrelOS (4/5)**, then **Olares (3.5/5)**. They own the "plug in a box, click apps" feeling and sell real hardware. Umbrel's licence (PolyForm Noncommercial) requires a licence from Umbrel before anyone sells hardware with it, so a commercial fork is blocked unless Umbrel agrees.
> 3. **The weak spot in the whole group is safety and sovereignty depth**: most update themselves with no automatic rollback, several ask for an outside account or cloud service for some features, and none has a human-approval gate for AI actions. That is where OneMind should keep pushing.
> 4. **Honest caveat:** several of the strongest OneMind claims below depend on features still marked "in progress" or "review" in our own tracker (see section "Where OneMind is already stronger"). The tracker file is dated 2026-11-21, so it is stale; check live status before using these in marketing.

Terms used once: **A/B image** = two copies of the OS on disk; update goes to the spare copy, and the box falls back if it will not boot. **MCP** = a standard door that lets AI agents (Claude, Codex) call a product's tools. **Secure Boot** = firmware only starts software signed by a trusted key. **SSO** = one login for all apps.

---

## 1. Profiles

### 1.1 umbrelOS (Umbrel, Inc.)
- **What it is.** A home-server OS with a polished browser desktop, one-click apps, photos, multi-user, RAID and an MCP server. The closest rival to OneMind's "box" idea. Source: https://github.com/getumbrel/umbrel (read 2026-12-07).
- **Who makes it / money.** Umbrel, Inc. Sells Umbrel Home (up to 4 TB storage) and Umbrel Pro (4 NVMe slots, up to 32 TB) [https://umbrel.com]. Prices: UNVERIFIED. umbrel.com (re-read 2026-12-07) shows only "From" with no figure for Home or Pro; the earlier $699 (Pro) and $419 (Home) figures came from search snippets and could not be confirmed. Commercial use such as selling pre-built servers with umbrelOS needs a licence from Umbrel [GitHub README, re-read 2026-12-07].
- **Base OS / build.** Debian 13, read-only A/B image built with Rugix, one TypeScript daemon (`umbreld`), Docker Compose apps (our earlier teardown, `02-competitors/umbrelos.md`, 2026-11-10). Stable 2.0.1 still had weak update verification then; the 2.1 betas add signed manifests (`manifest.txt` + `.sig` + OpenTimestamps) and **reproducible builds** from Beta 1 (3 Nov) [https://github.com/getumbrel/umbrel/releases]. Release commits are GPG-signed. Secure Boot: UNVERIFIED.
- **Hardware.** Min: dual-core 64-bit Intel/AMD, 4 GB RAM (8 GB+ recommended), 32 GB boot drive; Raspberry Pi 5 booting from NVMe/USB (not microSD); any EFI VM. RAID ("FailSafe") needs 2+ drives. GPU acceleration for NVIDIA/AMD/Intel on x86 [README]. Sells its own boxes; also ships the same image for DIY.
- **Apps / extensibility.** App Store: "over 300" per README, "400 more" per site (numbers differ; both read 2026-12-07). Apps are Docker Compose; community app stores exist. Developer experience: published app format on GitHub.
- **AI.** Shipped: MCP server in 2.0 (22 Sep) so agents (Claude Code, Codex, Cursor, OpenClaw) can install apps, organise files, troubleshoot; per-agent revocable tokens: UNVERIFIED this pass (README says access is limited to what the user grants). 2.1 Beta 2 (25 Nov) added on-box Smart Search (find photos/files by description) and extended MCP access to photos and file contents; agents using virtual Machines came earlier, in 2.0.0 Beta 2 (17 Sep). Checked against https://github.com/getumbrel/umbrel/releases on 2026-12-07. AI apps in the store (Ollama, Open WebUI, Hermes Agent, LocalAI, etc.) [umbrel.com]. "Ask an AI agent to set it up" is Beta. Local, not cloud. No per-action human approval documented (UNVERIFIED either way).
- **Offline / sovereignty.** Runs locally; remote access options exist (Tor fix noted in 1.7.4). Account required: UNVERIFIED. Telemetry: UNVERIFIED. Owner keys: update-signing keys are Umbrel's, not the owner's.
- **Security / privacy.** Per-agent tokens; automatic HTTPS (2.0); SSH off by default on new installs (2.1 Beta 3). Kernel CVE patches shipped quickly (2.0.1, 1 Nov).
- **Customization / community.** GitHub stars 12,682 (API, 2026-12-07); active forum https://community.umbrel.com. Users extend through apps and community stores; the OS itself is not meant to be forked commercially.
- **Licence.** PolyForm Noncommercial 1.0.0 (source-available, **not open source**) [README; the GitHub API reports NOASSERTION]. Study patterns only.
- **Price.** OS free for personal use; hardware as above.
- **Loves.** Design and ease; photos app; Mac/iPhone/Android clients; reviewers praise storage improvements [https://nascompares.com/news/umbrel-2-0-beta-now-available-better-worse-the-same].
- **Complains.** After the 2.0 upgrade: Bitcoin/Electrs/Lightning "not running" on a Pi 4 [https://community.umbrel.com/t/bitcoin-electrs-lightning-not-running-after-update-to-umbrelos-2-0/25570]; drives not detected (SATA behind HBA); high temperatures; restore from SMB hanging at onboarding [forum search 2026-12-07; snippets only, resolution UNVERIFIED].
- **Latest release.** Stable 2.0.1 (2026-11-01); 2.1 Beta 3 (2026-12-04) [releases page].

### 1.2 CasaOS (IceWhale)
- **What it is.** A dashboard and Go services you install on top of an existing Linux with one command; the free predecessor to ZimaOS. Source: https://github.com/IceWhaleTech/CasaOS.
- **Maker / money.** IceWhale Technology, sells ZimaBoard/ZimaCube hardware (see 1.3). CasaOS itself earns nothing directly.
- **Base / build.** Package on top of Debian/Ubuntu etc.; no image, no A/B. Updates download a script from IceWhale's server (our teardown 2026-11-11).
- **Hardware.** Whatever your Linux runs on; ARM supported historically (UNVERIFIED current).
- **Apps.** Docker Compose with an `x-casaos` block; app store; community stores.
- **AI.** None shipped (UNVERIFIED beyond store categories).
- **Offline / sovereignty.** Local; no account needed (UNVERIFIED for current build).
- **Security.** Weak: update-as-root script; no signing documented.
- **Community.** 37,820 stars (2026-12-07), very large, but latest release v0.4.15 is dated 2024-12-19; the last push was 2026-11-17. Forum thread "Has CasaOS been abandoned?" (Feb 2026) [https://community.zimaspace.com/t/has-casaos-been-abandoned/4606].
- **Licence.** Apache-2.0 (code reusable under D-001).
- **Price.** Free.
- **Loves.** Simplicity, huge install base. **Complains.** Stagnation (above).
- **Latest release.** v0.4.15, 2024-12-19.

### 1.3 ZimaOS (IceWhale)
- **What it is.** The appliance version of the same dashboard: its own image, x86 only, NAS and apps. Source: https://www.zimaspace.com/zimaos and https://github.com/IceWhaleTech/ZimaOS.
- **Maker / money.** IceWhale: hardware (ZimaBoard, ZimaBlade, ZimaCube; prices UNVERIFIED, the OS page lists none) plus a **$29 lifetime licence** for unlimited disks/users [zimaspace.com/zimaos]. Free tier: up to 4 disks and 3 members (verified 2026-12-07).
- **Base / build.** Buildroot-based image with RAUC A/B and GRUB, 3 boot tries (our teardown 2026-11-11, from code). Signing/Secure Boot: UNVERIFIED this pass.
- **Hardware.** Any x86-64; 4 GB RAM (8 GB recommended); 16 GB for the OS [page]. No ARM/Pi. Thunderbolt direct connect on ZimaCube Pro.
- **Apps.** Docker Compose; app store; developer mode on the free tier. Count not stated on the page.
- **AI.** Real but narrow: the Photos/Gallery app has on-box natural-language and in-image-text search, memories and map browsing (1.8.0, 2026-10-15), multilingual in 1.8.1 (2026-12-02), models unload when idle [https://github.com/IceWhaleTech/ZimaOS/releases]. No agent/MCP found (UNVERIFIED).
- **Offline.** Self-generated device identity; "no emails, phone numbers or platform logins required" [zimaspace.com/zimaos].
- **Security.** Locked-down host (cannot install host packages; vendor says use containers) per forum reply [https://community.zimaspace.com/t/interim-feedback-thoughts-on-zimaos-casaos/8288]. 1.8.1 fixed nine CVEs via updated certificate store.
- **Community.** ZimaOS repo 3,224 stars; own forum.
- **Licence.** **No licence detected in the repo** (GitHub API license: null, 2026-12-07; our teardown agreed): treat as proprietary-for-reading; patterns only.
- **Loves.** Easy NAS plus apps on cheap hardware. **Complains.** Move from "free" to paid tiers at 1.5.0 caused community worry [https://www.notebookcheck-ru.com/ZimaOS-1-5-0-stanovitsja-platnoi-soobshchestvo-reagiruet-s-razocharovaniem.1123079.0.html, secondary, Russian]; closed host [forum link above]; CasaOS neglect.
- **Latest release.** 1.8.1 (2026-12-02).

### 1.4 Olares (Beijing-based Bytetrade / "beclab")
- **What it is.** A personal-cloud OS on Kubernetes (k3s), with an app Market, per-person accounts, an AI agent (Lares) and local AI tooling. Source: https://github.com/beclab/Olares, https://www.olares.com.
- **Maker / money.** Company behind it sells **Olares One**: Intel Core Ultra 9 275HX, RTX 5090 Mobile GPU, 96 GB RAM, 2 TB NVMe, listed **$4,699** (site still showed a $300 Black Friday saving ending 2 Dec when read 2026-12-07, so the current price may differ) [olares.com]. Also "Olares Space" cloud services for optional backup storage and billing [docs overview]. Who funds it: UNVERIFIED.
- **Base / build.** An installer on top of **Ubuntu 22.04 to 25.04 or Debian 12/13** [GitHub README]. Not an image: no A/B, no automatic rollback; upgrades retry forward; update integrity was an MD5 from the same server (our teardown 2026-11-10; re-check in 1.12.x UNVERIFIED).
- **Hardware.** Linux script: 4+ cores, 8 GB RAM available, 150 GB SSD (fails on HDD); GPU optional [README]. Raspberry Pi "not for production" (teardown). NVIDIA focus; GPU pooling with time-slicing and memory-slicing modes.
- **Apps.** Market with Helm-chart style apps and a strict manifest; count not published on pages read (UNVERIFIED). Developer guide exists.
- **AI (most ambitious here).** Shipped per README for 1.12.x: Model Console and local model catalog, GPU pooling, local image/video generation, local transcription/speech, **Agent Skills** so external agents (e.g. OpenClaw on local models) drive the box through `olares-cli`, and Lares, a built-in assistant for research/file tasks. Local; whether any step needs approval: UNVERIFIED.
- **Offline / sovereignty.** An **Olares ID** is required: the docs say it is "used to activate and access Olares" and is created in the LarePass phone client [https://www.olares.com/docs/manual/get-started/create-olares-id.html, read 2026-12-07]. Whether activation needs internet: UNVERIFIED (the page does not say).
- **Security.** Per-app namespaces, network policies, SSO (teardown). Agent privilege was a concern in our teardown.
- **Community.** 5,408 stars (API, 2026-12-07); forum, Discord [olares.com].
- **Licence.** AGPL-3.0 (API), with a leftover non-commercial `LICENSE.md` noted in our teardown. Patterns only.
- **Price.** OS free; hardware $4,699.
- **Loves / complains.** UNVERIFIED this pass (no forum threads read). Price and 150 GB/8 GB floor are the obvious barrier.
- **Latest release.** 1.12.8 is the version shown on the README as latest; its date (2026-11-16) is UNVERIFIED. GitHub also lists daily 1.12.9 pre-releases (latest 1.12.9-20261206, 2026-12-07) [https://api.github.com/repos/beclab/Olares/releases].

### 1.5 YunoHost
- **What it is.** Debian packages that turn a Debian machine into a home server with web admin, SSO (LDAP), email and an app catalog. Source: https://github.com/YunoHost/yunohost.
- **Maker / money.** Volunteer association; donations (details UNVERIFIED this pass).
- **Base / build.** Package-based on Debian; OS updates by `apt` in place; no A/B. App upgrades take an automatic safety backup and restore on failure (teardown 2026-11-11). Stable line 12.1.x on Debian 12 (12.1.43, 2026-11-18); **13.0.11 on Debian 13 tagged 2026-11-18, not flagged as a pre-release** in the GitHub releases API (read 2026-12-07); the earlier teardown called 13.0.9 testing, so whether YunoHost itself calls 13 stable: UNVERIFIED.
- **Hardware.** Any Debian machine, ARM boards included (current requirement page returned empty: UNVERIFIED specifics).
- **Apps.** Large community catalog of packaged apps (exact number UNVERIFIED); each app is a script-based package.
- **AI.** None shipped (UNVERIFIED).
- **Offline.** Self-hosted; mail/domain features want internet DNS; no account.
- **Security.** Standard Debian security plus fail2ban/LDAP; no image signing beyond apt.
- **Community.** 3,004 stars; active forum (exact UNVERIFIED).
- **Licence.** AGPL-3.0. **Price.** Free.
- **Loves.** Longevity (since 2014), SSO and mail. **Complains.** Slow Debian jumps; OS upgrades are risky.
- **Latest release.** debian/13.0.11 (2026-11-18).

### 1.6 FreedomBox (Debian project / FreedomBox Foundation)
- **What it is.** An official Debian "pure blend" for non-experts: a web panel to run VPN, chat, file sharing, wiki, Kiwix offline Wikipedia. Source: https://freedombox.org.
- **Maker / money.** Non-profit FreedomBox Foundation; donations; partners sell hardware (Olimex Pioneer Edition; Libre Crafts) [freedombox.org].
- **Base / build.** Debian packages; automatic unattended updates and automatic distro upgrades; btrfs snapshot first if you chose btrfs (teardown 2026-11-11). Package 26.15 on 2026-11-02 per teardown. No A/B image.
- **Hardware.** "Cheap hardware of your choice"; its own board has 1 GB RAM (teardown). No published minimum on the page.
- **Apps.** About 70 modules (teardown); no store model comparable to Umbrel.
- **AI.** None. **Offline.** Very sovereignty-oriented; designed to work without cloud.
- **Security.** Debian security team patches; firewall managed.
- **Licence.** AGPL-3.0-or-later. **Price.** Free.
- **Loves.** Principles, Debian pedigree. **Complains.** Dated UX, slow adoption (teardown, no forum links read this pass: UNVERIFIED).
- **Community.** Small; star count UNVERIFIED (hosted on Debian Salsa).
- **Latest release.** 26.15 (2026-11-02, from earlier teardown).

### 1.7 Start9 StartOS
- **What it is.** A personal-server OS plus Start9-made hardware, for privacy and Bitcoin people; sells "own your cloud" as a movement. Source: https://start9.com, https://github.com/Start9Labs/start-technologies.
- **Maker / money.** Start9 Labs sells Server One (2026) and a RISC-V router with StartWRT; **$200/year Premium Support** (first year included with the hardware), supported by "Dux" AI agent plus staff; business services for companies [start9.com]. Exact hardware prices: UNVERIFIED (not shown; Black Friday 15%/20% off noted).
- **Base / build.** Debian 13 base and one build for x86, ARM, RISC-V, Raspberry Pi and NVIDIA DGX Spark: from our teardown 2026-11-11 only; the repo README (re-read 2026-12-07) says just "Linux distribution", so UNVERIFIED this pass. No automatic OS rollback (teardown); data-disk key is fixed in source per the teardown (re-check UNVERIFIED). Every OS update and app package is **signed**, and the owner chooses which registries/keys to trust.
- **Hardware.** Server One, Server Pure (own firmware PureBoot), RISC-V router; broad DIY support.
- **Apps.** Registry model: services as `s9pk` packages with a developer SDK; other registries can be added. Count UNVERIFIED. rc.5 adds a "New Arrivals" section.
- **AI.** MCP server since 0.4.1 giving agents full admin power with no per-action approval: UNVERIFIED this pass (the repo README and start9.com do not mention MCP; claim rests on our earlier teardown only). No local LLM stack shipped by Start9 itself (UNVERIFIED).
- **Offline.** Strongest offline posture in the group: Tor/LAN access, cached registry listings (rc.5), no account.
- **Security.** Good signing; rolling kernel fixes; rc.5 tightens access/input checks.
- **Community.** start-technologies 2,007 stars (repo renamed from `start-os`; old name redirects); active forum/matrix (UNVERIFIED size).
- **Licence.** MIT per the repo's LICENSE ("(c) 2023 Start9 Labs"; third-party files per NOTICE.md) [https://github.com/Start9Labs/start-technologies, read 2026-12-07]. Reusable under D-001 except NOTICE.md items.
- **Loves / complains.** UNVERIFIED this pass (no threads read); teardown flags no rollback and the AI blast radius.
- **Latest release.** v0.4.3-rc.5 pre-release (2026-12-06): shared volumes (local, external, CIFS), UPS monitoring, registry sync; no stable 0.4.3 yet. Last stable read in teardown: 0.4.2 (2026-11-09) [https://github.com/Start9Labs/start-technologies/releases].

### 1.8 Cosmos Cloud (Cosmos-Server)
- **What it is.** One Go program installed with Docker that bundles app store, reverse proxy, login server, VPN, backups. Not an OS. Source: https://github.com/azukaar/Cosmos-Server.
- **Maker / money.** A solo developer; paid "Pro"/Constellation features (price UNVERIFIED).
- **Base / build.** Container on any Docker Linux. Self-update by file replacement after MD5 (teardown). No rollback.
- **Hardware.** Any Docker host incl. Raspberry Pi; no minimum published.
- **Apps.** Own app store plus Compose import; count not stated.
- **AI.** None. **Offline.** Local; no account.
- **Security.** Built-in SmartShield, anti-bot/DDoS, identity provider.
- **Community.** 6,205 stars; latest v0.24.1 (2026-11-29, API read; earlier teardown saw 0.23.4 as stable and 0.24 unstable).
- **Licence.** **Apache-2.0 plus Commons Clause 1.0** (cannot sell it or a service based on it; verified in README 2026-12-07; GitHub API says NOASSERTION). Not open source by OSI definition. Patterns only.
- **Price.** Free core.
- **Loves / complains.** UNVERIFIED this pass.
- **Latest release.** v0.24.1, 2026-11-29.

### 1.9 Runtipi
- **What it is.** A script-installed Docker app manager with a web app store, aimed at Pi and mini PCs. Source: https://github.com/runtipi/runtipi.
- **Maker / money.** Community project (monetization UNVERIFIED).
- **Base / build.** Compose stack on your Linux; app update saves old files and rolls back on failure; install script has no checksum (teardown 2026-11-11).
- **Hardware.** 64-bit Linux or Pi, 4 GB RAM (teardown).
- **Apps.** Separate app-store repo, GPL-3.0; count UNVERIFIED.
- **AI.** None. **Offline.** Local; no account.
- **Security.** README itself says no guarantee of security (teardown).
- **Community.** 9,759 stars.
- **Licence.** GPL-3.0. **Price.** Free.
- **Loves / complains.** UNVERIFIED this pass.
- **Latest release.** v4.12.0 is the newest tag (GitHub tags API, 2026-12-07); the 2026-10-31 date is UNVERIFIED.

### 1.10 Cloudron
- **What it is.** A commercial self-hosted app platform for Ubuntu servers with email, SSO, backups and automatic updates. Source: https://www.cloudron.io.
- **Maker / money.** German company; subscription: **Free = 2 apps; Pro 15 or 30 EUR; Max 25 or 50 EUR**, all printed as "per month", excluding VAT (the page shows two figures per plan and does not say which goes with the Monthly or Yearly toggle: UNVERIFIED); Max adds groups/roles, directory server, multiple backup sites, VPN-only app access [https://www.cloudron.io/pricing.html].
- **Base / build.** Install on fresh Ubuntu x86; GPG-signed updates; backup before every update, update skipped if backup fails (teardown). No image, no OS rollback.
- **Hardware.** x86 only; no ARM/Pi/Jetson (teardown).
- **Apps.** Large curated catalogue (count not on pricing page: UNVERIFIED); apps run with read-only system files and declare health URL and memory limits.
- **AI.** None found (UNVERIFIED). **Offline.** Needs internet for the app catalog and updates; subscription needed.
- **Security.** Strong app isolation; paid features for VPN-only apps.
- **Community.** Active forum (size UNVERIFIED); source on git.cloudron.io (GitHub API not found; stars n/a).
- **Licence.** "Cloudron Subscription licence"; source-available, not open source (teardown).
- **Price.** As above. **Loves / complains.** UNVERIFIED this pass.
- **Latest release.** Version 10.2.0 per teardown (date UNVERIFIED).

### 1.11 HexOS (Eshtek)
- **What it is.** A friendly "Command Deck" layer over stock TrueNAS Community Edition. Source: https://hexos.com, teardown 2026-11-11.
- **Maker / money.** Eshtek Inc. **Lifetime licence reported at $199** for early users, **$299** later, no free plan, per a forum thread only; hexos.com/pricing did not render its figures when re-read 2026-12-07, so all HexOS prices are UNVERIFIED [https://hub.hexos.com/topic/4078-black-friday-sale-for-new-users/].
- **Base / build.** TrueNAS (Debian-based, ZFS); iXsystems owns OS, kernel and updates. Installer is a TrueNAS ISO "HexOS" edition (teardown: 25.10.7, 2026-09-03). Signing is iXsystems', not Eshtek's.
- **Hardware.** x86 only; ZFS likes ECC and plenty of RAM (UNVERIFIED specifics).
- **Apps.** TrueNAS apps catalogue with a HexOS curated list (`eshtek/hexos-app-catalog`); updates held 7 days, restore points (teardown).
- **AI.** Local AI wizard that sizes models to your GPU and installs Ollama plus agents, including Hermes Agent (teardown); site shows Ollama as "AI Assistant" app.
- **Offline.** Until April 2026 backend was cloud-hosted; 1.0 moved to "Local" but sign-in still touched Eshtek's cloud (teardown). Account: effectively yes.
- **Security.** TrueNAS model. **Backup.** Encrypted "Buddy Backup" to a friend's box (teardown).
- **Community.** Docs repo 19 stars (small; the community is on hub.hexos.com). **Licence.** Command Deck proprietary; TrueNAS open (UNVERIFIED for Deck).
- **Loves / complains.** UNVERIFIED this pass.
- **Latest release.** Frequent; last confirmed 25.10.7 (2026-09-03).

### 1.12 OpenMediaVault (OMV)
- **What it is.** A Debian-based NAS: shares (SMB, NFS, FTP, rsync), disks, users, plugins; managed from a web UI. Source: https://github.com/openmediavault/openmediavault (read 2026-12-07).
- **Maker / money.** Volker Theile and a small team; donations and commercial support (UNVERIFIED). The site returned 403 to our fetch.
- **Base / build.** **OMV 8 "Synchrony" on Debian 13**, AMD64 and ARM64 only, 32-bit dropped because of the Salt dependency; direct upgrade from OMV 7 via `omv-release-upgrade` [https://www.cnx-software.com/2025/12/26/openmediavault-8-omv8-synchrony-released-for-64-bit-x86-amd64-and-arm-arm64-platforms-only/ (read via search snippet)]. Package-based; no A/B.
- **Hardware.** x86-64 and ARM64 (Pi etc.). Minimums UNVERIFIED.
- **Apps.** Plugins; Docker/Compose via plugin (UNVERIFIED current). No consumer app store.
- **AI.** None. **Offline.** Fully local, no account.
- **Security.** Debian updates; web UI with RBAC (UNVERIFIED depth).
- **Community.** 7,138 stars; large forum (size UNVERIFIED).
- **Licence.** GPL-3.0. **Price.** Free.
- **Loves.** Stability, low resource use. **Complains.** Plugin compatibility after major upgrades [cnx-software article] and dated UI (UNVERIFIED).
- **Latest release.** OMV 8 (about 2025-12-26 per article; current 8.x point release UNVERIFIED).

---

## 2. Comparison table

| Product | Base and update model | Rollback | Signed updates | HW sold | AI shipped | Account needed | Licence | Price | Stars |
|---|---|---|---|---|---|---|---|---|---|
| umbrelOS | Debian 13, read-only A/B (Rugix) | A/B, health check only "umbreld started" | 2.1 beta: yes; 2.0.1: weak | Home, Pro | MCP, Smart Search, AI apps | UNVERIFIED | PolyForm NC | Free personal; HW price UNVERIFIED | 12.7k |
| CasaOS | Package on any Linux | No | No | (via Zima) | No | No | Apache-2.0 | Free | 37.8k |
| ZimaOS | Buildroot + RAUC A/B, x86 | A/B, 3 tries | UNVERIFIED | ZimaBoard/Blade/Cube | Photos search | No | None stated | Free; $29 lifetime | 3.2k |
| Olares | Installer on Ubuntu/Debian, k3s | No (retries forward) | MD5 (teardown) | Olares One $4,699 | Lares, local models, Agent Skills | Olares ID required (docs) | AGPL-3.0 | Free; HW | 5.4k |
| YunoHost | Debian packages | App-level only | apt | No | No | No | AGPL-3.0 | Free | 3.0k |
| FreedomBox | Debian packages | btrfs if chosen | apt | Partner boards | No | No | AGPL-3.0+ | Free | n/a |
| StartOS | Debian 13 image, x86/ARM/RISC-V | No | Yes, owner picks keys | Server One/Pure, router | MCP (full admin) | No | MIT | Free; $200/yr support | 2.0k |
| Cosmos | Docker container | No | MD5 | No | No | No | Apache + Commons Clause | Free; Pro | 6.2k |
| Runtipi | Compose stack | App-level | No | No | No | No | GPL-3.0 | Free | 9.8k |
| Cloudron | Ubuntu install | Backup-gated | GPG | No | None found | Subscription | Subscription licence | Free(2 apps); 15-50 EUR | n/a |
| HexOS | TrueNAS (Debian) | TrueNAS boot envs (UNVERIFIED) | iXsystems | No | Local AI wizard | Cloud sign-in | Proprietary Deck | ~$199-299 once | small |
| OpenMediaVault | Debian 13 packages | No | apt | No | No | No | GPL-3.0 | Free | 7.1k |

Stars are GitHub API counts read 2026-12-07; "n/a" = not on GitHub or not read.

---

## 3. Patterns worth taking (patterns only; respect licences)

1. **Reproducible builds plus signed manifest with OpenTimestamps** (umbrelOS 2.1 Beta 1 and 2): anyone can rebuild the image and compare bit for bit. Fits our signed-release story. Source: https://github.com/getumbrel/umbrel/releases.
2. **Per-agent revocable tokens and separate permission for Photos vs folders** (umbrelOS MCP). We already have owner-only approvals; add the scope-per-agent UX in the dashboard. Source: same page.
3. **Owner chooses which registries and keys to trust** (StartOS). Matches "owner holds the keys"; offer extra Market registries the owner can add. Source: https://start9.com and teardown.
4. **Cached app-catalog listings available offline** (StartOS rc.5, 2026-12-06). Our Market should browse offline from the last sync.
5. **UPS monitoring with graceful shutdown (NUT)** (StartOS rc.5). Directly relevant to "doomsday-ready"; Debian has `nut` natively, so under "Debian native first" wire that package rather than build.
6. **No-backup-no-update and safety backup per app** (Cloudron, YunoHost, Runtipi). Already in our plan (restic pre-snapshot); make it visible in the dashboard.
7. **GPU pooling with time-slicing/memory-slicing** (Olares) for sharing one GPU among AI apps on k3s. Source: https://github.com/beclab/Olares.
8. **Agent Skills shipped with the CLI** (Olares): the CLI teaches external agents how to use it. Source: README.
9. **Update hold for 7 days plus restore points** for app updates (HexOS, teardown 2026-11-11).
10. **Buddy backup to a friend's box** (HexOS): encrypted peer backup suits the family/field-team idea.
11. **Models unload when idle; on-demand language packs** (ZimaOS 1.8.1) for modest hardware. Source: https://github.com/IceWhaleTech/ZimaOS/releases.
12. **Pricing that does not hold data hostage**: Cloudron stops updates if you stop paying; ZimaOS $29 lifetime; both keep the box working. Useful when we decide on paid support. UNVERIFIED that OneMind plans paid tiers.

## 4. Where OneMind is already stronger (checked against our repo)

> **Fact-check note 2026-12-07:** STATUS.md is dated 2026-11-21 and its rows disagree with each other (for example the mesh epic is "done" in one table and "in-progress" in another, and CORE-NET-1/3/6 still say todo). Code in `core/onemind_core` (mesh.py, scan.py, tak/, maptwin.py), `os/rauc`, `internal/host` and `internal/update` exists, but "exists" is not "proven on hardware". Every row below is therefore a claim about code that is merged, not a shipped, field-tested product.

Source for repo state: `docs/leap/STATUS.md` (dated 2026-11-21; many rows say "in-progress (rest unverified)"), `docs/DECISIONS.md`, earlier teardowns. Merged and marked **done** in the tracker: Debian 13 RAUC A/B image with health gate and QEMU battery (#10); TUF-verified updater with restic pre-snapshot (#15); gateway with owner-only approvals, ledger and audit chain (#9); app scan gate and `/mcp` (#24, #25); restic backup agent with three keys and emergency kit (#32); mesh (Headscale + DERP, NATS leaf) (#37).

| Claim | Evidence | Who we beat |
|---|---|---|
| **Health-gated rollback** (keep an update only after k3s and core pods are healthy) | #10 done; RAUC slots in `os/rauc` and slot-rollback code in `internal/host` (rollback.go, update.go) exist; exactly which health checks gate the keep decision was not re-read this pass (UNVERIFIED). umbrelOS health check is only "umbreld started" per teardown. ZimaOS also has RAUC A/B with 3 boot tries, so this is NOT a clear win over ZimaOS | umbrelOS (per teardown); package-based products have none. Not ZimaOS: equal on A/B, ours may be stronger on health gating (UNVERIFIED) |
| **Human approval for AI actions** | #9 owner-only approvals done; passkey-signed approvals still in progress (#41 partly merged). The comparison to StartOS and umbrelOS rests on teardowns; their MCP approval behaviour is UNVERIFIED this pass | StartOS (UNVERIFIED), umbrelOS (UNVERIFIED), Olares (UNVERIFIED): treat as a design difference, not a proven lead |
| **App scan gate before Market install** | #25 done (but 4 of 9 seed apps failed their own scan, per tracker) | Everyone in this group (none documented a comparable gate; absence of documentation is not proof) |
| **Own an Apache-2.0 core while some rivals restrict commercial reuse** | D-001; umbrelOS PolyForm NC and Cosmos Commons Clause verified 2026-12-07; Cloudron licence per teardown. CasaOS (Apache-2.0) and StartOS (MIT) are as open as we are | umbrelOS, Cosmos, Cloudron only |
| **Mesh/TAK/radio and offline map direction** | Code exists (`core/onemind_core/mesh.py`, `tak/`, `maptwin.py`; mesh image work in CHANGELOG #304); map and TAK are partly "not built" per Zeus's status. Competitor absence: none of the 11 pages read mention these (Cosmos and Olares have VPN/remote access, not TAK) | Direction only; do not claim as finished |

**Not yet safe to claim:** owner passkey (partial), LUKS2 data and k3s secret encryption (todo, CORE-SEC-5), signed audit checkpoints (todo), local update socket (in progress, #357), Secure Boot (Lane S started 2026-12-02).

## 5. Where they are ahead of us (honest)

- **Shipped polish and clients.** umbrelOS has Mac, iPhone, Android and Windows apps, photos, RAID/FailSafe, machines (VMs) and a 300-400 app store. We have a dashboard, phone app and desktop in progress.
- **Real hardware on sale.** Umbrel (Home, Pro), Olares (One), Start9 (Server One, router), IceWhale (Zima boards) sell boxes people can order today; our hardware path waits on the key ceremony and Dell install.
- **Local AI that works now.** Olares ships a model console, GPU pooling and generation; ZimaOS and umbrelOS ship on-box photo search; HexOS auto-sizes models to your GPU. Ours is a plan plus Hermes app.
- **Reproducible builds and signed betas** (umbrelOS 2.1) are ahead of our public release state (first signed release still pending).
- **Years of field use**: CasaOS (37.8k stars), Runtipi (9.8k), OMV (7.1k), YunoHost (since 2014), FreedomBox (Debian official). They have bug reports, forums and docs we do not yet have.
- **UPS monitoring, shared volumes, Thunderbolt direct connect** are shipped or in release candidates elsewhere.

## 6. Threat rating (0 = ignore, 5 = main rival)

| Product | Threat | Reason |
|---|---|---|
| umbrelOS | **4** | Same Debian 13 A/B recipe, strong brand, hardware on sale, MCP and AI search shipped; blocked from being forked by its licence, and weak on rollback and approvals. |
| Olares | **3.5** | Same k3s and Market idea with the deepest local-AI stack; held back by installer-on-Ubuntu design, 8 GB / 150 GB floor and $4,699 hardware. |
| StartOS | **3** | Best signing and owner-key model, MIT, multi-arch; small user base and no rollback, narrow Bitcoin/privacy audience. |
| ZimaOS | **2.5** | Same RAUC recipe, cheap hardware and $29 price; closed licence, x86 only, shallow AI. |
| HexOS | **2** | Good UX over TrueNAS and local AI wizard; depends on iXsystems and on a cloud sign-in. |
| Cloudron | **1.5** | Mature commercial product but x86 Ubuntu only and a subscription licence. |
| OpenMediaVault | **1.5** | Excellent NAS on Debian 13; not an app/AI platform. |
| CasaOS | **1.5** | Large install base that is the funnel into ZimaOS; code stalled since Dec 2024. |
| Runtipi | **1** | Hobby-grade installer, GPL; no OS. |
| Cosmos | **1** | One-person project, restrictive licence. |
| YunoHost | **1** | Loved by enthusiasts; slow Debian jumps and no image. |
| FreedomBox | **0.5** | Principled but slow; Debian-official makes it a possible ally, not a rival. |

## 7. What to watch next year

1. **umbrelOS 2.1 stable** (signing, reproducible builds) and whether Umbrel adds approvals for agent actions or sells a business tier. Also whether the licence changes.
2. **Olares** moving from installer to own image with A/B and signing, and whether Olares One ships in volume.
3. **StartOS 0.4.3 stable** and any automatic rollback; the Dux AI support agent as a model for support.
4. **ZimaOS** licence clarification and any agent/MCP support; CasaOS fate.
5. **YunoHost 13 reaching stable** and **OMV 8.x**; both validate Debian 13 as a base (D-007) and show pace of volunteer teams.
6. **Ubuntu-based rivals** (counted as competitors by Zeus) are covered in other group reports; for this group, note Olares and Cloudron both lean on Ubuntu.
7. **Regulatory and CVE cadence**: both Umbrel and Start9 patched kernel network CVEs within days (Nov to Dec 2026); our nightly Debian check must match that speed.

## 8. Unverified list (for the next pass)

Umbrel Home current price; whether umbrelOS needs an account; Secure Boot support across the group; ZimaOS update signing and hardware prices; Olares update-signing today, app count, user complaints, and funding; StartOS hardware prices and user complaints; YunoHost hardware page and donation figures; FreedomBox latest version and stars; Cloudron latest version and complaints, monthly vs yearly price; HexOS current price and licence of the Deck; OMV latest 8.x release and funding; Runtipi and Cosmos user complaints.

Fact-check 2026-12-07: 27 claims re-checked, 24 corrected.
