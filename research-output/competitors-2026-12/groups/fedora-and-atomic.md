<!-- SPDX-License-Identifier: Apache-2.0 -->
# Competitor group: Fedora and the image-based desktops

**Read on 2026-12-07.** Group covers 11 projects. Feeds: `research-output/competitors-2026-12/`. Locked decisions are not reopened here (D-007: Debian 13 is the base; see `docs/DECISIONS.md`).

## The answer first

- **Nobody in this group is a direct OneMind competitor.** None is a family "box" with an app gate, a human-approval gateway, an offline map, mesh/TAK and a Market. They are desktop or gaming or Chromebook operating systems.
- **They are our teachers on one thing: image-based updates.** Fedora's bootc (a way to ship the whole OS as a container image) is becoming the industry standard for "signed, read-only, roll back if broken". We use RAUC A/B instead (D-007 stack). Same goal, different tool. Worth watching, not copying code.
- **Biggest threats (rating below): SteamOS (3), Universal Blue/Bazzite+Bluefin (3), Fedora Atomic (3), ChromeOS/Flex (3).** They own "install it on any PC and it just updates safely", and they now ship real AI tooling or hardware.
- **Biggest AI lead over us today: Bluefin** ships local-model tooling (Docker Model Runner, GPU acceleration, many AI command-line tools via Homebrew). We have an AI assistant and approval gate; they have the "bring your own model" breadth.
- **Our real moat vs all of them (what is built today, per repo):** an A/B image with health-gated rollback, a gateway with owner-only AI approvals, and an app scan gate. **Not yet real:** a *signed* release (the key ceremony is still pending, F-27 in `docs/leap/ALPHA-CHECKLIST.md`), the offline map and the TAK bridge (founder notes: not built / needs work). Those are planned, not claimed. See "Where OneMind is already stronger".

Terms used once: **bootc** = boots a computer straight from a container image and updates by pulling a new image. **OSTree / rpm-ostree** = Fedora's older image-update tool (git-like versions of the whole OS). **Layering** = adding a normal package on top of the read-only image. **Flatpak** = sandboxed desktop apps. **Distrobox** = a normal Linux shell in a container on an immutable OS. **UKI** = one signed file that holds kernel + boot parts. **composefs/fs-verity** = the kernel proves every OS file is unchanged.

## Comparison table

