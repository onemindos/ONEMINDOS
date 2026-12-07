<!-- SPDX-License-Identifier: Apache-2.0 -->
# Group: Privacy, security and mobile operating systems

Written 2026-12-07. Ties to: D-007 (Debian 13 base), the sovereignty rule (offline, open licence, no outside account, owner holds keys), D-016 (desktop front door), and the phone/headset work (Lane G, XR later).
Evidence key: **[F]** = fetched from the primary source today (URL given). **[S]** = web-search snippet today (URL given, secondary). **[K]** = from my background knowledge, not re-checked today, so treat as **UNVERIFIED** until a builder confirms. No older profiles exist for this group in `research-output/02-competitors/`, so everything here is new.

## The answer first

- **None of these is a "box for a family" competitor.** They are either single-purpose security tools (Tails, Qubes, Whonix, Kali, Parrot), privacy phones (GrapheneOS, CalyxOS, /e/OS, postmarketOS, Librem 5), or the giant phone/headset platforms (Android, Apple, HarmonyOS). Nobody in this group runs an owner's home server, apps, map and AI approval gate in one product.
- **The real pressure is on the phone and headset side.** OneMind's phone app and XR plans must live inside Android, iOS or Android XR, so those three set the rules (store policy, sideloading, attestation). Google halved its Android source releases to twice a year in 2026 [S], and began developer-identity checks for apps from participating stores on 2026-09-30 in Brazil, Indonesia, Singapore and Thailand, with a global rollout planned for 2027 [F https://developer.android.com/developer-verification, read 2026-12-07]. That squeezes the custom-ROM world and is a risk for our own sideloaded phone app.
- **Best patterns to copy:** GrapheneOS-style hardware attestation (a phone proves its software is untouched), Qubes-style compartments (one VM per trust level), Tails-style "amnesic" guest mode, Whonix-style "everything through one gateway" (our capability gateway already echoes this), postmarketOS's six-monthly release train with published end-of-life dates.
- **Highest threat ratings:** Android (4, because our phone and XR depend on it), GrapheneOS (3, the trust benchmark for "sovereign phone"), Qubes (3, the security-purist benchmark). Everything else is 0-2.
- **Honest warning:** several facts below are from search snippets or old knowledge and are labelled. Facts marked UNVERIFIED must not go into marketing until confirmed.

Plain-word glossary (first use): **Attestation** = the device cryptographically proves to a server what software it is running. **Verified Boot** = the phone checks each boot stage is signed before running it. **AOSP** = Android Open Source Project, the open core of Android. **microG** = open re-implementation of Google's phone services so apps work without Google. **Hypervisor / Xen** = software that splits one computer into isolated virtual machines. **Tor** = network that hides who you are talking to. **Sideloading** = installing an app from outside the official store.

## What we compared against (the repo, checked today)

`docs/leap/STATUS.md` says "last updated 2026-11-21 ... not a full row truth audit", so I claim only what exists as code directories. Present in the repo: `os/rauc` (A/B updates), `os/secureboot` (release-signing and trust docs, ceremony procedure), `os/recovery` (rescue system, factory reset, data check), `os/identity/kanidm`, `os/gate`, `mobile/` with native modules `onemind-approval-key`, `onemind-box-trust`, `onemind-private-files`, `onemind-unifiedpush`, `onemind-location`, and `mobile/src/lib/passkeys.ts`, `webauthn.ts`. Whether any of these is finished and tested on hardware is not proven by this check; per project notes (CLAUDE.md) the YubiKey signing ceremony and first signed release are still pending.

---

## Profile 1. Qubes OS

