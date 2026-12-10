<!-- SPDX-License-Identifier: Apache-2.0 -->
# Video sources beyond DebConf: conferences and project channels

Checked on 2026-12-10. For OneMind OS (Debian 13 base, decision D-007) and the Debian-deep research direction.

**What this is:** a list of the best places to watch recorded technical talks about building and maintaining an operating system like ours, apart from the DebConf channel. Each source has its real address, what is in it, which parts matter to us, example talks, and a rating.

**How it was checked:** all 348 addresses below were tested on 2026-12-10 and answered (three Everything Open videos refuse the embed check but are listed in their playlist). Talk titles, links and counts were read straight from the YouTube playlist listings, the media.ccc.de catalogue and the FOSDEM schedule files on that day. Counts are "videos in the playlist", so they include a few openings, trailers and live-stream replays. Anything I could not confirm is marked **UNVERIFIED**.

**Ratings:** **A** = mine deeply (watch or transcribe most of it). **B** = pick selected tracks. **C** = occasional (a few talks a year).

## Words used in this file

| Word | Meaning in a few words |
|---|---|
| Image-based OS | The system ships as one ready-made disk image, not as packages installed one by one. Ours is this kind. |
| A/B update | Two copies of the system; the update goes to the spare copy and the box switches over, so a bad update can be undone. RAUC does this for us. |
| Secure Boot | The machine only starts software that carries a trusted signature. |
| TPM | A small security chip that keeps keys and records what was started. |
| Measured boot / attestation | The TPM records each boot step; attestation is proving that record to someone else. |
| UKI | "Unified kernel image": the kernel and its early start-up files packed into one signed file. |
| Firmware / bootloader | The first software a board runs; the bootloader then starts Linux (U-Boot, barebox, GRUB, systemd-boot). |
| SBOM | A parts list of all software in a product. |
| CVE / VEX | CVE = public ID of a known security hole. VEX = a note saying whether a product is really affected. |
| Supply chain | Everything between source code and the file the user installs. |
| Reproducible build | Anyone can rebuild the same source and get the exact same file, which proves nothing was slipped in. |
| Hardening | Settings that make a break-in harder. |
| CRA | The EU Cyber Resilience Act, a law with security duties for products. |
| Devroom | At FOSDEM, a room run by one community for a day on one topic. |
| Microconference | At Linux Plumbers, a half-day working session on one topic. |
| Yocto | The other common way to build device Linux images (from source instead of from Debian packages). Useful for ideas. |
| bootc / composefs / sysext | Red Hat's "the OS is a container image" tools; a sealed read-only file layout; small add-on images laid over a read-only system. |
| Auto-captions | Text that YouTube makes from the speech by machine. It makes transcripts cheap. |

## Summary of all sources

| # | Source | Main address | Rating | Captions or transcripts |
|---|---|---|---|---|
| 1 | All Systems Go! | https://media.ccc.de/c/asg2026 and https://www.youtube.com/@AllSystemsGo | A | YouTube: likely. media.ccc.de: video and audio files only |
| 2 | FOSDEM | https://video.fosdem.org/ | A | Yes: a subtitle file (.vtt) per talk for 2025 and 2026 |
| 3 | Embedded Linux Conference / Open Source Summit | https://www.youtube.com/@LinuxfoundationOrg | A | Likely |
| 4 | Linux Security Summit | same channel (own playlists) | A | Likely |
| 5 | RAUC and Pengutronix talks | https://rauc.io/pages/media.html | A | Mostly YouTube: likely |
| 6 | Linux Plumbers Conference | https://www.youtube.com/@LinuxPlumbersConference | B | Likely |
| 7 | Yocto Project Summit | https://www.youtube.com/@TheYoctoProject | B | Likely |
| 8 | Embedded Recipes and Kernel Recipes | https://www.youtube.com/@Baylibre and https://www.youtube.com/@KernelRecipes | B | Likely |
| 9 | Open Source Firmware Conference | https://www.youtube.com/@osfc_io | B | Likely |
| 10 | OpenSSF events (supply chain) | https://www.youtube.com/@OpenSSF | B | Likely |
| 11 | Fedora Flock and DevConf | https://www.youtube.com/@fedora and https://www.youtube.com/@DevConfs | B | Likely |
| 12 | openSUSE Conference | https://media.ccc.de/c/osc26 and https://www.youtube.com/@openSUSE | B | YouTube: likely |
| 13 | Reproducible Builds talk index | https://reproducible-builds.org/resources/ | B | Mixed (links to many archives) |
| 14 | PackagingCon | https://www.youtube.com/@packagingcon_org | B | Likely |
| 15 | Linaro Connect (arm64) | https://www.youtube.com/@LinaroOrg | B | Likely |
| 16 | KubeCon and Kubernetes on Edge Day | https://www.youtube.com/@cncf | C (Edge Day: B) | Likely |
| 17 | Ubuntu Summit | https://www.youtube.com/@UbuntuOS | C | Likely |
| 18 | GUADEC (GNOME) | https://www.youtube.com/@GNOMEDesktop | C | Likely |
| 19 | KDE Akademy | https://media.ccc.de/c/kde2026 and https://www.youtube.com/@KdeOrg | C | YouTube: likely |
| 20 | Everything Open / linux.conf.au | https://www.youtube.com/@EverythingOpen | C | Likely |
| 21 | Chemnitzer Linux-Tage | https://media.ccc.de/c/clt26 | C | Files only; almost all German |
| 22 | WireGuard and Tailscale talks | https://www.wireguard.com/presentations/ | C | Mostly YouTube: likely |
| 23 | UAPI Group / Image-Based Linux Summit | https://uapi-group.org/conferences/ | Text only | Written minutes, no video |
| 24 | systemd.conf (2015, 2016) | none found | UNVERIFIED | - |
| 25 | Other small sources (SCaLE, NixCon, XDC, NATS, Linux App Summit, Bootlin channel) | see section 25 | C | Likely |

---

## 1. All Systems Go! (rating A)

The conference of the people who write systemd and who design image-based Linux. It is the closest match to what OneMind OS is.

| Fact | Value |
|---|---|
| Who runs it | The systemd and image-based Linux community, in Berlin. Site: https://all-systems-go.io/ |
| Addresses | https://www.youtube.com/@AllSystemsGo and https://media.ccc.de/c/asg2026 (same talks in both places) |
| How much | media.ccc.de holds 330 talks: 2017 (47), 2018 (52), 2019 (45), 2023 (47), 2024 (51), 2025 (43), 2026 (45). No 2020-2022 editions in either archive. The YouTube channel lists 341 videos. |
| Captions | YouTube copy: auto-captions likely. media.ccc.de copy: video plus audio-only files (mp3, opus), which are handy for our own speech-to-text. |

| Where to look | Address |
|---|---|
| 2026 playlist | https://www.youtube.com/playlist?list=PLY5ESsVXvwlg |
| 2025 playlist | https://www.youtube.com/playlist?list=PLWYdJViL9EiqX25Rmu49FTDDnzT30wvqL |
| 2024 playlist | https://www.youtube.com/playlist?list=PLWYdJViL9EipIImmvuoGFAeS-lKeHH2DD |
| 2023 playlist | https://www.youtube.com/playlist?list=PLWYdJViL9EioDNHn7xIqQJLyCayNPKeYf |
| 2026, 2025, 2024, 2023 on media.ccc.de | https://media.ccc.de/c/asg2026 , https://media.ccc.de/c/asg2025 , https://media.ccc.de/c/asg2024 , https://media.ccc.de/c/asg2023 |

| Example talk | Year | Address |
|---|---|---|
| Efficient RAUC Updates using composefs | 2024 | https://media.ccc.de/v/all-systems-go-2024-311-efficient-rauc-updates-using-composefs |
| Exploring RAUC: A Flexible Building Block for Image-Based Updates | 2023 | https://media.ccc.de/v/all-systems-go-2023-213-exploring-rauc-a-flexible-building-block-for-image-based-updates |
| Debian, empty /var/, empty /etc/ and factory reset | 2024 | https://media.ccc.de/v/all-systems-go-2024-284-debian-empty-var-empty-etc-and-factory-reset |
| Immutable, Fully-Confined Debian Server Images, Even on a Raspberry Pi 3 | 2026 | https://media.ccc.de/v/all-systems-go-2026-422-immutable-fully-confined-debian-server-images-even-on-a-raspberry-pi-3 |
| Make Debian Immutable with mkosi and Nix | 2026 | https://media.ccc.de/v/all-systems-go-2026-415-make-debian-immutable-with-mkosi-and-nix |
| The state of systemd sandboxing in Debian | 2026 | https://media.ccc.de/v/all-systems-go-2026-400-the-state-of-systemd-sandboxing-in-debian |
| From initramfs-tools to mkosi-initrd | 2025 | https://media.ccc.de/v/all-systems-go-2025-365-from-initramfs-tools-to-mkosi-initrd |
| Boring infrastructure: Building a secure signing environment | 2024 | https://media.ccc.de/v/all-systems-go-2024-263-boring-infrastructure-building-a-secure-signing-environment |
| Verification of OS artifacts without stateful keyrings | 2025 | https://media.ccc.de/v/all-systems-go-2025-374-verification-of-os-artifacts-without-stateful-keyrings |
| systemd & TPM in 2024 | 2024 | https://media.ccc.de/v/all-systems-go-2024-275-systemd-tpm-in-2024 |

