<!-- SPDX-License-Identifier: Apache-2.0 -->
# Debian learning sources beyond the DebConf YouTube channel

Checked on 2026-12-10. Written for OneMind OS (our own OS on Debian 13 "trixie").

## The short answer

- The best extra material is **not** on the big "Linux YouTuber" channels. Those are mostly reviews, news and desktop tips. They do not teach how to build, sign, package and update an OS.
- The best material is in **four places**: Debian's own archive of small regional conferences (MiniDebConfs), the **All Systems Go!** conference, the **FOSDEM** conference, and talks by companies that ship devices built on Debian (Siemens, Collabora/Apertis, Pengutronix).
- Debian's own video sites carry almost **no captions** (the text of what is said, timed to the video). To get text, use the YouTube mirror (automatic captions), FOSDEM's subtitle files (2025 onward), or run speech-to-text ourselves on the video files.
- Three things from the brief could **not** be found today: Jonathan Carter's "Debian Package of the Day" videos (his channel and playlists now return "not found"), a "Debian and Stuff" podcast, and any packaging streams by Sergio Durigan Junior. They are marked UNVERIFIED below.

Why this matters for the build: these sources feed the founder priorities directly — packaging done right, adding capabilities the Debian way, and security (Secure Boot, signed read-only images, A/B updates, reproducible builds, SBOM and CVE tracking).

## How to read this file

**Ratings**

| Rating | Meaning |
|---|---|
| A | Mine deeply: watch or transcribe most of it |
| B | Pick selected items |
| C | Occasional: only when a specific topic comes up |
| X | Skip (reason given) |

**How it was checked**

- Every URL below was opened on 2026-12-10 and answered, unless the line says UNVERIFIED.
- Counts come from the site itself: folder listings of the Debian archive, the PeerTube programming interface, the DebConf video team's own metadata files, and the numbers YouTube shows on each channel page. YouTube rounds its numbers.
- Caption checks: 14 sample YouTube videos were tested and all had captions (13 automatic, some also hand-made). 48 sample videos on Debian's PeerTube were tested and none had captions.

**Terms used**

| Term | Meaning in a few words |
|---|---|
| DebConf | Debian's yearly world conference |
| MiniDebConf | A small regional Debian conference, usually one weekend |
| BoF | "Birds of a feather": an open discussion session, not a lecture |
| Derivative | An OS built on top of Debian (Ubuntu, Kali, Tails, ours) |
| Package (.deb) | The file format Debian uses to install one piece of software |
| A/B update | Two copies of the OS; update the unused one, switch, fall back if it fails |
| Secure Boot | The machine starts only software signed with a trusted key |
| Reproducible build | Anyone can rebuild the software and get the exact same file |
| SBOM | "Software bill of materials": the list of everything inside the OS |
| CVE | A publicly listed security hole |
| PeerTube | Free software for running your own video site |

---

## 1. Debian's own video sites

### 1.1 The meetings archive

| Item | Finding |
|---|---|
| URL | https://meetings-archive.debian.net/pub/debian-meetings/ |
| Who runs it | The DebConf video team; the files are served by a Swedish university computer club mirror (the page footer names mirror.accum.se) |
| Years | Folders for every year from 2004 to 2026 |
| What it is | Plain folders of video files, sorted by year and then event. No search, no descriptions |
| Friendlier views | Player with search: https://debconf-video-team.pages.debian.net/videoplayer/ · Talk titles, speakers and abstracts as data files: https://salsa.debian.org/debconf-video-team/archive-meta |
| Rating | **A** (this is the master copy of everything in sections 1 and 2) |

**Events in the archive besides DebConf** (from the folder listings):

