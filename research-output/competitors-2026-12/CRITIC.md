<!-- SPDX-License-Identifier: Apache-2.0 -->
# Completeness critic: what the competitive map missed or got wrong

**Written:** 2026-12-07. **For:** Zeus. **Checks:** [`00-COMPETITIVE-MAP.md`](00-COMPETITIVE-MAP.md), the 14 files in `groups/`, the 7 in `cross-cuts/`, and the repo tree at commit `cb4d1cedf` (2026-12-07). All URLs read 2026-12-07 unless marked. **UNVERIFIED** = no primary source confirmed it.
**Ties to the build:** D-007 (Debian 13), D-024/D-044 (mesh), D-027/D-028 (AI asks first), D-032 (TAK); gate G1 (2026-12-13).

## The answer first
- **The map is mostly right.** 16 of 22 high-impact claims I re-checked match the primary source exactly. The 6 that do not are small, with one exception: **Ubuntu 26.10 has already shipped** (2026-10-15, Linux 7.3), and the files still treat it as a future maybe.
- **It missed about 28 players.** The biggest gaps: an **Ubuntu-based emergency-radio OS** (EmComm Tools), **Nextcloud** (the sovereign family cloud, now with an agent that takes actions), **immutable Debian desktops** (Nitrux, and KDE Linux, which is not on Debian), **ARM board OSes** (Armbian, DietPi), **national "sovereign" Linuxes** (Astra, Kylin, Pardus, EU OS), **crowdfunded AI boxes** (Jolla Mind2, Zettlab), **Bitchat** (phone mesh, 37k stars) and **defence radios that already bundle OS + mesh + TAK** (Persistent Systems MPU5).
- **The map undersells our own repo in 5 places** because it trusts `docs/leap/STATUS.md` (dated 2026-11-21). It also **oversells 3 claims** (printed kit, open-firmware uniqueness, "nobody has per-action approval").
- **Five contradictions between files**, mostly threat scores and the Olares price.

## (a) Competitors nobody profiled (28)
"Why it matters" ties each one to us. None of these is in `competitors.json`.