## 2. FOSDEM (rating A, for eight devrooms)

The largest free-software meeting in Europe, every winter in Brussels. Huge, so only some rooms matter to us.

| Fact | Value |
|---|---|
| Who runs it | Volunteers, hosted at the ULB university in Brussels. Site: https://fosdem.org/ |
| Addresses | Video files: https://video.fosdem.org/ . Talk pages with the video embedded: https://fosdem.org/2026/schedule/ (2026) and https://archive.fosdem.org/2025/schedule/ (older years follow the same pattern) |
| How much | 2026: 1,079 schedule entries, 989 with video. 2025: 1,105 entries, about 955 with video. 2024: 874 entries, 842 with video. |
| Captions | Yes. Each 2025 and 2026 talk has a .vtt subtitle file next to the video (989 of them in 2026). This is the cheapest transcript source in this whole list. |
| Note | The YouTube channel https://www.youtube.com/@FOSDEMtalks only has year playlists up to 2023; use the FOSDEM site for newer years. |

| Devroom to mine | Address |
|---|---|
| Distributions (2026, 16 talks) | https://fosdem.org/2026/schedule/track/distributions/ |
| Embedded, Mobile and Automotive (2026, 19) | https://fosdem.org/2026/schedule/track/embedded-mobile-and-automotive/ |
| SBOMs and supply chains (2026, 19) | https://fosdem.org/2026/schedule/track/sboms-and-supply-chains/ |
| Kernel (2026, 21) | https://fosdem.org/2026/schedule/track/kernel/ |
| Security (2026, 17) | https://fosdem.org/2026/schedule/track/security/ |
| Package Management (2026, 9) and CRA in practice (2026, 12) | https://fosdem.org/2026/schedule/track/package-management/ , https://fosdem.org/2026/schedule/track/cra-in-practice/ |
| Image-Based Linux and Boot Integrity (2025, 8) | https://archive.fosdem.org/2025/schedule/track/image-based-linux/ |
| Open Source Firmware, BMC and Bootloader (2025, 12) and Attestation (2025, 9) | https://archive.fosdem.org/2025/schedule/track/bmc/ , https://archive.fosdem.org/2025/schedule/track/attestation/ |

The 2026 schedule had no Image-Based Linux room and no firmware room. The UAPI Group site lists a FOSDEM devroom entry dated 2027-01-30, so the image-based room looks set to return (not yet held).

| Example talk | Year, room | Address |
|---|---|---|
| Generating immutable, A/B updatable, securely booting Debian images | 2025, Image-Based Linux | https://fosdem.org/2025/schedule/event/fosdem-2025-4695-generating-immutable-a-b-updatable-securely-booting-debian-images/ |
| systemd & TPM in 2025 | 2025, Image-Based Linux | https://fosdem.org/2025/schedule/event/fosdem-2025-5073-systemd-tpm-in-2025/ |
| "Signed, Sealed, and Delivered", with UKIs and composefs | 2025, Image-Based Linux | https://fosdem.org/2025/schedule/event/fosdem-2025-5191--signed-sealed-and-delivered-with-ukis-and-composefs/ |
| Lessons learned from deploying boot security features on embedded systems | 2025, Image-Based Linux | https://fosdem.org/2025/schedule/event/fosdem-2025-5244-lessons-learned-from-deploying-boot-security-features-on-embedded-systems/ |
| Fixing CVEs on Debian: almost everything you should know about it | 2025, Distributions | https://fosdem.org/2025/schedule/event/fosdem-2025-6354-fixing-cves-on-debian-almost-everything-you-should-know-about-it/ |
| Enabling Architectural Features in Debian: PAC and BTI on arm64 | 2025, Distributions | https://fosdem.org/2025/schedule/event/fosdem-2025-5517-enabling-architectural-features-in-debian-pac-and-bti-on-arm64/ |
| Build Once, Trust Always: Single-Image Secure Boot with barebox | 2026, Embedded | https://fosdem.org/2026/schedule/event/SZRFKD-barebox-single-image-secure-boot/ |
| A Modern Look at Secure Boot | 2026, Kernel | https://fosdem.org/2026/schedule/event/XVLRTK-a_modern_look_at_secure_boot/ |
| sbom-cve-check: Lightweight open-source CVE analysis tool for your embedded systems | 2026, Embedded | https://fosdem.org/2026/schedule/event/P3AZ7U-sbom-cve-check-analysis-tool-for-embedded-systems/ |
| Please sign your artefacts. WITH WHAT? | 2026, Security | https://fosdem.org/2026/schedule/event/RFFD3M-sign-your-artefacts/ |

## 3. Embedded Linux Conference / Open Source Summit (rating A for the embedded talks)

The Linux Foundation's big general events. The Embedded Linux Conference part is where device makers explain updates, Secure Boot and long-term upkeep. The rest of each event is mixed; pick by title.

| Fact | Value |
|---|---|
| Who runs it | The Linux Foundation |
| Address | https://www.youtube.com/@LinuxfoundationOrg (330 playlists; one or more per event since 2017) |
| How much | Europe 2026: 304 videos. North America 2026: 212. Europe 2025: 287. North America 2025: 248. A keyword search of the titles finds a few dozen relevant talks per event; the rest is general open-source business. |
| Captions | Auto-captions likely |
| Also useful | Slide index for older years: https://elinux.org/ELC_Presentations |

| Where to look | Address |
|---|---|
| Open Source Summit + Embedded Linux Conference Europe 2026 | https://www.youtube.com/playlist?list=PLeGlGrJwr9P8 |
| Open Source Summit + Embedded Linux Conference North America 2026 | https://www.youtube.com/playlist?list=PLbzoR-pLrL6p2URzlq8xlNtBhPspd2xpi |
| Open Source Summit Europe 2025 | https://www.youtube.com/playlist?list=PLbzoR-pLrL6qKwLt8A787ggMLHNivOHve |
| Open Source Summit North America 2025 | https://www.youtube.com/playlist?list=PLbzoR-pLrL6oVKdG6lLVXeCYVbt_NnS4c |
| Embedded Linux Conference at OSS Europe 2024 (30 videos) | https://www.youtube.com/playlist?list=PLbzoR-pLrL6q1pvyVvTQFcXhGZK5tohRG |
| Embedded Open Source Summit North America 2024 | https://www.youtube.com/playlist?list=PLbzoR-pLrL6raWuhv19cfUTve-o0OTp83 |
| SupplyChainSecurityCon at OSS Europe 2024 (11 videos) | https://www.youtube.com/playlist?list=PLbzoR-pLrL6pZbUw_ee5bDG2Xnv2KjON8 |
| Container Plumbing Days 2025 (8 videos) | https://www.youtube.com/playlist?list=PLbzoR-pLrL6qIb1ZUdDbf7KZw2tVfLeDw |

| Example talk | Event | Address |
|---|---|---|
| A/B Updates in a Secure Boot Environment - Michael Opdenacker | Europe 2026 | https://www.youtube.com/watch?v=riXdrJuqOyg |
| FIT Happens: How Secure Boot Wasn't - Ahmad Fatoum, Pengutronix | Europe 2026 | https://www.youtube.com/watch?v=mMlSsVGGAsI |
| How Secure Is Your OTA Update Flow Really? - David Gstir | Europe 2026 | https://www.youtube.com/watch?v=rQjUGyOI67U |
| Triaging CVEs for the Linux Kernel - Siemens | Europe 2026 | https://www.youtube.com/watch?v=4-ciXrQmNk4 |
| 10 Years of Bootable Containers in Production - balena | Europe 2026 | https://www.youtube.com/watch?v=-VaA5eBw7HI |
| Verified Debian Packaging at Scale - Frederick Lawler, Cloudflare | North America 2026 | https://www.youtube.com/watch?v=khKiet_Ub7I |
| Secure Boot for Embedded Linux: Explained in Simple Words - Roy Jamil | North America 2026 | https://www.youtube.com/watch?v=HqiG6kvHhyQ |
| Easily Generating Debian-Based Embedded Systems - Siemens | Europe 2025 | https://www.youtube.com/watch?v=j5OqhlvZGTE |
| Yocto or Debian for Your Embedded System? Yes. - Northern.tech | Europe 2025 | https://www.youtube.com/watch?v=FsF7qsQG4aU |
| TPM Is No Silver Bullet: Pitfalls in Embedded Device Security - David Gstir | Europe 2025 | https://www.youtube.com/watch?v=psVdbnbrL9w |

## 4. Linux Security Summit (rating A)

Small, focused meetings of the people who build Linux's security features. Only 10 to 17 talks per event, so mining all of it is cheap.