| Project | Maker / money | Base and update model | Hardware (published) | AI shipped today | Offline / account | Licence | Price | Latest (date) | Threat 0-5 |
|---|---|---|---|---|---|---|---|---|---|
| Fedora Workstation | Fedora Project, sponsored by Red Hat (IBM) | Package-based (dnf), each release supported about 13 months | Mainstream x86-64 + ARM; exact minimums not found (UNVERIFIED) | None built in; AI-assist contribution policy only | Offline OK; no account | Mostly FOSS, various (UNVERIFIED per package) | Free | Fedora 45, GA 2026-11-03 (slipped from planned 2026-10-20; Fedora Magazine/Red Hat announcements); Fedora 44 was 2026-04-29 (article date) | 2 |
| Fedora Atomic (Silverblue, Kinoite) | Fedora Project | Image-based: rpm-ostree, moving to bootc, composefs; rollback | Same as Fedora | None | Offline OK; no account | FOSS | Free | F45 (2026-11-03): Silverblue GNOME 51, Kinoite Plasma 6.7 (6.8 right after); sealed test images were announced 2026-04 (F44) and are not mentioned in the F45 notes; bootc still "future work" | 3 |
| Universal Blue (Aurora, Bluefin, Bazzite, uCore) | Community project; funding not stated on site | bootc images from Fedora Atomic, signed with Sigstore, on ghcr.io | Wide incl. handhelds, NVIDIA/AMD/Intel | Bluefin/Aurora: Docker Model Runner, GPU accel, optional many CLIs | Offline OK after install; no account | Apache-2.0 (Bazzite, Bluefin repos) | Free | rolling; no single release date (UNVERIFIED) | 3 |
| bootc | CNCF Sandbox project (Red Hat origin) | The tech behind the above | n/a | n/a | n/a | Apache-2.0 / MIT | Free | no release read (UNVERIFIED) | 2 (as a tool) |
| openSUSE Aeon / Kalpa / MicroOS | openSUSE (SUSE-sponsored, UNVERIFIED detail) | Tumbleweed rolling, transactional updates, snapshot rollback | Not read (UNVERIFIED) | None found | Offline OK; no account | FOSS | Free | Aeon snapshot 20260302 (Notebookcheck) | 2 |
| Vanilla OS | Community / Vanilla OS team | Debian-based, ABRoot A/B, OCI image updates, Apx containers | Not read (UNVERIFIED); ARM64 new in v3 | None found | Offline OK; no account | ABRoot GPL-3.0 | Free | Vanilla OS 3 "Reunion", announced 2026-08-24 (AlternativeTo, covered 2026-08-26) | 2 |
| Endless OS | Endless OS Foundation (earlier Endless Network) | Debian 12 base, OSTree, read-only root | Raspberry Pi 4/5 branch added Jan 2026; PC minimums not confirmed (UNVERIFIED) | None found | Built for offline use; no account | FOSS (UNVERIFIED detail) | Free download | 6.0.11 exists (kernel 6.18; release page still a draft, date UNVERIFIED); 6.0.10 was 2026-01-28 | 2 |
| GNOME OS | GNOME Project | Image-based, systemd-sysupdate, A/B style | Test / dev images | None | Offline OK | FOSS | Free | "Preview" from GNOME 51 stable, announced 2026-10-16 | 1 |
| NixOS | NixOS Foundation (non-profit) + companies (Determinate Systems) | Declarative config; every change is a rollback-able generation | Broad; x86-64, ARM | None built in | Offline OK; no account | Nixpkgs MIT; Nix LGPL-2.1 | Free | 26.05 "Yarara", 2026-05-30 (nixos.org); security support ends 2026-12-31, i.e. in 24 days | 3 |
| SteamOS 3 | Valve (sells Steam games and hardware) | Arch-based, read-only root, A/B | Steam Deck, other handhelds; desktop PCs from 3.8; Steam Machine | None found | Offline OK for installed games; Steam account for store | Mixed; not read (UNVERIFIED) | Free OS; Steam Machine USD 1,049 / 1,349 | Per steamdeck.com/en/news (read 2026-12-07): 3.10.1 Preview 2026-11-16, 3.10.0 Preview 2026-11-13, 3.9.7 Beta 2026-11-24; 3.8.10 date and 3.9.5 date UNVERIFIED (page inconsistent on which is stable) | 3 |
| ChromeOS / Flex | Google (ads, services, Enterprise licences) | Chromium/Gentoo-style, A/B, verified boot (UNVERIFIED detail) | Flex: 16 GB disk confirmed; 4 GB RAM UNVERIFIED; certified models only | Gemini on Chromebook Plus (2024 source; 2026 state UNVERIFIED) | Google account expected; cloud-first | Chromium BSD-style; ChromeOS closed parts (UNVERIFIED) | Flex "provided free of charge"; managing devices needs a paid Enterprise/Education upgrade per device (price not listed) | Merging into "Aluminium" Android-based OS (reports) | 3 |

---

## Profiles

