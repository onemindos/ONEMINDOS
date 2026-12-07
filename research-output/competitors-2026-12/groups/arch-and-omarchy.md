# Omarchy and the Arch family: who we are dealing with

Read on 2026-12-07. Group: Omarchy (our named main competitor), Arch Linux, CachyOS, EndeavourOS, Manjaro, Garuda, and the "opinionated developer setup" trend (Omakub, ML4W, HyDE).
Evidence note: pages were read through a fetch tool that summarises each page; where it could not show a value (a date, a spec, a licence) it says UNVERIFIED. Four sites (DistroWatch, Arch wiki install guide, Garuda downloads, Manjaro GitLab) refused or failed the fetch.

## The answer first

- **Omarchy is no longer a hobby script. It is the best-funded, fastest-moving Linux desktop project in this space.** A nonprofit (Omacom Foundation, launched 2026-08-21) says it has about $24 million in pledges and donations (the launch post does not say how much is non-cash; the in-kind compute point is UNVERIFIED). It ships agent-first features (AI agents, local models, sharing a model across your own network) and has just added signed Secure Boot, snapshot rollback, Apple Silicon, Snapdragon and DGX Spark ARM.
- **Its weak points are exactly our strong points:** it is a rolling release (new packages arrive daily, so breakage is a standing risk), its updates are scripts on top of Arch (not a signed read-only image with an A/B rollback), it has no approval gate for AI, no app scan gate, no mesh/TAK/offline-map story, and security critics have attacked it publicly.
- **The Arch family as a whole is a "power-user rolling release" crowd.** None of Arch, CachyOS, EndeavourOS, Manjaro or Garuda ships an AI layer, an owner-key story or a family box story. Their threat to us is mindshare and hardware polish, not product overlap.
- **Biggest danger to OneMind:** Omarchy owns the "beautiful developer Linux with agents" story and has money to hire kernel and shell engineers. If a non-technical owner wants "AI that runs my machine", Omarchy gets there first on laptops. OneMind wins on "a box that is safe to leave running and gives control back to the owner".