| # | Who (URL) | What it is, and why it matters |
|---|---|---|
| 1 | **EmComm Tools Community (ETC)** https://github.com/thetechprepper/emcomm-tools-os-community | A zero-setup OS for ham-radio emergency messaging (radio email, offline maps), built on Ubuntu. 162 stars, last push 2026-11-21, licence not detected by GitHub (UNVERIFIED). An Ubuntu rival right in our field-team lane. |
| 2 | **Nextcloud Hub + Assistant / Context Agent** https://docs.nextcloud.com/server/latest/admin_manual/ai/app_context_agent.html | The best-known sovereign file/calendar/office cloud. Its agent "performs actions in your Nextcloud" and exposes an MCP server. The docs show no approval step (UNVERIFIED either way). It competes with our Files and AI for families. |
| 3 | **OpenCloud** https://opencloud.eu | A 2025 fork of ownCloud Infinite Scale, a sovereign file cloud from Germany (details UNVERIFIED). Another family-files rival. |
| 4 | **Coolify** https://github.com/coollabsio/coolify | A self-hosted app platform, usually run on Ubuntu. 68.0k stars (more than Omarchy), Apache-2.0, v4 stable in 2026. It is the "deploy any app" rival to our custom-apps path. |
| 5 | **Nitrux 7.0** https://www.linuxtoday.com/blog/systemd-free-nitrux-7-0-released-with-linux-kernel-7-2-and-hyprland-0-55-4/ | A **read-only Debian-based** desktop with a rescue mode that needs no USB stick (6.0, 2026-03-03). Released 2026-10. Next to Vanilla OS, the closest base to ours. |
| 6 | **KDE Linux** https://community.kde.org/KDE_Linux | KDE's own image-based OS (read-only `/usr` image + signed kernel image). Alpha shipped 2025-09, beta in work. Built on Arch packages, not Debian. Same update design as ours. |
| 7 | **ParticleOS** https://github.com/systemd/particleos | The systemd team's reference image-based, signed OS. Useful for the sysupdate/UKI pattern. |
| 8 | **Kicksecure** https://www.kicksecure.com | A hardened Debian (Whonix's base; Whonix is profiled, Kicksecure is not). It is a source of Debian-native hardening defaults. |
| 9 | **EU OS** https://eu-os.eu/assets/slides/2026-01-31-fosdem-linux-distro.pdf | A test build of a Fedora-based image OS for European governments. Its FOSDEM 2026 slides say Debian has no bootc/atomic support and **call for one**. That is an opening for a Debian image OS (D-007). |
| 10 | **Astra Linux** (Russia) https://en.wikipedia.org/wiki/Astra_Linux | Debian-derived national OS; ~70% of the Russian domestic-OS market per press (UNVERIFIED). |
| 11 | **Kylin / openKylin** (China) https://www.comss.ru/page.php?id=22897 | openKylin 3.0 (2026-09) with an AI assistant, per press (UNVERIFIED). A state-backed rival to deepin. |
| 12 | **Pardus** (Turkey) https://www.pardus.org.tr | Debian-based government OS; Pardus 25 supported to 2029 per press (UNVERIFIED). |
| 13 | **Armbian 26.11** https://www.armbian.com (release 2026-11-25 per https://www.cnx-software.com/2026/11/30/sbc-os-releases-armbian-26-11-dietpi-v10-9-and-plaid-pi-plus-7-0/) | Debian 13 and Ubuntu images for hundreds of ARM boards, plus a kernel CVE backport program. This is "runs on almost any machine" on ARM, done today. |
| 14 | **DietPi v10.9** https://dietpi.com | A minimal Debian for single-board computers with a one-click software list (v10.9, 2026-11-21 per CNX). A cheap home-server rival on Pi-class boards. |
| 15 | **Jolla Mind2** https://commerce.jolla.com/products/jolla-mind2-ai-computer | A privacy-first personal AI server box (RK3588 chip), listed at EUR 699. Shipping to early adopters (UNVERIFIED). A European "AI box" rival. |
| 16 | **Zettlab AI NAS** https://www.kicktraq.com/projects/zettlab/zettlab-ai-nas-personal-cloud-for-smart-data-management/ | A crowdfunded storage box (1,666 backers) whose Ultra models run a language model on the box. Proves the "offline AI NAS" market. |
| 17 | **Eidolon Home AI / Blacknode** https://www.kicktraq.com/projects/reccomnetwork/eidolon-home-ai/ | A small Kickstarter offline AI hub (about EUR 30k). It shows the crowdfunded niche. |
| 18 | **Engram "unit"** https://www.backerkit.com/projects/engram/unit-by-engram | An offline AI knowledge box "for when the network fails". Tiny campaign, but exactly our doomsday pitch. |
| 19 | **Doom Box, R.E.A.D.I., Z3R4H** (listed on https://projectnomad.us/) | Commercial offline prepper boxes at USD 699 / 499 / 499. They appear only in NOMAD's comparison table; maker URLs are UNVERIFIED. |
| 20 | **Raspberry Pi AI HAT+ 2** https://www.raspberrypi.com/news/introducing-the-raspberry-pi-ai-hat-plus-2-generative-ai-on-raspberry-pi-5/ | Launched 2026-01-15: a Hailo-10H chip with 8 GB that runs small language models on a Pi 5 (USD 200, per press). It changes what "local AI on a Pi" means for our `rpi5` board. |
| 21 | **exo** https://github.com/exo-explore/exo | Pools a home's Macs, PCs and phones into one AI cluster. 48.7k stars, Apache-2.0. A pattern for Fabric model sharing. |
| 22 | **OpenVoiceOS** https://github.com/OpenVoiceOS | An open voice assistant that can run offline, with a Pi image (dev builds). It rivals Home Assistant Assist and any OneMind voice. |
| 23 | **Kwaai pAI-OS** https://github.com/kwaai-ai-lab/paios | A non-profit "personal AI OS" (status UNVERIFIED). Same promise words as ours. |
| 24 | **Bitchat** https://github.com/permissionlesstech/bitchat | Bluetooth phone-to-phone mesh chat with no servers. 37.3k stars, Unlicense. A phone-mesh rival to our phone twin. |
| 25 | **Briar** https://briarproject.org | An offline messenger over Bluetooth, Wi-Fi and Tor, proven in protests. |
| 26 | **AREDN** https://www.arednmesh.org and **Winlink** https://winlink.org | Ham-radio fast mesh on Wi-Fi routers, and radio email. These are the emergency-comms standards a field team already uses. |
| 27 | **Persistent Systems MPU5** https://www.persistentsystems.com | A defence mesh radio that runs Android with ATAK on the device (Wave Relay). It already bundles **OS + mesh + TAK**. |
| 28 | **Anduril Lattice SDK** https://www.anduril.com/lattice | A defence command-and-control layer with an edge mesh that runs without a cloud. The high-end version of our field slice. |

Also worth noting: ZimaSpace now markets NOMAD builds on Zima hardware (https://shop.zimaspace.com/blogs/zima-campaign-hub/ghoststrats-project-nomad-offline-survival-computer). A hardware maker plus an offline project is a pattern we can copy.

## (b) 22 high-impact claims re-checked against primary sources
Confirmed (16): HA core 92,768 stars, Apache-2.0 (api.github.com); Green USD 199 (home-assistant.io/green); Link 6.50/mo or 65/yr (nabucasa.com/pricing); the 2026.12 notes say "These tools change things, without asking first" and offer a read-only MCP mode; Omarchy USD 23,950,000 pledged, v4.6.0, 48,252 stars, MIT (omarchy.org; repo now `omacom/omarchy`); NOMAD 45,043 stars, Apache-2.0, repo created 2025-06-24; umbrelOS PolyForm Noncommercial 1.0.0 (LICENSE.md); OpenTAKServer 1.8.4 released 2026-12-02, GPL-3.0; Ollama MIT; Unraid 49/109/249; Proxmox EUR 120/370/550/1,100 per socket per year; Ubuntu Pro USD 25/yr workstation, 10 years, 15 with Legacy; Ubuntu 26.04.1 on Linux 7.0 with a 6 GB minimum; DGX Spark USD 3,999 to 4,699 (NVIDIA post 2026-02-25); Debian `linux` stable 6.12.117, security 6.12.121, backports 7.3.4 (tracker.debian.org); Debian 13 dates 2028-08-10 / 2030-06-30 / 2035-06-30 (Freexian); TUXEDO's move to Debian Testing and its three reasons (linuxiac, 2026-07-07); ZimaOS free plan (4 disks, 3 members) or USD 29 lifetime.

**Errors and corrections (6):**
1. **Ubuntu 26.10 is out, not "maybe".** It was released 2026-10-15 with Linux 7.3 and "Myna", a preview of local speech-to-text (not preinstalled). The release notes describe no agent features (https://documentation.ubuntu.com/release-notes/26.10/). The files that need fixing: `ubuntu-and-canonical.md` never mentions 26.10, `ai-strategy.md` lines 28/111/150, and map §9 and §11. Effect: Ubuntu's newest kernel (7.3) now **matches** our backports option (7.3.4), so the "HWE answer" in map §4 is at parity, not behind.
2. **Olares price:** olares.com/one shows USD 4,699 as a sale that "Ends Dec 2" (now over); the implied regular price is 4,999. A search snippet showed USD 3,999 on the shop page (UNVERIFIED; the page redirected). The groups disagree (see d). Quote "about USD 4,000–5,000, recheck".
3. **CasaOS "stalled since 2024-12-19":** that is its last *release* (v0.4.15). A commit landed 2026-11-09. Say "no release since 2024-12-19".
4. **Microsoft Secure Boot date:** the day 2026-06-27 is right for the UEFI CA 2011 (KEK CA 2011 expired 2026-06-24; Windows PCA 2011 expires 2026-10-19, per Microsoft's own pages via search, https://support.microsoft.com/help/5062710). But the cited Red Hat page gives only "June 2026" and names a different certificate. Change the citation.
5. **Repo moves:** Omarchy moved `basecamp/omarchy` to `omacom/omarchy`, and StartOS moved `Start9Labs/start-os` to `Start9Labs/start-technologies` (2,007 stars, MIT). The old links redirect; update them before publishing.
6. **NOMAD "sells nothing"** is still true. But its site now runs a "grid-down gear" comparison and a merch shop (https://projectnomad.us/). Watch for a NOMAD box.

## (c) OneMind strength claims the repo does not back (and the reverse)
**Overstated (fix before anyone outside reads them):**
1. *"Your backups are locked with your keys, and the kit to restore them is on paper in your hands"* (map §6). The restic three-key backup is done (CORE-BACKUP-2, PR #32). But the founder notes say the recovery kit chain (#1191, #1193, #1194, #1319) "needs real work", and "setup saving the recovery key into your kit" is a follow-up. Say "designed to".
2. *"No camp ships a fully open-firmware image"* (§6). Free-software-only distributions (PureOS, which is in our own camp B, plus Trisquel and Guix) ship no closed firmware at all. What is unusual is **a switch with a build-time proof** (`os/rootfs/Containerfile` lines 295–305). Claim that, not uniqueness.
3. *"Per-action AI approval: nobody found"* (§6, §8). Our own robotics file says Viam stages AI changes for approval and that Formant and Foxglove "ask first" (`groups/robotics-and-drones.md` line 187). `home-server-os.md` line 232 says the StartOS/umbrelOS comparison is "a design difference, not a proven lead". Nextcloud's agent is unchecked. Say "no home or desktop OS we checked".
4. The "health-gated rollback" lead is QEMU-only (no real-hardware run checked). The "deeper than HAOS/umbrelOS" comparison rests on our own teardowns. The map already says this, so keep the caveat in every outside use.

**Understated: the code exists but the map says "todo / not found" (STATUS.md is from 2026-11-21):**
5. UPS shutdown with Debian `nut` **is built**: `onemind_ups.py` plus `onemind-ups*.service` (IMG-06, #244), and `nut-client nut-server` are in `os/rootfs/packages/debian-common.txt`. Map pattern 15 "Not found in repo" is wrong.
6. A Pi 5 board exists: `os/boards/rpi5/` (last change 2026-12-03). Map §7 #6 says "Pi 5 image (PLAN-E10) todo". The truth is "built, not proven on hardware".
7. Kanidm local accounts are provisioned in `os/identity/kanidm/` (2026-12-02). Offline map packs exist in `core/onemind_core/geo/map_packs.py` (2026-12-06), and the TAK bridge in `core/onemind_core/tak/bridge.py` (2026-12-06). The approval card with hold-to-approve is in `core/onemind_core/approvalcard.py` (#723). So "do not claim" should become "built, not yet proven live". Do not upgrade any of these to "shipped".
8. The model router is confirmed missing: no `/v1/chat/completions` proxy was found in `core/`. Map pattern 5 is right.

## (d) Contradictions between files
| # | Topic | File A | File B / map |
|---|---|---|---|
| 1 | Olares threat | home-server-os.md: **3.5** | ai-native-boxes.md and map: **4** |
| 2 | Olares box price | home-server-os.md: USD 4,699 | ai-native-boxes.md: USD 4,999; map: 4,699–4,999 |
| 3 | Ubuntu Core threat | edge-and-immutable.md: **3** | ubuntu-and-canonical.md and map: **4** |
| 4 | Anyone with per-action AI approval? | map §6/§8, offline cross-cut: "nobody found" | robotics-and-drones.md: Viam stage-then-approve, Formant/Foxglove ask first; map's own Viam row: "Stage AI changes, then approve" |
| 5 | Strength of our AI-approval lead | map §6: a lead | home-server-os.md: "a design difference, not a proven lead" (rivals UNVERIFIED) |
Also note: map §5/§7 conflict with the repo (items c5–c7). Recommendation: take the lower threat score until the authors agree, and print prices as ranges with a read date.

## What to do next (each feeds a build step)
1. Add rows 1, 2, 4, 5, 13, 14, 20, 24 and 27 to `competitors.json` with full profiles in the next research pass (the field lane, the files lane and ARM reach matter most for G1 messaging).
2. Refresh `docs/leap/STATUS.md` from the code before any "what we have" table is reused (a `changes/` fragment, not a hand edit).
3. Fix the six errors in (b) in the group files on their next edit.
4. Reword the three overstated claims in (c) wherever they appear in site copy (PR #1729).