- **What it is:** A desktop OS that runs every app in its own virtual machine ("qube") on the Xen hypervisor, so one hacked app cannot reach the rest. "A reasonably secure operating system" for journalists and security researchers.
- **Who makes it, money:** Invisible Things Lab founder Joanna Rutkowska started it; now the Qubes OS Project with donations, Power Up grants, and hardware partners [K]. Not for-profit software sales. Funding detail UNVERIFIED.
- **Base and build:** Xen dom0 plus templates from Fedora, Debian and Whonix; package-based inside each template, not image-based. Updates by template; dom0 is Fedora-based [K]. Release 4.3.2 announced 2026-10-02; 4.2 reached end of life 2026-06-21; Fedora 43 template near end of life [F https://www.qubes-os.org/news/ read 2026-12-07]. Whonix 18 (Debian 13) templates ship with 4.3 [S https://www.linuxtoday.com/blog/qubes-os-4-3-brings-fedora-42-debian-13-and-whonix-18-templates/]. Secure Boot not supported for the OS itself [K, UNVERIFIED]; Anti Evil Maid uses a TPM.
- **Hardware:** Minimum 64-bit Intel/AMD with virtualization (VT-x+EPT or AMD-V+RVI) and IOMMU (VT-d / AMD-Vi), 6 GB RAM, 32 GB disk. Recommended Intel, 16 GB, 128 GB SSD, Intel integrated graphics, TPM. Page advises against AMD for now; Nvidia may need heavy troubleshooting; AMD Radeon RX580 and older usually work. Certified hardware needs open boot firmware (coreboot); Star Labs StarFighter and StarBook Horizon announced certified 2026-10-21 [F https://doc.qubes-os.org/en/latest/user/hardware/system-requirements.html and news page, read 2026-12-07]. x86-64 only; no ARM. Old machines: only if they have IOMMU.
- **Apps and extensibility:** Any Linux app, Windows via community "Qubes Windows Tools"; no app store. Extended by Salt configuration and templates [K]. App count = distro package counts.
- **AI:** None shipped. Users run local models in a qube (community) [K, UNVERIFIED].
- **Offline and sovereignty:** Fully offline-capable; no account; no telemetry [K]. Owner holds keys. Fully fits our sovereignty rule.
- **Security and privacy model:** Security by compartmentalisation (assume every app can be compromised). Frequent Qubes Security Bulletins: QSB-124 (2026-11-14, split-gpg2 filter bypass), QSB-125 (2026-11-27), QSB-126 (2026-12-05, Xen XSA-543) [F news page]. Publishes a "canary" statement (Canary 049, 2026-12-04) [F].
- **Customization and community:** Large forum (forum.qubes-os.org) and GitHub org; star count UNVERIFIED. Users extend via qubes and Salt.
- **Licence:** GPL v2 for most components [K, UNVERIFIED]. **Price:** free; certified laptops sold by partners (price UNVERIFIED).
- **Loves:** Real isolation, disposable qubes, the ability to run anything. **Complains:** Hardware picky, battery life, GPU support weak, learning curve; Qubes themselves say the requirements page does not guarantee it will run [F]. Forum evidence: https://forum.qubes-os.org (search "hardware" threads; not read today, UNVERIFIED).
- **Latest release:** 4.3.2, 2026-10-02 [F].

## Profile 2. Tails

- **What it is:** A live USB system that routes everything through Tor and leaves no trace on the computer after shutdown (amnesic).
- **Who makes it, money:** The Tails project (a US non-profit umbrella plus European contributors), donations and grants [K, UNVERIFIED details].
- **Base and build:** Debian-based live image, rebuilt each release; boots from USB, read-only; updates by "automatic upgrade" of the USB image; no A/B rollback concept. Signed ISO/USB images with OpenPGP [K, UNVERIFIED]. Latest: Tails 7.18, 2026-11-24 [F https://tails.net/news/index.en.html read 2026-12-07].
- **Hardware:** 64-bit x86-64 only; about 3 GB RAM recommended; 8 GB USB stick minimum; ARM and 32-bit unsupported [F https://tails.net/doc/about/requirements/index.en.html]. No GPU/NVIDIA special support (not published).
- **Apps and extensibility:** Fixed bundle (Tor Browser, Thunderbird, KeePassXC, etc. [K]); optional Persistent Storage for extra packages. No store, no plugin model.
- **AI:** None.
- **Offline and sovereignty:** Works offline for local tasks; no account; no telemetry [K]. Not a server OS: forgets everything by design.
- **Security and privacy model:** Threat model is a surveillance-facing individual on a borrowed computer; Tor for all traffic; wipes RAM on shutdown [K].
- **Customization and community:** Mailing lists, GitLab; stars N/A (GitLab). Small, volunteer-driven.
- **Licence:** GPL v3 or later [F https://tails.net/doc/about/license/index.en.html, read 2026-12-07]; includes closed firmware blobs like Debian. **Price:** free.
- **Loves:** Plug in, browse safely, unplug. **Complains:** Cannot be a daily OS or host services; Tor slow [K].
- **Latest release:** 7.18, 2026-11-24 [F].

## Profile 3. Whonix

- **What it is:** Two virtual machines: a Gateway that forces all traffic through Tor and a Workstation that can only talk to it; also Kicksecure, a hardened Debian.
- **Who makes it, money:** Whonix project (founder Patrick Schleizer), donations [K, UNVERIFIED].
- **Base and build:** Debian 13 based since Whonix 18 (LXQt desktop, Wayland default) [S https://habr.com/ru/post/971216, https://linuxiac.com/whonix-18-0-privacy-focused-linux-distro-released/]. Package-based VM images; also ships as Qubes templates. Whonix 17 reached end of security support [S forums.whonix.org]. Latest seen: 18.2.4.2 around 2026-11-06 [S https://forums.whonix.org/latest; no official announcement confirmed]. The official wiki news URL returned HTTP 404 today.
- **Hardware:** Runs wherever VirtualBox, KVM or Qubes runs; minimums not confirmed (UNVERIFIED).
- **Apps and extensibility:** Debian packages in the Workstation. No store.
- **AI:** None.
- **Offline and sovereignty:** Needs Tor to be useful; no account; no telemetry [K].
- **Security and privacy model:** Gateway isolation means malware in the Workstation cannot learn the real IP. This is the closest conceptual match to our rule that every action goes through one gateway.
- **Customization and community:** Forum (forums.whonix.org), GitHub; size UNVERIFIED.
- **Licence:** GPL v3+ for most [K, UNVERIFIED]. **Price:** free.
- **Loves:** Strong IP-leak resistance. **Complains:** Complex to set up; Tor-only usage is slow [K].
- **Latest release:** 18.2.x, late 2026 [S].

## Profile 4. Kali Linux (and Profile 5, Parrot)

- **What they are:** Debian-based toolkits for penetration testers (Kali) and for pen-testing, privacy and daily use (Parrot).
- **Who makes them, money:** Kali by OffSec (Offensive Security), which sells training; Parrot by Parrot Security, with a paid community/enterprise offer [K, UNVERIFIED].
- **Base and build:** Debian-based, rolling (Kali) and release-based (Parrot); package-based (apt), no A/B rollback. Kali 2026.3 published 2026-10-26 ("Build-Scripts Refresh") [F https://www.kali.org/blog/]. Parrot 7.5 published 2026-12-05 [F https://parrotsec.org/blog/]; Parrot's Debian base not stated on the page.
- **Hardware:** Kali: x86-64, ARM boards (Raspberry Pi), NetHunter for Android phones [K, UNVERIFIED specifics]. Parrot: x86-64 and ARM [K, UNVERIFIED]. Specs minimums not confirmed.
- **Apps and extensibility:** Hundreds of security tools in apt; Kali tool count UNVERIFIED (about 600 [K]).
- **AI:** Kali blog posted in Feb 2026 about using Claude Desktop with Kali and in March 2026 about a local LLM with Ollama and 5ire [F kali.org/blog titles]. That is guidance for connecting AI tools, not an OS-integrated agent. Parrot AI: UNVERIFIED.
- **Offline and sovereignty:** Run offline; no account; telemetry minimal [K].
- **Security and privacy model:** Tools for attackers. Kali is not recommended as a daily OS [K].
- **Customization and community:** Large communities; Kali on GitLab; stars UNVERIFIED.
- **Licence:** Mostly GPL, mixed [K]. **Price:** free.
- **Loves:** Tools preinstalled. **Complains:** Not a normal desktop; root-by-default history [K].
- **Latest release:** Kali 2026.3 (2026-10-26); Parrot 7.5 (2026-12-05) [F].
- **Why they matter to us:** the AI-plus-tools pattern (an LLM driving real security tools) is exactly the "AI proposes, human approves" surface our gateway governs. Our rescue and scan gate are the defensive mirror.

## Profile 6. GrapheneOS

- **What it is:** A hardened Android for Pixel phones with the best-known security record of any mobile OS outside Apple/Google.
- **Who makes it, money:** GrapheneOS Foundation (Canadian non-profit), donations [K, UNVERIFIED]. Lead developer is public.
- **Base and build:** AOSP with security changes (hardened memory allocator, sandboxed Google Play compatibility layer, per-app network and sensor permissions) [K]. Image-based (OS image flashed; over-the-air A/B updates through Android's updater) with locked-bootloader Verified Boot using the project's own signing key [K]. Latest build 2026120600 on Alpha/Beta; Stable on 2026113000 [F https://grapheneos.org/releases read 2026-12-07; dates inferred from version strings].
- **Hardware:** Pixels only (21 listed): Pixel 10a, 10 family, 9a, 9 family, 8a, 8 family, Fold, Tablet, 7a, 7 family, 6a; Pixel 6 and 6 Pro on "legacy extended support" with patch level frozen at 2026-11-01 and the project advising against continued use [F releases page]. Chosen because Pixels allow a user-set verified-boot key and have strong secure hardware [K]. No Nvidia/ARM server angle. Old-machine support is the weakness: tied to Google's Pixel hardware.
- **Apps and extensibility:** Play Store optional through sandboxed Google Play; apps from F-Droid or direct APK; its own app repository for core apps [K]. Android app ecosystem (millions) works; some banking apps check Play integrity (see complaints).
- **AI:** None built in by the project [K, UNVERIFIED]; apps can run local models.
- **Offline and sovereignty:** Works with no Google account; no telemetry [K]. Owner holds the lock/unlock; project holds the signing key for OS updates (not the owner). Our owner-holds-keys claim goes further.
- **Security and privacy model:** Verified Boot with project-key re-lock, hardware attestation via its Auditor app (two devices verify each other, optional remote attestation server) [K], duress PIN, auto-reboot, USB lockdown, Pixel's Titan security chip, MTE memory tagging on supported Pixels [K, UNVERIFIED which ones].
- **Customization and community:** Active forum (discuss.grapheneos.org) and large GitHub following; stars UNVERIFIED. Users use profiles (multiple isolated users) for separation.
- **Licence:** Mostly MIT/Apache with AOSP parts; some project code under other open licences [K, UNVERIFIED]. **Price:** free; Pixel bought separately; a partner sells pre-installed phones [K, UNVERIFIED].
- **Loves:** Strongest practical phone security and update speed. **Complains:** Pixel-only; Google-side risks. Google's move to twice-yearly AOSP source drops and harder Pixel kernel source access could delay updates [S https://www.theregister.com/2026/01/08/google_aosp_changes/, https://discuss.grapheneos.org/d/30133-google-will-now-only-release-android-source-code-twice-a-year/3, https://www.androidauthority.com/aosp-source-code-schedule-3630018/]. Some apps reject non-Google-certified phones [K, UNVERIFIED current state].
- **Latest release:** 2026120600 (Alpha/Beta), 2026113000 (Stable) [F].

## Profile 7. CalyxOS

- **What it is:** A privacy-focused Android for Pixels, Fairphone and Motorola devices with microG built in, easier than GrapheneOS but with weaker hardening.
- **Who makes it, money:** The Calyx Institute (US non-profit, also an ISP); donations [K, UNVERIFIED].
- **Base and build:** AOSP; image-based with A/B OTA; Verified Boot with relockable bootloader [K]. Release 8.0.5.50 on 2026-12-01; Android 17 based 8.0.0.0 rollout began 2026-10-01; system app updater (Chromium, microG) added 2026-10-30 [F https://calyxos.org/news/ read 2026-12-07].
- **Hardware:** Supported: Pixel 6 through 10a for current updates; Fairphone and Motorola devices; support ended for Pixel 3, 3 XL, 3a, 3a XL, 4, 4 XL, 4a and SHIFT6MQ (announced March 2025) [F news page]. Exact full list UNVERIFIED.
- **Apps and extensibility:** F-Droid and Aurora Store; microG lets many Google-dependent apps run. App count = Android's.
- **AI:** None [K, UNVERIFIED].
- **Offline and sovereignty:** No Google account needed; microG optional; Calyx offers an optional account/ISP service [K].
- **Security and privacy model:** Verified Boot, sandboxed apps, Datura firewall, Signal-like defaults [K, UNVERIFIED]. Less hardening than GrapheneOS.
- **Customization and community:** Matrix chat (left Telegram Sept 2025), GitLab [F news page]. Smaller than Graphene.
- **Licence:** Apache-2.0/AOSP derived [K, UNVERIFIED]. **Price:** free.
- **Loves:** Easy install and microG compatibility [K]. **Complains:** A development hiatus from 2025-08 (last update 2025-08-27) until the project returned on 2026-07-01 with 7.2.2.0 (Android 16) [F https://calyxos.org/news/ read 2026-12-07]; devices dropped; security update delays [K]. This is a sustainability lesson: a small non-profit stalled and a user base was stranded.
- **Latest release:** 8.0.5.50, 2026-12-01 [F].

## Profile 8. /e/OS (Murena)

- **What it is:** A de-Googled Android with its own cloud account, apps store, and phones sold pre-installed.
- **Who makes it, money:** Murena SAS (France), founded by Gaël Duval; earns from phones (Murena One, Two), Fairphone partnerships, paid cloud storage plans [F https://doc.e.foundation/devices/; F "Murena One and Two sold directly by Murena"; plan prices UNVERIFIED].
- **Base and build:** AOSP with microG; image-based, OTA updates. Newest base in listings: Android 16 [F doc.e.foundation/devices/]. Official builds mostly on lockable bootloaders; community builds mostly not [F same page].
- **Hardware:** 287 devices officially supported (about 25 tagged official-tested) [F same page, read 2026-12-07]. Broadest device support in this group. Pre-installed phones from Murena and Fairphone.
- **Apps and extensibility:** App Lounge (Play and F-Droid apps with privacy scores) [K]; Android app ecosystem.
- **AI:** None shipped to my knowledge [K, UNVERIFIED].
- **Offline and sovereignty:** Works without an account; a free Murena Workspace account recommended, not required [F same page]. Cloud hosted by Murena (a trust dependency for those who use it).
- **Security and privacy model:** Removes Google tracking; Advanced Privacy tool (tracker blocker, IP hiding) [K]. Less hardening than Graphene; community builds have userdebug builds with unlockable bootloaders [F].
- **Customization and community:** Forum and GitLab; stars UNVERIFIED. Good as a consumer story.
- **Licence:** Apache-2.0 mostly; some components GPL [K, UNVERIFIED]. **Price:** OS free; Murena phones paid (UNVERIFIED current prices).
- **Loves:** Works on many phones; consumer-friendly. **Complains:** Security patch lag, bugs on community builds [K, UNVERIFIED].
- **Latest release:** Android 16 based (exact version and date not stated on the page) [F].

## Profile 9. postmarketOS

- **What it is:** A real Linux (Alpine) for phones and tablets so old phones keep working for a decade.
- **Who makes it, money:** Volunteer community plus grants (NLnet/NGI) [S https://nlnet.nl/project/pmOS-25-26/]. **CONFIRMED 2026-12-07:** postmarketos.org redirects (301) to nura.eco, which says "Nura was formerly known as postmarketOS"; the "Project rebrand: Nura" post is dated 2026-09-27 [F https://nura.eco/ and https://nura.eco/blog/]. Use the name Nura (formerly postmarketOS) from here on.
- **Base and build:** Alpine Linux (musl, busybox) with per-device kernels; package-based with apk; no A/B; stable releases every six months (June and December), each with a published end-of-life date: v26.06 (2026-06-21, Alpine 3.24, GNOME 50, KDE Plasma 6.6, Phosh 0.55, sudo-rs by default) with EOL 2027-01-31; v25.12 EOL 2026-07-31 [S https://postmarketos.org/blog/2026/06/21/v26.06-release/, https://docs.postmarketos.org/pmaports/main/releases.html]. Checked 2026-12-07: no v26.12 on the Nura blog; latest release listed is v26.06 (2026-06-21) [F https://nura.eco/blog/].
- **Hardware:** About 254 devices in the "testing" category in v26.06 [S snippet]; many are old Android phones; only a handful fully work. Broad ARM support, Pine64 phones, Librem 5.
- **Apps and extensibility:** Alpine packages, Flatpak, Waydroid for Android apps [K]. Developer-first.
- **AI:** None.
- **Offline and sovereignty:** Fully offline-capable; no account; no telemetry [K]. Owner holds keys (no signing story for users beyond kernel images).
- **Security and privacy model:** Open source Linux; no verified boot on most devices [K, UNVERIFIED]; not a hardened OS.
- **Customization and community:** Active Matrix/Mastodon community; GitLab; strong "make old hardware live" story.
- **Licence:** Mostly GPL/MIT (Alpine ecosystem) [K, UNVERIFIED]. **Price:** free.
- **Loves:** Old phones live again; full Linux. **Complains:** Many devices lack working modem, camera or battery management [K, UNVERIFIED current state].
- **Latest release:** v26.06, 2026-06-21 [F nura.eco/blog].

## Profile 10. Librem 5 and PureOS (Purism)

- **What it is:** A privacy phone with three hardware kill switches running PureOS, a Debian-based Linux.
- **Who makes it, money:** Purism SPC (public benefit corporation); sells hardware, subscriptions, and software support [K].
- **Base and build:** PureOS is Debian-based; package-based with apt; no A/B rollback published in what I read. Phone shell Phosh. Coreboot on laptops; phone boot details UNVERIFIED.
- **Hardware:** Librem 5: $899+ for the 3 GB/32 GB model, status Backorder with lead time "Coming Soon"; three kill switches (Wi-Fi, cellular, mic/cameras; all off also disables GPS); the Librem 5 v2 (8 GB) is in crowdfunding at $1,599+ or $129 plus $99 a month; a separate Made-in-USA "Liberty Phone" at $1,999+ [F https://puri.sm/products/librem-5/ read 2026-12-07].
- **Apps and extensibility:** Debian packages, Flatpak; small mobile-app set.
- **AI:** None.
- **Offline and sovereignty:** Fully offline-capable; no account; hardware kill switches are a sovereignty feature.
- **Security and privacy model:** Kill switches and free-software firmware as much as possible [K].
- **Customization and community:** Small; forum. Delivery delays are the recurring story [K, UNVERIFIED].
- **Licence:** Free software (GPL mostly) [K]. **Price:** see above.
- **Loves:** Real kill switches. **Complains:** Price versus performance, long delays, battery [K, UNVERIFIED].
- **Latest release:** PureOS version/date UNVERIFIED; Librem 5 v2 in crowdfunding [F].

## Profile 11. Android itself (and Android XR)

- **What it is:** Google's phone OS used by billions of devices, with Android XR as the version for headsets and glasses.
- **Who makes it, money:** Google (Alphabet); advertising, Play Store fees and services [K].
- **Base and build:** Linux kernel plus Android; A/B updates with automatic rollback and Verified Boot are standard [K]. Since 2026 Google publishes new AOSP source only twice a year (Q2 and Q4) while monthly security patches continue [S https://www.theregister.com/2026/01/08/google_aosp_changes/, https://www.androidauthority.com/aosp-source-code-schedule-3630018/]. Android 17 exists (developer page live; CalyxOS and GrapheneOS ship it) [F https://developer.android.com/about/versions/17, read 2026-12-07]; stable release date not stated there, UNVERIFIED. Google's developer page link I fetched pointed to Android 15 docs, so source.android.com is not a reliable date source [F https://source.android.com/docs/whatsnew].
- **Hardware:** Any phone maker; Android XR: Samsung Galaxy XR headset launched 2025-10-21 at $1,799.99 (US, Korea), controller about $250 extra [F https://www.macrumors.com/2025/10/21/samsung-galaxy-xr-headset/]; Samsung glasses expected fall 2026 (price unannounced); XREAL Aura glasses starting at $1,279, shipping mid-November 2026 [S https://www.macrumors.com/2025/10/21/samsung-galaxy-xr-headset/, https://androidauthority.com/xreal-aura-android-xr-glasses-price-availability-3719491, https://9to5google.com/2026/07/27/samsung-android-xr-glasses-integration-price-tease/].
- **Apps and extensibility:** Google Play (millions of apps; count UNVERIFIED today); sideloading allowed today. Google's developer verification took effect 2026-09-30 for users installing from participating stores in Brazil, Indonesia, Singapore and Thailand (certified devices, Android 8+), with global expansion in 2027; a "power user advanced flow" for unverified apps and free limited-distribution accounts (up to 50 devices, no ID or fee) exist for hobbyists [F https://developer.android.com/developer-verification, read 2026-12-07]. F-Droid warned of risk [S]. Effect on our own sideloaded phone app: not yet in our regions, but plan for 2027. Galaxy XR runs Android apps [S gsmarena].
- **AI:** Gemini is built in; on-device Gemini Nano via system AICore on supported phones [K, UNVERIFIED today]. Cloud-first for large features. Android XR's pitch is AI-assisted glasses [S].
- **Offline and sovereignty:** Phone works offline; Google account strongly pushed at setup; telemetry on by default in Google services [K]. Google holds the signing roots on certified devices; owner does not.
- **Security and privacy model:** App sandbox, Verified Boot, Play Integrity attestation API (apps ask Google whether a device is genuine) [K]. Attestation is controlled by Google, not the owner; this is the key difference from our owner-held keys.
- **Customization and community:** Largest developer ecosystem on earth; AOSP forks (GrapheneOS, Calyx, /e/) depend on Google's source drops.
- **Licence:** AOSP Apache-2.0 plus GPL kernel; Google apps and Play are proprietary [K]. **Price:** free to OEMs; Android XR headsets are hardware prices above.
- **Loves:** Apps for everything. **Complains:** Tracking, forced updates control, shrinking openness: AOSP drops halved, sideloading checks planned [S].
- **Latest release:** Android 17 (QPR releases), date UNVERIFIED; Galaxy XR on sale since 2025-10-21 [S].

## Profile 12. Apple iOS and visionOS

- **What it is:** Apple's closed phone OS and the headset OS (Vision Pro).
- **Who makes it, money:** Apple; hardware sales, services, App Store 15-30% fees [K].
- **Base and build:** Closed, signed, image-based; secure boot chain; rollback blocked on purpose (no downgrades) [K]. visionOS 26 shipped with the Vision Pro M5 in October 2025 [S https://www.apple.com/newsroom/2025/10/apple-vision-pro-upgraded-with-the-m5-chip-and-dual-knit-band/]. visionOS 27: no information found.
- **Hardware:** Apple devices only. Vision Pro M5 launched at $3,499 and runs visionOS 26 [F https://www.apple.com/newsroom/2025/10/apple-vision-pro-upgraded-with-the-m5-chip-and-dual-knit-band/]; one source says a June 2026 increase to $3,699 (single source, **UNVERIFIED**) [S macrumors roundup]. A next-generation headset is reportedly paused [S].
- **Apps and extensibility:** App Store only in most regions (EU alternative stores exist [K, UNVERIFIED current state]); about 2 million apps [K, UNVERIFIED]. SDK excellent; locked distribution.
- **AI:** Apple Intelligence mixes on-device models and Private Cloud Compute (cloud verifiable by researchers) [K, UNVERIFIED today]; visionOS 26 expanded Apple Intelligence features [S].
- **Offline and sovereignty:** Apple ID required for normal use; telemetry opt-in/out options exist; Apple holds all keys; owner cannot replace the OS.
- **Security and privacy model:** Strongest consumer mainstream security (Secure Enclave, Lockdown Mode, App Attest for developers) [K]. Trust earned by track record, App Review, and published security guides.
- **Customization and community:** Huge developer ecosystem; users cannot change the system.
- **Licence:** Proprietary. **Price:** hardware only (Vision Pro above).
- **Loves:** Polish, integration. **Complains:** Lock-in, fees, no sideloading in most places, cost.
- **Latest release:** visionOS 26 (October 2025); iOS version UNVERIFIED [S].
- **Why it matters:** iPhone and Vision Pro users are an audience our app must serve; our app must go through the App Store and its rules (Apple controls whether our approval flow and local network permission are allowed).

## Profile 13. HarmonyOS (Huawei)

- **What it is:** Huawei's own phone/tablet/IoT OS, now independent of Android (HarmonyOS NEXT lineage).
- **Who makes it, money:** Huawei; hardware, AppGallery services [K].
- **Base and build:** Closed OS core on OpenHarmony (open-source part) [K, UNVERIFIED]; signed images; updates OTA.
- **Hardware:** Huawei phones, tablets, laptops, watches, cars. As of 2026-12-02 Huawei says over 103 million devices on HarmonyOS 5, 6 and 7, 12 million registered developers, over 460,000 apps and atomic services on AppGallery, over 17,000 offered outside China [S https://www.huaweicentral.com/harmonyos-devices-phone-apps-2026/; all numbers are Huawei claims relayed by press, not audited].
- **Apps and extensibility:** AppGallery; native apps; HarmonyOS 6 added an AI agent framework [S https://m.gsmarena.com/huawei_unveils_harmonyos_6_with_new_ai_framework_dev_beta_now_out-news-68349.php]. Sources disagree on app counts (40M+ "apps and services" vs 460,000 apps) so use the lower, consistent one. A Huawei executive reportedly said the top 5,000 apps account for 99.9% of time spent [S snippet].
- **AI:** Agent framework shipped in HarmonyOS 6 (details and local-vs-cloud split UNVERIFIED).
- **Offline and sovereignty:** Huawei account needed; data under Chinese jurisdiction; not sovereign for our target buyer outside China.
- **Security and privacy model:** Closed; Huawei holds keys.
- **Customization and community:** Large Chinese developer base; international footprint small.
- **Licence:** Proprietary on top of OpenHarmony's Apache-2.0 [K, UNVERIFIED]. **Price:** bundled with devices.
- **Loves / complains:** Reports of strong integration and fast growth in China; limited global apps and Western-market sanctions [K, UNVERIFIED].
- **Latest release:** HarmonyOS 6 shipped Oct 2025; "7" mentioned in Dec 2026 count [S]; dates UNVERIFIED.

---

## Comparison table (same columns, one row per competitor)

| Competitor | Base / update model | Hardware | Apps | AI shipped today | Offline / account | Trust earned by | Licence | Price | Latest release |
|---|---|---|---|---|---|---|---|---|---|
| Qubes OS | Xen + Fedora/Debian/Whonix templates; per-template packages [F/K] | x86-64, IOMMU, 6 GB min, 16 GB rec. [F] | Any Linux app | None | Offline, no account [K] | Isolation design, bulletins, canary [F] | GPLv2 mostly [K, UNVERIFIED] | Free | 4.3.2, 2026-10-02 [F] |
| Tails | Debian live USB, auto-upgrade [K] | x86-64, ~3 GB, 8 GB USB [F] | Fixed bundle | None | Offline, amnesic | Tor + track record | GPLv3+ [K, UNVERIFIED] | Free | 7.18, 2026-11-24 [F] |
| Whonix | Debian 13 VMs, Gateway+Workstation [S] | Any VM host | Debian packages | None | Needs Tor | Design (leak-proof gateway) | GPLv3+ [K, UNVERIFIED] | Free | 18.2.x, Nov 2026 [S] |
| Kali | Debian rolling [F] | x86-64, ARM, NetHunter [K] | ~600 security tools [K] | Blog guides only [F] | Offline OK | OffSec brand | GPL mixed [K] | Free | 2026.3, 2026-10-26 [F] |
| Parrot | Debian-based, releases [F] | x86-64, ARM [K] | Tools + daily use | UNVERIFIED | Offline OK | Community | GPL mixed [K] | Free | 7.5, 2026-12-05 [F] |
| GrapheneOS | AOSP, A/B OTA, own verified-boot key [K/F] | Pixel 6a to 10a only [F] | Android apps, sandboxed Play | None by project [K] | No Google account | Hardening record, attestation Auditor [K] | MIT/Apache mix [K, UNVERIFIED] | Free | 2026120600 alpha, 2026113000 stable [F] |
| CalyxOS | AOSP + microG, A/B OTA [K/F] | Pixel 6 to 10a, Fairphone, Motorola [F] | Android apps | None | No account needed | Non-profit, Calyx ISP | Apache/AOSP [K, UNVERIFIED] | Free | 8.0.5.50, 2026-12-01 [F] |
| /e/OS | AOSP + microG, OTA [F/K] | 287 devices [F] | App Lounge, Android apps | None [K] | Account optional [F] | Murena, pre-installed phones | Apache mostly [K, UNVERIFIED] | OS free, phones paid | Android 16 base [F] |
| postmarketOS | Alpine, apk, 6-monthly [S] | ~254 testing devices [S] | Alpine + Flatpak + Waydroid [K] | None | Offline, no account | Community, long support | GPL/MIT mix [K, UNVERIFIED] | Free | v26.06, 2026-06-21 [S] |
| Librem 5 / PureOS | Debian-based, apt [K/F] | Own phone, 3 kill switches [F] | Debian + Flatpak | None | Offline, no account | Hardware kill switches | Free software [K] | $899+ (backorder) [F] | Phone v2 in crowdfunding [F] |
| Android / XR | Linux, A/B, verified boot, 2x/yr AOSP [S/K] | Any OEM; Galaxy XR $1,799.99 [S] | Google Play, sideload (checks planned) [S] | Gemini, AICore [K] | Google account pushed | Scale, Play Integrity | AOSP Apache + proprietary [K] | Free to OEMs | Android 17 (date UNVERIFIED) |
| Apple iOS / visionOS | Closed signed image, no downgrade [K] | Apple only; Vision Pro $3,499 (maybe $3,699) [S] | App Store only (mostly) | Apple Intelligence [S/K] | Apple ID | Secure Enclave, Private Cloud Compute [K] | Proprietary | Hardware | visionOS 26, Oct 2025 [S] |
| HarmonyOS | Closed on OpenHarmony [K] | Huawei devices; 103M installed (claim) [S] | AppGallery 460,000 [S] | Agent framework [S] | Huawei account | National champion | Proprietary on Apache base [K] | Bundled | HarmonyOS 6 (Oct 2025) [S] |

---

## Patterns worth taking

1. **Owner-checkable hardware attestation (GrapheneOS Auditor).** Two devices verify each other's boot state; optional remote checker [K; https://grapheneos.org/features, not re-read today]. Fit: our phone's `onemind-box-trust` and `onemind-approval-key` modules could show "box and phone are unmodified" before approvals. Founder rule from 2026-12-04 already asks for solid biometric proof via key attestation.
2. **Compartments by trust level (Qubes).** Disposable VMs and one VM per purpose [F system-requirements page, K]. Fit: k3s namespaces and a "guest/visitor" profile; show the owner a colour per trust level.
3. **Amnesic guest mode (Tails).** A session that leaves no trace [F Tails requirements page, K]. Fit: a visitor screen on the family box that wipes on logout.
4. **One gateway for everything (Whonix).** The Workstation can only reach the network through the Gateway [S, K]. We already say AI never actuates without human approval; same shape, different resource.
5. **Published end-of-life dates and a fixed release train (postmarketOS).** June/December releases, each with a stated EOL [S https://docs.postmarketos.org/pmaports/main/releases.html]. Fit: put EOL on every image and kit.
6. **Per-app updater for system apps (CalyxOS, 2026-10-30).** Chromium and microG update without a full OS update [F calyxos.org/news]. Fit: Market kits updating independently of the A/B image, which we already plan.
7. **Honest device lists with legacy tier (GrapheneOS).** Pixel 6 and 6 Pro labelled "legacy extended support," patch level frozen, "recommends against" [F releases page]. Fit: Debian-native hardware tiers: Supported, Legacy, Not recommended.
8. **Kill switches and hardware-state display (Librem 5).** Three switches shown as physical state [F puri.sm]. Fit: show mic/camera/radio state on the dashboard and later on the Dell's screen.
9. **Security bulletins plus a warrant canary (Qubes).** QSB numbering and "canary" statements [F qubes-os.org/news]. Fit: our `SECURITY.md` and signed update notes; the canary idea suits our sovereign positioning.
10. **AI documented as helper for security tools (Kali).** Posts on Claude Desktop and Ollama with Kali [F kali.org/blog titles]. Fit: our gateway is the safer way to let an AI use tools: policy and human approval.
11. **Funding warning (CalyxOS hiatus).** A small project paused in 2025 and stranded users [F calyxos.org/news]. Fit: our signed-release continuity and bus-factor plan (key holders in three places per project notes).

## Where OneMind is already stronger (only what the repo shows)

| Claim | Evidence in repo | Caveat |
|---|---|---|
| A whole home/team box OS, not a single-purpose tool | `os/`, `core/`, `dashboard/`, `desktop/`, `mobile/`, `apps/` all exist | Maturity unproven; STATUS.md stale (2026-11-21) |
| A/B image with automatic rollback | `os/rauc`, `os/gate/onemind-health-gate` exist | **Partly backed:** the gate script exists, but it logs "no rollback" for a fresh slot that is unhealthy, owner rollback (CORE-UPDATE-2) is in-progress and the Pi 5 tryboot image (PLAN-E10) is todo; not proven on hardware. None of Tails/Qubes/Whonix/Kali/Parrot/PureOS/postmarketOS publishes A/B rollback in what I read [F/K]; Android, Graphene and Calyx do (phones) |
| Owner-held signing keys and ceremony | `os/secureboot/RELEASE-SIGNING.md`, `CRITERIA-RELEASE-SIGNING.md` | Ceremony and first signed release still pending (project notes) |
| Recovery and factory reset on the box | `os/recovery/` (rescue, factory-reset, data check) | Rescue console CORE-UPDATE-8 is only in-review; not hardware-proven |
| Human-approval gate for AI | `core/onemind_core` has approvals code; the phone module is native stubs only | **Partly backed:** STATUS.md: passkey-signed approvals CORE-SEC-2 in-progress, dashboard approvals card CORE-DASH-3 todo. None of this group ships an AI approval gate; Kali only blogs about AI tools [F] |
| Push without Google | `mobile/modules/onemind-unifiedpush` | UnifiedPush is an existing open standard; we only integrate it |
| Identity server on the box | `os/identity/kanidm` has only a provisioning script and yaml | **Downgraded:** STATUS.md row UMB-ACCT-1 (Kanidm spike) is `todo`; do not claim it |
| Offline-first, no outside account | Founder rule and Debian base; repo docs | Audit per feature before marketing |

## Where they are ahead of us (honest)

- **Proven trust.** GrapheneOS, Qubes and Tails have years of public security scrutiny; Apple has Secure Enclave and Private Cloud Compute. We have no external audit or signed release yet.
- **Real phone OS hardening.** We ship an app on Android/iOS; we do not control the phone OS. GrapheneOS Auditor and Verified Boot with owner key are things only a phone OS can do.
- **Isolation depth.** Qubes' hypervisor compartments are stronger than containers on one kernel.
- **Device reach.** /e/OS 287 devices, postmarketOS about 254 testing devices, Android and Apple billions [F/S]. We target "almost any machine" but have not published a list.
- **Ecosystem.** Android's apps, Apple's developer base, HarmonyOS's reported 460,000 apps [S].
- **Hardware you can buy.** Murena phones, Librem 5, Galaxy XR, Vision Pro, Qubes-certified laptops exist now; our box depends on the Dell/Beelink-class hardware.
- **Headsets.** Android XR and visionOS have real headsets and SDKs today; ours is "later" per project notes.

## Threat rating 0-5

| Competitor | Rating | One-line reason |
|---|---|---|
| Android / Android XR | 4 | Our phone, headset and push all depend on Google's rules; AOSP drops halved and sideload checks planned [S]. |
| GrapheneOS | 3 | The benchmark for "sovereign phone"; many privacy users will pair it with our app, so we must work on it, and it sets the trust bar. |
| Qubes OS | 3 | Security purists' desktop; competes on trust, not on features; certified hardware growing [F]. |
| Apple iOS / visionOS | 3 | Best-in-class security and headset; closed, but our app must pass App Store rules; not a sovereign choice. |
| Whonix | 1 | Narrow Tor use case; useful design pattern. |
| Tails | 1 | Live USB for travellers; no overlap with a home box. |
| /e/OS (Murena) | 2 | Consumer-friendly sovereignty story with a cloud and pre-installed phones; overlaps our family audience. |
| CalyxOS | 1 | Small, sustainability-risk; a user base that overlaps ours. |
| postmarketOS | 2 | Old-hardware longevity story we share; unproven daily use; renamed Nura 2026-09-27 [F]. |
| Librem 5 / PureOS | 1 | Kill-switch idea; hardware delays and price limit reach [F]. |
| Kali / Parrot | 1 | Different job; relevant for the AI-with-tools pattern, not for the box. |
| HarmonyOS | 1 | Strong in China only; sovereignty story does not apply outside China. |

## What to watch next year

1. **Google developer verification and AOSP cadence.** If sideloading checks reach our regions, the plan for our phone app's distribution (Play, F-Droid, own APK) needs a decision from Zeus. Check Google's own announcements; enforcement status UNVERIFIED today.
2. **GrapheneOS update delays** if Pixel kernel source gets harder to obtain [S]. Alternative hardware partners are the long-run answer.
3. **Nura (ex-postmarketOS).** Rename confirmed 2026-09-27 [F]; watch whether v26.12 ships on schedule.
4. **Qubes with AMD and ARM support, and new certified hardware** (Star Labs 2026-10-21 [F]).
5. **Android XR glasses launch** (Samsung, fall 2026; XREAL Aura shipping mid-November [S]) and an Apple headset pause [S]; affects when our XR work becomes worth starting.
6. **AI inside privacy OSes.** Watch whether GrapheneOS, Tails or Qubes ship a local assistant; our gateway-approval design is the differentiator.
7. **Librem 5 v2 crowdfunding result** [F].
8. **CalyxOS sustainability** (hiatus history) and Murena pricing.
9. **HarmonyOS international rollout** (17,000 apps outside China [S]).

## Unverified list (for the next builder)

Licences for Qubes, Tails, Whonix, Parrot, GrapheneOS, CalyxOS, /e/OS, postmarketOS, PureOS; GitHub/GitLab star counts for all; funding structure for Qubes, Tails, Whonix, Calyx, Kali, Parrot; Kali tool count and ARM/NetHunter specifics; Parrot base Debian version and AI features; Whonix minimum specs and official release dates; Android 17 release date and Android app count; Apple iOS version, App Store app count and the Vision Pro $3,699 price; HarmonyOS licence and AI split and the 103M/460,000 figures (huaweicentral returned HTTP 403 on re-check 2026-12-07); Nura v26.12; GrapheneOS licence and Auditor details (not re-read today); whether Librem 5 v2 shipped.

Fact-check 2026-12-07: 30 claims re-checked, 11 corrected.