| Fact | Value |
|---|---|
| Who runs it | The Linux Foundation, with a program committee of kernel security developers |
| Address | Playlists inside https://www.youtube.com/@LinuxfoundationOrg . Event site: https://events.linuxfoundation.org/linux-security-summit-europe/ |
| How much | North America 2026: 13 videos. Europe 2026: 10. North America 2025: 17. Europe 2025: 15. Europe 2024: 14. Playlists seen for 2018, 2019, 2020 and 2022-2026. |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| Europe 2026 | https://www.youtube.com/playlist?list=PLPtVOdMhJW_8 |
| North America 2026 | https://www.youtube.com/playlist?list=PLbzoR-pLrL6qbAlrVizrYd2_Z3RWCKmfk |
| Europe 2025 | https://www.youtube.com/playlist?list=PLbzoR-pLrL6rSxIlgQx8OYw74Az63TpaB |
| North America 2025 | https://www.youtube.com/playlist?list=PLbzoR-pLrL6pAblvRXHaIYY0VE6ZjObV9 |
| Europe 2024 | https://www.youtube.com/playlist?list=PLbzoR-pLrL6pXwGwbAmhi3DgsaPKJTLde |
| North America 2024 | https://www.youtube.com/playlist?list=PLbzoR-pLrL6rbN7fu5TId8VWAC5A8v5O7 |

| Example talk | Event | Address |
|---|---|---|
| Kernel Hardening: Ten Years Deep - Kees Cook | North America 2025 | https://www.youtube.com/watch?v=c_NxzSRG50g |
| Hardening the Barebox Bootloader - Ahmad Fatoum | Europe 2025 | https://www.youtube.com/watch?v=tav_ct4emX8 |
| Recoverable, Tamper-resistant Full-disk Encryption at the Distributed Edge | Europe 2025 | https://www.youtube.com/watch?v=ccWHZtsfk2M |
| Prioritizing the Linux OS Hardening and CVE Mitigation | Europe 2025 | https://www.youtube.com/watch?v=tzi5yyRqFZw |
| IMA Update: Lessons Learned from Re-implementing IMA-measurement in User Space | Europe 2025 | https://www.youtube.com/watch?v=gyYUYbdiN_4 |
| Putting Together a Secure Virtualization and Containerization Platform - Stéphane Graber | North America 2025 | https://www.youtube.com/watch?v=d4Wx08pKNBo |
| Secure Hibernation in a Locked Down World - Matthew Garrett | North America 2026 | https://www.youtube.com/watch?v=d475Kg9kFIk |
| StageX: Rebuilding Trust Through Multi-Signed, Full-Source Bootstrapped... | North America 2026 | https://www.youtube.com/watch?v=T7-n8C5q1Bg |
| Extending TPM Trust From the Kernel To Userspace - James Bottomley | Europe 2026 | https://www.youtube.com/watch?v=JwJxfRltovM |
| Making AppArmor Confinement Actually Reach Production - Canonical | Europe 2026 | https://www.youtube.com/watch?v=OUq-de_8xT4 |

## 5. RAUC and Pengutronix talks (rating A, small)

Pengutronix is the German firm that writes RAUC (our update tool), the barebox bootloader and the labgrid test tool. There is no single conference; the RAUC project keeps a list of its talks.

| Fact | Value |
|---|---|
| Who runs it | The RAUC project and Pengutronix |
| Addresses | Talk list: https://rauc.io/pages/media.html . Company channel: https://www.youtube.com/@pengutronix |
| How much | The RAUC list has 19 talk entries from 2017 to 2024, 11 of them with a video link. The Pengutronix channel has 53 videos; several are in German. |
| Captions | Most videos are on YouTube: auto-captions likely |

| Where to look | Address |
|---|---|
| RAUC talk list | https://rauc.io/pages/media.html |
| Pengutronix "Talks 2022" (7 videos) | https://www.youtube.com/playlist?list=PLPy6BX4pJosCHA_y-tBghmuYz67FI_iuS |
| Pengutronix "Talks 2021" (14) | https://www.youtube.com/playlist?list=PLPy6BX4pJosDhvoEay0hMmceQOJthMkYU |
| Pengutronix "Talks 2020" (6) | https://www.youtube.com/playlist?list=PLPy6BX4pJosCIj0ZCXCFjZehO-0hm5StQ |
| Labgrid Tutorial (testing on real boards) | https://www.youtube.com/playlist?list=PLPy6BX4pJosCEq7CIU06bt2WM7lFAy1CF |

| Example talk | Event | Address |
|---|---|---|
| Efficient RAUC Updates using composefs | All Systems Go! 2024 | https://www.youtube.com/watch?v=dMCGEZrWN8Y |
| Exploring RAUC: A Flexible Building Block for Image-Based Updates | All Systems Go! 2023 | https://www.youtube.com/watch?v=gxBDwY8oO9A |
| RAUC: (R)evolution of an Update Framework - Enrico Jörns | ELC Europe 2022 | https://www.youtube.com/watch?v=KhPjGV94VmE |
| From Zero to A/B: Swimming Upstream with Yocto, Barebox and RAUC | ELC Europe 2022 | https://www.youtube.com/watch?v=CwZ5PCEwU-c |
| Behind the Scenes of an Update Framework: RAUC - Enrico Jörns | ELC Europe 2019 | https://www.youtube.com/watch?v=ZkumnNsWczM |
| Remote update adventures with RAUC, Yocto and Barebox | Embedded Recipes 2019 | https://www.youtube.com/watch?v=hS3Fjf7fuHM |
| A/B Linux updates with RAUC and meta-rauc-community - Leon Anavi | Yocto Summit 2021.11 | https://www.youtube.com/watch?v=Y6r-jSTudGA |
| How ARM Systems are Booted: An Introduction to the ARM Boot Flow | ELC Europe 2022 | https://www.youtube.com/watch?v=5IasAAP0lvs |
| OP-TEE is Ready: Let's Use It! | ELC Europe 2020 | https://www.youtube.com/watch?v=I9C-8FCfgaE |
| Embedded World 2022: Field Updates with RAUC | trade fair demo | https://www.youtube.com/watch?v=slQSCoNlCJQ |

Newer Pengutronix talks are not on their own channel; they sit in the event playlists (sections 2, 3, 4, 8, 9), for example the Ahmad Fatoum talks on bootloader security.

## 6. Linux Plumbers Conference (rating B)

The working meeting of the people who build the "plumbing" of Linux: kernel, boot, build tools. Very deep and very large, so pick by topic.

| Fact | Value |
|---|---|
| Who runs it | The Linux Plumbers committee, under the Linux Foundation. Site: https://lpc.events/ |
| Address | https://www.youtube.com/@LinuxPlumbersConference |
| How much | 2026: 271 videos. 2025: 265. 2024: 250. Year playlists from 2018 to 2026. |
| Captions | Auto-captions likely. Many sessions are discussions, so transcripts are messier than a normal talk. |

| Where to look | Address |
|---|---|
| 2026 (all sessions) | https://www.youtube.com/playlist?list=PLd3Gjl51NPg0 |
| 2025 | https://www.youtube.com/playlist?list=PLVsQ_xZBEyN3-ZbrEgTiCpm1-Sg_ihLVF |
| 2024 | https://www.youtube.com/playlist?list=PLVsQ_xZBEyN0XmmLaDFQEnuEu5HKSobpy |
| 2023 | https://www.youtube.com/playlist?list=PLVsQ_xZBEyN0rGt1cmVhPn_TG79YfS_gX |
| Older topic playlist: Secure Boot | https://www.youtube.com/playlist?list=PLVsQ_xZBEyN0p4SqZfjjEzMwi7RoP2dZW |
| Older topic playlist: Boot and Core OS | https://www.youtube.com/playlist?list=PLVsQ_xZBEyN1FZGSo2J7UbN9AH8bh5yPT |

Inside each year, search titles for: boot, UKI, Secure Boot, TPM, device tree, build systems, reproducible, SBOM, distribution kernels, Android boot.

| Example talk | Year | Address |
|---|---|---|
| Secure Boot: Getting your SHIM signed - The process and Its challenges | 2026 | https://www.youtube.com/watch?v=pEGBxlPl6Og |
| The last step to secure reproducible distribution kernels - Thomas Weißschuh | 2026 | https://www.youtube.com/watch?v=9XEz2GMWPRA |
| OS managed Devicetree overlays through UKI add-ons | 2026 | https://www.youtube.com/watch?v=LrRm_GqpF_I |
| The Supply Chain Attack on Buildsystems | 2026 | https://www.youtube.com/watch?v=vQNXwyQdP2I |
| Enabling UEFI Secure Boot Across Modern Build Systems - Frank Vasquez | 2025 | https://www.youtube.com/watch?v=kVN5LwmynOU |
| One Config to Rule Them All: From systemd to Reliable Embedded Upgrades | 2025 | https://www.youtube.com/watch?v=owdsnPb_WQ0 |
| TPMs and the Linux Kernel: unlocking a better path to hardware security | 2025 | https://www.youtube.com/watch?v=_v-ezClyIpI |
| Debian Official Debug Kernel for All? | 2025 | https://www.youtube.com/watch?v=Tl4rC-TTmv4 |
| Device Tree Metadata: How Bootloaders Pick DTBs and Apply Overlays | 2025 | https://www.youtube.com/watch?v=NrzGDdRvTtE |
| Measured Boot, Secure Attestation & co, with systemd - Lennart Poettering | 2024 | https://www.youtube.com/watch?v=1BYASlA7W_0 |