Plain terms used below: **rolling release** = no versions, packages update continuously. **AUR** = Arch User Repository, user-uploaded build recipes, not vetted by Arch. **Btrfs snapshot** = a point-in-time copy of the system disk you can boot back into. **Image-based / A/B** = the whole OS is one signed file written to a spare slot, and the machine falls back to the old slot if the new one fails (OneMind's model).

## Threat ratings (0 = none, 5 = serious)

| Competitor | Threat | One-line reason |
|---|---|---|
| Omarchy | **4** | Money (about $24M pledged), 48k GitHub stars, agent-first, now signed Secure Boot plus ARM and Mac; weak on update safety and sovereignty |
| CachyOS | **2** | Fastest-growing Arch spin on raw performance and gaming; no AI, no product story, but sets the hardware-polish bar and Garuda now builds on its kernel |
| Arch Linux | **1** | The base for all of them; not a product, no AI, but its news feed is the early warning for what breaks downstream |
| EndeavourOS | **1** | Friendly "almost vanilla Arch" for hands-on users; no differentiation we need to fight |
| Manjaro | **1** | Company-backed but reputation-damaged by outages and certificate lapses; shrinking trust |
| Garuda | **1** | Gaming and eye-candy niche, small team; useful only as a pattern source (Btrfs rollback by default) |
| Omakub (Ubuntu) | **0.5** | Archived 2026-08-30, replaced by the Omarchy-family "Omabuntu" thread; Ubuntu angle is a side branch |
| ML4W / HyDE | **1** | Popular Hyprland dotfile kits (5.1k / 9.8k stars); they feed Omarchy-style taste, no system layer |

---

## 1. Omarchy

**What it is.** "Beautiful, fun & agentic Linux" by David Heinemeier Hansson (DHH, creator of Ruby on Rails): an opinionated Arch Linux desktop (Hyprland tiling windows, one menu, at least 22 named themes) that an AI agent can install, fix and modify. Source: https://omarchy.org (read 2026-12-07). The site does not name Arch itself; third-party coverage and the repo describe it as an Arch respin (https://www.theregister.com/a/5293026, 2026-08-27).

**Who makes it and how they earn money.** Built by the Omacom Foundation (nonprofit incorporated by DHH, holds the trademarks), "incubated at 37signals". Money is donations and patronage, not sales: about $24 million pledged, including multi-year and in-kind token/compute pledges; 30 named patrons at launch: 12 Founding Patrons (11 individuals plus DHH; the "$1M each" figure is UNVERIFIED) and 14 corporate patrons. Founding corporate: Meta Superintelligence Labs, DigitalOcean, Alibaba Cloud, SpaceXSI. Distinguished corporate: 1Password, 37signals, OpenAI, OpenRouter, Beelink (a mini-PC maker) and others; 800+ open donors gave over $120,000. Source: https://omarchy.org/news/2026/08/omacom-foundation-launches-with-8-million/ (launch post 2026-08-21, updated to 2026-11-20; read 2026-12-07). The Register in August quoted $8M, later $10M, so the $24M figure is the foundation's own and includes non-cash pledges. It hired a kernel developer (2026-09-03) and a Head of Omarchy Shell (2026-09-09), and launched a $100,000 HackerOne bug bounty (2026-10-02) (news index, https://omarchy.org/news, read 2026-12-07). Head of Infrastructure and Head of Design hires: UNVERIFIED (not seen on the index page).

**Base OS and how it is built.** Package-based Arch, with its own Arch mirror and package repository plus the AUR (manual: https://learn.omacom.io/2/the-omarchy-manual, read 2026-12-07). Updates are run from the Omarchy menu ("Update > Omarchy": pulls configs, runs migration scripts, updates packages) with four channels (stable, RC, edge, dev). Since 4.5 (post dated 2026-11-04) the installer unpacks a prebuilt root image and adds machine-specific packages (https://omarchy.org/news/2026/11/omarchy-4-5/). **Rollback:** automatic snapshot on each update, bootable from the Limine boot menu; restore covers the system, not /home. **Signing/Secure Boot (new in 4.6, 2026-12-02):** new UEFI installs use systemd-boot; Omarchy signs kernels and bootloaders; needs x86 with TPM 2.0; today you clear the BIOS Secure Boot keys once and run `sudo omarchy-boot-secure enable`; their shim is "being submitted to Microsoft"; the switch is one-way and deletes older snapshots (https://omarchy.org/news/2026/12/omarchy-4-6/). The manual page still says to turn Secure Boot off, so the docs lag the release (UNVERIFIED which text is current for older installs).

**Hardware.** No published minimum (manual and site list none). Platforms listed: x86 PCs (ISO), ARM PCs (NVIDIA DGX Spark, RTX Spark laptops, Raspberry Pi 4), Snapdragon PCs (33 firmware packages), Apple Silicon (M1, M2, M3 and "Neo" Macs) via the "Omarchy M" installer that runs alongside macOS (the "about 15 GB free" and "M4+ in progress" details are UNVERIFIED). Windows 11 can run in a VM; the site says you need your own Windows 11 Pro licence (https://omarchy.org, read 2026-12-07). Snapdragon "33 firmware packages": UNVERIFIED this pass; the site lists ASUS Zenbook A14/A16, Lenovo Yoga Slim 7x, Surface Laptop and others. NVIDIA drivers are prebuilt modules on the Omarchy kernel. Reviewer measured a default install at about 14 GB after first update and about 1.5 GB RAM idle (The Register, 2026-08-27). Hardware partners: Beelink sponsors; Framework sponsors Omarchy and Hyprland per The Register. Old-machine support: not stated (UNVERIFIED).

**Apps and extensibility.** Preinstalled developer stack: Neovim, terminals (Foot, Alacritty, Ghostty, Kitty), Mise for language versions, one-click Rails/Laravel/Node environments, Steam, RetroArch. Plugin marketplace https://plugins.omarchy.org (MIT marketplace repo; catalogue shows 100 / 100 but also "No plugins found", so the real count is UNVERIFIED; the front page claims "thousands"). Plugin competitions run (second winners 2026-12-04; 575 voters judged 100 plugins). The marketplace has a "Compatibility check" tool and Verified/Unverified labels, but no page explains what "Verified" means, so whether it is a scan gate is UNVERIFIED.

**AI (shipped today).** Real and shipped, not only announced:
- First boot offers to set up a default **agent** (Claude Code, Codex, Crush and others). App crash notification can send the crash dump to the agent. Skills ship so agents can build apps, plugins and themes (omarchy.org).
- 4.6 (post dated 2026-12-02): **local models** chosen from an agents panel, filtered to fit your hardware. Recommended: Inkling 2 Mini (Thinking Machines), Qwen3.8 27B, Qwen3.8 Flash Next; DeepSeek V4.1 Flash and GLM-5.3 Flash across two cabled DGX Sparks. "Fantasi" generates images/video/music locally (FLUX.2 Klein, Z-Image Turbo, MiniMax H3, ACE-Step). A model can be **shared over Tailscale** to other Omarchy machines on your tailnet. Inference engine and per-model licences are not stated on the page (UNVERIFIED). Foundation also sponsors local-AI work (0xSero, TensorFold). Source: https://omarchy.org/news/2026/12/omarchy-4-6/.
- Cloud agents (Claude, Codex) need the vendor's account. **No approval gate** for agent actions was described; agents work with the user's own permissions (UNVERIFIED beyond the pages read).

**Offline and sovereignty.** Installs from an ISO; Arch repositories need the internet for packages and updates. Account required: none for the OS (agent vendors need their own). Telemetry: not covered in the manual or the pages read (UNVERIFIED). Keys: the foundation signs kernels and bootloaders with its keys and is seeking a Microsoft-signed shim; the owner does not enrol their own key by default (UNVERIFIED whether a custom-key path exists). Depends on Tailscale for sharing models (our locked decision is no Tailscale company servers or accounts, own Headscale: docs/DECISIONS.md D-044; checked in the repo 2026-12-07). A "China edition" swaps services and mirrors for Chinese ones (4.6 post).

**Security and privacy model.** Full-disk LUKS encryption is mandatory on standard installs; firewall on, only SSH (22) and LocalSend (53317) open; ufw-docker; optional fingerprint/FIDO2 for sudo. Hardening in 4.6: kernel lockdown, IOMMU DMA protection. **Public criticism:** a "Merchants of Insecurity" blog post ("Do NOT use Omarchy if you care about security"); a Framework forum thread asking for it to be removed from Framework's install options (started 2025-11-03; the poster paraphrased a blog post, and the claims were not independently verified in the thread: firewall not enabled through 3.1.0, SSH exposed, no hardened kernel, `curl | sh` scripts, scripts instead of packages). Correction: users in the thread noted Omarchy is not on Framework's Linux page and never was, and neither Omarchy nor Framework replied officially (https://community.frame.work/t/omarchy-is-not-a-secure-distribution-and-should-be-taken-off-the-linux-installation-options/77363, read 2026-12-07). Omarchy 4.0.1 in August was a security fix (The Register). Since then it added a bug bounty and signed boot, so the story is improving fast.

**Customization and community.** GitHub https://github.com/basecamp/omarchy: 48.2k stars, 6.5k forks, MIT (read 2026-12-07). 200,000+ ISO downloads for the Quattro release (post dated 2026-09-02). Core team plus ThePrimeagen as "Agentic QA" lead. Users extend through themes (a theme restyles terminal, bar, notifications, wallpaper), hooks and plugins.

**Licence.** MIT (repo). Pledged money does not change the licence.

**Price.** No price is stated on the site; it is MIT-licensed and asks for donations (https://omarchy.org, read 2026-12-07). Treat as free.

**What users love.** Speed, looks, one-stop developer defaults, a seven-second install claim (omarchy.org), "I like the defaults and the aesthetics" (Hacker News comment quoted in search results, UNVERIFIED thread). The Register's reviewer: "works, is fast, looks striking, does the job".

**What users complain about.** From the issue tracker (read 2026-12-07, https://github.com/basecamp/omarchy/issues): boot hang at LUKS with a Thunderbolt dock (#22246); kernel 7.3.6 hangs on Ryzen + RTX 4060 Ti (#22260); DisplayLink monitors missing under Secure Boot lockdown (#22215); Secure Boot setup claims anti-cheat readiness on firmware that does not verify boot images (#22265); Hyprland update blocked by a rolling dependency change (#22172); in-place upgrade leaves NetworkManager and iwd both enabled (#22219); migration fails with an extra package installed (#22173); "default agent" menu entry vanished after update (#22194). The Register: unconventional UI (no title bars or close buttons), custom update script instead of pacman, large install. Framework forum: scripts, security defaults.

**Latest release and date.** Omarchy 4.6.0, tagged "December 5" on https://github.com/basecamp/omarchy/releases (year not shown on the page; read 2026-12-07); the 4.6 news post is dated 2026-12-02 (whether that was a release candidate is UNVERIFIED). Previous: 4.5.0 on 2026-11-05. Apple Silicon installer 2.3.18.

---

## 2. Arch Linux

**What it is.** The do-it-yourself rolling-release distribution that all others here build on: you install a minimal base by hand and add what you want. https://archlinux.org.

**Who makes it and how they earn money.** Volunteer project led by an elected Arch Linux Leader (2026 leader election results posted 2026-06-04, https://archlinux.org/news/). Funded by donations and sponsors (infrastructure sponsor details not read, UNVERIFIED). No company sells it.

**Base OS and how it is built.** Package-based, pacman package manager, rolling. No rollback built in (snapshots are the user's job). Package signing with a keyring of developer keys; the install ISO is signed (verification page could not be fetched, UNVERIFIED details). Secure Boot is user-configured (not covered on the pages read).

**Hardware.** x86_64 only on the main ISO (1.2 GB); Arch Linux ARM is a separate community project (UNVERIFIED here). No published minimum on the download page. NVIDIA: 590 driver dropped Pascal and older; main packages moved to open kernel modules (news 2025-12-20, https://archlinux.org/news/).

**Apps and extensibility.** Official repos plus the AUR (user-uploaded recipes, not vetted). No app store. Counts not verified.

**AI.** None shipped by the project.

**Offline and sovereignty.** Installs from an ISO but needs a network or a local mirror; no account; no telemetry known (UNVERIFIED on the pages read); you hold your own keys.

**Security and privacy model.** Minimal defaults; the user is responsible. News feed shows the real pattern: AUR malicious packages incident (2026-06-12), remote-code-execution fixes in PHP and a CA-bundle fix (both 2026-10-21). AUR DDoS attacks are NOT on the Arch news page; they are documented in a Manjaro forum thread running 2025-10-07 to 2026-01-30.

**Customization and community.** Largest wiki in Linux; forums and mailing lists. Star counts not applicable.

**Licence.** Mostly open-source packages under their own licences; Arch's tooling is GPL (UNVERIFIED per repo).

**Price.** Free.

**What users love.** Control, freshest packages, the wiki.

**What users complain about.** Manual-intervention updates: mkinitcpio 42 breaks TPM2 LUKS unlocking until you edit config (2026-09-22), kea (2026-04-07), virtualbox-ext-vnc (2026-07-21), iptables nft default (2026-04-05) at https://archlinux.org/news/. AUR DDoS slowing builds (https://forum.manjaro.org/t/ongoing-ddos-attacks-affecting-the-aur/182110).

**Latest release and date.** ISO 2026.12.01, kernel 7.3.6 (https://archlinux.org/download/, read 2026-12-07).

---

## 3. CachyOS

**What it is.** A performance-first Arch spin: packages rebuilt for newer CPUs (x86-64-v3, v4 and Zen4), custom kernel with several schedulers, graphical or terminal installer, 17+ desktops. https://cachyos.org.

**Who makes it and how they earn money.** Community team funded by donations (Patreon link); sponsors listed include Framework (frame.work), CDN77, Cloudflare, Zyner and Galenius Nodes. No company sells it (cachyos.org, read 2026-12-07).

**Base OS and how it is built.** Arch-derived, package-based, rolling, own repos and optimized builds (LTO; PGO and BOLT on core packages). Rollback: Btrfs snapshots via Snapper, and the **new `cachyos-recovery`** (Nov 2026) is a self-contained image bootable from the boot menu or UEFI that can boot a Btrfs snapshot writable and roll back, with LUKS support (https://cachyos.org/blog/2611-november-release/). Signing: ships a signed-kernel path for Secure Boot with systemd-boot, Limine and rEFInd (`eac-setup`, `eac-status`) mainly for Easy Anti-Cheat; GRUB experimental.

**Hardware.** Minimum 3 GB RAM, 30 GB disk, internet connection; recommended 8 GB RAM, 50 GB SSD/NVMe, 50 Mbps internet, an x86-64-v3 CPU (Haswell-era Intel, Excavator-era AMD and newer). GPUs: NVIDIA 900 series and newer, AMD GCN 1.0+, Intel HD and Arc. VM install "not recommended" (https://wiki.cachyos.org/installation/installation_prepare/). **Old machines without v3 are the weak spot** (fallback to plain Arch repos is not described on the page, UNVERIFIED). ARM: not mentioned. Handheld hardware: UNVERIFIED. Sells no hardware.

**Apps and extensibility.** Arch repos plus AUR plus own repo; a "Shelly" package manager and installer package chooser; hardware profile tool `chwd` picks drivers. No app store count verified.

**AI.** None shipped found. The November release removed the installer's "rEFInd + AI SDK" bootloader option; the AI SDK is still installable with `sudo chwd -a --ai_sdk` (what it contains is UNVERIFIED), so an optional AI developer kit exists but no assistant is shipped.

**Offline and sovereignty.** Installer needs a stable internet connection (wiki). No account; telemetry not stated (UNVERIFIED).

**Security and privacy model.** Hardening is by the Arch base; recent adds: DNS-over-HTTPS and DNS-over-QUIC, fingerprint sudo, recovery environment.

**Customization and community.** Org repo CachyOS-Settings: 483 stars, GPL-3.0, 85 forks (GitHub, read 2026-12-07). Garuda now ships a CachyOS-derived kernel, a sign of its influence. Total community size UNVERIFIED (forum counts not fetched).

**Licence.** GPL-3.0 for its settings repo; packages keep their own licences.

**Price.** Free.

**What users love.** Speed, gaming, easy installer, recovery tooling.

**What users complain about.** Not fully researched this pass: DKMS modules do not work with the EAC kernel (release notes), manual `chwd -a -f` run needed after NVIDIA update, standard Arch rolling-release breakage. Forum links not verified (UNVERIFIED).

**Latest release and date.** November 2026 Release, 2026-11-22: Linux 7.3.5 and LTS 6.18.64, NVIDIA 620.73.04.

---

## 4. EndeavourOS

**What it is.** A "terminal-centric", nearly vanilla Arch with a friendly installer and a forum-driven community. https://endeavouros.com.

**Who makes it and how they earn money.** Volunteer community; donations through Open Collective and merchandise on Redbubble (site, read 2026-12-07).

**Base OS and how it is built.** Arch, package-based, rolling; installer picks systemd-boot or GRUB; Dracut; yay preinstalled. No A/B or built-in rollback described; signed-boot story not stated (UNVERIFIED).

**Hardware.** Published: 15 GB free disk, 4 GB RAM, 64-bit dual-core Intel or AMD; modern UEFI works best, older machines supported. ARM has its own sub-project (not described on the page). NVIDIA via the EOS hardware tool.

**Apps and extensibility.** Arch repos and AUR via yay, plus welcome app. Count n/a.

**AI.** None found.

**Offline and sovereignty.** Online installer path is typical; no account; telemetry not stated (UNVERIFIED).

**Security and privacy model.** Arch defaults, firewalld included.

**Customization and community.** Forum, wiki, GitHub, Telegram, Mastodon, Bluesky. Size numbers UNVERIFIED.

**Licence.** Open source, mixed; UNVERIFIED single licence.

**Price.** Free (donations).

**What users love.** Arch with less pain, active forum.

**What users complain about.** UNVERIFIED this pass (no forum threads fetched). Typical Arch update breakage applies.

**Latest release and date.** Titan Nova, 2026-08-28 per Linuxiac (the EndeavourOS site gives no date; Linux 7.1, Plasma 6.7, Calamares 26.03), a bridge release before the Wayland-live "Triton" (https://linuxiac.com/endeavouros-titan-nova-refreshes-the-iso-ahead-of-the-wayland-based-triton/, via search result, read 2026-12-07). Titan before it: 2026-03-06 (Linux 6.19.6). A newer release since August: UNVERIFIED.

---

## 5. Manjaro

**What it is.** A "more accessible" Arch with its own delayed repositories and a graphical installer and tools (Pamac). https://manjaro.org.

**Who makes it and how they earn money.** Manjaro GmbH & Co. KG, a company, plus community; sells enterprise services; a partners page exists (details UNVERIFIED). Hardware: has had partner devices historically (UNVERIFIED now).

**Base OS and how it is built.** Arch-derived, rolling, with its own branches (Unstable, Testing, Stable) so packages arrive a few weeks after Arch ("cascading stability"). Package-based. Rollback: no built-in (Timeshift/Btrfs optional, UNVERIFIED). Secure Boot: UNVERIFIED.

**Hardware.** Requirements not published on pages read (UNVERIFIED). Own hardware-detection tool (mhwd). ARM editions exist as separate builds (not verified this pass).

**Apps and extensibility.** Arch repos, own repos, AUR via Pamac. Gaming and Snap/Flatpak support (UNVERIFIED).

**AI.** None found.

**Offline and sovereignty.** No account; telemetry not stated (UNVERIFIED). Depends on Manjaro-run mirrors and AUR mirror.

**Security and privacy model.** Delay can leave known holes unpatched longer; the 2026-05-03 forum security alert covers CVE-2026-31431 (local privilege escalation) (https://forum.manjaro.org/c/announcements/stable-updates/12). TLS certificate lapses on download and AUR hosts have recurred.

**Customization and community.** Active forum; stable-update threads draw 40 to 160 replies each. GitHub star counts not fetched.

**Licence.** Open source, mixed; UNVERIFIED single licence.

**Price.** Free.

**What users love.** Ease over raw Arch, good hardware detection (general knowledge, UNVERIFIED source).

**What users complain about.** Boot failures after stable updates (e.g. "Can't boot after stable update 2026-05-27" per search result), AUR mirror stale from 2026-06-15 to 2026-06-26, TLS certificate errors from the CDN, governance criticism (https://forum.manjaro.org/t/pamac-fails-to-synchronise-due-unacceptable-tls-certificate/125548). The reliability and trust points are the real damage.

**Latest release and date.** 26.1.0 (Plasma, GNOME, Xfce); ISO file names carry 260812 so about 2026-08-12 (date inferred, UNVERIFIED; https://manjaro.org/products/download/x86, read 2026-12-07). Community editions Cinnamon and i3 are still 25.0.3. Latest stable update announcement: 2026-11-23 (GNOME 51, Plasma 6.8).

---

## 6. Garuda Linux

**What it is.** A gaming- and eye-candy-oriented Arch spin with Btrfs snapshots on by default, many editions (KDE, Sway and others). https://garudalinux.org.

**Who makes it and how they earn money.** Small community team; donations (details UNVERIFIED). Builds its own browser, FireDragon (404 stars on GitHub org page).

**Base OS and how it is built.** Arch plus Chaotic-AUR prebuilt repo; since Temeraire (2026-08-19) default kernel is a CachyOS-derived `linux-garuda` instead of zen (linuxiac report). Btrfs + Snapper rollback (wiki link; page content not read, UNVERIFIED). New image builder uses mkosi (ISO, qcow, OCI) per https://github.com/garuda-linux. Also a "Garuda Nix" NixOS-based installer. Secure Boot: UNVERIFIED.

**Hardware.** KDE edition: 30 GB disk minimum (40 recommended), 4 GB RAM minimum (8 recommended), 64-bit, OpenGL 3.3; window-manager editions need less. NVIDIA legacy driver profiles for Maxwell/Pascal/Volta (580xx), Fermi, Kepler. VMs unsupported (https://wiki.garudalinux.org/en/system-requirements, read 2026-12-07).

**Apps and extensibility.** Arch repos, Chaotic-AUR, AUR, gaming edition. Count n/a.

**AI.** None found.

**Offline and sovereignty.** No account; telemetry UNVERIFIED.

**Security and privacy model.** Arch defaults; FireDragon is a privacy-focused browser.

**Customization and community.** Active forum; GitHub org 271 followers, 15 public repos. Heavy visual customization is the draw.

**Licence.** Mixed open source; UNVERIFIED per repo.

**Price.** Free.

**What users love.** Looks, gaming tuning, snapshot safety by default.

**What users complain about.** Higher idle RAM (its own wiki warns), some multi-ISO churn, no VM support (wiki). Forum complaint links not gathered (UNVERIFIED).

**Latest release and date.** Temeraire 260819, 2026-08-19, Linux 7.2.

---

## 7. The "opinionated developer setup" trend

| Project | What it is | Stars | Licence | Status |
|---|---|---|---|---|
| Omakub (Ubuntu) | One-command developer setup for a fresh Ubuntu | about 8.0k | MIT | **Archived by owner 2026-08-30**; "the thread continues" at an Omabuntu site (https://github.com/basecamp/omakub, read 2026-12-07) |
| ML4W Dotfiles | Material-style Hyprland setup; Arch (incl. CachyOS), Fedora, openSUSE | 5.1k | GPL-3.0 | Live ISO 2.17.1; install to disk is BETA (https://github.com/mylinuxforwork/dotfiles) |
| HyDE | Hyprland "development environment": themes, wallpaper-driven colours (Wallbash), Lua config | 9.8k | GPL-3.0 | Arch-first; README warns it edits GRUB/SDDM/theming (https://github.com/HyDE-Project/HyDE) |

What the trend shows: people want a finished, themed desktop in one step, not parts. It is shell scripts on top of a normal distribution, so it breaks when the base moves (HyDE warns of conflicts). Omarchy is where this trend became a funded foundation. Omakub was archived 2026-08-30 with a pointer to omabuntu.omakasui.org; that DHH moved from Ubuntu to Arch is our inference, not a stated reason.

---

## Comparison table

| | Omarchy | Arch | CachyOS | EndeavourOS | Manjaro | Garuda |
|---|---|---|---|---|---|---|
| Made by / money | Omacom Foundation, ~$24M pledged | Volunteers, donations | Community, donations, sponsors | Community, Open Collective | Manjaro GmbH, enterprise services | Small team, donations |
| Model | Arch + scripts, snapshot rollback | Rolling packages | Rolling, optimized builds | Rolling | Delayed rolling | Rolling + Chaotic-AUR |
| Rollback | Limine snapshots | None built in | Snapper + recovery image | None described | None built in (UNVERIFIED) | Btrfs/Snapper |
| Signed boot | Yes since 4.6 (x86 TPM2) | User-set | Signed kernel path (EAC) | UNVERIFIED | UNVERIFIED | UNVERIFIED |
| Min hardware | Not published | Not published | 3 GB / 30 GB, v3 recommended | 4 GB / 15 GB | UNVERIFIED | 4 GB / 30 GB (KDE) |
| ARM | Yes (DGX Spark, Snapdragon, Pi 4, Apple) | Separate project | Not mentioned | Sub-project | Separate builds (UNVERIFIED) | No |
| AI shipped | Agents, local models, model sharing | None | None | None | None | None |
| Offline/no account | ISO install, repos online, no account | Yes | Online installer | Online typical | Yes | Yes |
| Licence | MIT | Mixed | GPL-3.0 (settings) | Mixed | Mixed | Mixed |
| Price | Free | Free | Free | Free | Free | Free |
| Latest | 4.6.0, 2026-12-05 | ISO 2026.12.01 | 2026-11-22 | Titan Nova 2026-08-28 | 26.1.0 ~2026-08-12 | Temeraire 2026-08-19 |
| Size signal | 48.2k stars | n/a | 483 stars (settings repo) | n/a | n/a | org 271 followers |

---

## Patterns worth taking

1. **Local-model picker that only lists models that fit the machine, with one recommended** (Omarchy 4.6, https://omarchy.org/news/2026/12/omarchy-4-6/). Fits our offline Model Manager idea; copy the UX, not code.
2. **One-button share of a local model to your own other machines.** Omarchy does it through Tailscale; do it over our own mesh (Headscale) to respect the sovereignty rule.
3. **"Crash notification sends the agent to the crash dump"** (omarchy.org). A small, concrete AI moment; for us it must go through the approval gate.
4. **Agent skills shipped in the OS so agents can build themes, apps and plugins** (omarchy.org). Match with our plugin and app scaffolder.
5. **Rollback from the boot menu without a live USB** (CachyOS `cachyos-recovery`, https://cachyos.org/blog/2611-november-release/). Aligns with our "rescue system + whole-box restore" lane.
6. **Driver-failure QR code on the screen** (`cachyos-drm-awaiter`, same post): a calm, non-technical failure screen.
7. **Prebuilt GPU driver modules so kernel updates never compile** (Omarchy 4.6): fewer broken updates; relevant to our NVIDIA hardware path.
8. **Trial boot before committing a boot change, with automatic fall back** (Omarchy Secure Boot migration): same instinct as our health-gated A/B.
9. **Per-board firmware package for each of 33 Snapdragon laptops** (4.6): shows how to publish a hardware list people trust.
10. **Plugin competitions, artist residencies, a patron programme** (Omarchy news): cheap community engines.
11. **Regional edition switch (China edition: mirrors, DNS, service keys)** without reinstalling: relevant to "runs anywhere".
12. **Hardware-sponsor loop** (Beelink, Framework sponsor Omarchy/CachyOS): a certified-box partner path.
13. **Bug bounty before 1.0** (HackerOne $100,000): a signal of seriousness against the "not secure" attack.
14. **Delay-before-update channels (Manjaro Stable) and Omarchy stable/RC/edge/dev:** our update rings already match; keep them visible to the owner.

## Where OneMind is already stronger (checked against the repo)

Checked 2026-12-07 in `docs/leap/STATUS.md` (last updated 2026-11-21, so it lags; its states are declarations, not audited) and in the code folders named in the table. "Stronger" means built in code, not proven live; all rows are downgraded accordingly.

| Area | OneMind | Evidence | Competitor position |
|---|---|---|---|
| Update safety | Read-only Debian 13 image, RAUC A/B with health-gated rollback: built and tested in QEMU, not yet proven on a real box | PR #10 merged 2026-11-12 (STATUS.md); code in `os/rauc/`, `os/gate/onemind-health-gate`; STATUS says it is not an audited acceptance, and live-ring proof is still ahead | Omarchy: package updates plus a snapshot that is bootable from the menu; CachyOS: snapshots plus a recovery image that boots without a USB; so recovery is closer to ours than the first draft said |
| Signed updates | TUF-verified updater code exists (`internal/update/`); real signing keys do not exist yet (ceremony pending, `os/update/CEREMONY.md`), so today it is rehearsal/dev keys | PR #15 merged (STATUS.md); founder notes: ceremony and first signed release still ahead | Arch family: package signing only |
| AI control | Gateway where AI never actuates without human approval; owner-only approvals, audit chain | PR #9 gateway v0 merged (STATUS.md); locked rule in CLAUDE.md | Omarchy agents act as the user, no gate described |
| App safety | Scan gate for apps: built, but STATUS records "4 of 9 seed apps fail their scan" and on-box image scanning (CORE-DEPLOY-2) is todo | PR #24 and #25 merged (STATUS.md); code in `core/onemind_core/manifest_rules.py`, `catalog.py` | Omarchy plugin marketplace: review process not described |
| Own mesh | Headscale + DERP, NATS leaf: code in `internal/mesh/`; STATUS has one row done and a duplicate row in-progress, so treat as partly proven | CORE-NET-P1, PR #37 (STATUS.md); D-044 | Omarchy shares models over Tailscale |
| Owner passkey and signed approvals | In progress, partly merged (#41) | STATUS.md says "rest unverified" | Not seen in any Arch-family page read (a negative claim, UNVERIFIED beyond those pages) |
| Sovereignty positioning | Offline, open licence, no outside account, owner holds keys | Founder decisions | Arch family is mostly offline-capable but offers no integrated owner-key model |

Claims I did **not** make because I could not verify the code: offline map, TAK bridge and mesh radio (the founder notes list the TAK bridge #1260 and map twin as still needing work).

## Where they are ahead of us

- **Money and people:** about $24M pledged versus our small team; foundation can hire kernel, shell and design leads.
- **Reach:** 48.2k stars, 200,000+ ISO downloads; we have no public user base yet.
- **Hardware range today:** x86, ARM, Snapdragon (33 laptops), DGX Spark, Apple Silicon; our box targets are narrower and our live ring is Zeus's own devices.
- **Local AI on the desktop is shipped now,** with a model picker and image/video/music generation.
- **Signed Secure Boot is shipping** (4.6) while ours (Lane S, YubiKey ceremony, first signed release) is still ahead of us per the founder notes.
- **Fresh packages and big ecosystem:** Arch repos plus AUR dwarf a curated Market.
- **Polish for laptop users:** themes, 50 languages, CachyOS gaming and anti-cheat support.

## What to watch next year

1. **Omarchy's Microsoft-signed shim** (if approved, owner-key-free Secure Boot becomes easy for them).
2. **Whether Omarchy adds an approval layer for agents** after security criticism; it would erase one of our edges.
3. **Omarchy M and ARM boxes:** a Beelink-style Omarchy mini-PC would hit the "family box" space.
4. **Foundation-funded local AI** (0xSero, TensorFold sponsorships): could outpace our Model Manager.
5. **Rolling-release stability record** after 4.6 (Secure Boot, kernel 7.3.x hangs): a bad winter would help us.
6. **CachyOS governance and funding** as it grows; its recovery image may set the bar for "boot back without USB".
7. **EndeavourOS Triton** (Wayland live) and **Manjaro** trust issues: only for mindshare.
8. **Arch AUR security incidents** (2026-06-12) and DDoS: anything touching our AUR-like supply risk.
9. **Omabuntu** (the retired Omakub's successor thread): the Ubuntu angle of the same team.
10. **Any Omarchy telemetry or account change**, which would shift the sovereignty comparison.

## Unverified list (not guessed)

Omarchy telemetry, custom-key Secure Boot path, inference engine and model licences, real plugin count; Arch ISO signature page and sponsors; CachyOS user complaints and old-CPU fallback; EndeavourOS newer-than-August release and complaints; Manjaro hardware requirements, exact ISO date, licence; Garuda snapshots defaults page, Secure Boot, complaints; DistroWatch rankings (blocked).

Fact-check 2026-12-07: 27 claims re-checked, 22 corrected.