### 1. Fedora Workstation
- **What it is.** The mainstream Fedora desktop (GNOME). A fast-moving, "latest software" Linux that Red Hat uses to test what later reaches RHEL.
- **Who makes it / money.** Fedora Project community, Red Hat as lead sponsor. Free product; Red Hat earns from RHEL support. Source: https://fedoraproject.org/workstation/ (2026-12-07). Sponsor role is well known but not stated on that page (UNVERIFIED on page).
- **Base and build.** Its own distro, package-based (dnf, RPM). Release every ~6 months, each supported "approximately 13 months" (https://fedoraproject.org/workstation/). Secure Boot via shim: UNVERIFIED here.
- **Hardware.** Page gave no spec numbers (UNVERIFIED). Runs on x86-64 and ARM. Fedora does not sell hardware.
- **Apps.** dnf + Flatpak (Flathub). Large package repo; count UNVERIFIED.
- **AI.** Nothing shipped as a user feature. Policy: contributors may use AI with an `Assisted-by:` tag, Council AI-contribution policy (https://docs.fedoraproject.org/en-US/council/policy/ai-contribution-policy/); the page was blocked by bot protection on 2026-12-07, so the `Assisted-by:` detail and the "v1.0 of 2025-10-24" date are UNVERIFIED.
- **Offline / sovereignty.** Installs and runs offline; no account; telemetry not read (UNVERIFIED). Own signing keys held by Fedora.
- **Security.** SELinux on by default (well known, UNVERIFIED on cited page).
- **Customization / community.** Very large community, forum at discussion.fedoraproject.org; counts UNVERIFIED.
- **Licence.** Distribution of many licences; Fedora policy is FOSS-only by default (UNVERIFIED on page).
- **Price.** Free ("no ads, your data belongs to you").
- **Loves.** Fresh software, polished GNOME, upstream-clean (general reputation, UNVERIFIED).
- **Complains.** Short support life, frequent upgrades (13-month cycle is the fact; sentiment is UNVERIFIED with no thread read).
- **Latest.** **Fedora 45, released 2026-11-03** (https://fedoramagazine.org/announcing-fedora-linux-45/, https://www.redhat.com/en/blog/announcing-fedora-45; read 2026-12-07): GNOME 51, Plasma 6.8, GCC 16.2, glibc 2.44, RPM now enforces package signatures by default; no AI features mentioned. It slipped from the planned 2026-10-20 after a no-go call (secondary: The Register, Phoronix). Fedora 44 was announced about 2026-04-29 (https://www.helpnetsecurity.com/2026/04/29/fedora-linux-44-released/: GNOME 50, Plasma 6.6; GCC/glibc versions not on that page, UNVERIFIED). Fedora 44 stays supported until about a month after F46 (13-month rule).

### 2. Fedora Atomic Desktops (Silverblue GNOME, Kinoite KDE)
- **What it is.** The same Fedora with a read-only OS and whole-image updates. Apps come as Flatpaks; developer tools run in containers.
- **Who / money.** Fedora Project (Red Hat staff drive bootc work). Free.
- **Base and build.** rpm-ostree images, composefs by default since Fedora 41 (https://planet.kde.org/siosms-blog-2025-04-14-whats-new-for-fedora-atomic-desktops-in-fedora-42 and F44 post). Updates are a new image; rollback to the previous one. Fedora 44 adds **sealed test images**: systemd-boot + UKI + composefs with fs-verity under bootc, UEFI + Secure Boot only, "not signed with the official Fedora keys", test only, root has no password (https://discussion.fedoraproject.org/t/sealed-fedora-atomic-desktop-bootable-container-images/191834). Optional; the current kernel+initramfs path stays.
- **Hardware.** As Fedora. NVIDIA drivers need a local key enrolled with mokutil under Secure Boot (https://docs.fedoraproject.org/fa/atomic-desktops/troubleshooting/).
- **Apps.** Flatpak first; layering possible but "they don't recommend package layering", brew suggested for CLI tools (https://discussion.fedoraproject.org/t/fedora-atomic-or-universal-blue-for-nvidia-graphics-card/180828).
- **AI.** None shipped.
- **Offline / sovereignty.** Works offline; no account; owner cannot yet sign their own sealed image with their own key out of the box (UNVERIFIED; official keys not used in test images).
- **Security.** Read-only root, SELinux, moving toward a fully verified boot chain (https://www.privacyguides.org/news/2026/05/04/fedora-sealed-bootable-container-images-possibly-opening-the-door-to-a-fully-verified-boot-chain/).
- **Customization / community.** Smaller than Workstation; Universal Blue is its biggest downstream.
- **Licence / price.** FOSS / free.
- **Loves.** Reliable updates, rollback (general; UNVERIFIED with links).
- **Complains.** Layering pain, NVIDIA under Secure Boot (links above); some community members disliked the sealed approach (The Register, https://www.theregister.com/2026/04/29/fedora_44_countless_versions/).
- **Latest.** Fedora 45 Atomic (2026-11-03): Silverblue GNOME 51, Kinoite Plasma 6.7 with 6.8 "right after", Anaconda WebUI installer by default, filtered Fedora Flatpak runtimes plus Flathub (https://fedoramagazine.org/whats-new-for-fedora-atomic-desktops-in-fedora-linux-45/). That post mentions bootc only as future work (Atomic SIG, atomic#137) and does not mention composefs or sealed images; official bootc-based Atomic images are proposed for Fedora 46 (Konflux change, secondary report, UNVERIFIED).

### 3. Universal Blue: Bazzite, Bluefin, Aurora (and uCore)
- **What it is.** Community project that says "it's not a distribution, but a new way to consume existing distributions" and is not affiliated with Red Hat or Fedora; it builds ready-made bootc images on top of Fedora Atomic with drivers, codecs and a polished setup (https://universal-blue.org/). Bazzite = gaming and handhelds; Bluefin = GNOME for developers; Aurora = KDE.
- **Who / money.** Volunteer community; funding not stated on the site (UNVERIFIED). No sales.
- **Base and build.** Fedora Atomic base, built by GitHub automation into container images on ghcr.io, **signed with Sigstore** (https://universal-blue.org/). Bluefin LTS uses a CentOS Stream 10 base (https://alternativeto.net/news/2025/9/bluefin-lts-and-gdx-available-with-centos-stream-10-base-and-ai-tools-for-this-linux-distro). Secure Boot works through a project key (`secure_boot.der`, enroll with mokutil or `ujust enroll-secure-boot-key`; Steam Deck ships with Secure Boot off) (https://github.com/ublue-os/bazzite).
- **Hardware.** Bazzite: desktops, Steam Deck, ROG Ally, Legion Go, HTPCs; NVIDIA in a separate image, AMD/Intel open drivers, DisplayLink, Xbox controllers (https://github.com/ublue-os/bazzite). Old-machine minimums: UNVERIFIED.
- **Apps.** Flatpak/Flathub, Homebrew, Distrobox, `ujust` recipes; Steam and Lutris preinstalled on Bazzite.
- **AI (shipped vs optional).** Per https://docs.projectbluefin.io/ai/ (2026-12-07): **in the image** Docker Model Runner, Podman Desktop, NVIDIA/AMD GPU acceleration; **optional installs** llmman, Podman Desktop AI Lab extension, Alpaca (Flathub) and Homebrew packages (aichat, block-goose-cli, claude-code, codex, copilot-cli, crush, gemini-cli, kimi-cli, llm, lm-studio, mistral-vibe, opencode, qwen-code, whisper-cpp). The page contradicts itself on whether llmman ships in the image. Stance: "bring your own LLM", pushing toward all-local. Hosted tools need vendor accounts. Docker confirms Model Runner is in Aurora and Bluefin (https://www.docker.com/blog/docker-model-runner-universal-blue/). Model licences not stated by the page.
- **Offline / sovereignty.** Runs offline once installed; no account. Keys: project holds the signing and Secure Boot keys, not the owner.
- **Security.** Signed images, rollback, SELinux inherited; custom-key enrollment needed for Secure Boot (a trust step users must accept).
- **Customization / community.** Bazzite repo: 9.5k stars, 1.2k forks, Apache-2.0 (https://github.com/ublue-os/bazzite); Bluefin repo: 2.7k stars, Apache-2.0 (https://github.com/ublue-os/bluefin). Users build their own image from a template: "everyone can make a Universal Blue".
- **Licence.** Apache-2.0 for the repos; contents are many licences.
- **Price.** Free.
- **Loves.** Works out of the box for gaming and dev; easy rollback (project claims; community praise UNVERIFIED with links).
- **Complains.** NVIDIA and Secure Boot trouble: https://universal-blue.discourse.group/t/secure-boot-notice/405, https://universal-blue.discourse.group/t/nvidia-dgpu-not-being-recognized-by-bazzite/12278, regression report https://github.com/ublue-os/bazzite-dx/issues/150.
- **Latest.** Rolling builds; the homepage gives no release number; Bluefin changelogs at docs.projectbluefin.io/changelogs; version/date UNVERIFIED.

### 4. bootc (the engine)
- **What it is.** "Transactional, in-place operating system updates using OCI/Docker container images"; the image carries its own kernel (https://github.com/bootc-dev/bootc).
- **Who / money.** CNCF Sandbox project with Red Hat roots; no revenue of its own.
- **Base.** Not an OS; used by Fedora, CentOS, Universal Blue, and (per our earlier file) Kairos-style projects.
- **Stars / licence.** 2.4k stars, 255 forks; Apache-2.0 and MIT.
- **Relevance.** A competitor to our RAUC A/B choice as a *method*. Strengths: a huge container-tool ecosystem, one pipeline for build + sign + deliver. Weakness for us: depends on a container-registry flow and, for A/B, on its own partition layout; field-device health-gated rollback is not its core story (UNVERIFIED claim, check before using in a decision).
- **Latest.** No release read (UNVERIFIED).

### 5. openSUSE Aeon / Kalpa (MicroOS desktops)
- **What it is.** Immutable GNOME (Aeon) and Plasma (Kalpa) built on openSUSE MicroOS/Tumbleweed (https://en.opensuse.org/Portal:Aeon; https://www.phoronix.com/news/openSUSE-Aeon-Kalpa).
- **Who / money.** openSUSE community; SUSE sponsorship (UNVERIFIED on cited pages).
- **Base.** Tumbleweed rolling; transactional updates; Aeon follows the Tumbleweed cycle; Kalpa still described as experimental (https://en.opensuse.org/openSUSE:Roadmap). Snapshot rollback via Btrfs is the known design (UNVERIFIED on read pages). Aeon builds are dated snapshots, e.g. 20260302 (https://www.notebookcheck.com/Deutsche-openSUSE-Distribution-Aeon-20260302-erhaelt-kleinere-Updates.1242285.0.html).
- **Hardware.** Not read (UNVERIFIED).
- **Apps.** Flatpak and Distrobox (UNVERIFIED on read pages).
- **AI.** None found.
- **Offline / sovereignty.** No account; offline fine (UNVERIFIED detail). Secure Boot/TPM disk encryption: UNVERIFIED.
- **Customization / community.** Smaller than Fedora; star counts not read.
- **Licence / price.** FOSS / free.
- **Loves / complains.** UNVERIFIED (no threads read). The Leap 16 installer review criticises hard custom partitioning (https://lwn.net/Articles/1019688), different product.
- **Latest.** Aeon snapshot 2026-03-02.

### 6. Vanilla OS
- **What it is.** Debian-based immutable desktop with a friendly "everything in a container" style.
- **Who / money.** Small community team; funding UNVERIFIED.
- **Base.** Orchid (v2, July 2024) moved from Ubuntu to a Debian Sid base; **ABRoot** swaps two root filesystems and updates from OCI images; **Apx** installs packages from APT, DNF, Pacman, Zypper, APK inside containers (https://alternativeto.net/news/2024/7/vanilla-os-2-orchid-released-with-smart-updates-seamless-gpu-switching-apx-v2-and-more). **Vanilla OS 3 "Reunion"** (coverage 2026-08-24): ARM64, reproducible builds, GNOME 50, "Continuity" backup tool; kernel 7.1.3 reported (https://alternativeto.net/news/2026/8/vanilla-os-3-reunion-brings-arm64-support-reproducible-builds-gnome-50-tokyo--and-more/; https://news.tuxmachines.org/n/2026/08/24/Vanilla_OS_3_Reunion_Released_with_Reproducible_Builds_ARM64_Su.shtml). Whether v3 is on Debian Trixie: UNVERIFIED.
- **Hardware.** Min specs UNVERIFIED.
- **AI.** None found.
- **Offline / sovereignty.** No account (UNVERIFIED detail).
- **Community.** ABRoot repo 399 stars, GPL-3.0 (https://github.com/vanilla-os/ABRoot).
- **Licence / price.** GPL-3.0 core tools / free.
- **Complains.** The Register called v2 "more like a prototype or alpha-test" (https://www.theregister.com/2024/07/31/vanilla_os_friendly_radical/). Not a 2026 verdict.
- **Latest.** Vanilla OS 3, late August 2026.
- **Why it matters.** It is **Debian + A/B + OCI** like us. Closest in base to OneMind in this group.

### 7. Endless OS
- **What it is.** Offline-friendly Debian-based desktop made for places with poor internet, with content and apps preloaded (https://support.endlessos.org/en/endless-os/release-notes/6-0-10).
- **Who / money.** Endless OS Foundation (non-profit). The old endlessos.org now redirects to access.endlessstudios.com (302, seen 2026-12-07), so the organisation has changed shape; model UNVERIFIED.
- **Base.** Endless OS 6: Debian 12.5, kernel 6.5, GNOME 43.9 (https://www.linux-magazine.com/Online/News/Endless-OS-6-Now-Available); OSTree read-only updates (UNVERIFIED on read page).
- **Hardware.** 6.0.10 (2026-01-28) added a Raspberry Pi 4B/400 and 5/500/500+ branch. PC minimums UNVERIFIED.
- **AI.** None found.
- **Offline / sovereignty.** Its whole point is offline use; no account (UNVERIFIED detail).
- **Latest.** 6.0.9 on 2026-01-20, 6.0.10 on 2026-01-28, 6.0.11 (kernel 6.18, page still a draft, date UNVERIFIED). Slow cadence; base is Debian 12, one release behind Debian 13.
- **Licence / price / loves / complains.** FOSS / free / UNVERIFIED / UNVERIFIED.
- **Why it matters.** The only one here that shares our "offline for people with weak internet" mission.

### 8. GNOME OS
- **What it is.** GNOME's own image-based OS for testing GNOME, now with a "Preview" edition built from stable GNOME 51, announced 2026-10-16 (https://www.phoronix.com/news/GNOME-OS-Preview).
- **Who / money.** GNOME Foundation and contributors (Codethink wrote much of the sysupdate work).
- **Base.** Atomic image updated by **systemd-sysupdate**, with rollback and factory reset (https://codethink.co.uk/articles/2024/GNOME-OS-systemd-sysupdate). The old OSTree variant is to be retired; no date (https://www.linux-magazine.com/Online/News/Gnome-OS-Adopting-systemd-sysupdate).
- **Hardware / AI / apps.** Not for daily use; Flatpak; no AI found; hardware specifics UNVERIFIED.
- **Licence / price.** FOSS / free. **Community.** GNOME-scale.
- **Why it matters.** It validates the "systemd A/B partitions, not containers" path that is close to our RAUC design.

### 9. NixOS
- **What it is.** A Linux where the whole system is described in one config file; every change is a snapshot you can roll back.
- **Who / money.** NixOS Foundation (non-profit; users and sponsors). Aug 2026 draft proposal to pay contributors for milestones (https://discourse.nixos.org/t/nixos-foundation-draft-proposal-for-grant-program-and-purpose-bound-funding/79732). Determinate Systems sells a Nix distribution; some users fear "open core" (https://discourse.nixos.org/t/announcing-determinate-nix/54709).
- **Base / build.** Own distro, declarative. Rollback via generations. Secure Boot only via community tooling (UNVERIFIED).
- **Hardware.** Broad; x86-64 and ARM; no minimums read.
- **Apps.** Nixpkgs, 27.1k stars, MIT (https://github.com/NixOS/nixpkgs); Nix itself 18.1k stars, LGPL-2.1 (https://github.com/NixOS/nix). Package count UNVERIFIED.
- **AI.** None built in.
- **Offline / sovereignty.** Strong: reproducible, no account. Binary cache needs internet unless mirrored.
- **Security.** Reproducible builds; sandboxed builds.
- **Community.** 26.05 had 2,842 contributors and 59,703 commits (https://nixos.org/blog/announcements/2026/nixos-2605/).
- **Loves.** Reproducibility, rollback, config-as-code (a pattern Zeus already likes: #1324).
- **Complains.** Steep learning curve; governance and funding tension (links above).
- **Latest.** NixOS 26.05 "Yarara", ~2026-05-30; released 2026-05-30, supported until 2026-12-31 (https://nixos.org/blog/announcements/2026/nixos-2605/, confirmed 2026-12-07). Systemd initrd default and Linux 6.18 were not on the fetched page (UNVERIFIED). Support ends in 24 days, so 26.11 should be the current release; not checked.

### 10. SteamOS 3
- **What it is.** Valve's console-like Linux for the Steam Deck, now officially for other handhelds, desktop PCs and the Steam Machine.
- **Who / money.** Valve; earns from Steam sales and hardware. Steam Machine launched 2026-06-30 at USD 1,049 (512 GB) and 1,349 (2 TB) via a reservation queue (https://www.ghacks.net/2026/06/23/valve-confirms-steam-machine-launches-june-30-at-1049-to-1349-with-random-reservation-queue/, prices re-confirmed by PC Gamer/GamingOnLinux search results); launch date reported as 06-29 or 06-30.
- **Base / build.** Arch-based, read-only root, A/B images (well-known; UNVERIFIED on a cited page).
- **Hardware.** 3.8 improved other handhelds, newer platforms, discrete GPUs and Steam Machine (https://www.pcgamer.com/au/hardware/big-update-to-steamos-improves-support-for-non-valve-handhelds-newer-platforms-discrete-gpus-and-steam-machine/). Valve sells the hardware.
- **Apps.** Steam library plus Flatpak in desktop mode (UNVERIFIED on page).
- **AI.** None found.
- **Offline / sovereignty.** Steam account for the store; closed Steam client; Valve controls updates.
- **Latest.** per https://www.steamdeck.com/en/news (read 2026-12-07): 3.10.1 Preview 2026-11-16, 3.10.0 Preview 2026-11-13, 3.9.7 Beta 2026-11-24. The old "3.8.10 stable 2026-06-17" and "3.9.5" dates could not be re-confirmed (ghacks article dated 2026-06-25 was blocked, 403) and are UNVERIFIED.
- **Licence / complaints.** Not read (UNVERIFIED). Many users want a general-purpose install, which Bazzite fills.
- **Why it matters.** Proof that a read-only A/B Linux with one great job sells hardware.

### 11. ChromeOS and ChromeOS Flex
- **What it is.** Google's browser-first OS; Flex installs it on old PCs and Macs.
- **Who / money.** Google; Chromebooks, services, Enterprise/Education licences.
- **Base / build.** Chromium OS, A/B updates, verified boot (well known; UNVERIFIED on read page).
- **Hardware.** Flex minimum: 16 GB storage confirmed (https://support.google.com/chromeosflex/answer/11543105, 2026-12-07); the page states no RAM or CPU minimum, so the "4 GB RAM" figure is UNVERIFIED. Only whole certified models are officially supported; no dual boot.
- **AI.** Gemini on Chromebook Plus (2024-era source https://www.itpro.com/uk/hardware/googles-chromebook-plus-devices-are-getting-an-ai-boost-with-gemini-and-weve-had-an-early-preview); 2026 state UNVERIFIED. Cloud AI, not local.
- **Offline / sovereignty.** Google account and Admin console expected; Flex enrolment needs a paid Enterprise or Education upgrade per device per the support page. Owner does not hold keys. Weakest sovereignty in group.
- **Future.** Reports of an Android-based merger "Aluminium OS": conflicting timing, 2026 trusted testers and wider rollout 2028 (https://m.gsmarena.com/more_details_on_chromeoss_planned_phase_out_emerge_-news-71408.php); not all current devices will migrate (Android Authority). All UNVERIFIED as plans.
- **Licence / price.** Chromium open; ChromeOS has closed parts (UNVERIFIED). Flex is "provided free of charge" (https://chromeos.google/products/chromeos-flex/, 2026-12-07); official support only on certified models.
- **Loves / complains.** Simple, safe, cheap; complaint is lock-in and end-of-update dates (Flex page confirms "Automatic Updates until" limit).

---

## Patterns worth taking

1. **Sealed, measured boot chain (UKI + composefs/fs-verity).** Fedora 44 test images prove every file at runtime. Study for our "signed read-only image" story; our RAUC + dm-verity path is the parallel. Source: Fedora discussion above. (Decide inside D-007; flag only.)
2. **"One image per job" with a user template.** Universal Blue lets anyone fork an image in minutes. A OneMind "build your own box image" kit would match our "kits" idea. Source: https://universal-blue.org/.
3. **Sigstore signing of images.** Open, keyless-friendly signatures. Compare with our owner-held keys (more sovereign); borrow the verification UX.
4. **`ujust` recipe command.** One friendly command for common tasks (install Ollama, enroll key). Our `onemind` CLI can do the same with plain names. Source: Bluefin docs.
5. **Bring-your-own-model AI with local default.** Bluefin's stance fits our sovereignty and AI Model Manager vision (#371/#240). Source: https://docs.projectbluefin.io/ai/.
6. **Docker Model Runner / GPU acceleration in the image.** Local AI works on first boot with NVIDIA and AMD. Source: Docker blog above.
7. **Reproducible builds as a headline (Vanilla OS 3, NixOS).** Strong trust story; check feasibility for Debian image build.
8. **Config-as-code and generations (NixOS).** Matches our config stack (#1324/#1328/#1330). Source: NixOS 26.05 post.
9. **Transactional updates with a visible Preview/Stable split (GNOME OS Preview).** A "Preview" channel for the owner's second device. Source: Phoronix.
10. **Desktop mode + console mode on one OS (SteamOS).** One-device, two experiences; relevant to our kiosk vs full screen.
11. **AI contribution policy (`Assisted-by:` trailer).** Clear, short, already adopted by Fedora. Our agents already sign off; adding a trailer is cheap. Source: Fedora policy.
12. **Backup tied to A/B (Vanilla Continuity).** Snapshot + image rollback together; we have restic pre-snapshots in the updater (repo: OS-UPDATER done).

## Where OneMind is already stronger (checked in repo)

Checked against `docs/leap/STATUS.md` (updated 2026-11-21, so about 2 weeks old, "not a full row truth audit") and the code folders `os/rauc`, `os/update`, `core/onemind_core`, `apps/`. Only items **merged** are claimed as done. Fact-check 2026-12-07 downgraded the first row.

| Claim | Evidence in repo |
|---|---|
| A/B image with health-gated rollback (**downgraded: not yet "signed"**; the TUF/RAUC signing ceremony F-27 is blocked on the founder and nothing can be published as signed until it runs, `docs/leap/ALPHA-CHECKLIST.md`) | Merged: PR #10 (OS image build, RAUC, health gate, QEMU battery), PR #15 (updater: TUF-verified, restic pre-snapshot) |
| OS security pipeline (nightly Debian check, SBOM, CVE+VEX) | Merged: PR #14 |
| Gateway where AI approval is owner-only and audited | Merged: PR #9 (owner-only approvals, ledger, audit chain) |
| Dashboard, node agent and `onemind` CLI | Merged: PRs #8, #7 |
| App manifest + validator + scan record | Merged: PR #11, contract PR #12 |

None of the group has a human-approval gateway for AI, an app scan gate, an offline map, or mesh/radio/TAK. Items such as the offline map, TAK bridge, Sync and Market kits are **not yet landed** per the founder status notes, so we do not claim them as strengths today; they are our *planned* gap over this group.

## Where they are ahead of us (honest)

- **Real installs on real hardware at scale.** Bazzite, Bluefin and SteamOS have many users and hardware certification; we have not yet shipped the first signed release (ceremony Step 5 pending).
- **Local AI tooling today.** Bluefin/Aurora ship model runners, GPU acceleration and 15+ AI CLIs; ours is smaller.
- **Boot-chain verification research.** Fedora's sealed UKI + composefs is ahead of what is merged for us.
- **Hardware breadth and drivers.** Fedora/Universal Blue handle NVIDIA, handheld and DisplayLink quirks; we run "almost any machine" only as a goal.
- **Community and contributors.** NixOS (2,842 release contributors), Bazzite (9.5k stars) dwarf us.
- **Ecosystem polish.** Flathub, Distrobox, Homebrew integrated; our Market is still building.
- **Money and distribution.** Valve and Google have hardware channels.

## Threat ratings (0-5)

| Project | Rating | Why |
|---|---|---|
| SteamOS 3 | 3 | Sells hardware and now targets any PC, but is gaming-only and Steam-account tied. |
| Universal Blue (Bazzite, Bluefin, Aurora) | 3 | Best "install on anything, safe updates, local AI" experience, free; no gateway, map, mesh or family use. |
| Fedora Atomic | 3 | The upstream of the best image tech and backed by Red Hat; no product layer. |
| ChromeOS / Flex | 3 | Reaches old PCs and schools at scale; cloud-locked, so weak on sovereignty. |
| NixOS | 3 | Reproducible, config-as-code, big community; steep learning curve, not a family OS. |
| Fedora Workstation | 2 | Large and polished but mutable and no OneMind features. |
| bootc | 2 | An engine, not a rival product; could become the default way to ship images. |
| openSUSE Aeon / Kalpa | 2 | Solid immutable desktop, small and no extras. |
| Vanilla OS | 2 | Closest base (Debian + A/B) but small team and "alpha" reputation in v2. |
| Endless OS | 2 | Same offline mission, slow releases on Debian 12, no AI or services. |
| GNOME OS | 1 | A development image, not for end users yet. |

## What to watch in 2027

- **Fedora sealed images** (test only as of F45; bootc-based official images proposed for F46) moving from test to official, and signing with official keys (does the owner ever get their own key?).
- **bootc maturity**: stable A/B behaviour and health-gated rollback; any CNCF graduation.
- **Bluefin AI**: whether a local assistant becomes a default, and which models and licences ship.
- **Steam Machine adoption** and SteamOS on third-party PCs: a mass-market read-only Linux.
- **ChromeOS to "Aluminium" Android merger**: Flex's future and old-PC support (all plans UNVERIFIED).
- **Vanilla OS 3 stability and Debian Trixie base**; **Endless OS** moving to Debian 13.
- **NixOS governance and Determinate** open-core debate; Nix as base for appliance OSes.
- **GNOME OS Preview** becoming usable for non-developers.

## Unverified items to chase

Fedora minimum specs; Endless OS funding and PC minimums; Aeon hardware, apps and Secure Boot; Vanilla OS 3 base release; SteamOS and ChromeOS licences; ChromeOS Flex 2026 Gemini status and 4 GB RAM figure (not on the official pages); bootc latest release; Universal Blue funding; per-forum user complaints for Fedora, Aeon, Endless, SteamOS, ChromeOS (no threads read).

Fact-check 2026-12-07: 29 claims re-checked, 17 corrected.