| Kind of event | Which ones are there |
|---|---|
| MiniDebConfs | See the full table in section 2 |
| Debian Reunion Hamburg | 2022 (13 talks) and 2023 (8 talks) |
| DebCamp (the work week before DebConf) | Only DebConf5 (2005) has a separate DebCamp list. Later DebCamps were not recorded as separate events |
| MiniDebCamp, bug squashing parties (BSP), DebianDay | **None found.** These are hands-on work meetings and were not recorded. The wiki pages exist (https://wiki.debian.org/BSP, https://wiki.debian.org/DebianDay) but point to no recordings |
| Team meetings | Quality-assurance meetings 2005 and 2006, Debian-Edu (schools) meetings 2006 to 2008, translation meeting 2006, m68k meeting 2008, app-installer meeting 2011 |
| Debian rooms at other conferences | FOSDEM 2006 to 2010 and 2015, LinuxTag 2005, linux.conf.au 2008 and 2015, RMLL 2008, GPN 2013 and 2015, DUCC-IT (Italy) 2010 and 2015 |
| Audio | "This Week in Debian", an audio podcast from 2010 and 2011 (23 episodes). Historical only |

**Does the archive carry subtitle files?** Almost none.

| Where | What is there |
|---|---|
| Inside the archive | A `subtitles/` folder exists only for DebConf15, MiniDebConf Barcelona 2014, MiniConf Cambridge 2016, MiniDebConf Hamburg 2018 and MiniDebConf Marseille 2019 |
| The video team's subtitle project | https://salsa.debian.org/debconf-video-team/debconfsubs holds 98 files, which is about 48 talks (each in two file formats), covering 2013 to 2020. The last change was in July 2022 |
| How subtitles are made | Volunteers, by hand: https://wiki.debian.org/Teams/DebConf/Video/Subtitles |
| Everything from 2021 on | No subtitle files at all |

So for text we must use YouTube's automatic captions or run speech-to-text on the files ourselves. The files are free to download and each talk also comes in a small "lq" (low quality) version that is quick to fetch.

### 1.2 Debian's PeerTube

| Item | Finding |
|---|---|
| URL | https://peertube.debian.social/ |
| Who runs it | The Debian Social team (Debian volunteers) |
| Size | 3,150 videos hosted on the site itself |
| Captions | None found (0 of 48 sampled) |
| Official mirror of the archive | Account "DebConf Videos": https://peertube.debian.social/accounts/debconf/video-channels — one channel per DebConf (4 to 26) and one per MiniDebConf series |
| Rating | **B**: same talks as the archive, but with titles and descriptions. A few personal channels add real packaging lessons |

**Accounts on it, largest first:**

| Account | Videos | What it is | Use for us |
|---|---|---|---|
| DebConf Videos (`debconf`) | 2,313 | The official mirror, with titles and abstracts | A |
| Debian Brasil (`debianbrazilteam`) | 427 | Brazilian community talks, 2017 to 2026; 401 are in Portuguese | C unless someone reads Portuguese |
| highvoltage (Jonathan Carter) | 120 | Only short filler clips shown between DebConf talks ("Loopy Loop"). No lessons | X |
| Dashamir Hoxha | 91 | Recorded class meetings called "CloudApps". Not checked in depth | C, UNVERIFIED depth |
| Guido Günther (`agx`), "Phosh.mobi" | 37 | Very short demos of the Phosh phone screen. Includes "Installing atomic OS updates in Phosh" and "Hide apps on immutable distros" | C |
| Debian Brasília | 23 | MiniDebConf Brasília 2023, in Portuguese | C |
| Praveen Arimbrathodiyil | 11 | **Real packaging lessons in English** (see below) | **B** |
| "Linux Renaissance" (`darth`) | 11 | User how-to videos for Debian 13: install, upgrade, NVIDIA with Secure Boot | C |
| Aryan Karamtoth | 7 | Short beginner clips: sbuild (the standard package build tool), kernel live patching | C |
| Emanuele Rocca | 3 | "Packages not using the default build flags: a taxonomy" (19 min) | B |
| Ben Hutchings | 1 | "What goes into a Debian package?" (13 min) | B |
| gregor herrmann | 1 | "dpt(1) Uploading a new upstream release" (9 min) | C |
| Andrej Shadura | 2 | "pristine-lfs: a robust replacement for pristine-tar" (25 min) | C |
| Sergio Durigan Junior | 1 | One general talk in Portuguese. No packaging streams | X |

**Best individual items on PeerTube:**

| Title | Length | URL |
|---|---|---|
| Debian Backports Tutorial: create packages suitable for stable-backports | 42 min | https://peertube.debian.social/w/82befec2-04f6-4369-8955-3b28a843fc6b |
| Update a debian node module package to new upstream version | 106 min | https://peertube.debian.social/w/fa67f177-2024-4ce8-9318-4d0e3d40cc14 |
| Advanced JavaScript Packaging Tips, Part 4: Repacking source tarball to exclude some files | 8 min | https://peertube.debian.social/w/9b7b3f58-15c9-4439-b73b-3802766b3dc4 |
| What goes into a Debian package? | 13 min | https://peertube.debian.social/w/c67f486d-4620-4851-a11f-3bb4c54494b7 |
| Packages not using the default build flags: a taxonomy | 19 min | https://peertube.debian.social/w/f1bfc5f1-6cb4-4033-b538-11c9746c1ed3 |
| dpt(1) Uploading a new upstream release | 9 min | https://peertube.debian.social/w/a767759d-485e-43e1-b714-f6e16c702f9a |
| pristine-lfs: a robust replacement for pristine-tar | 25 min | https://peertube.debian.social/w/a15d9baf-50b7-4c6c-9a49-0f8dda7ec022 |

### 1.3 video.debian.net

It is only a forwarding address. https://video.debian.net/ sends you to the meetings archive in 1.1. There is nothing separate to mine.

### 1.4 The YouTube mirror also carries the MiniDebConfs

The DebConf Videos channel (https://www.youtube.com/@DebConfVideos, 2.1K videos) is not only DebConf. Its playlist page (https://www.youtube.com/@DebConfVideos/playlists) has separate playlists for MiniDebConf Hamburg 2025 and 2026, Winterthur 2026, Campinas 2026, Maceió 2025, Toulouse 2017 and 2024, Cambridge 2023 and 2024, Berlin 2024, Belo Horizonte 2024, Santa Fe 2024, Lisbon 2023, Regensburg 2021, India 2021, Vaumarcus 2019, the 2020 online editions, and Debian Reunion Hamburg 2022 and 2023. **This is the easy way to get automatic captions for the MiniDebConf talks.** MiniDebConf Cambridge 2026 had no playlist yet on the day of the check; its files are in the archive.

---

## 2. MiniDebConf recordings: where each lives and which years exist

All paths below sit under https://meetings-archive.debian.net/pub/debian-meetings/ . "Talks" counts come from the video team's metadata where it exists, otherwise from counting files.

| City or series | Years with recordings | Talks | Folder (add to the address above) | Language |
|---|---|---|---|---|
| Cambridge, UK | 2013, 2014, 2015, 2016, 2017, 2023, 2024, 2026 | 24, 22, 19, 11, 15, 20, 16, 16 | `2013/mini-debconf-cambridge/` … `2026/MiniDebConf-Cambridge/` | English |
| Hamburg, Germany | 2018, 2019, 2025, 2026 | 18, 20, 14, 20 | `2018/miniconf-hamburg/`, `2019/miniconf-hamburg/`, `2025/MiniDebConf-Hamburg/`, `2026/MiniDebConf-Hamburg/` | English |
| Debian Reunion Hamburg | 2022, 2023 | 13, 8 | `2022/Debian-Reunion-Hamburg/`, `2023/Debian-Reunion-Hamburg/` | English |
| Berlin, Germany | 2010, 2024 | 34 files, 17 | `2010/minidebconf-berlin/`, `2024/MiniDebConf-Berlin/` | English |
| Regensburg, Germany | 2021 | 18 | `2021/MiniDebConf-Regensburg/` | English, some German |
| Toulouse, France | 2017, 2024 | 8, 17 | `2017/mini-debconf-toulouse/`, `2024/MiniDebConf-Toulouse/` | 2017 mostly French; 2024 English |
| Other France | Paris 2012, Lyon 2015, Marseille 2019 | 24 files, 11, 12 | `2012/mini-debconf-paris/`, `2015/mini-debconf-lyon/`, `2019/miniconf-marseille/` | Mixed |
| Switzerland | Vaumarcus 2019, Winterthur 2026 | 9, 20 | `2019/MiniDebConfVaumarcus/`, `2026/MiniDebConf-Winterthur/` | English |
| Lisbon, Portugal | 2023 | 12 | `2023/MiniDebConfLisboa/` | English, some Portuguese |
| Brazil | Curitiba 2017 and 2018, Belo Horizonte 2024, Maceió 2025, Campinas 2026 | 19 files, 16, 29, 28, 38 | `2017/mini-debconf-curitiba/` … `2026/MiniDebConf-Campinas/` | Portuguese, a few English |
| Brazil, Brasília 2023 | 2023 | 23 | Not in the archive. On PeerTube: https://peertube.debian.social/a/debian_bsb/video-channels | Portuguese |
| India | Mumbai 2016, India online 2021 | 5, 45 | `2016/mini-debconf-mumbai/`, `2021/MiniDebConf-India/` | English, Hindi, Malayalam, Telugu |
| India, in person 2022 to 2026 | Palakkad 2022, **Tamil Nadu 2023**, Kochi 2023, Navi Mumbai 2025, Kanpur 2026 | none found | **UNVERIFIED: no official recordings found.** Only a few talks uploaded by the speakers themselves, and promotional clips | — |
| Argentina, Santa Fe | 2024 | 7 | `2024/MiniDebConfSantaFe/` | Spanish |
| Online editions | 2020 (two), Brazil 2020 | 13, 22, 14 | `2020/MiniDebConfOnline/`, `2020/MiniDebConfOnline2-Gaming/`, `2020/MiniDebConfOnline-Brazil/` | English, Portuguese |
| Others | Barcelona 2014, Taiwan 2013, Vienna 2016, Panama 2010 | small | under their year | Mixed |

The full list of every MiniDebConf ever held (with or without recordings) is at https://wiki.debian.org/MiniDebConf . Cambridge 2018 to 2022 and 2025 have no folder; the wiki lists no Cambridge event in 2025.

**Rating: A** for Hamburg, Cambridge, Winterthur, Berlin, Toulouse 2024 and the two Reunions. These are small rooms where the people who run Debian's release, boot, security and build systems speak plainly. **C** for the non-English events.

### The most valuable MiniDebConf talks for us

**Read-only images, boot, Secure Boot**

| Talk | Event | URL |
|---|---|---|
| An introduction to immutable OS images | Hamburg 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Hamburg/hamburg2026-42-an-introduction-to-immutable-os-images.av1.webm |
| Immutable Debian systems using shim and systemd-boot | Winterthur 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Winterthur/ch2026-75-immutable-debian-systems-using-shim-and-systemd-boot.av1.webm |
| Secure Boot: security tooling and the future | Cambridge 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Cambridge/cambridge2026-18-secure-boot-security-tooling-and-the-future.av1.webm |
| Don't Fear the Secure Boot (Steve McIntyre) | Cambridge 2024 | https://meetings-archive.debian.net/pub/debian-meetings/2024/MiniDebConf-Cambridge/22-dont-fear-the-secure-boot.webm |
| Adventures in bootloading: how the SteamOS bootloader works | Cambridge 2023 | https://meetings-archive.debian.net/pub/debian-meetings/2023/MiniDebConf-Cambridge/adventures-in-bootloading.webm |
| You probably don't need Yocto, and that's fine: using Debian for embedded systems | Winterthur 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Winterthur/ch2026-84-you-probably-dont-need-yocto-and-thats-fine-using-debian-for-embedded-systems.av1.webm |
| ELBE: a Debian root filesystem builder | Hamburg 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Hamburg/hamburg2026-31-elbe-a-debian-rootfilesystem-builder.av1.webm |
| Live Images | Cambridge 2024 | https://meetings-archive.debian.net/pub/debian-meetings/2024/MiniDebConf-Cambridge/24-live-images.webm |

**Packaging and build tools**

| Talk | Event | URL |
|---|---|---|
| Using sbuild in 2025 | Hamburg 2025 | https://meetings-archive.debian.net/pub/debian-meetings/2025/MiniDebConf-Hamburg/hamburg2025-14-using-sbuild-in-2025.webm |
| Cross building (Helmut Grohne) | Toulouse 2024 | https://meetings-archive.debian.net/pub/debian-meetings/2024/MiniDebConf-Toulouse/toulouse2024-12-cross-building.webm |
| Automating Debian Packaging (Jelmer Vernooij) | Reunion Hamburg 2022 | https://meetings-archive.debian.net/pub/debian-meetings/2022/Debian-Reunion-Hamburg/debian-reunion-hamburg-2022-17-automating-debian-packaging.webm |
| A Modern Editor Experience for Debian Packaging | Hamburg 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Hamburg/hamburg2026-38-a-modern-editor-experience-for-debian-packaging.av1.webm |
| tag2upload: uploads made automatically and traceably from git (Ian Jackson) | Cambridge 2023 | https://meetings-archive.debian.net/pub/debian-meetings/2023/MiniDebConf-Cambridge/tag2upload.webm |
| Building an entire Debian derivative from Git | Hamburg 2019 | https://meetings-archive.debian.net/pub/debian-meetings/2019/miniconf-hamburg/derivative_git.webm |
| Packstation: a Git/GitLab-driven workflow for internal package repositories | Hamburg 2019 | https://meetings-archive.debian.net/pub/debian-meetings/2019/miniconf-hamburg/packstation.webm |
| Building packages on top of Debian | Regensburg 2021 | https://meetings-archive.debian.net/pub/debian-meetings/2021/MiniDebConf-Regensburg/building-packages-on-top-of-debian.webm |
| Using debusine to automate your QA | Toulouse 2024 | https://meetings-archive.debian.net/pub/debian-meetings/2024/MiniDebConf-Toulouse/toulouse2024-23-using-debusine-to-automate-your-qa.webm |
| An early review of the /usr-move | Berlin 2024 | https://meetings-archive.debian.net/pub/debian-meetings/2024/MiniDebConf-Berlin/26-an-early-review-of-the-usr-move.webm |

**Security, reproducible builds, SBOM, long-term support**

| Talk | Event | URL |
|---|---|---|
| SBOMs for Debian | Hamburg 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Hamburg/hamburg2026-40-sboms-for-debian.av1.webm |
| reproduce.debian.net: reproducing what is distributed from ftp.debian.org | Hamburg 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Hamburg/hamburg2026-37-reproducedebiannet-reproducing-what-is-distributed-from-ftpdo.av1.webm |
| Apt Transparency (Simon Josefsson) | Berlin 2024 | https://meetings-archive.debian.net/pub/debian-meetings/2024/MiniDebConf-Berlin/22-apt-transparency.webm |
| Building reproducible builds into apt with in-toto | Hamburg 2019 | https://meetings-archive.debian.net/pub/debian-meetings/2019/miniconf-hamburg/in-toto.webm |
| Long Term Support starts in unstable | Cambridge 2023 | https://meetings-archive.debian.net/pub/debian-meetings/2023/MiniDebConf-Cambridge/long-term-support-starts-in-unstable.webm |
| How LTS goes beyond LTS | Toulouse 2024 | https://meetings-archive.debian.net/pub/debian-meetings/2024/MiniDebConf-Toulouse/toulouse2024-22-how-lts-goes-beyond-lts.webm |
| Suggestions for OpenPGP Key Management in Debian | Winterthur 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Winterthur/ch2026-103-suggestions-for-openpgp-key-management-in-debian.av1.webm |
| Archive rebuilds on your desk | Cambridge 2026 | https://meetings-archive.debian.net/pub/debian-meetings/2026/MiniDebConf-Cambridge/cambridge2026-40-archive-rebuilds-on-your-desk.av1.webm |
| Meet the Release Team: trixie update | Hamburg 2025 | https://meetings-archive.debian.net/pub/debian-meetings/2025/MiniDebConf-Hamburg/hamburg2025-9-meet-the-release-team-trixie-update.webm |
| Garden Linux: a Debian-based foundation for the cloud operating system | Regensburg 2021 | https://meetings-archive.debian.net/pub/debian-meetings/2021/MiniDebConf-Regensburg/garden-linux-a-debian-based-foundation-f.webm |

The Debian wiki keeps its own short list of talks about read-only Debian images at https://wiki.debian.org/immutable .

---

## 3. Other conferences with serious Debian content (new finds)

These were not in the brief but turned out to be the strongest sources after the MiniDebConfs.

### 3.1 All Systems Go! — rating A

| Item | Finding |
|---|---|
| What | A yearly Berlin conference about the low-level parts of Linux: boot, signed images, updates, system services. This is the home of the "image-based OS" idea we are building |
| Who runs it | A community conference. Many of the developers of systemd (the program that starts and supervises everything on Debian) speak there |
| URLs | https://media.ccc.de/c/asg2026 (also `asg2023`, `asg2024`, `asg2025`) · https://www.youtube.com/@AllSystemsGo (341 videos) |
| Size | 47, 51, 43 and 45 talks for 2023 to 2026 |
| Captions | YouTube automatic captions (tested). The media.ccc.de copies are free files to download |

| Talk | Year | URL |
|---|---|---|
| Make Debian Immutable with mkosi and Nix | 2026 | https://media.ccc.de/v/all-systems-go-2026-415-make-debian-immutable-with-mkosi-and-nix |
| Immutable, Fully-Confined Debian Server Images, Even on a Raspberry Pi 3 | 2026 | https://media.ccc.de/v/all-systems-go-2026-422-immutable-fully-confined-debian-server-images-even-on-a-raspberry-pi-3 |
| The state of systemd sandboxing in Debian | 2026 | https://media.ccc.de/v/all-systems-go-2026-400-the-state-of-systemd-sandboxing-in-debian |
| Debian, empty /var/, empty /etc/ and factory reset | 2024 | https://media.ccc.de/v/all-systems-go-2024-284-debian-empty-var-empty-etc-and-factory-reset |
| Efficient RAUC Updates using composefs | 2024 | https://media.ccc.de/v/all-systems-go-2024-311-efficient-rauc-updates-using-composefs |
| Exploring RAUC: A Flexible Building Block for Image-Based Updates | 2023 | https://media.ccc.de/v/all-systems-go-2023-213-exploring-rauc-a-flexible-building-block-for-image-based-updates |
| A/B partitioning: let's talk about the dirty RW files | 2023 | https://media.ccc.de/v/all-systems-go-2023-211-a-b-partitioning-let-s-talk-about-the-dirty-rw-files |
| WIP: Sandboxing APT | 2023 | https://media.ccc.de/v/all-systems-go-2023-198-wip-sandboxing-apt |
| Unified Kernel Images (UKIs) | 2023 | https://media.ccc.de/v/all-systems-go-2023-185-unified-kernel-images-ukis- |
| From initramfs-tools to mkosi-initrd | 2025 | https://media.ccc.de/v/all-systems-go-2025-365-from-initramfs-tools-to-mkosi-initrd |

### 3.2 FOSDEM — rating A

| Item | Finding |
|---|---|
| What | Europe's largest free-software conference, every February in Brussels. Relevant rooms: Distributions, Image-Based Linux and Boot Integrity, Embedded, Containers |
| Who runs it | Volunteers |
| URLs | https://video.fosdem.org/ · schedules at https://fosdem.org/2026/schedule/ (change the year) · YouTube mirror https://www.youtube.com/@fosdemtalks (3K videos) |
| Size | About 10 to 20 talks per year that matter to us |
| Captions | **Subtitle files (.vtt) sit next to the video files for 2025 and 2026** (four tested, all present). Not for 2023 and 2024 (three tested, all missing); use the YouTube mirror for those |

| Talk | Year | URL |
|---|---|---|
| Generating immutable, A/B updatable, securely booting Debian images (Jan Kiszka, Siemens) | 2025 | https://fosdem.org/2025/schedule/event/fosdem-2025-4695-generating-immutable-a-b-updatable-securely-booting-debian-images/ |
| Fixing CVEs on Debian: almost everything you should know about it | 2025 | https://fosdem.org/2025/schedule/event/fosdem-2025-6354-fixing-cves-on-debian-almost-everything-you-should-know-about-it/ |
| A tale of several distros joining forces for a common goal: reproducible builds | 2025 | https://fosdem.org/2025/schedule/event/fosdem-2025-6479-a-tale-of-several-distros-joining-forces-for-a-common-goal-reproducible-builds/ |
| Exploring Open Source Dual A/B Update Solutions for Embedded Linux | 2025 | https://fosdem.org/2025/schedule/event/fosdem-2025-6299-exploring-open-source-dual-a-b-update-solutions-for-embedded-linux/ |
| Enabling Architectural Features in Debian: PAC and BTI on arm64 | 2025 | https://fosdem.org/2025/schedule/event/fosdem-2025-5517-enabling-architectural-features-in-debian-pac-and-bti-on-arm64/ |
| Finding Anomalies in the Debian Packaging System to Detect Supply Chain Attacks | 2025 | https://fosdem.org/2025/schedule/event/fosdem-2025-5224-finding-anomalies-in-the-debian-packaging-system-to-detect-supply-chain-attacks/ |
| ParticleOS, from Fedora to Feast: Stirring Traditional Distros into Immutable Delights | 2026 | https://fosdem.org/2026/schedule/event/DVVAV9-particle-os-from-trad-distro-to-immutable-image/ |
| sbom-cve-check: lightweight open-source CVE analysis tool for your embedded systems | 2026 | https://fosdem.org/2026/schedule/event/P3AZ7U-sbom-cve-check-analysis-tool-for-embedded-systems/ |
| 32 years of Debian: how a do-ocracy keeps evolving | 2026 | https://fosdem.org/2026/schedule/event/H3KFYZ-32_years_of_debian_how_a_do-ocracy_keeps_evolving/ |
| "Vanilla" Debian On An Industrial Embedded Device | 2024 | https://video.fosdem.org/2024/ud2120/fosdem-2024-2572--vanilla-debian-on-an-industrial-embedded-device.av1.webm |

### 3.3 The Linux Foundation channel (Embedded Linux Conference) — rating B

| Item | Finding |
|---|---|
| What | Talks from the Embedded Linux Conference and Open Source Summit. A steady line of talks on building real devices from Debian packages instead of compiling everything from source |
| Who runs it | The Linux Foundation |
| URL | https://www.youtube.com/@LinuxfoundationOrg (9.5K videos; search inside the channel for "Debian") |
| Captions | YouTube automatic captions (tested) |

| Talk | URL |
|---|---|
| Easily Generating Debian-Based Embedded Systems (Siemens) | https://www.youtube.com/watch?v=j5OqhlvZGTE |
| Yocto or Debian for Your Embedded System? Yes. | https://www.youtube.com/watch?v=FsF7qsQG4aU |
| Verified Debian Packaging at Scale (Cloudflare) | https://www.youtube.com/watch?v=SG9opNqRGUA |
| APERTIS: A Collaborative Industrial Grade Linux Construction Kit (Bosch) | https://www.youtube.com/watch?v=tnHI9fjSZ3Y |
| Debian for Embedded Systems: Best Practices (Vagrant Cascadian) | https://www.youtube.com/watch?v=vfo25WwklQ8 |
| Behind the Curtains of Making Real Consumer Devices using Debian (Collabora) | https://www.youtube.com/watch?v=JTpw-75UYZ8 |
| Debian and Yocto Project Based Long-Term Maintenance Approaches | https://www.youtube.com/watch?v=2XXP7j4Jygk |
| Building Embedded Debian and Ubuntu Systems with ELBE (Bootlin) | https://www.youtube.com/watch?v=BwHzyCGB7As |
| Isar: Build Debian-Based Products with BitBake | https://www.youtube.com/watch?v=GHHOxrtYBMc |

### 3.4 Smaller conference sources

| Source | URL | Finding | Rating |
|---|---|---|---|
| Linux Plumbers Conference | https://www.youtube.com/@LinuxPlumbersConference (1.7K videos) | Working sessions of kernel and distro engineers. Found: "Secure Boot: Getting your SHIM signed: the process and its challenges" https://www.youtube.com/watch?v=pEGBxlPl6Og and "The last step to secure reproducible distribution kernels" https://www.youtube.com/watch?v=9XEz2GMWPRA | B for Secure Boot signing |
| media.ccc.de (German hacker-event archive) | https://media.ccc.de/ | About 25 talks with Debian in the title across all events; about half in German. Good ones: "debvm: ephemeral virtual Debian machines" https://media.ccc.de/v/clt23-221-debvm-ephemeral-virtual-debian-machines and "Packaging FOSS Python applications and libraries for Debian" https://media.ccc.de/v/sps26-110867-packaging-foss-python-appli | C |
| linux.conf.au | https://www.youtube.com/@linuxconfau (522 videos) | "Automation for Debian Packaging" (Jelmer Vernooij, 45 min) https://www.youtube.com/watch?v=qs6zGDZNvZw | C |
| SCALE (Southern California Linux Expo) | https://www.youtube.com/@socallinuxexpo (1.4K videos) | A handful: "99 package problems", "PostgreSQL packaging in Debian" | C |
| TIB AV-Portal (German national science library) | https://av.tib.eu/ | Keeps conference talks with **ready-made machine transcripts you can download**. Checked one: "Debian packaging for beginners" (FOSDEM 2012) https://av.tib.eu/media/39999 . How much Debian material it holds in total: UNVERIFIED | C (a shortcut to transcripts) |

---

## 4. Individual creators and channels

### 4.1 The "Linux YouTubers": an honest read

None of these teach packaging, image building, signing or release engineering. Their Debian videos are for people who **use** Debian, not for people who **build on** it.

| Channel | URL | Size (as shown) | What the Debian content really is | Rating |
|---|---|---|---|---|
| Learn Linux TV (Jay LaCroix; "Jay LaCroix" in the brief is the same channel) | https://www.youtube.com/@LearnLinuxTV | 1.13M subscribers, 811 videos | Clear, careful user and server tutorials: installs, reviews, "12 essential setup tips", Nextcloud on Debian. Good for a new admin. Nothing on how Debian is made | C |
| Veronica Explains | https://www.youtube.com/@VeronicaExplains | 188K, 90 videos | Friendly beginner explainers. Three or four Debian videos ("Debian is 30 this year", "How to install Debian Testing") | C |
| DJ Ware (handle `@CyberGizmo`) | https://www.youtube.com/@CyberGizmo | 58.8K, 638 videos | The deepest of the group. Mostly release overviews and speed tests, but a few real internals videos | C, pick one or two |
| Chris Titus Tech | https://www.youtube.com/@ChrisTitusTech | 784K, 741 videos | Desktop set-up, distro comparisons and opinion. Debian playlist of 10, mostly seven years old | X: shallow for our purpose |
| Brodie Robertson | https://www.youtube.com/@BrodieRobertson | 126K, 2.4K videos | News commentary. Covers Debian votes and disputes ("Debian Linux Is Forcing Rust Into APT", "Debian Linux Elections Fascinate Me"). Useful to stay aware of project politics; teaches no skills | C |
| The Linux Experiment | https://www.youtube.com/@TheLinuxEXP | 434K, 1.7K videos | Desktop news and reviews. The channel's own description says "no super technical content" | X |
| Nick Janetakis | https://www.youtube.com/@NickJanetakis | 22.3K, 428 videos | Docker and developer workflow. Only small apt tips (for example "Reduce Docker Images by 20 MB by Verifying APT Packages without gnupg") | X for Debian |
| tutoriaLinux | https://www.youtube.com/@tutoriaLinux | 215K, 239 videos | Old but solid beginner sysadmin course (80-video "Linux Basics Course") and a short systemd series. Not Debian-specific | C |

Worth watching from this group, if anything:

| Title | Channel | URL |
|---|---|---|
| Linux Internals: UEFI Boot Stages using Debian 11 (28 min) | DJ Ware | https://www.youtube.com/watch?v=BBUPc0aO5lw |
| How to Find the Dependencies in Debian and derivates (16 min) | DJ Ware | https://www.youtube.com/watch?v=cwL434DhMzE |
| Get the Most Out of Debian: 12 Essential Setup Tips (47 min) | Learn Linux TV | https://www.youtube.com/watch?v=K72XJHurdUY |
| systemd on Linux 1: Intro and Unit Files (14 min) | tutoriaLinux | https://www.youtube.com/watch?v=N1vgvhiyq0E |
| Using APT keys: GPG and Third Party Keys Explained (11 min, 7 years old) | Chris Titus Tech | https://www.youtube.com/watch?v=aO8BuQITnRw |

### 4.2 Packaging teaching by Debian Developers

| Source | URL | Finding | Rating |
|---|---|---|---|
| Otto Kekäläinen: packaging-from-git series (2025, written) | https://optimizedbyotto.com/post/debian-packaging-from-git/ and https://optimizedbyotto.com/post/debian-source-package-git/ | The most current step-by-step guide to the modern way of packaging. The Debian wiki's packaging page (https://wiki.debian.org/Packaging) lists it near the top. His recorded talks are on the DebConf channel ("Merge Request based Collaboration for Debian packages" https://www.youtube.com/watch?v=82v4KKLEGeM ) | **A** |
| anarcat: "Debian Packaging 101" at the Toronto Linux user group | https://www.youtube.com/watch?v=O83rIRRJysA | 50 minutes, by a Debian Developer, start to finish. Seven years old but the basics hold. Captions available | B |
| Lucas Nussbaum's packaging tutorial | https://www.debian.org/doc/manuals/packaging-tutorial/packaging-tutorial.en.pdf | **It is a slide deck with exercises, not a video series.** Still maintained as a Debian package (version 0.30). His recorded talks are on other topics ("Automatic packaging", DebConf15; "Future of archive-wide testing", DebConf25) | A as reading |
| Gergely Nagy (algernon): "Packaging for beginners" | https://meetings-archive.debian.net/pub/debian-meetings/2013/debconf13/archival/1009_Packaging_for_beginners.ogv (also DebConf11) | Two recorded beginner workshops, 2011 and 2013. Old tools; the ideas are still right | C |
| Andreas Tille: "Live packaging workshop" | https://meetings-archive.debian.net/pub/debian-meetings/2023/DebConf23/debconf23-262-live-packaging-workshop.av1.webm · notes: https://people.debian.org/~tille/talks/20210825_packaging_workshop/ | A real package built live in front of the room (DebConf21 and DebConf23) | B |
| Praveen Arimbrathodiyil | See section 1.2 | Backports tutorial and long hands-on sessions | B |
| Jonathan Carter: "Debian Package of the Day" and "Debian package management" series | Was: the YouTube channel and two playlists linked from https://wiki.debian.org/highvoltage | **Gone today.** The channel and both playlists return "not found", his own video site (highvoltage.tv) no longer exists, and his PeerTube channel holds only filler clips. The 2018 announcement is still up: https://jonathancarter.org/2018/05/16/video-channel-updates/ | X (unavailable) |
| Sergio Durigan Junior: packaging streams | https://sergiodj.net/ | **UNVERIFIED: no streams found** on YouTube, Twitch or PeerTube. His recorded talks are DebConf talks on debug-symbol servers | X |
| Phil Hands | (DebConf only) | No talks found outside DebConf. His subject is automated testing of the Debian installer ("openqa.debian.net", DebConf21) | — |
| Steve McIntyre | Slides: https://einval.com/~steve/talks/ | No Secure Boot talk found outside Debian events. His best talk is "Don't Fear the Secure Boot" (section 2). He maintains "shim", the small signed boot loader, for Debian | A (via section 2) |

### 4.3 Companies and projects that build on Debian

"How we build and release" talks are rare. Most derivatives publish product demos, not engineering. The useful ones:

| Who | URL | What exists | Captions | Rating |
|---|---|---|---|---|
| **Apertis** (by Collabora, with Bosch): Debian for cars and industrial devices | Docs: https://www.apertis.org/architecture/ · Channel: https://www.youtube.com/@Collabora (198 videos; a "Talks" playlist of 269) | The closest relative to OneMind OS that documents itself in public. The written architecture pages cover Secure Boot, updates and rollback, the software bill of materials, long-term reproducibility and license checks. Talks listed below | YouTube automatic | **A** for the docs, B for the videos |
| **Pengutronix**: makers of RAUC, our update engine | https://www.youtube.com/@Pengutronix (53 videos) · docs https://rauc.readthedocs.io/ | Small channel, exactly on topic. Plus RAUC talks at FOSDEM and All Systems Go! | YouTube automatic (tested) | **A** |
| **Siemens, Isar and the Civil Infrastructure Platform**: Debian images for trains and power plants | https://github.com/ilbers/isar · https://gitlab.com/cip-project/cip-core/isar-cip-core | No channel of their own. Their talks are at FOSDEM, the Embedded Linux Conference and DebConf (sections 3.2 and 3.3). The FOSDEM 2025 talk is nearly our exact design | As per host | **A** (few talks, all relevant) |
| **Linutronix, ELBE**: another Debian device-image builder | https://elbe-rfs.org/ | Hamburg 2026 talk (section 2), older Embedded Linux Conference talks | As per host | B |
| **Freexian**: organises paid long-term support work for Debian and builds Debusine (a build-and-test service) | https://www.freexian.com/blog/ · https://www.youtube.com/@Freexian | The YouTube channel exists but showed no public videos. Their talks are at DebConf and MiniDebConfs ("Introducing Debusine", "How LTS goes beyond LTS"). The blog has monthly reports | — | B (blog and the MiniDebConf talks) |
| **Tails**: the privacy live system | https://tails.net/contribute/design/ · https://tails.net/contribute/release_process/ · https://tails.net/contribute/build/reproducible/ | Excellent **written** engineering: full design document, step-by-step release process, how they prove the image is reproducible. Video: "Tails: a technical overview" (DebConf15) https://meetings-archive.debian.net/pub/debian-meetings/2015/debconf15/Tails_a_technical_overview.webm | — | B (reading) |
| **Kali Linux** | https://www.kali.org/docs/development/ · free book https://kali.training/ | Docs on building a custom image and on how Kali tracks Debian. Video: "Kali Linux's Experience of a Derivative Tracking Debian Testing" (DebConf16) https://meetings-archive.debian.net/pub/debian-meetings/2016/debconf16/Kali_Linuxs_Experience_of_a_Derivative_Tracking_Debian_Testing.webm | — | B |
| **Garden Linux** (SAP's Debian-based cloud OS) | https://github.com/gardenlinux/gardenlinux | No channel found. One recorded talk (Regensburg 2021, section 2). The code is the real source | — | B (code), C (video) |
| **Valve, SteamOS and the Steam Runtime** | (MiniDebConf Cambridge) | Two honest engineering talks: the SteamOS A/B bootloader (2023) and "The Steam Runtime: using Debian to run games on Linux" (2026) | Via YouTube mirror | B |
| **Raspberry Pi OS** | https://github.com/raspberrypi/rpi-image-gen · https://github.com/RPi-Distro/pi-gen · https://www.youtube.com/@raspberrypi | The official channel is product marketing. The two build tools are public and readable | — | C (code only) |
| **Armbian** | https://docs.armbian.com/ | Build documentation only. No official engineering channel found; one 2017 conference talk (https://www.youtube.com/watch?v=jR8omP8LBYM) | — | C |
| **Proxmox** | https://www.youtube.com/@ProxmoxVE (34 videos) · https://pve.proxmox.com/wiki/Developer_Documentation | Only short "What's new in version X" clips. No talks on how they build | — | X for video |
| **TrueNAS SCALE** | https://www.youtube.com/@TrueNAS (79 videos) · https://github.com/truenas/scale-build | Product videos. The build system is public code | — | X for video |
| **VyOS** | https://www.youtube.com/@VyOSPlatform (39 videos) · https://docs.vyos.io/en/latest/contributing/build-vyos.html | Product how-tos. One written page on building the image | — | X for video |
| **Univention** | https://www.youtube.com/@UniventionGmbH (262 videos) | Product tutorials and customer-summit talks | — | X |
| **PureOS / Purism** | — | Official channel UNVERIFIED (not found). Only an old DebConf17 talk, "Laniakea: an approach at making building Debian derivatives easy"; its link to PureOS was not checked | — | X |
| **Ubuntu** | https://www.youtube.com/@UbuntuOnAir (805 videos) · https://canonical-ubuntu-packaging-guide.readthedocs-hosted.com/ | Community streams; little on Debian-style packaging. The written Ubuntu packaging guide is good and close to Debian practice | YouTube automatic | C |

**Best derivative engineering talks:**

| Talk | Who | URL |
|---|---|---|
| Generating immutable, A/B updatable, securely booting Debian images | Siemens | https://fosdem.org/2025/schedule/event/fosdem-2025-4695-generating-immutable-a-b-updatable-securely-booting-debian-images/ |
| RAUC: (R)evolution of an Update Framework (41 min) | Pengutronix | https://www.youtube.com/watch?v=L0TbGrJ5Mzc |
| From Zero to A/B: Swimming Upstream with Yocto, Barebox and RAUC (34 min) | Pengutronix | https://www.youtube.com/watch?v=CwZ5PCEwU-c |
| Delta-like Streaming of (encrypted) OTA Updates for RAUC | Pengutronix | https://archive.fosdem.org/2023/schedule/event/delta_like_ota_streaming/ |
| Bringing RAUC A/B Updates to More Linux Devices | Leon Anavi | https://archive.fosdem.org/2022/schedule/event/rauc_ab_updates/ |
| Managing build infrastructure of a Debian derivative (35 min) | Collabora, Apertis | https://www.youtube.com/watch?v=xuHKOrs_1GY |
| Creating Debian-Based Embedded Systems in the Cloud Using Debos (49 min) | Collabora | https://www.youtube.com/watch?v=57Lmv1hG9T0 |
| Open Build Service and Debian Packaging (47 min) | Collabora | https://www.youtube.com/watch?v=Nh0FoS_J_Gs |
| OSTree CLI for OS management (25 min) | Collabora | https://www.youtube.com/watch?v=B0xvrXkEwr4 |
| What's new in Apertis v2026, the distro and infrastructure for the embedded devices | Collabora | https://meetings-archive.debian.net/pub/debian-meetings/2026/DebConf26/debconf26-178-whats-new-in-apertis-v2026-the-distro-and-infrastructure-for-the-embedded-devices.av1.webm |

### 4.4 Debian Brasil (Portuguese)

| Item | Finding |
|---|---|
| URLs | https://www.youtube.com/@DebianBrasilOficial (285 videos) · https://peertube.debian.social/a/debianbrazilteam/video-channels (427 videos) |
| Who | The Brazilian Debian community, one of the most active in the world |
| What | Many packaging lessons, including a two-hour "Empacotamento de software no Debian: uma rápida introdução" https://www.youtube.com/watch?v=EwlR5ZSanng and a playlist of 18 videos from Eriberto Mota's channel |
| Captions | Automatic, in Portuguese (tested). An AI can translate the transcript |
| Rating | **C** as-is; **B** if we machine-translate the transcripts |

---

## 5. University and training courses

**Honest result: no university course on Debian or Linux distribution engineering with recorded lectures was found.** Distribution engineering is taught at Debian's own events, not in universities. The nearest things:

| Source | URL | Finding | Rating |
|---|---|---|---|
| Berkeley "Linux System Administration DeCal" (student-run course at UC Berkeley) | https://decal.ocf.berkeley.edu/ | Beginner sysadmin course taught on Debian. All labs are public; Lab 3 is "Packages and Packaging" with apt and dpkg (https://decal.ocf.berkeley.edu/labs/3/). The current term publishes slides only. Older terms (2020 to 2023, under "Archives") link some lecture recordings on YouTube; the one playlist found has just 3 videos | C |
| Debian Academy (Debian's own planned e-learning site) | https://wiki.debian.org/DebianAcademy | The wiki itself says the learning site is "presently down" | X |
| Debian's own packaging workshops | Section 4.2 | The Tille, Nagy and Praveen recordings are the closest thing to a course | B |
| Software Freedom Camp (India; mentoring programme with Debian packaging tracks) | https://camp.fsci.in/ | The site is live and shows the 2022 edition. Recorded lectures: UNVERIFIED | C |
| "Kali Linux Revealed" (free book and course by the Kali team) | https://kali.training/ | Written course. Its chapters on Debian packaging and building custom images are useful | B (reading) |

---

## 6. Podcasts and long interviews

Honest result: podcasts are the weakest category. Most Linux podcasts are news chat. Only a few episodes have a Debian Developer speaking in depth, and one conference talk usually teaches more than five podcast hours. The "Depth" column is judged from each episode's title, summary and guest; the episodes were not listened to in full.

| Show and episode | URL | Who speaks | Transcript | Depth | Rating |
|---|---|---|---|---|---|
| Open Source Security: "Detecting XZ in Debian with Otto Kekäläinen" (34 min) | https://opensourcesecurity.io/2025/2025-11-xz-debian-otto/ | A Debian Developer on how package uploads are signed and checked, and how a hidden attack could be caught | Yes, on the page | Real technical depth on supply-chain security | **B** |
| The Changelog #553: "30 years of Debian with Jonathan Carter, Debian Project Leader" | https://changelog.com/podcast/553 | The then project leader | Yes (all their transcripts: https://github.com/thechangelog/transcripts) | How Debian is governed and funded; light on engineering | B |
| FLOSS Weekly 817: "Incompatible With Reality" | https://hackaday.com/2025/01/22/floss-weekly-episode-817-incompatible-with-reality/ | Stefano Zacchiroli, former project leader, on Debian and Software Heritage (the archive of all public source code) | Linked from the page | Medium | C |
| Tech Over Tea #323: Stefano Zacchiroli (76 min) | https://www.youtube.com/watch?v=R8kBztTivNw | Same guest, longer | YouTube automatic (tested) | Medium | C |
| CoRecursive #070: "Leaving Debian" | https://corecursive.com/leaving-debian/ | Joey Hess, who wrote much of Debian's packaging tooling | Yes | History and culture; explains why the tools look the way they do | C |
| The FOSS Pod #18: "Debian Linux With Jonathan Carter" (72 min) | https://www.youtube.com/watch?v=NE9gZzAJa7M | The then project leader | YouTube automatic likely | Overview | C |
| Linux User Space 4:02: "Bits From Debian" | https://www.linuxuserspace.show/402 | Enthusiast hosts retelling Debian's history | Not checked | Light | C |
| Ubuntu Security Podcast | https://ubuntusecuritypodcast.org/ | Ubuntu's security team walking through real security fixes in packages shared with Debian. 243 episodes; the latest shown is from December 2024, so it looks paused | Episode notes; full transcripts not checked | Good for learning how a distro security team thinks | C |
| "Debian and Stuff" (Jonathan Carter and Gunnar Wolf) | — | — | — | **UNVERIFIED: could not be found** in Apple's podcast directory, in web search, or on either host's own site | — |
| Late Night Linux, Destination Linux, LINUX Unplugged | https://latenightlinux.com/ and others | News and chat between hosts | No | No in-depth Debian Developer interview could be confirmed. LINUX Unplugged 487 "The Debian Debate" exists (https://www.jupiterbroadcasting.com/show/linux-unplugged/487/); its depth was not checked | X |
| "This Week in Debian" (2010 to 2011) | https://meetings-archive.debian.net/pub/debian-meetings/2010/this-week-in-debian/ | Old audio interviews with Debian people | No | Historical | X |

A better "interview" source than any podcast is written: Raphaël Hertzog's "People behind Debian" series of long interviews with the people who run each part of the project: https://raphaelhertzog.com/tag/interview/ .

---

## 7. Ranked top 10

| # | Source | Why it is on the list | Rating |
|---|---|---|---|
| 1 | **MiniDebConf and Debian Reunion recordings** in Debian's archive (Hamburg, Cambridge, Winterthur, Berlin, Toulouse; 2018 to 2026) | Over 200 English talks by the people who run Debian's boot, release, security and build systems. 2026 alone has talks on immutable images, Secure Boot, SBOMs and embedded Debian | A |
| 2 | **All Systems Go!** | The conference for signed, read-only, image-based Linux. Has Debian-specific and RAUC-specific talks every year | A |
| 3 | **FOSDEM** (Distributions, Image-Based Linux, Embedded rooms) | Includes a Siemens talk that is nearly our exact design, plus CVE handling and reproducible builds. Ready-made subtitle files from 2025 | A |
| 4 | **Apertis by Collabora** (architecture docs first, talks second) | The one Debian derivative for devices that writes down how it does Secure Boot, updates, SBOM and long-term rebuilds | A |
| 5 | **Pengutronix RAUC talks** (own channel, FOSDEM, All Systems Go!) | The authors of our update engine explaining its design and pitfalls | A |
| 6 | **Siemens Isar and the Embedded Linux Conference "Debian for devices" talks** on the Linux Foundation channel | Ten years of practice on building products from Debian packages | B |
| 7 | **The packaging teaching set**: Otto Kekäläinen's 2025 series, anarcat's "Packaging 101", Andreas Tille's live workshops, Lucas Nussbaum's tutorial slides | The most direct route to "packaging done right" | A to B |
| 8 | **Debian PeerTube personal channels** (Praveen, Ben Hutchings, Emanuele Rocca) | Short, hands-on packaging lessons found nowhere else | B |
| 9 | **Written engineering from Tails, Kali and Garden Linux** | Real release processes and build designs from shipping derivatives | B |
| 10 | **Podcast episodes with transcripts**: Open Source Security with Otto Kekäläinen, The Changelog #553, FLOSS Weekly 817 | Easy text to mine; good on supply-chain security and on how Debian decides things | B to C |

Skip list: Chris Titus Tech, The Linux Experiment, Nick Janetakis (for Debian), and the official Proxmox, TrueNAS, VyOS and Univention channels. They are fine at what they do, but they do not teach building an OS on Debian.

---

## 8. What a Debian expert must also read (not video)

Video gives the "why" and the war stories. The rules and the exact commands live in these documents. A team that only watches talks will not be expert.

| Document | URL | What it is, in one line |
|---|---|---|
| Debian Policy Manual | https://www.debian.org/doc/debian-policy/ | The rulebook every package must follow. The single most important text |
| Developer's Reference | https://www.debian.org/doc/manuals/developers-reference/ | Best practices and procedures for people who maintain packages |
| Guide for Debian Maintainers (debmake-doc) | https://www.debian.org/doc/manuals/debmake-doc/ | The current step-by-step packaging guide |
| New Maintainers' Guide | https://www.debian.org/doc/manuals/maint-guide/ | The older guide; superseded by the one above, still good on fundamentals |
| Packaging tutorial (Lucas Nussbaum) | https://www.debian.org/doc/manuals/packaging-tutorial/packaging-tutorial.en.pdf | Slides with exercises; the fastest first pass |
| The Debian Administrator's Handbook | https://debian-handbook.info/ | Free book on running Debian systems, by two Debian Developers |
| Debian Reference | https://www.debian.org/doc/manuals/debian-reference/ | Dense guide to how a Debian system fits together |
| Debian wiki team pages | https://wiki.debian.org/Teams | Each team's working notes. Start with https://wiki.debian.org/SecureBoot , https://wiki.debian.org/ReproducibleBuilds , https://wiki.debian.org/immutable and https://wiki.debian.org/Packaging |
| LWN.net | https://lwn.net/ (conference write-ups: https://lwn.net/Archives/ConferenceIndex/ ) | The best technical journalism on Linux and Debian. Written summaries of many DebConf talks, for example "Understanding Debian's security processes" https://lwn.net/Articles/1030669/ and "Lessons learned as the Debian Project Leader" https://lwn.net/Articles/1093381/ |
| Debian security tracker | https://security-tracker.debian.org/tracker/ | The live list of every known security hole and its status in each Debian release. The data source for our CVE tracking |
| Reproducible Builds documentation | https://reproducible-builds.org/docs/ | How to make builds repeatable, and why each rule exists |
| snapshot.debian.org | https://snapshot.debian.org/ | The time machine of every past Debian package; what our reproducible builds pin against |
| Debian Enhancement Proposals | https://dep-team.pages.debian.net/ | Design documents for changes to how Debian packaging works |
| Release notes for Debian 13 | https://www.debian.org/releases/trixie/release-notes/ | What changed in our base release |
| debian-devel-announce mailing list | https://lists.debian.org/debian-devel-announce/ | Low-volume official announcements of changes that affect all packagers |
| Planet Debian and Bits from Debian | https://planet.debian.org/ and https://bits.debian.org/ | Developers' own blogs and the project's news |
| RAUC documentation | https://rauc.readthedocs.io/ | Not Debian, but the manual for our update engine |
| Apertis architecture pages | https://www.apertis.org/architecture/ | How a shipping Debian-for-devices OS designed the same parts we are building |

---

## 9. Practical notes for mining these sources

- **Fastest text:** FOSDEM 2025 and 2026 subtitle files, then YouTube automatic captions for everything on the DebConf Videos, All Systems Go!, Linux Foundation, Collabora and Pengutronix channels.
- **MiniDebConf Cambridge 2026** is in the archive but had no YouTube playlist yet. Those 16 talks need our own speech-to-text for now.
- **Talk lists as data:** the video team's metadata (https://salsa.debian.org/debconf-video-team/archive-meta) has one file per event with titles, speakers, abstracts and file names. It can be ranked the same way as the DebConf list. Cambridge 2026 was not in it yet.
- **Non-English material** (Brazil, India, Santa Fe, Toulouse 2017) is large. It is worth machine translation only for the Brazilian packaging lessons.

## 10. Things that could not be verified

| Item | Status |
|---|---|
| "Debian and Stuff" podcast | Not found anywhere |
| Jonathan Carter's "Debian Package of the Day" videos | Announced in 2018; channel and playlists return "not found" today |
| Sergio Durigan Junior's packaging streams | Not found |
| Official recordings of the in-person India MiniDebConfs (Tamil Nadu 2023 and others) | Not found |
| An official Purism / PureOS video channel | Not found |
| An official Armbian engineering channel | Not found |
| How much Debian material the TIB AV-Portal holds | One item checked only |
| Recorded lectures from Software Freedom Camp | Not checked |
| Depth of Late Night Linux, Destination Linux and LINUX Unplugged Debian episodes | Not checked; no Debian Developer interview confirmed |
| Depth of the 91 "CloudApps" class recordings on Debian's PeerTube | Not checked |