## 7. Yocto Project Summit (rating B)

Yocto is the "build everything from source" way to make device images. We do not use it, but its community has the best practical talks on Secure Boot on real boards, parts lists and security-hole tracking, and the ideas carry over.

| Fact | Value |
|---|---|
| Who runs it | The Yocto Project (a Linux Foundation project). Site: https://www.yoctoproject.org/ |
| Address | https://www.youtube.com/@TheYoctoProject (17 playlists) |
| How much | Summit 2025.12: 30 videos. Summit 2024.12: 32. Summits and developer days from 2020 to 2025, plus a 2026 workshop (9 videos). |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| Yocto Project Summit 2025.12 | https://www.youtube.com/playlist?list=PLD4M5FoHz-TywioN0SMcp46ctEWhNXuP4 |
| Yocto Project Summit 2024.12 | https://www.youtube.com/playlist?list=PLD4M5FoHz-TxGvxO6GzmgTVR9xevs1HqY |
| Yocto Project Workshop at Embedded Recipes 2026 | https://www.youtube.com/playlist?list=PLcajyiTmMerY |
| Yocto Project Summit 2023.11 | https://www.youtube.com/playlist?list=PLD4M5FoHz-Tw5-pazgQbITW_HmuJhyrI- |

| Example talk | Event | Address |
|---|---|---|
| Enabling UEFI Secure Boot on x86 - Gregory Meiste | 2025.12 | https://www.youtube.com/watch?v=K1BZFkLK0JM |
| Feedback on dm-verity integration under secure boot with Yocto - Pierre Gal | 2025.12 | https://www.youtube.com/watch?v=UPRaeqTyUvY |
| Implementing Secure Boot on ARM Platforms with Yocto - Mathieu Dupré | 2025.12 | https://www.youtube.com/watch?v=ypA52IUmn4s |
| sbom-cve-check: Python tooling for CVE analysis | 2025.12 | https://www.youtube.com/watch?v=qwuQLkzaYWw |
| Improving CVE Triage for the Linux Kernel - Daniel Turull | 2025.12 | https://www.youtube.com/watch?v=TiZf33gs-ZM |
| Your Vendor's BSP Is Not Built for Product Longevity. Now What? | 2025.12 | https://www.youtube.com/watch?v=cgNurBpUqS0 |
| Unlocking SBoMs with Yocto and SPDX 3 - Joshua Watt | 2024.12 | https://www.youtube.com/watch?v=SvK_nD45NSY |
| Ensuring Reproducibility in Yocto Builds | 2024.12 | https://www.youtube.com/watch?v=f_mwJH6mEHA |
| Building a Security-Hardened Raspberry Pi Image with Yocto | 2026 workshop | https://www.youtube.com/watch?v=0BkiLQX2NGU |
| Securing the Software Supply Chain: Automated SBOM Signing | 2026 workshop | https://www.youtube.com/watch?v=6_djd5fmfeg |

(dm-verity = a kernel feature that checks every block of the read-only system against a signed fingerprint.)

## 8. Embedded Recipes and Kernel Recipes (rating B; Embedded Recipes is the better half for us)

Two small single-room conferences in France. About 20 well-chosen talks each per year. Embedded Recipes is about boards, boot and updates; Kernel Recipes is about the kernel itself.

| Fact | Value |
|---|---|
| Who runs it | A French community team. Sites: https://embedded-recipes.org/ and https://kernel-recipes.org/ . Recent Embedded Recipes videos are published by the firm BayLibre. |
| Addresses | Kernel Recipes: https://www.youtube.com/@KernelRecipes . Embedded Recipes 2023, 2025, 2026: https://www.youtube.com/@Baylibre |
| How much | Kernel Recipes: playlists for 2012-2019 and 2022-2026, about 20 talks a year (2026: 20, 2025: 21, 2024: 20). Embedded Recipes: 2017-2019 and 2022 on the Kernel Recipes channel; 2025 (25 videos) and 2026 (24) on BayLibre. |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| Embedded Recipes 2026 | https://www.youtube.com/playlist?list=PLwnbCeeZfQ_PKEzeCu_rYz9S6U6CLah9w |
| Embedded Recipes 2025 | https://www.youtube.com/playlist?list=PLwnbCeeZfQ_NrvIkTSs3kMNIl_aGA6b0H |
| Embedded Recipes 2023 | https://www.youtube.com/playlist?list=PLwnbCeeZfQ_Mi7gjUpLZxXGOcEBS_K8kH |
| Kernel Recipes 2026 | https://www.youtube.com/playlist?list=PLEVVgAZOU9P8 |
| Kernel Recipes 2025 | https://www.youtube.com/playlist?list=PLQ8PmP_dnN7JIsjWbFPeRdze4MQHHkIm8 |
| Kernel Recipes 2024 | https://www.youtube.com/playlist?list=PLQ8PmP_dnN7L11sHfHc3CF9__SCV_vL2T |

| Example talk | Event | Address |
|---|---|---|
| U-Boot -- Running an off the shelf distro on your embedded board - Ilias Apalodimas | Embedded Recipes 2026 | https://www.youtube.com/watch?v=ngTzoCKq8wc |
| Open Source Tools for Secure Boot on Rockchip RK3588 | Embedded Recipes 2026 | https://www.youtube.com/watch?v=PSEJD4Bfnyw |
| Booting validated containers in your car - Alexander Larsson | Embedded Recipes 2026 | https://www.youtube.com/watch?v=0Zde8lKdjT0 |
| In-kernel DRM-based bootsplash: past, present and future | Embedded Recipes 2026 | https://www.youtube.com/watch?v=XrreZwDJJz8 |
| Four NPUs, One Stack, Zero Blobs: Edge AI Acceleration in Mainline | Embedded Recipes 2026 | https://www.youtube.com/watch?v=Oko8T1zTrLk |
| Use Cases and Implementation of TPM 2.0 in Embedded Linux Systems | Embedded Recipes 2025 | https://www.youtube.com/watch?v=VHifhj1xVQw |
| Safe update of firmware blobs in bootloader stack - Marek Vasut | Embedded Recipes 2025 | https://www.youtube.com/watch?v=HkicJrhPZSo |
| Flicker-free transition of display context from bootloader to user-space | Embedded Recipes 2025 | https://www.youtube.com/watch?v=hCMaIU5ZZFA |
| Linux Secure by Default: Are We There Yet? | Kernel Recipes 2026 | https://www.youtube.com/watch?v=MJXXaUAPHy0 |
| The CRA and what it means for us - Greg Kroah-Hartman | Kernel Recipes 2025 | https://www.youtube.com/watch?v=PdmleXSMBbw |

## 9. Open Source Firmware Conference (rating B)

About the software that runs before Linux: UEFI, coreboot, U-Boot, barebox, and the security chips. Use it for Secure Boot, measured boot and firmware updates.

| Fact | Value |
|---|---|
| Who runs it | The firm 9elements and the Open-Source Firmware Foundation (both give the welcome keynotes). Site: https://www.osfc.io/ . Schedules: https://talks.osfc.io/osfc-2026/schedule/ |
| Address | https://www.youtube.com/@osfc_io |
| How much | One playlist per year from 2018 to 2026. 2026: 29 videos. 2025: 30. 2024: 26 (each includes a few short clips). |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| OSFC 2026 - Amsterdam | https://www.youtube.com/playlist?list=PLQrRKmYWURHs |
| OSFC 2025 - Silicon Valley | https://www.youtube.com/playlist?list=PLMMKusssE3R4 |
| OSFC 2024 - Bochum | https://www.youtube.com/playlist?list=PLTXTPYrI2uwc |
| OSFC 2023 | https://www.youtube.com/playlist?list=PLYRdpUMFyUUQ |

| Example talk | Year | Address |
|---|---|---|
| Beyond EFI: What's Next for Firmware and Booting? - Simon Glass | 2026 | https://www.youtube.com/watch?v=kkl1xwErN8k |
| State of UEFI: Open Firmware Standards Across Modern Platforms | 2026 | https://www.youtube.com/watch?v=C-5qK_XQ0sI |
| Boot Chains and Build Systems - Daniel Maslowski | 2026 | https://www.youtube.com/watch?v=pavhpVcDnbc |
| Runtime Access Control in the Bootloader - Ahmad Fatoum | 2026 | https://www.youtube.com/watch?v=yl6Xeffzlfo |
| Setting Boundaries: Securing Overlooked OP-TEE Attack Vectors | 2026 | https://www.youtube.com/watch?v=jgjTX9ICbtQ |
| Stitching Trust: Measured Boot Across Open-Source Firmware | 2025 | https://www.youtube.com/watch?v=rVvZlXkSVHk |
| Signed and Dangerous - BYOVD Attacks on Secure Boot | 2025 | https://www.youtube.com/watch?v=hAIrUpeNvC4 |
| Secure and Scalable Firmware Updates via Capsules | 2025 | https://www.youtube.com/watch?v=0qaMvQ6khzo |
| Open-Source Firmware under the European CRA | 2025 | https://www.youtube.com/watch?v=Rc0U-UhjxZ0 |

