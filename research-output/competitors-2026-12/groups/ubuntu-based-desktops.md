# Competitor group: desktops built on Ubuntu or Debian

**Date written:** 2026-12-07 · **Group:** Ubuntu/Debian desktops (Pop!_OS and COSMIC, Linux Mint and LMDE, Zorin OS, elementary OS, KDE neon, TUXEDO OS, Kubuntu/Xubuntu, MX Linux and antiX, deepin, PureOS, Raspberry Pi OS)
**Ties to:** D-007 (Debian 13 is the base), D-016 (the desktop is the front door), research-output/02-competitors/MATRIX.md (older, NAS/self-host products; this group is new).
**How to read the dates:** "Read 2026-12-07" means I opened that page today. Where a number came only from a news site or a search snippet, it says so. UNVERIFIED means I could not confirm it.

## The answer first

1. **None of these is a box OS.** They are laptop and desktop operating systems for one person at a keyboard. None of them has an approval gateway for AI, a signed A/B image with health-gated rollback, an app scan gate, mesh/radio/TAK, or an offline map. They are rivals for the *desktop screen and for "runs on any hardware" mindshare*, not for the box.
2. **Two moves this year matter to us.** (a) **TUXEDO OS is leaving Ubuntu for Debian Testing**, giving as reasons stale Ubuntu LTS software, Snap pressure, and Canonical's AI roadmap ([Linuxiac, 2026-07-07](https://linuxiac.com/tuxedo-os-leaves-ubuntu-behind-for-a-debian-testing-base/)). That supports our D-007 choice of Debian. (b) **deepin 25.1-25.3 ships a partly read-only system plus an AI "agent OS"** with MCP (a standard way for AI to call tools) and a mode that controls the computer from plain-language commands ([deepin, 2026-04-10](https://www.deepin.org/en/2026/04/10), [AlternativeTo, 2026-11-12](https://alternativeto.net/news/2026/11/deepin-25-3-rolls-out-with-uos-ai-overhaul-freeze-protection-and-a-new-linux-kernel/)). It is the only one in this group that talks about AI that acts. No source I read says it asks a human first.
3. **Ubuntu itself is moving into AI.** Canonical says AI features (announced, not shipped; a preview is expected in Ubuntu 26.10, and whether it landed is UNVERIFIED) arrive as removable "snaps", favour local models, and have no global kill switch; they are not in 26.04 by default ([Tom's Hardware](https://www.tomshardware.com/software/operating-systems/ubuntus-ai-roadmap-revealed-universal-ai-kill-switch-and-forced-ai-integration-are-not-part-of-the-plan-cloud-tracking-local-inference-and-agentic-system-tools-take-center-stage), [OMG! Ubuntu](https://www.omgubuntu.co.uk/2026/04/ubuntu-ai-features); the timing differs between sources). Every Ubuntu-based desktop below inherits this pressure.
4. **Our biggest honest gap is polish and reach.** Pop!_OS, Mint and Zorin have real installs on real laptops, big forums, and years of hardware fixes. We have a design and a lab. The patterns worth stealing are about *hardware onboarding, theme/layout packs, one-click refresh, and snapshots before updates*.
5. **Hardware modernity is the Ubuntu-camp's real edge.** Pop ships Linux 7.2 and NVIDIA 595 (announced about 2026-11-24); Mint 27 beta sits on Linux 7.0 with newer kernels via Ubuntu's hardware-enablement path. Our Debian 13 base is "conservative" by design. We should say that is the point (stable and signed) and still offer a newer-kernel option for new hardware.

**Plain terms used below.** *Base OS*: the foundation a distro is built from. *Image-based*: the OS ships as one tested block, not thousands of loose packages. *A/B update*: two OS copies; update the idle one, switch, and switch back if it fails. *Snap / Flatpak*: two app-packaging formats (Snap is Canonical's; Flatpak is community-run, usually via Flathub). *HWE*: Ubuntu's "hardware enablement" kernels, newer kernels on an LTS base. *Wayland*: the modern screen-drawing system replacing X11.

**Evidence note on our side.** `docs/leap/STATUS.md` was last generated 2026-11-21, so it is older than today's code. I only claim what its "done" rows show (for example PR #10: Debian 13, RAUC, health gate, QEMU battery; PR #24: gateway scan gate and agent MCP; PR #37: Headscale mesh). Anything newer should be re-checked before the founder repeats it.

---

## Profiles

### 1. Pop!_OS and COSMIC (System76)

- **What it is.** An Ubuntu-based desktop from a hardware maker. Since Pop 24.04 (2025-12-11) it ships COSMIC, a desktop System76 wrote from scratch in Rust, replacing GNOME ([System76 letter](https://system76.com/blog/post/pop-os-letter-from-our-founder), search result read 2026-12-07).
- **Who makes it, how they earn.** System76, a US company that sells Thelio, laptops and the ARM Thelio Astra. Pop!_OS is free; money comes from hardware (the download page promotes a hardware sale and shows no OS price) ([System76 download](https://system76.com/download-pop/), read 2026-12-07).
- **Base and build.** Ubuntu 26.04 LTS base, Linux 7.2.15, Mesa 26.2.3, Wayland 1.26, NVIDIA 595.104.02, COSMIC "Epoch 1.12" (packages report 1.11) ([System76 download](https://system76.com/download-pop/), [It's FOSS 2026-11-25](https://itsfoss.com/news/pop-os-26-04-release/)). Package-based, not image-based. Pop 24.04 added a "Refresh" that reinstalls the OS while keeping files, settings and Flatpaks ([OMG! Ubuntu via search, read 2026-12-07](https://www.omgubuntu.co.uk/2025/12/pop_os-24-04-lts-stable-release)). No A/B rollback found. **Secure Boot: the download page says to turn it OFF to install** ([System76 download](https://system76.com/download-pop/)).
- **Hardware.** Recommended for 26.04: 4 GB RAM, 16 GB storage, 64-bit ([System76 download](https://system76.com/download-pop/)). Separate ISOs: standard (Intel/AMD and NVIDIA 10-series and older), NVIDIA (16-series and newer), ARM64, and ARM with NVIDIA (Thelio Astra). Kernel gains this release include ASUS ROG/TUF laptops and Lenovo charge limits ([It's FOSS](https://itsfoss.com/news/pop-os-26-04-release/)). Old-machine support: not a focus (UNVERIFIED).
- **Apps and extensibility.** COSMIC Store (redesigned in 26.04), Flatpak-first, COSMIC apps (Files, Terminal, Text Editor) written in Rust; the desktop is built on the libcosmic toolkit and open to theme packs ("Constellations") ([Computing for Geeks via search](https://computingforgeeks.com/pop-os-26-04-features/)). App count: UNVERIFIED.
- **AI.** None shipped or announced in the sources I read ([It's FOSS](https://itsfoss.com/news/pop-os-26-04-release/): "not mentioned"). A CUDA/GPU-friendly workstation brand, but no assistant.
- **Offline and sovereignty.** Installs and runs offline; no account needed (UNVERIFIED for 26.04 specifically). Telemetry: UNVERIFIED. Keys: the user does not hold update-signing keys; System76 and Ubuntu do.
- **Security and privacy.** Standard Ubuntu security model plus Rust memory safety in COSMIC. Disabling Secure Boot weakens the boot chain.
- **Customization and community.** `pop-os/cosmic-epoch` has 7,109 GitHub stars; `pop-os/pop` 2,908; `cosmic-comp` 849 and GPL-3.0; last pushes 2026-11-24 to 2026-12-04 (`gh api`, read 2026-12-07). Big, active issue trackers.
- **Licence.** COSMIC compositor GPL-3.0 (`gh api` read 2026-12-07); distro-wide licence not stated on the download page.
- **Price.** Free (no price on the download page).
- **What users love.** Tiling that works with mouse or keyboard, customisation, and a new Rust desktop that reviewers call "functional" and "responsive" ([OMG! Ubuntu](https://www.omgubuntu.co.uk/2025/12/pop_os-24-04-lts-stable-release)).
- **What users complain about.** NVIDIA: poor external-monitor performance across drivers 580 to 590 ([cosmic-comp #1915](https://github.com/pop-os/cosmic-comp/issues/1915), a search result I did not open); suspend failure on lid close with the NVIDIA 595 open modules ([pop-os/pop #4017](https://github.com/pop-os/pop/issues/4017), same caveat); a reviewer saw System Monitor artifacts in a VM ([It's FOSS](https://itsfoss.com/news/pop-os-26-04-release/)). One user's view: bugs now sit mostly in the COSMIC apps suite, not the core.
- **Latest release.** Pop!_OS 26.04 LTS, announced about 2026-11-24 (the download page gives no date; It's FOSS, dated 2026-11-25, says "just announced", so the exact day is UNVERIFIED); upgrades from 24.04 enabled in December ([System76 download](https://system76.com/download-pop/)).

### 2. Linux Mint and LMDE

- **What it is.** The most popular "just works" desktop. Cinnamon (its own desktop), MATE and Xfce editions; **LMDE** is the same experience on Debian instead of Ubuntu.
- **Who makes it, how they earn.** A small volunteer team led by Clement Lefebvre, funded by donations and sponsors (UNVERIFIED this session; I did not open the donations page).
- **Base and build.** Mint 22.3 "Zena" is on Ubuntu Noble with kernel 6.14, security updates to 2029 (the HWE 6.17 ISO is UNVERIFIED, not on the page) ([Mint, read 2026-12-07](https://linuxmint.com/rel_zena_whatsnew.php)). **LMDE 7 "Gigi" is on Debian 13, amd64-only** ([search summary of Mint blog](https://blog.linuxmint.com/?m=202509)). **Mint 27 "Adrien" beta (2026-11-27)** moves to Ubuntu 26.04, Linux 7.0, Cinnamon 6.8 and its own live installer, support to 2031, yearly releases from now on ([Phoronix via search](https://phoronix.com/news/Linux-Mint-27-Beta), [GamingOnLinux](https://www.gamingonlinux.com/2026/11/linux-mint-27-beta-brings-full-wayland-support-to-cinnamon/); sources disagree on the Cinnamon number). Package-based; no A/B. Secure Boot: UNVERIFIED.
- **Hardware.** 2 GB RAM minimum, 4 GB recommended, 20 GB disk, 1024x768 (search summary of Mint docs; the Mint installation guide page I opened did not list figures). 64-bit only since Mint 20 ([Mint install guide](https://linuxmint-installation-guide.readthedocs.io/en/latest/choose.html)). Good on older PCs through Xfce/MATE. ARM: none found. NVIDIA: Driver Manager (UNVERIFIED this session).
- **Apps and extensibility.** Software Manager (APT plus Flatpak) and Cinnamon applets/desklets/themes from a community site; app count UNVERIFIED. Mint deliberately blocks Ubuntu's Snap by default (UNVERIFIED this session; widely reported).
- **AI.** None found in Mint's 22.3 notes or recent blog titles ([Mint](https://linuxmint.com/rel_zena_whatsnew.php)).
- **Offline and sovereignty.** Works offline; no account. Telemetry: the release page links a privacy page but does not describe it (UNVERIFIED). Keys: Ubuntu's and Mint's, not the user's.
- **Security and privacy.** Ubuntu's security updates; Mint adds user-controlled update manager levels (UNVERIFIED this session).
- **Customization and community.** `linuxmint/cinnamon` 5,673 stars, GPL-2.0, pushed 2026-12-07 (`gh api`). Large forum (size UNVERIFIED).
- **Licence.** GPL-2.0 for Cinnamon (`gh api`); the distro is a mix of free-software licences (UNVERIFIED in detail).
- **Price.** Free.
- **What users love.** Familiar, stable, "boring in a good way" (a BetaNews headline: [stability over surprises](https://betanews.com/article/linux-mint-22-3-is-built-for-users-who-value-stability-over-surprises)).
- **What users complain about.** Slow to adopt Wayland and the longest gap between majors, now Christmas 2026 ([OMG! Ubuntu, July 2026](https://www.omgubuntu.co.uk/2026/07/linux-mint-wayland-fully-supported)); a reviewer still saw menus open in the wrong corner on the Wayland session of 22.3 (same article).
- **Latest release.** Mint 22.3 (January 2026, per [OMG! Ubuntu](https://www.omgubuntu.co.uk/2026/01/linux-mint-22-3-released)); Mint 27 beta 2026-11-27; stable expected around Christmas (sources differ).

### 3. Zorin OS

- **What it is.** A Windows-and-macOS-familiar desktop for people leaving Windows 10/11. Layout switcher and polish are the pitch.
- **Who makes it, how they earn.** Zorin Group; sells **Zorin OS Pro** as a one-time purchase (47.99 in US dollars, euros or pounds per [The Register, 2026-04-21](https://www.theregister.com/2026/04/21/zorin_os_181_released/); the zorin.com/os/pro page I read 2026-12-07 shows no figure, only "one-time payment") plus Education and business licences and an affiliate scheme for computer vendors.
- **Base and build.** Ubuntu 24.04 LTS base, GNOME-based; **Zorin OS 19 is to be GNOME-only and released "when ready"**, not on Ubuntu's clock ([The Register 2026-04-21](https://www.theregister.com/2026/04/21/zorin_os_181_released/)). Updates promised to at least June 2029 ([Zorin Pro page](https://zorin.com/os/pro)). Package-based. Secure Boot: not covered on the pages I read.
- **Hardware.** Minimum: 1 GHz dual-core 64-bit CPU, 2 GB RAM, 15 GB (Core) / 35 GB (Education) / 45 GB (Pro), 800x600 ([Zorin help](https://help.zorin.com/docs/getting-started/system-requirements/), read 2026-12-07). Surface with Snapdragon/SQ and Apple-silicon Macs not natively supported (same page). 18.1 brought back a Lite edition ([The Register](https://www.theregister.com/2026/04/21/zorin_os_181_released/)). Sells no hardware that I found; a "Computers" link exists (UNVERIFIED).
- **Apps and extensibility.** Software store with Flatpak/Snap/Flathub (UNVERIFIED in detail); Pro adds 8 premium layouts (12 in total with the 4 core ones), a creative suite, Deskflow, Planify, Xournal++, Network Displays ([Zorin Pro page](https://zorin.com/os/pro)). Zorin Connect for phones (same page).
- **AI.** Not mentioned on the Pro page.
- **Offline and sovereignty.** Core download is free with no purchase needed to try it; works offline (UNVERIFIED). Pro licence: personal use on several machines; businesses need a licence per machine ([Zorin Pro page](https://zorin.com/os/pro)). Telemetry: UNVERIFIED.
- **Security and privacy.** Ubuntu's model; nothing special found.
- **Customization and community.** Active forum at forum.zorin.com (size UNVERIFIED). Source repos: not located on GitHub under `zorinos/zorin-desktop` (404).
- **Licence.** Core is built on open components; **Pro extras are sold, so not all open** (UNVERIFIED which parts are proprietary).
- **Price.** Core free; Pro 47.99 one-time (see above).
- **What users love.** Looks like Windows or macOS on day one; the Windows 10 end-of-life timing helped adoption ([gHacks](https://www.ghacks.net/2025/10/15/zorin-os-18-released-with-advanced-window-tiling-improved-theme-and-more/)).
- **What users complain about.** Hardware breakage after updates: [18.1 breaks GPU, Bluetooth, Wi-Fi drivers](https://forum.zorin.com/t/zorin-os-18-1-breaks-gpu-bluetooth-wi-fi-drivers-after-updating/62354); [kernel updates and NVIDIA](https://forum.zorin.com/t/issue-with-the-latest-kernel-updates/63150); [NVIDIA module loads half the time](https://forum.zorin.com/t/nvidia-module-loading-issues-half-of-the-time/66763); [Too many problems with Zorin 18](https://forum.zorin.com/t/too-many-problems-with-zorin-18/54431). These are single user posts, not confirmed bugs.
- **Latest release.** Zorin OS 18.1, April 2026 ([The Register](https://www.theregister.com/2026/04/21/zorin_os_181_released/)).

### 4. elementary OS

- **What it is.** A design-led, macOS-like desktop (Pantheon) with a curated, Flatpak-only app store.
- **Who makes it, how they earn.** elementary, Inc.; pay-what-you-can downloads, AppCenter app payments, GitHub Sponsors, Patreon and PayPal ([8.1.1 post](https://blog.elementary.io/os-8-1-1-available-now/), [elementary.io via search](https://elementary.io/da/)).
- **Base and build.** Ubuntu LTS plus its HWE kernel (Linux 6.17 in 8.1.1); Wayland default since 8.1 ([8.1.1 post](https://blog.elementary.io/os-8-1-1-available-now/), [OMG! Ubuntu](https://www.omgubuntu.co.uk/2025/12/elementary-os-8-1-is-out-and-it-now-uses-wayland-by-default)). Package-based; automatic updates on by default in 8.1.1. No A/B found. Secure Boot: UNVERIFIED. I found no elementary OS 9 announcement.
- **Hardware.** Latest Intel drivers and better AMD hybrid-GPU power handling; 8.1 added ARM64 images ([AlternativeTo](https://alternativeto.net/news/2025/12/elementary-os-8-1is-out-with-over-1-100-fixes-linux-6-14-arm64-support-and-more)); published minimum specs UNVERIFIED.
- **Apps and extensibility.** AppCenter, Flatpak-only since OS 6; it dropped Ubuntu-packaged apps from the store ([review summary via search](https://tedium.co/2024/11/29/elementary-os-8-thoughts/)); ODRS ratings and add-ons in 8.1. App count UNVERIFIED. Developer experience: a documented HIG, Vala/GTK toolkit (UNVERIFIED in detail).
- **AI.** None found.
- **Offline and sovereignty.** Works offline; no account; telemetry UNVERIFIED.
- **Security and privacy.** Flatpak sandboxing for apps; Helpnet summary says 8.1 has "a stronger focus on system security" ([Help Net Security](https://www.helpnetsecurity.com/2025/12/24/elementary-os-8-1-released/), snippet only).
- **Customization and community.** `elementary/os` 1,215 stars, GPL-3.0; `appcenter` 557 stars (`gh api`). Customisation is deliberately limited.
- **Licence.** GPL-3.0 (`gh api`).
- **Price.** Pay what you can, zero allowed ([OMG! Ubuntu via search](https://www.omgubuntu.co.uk/2025/12/elementary-os-8-1-is-out-and-it-now-uses-wayland-by-default)).
- **What users love.** Looks and feels cohesive; the store is curated.
- **What users complain about.** Thin catalogue and old app versions in AppCenter ([FOSS Force review](https://fossforce.com/2024/12/elementary-os-8-beauty-and-the-flatpak-beast-with-screenshots)); slower development after a co-founder left ([It's FOSS, via search](https://itsfoss.com/news/elementary-os-6-things-to-improve.md)); AppCenter failing to open in a ZDNet review of OS 7. Mostly older releases.
- **Latest release.** 8.1.1, 2026-02-27 ([blog](https://blog.elementary.io/os-8-1-1-available-now/)).

### 5. KDE neon

- **What it is.** KDE's own showcase: stock Ubuntu LTS plus the newest KDE Plasma, built by KDE.
- **Who makes it, how they earn.** The KDE community and KDE e.V.; no product revenue found.
- **Base and build.** Ubuntu 24.04 LTS is my inference (the forum thread never names it; it only asks whether a rebase to 26.04 is under way, so the base is an earlier LTS), rolling KDE on top. No 26.04 rebase shown as of the forum read ([KDE Discuss thread](https://discuss.kde.org/t/updated-isos-for-neon/50632), read 2026-12-07; [other thread](https://discuss.kde.org/t/any-tentative-timeline-for-ubuntu-26-04-base-upgrade/45516)). Package-based. A separate **KDE Linux** (image-based) project exists; a KDE forum answer says there are no formal plans to replace neon ([KDE Discuss](https://discuss.kde.org/t/kde-linux-emerges-will-it-supplement-or-replace-neon/37969)).
- **Hardware.** The host Ubuntu's; no specific minimums read.
- **Apps and extensibility.** Discover plus the whole KDE Gear suite; deep theming.
- **AI.** None found.
- **Offline and sovereignty.** Works offline (UNVERIFIED); no account.
- **Security and privacy.** Ubuntu's; KDE's privacy stance is strong in general (UNVERIFIED for neon).
- **Customization and community.** Highest customisation of the group. neon repos are on KDE's own GitLab, so GitHub stars do not apply.
- **Licence.** KDE software is GPL/LGPL (UNVERIFIED for the packaging).
- **Price.** Free.
- **What users love.** The newest Plasma on an LTS base.
- **What users complain about.** Neglect: the site was quiet for a month, the latest blog post is 2025-10-06, and one user called it "effectively on life support" ([KDE Discuss](https://discuss.kde.org/t/updated-isos-for-neon/50632)). The newest ISO there is 2026-09-03; a rolling build dated 2026-10-25 shipped Plasma 6.8.1 ([LinuxCompatible via search](https://www.linuxcompatible.org/story/kde-neon-20261025-ships-plasma-681-on-30thanniversary-release/)).
- **Latest release.** Rolling; ISO 2026-10-25 (secondary source).

### 6. TUXEDO OS

- **What it is.** The in-house OS of TUXEDO Computers, a German Linux laptop maker. KDE Plasma and the company's own drivers and kernels.
- **Who makes it, how they earn.** Sells laptops and PCs; the OS is free and supports that business.
- **Base and build.** **Today: Ubuntu 24.04 LTS** with TUXEDO-built Plasma, Frameworks, Gear, Mesa, Firefox and more on a semi-rolling model ([TUXEDO page, read 2026-12-07](https://tuxedocomputers.com/en/How-does-the-TUXEDO-OS-release-model-work.tuxedo)). **Announced July 2026: rebase to Debian Testing** ("Continuous Debian"), with Btrfs and Snapper snapshots before package operations, no safe upgrade from the Ubuntu build (clean install), and a beta "in the coming weeks" (Linuxiac gives no date; the FrOSCon 2026-08-16 showing comes only from other, unopened sources, UNVERIFIED) ([Linuxiac](https://linuxiac.com/tuxedo-os-leaves-ubuntu-behind-for-a-debian-testing-base/), [Phoronix](https://phoronix.com/news/TUXEDO-Computers-Goes-Debian), [search summary](https://www.opensourceforu.com/2026/08/tuxedo-os-debian-kernel-model/)). The old build is "Legacy" with support promised to mid-2027 (search summary; UNVERIFIED). Secure Boot: UNVERIFIED.
- **Hardware.** Their strongest card: they sell the hardware and ship the drivers, keyboard-backlight and fan control (UNVERIFIED detail beyond the model page). ARM/NVIDIA: UNVERIFIED.
- **Apps and extensibility.** Discover plus Flatpak; users can request packages via their GitLab ([TUXEDO page](https://tuxedocomputers.com/en/How-does-the-TUXEDO-OS-release-model-work.tuxedo)). Keeping Snap out is stated as a goal.
- **AI.** None. They criticise Canonical's AI roadmap as lacking transparency ([Linuxiac](https://linuxiac.com/tuxedo-os-leaves-ubuntu-behind-for-a-debian-testing-base/)).
- **Offline and sovereignty.** Works offline; no account (UNVERIFIED). They do package a Nextcloud client.
- **Security and privacy.** They say Ubuntu security updates reach users slower than necessary ([Linuxiac](https://linuxiac.com/tuxedo-os-leaves-ubuntu-behind-for-a-debian-testing-base/)).
- **Customization and community.** Code on TUXEDO's own GitLab; community size UNVERIFIED.
- **Licence.** UNVERIFIED (mix of free-software licences).
- **Price.** Free.
- **What users love / complain.** Love: it works on their hardware (UNVERIFIED). Complain: the base switch forces a reinstall; Plasma lagged at 6.5.x while 6.7.x was out ([Linuxiac](https://linuxiac.com/tuxedo-os-leaves-ubuntu-behind-for-a-debian-testing-base/)).
- **Latest release.** Ubuntu-based "TUXEDO OS 4" announced 2024-10-30 ([Linuxiac via search](https://linuxiac.com/tuxedo-os-4-unveiled-with-ubuntu-24-04-1-base/)); Debian beta August 2026. Final date UNVERIFIED.

### 7. Kubuntu and Xubuntu (official Ubuntu flavours)

- **What it is.** Ubuntu with KDE Plasma (Kubuntu) or Xfce (Xubuntu), made by volunteers and recognised by Canonical.
- **Who makes it, how they earn.** Volunteers; Kubuntu is also backed by Kubuntu Focus (laptops) and the "Bullet-Proof KDE" initiative with KDE and Techpaladin ([Phoronix via search](https://www.phoronix.com/news/KDE-Bullet-Proof-Software)). Xubuntu: UNVERIFIED.
- **Base and build.** Straight Ubuntu 26.04 LTS (April 2026); Kubuntu 26.04 has Plasma 6.6 on Linux 7.0; Kubuntu 26.10 is out with Plasma 6.7 ([Kubuntu release notes via search](https://kubuntu.org/news/kubuntu-26-04-release-notes/), [Ubuntu Discourse](https://discourse.ubuntu.com/t/kubuntu-26-10-is-out-whats-actually-on-the-iso/89576)). Package-based. Secure Boot via Ubuntu's shim (UNVERIFIED this session). TUXEDO tells users who want to stay on Ubuntu to move to Kubuntu 26.04.
- **Hardware.** Ubuntu's, including HWE kernels; Xubuntu is the light option (minimums UNVERIFIED).
- **Apps and extensibility.** Ubuntu archive, Flatpak; Kubuntu's minimal install has no Snap but omits many basics ([KDE Discuss](https://discuss.kde.org/t/what-a-real-lts-looks-like-kubuntu-26-04/49379)).
- **AI.** Inherits Ubuntu's coming AI snaps; none by default in 26.04 (see top).
- **Offline and sovereignty.** Works offline. Ubuntu's Pro/telemetry settings apply (UNVERIFIED).
- **Security and privacy.** Ubuntu's; AppArmor etc. (UNVERIFIED this session).
- **Customization and community.** Plasma-level customisation; X11 session not supported by the Kubuntu team ([KDE Discuss](https://discuss.kde.org/t/what-a-real-lts-looks-like-kubuntu-26-04/49379)).
- **Licence.** Free-software mix, same as Ubuntu (UNVERIFIED in detail).
- **Price.** Free.
- **Love / complain.** Love: a real LTS with current Plasma. Complain: Plasma LTS was cancelled upstream (forum thread above); some basics missing in minimal install.
- **Latest release.** Kubuntu 26.10, October 2026 (Ubuntu Discourse, titled "is out").

### 8. MX Linux and antiX

- **What it is.** Debian-based desktops for old and odd hardware. MX is friendly (Xfce, KDE, Fluxbox, with its own tool suite); antiX is a tiny, systemd-free cousin.
- **Who makes it, how they earn.** Community projects, donation-funded (UNVERIFIED).
- **Base and build.** **MX Linux 25 "Infinity" (2025-11-13)** is on Debian 13, x86-64 only, seven downloads; you pick systemd or sysvinit at download time (KDE is systemd-only). A 25.1 release on Debian 13.3 with kernel 6.18 is UNVERIFIED (The Register does not mention it; search snippet only) ([The Register 2025-11-13](https://www.theregister.com/2025/11/13/mx_linux_25_infinity_released/), [Linux Today via search](https://www.linuxtoday.com/blog/mx-linux-25-officially-released-with-debian-13-base/)). **antiX 26 (announcement signed 2026-03-21, page dated 2026-03-28)** is Debian 13 with no systemd or elogind, five init systems (runit default), Full about 2 GB and Core about 660 MB, **64-bit and 32-bit** ([antiX](https://antixlinux.com/antix-26-released/), read 2026-12-07); 26.1 UNVERIFIED. Package-based; MX has a snapshot tool (UNVERIFIED this session). Secure Boot: UNVERIFIED.
- **Hardware.** Strongest for old machines (antiX 32-bit). MX 25 is 64-bit only. A reviewer's NVIDIA Quadro 1000M second display stayed dark ([The Register](https://www.theregister.com/2025/11/13/mx_linux_25_infinity_released/)). Minimum RAM: UNVERIFIED (antiX page does not say).
- **Apps and extensibility.** Debian archive plus Flatpak and MX Package Installer; MX Tools moved to Qt6 ([The Register](https://www.theregister.com/2025/11/13/mx_linux_25_infinity_released/)).
- **AI.** None found.
- **Offline and sovereignty.** Works offline; no account; nothing phones home (UNVERIFIED). Keys: Debian's.
- **Security and privacy.** Debian's; antiX's no-systemd stance is a deliberate attack-surface and control choice (project stance; UNVERIFIED as a security claim).
- **Customization and community.** Forum-driven; large for a non-corporate project (size UNVERIFIED). Repos on their own hosts; `MX-Linux/mx-installer` on GitHub is archived, so GitHub stars do not describe it.
- **Licence.** Free-software mix (UNVERIFIED).
- **Price.** Free.
- **What users love.** Fast on old hardware; no systemd choice (antiX).
- **What users complain about.** "Seven-variant lineup is rather confusing", and the loss of the boot-time systemd toggle ([The Register](https://www.theregister.com/2025/11/13/mx_linux_25_infinity_released/)); no direct version-to-version upgrade path (same article).
- **Latest release.** antiX 26.1 (2026, date UNVERIFIED); MX 25.1 (date UNVERIFIED; mid-2026 by context).

### 9. deepin (Uniontech, China)

- **What it is.** A polished desktop (DDE) with its own apps, from Uniontech, now a Debian-derived system (base release UNVERIFIED) with a partly read-only core and the UOS AI assistant.
- **Who makes it, how they earn.** Uniontech, which sells the commercial UOS in China; deepin is the community edition ([The Register 2026-01-23](https://www.theregister.com/2026/01/23/deepin_25010/)).
- **Base and build.** Debian-derived (UNVERIFIED: The Register says deepin "freely uses bits of Debian and Red Hat tech" and could not confirm the v25 base). **deepin 25 (June 2025)** added "Solid", an OSTree-based layout making `/usr` and friends read-only even for root, with commands to switch it off; no whole-system snapshots in the review ([The Register](https://www.theregister.com/2026/01/23/deepin_25010/)). **25.3 (November 2026)** says snapshots can go to a local disk or USB and adds freeze protection; default kernel 6.6.159 with 6.18.56 optional ([AlternativeTo 2026-11-12](https://alternativeto.net/news/2026/11/deepin-25-3-rolls-out-with-uos-ai-overhaul-freeze-protection-and-a-new-linux-kernel/)). Signing/Secure Boot: UNVERIFIED.
- **Hardware.** The listed x86-64 requirements quoted by The Register: 8 GB RAM, 64 GB disk, 1920x1080 (the reviewer measured about 1 GB RAM in use). Builds for AMD64, ARM64, Loong64 and a RISC-V preview ([The Register](https://www.theregister.com/2026/01/23/deepin_25010/)). That ARM/Loong reach is wider than anyone else here.
- **Apps and extensibility.** Own app store, Agent Store for AI agents (June 2025, [AlternativeTo](https://alternativeto.net/news/2025/6/deepin-25-launches-with-refreshed-ui-immutable-architecture-uos-ai-assistant-and-more)); app count UNVERIFIED.
- **AI.** **Shipped, and the most advanced in this group.** UOS AI assistant, writing agent, Skills Center, and a system-level "Claw Mode" that controls the computer from natural-language commands, hooked to Lark and DingTalk (deepin 25.1.0, 2026-04-10, [deepin](https://www.deepin.org/en/2026/04/10)); 25.3 adds one entry point for MCP, skills and agents ([AlternativeTo](https://alternativeto.net/news/2026/11/deepin-25-3-rolls-out-with-uos-ai-overhaul-freeze-protection-and-a-new-linux-kernel/)). **Local vs cloud: not stated in the sources I read.** I found no human-approval gate described.
- **Offline and sovereignty.** UNVERIFIED. The reviewer had to confirm age to use UOS AI ([The Register](https://www.theregister.com/2026/01/23/deepin_25010/)). A 2025 headline linked there says openSUSE dropped deepin over security concerns (no details given in the article).
- **Security and privacy.** Read-only core is a real plus; AI privacy and data handling: UNVERIFIED (the Register review does not discuss it).
- **Customization and community.** Active code (`linuxdeepin/dde-shell`, 23 stars, GPL-3.0, pushed 2026-12-07; `gh api`); GitHub stars are low because development is mostly on Chinese hosts, so stars understate size.
- **Licence.** GPL-3.0 for dde-shell (`gh api`); the whole distro UNVERIFIED.
- **Price.** Free.
- **What users love.** The look and speed of the desktop ([The Register](https://www.theregister.com/2026/01/23/deepin_25010/)).
- **What users complain about.** VMware and an old ThinkPad had problems; the chatbot's knowledge was dated; the openSUSE security episode (same article). Trust is a Western adoption barrier (my judgement).
- **Latest release.** deepin 25.3, November 2026.

### 10. PureOS (Purism)

- **What it is.** Purism's Debian-based, "free software only" OS for Librem laptops, the Librem 5 phone and Librem 11 tablet; FSF-endorsed (FSF endorsement is from general knowledge; UNVERIFIED this session).
- **Who makes it, how they earn.** Purism, a US company; income comes from hardware ([Purism posts](https://puri.sm/posts/pureos-development-report-july-2026/)).
- **Base and build.** **PureOS 11 "Crimson" (2026-05-20) is on Debian 12**; **PureOS "Dawn" is on Debian 13** and "within a few packages of parity" as of July 2026; kernel requirement for Dawn: UNVERIFIED (not in the Purism report); the Crimson date 2026-05-20 is not in the July report either, it comes from Notebookcheck/Wikipedia snippets ([Purism July 2026 report, read 2026-12-07](https://puri.sm/posts/pureos-development-report-july-2026/), [Wikipedia via search](https://en.wikipedia.org/wiki/PureOS)). Package-based GNOME with its own forks (59 forks handled in July). Secure Boot/updates: not in the report (UNVERIFIED).
- **Hardware.** Purism's own devices (Librem 14/15, Librem 5, Librem 11, Liberty Phone); the main strength is hardware kill switches (Purism claim; UNVERIFIED here).
- **Apps and extensibility.** Debian archive plus Flathub (UNVERIFIED); phone-sized app work with Mobian ([Purism report](https://puri.sm/posts/pureos-development-report-july-2026/)).
- **AI.** None found.
- **Offline and sovereignty.** The most ownership-minded brand in this group in intent; works offline, no account (UNVERIFIED). Keys: Purism's.
- **Security and privacy.** Privacy is the brand; details UNVERIFIED.
- **Customization and community.** Small; forum and Purism posts. Stars: not measured.
- **Licence.** Free-software-only policy (UNVERIFIED in detail).
- **Price.** Free OS; hardware is the product.
- **What users love / complain.** Love: principles. Complain: low-feature, stability-first releases and a base one Debian release behind ([Notebookcheck via search](https://notebookcheck.net/privacy-focused-pureos-11-crimson-drops-with-multiple-changes.1303075.0.html)); the Librem 5/11 monitor-disconnect crash was only fixed in Crimson (same).
- **Latest release.** PureOS 11 Crimson, 2026-05-20.

### 11. Raspberry Pi OS (desktop)

- **What it is.** The default OS for Raspberry Pi boards: Debian plus Raspberry Pi's kernel, firmware and a lightweight desktop. Also a PC/Mac x86 image.
- **Who makes it, how they earn.** Raspberry Pi Ltd, which earns from boards and chips; the OS is free (UNVERIFIED on revenue split).
- **Base and build.** **Debian 13 "Trixie" based, kernel 6.18, builds dated 2026-12-05 to 2026-12-07**; legacy Bookworm builds remain; 32-bit still offered; an x86 PC/Mac image dated 2026-10-13 ([Raspberry Pi downloads, read 2026-12-07](https://www.raspberrypi.com/software/operating-systems/)). Package-based, built with `pi-gen`. The desktop moved to the labwc Wayland compositor ([Tom's Hardware](https://www.tomshardware.com/raspberry-pi/latest-raspberry-pi-os-moves-the-desktop-over-to-wayland)). No A/B image. Secure Boot: UNVERIFIED (Pi boot uses its own signed-boot path; not checked).
- **Hardware.** Pi 3B to Pi 5, 500/500+, Compute Module 3 to 5, Zero 2 W; 32-bit for all models. Download sizes: Desktop 1,130 MB, Full 3,480 MB, Lite 536 MB ([downloads page](https://www.raspberrypi.com/software/operating-systems/)). **This is the hardware class of our Pi 5 target (PLAN-E10 in STATUS.md).**
- **Apps and extensibility.** Debian archive, Raspberry Pi's own packages, a huge maker ecosystem; app count UNVERIFIED.
- **AI.** None in the OS (the AI Kit/AI HAT are hardware accessories; UNVERIFIED here).
- **Offline and sovereignty.** Works offline, no account; the Imager tool can preset Wi-Fi and users (UNVERIFIED).
- **Security and privacy.** Debian plus Pi's own repo; the Pi repo is an extra trust point (UNVERIFIED).
- **Customization and community.** The largest community in this group: `raspberrypi/linux` 13,399 stars, `pi-gen` 3,299 stars, BSD-3-Clause for pi-gen (`gh api`, read 2026-12-07).
- **Licence.** pi-gen BSD-3-Clause; the OS is mixed, with non-commercial Wolfram/Mathematica on the PC image ([downloads page](https://www.raspberrypi.com/software/operating-systems/)).
- **Price.** Free.
- **What users love.** It just boots on every Pi.
- **What users complain about.** The Wayland move came with bugs ([Hackster](https://www.hackster.io/news/raspberry-pi-makes-wayland-the-way-forward-for-all-devices-in-a-new-os-release-but-beware-bugs-833e7b8ee1a1)). Newer complaint themes: UNVERIFIED.
- **Latest release.** Trixie-based builds 2026-12-05/07 (listed on the downloads page; an earlier build from 2026-06-18 reported kernel 6.18.34 per [The Register](https://www.theregister.com/a/5263609), snippet only).

---

## Comparison table

| Competitor | Base (today) | Image-based / rollback | Secure Boot | Hardware floor | Sells hardware | AI shipped | Licence | Price | Latest release |
|---|---|---|---|---|---|---|---|---|---|
| Pop!_OS + COSMIC | Ubuntu 26.04, Linux 7.2 | No; "Refresh" reinstall | Must disable | 4 GB / 16 GB (recommended) | Yes (Thelio, laptops, ARM) | None found | COSMIC GPL-3.0 | Free | 26.04, 2026-11-24 |
| Linux Mint / LMDE | Ubuntu 24.04 (Mint 22.3); Debian 13 (LMDE 7) | No | UNVERIFIED | 2 GB / 20 GB (search summary) | No | None found | GPL (Cinnamon GPL-2.0) | Free | 22.3 Jan 2026; 27 beta 2026-11-27 |
| Zorin OS | Ubuntu 24.04 | No | UNVERIFIED | 2 GB, 15-45 GB | No (UNVERIFIED) | None found | Mixed; Pro extras sold | Core free; Pro $47.99 | 18.1, Apr 2026 |
| elementary OS | Ubuntu LTS + HWE 6.17 | No | UNVERIFIED | UNVERIFIED | No | None found | GPL-3.0 | Pay what you can | 8.1.1, 2026-02-27 |
| KDE neon | Ubuntu 24.04 + rolling KDE | No | UNVERIFIED | Ubuntu's | No | None found | GPL/LGPL (UNVERIFIED) | Free | ISO 2026-10-25 (secondary) |
| TUXEDO OS | Ubuntu 24.04, moving to Debian Testing | Btrfs + Snapper snapshots (new build) | UNVERIFIED | Their laptops | Yes | None | UNVERIFIED | Free | Debian beta Aug 2026 |
| Kubuntu / Xubuntu | Ubuntu 26.04 (and 26.10) | No | Ubuntu's (UNVERIFIED) | Ubuntu's | Kubuntu Focus | Inherits Ubuntu plan | Free-software mix | Free | Kubuntu 26.10, Oct 2026 |
| MX Linux / antiX | Debian 13 | No (snapshot tool, UNVERIFIED) | UNVERIFIED | antiX: 32-bit, tiny | No | None | Free-software mix | Free | MX 25.1; antiX 26.1 |
| deepin | Debian-derived, Linux 6.6 default | Partly read-only (OSTree), snapshots | UNVERIFIED | 8 GB / 64 GB (listed) | No (Uniontech sells UOS) | **Yes: assistant, agents, MCP, computer control** | dde-shell GPL-3.0 | Free | 25.3, Nov 2026 |
| PureOS | Debian 12 (11); Debian 13 (Dawn, not out) | No | UNVERIFIED | Librem hardware | Yes (Librem) | None | Free-software only | Free | 11, 2026-05-20 |
| Raspberry Pi OS | Debian 13, kernel 6.18 | No | UNVERIFIED | Pi 3 to 5, CM, Zero 2 W | Yes (boards) | None in OS | BSD-3 (pi-gen) + mixed | Free | 2026-12-05/07 builds |

---

## Patterns worth taking

Each is a pattern to copy, never code.

1. **Snapshot before every package change (TUXEDO: Btrfs + Snapper).** Maps to our restic pre-snapshot in the updater (PR #15) and the "snapshotted storage" follow-up. Source: [Linuxiac](https://linuxiac.com/tuxedo-os-leaves-ubuntu-behind-for-a-debian-testing-base/). Debian-native: Btrfs and Snapper are in Debian.
2. **Per-hardware ISO variants with plain labels (Pop: "NVIDIA 16-series and newer", "ARM", "ARM + NVIDIA").** Zeus's "runs on almost any machine" promise needs the same plain "which download is mine" page. Source: [System76 download](https://system76.com/download-pop/).
3. **One-click theme/layout packs (Pop "Constellations", Zorin layouts).** Fits the Spaces + kits direction (customisation is key). Sources: [Computing for Geeks](https://computingforgeeks.com/pop-os-26-04-features/), [Zorin Pro](https://zorin.com/os/pro).
4. **A familiar-layout switcher for newcomers (Zorin).** Lowers the first-hour fear for family users. Source: [Zorin Pro](https://zorin.com/os/pro).
5. **Honest upgrade rules in the open (Mint: yearly cadence, upgrade from the beta to stable and from 22.3).** Trust comes from predictability. Source: [Phoronix via search](https://phoronix.com/news/Linux-Mint-27-Beta).
6. **Read-only core with a documented off switch (deepin "Solid").** Validates our read-only image; the off-switch idea belongs in our rescue console, not in the normal UI. Source: [The Register](https://www.theregister.com/2026/01/23/deepin_25010/).
7. **One entry point for tools, skills and agents (deepin 25.3 + MCP).** We already expose MCP through the gateway (PR #24); copy the "one place the user sees what the AI can use" idea, but with approval. Source: [AlternativeTo](https://alternativeto.net/news/2026/11/deepin-25-3-rolls-out-with-uos-ai-overhaul-freeze-protection-and-a-new-linux-kernel/).
8. **Freeze protection: keep taskbar and system monitor alive when the machine stalls (deepin).** Good for a kiosk screen. Same source.
9. **Pay-what-you-can plus sponsor early access (elementary).** A funding model that never gates the OS, in line with our "no outside account, open licence" stance. Source: [8.1.1 post](https://blog.elementary.io/os-8-1-1-available-now/).
10. **A rolling "newer kernel" track beside the stable one (Mint HWE ISO; Pop's fast kernels; antiX/MX "advanced hardware" ISO).** Gives new-hardware owners an option without weakening the signed stable image. Sources: [Mint](https://linuxmint.com/rel_zena_whatsnew.php), [The Register on MX](https://www.theregister.com/2025/11/13/mx_linux_25_infinity_released/). Needs a Debian-native route: trixie-backports kernels.
11. **Say who sells the hardware (System76, TUXEDO, Purism, Raspberry Pi).** All four with hardware have a revenue story the free-only desktops lack. Relevant to the phased hardware order (D-011).

## Where OneMind is already stronger

Only where the repo shows it (see the evidence note above).

| Claim | Evidence in our repo | Who lacks it |
|---|---|---|
| A/B image with a health gate and rollback (code backs this: `os/gate/onemind-health-gate`, `os/rauc/`; **"signed" is not yet true in practice**: the key ceremony and first signed release are still ahead) | PR #10 (Debian 13, RAUC, health gate, QEMU battery) in `docs/leap/STATUS.md`; D-007 | All eleven here: package-based, or reinstall-style refresh; deepin has a partial read-only layer, TUXEDO's new build has snapshots only |
| AI that needs human approval before acting | Gateway approvals and agent principals exist in code (`core/onemind_core/approvals`, PR #9, #24); passkey-signed approvals are only partly done in STATUS.md (CORE-SEC-2 in-progress, CORE-DASH-3 todo); D-027 is a design | deepin ships computer control with no approval step found; Ubuntu's AI is snap-based without a kill switch |
| App scan gate and a Market | App-gate and `scan.json` (PR #25), seed apps (PR #11); note STATUS.md records some seed apps failing their scan | None of these has a scan gate; they rely on Flathub or Ubuntu archives |
| Mesh for reach from anywhere | Headscale/DERP code exists (`core/onemind_core/netconf.py`, `mesh_devices.py`; PR #37), but STATUS.md also lists CORE-NET-1 and CORE-NET-7 as todo, so treat as partly built | Not verified for each rival (none found in sources read) |
| Sovereignty rules (no account, owner holds keys, offline) | D-007 and D-010/D-019 (ceremony and sovereign mode), founder rules | Pop/Mint/Zorin/elementary use vendor or Ubuntu keys; Pop even asks you to turn Secure Boot off |
| Offline map, TAK, radio, devices | Offline map and LoRa/TAK are founder-listed features; **several are not built yet** (see CLAUDE.md "Not built": Map twin, Map base) | None of these has any equivalent |
| Debian 13 stable base. TUXEDO is moving to Debian **Testing**, not 13 stable, so the match is partial | D-007 | TUXEDO (today), Pop, Mint, Zorin, elementary, Kubuntu are still on Ubuntu |

## Where they are ahead of us (honest)

- **Real users and years of hardware fixes.** Pop, Mint and Zorin run on many laptops today; we have not shipped a first signed release (the YubiKey ceremony and signing procedure are still ahead per founder notes).
- **Newest hardware support.** Linux 7.2 and NVIDIA 595 (Pop), Linux 7.0 (Mint 27 beta, Kubuntu) versus our Debian 13 kernel line. Whether we ship a newer kernel track is an open question.
- **A finished desktop shell.** COSMIC (Rust, tiling, store, theme packs) and Cinnamon with Wayland nearly done are mature; our D-016 desktop is built but still being proven on the lab and live rings.
- **Hardware sold with the OS.** System76, TUXEDO, Purism and Raspberry Pi control the whole stack; we are choosing hardware in phases (D-011).
- **Polish in installers.** Mint's live installer, Pop's refresh, MX's keep-/home reinstall.
- **Wider architectures.** deepin covers AMD64, ARM64, Loong64 and RISC-V preview; antiX covers 32-bit.
- **Forums and docs.** Mint, Zorin, Pop and MX have large help forums; we have none yet.

## Threat ratings (0 = none, 5 = could take our users)

Rated for "a competing front door on the same hardware", not for the box features (which none of them offer).

| Competitor | Threat | One-line reason |
|---|---|---|
| Pop!_OS + COSMIC | **3** | Modern hardware, a new Rust desktop, and a hardware maker behind it; no AI or box features, and Secure Boot is off |
| deepin | **3** | The only one with an AI that acts (MCP, computer control) plus a read-only core and wide CPU support; Western trust and privacy questions limit it |
| Raspberry Pi OS | **2.5** | Same Debian 13 base on the Pi 5 hardware we target, and the biggest community; no AI or box features |
| TUXEDO OS | **2.5** | Ahead of us on the Debian-with-snapshots path and sells hardware; Europe-only reach, no AI |
| Linux Mint / LMDE | **2** | Huge goodwill and a Debian edition, but AI-free and slow-moving by design |
| Zorin OS | **2** | Strong switcher marketing; hardware breakage after updates is a recurring complaint |
| PureOS | **1.5** | The same ownership ideals, small reach, a base a release behind |
| MX Linux / antiX | **1.5** | Own the old-hardware and no-systemd niche; none of our promise |
| elementary OS | **1** | Design-led but small; no AI, thin app catalogue |
| Kubuntu / Xubuntu | **1** | Official flavours with a real LTS; just Ubuntu |
| KDE neon | **1** | Showcase distro looks neglected; KDE Linux may supersede it |

## What to watch next year

1. **Mint 27 final and its Wayland default** (stable expected around Christmas 2026, then yearly releases).
2. **COSMIC "Epoch 2"**: System76 links a project board but no date ([System76 download](https://system76.com/download-pop/)). Watch whether System76 adds AI or image-based updates.
3. **TUXEDO OS Debian final**: does the Debian Testing + Btrfs/Snapper model hold up, and does anyone copy "Continuous Debian"? Also watch Debian 14 "Forky" (2027 per [Linuxiac](https://linuxiac.com/tuxedo-os-leaves-ubuntu-behind-for-a-debian-testing-base/)).
4. **Canonical's AI snaps** in Ubuntu 26.10 or 27.04 (sources differ): if they come with a good approval model, our "AI asks first" line gets less unique.
5. **deepin's AI**: whether it adds approvals, local-only models, and reaches Western distros through Debian derivatives.
6. **KDE neon's 26.04 rebase or its fade**, and KDE Linux (an image-based KDE OS).
7. **Zorin OS 19** (GNOME-only, "when ready") and **elementary OS 9** (no announcement found).
8. **PureOS "Dawn"** on Debian 13.
9. **Raspberry Pi OS** moves on Secure Boot or image-based updates (not confirmed either way).
10. **Decision flags.** Nothing here conflicts with D-007. One caution: D-009 dropped the Ubuntu Secure Boot test; since Pop asks users to turn Secure Boot off, our signed-boot path (D-019) stays a real advantage, and nothing here argues for reopening D-009.

## Sources not opened (snippet-only)

I did not open and therefore cite only as search snippets: Pop issue pages (cosmic-comp #1915, pop #4017), OMG! Ubuntu/Phoronix/GamingOnLinux Mint and Pop articles (two Phoronix pages returned 403), the Help Net Security elementary page, the Tom's Hardware Ubuntu AI article, and The Register's 2026-06 Raspberry Pi OS item. Funding details for Mint, MX, Zorin and KDE neon were not verified.

Fact-check 2026-12-07: 26 claims re-checked, 20 corrected.