## 10. OpenSSF events (rating B)

OpenSSF is the Linux Foundation group for open-source security. Its days are the place for parts lists, signing, and proof of how something was built.

| Fact | Value |
|---|---|
| Who runs it | Open Source Security Foundation (Linux Foundation). Events: https://openssf.org/events/ |
| Address | https://www.youtube.com/@OpenSSF (58 playlists) |
| How much | Community Day Europe 2026: 37 videos. Community Day North America 2026: 21. Open Source SecurityCon 2026 North America: 14. Community days go back to 2023. Talks are short, 15 to 25 minutes. |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| OpenSSF Community Day Europe 2026 | https://www.youtube.com/playlist?list=PLDEhySvXRac0 |
| OpenSSF Community Day NA 2026 | https://www.youtube.com/playlist?list=PLVl2hFL_zAh-Dwjkj6nqXsA5EDY-fGSNG |
| Open Source SecurityCon 2026 NA | https://www.youtube.com/playlist?list=PLLGccSLZg1OE |
| OpenSSF Community Day Europe 2025 | https://www.youtube.com/playlist?list=PLVl2hFL_zAh8qgd3_EAb_XpVb3XPJTQoJ |
| OpenSSF Community Day NA 2025 | https://www.youtube.com/playlist?list=PLVl2hFL_zAh9KQkOh4b2gcLDf35LwkA9S |

| Example talk | Event | Address |
|---|---|---|
| The SLSA Tooling Cake | Europe 2026 | https://www.youtube.com/watch?v=pk1Yhn9xabs |
| Mind the Gap: How SBOM Specification Ambiguities Lead to Divergent Software Bills of... | Europe 2026 | https://www.youtube.com/watch?v=sCoNm7fPvd0 |
| Over the Shoulder: Improving SBOM Accuracy by Watching the Build | Europe 2026 | https://www.youtube.com/watch?v=ZadlfGHmoAA |
| Operationalizing the EU CRA | Europe 2026 | https://www.youtube.com/watch?v=Xxb_GKsqWt8 |
| Navigating the Land of Git Commit Signatures With Gittuf | NA 2026 | https://www.youtube.com/watch?v=TtrKshToLEo |
| Quantum Proofing Sigstore: A Tale of Three Approaches | NA 2026 | https://www.youtube.com/watch?v=yv27YPJRHis |
| Creating VEX Documents at Scale: A Look into One Supplier's Process | SecurityCon NA 2026 | https://www.youtube.com/watch?v=mnw9pl9hK9I |
| When in-toto Met OPA: Turning Attestations into E2E Security | SecurityCon NA 2026 | https://www.youtube.com/watch?v=Ghxt6_FhuLk |

(SLSA = a ladder of levels for how trustworthy a build is. Sigstore and in-toto = tools for signing and for recording build steps.)

## 11. Fedora Flock and DevConf (rating B)

Fedora and Red Hat are building the same kind of system as we are, under the names bootc and "image mode". Watch these to copy patterns and avoid their mistakes.

| Fact | Value |
|---|---|
| Who runs it | Flock: the Fedora Project. DevConf: a community conference sponsored by Red Hat (https://www.devconf.info/cz/) |
| Addresses | https://www.youtube.com/@fedora (43 playlists) and https://www.youtube.com/@DevConfs (48 playlists) |
| How much | Flock 2026 sessions: 40 videos. Flock 2025: 43. DevConf.CZ 2026: 100. DevConf.CZ 2025: 187. Flock playlists from 2015. |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| Flock 2026 Sessions | https://www.youtube.com/playlist?list=PLWm3x8eeI1CU |
| Flock 2025 Sessions | https://www.youtube.com/playlist?list=PL0x39xti0_67BysOQF2C5BlFPUNo9vM-A |
| DevConf.CZ 2026 | https://www.youtube.com/playlist?list=PLPFRIschHNCw |
| DevConf.CZ 2025 | https://www.youtube.com/playlist?list=PLU1vS0speL2bCGfDl6lCckdCzXb_gopJV |
| DevConf.US 2026 | https://www.youtube.com/playlist?list=PLb2i5KybQcVo |

| Example talk | Event | Address |
|---|---|---|
| Hardening OS Distribution: Verifiable and sealed OS with bootc and composefs | DevConf.CZ 2026 | https://www.youtube.com/watch?v=voB5oUDQ3FE |
| systemd-sysext in Prod: What We Learned Extending /usr Without a Package Manager | DevConf.CZ 2026 | https://www.youtube.com/watch?v=fof2hXjgZ1g |
| The TPM as an everyday security tool | DevConf.CZ 2026 | https://www.youtube.com/watch?v=Ypwg3kFt3jg |
| Local package layering on bootc systems with DNF5 | DevConf.CZ 2026 | https://www.youtube.com/watch?v=0eNZOVVTkEI |
| UKIs and composefs support for Bootable Containers | DevConf.CZ 2025 | https://www.youtube.com/watch?v=D7HqckeHlx8 |
| Reproducible Builds in Fedora | DevConf.CZ 2025 | https://www.youtube.com/watch?v=S3FLcnI4HNM |
| Artifact Signing In Fedora | Flock 2026 | https://www.youtube.com/watch?v=NFfmLlOFpC4 |
| Fedora BOOTC: Building And Operating Image Based Systems | Flock 2026 | https://www.youtube.com/watch?v=ylzzk9bHtWg |
| From Compliance to Containers: Managing Fedora Fleets in the Atomic Era | Flock 2026 | https://www.youtube.com/watch?v=tZs45XPpHag |
| Fedora Atomic Desktops: Are We The Default Yet? | Flock 2025 | https://www.youtube.com/watch?v=nmr7lE6JZ5E |

## 12. openSUSE Conference (rating B)

openSUSE ships read-only desktops and servers (MicroOS, Aeon, Kalpa) with TPM-based disk encryption. Good for comparing designs.

| Fact | Value |
|---|---|
| Who runs it | The openSUSE project |
| Addresses | https://media.ccc.de/c/osc26 (also osc25, osc24 and older) and https://www.youtube.com/@openSUSE (39 playlists) |
| How much | 2026: 47 talks. 2025: 55. 2024: 55. All in English. The archive also holds 2016-2019 and 2021-2023. |
| Captions | YouTube copy: auto-captions likely. media.ccc.de copy: files only. |

| Where to look | Address |
|---|---|
| openSUSE Conference 2026 (media.ccc.de) | https://media.ccc.de/c/osc26 |
| openSUSE Conference 2025 (media.ccc.de) | https://media.ccc.de/c/osc25 |
| openSUSE Conference 2026 (YouTube, 38 videos) | https://www.youtube.com/playlist?list=PLJRPYTu5xc9E |
| openSUSE Conference 2025 (YouTube) | https://www.youtube.com/playlist?list=PL_AMhvchzBadUSZCeK_qTbKNHx1ivKdDN |

| Example talk | Year | Address |
|---|---|---|
| Full Disk Encryption in openSUSE using systemd, TPM2 and FIDO2 keys | 2025 | https://media.ccc.de/v/4979-full-disk-encryption-in-opensuse-using-systemd-tpm2-and-fido2-keys |
| The Unified Kernel Image in openSUSE distribution | 2025 | https://media.ccc.de/v/4959-the-unified-kernel-image-in-opensuse-distribution |
| Atomic OS Updates via OCI Images | 2025 | https://media.ccc.de/v/5009-atomic-os-updates-via-oci-images |
| R-B-OS (the bit-reproducible OS) | 2025 | https://media.ccc.de/v/4943-r-b-os |
| Aeon Desktop | 2025 | https://media.ccc.de/v/5027-aeon-desktop |
| openSUSE images with mkosi in OBS | 2026 | https://media.ccc.de/v/5175-opensuse-images-with-mkosi-in-obs |
| Elemental: Building an Image-based openSUSE OS | 2026 | https://media.ccc.de/v/5178-elemental-building-an-image-based-opensuse-os |
| What happened with reproducible builds | 2026 | https://media.ccc.de/v/5089-what-happened-with-reproducible-builds |
| Cyber Resilience Act Update | 2026 | https://media.ccc.de/v/5218-cyber-resilience-act-update |

## 13. Reproducible Builds (rating B as an index; the summits themselves are not a video source)

| Fact | Value |
|---|---|
| Who runs it | The Reproducible Builds project |
| Address | Talk index: https://reproducible-builds.org/resources/ . Events: https://reproducible-builds.org/events/ |
| How much | The index lists roughly 120 talks from 2014 to 2026, given at many different events, newest first, each with a video link where one exists. |
| The summits | The yearly summit (for example Vienna 2025, https://reproducible-builds.org/events/vienna2025/agenda/) is a working meeting. I found agendas and written summaries but no recordings. Whether any summit session was recorded is **UNVERIFIED**. |
| Captions | Depends on where each talk is hosted |
| Overlap warning | Many entries are DebConf or MiniDebConf talks, which the DebConf work already covers. |

| Example talk | Event | Address |
|---|---|---|
| Reproducible Builds, a very brief summary of the last 12 years and a glimpse into the future | Transparency.dev Summit 2025 | https://www.youtube.com/watch?v=YN1XiflsK2w |
| a tale of several distros joining forces for a common goal: reproducible builds | FOSDEM 2025 | https://fosdem.org/2025/schedule/event/fosdem-2025-6479-a-tale-of-several-distros-joining-forces-for-a-common-goal-reproducible-builds/ |
| R-B-OS - the bit-reproducible OS | openSUSE Conference 2025 | https://media.ccc.de/v/4943-r-b-os |
| Reproducible Builds - the first ten years | Chaos Communication Camp 2023 | https://media.ccc.de/v/camp2023-57236-reproducible_builds_the_first_ten_years |
| The last step to secure reproducible distribution kernels | Linux Plumbers 2026 | https://www.youtube.com/watch?v=9XEz2GMWPRA |
| OpenWrt is reproducible! How we got there and... | Linux Plumbers 2026 | https://www.youtube.com/watch?v=RjCIIOFfAFY |

## 14. PackagingCon (rating B, small and finished)

A conference only about software packaging, across all ecosystems. Good for the "packaging done right" priority and for trust in package delivery.

| Fact | Value |
|---|---|
| Who runs it | A community committee. Site: https://packaging-con.org/ |
| Address | https://www.youtube.com/@packagingcon_org |
| How much | Two playlists: 2021 (67 videos) and 2023 (32 videos). I saw no newer edition on the channel. |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| PackagingCon 2023 | https://www.youtube.com/playlist?list=PLl386dCR5QGTElF3MbltCJupNG1lHK4Nr |
| PackagingCon 2021 | https://www.youtube.com/playlist?list=PLl386dCR5QGQu7XhFaVTwEGoD7fLtnGQ7 |

| Example talk | Year | Address |
|---|---|---|
| "Our stuff" - how to protect users from package compromise with RSTUF (TUF is the update-metadata scheme we use) | 2023 | https://www.youtube.com/watch?v=A2wtvenmDlY |
| Transparent compromise-resilience: How to bootstrap trust for the open-source ecosystem | 2023 | https://www.youtube.com/watch?v=wPB85ose9k8 |
| Build provenance for package registries | 2023 | https://www.youtube.com/watch?v=oVedNSu1eNE |
| Wolfi: Building a New Linux (Un)distro | 2023 | https://www.youtube.com/watch?v=to3WAHLd_RA |
| Quality Assurance for 20,000+ packages in GNU Guix | 2023 | https://www.youtube.com/watch?v=ZFX5dYuBl_g |
| Why everyone should do reproducible builds - Bernhard M. Wiedemann | 2021 | https://www.youtube.com/watch?v=VbdlTCTqXrs |
| SBOM, Packaging, and Vulnerabilities - Kate Stewart & Art Manion | 2021 | https://www.youtube.com/watch?v=PCf8qwjYKmc |
| Building Debian packages the RPM way with debbuild | 2021 | https://www.youtube.com/watch?v=io18uSEhxz0 |

## 15. Linaro Connect (rating B, for the arm64 boards)

Linaro is the engineering group of the Arm chip makers. Use it for firmware and boot on Raspberry Pi-class and Jetson-class boards.

| Fact | Value |
|---|---|
| Who runs it | Linaro. Site: https://www.linaro.org/connect/ |
| Address | https://www.youtube.com/@LinaroOrg (54 playlists, 2013 onward) |
| How much | Newest event playlist I saw: Lisbon 2025 with 118 videos. I did not see a 2026 playlist. |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| Linaro Connect LIS25 (Lisbon 2025) | https://www.youtube.com/playlist?list=PLKZSArYQptsODycGiE0XZdVovzAwYNwtK |
| Linaro Connect MAD24 (Madrid 2024) | https://www.youtube.com/playlist?list=PLKZSArYQptsNbf0MwdAqdiYtR7RVlXhYO |
| Topic playlist: Security | https://www.youtube.com/playlist?list=PLKZSArYQptsOuFyjUlWFWUulxXOhhtsEf |

| Example talk | Address |
|---|---|
| LIS25 313 Evolution of the Trusted Firmware-A Long Term Support | https://www.youtube.com/watch?v=nge1S_eHy1o |
| LIS25 318 Firmware Handoff specification and Transfer List Library development | https://www.youtube.com/watch?v=RxU798h8aiE |
| LIS25 221 Attestation in ARM's Reference Firmware - Establishing Trust and What's Next | https://www.youtube.com/watch?v=w2VEhmtvz_E |
| LIS25 237 Improving supply chain visibility and regulatory compliance for Arm firmware and hardware | https://www.youtube.com/watch?v=7vilK8ADUS8 |
| LIS25 200K4 ONELab and SystemReady - Simplifying OS support on Arm in the Embedded Market | https://www.youtube.com/watch?v=raj0zH7FNcI |

## 16. KubeCon and Kubernetes on Edge Day (rating C; the Edge Day is B)

KubeCon is enormous and mostly about cloud data centres. The small "Kubernetes on Edge Day" attached to it is the useful part: small boxes, weak networks, read-only systems, k3s.

| Fact | Value |
|---|---|
| Who runs it | Cloud Native Computing Foundation (Linux Foundation) |
| Address | https://www.youtube.com/@cncf (443 playlists) |
| How much | KubeCon North America 2026: 387 videos. KubeCon Europe 2026: 411. Edge Day 2026: 10 videos (North America) and 11 (Europe). |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| Kubernetes on Edge Day 2026 (North America) | https://www.youtube.com/playlist?list=PLMA2hGGHMt6I |
| Kubernetes on Edge Day 2026 - Europe | https://www.youtube.com/playlist?list=PLj6h78yzYM2NwoFxqxMntFMUz0ajZC4TI |
| Kubernetes on Edge Day NA 2025 | https://www.youtube.com/playlist?list=PLj6h78yzYM2MZ-bw7e9fZhV2jDdLVEP6C |
| KubeCon + CloudNativeCon Europe 2026 | https://www.youtube.com/playlist?list=PLj6h78yzYM2MXCOWSN9CqqID6OOvF7wxL |
| KubeCon + CloudNativeCon North America 2026 | https://www.youtube.com/playlist?list=PLTr_Dw92PnXU |
| Open Source SecurityCon NA 2026 (CNCF copy) | https://www.youtube.com/playlist?list=PLKFA4HuhF-3M |

| Example talk | Event | Address |
|---|---|---|
| Your OS Is an OCI Artifact: Immutable Kubernetes Across 1,500 Retail Stores | Edge Day NA 2026 | https://www.youtube.com/watch?v=NbM6bxvFqqI |
| Your Edge OS Is Now a Container Image | Edge Day NA 2026 | https://www.youtube.com/watch?v=p7KCZ9p0drk |
| Running LLM Inference on K8s at the Edge: Scheduling, Isolation,... | Edge Day NA 2026 | https://www.youtube.com/watch?v=kBekEQ0SLX0 |
| Proving Trust: Signed Supply Chains and Verifiable Deployments... | Edge Day Europe 2026 | https://www.youtube.com/watch?v=3mvA9ORpVW4 |
| K3s Lightning Update - Manuel Buil, maintainer | KubeCon Europe 2026 | https://www.youtube.com/watch?v=ouMh2xk0XFI |
| Declarative Edge Kubernetes: Immutable Clusters with Talos + Zarf | KubeCon Europe 2026 | https://www.youtube.com/watch?v=6Ss9wMZhMJc |
| Extending the Immutable OS: Adding Tools to Flatcar with Systemd-Sysext | KubeCon NA 2026 | https://www.youtube.com/watch?v=YeQADbSDP2w |
| What's New In Kairos, 2026 Edition | KubeCon Europe 2026 | https://www.youtube.com/watch?v=6MM2LpqDCTI |

## 17. Ubuntu Summit (rating C)

Canonical's community event. Useful as a comparison (snaps, Ubuntu's own image ideas), but recent editions are general open-source and AI talks. In the 25.10, 26.04 and 26.10 playlists I found no talk with "Ubuntu Core" in its title.

| Fact | Value |
|---|---|
| Who runs it | Canonical. Site: https://ubuntu.com/summit |
| Addresses | https://www.youtube.com/@UbuntuOS (2024 onward) and https://www.youtube.com/@UbuntuOnAir (2022, 2023) |
| How much | 26.10: 30 videos. 26.04: 32. 25.10: 33. 2023: 92. |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| Ubuntu Summit 26.10 | https://www.youtube.com/playlist?list=PLNfDvHF2JGOU |
| Ubuntu Summit 26.04 | https://www.youtube.com/playlist?list=PLwFSk464RMxkkvScqDkfHLIx8ox0hDIDV |
| Ubuntu Summit 25.10 | https://www.youtube.com/playlist?list=PLwFSk464RMxmyKN2yob1dcIbrUuJupDQQ |
| Ubuntu Summit Talks 2024 | https://www.youtube.com/playlist?list=PLwFSk464RMxmaZj6wi3e-NLOGtRr4iFF6 |
| Ubuntu Summit 2023 | https://www.youtube.com/playlist?list=PL-qBHd6_LXWZqbxr3542fZs_IMn0gAb2B |

| Example talk | Event | Address |
|---|---|---|
| Using Bootc to Manage Ubuntu Hosts | 26.04 | https://www.youtube.com/watch?v=1EkaitzSFFw |
| Open source is not enough: Why you need attestation | 26.10 | https://www.youtube.com/watch?v=F570dvGUACg |
| Pichi: Container workflows for portable, attestable VMs | 26.10 | https://www.youtube.com/watch?v=sWZ6g_Yy24c |
| How Local AI is transforming Ubuntu accessibility | 26.10 | https://www.youtube.com/watch?v=eBMQ-eJSJmA |
| Ubuntu's monthly snapshots: Why we did this to ourselves | 25.10 | https://www.youtube.com/watch?v=sJcO1M90MAg |
| Introducing silicon-optimized Inference snaps | 25.10 | https://www.youtube.com/watch?v=tnzee0cTr2Y |

## 18. GUADEC, the GNOME conference (rating C)

Mostly desktop apps. One or two talks a year cover GNOME OS, which is an image-based system built with the same systemd tools we watch.

| Fact | Value |
|---|---|
| Who runs it | The GNOME Foundation. Site: https://events.gnome.org/ |
| Addresses | https://www.youtube.com/@GNOMEDesktop (2015, 2017, 2021-2026) and the older https://www.youtube.com/@GUADEC (2007-2022) |
| How much | GUADEC 2026: 41 videos. The GUADEC 2025 playlist has only 8 items (they look like day-long streams). |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| GUADEC 2026 | https://www.youtube.com/playlist?list=PLca7aIB6SD3E |
| GUADEC 2025 | https://www.youtube.com/playlist?list=PLcb5uDX8FIoDcOFdRxi7aB7x-ZxOCL2O4 |
| GUADEC 2024 | https://www.youtube.com/playlist?list=PLcb5uDX8FIoAzmw9QWEJMY51Yoy3_CXPs |

| Example talk | Event | Address |
|---|---|---|
| State of GNOME OS - Abderrahim Kitouni | GUADEC 2026 | https://www.youtube.com/watch?v=d6MtiTCPQqw |
| Lightning Talk: GNOME OS on Mobile | GUADEC 2026 | https://www.youtube.com/watch?v=13Jbnn7LH0I |
| Using Mutter as an application test framework | GUADEC 2026 | https://www.youtube.com/watch?v=_68KrlUWnRQ |
| GNOME OS + systemd-sysupdate | All Systems Go! 2024 | https://media.ccc.de/v/all-systems-go-2024-285-gnome-os-systemd-sysupdate |
| GNOME OS' prêt-à-booter image | All Systems Go! 2025 | https://media.ccc.de/v/all-systems-go-2025-352-gnome-os-prt--booter-image |

## 19. KDE Akademy (rating C)

Same story as GUADEC: mostly desktop apps, with a yearly talk on KDE Linux (KDE's own image-based system) and one on Debian packaging.

| Fact | Value |
|---|---|
| Who runs it | KDE e.V. Site: https://akademy.kde.org/ |
| Addresses | https://media.ccc.de/c/kde2026 , https://www.youtube.com/@KdeOrg (Akademy playlists 2015-2026), and KDE's own PeerTube https://tube.kockatoo.org/c/akademy/videos (327 videos) |
| How much | Akademy 2026: 38 talks on media.ccc.de, 40 videos on YouTube. Akademy 2025: 30 on YouTube. |
| Captions | YouTube copy: likely. The other two: files only. |

| Where to look | Address |
|---|---|
| Akademy 2026 (YouTube) | https://www.youtube.com/playlist?list=PLZkxZn8orSQo |
| Akademy 2025 (YouTube) | https://www.youtube.com/playlist?list=PLsHpGlwPdtMrmR5QxoSYGbuiy2we0uMmt |
| Akademy 2026 (media.ccc.de) | https://media.ccc.de/c/kde2026 |

| Example talk | Event | Address |
|---|---|---|
| KDE Linux at 2: what we've learned and how it can help you | Akademy 2026 | https://media.ccc.de/v/kde2026-50-kde_linux_at_2_what_we_ve_learned_and_how_it_can_help_you |
| Packaging KDE on Debian - Sandro Knauß | Akademy 2026 | https://media.ccc.de/v/kde2026-5-packaging_kde_on_debian |
| QA infrastructure in KDE | Akademy 2026 | https://media.ccc.de/v/kde2026-53-qa_infrastructure_in_kde |
| KDE Linux Under the Hood - Harald Sitter | All Systems Go! 2026 | https://media.ccc.de/v/all-systems-go-2026-416-kde-linux-under-the-hood |

## 20. Everything Open and linux.conf.au (rating C)

Australia's general open-source conference. linux.conf.au was renamed Everything Open from 2023. Broad topics; a few useful talks a year.

| Fact | Value |
|---|---|
| Who runs it | Linux Australia. Site: https://everythingopen.au/ |
| Addresses | https://www.youtube.com/@EverythingOpen (2023-2026) and https://www.youtube.com/@linuxconfau (playlists 2019-2022) |
| How much | Everything Open 2026: 46 videos. 2025: 51. |
| Captions | Auto-captions likely |

| Where to look | Address |
|---|---|
| Everything Open 2026 | https://www.youtube.com/playlist?list=PLI3yu3oBYCpgqhrsZJ07U1UJacYO5TvL4 |
| Everything Open 2025 | https://www.youtube.com/playlist?list=PLI3yu3oBYCpj5bsSbk0aPbtL4yE4V1F_8 |
| linux.conf.au 2022 | https://www.youtube.com/playlist?list=PLD8dAKx4J2I7Jva50W-y3OzfeI3zZcAKn |
| Kernel Miniconf (LCA 2021) | https://www.youtube.com/playlist?list=PLD8dAKx4J2I4FlPb_IXcpS7ksvLA-lRrt |

| Example talk | Event | Address |
|---|---|---|
| Running Agentic AI Offline on your Linux Machine | Everything Open 2026 | https://www.youtube.com/watch?v=HFwffPdERv8 |
| CXL: A Journey Into the Kernel | Everything Open 2026 | https://www.youtube.com/watch?v=5RhPVt6CpV0 |
| Breaking to Build: What Security Teaches Us About Openness | Everything Open 2026 | https://www.youtube.com/watch?v=yDoE9l7w1-8 |
| The Tragedy of systemd (a well-known explainer of why systemd exists) | linux.conf.au | https://www.youtube.com/watch?v=o_AIw9bGogo |

## 21. Chemnitzer Linux-Tage (rating C)

A friendly German community event. Almost everything is in German (94 of 97 talks in 2026), so it only pays off with German transcripts and translation.

| Fact | Value |
|---|---|
| Who runs it | The Chemnitzer Linux-Tage team. Site: https://chemnitzer.linux-tage.de/ |
| Address | https://media.ccc.de/c/clt26 (also clt25, clt24, clt23) |
| How much | 2026: 97 talks. 2025: 102. 2024: 83. |
| Captions | Files only (video and audio) |

| Example talk (German) | Address |
|---|---|
| Boot-up-Grafik unter Linux: von der Firmware bis zum Login (boot graphics from firmware to login) | https://media.ccc.de/v/clt26-231-boot-up-grafik-unter-linux-von-der-firmware-bis-zum-login |
| Btrfs und Snapper in Debian Sid (siduction) | https://media.ccc.de/v/clt26-200-btrfs-und-snapper-in-debian-sid-siduction |
| Rootless by Design: Sichere Container mit Podman und Quadlets | https://media.ccc.de/v/clt26-207-rootless-by-design-sichere-container-mit-podman-und-quadlets |
| Reproducible Linux Systems with Nix & NixOS | https://media.ccc.de/v/clt26-169-reproducible-linux-systems-with-nix-nixos |

## 22. WireGuard and Tailscale talks (rating C)

WireGuard is the encrypted tunnel our mesh is built on. Its talks are few and old but they explain the design. Tailscale is a company product built on WireGuard; watch it for ideas only, since the founder's mesh decision rules out depending on Tailscale's servers.

| Fact | Value |
|---|---|
| WireGuard | The project's own list: https://www.wireguard.com/presentations/ . 17 presentations from 2015 to 2020, 12 with video. |
| Tailscale | https://www.youtube.com/@Tailscale (17 playlists). Tailscale Up 2026: 17 videos. |
| Captions | Auto-captions likely for the YouTube ones |

| Where to look | Address |
|---|---|
| WireGuard presentations list | https://www.wireguard.com/presentations/ |
| Tailscale Up 2026 | https://www.youtube.com/playlist?list=PLJW-_hiaseM8 |
| Tailscale Keynotes + Conference Talks | https://www.youtube.com/playlist?list=PLbKN2w7aG8EKc1IdXiDg6E0iFg1P0kZ1o |
| Tailscale Self-hosting | https://www.youtube.com/playlist?list=PLbKN2w7aG8EIkT_Uk9QyF_Mv_EZNuhNcK |

| Example talk | Event | Address |
|---|---|---|
| WireGuard: Next-Generation Secure Kernel Network Tunnel | Linux Plumbers 2018 | https://www.youtube.com/watch?v=CejbCQ5wS7Q |
| WireGuard: Next-generation Secure Kernel Network Tunnel | Netdev 2.2 (2017) | https://www.youtube.com/watch?v=54orFwtQ1XY |
| WireGuard: Fast, Modern, Secure Network Tunnel | Black Hat USA 2018 | https://www.youtube.com/watch?v=-Ko4yAmghh8 |
| WireGuard (FOSDEM 2017 main track, video file) | FOSDEM 2017 | https://video.fosdem.org/2017/Janson/wireguard.mp4 |
| Tailscale Without Tailscale, By Tailscale | Tailscale Up 2026 | https://www.youtube.com/watch?v=QkmjKr2QXM8 |
| Anchras: Sovereign Clouds with Tailscale | Tailscale Up 2026 | https://www.youtube.com/watch?v=uM048q52Pz4 |

## 23. UAPI Group and the Image-Based Linux Summit (text only, no video)

The UAPI Group is where systemd, Fedora, openSUSE, Flatcar, GNOME and others agree on shared rules for image-based systems. Its yearly Image-Based Linux Summit is a closed-door working day held next to All Systems Go!.

| Fact | Value |
|---|---|
| Address | https://uapi-group.org/conferences/ (source: https://github.com/uapi-group/conferences) |
| What exists | Written minutes for 2022, 2023, 2024, 2025 and 2026. The page lists no recordings. |
| Newest minutes | https://uapi-group.org/conferences/minutes/2026-09-29__image-based-linux-summit/ |
| How to use it | Read all five sets of minutes (short). The public talks that come out of this group are in All Systems Go! (section 1), the FOSDEM Image-Based Linux room (section 2) and Linux Plumbers (section 6). |

## 24. systemd.conf, 2015 and 2016 (UNVERIFIED)

systemd.conf was the forerunner of All Systems Go!. I could not find a working archive: the old site address systemd.events now forwards to a domain-reseller page, and the All Systems Go! YouTube channel starts in 2017. A 2015 mailing-list post says videos were published, but I could not confirm where they live today. Treat as **UNVERIFIED** and low priority; the content is ten years old and the same people cover newer ground in section 1.

## 25. Other small sources worth knowing (rating C unless noted)

| Source | Who runs it | Address | What I saw | Use for |
|---|---|---|---|---|
| Bootlin channel (rating B as a shortcut) | Bootlin, a French embedded Linux firm | https://www.youtube.com/@Bootlin | 40 playlists; copies of their engineers' talks at ELC, FOSDEM, Plumbers, Yocto Summit, Embedded Recipes. Example: "Updates on sbom-cve-check" https://www.youtube.com/watch?v=FlTmH4x18mE | A pre-filtered list of good embedded talks. These are copies, so count them once (see last section). |
| SCaLE (Southern California Linux Expo) | Volunteer non-profit, https://www.socallinuxexpo.org/ | https://www.youtube.com/@socallinuxexpo | 96 playlists, split by track. SCaLE 23x: Embedded (3 videos) https://www.youtube.com/playlist?list=PLh1QjGnfC2eQiExo0co74UepQv_KhZaTv , Kernel & Low Level (6) https://www.youtube.com/playlist?list=PLQQoiK9HBU70 , Security (9) https://www.youtube.com/playlist?list=PLh1QjGnfC2eS5dIJPHgJz4L3Ete8QbOW- | "Secure Boot: Getting to know your frenemy" https://www.youtube.com/watch?v=10tLGfR_n7E ; "Enhancing TPM security in the Linux Kernel" https://www.youtube.com/watch?v=_k4Aa-hgWkk |
| NixCon | NixOS community | https://www.youtube.com/@NixCon and https://media.ccc.de/c/nixcon2025 | 2026: 52 videos; 2025: 42 talks | Ideas on reproducible systems from a very different design. Few talks carry over directly. |
| X.Org Developer's Conference (XDC) | X.Org Foundation | https://www.youtube.com/@XOrgFoundation | XDC 2026: 34 videos https://www.youtube.com/playlist?list=PLcZv_828breM ; 2025: 38 | Wayland and graphics drivers. Example: "LLM inference on the Raspberry Pi 5 via Vulkan" https://www.youtube.com/watch?v=wQ2In-c1NRk |
| Linux App Summit | GNOME and KDE together | https://www.youtube.com/@LinuxAppSummit | 2026: 17 videos https://www.youtube.com/playlist?list=PL3sxxpspw7FHW4KDctsdI7Ku5Br_XWFAh | "Keynote: Adding Trust to Linux based OSes - Lennart Poettering" https://www.youtube.com/watch?v=CrKq_ahB6MQ |
| NATS and Synadia | The NATS project and its main company | https://www.youtube.com/@nats_io and https://www.youtube.com/@SynadiaCommunications | "NATS Talks from Conferences" https://www.youtube.com/playlist?list=PLose4NjLOQvyje6AR6Ii1S6p7y-YFrmc5 ; RethinkConn 2025 https://www.youtube.com/playlist?list=PLgqCaaYodvKZ4p6Fist7YPL0cyv2umLRW | How to run our message bus well. Product talks, not OS talks. |
| Collabora channel | Collabora, an open-source consultancy | https://www.youtube.com/@Collabora | 49 playlists of their engineers' talks (XDC, FOSDEM, Plumbers, ELC) | Another shortcut list; copies again. |
| MiniDebConf | Debian | https://meetings-archive.debian.net/pub/debian-meetings/ | Lives in Debian's own video archive beside DebConf | Count it on the DebConf side, not here. |

---

## Top 10, ranked

| Rank | Source | One line |
|---|---|---|
| 1 | All Systems Go! | The conference about exactly our kind of system (signed read-only images, RAUC, TPM, Debian made immutable); 330 talks, nearly all relevant. |
| 2 | FOSDEM, eight devrooms | Distributions, Image-Based Linux, Embedded, SBOM, Kernel, Security, Firmware, Packaging; comes with ready subtitle files. |
| 3 | Embedded Linux Conference / Open Source Summit | Where device makers explain A/B updates under Secure Boot, Debian on devices, and security-hole tracking in practice. |
| 4 | Linux Security Summit | Small and dense: hardening, TPM, AppArmor, disk encryption, from the people who write those features. |
| 5 | RAUC and Pengutronix talks | The makers of our update tool and of a hardened bootloader; about a dozen talks, watch all. |
| 6 | Linux Plumbers Conference | Deepest source on boot, Secure Boot signing, device trees and reproducible kernels; pick by keyword. |
| 7 | Yocto Project Summit | Best hands-on Secure Boot, dm-verity, parts-list and CVE-tracking talks for real boards; ideas carry over to Debian. |
| 8 | Embedded Recipes (with Kernel Recipes) | About 20 hand-picked talks a year on boards, boot, TPM and updates. |
| 9 | Open Source Firmware Conference | What happens before Linux starts: UEFI, measured boot, firmware updates, Secure Boot attacks. |
| 10 | OpenSSF events | Supply chain: parts lists, signing, build proof, the EU law; short talks. |

Next in line: Fedora Flock and DevConf (bootc and sealed images), the openSUSE Conference (TPM disk encryption, UKI), the Reproducible Builds talk index, and Kubernetes on Edge Day.

## How to combine these with DebConf without watching the same talk twice

Use DebConf for what only Debian people can teach: how packages, the archive, the security team, the installer, the kernel team and the release process really work. Use the sources above for what Debian itself does not ship: the image-based design, the boot chain, firmware, A/B updates, hardening and the supply chain. The same talk often appears in several places, and I saw this many times while checking: "Dirlock" at All Systems Go! 2025 and Open Source Summit Europe 2025, "rsinit" at Embedded Recipes 2026 and Open Source Summit Europe 2026, "Yocto's hidden gem" at All Systems Go! 2025 and Embedded Recipes 2025, "TPMs and the Linux Kernel" at Linux Plumbers 2025 and FOSDEM 2026, every All Systems Go! talk on both YouTube and media.ccc.de, and company channels (Bootlin, Collabora, Pengutronix) re-posting talks from the big events. Debian developers also repeat their DebConf talks at FOSDEM and All Systems Go!, and the Reproducible Builds index is largely DebConf and MiniDebConf recordings. So keep one ledger for all sources with one row per talk, keyed by speaker plus a cleaned-up title, and before adding a talk check whether that key already exists. When it does, keep one version only: prefer the newest, then the longest, then the one with the cheapest transcript (a FOSDEM subtitle file first, YouTube captions second, a media.ccc.de audio file for our own speech-to-text last). Treat MiniDebConf as part of the DebConf set because it lives in the same Debian archive, and treat the company channels and the RAUC and WireGuard lists as pointers to talks, not as extra sources.
