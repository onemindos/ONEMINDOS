# How other Debian-based systems are built, and what OneMind OS should copy

Build step: base-OS decision D-007 (Debian 13 ships), the image work in `os/`, and the "Debian native first" rule.
Not legal advice. Licence notes are for orientation only; get a lawyer before shipping a commercial product.

## The short answer

- OneMind OS is a **Debian derivative**: a system built from Debian's packages with our own parts on top.
  Debian publishes rules for that (below). Following them is cheap and protects our name and our users.
- Every successful derivative does the same three things: (1) take Debian's packages unchanged, (2) put its own
  additions in a **separate apt repository** (apt = Debian's package installer; a repository = a signed
  online folder of packages), (3) keep changes to Debian's own packages as few as possible.
- The best-matching examples for us are **Proxmox VE** (appliance on Debian 13), **Raspberry Pi OS** (own repo
  for hardware), **Endless OS** (read-only root, offline-first), **Vanilla OS ABRoot** (A/B root, same idea as
  our RAUC) and **Tails** (tight, audited, upgrade-by-small-delta).
- **Debian itself says what it wants from us** (section 4). We already do some of it (pinned snapshots,
  firmware list with licences). The gaps: a vendor identity file, a package-version suffix rule, and a
  rule for giving fixes back. I found no `dpkg` origins file in `os/rootfs` or `deploy/` (UNVERIFIED: it may
  live somewhere I did not search).

Terms used: **derivative** = a distribution built from Debian. **Origins file** = a small file telling Debian's
tools "this system's vendor is X, parent is Debian". **Pinning** = telling apt which repository wins when two
offer the same package. **Immutable / read-only root** = the system files cannot be changed while running; updates
replace whole copies. **A/B update** = two system copies; update the idle one, reboot into it, roll back if it fails.

## 1. The systems studied

Sources are cited per row. "Checked" means I read the page; anything else is marked UNVERIFIED.

| System | Base and how it tracks Debian | Own packages | Image / installer | Update model | Hardware and firmware | Licence stance |
|---|---|---|---|---|---|---|
| **Raspberry Pi OS** | Debian stable, staggered about a year behind; supports "over 69,000 Debian packages". 64-bit uses Debian's own repos; 32-bit uses the Raspbian repo. ([docs](https://www.raspberrypi.com/documentation/computers/os.html)) | Own repo `archive.raspberrypi.com/debian/` with `rpd-*` desktop packages | Raspberry Pi Imager; major upgrades are a **clean reinstall**, not in-place | `apt full-upgrade` (they say plain upgrade is not enough because dependencies change more often than Debian's) | Firmware via `raspi-firmware` (in Debian 13, section non-free-firmware, checked with the index); `rpi-update` for testers only | Pragmatic: closed Pi firmware included |
| **Proxmox VE 9** | Debian 13 trixie; Debian repos required alongside Proxmox's ([wiki](https://pve.proxmox.com/wiki/Package_Repositories)) | Own enterprise (paid key) and no-subscription repos, plus test and debug-symbol repos | Own installer ISO | apt, from the enterprise or free repo | `non-free-firmware` enabled by default on new installs for microcode; `pve-firmware` preinstalled | Pragmatic; AGPL software, paid support model |
| **Kali** | Debian **testing**, packages "generally imported as-is"; newer ones from unstable/experimental when needed ([policy](https://www.kali.org/docs/policy/kali-linux-relationship-with-debian/)) | Own security tools; forks kept "to a minimum", each fork has a `debian` branch so Debian updates merge cleanly; plans to give packages to Debian | ISOs, ARM images, NetHunter | Rolling | Many ARM devices | Mostly free; follows Debian Policy |
| **Tails** | Debian **stable**; kernel from unstable/backports for hardware ([design](https://tails.net/contribute/design/)) | A few patched packages (e.g. a patched `flatpak`), Tor tracks latest stable | Debian **live-build** with files copied in (`chroot_local-includes`) and build hooks (`chroot_local-hooks`) | **Incremental upgrades**: only what changed, via its own Upgrader; bugfix releases between majors | Non-free firmware included "when no free alternative exists" | Pragmatic on firmware |
| **Pop!_OS** | **Ubuntu**, release cycle follows Ubuntu's ([wiki](https://en.wikipedia.org/wiki/Pop!_OS)) | Own repos beside Ubuntu's | Separate ISOs: no proprietary video driver, NVIDIA driver, Raspberry Pi 4 | apt; a **recovery partition** can "refresh" the OS and keep user files | NVIDIA handled by shipping a second ISO | Pragmatic |
| **Linux Mint / LMDE** | Ubuntu editions plus **LMDE** (Debian Stable base) built to give the same look and feel on Debian ([wiki](https://en.wikipedia.org/wiki/Linux_Mint)) | Own repositories on both editions | Live ISO installer | apt; LMDE 1 was semi-rolling, later fixed point releases | Installer offers third-party proprietary drivers/codecs | Pragmatic |
| **Armbian** | Debian or Ubuntu userspace plus board support ([docs](https://docs.armbian.com/)) | Own repo with per-board kernels | A build framework that assembles whole images from source | Stabilized-point track and rolling track; daily upgrade tests on key hardware | Board tiers: Platinum / Standard / Community with a named maintainer | Pragmatic |
| **PureOS** | Merges Debian **testing**; FSF-endorsed ([wiki](https://en.wikipedia.org/wiki/PureOS)) | Repo `repo.pureos.net` | Live ISO | Hybrid of point and rolling | Purism's own Librem hardware, free-only | **Free-only** (no closed firmware) |
| **Endless OS** | Debian derivative; read-only root with **OSTree**, apps via **Flatpak** ([wiki](https://en.wikipedia.org/wiki/Endless_OS)) | Publishes its forks on GitHub, sends patches upstream | Own images, sold on own hardware | Whole-tree OSTree updates, Flatpak apps updated apart | Reference hardware; offline-friendly bundled content (a review says so; detail UNVERIFIED) | Free software, nonprofit since 2020 |
| **Vanilla OS** | Debian-based per its tooling (apt, dpkg); the project page does not say so outright, so base version UNVERIFIED ([ABRoot](https://github.com/Vanilla-OS/ABRoot)) | Users add packages via ABRoot's own package layer on top of the default image | OCI-image based | **ABRoot**: two root partitions (current / future), switch on reboot, failed update leaves the old state; `rebase` and `rollback` | Not studied | Not studied |
| **deepin** | Formerly Ubuntu and Debian based; Qt-based DDE desktop ([wiki](https://en.wikipedia.org/wiki/Deepin)) | Own desktop packages; openSUSE dropped DDE in May 2025 over a packaging policy breach, and Fedora's FESCo voted in May 2026 to remove it for neglected packages (per Wikipedia) | Live ISO | apt | Not studied | Mostly GPL, mixes proprietary apps. A warning about how packaging trust is lost |
| **MX Linux / antiX** | Debian Stable 13 trixie, plus antiX components ([wiki](https://en.wikipedia.org/wiki/MX_Linux)) | MX community repo; optional **AHS** repo with newer kernels | **MX Snapshot** turns a running system into a bootable ISO; live USB persistence | apt; kernel follows Debian 6.12 LTS | Built for **old machines** (light boot), AHS adds newer-hardware firmware | Pragmatic |
| **Devuan** | Debian release-for-release (Devuan 6 on trixie); forked for init freedom ([wiki](https://en.wikipedia.org/wiki/Devuan)) | Own repo mirrors Debian; a tool (**amprolla**) merges Debian packages with Devuan overrides | ISOs | apt | Not studied | Free |
| **SteamOS 1 and 2** | Debian 7 and 8. SteamOS 3 left Debian for Arch because Debian ships core updates in large batches and Valve wanted faster hardware fixes ([wiki](https://en.wikipedia.org/wiki/SteamOS)) | n/a | n/a | SteamOS 3: read-only root, Flatpak | Handheld hardware | Pragmatic |

Debian's own image work (what I could confirm):

| Item | What the source says |
|---|---|
| Debian image builders | The cloud-images comparison page lists **FAI** for KVM, AWS, Azure and GCP, "openstack-debian-images and FAI" for OpenStack, and bootstrap-vz for Oracle ([wiki](https://wiki.debian.org/Cloud/SystemsComparison)). It says nothing on mkosi. A Debian wiki page on mkosi returned 404, so "Debian's mkosi images" are **UNVERIFIED** beyond the fact that `mkosi` is packaged. |
| Pure Blends | A Blend is "a subset of Debian that is configured to support a particular target group out-of-the-box". Built from **metapackages** (packages that contain only dependencies) with the blends-dev framework; examples: Debian Med, Science, Edu, Junior, GIS ([wiki](https://wiki.debian.org/DebianPureBlends)). That page is dated; check current practice before relying on it. |
| Derivatives census | An inactive wiki list of derivatives ([census](https://wiki.debian.org/Derivatives/Census)). It does not list Pop!_OS, Vanilla OS, MX or antiX. |

Debian 13 tools OneMind can use (checked in the index; all section `main` unless stated):

| Package | Version | What it is | Licence (from Debian copyright file) |
|---|---|---|---|
| `mmdebstrap` | 1.5.7-1+deb13u1 | builds a minimal Debian tree. Our Containerfile already uses it | not fetched, UNVERIFIED |
| `debootstrap` | 1.0.141 | older tool for the same job | not fetched, UNVERIFIED |
| `live-build` | 1:20250505+deb13u1 | Tails' tool for bootable live images | GPL-3+ |
| `mkosi` | 25.3-7 | "build Bespoke OS Images" (systemd project) | LGPL-2.1+ |
| `debos` | 1.1.5-1+deb13u1 | Debian OS builder for devices | not fetched, UNVERIFIED |
| `simple-cdd` | 0.6.9 | custom installer CDs with preset package lists | not fetched, UNVERIFIED |
| `reprepro` | 5.4.6+really5.3.2-1+deb13u1 | makes our own apt repository | not fetched, UNVERIFIED |
| `rauc` | 1.13-3+deb13u1 | A/B updater; **our image builds its own RAUC 1.15.2 from a pinned commit** (`os/rootfs/Containerfile`) | LGPL-2.1+ (one build helper file GPL-3+) |
| `ostree` | 2025.2-1 | whole-tree updates (Endless OS) | mixed: LGPL-2+/2.1+ mainly, a few BSD/MIT-variant files |
| `flatpak` | 1.16.6-1~deb13u3 | sandboxed apps | LGPL-2+/2.1+ (one header under bzip2 licence) |
| `systemd-repart` | 257.13-1~deb13u1 | grows and creates partitions at first boot | not fetched, UNVERIFIED |
| `fwupd` | 2.0.20-1~deb13u1 | firmware updates for devices | not fetched, UNVERIFIED |
| `raspi-firmware` | 1.20240424+ds-6 | Pi GPU firmware | **non-free-firmware** (not free) |
| `firmware-linux` | 20250410-2 | closed driver firmware metapackage | **non-free-firmware** (not free) |

Not in Debian 13: `bootc` (the index has no package of that name; confirmed by an exact-name query, 0 rows). Vanilla OS's ABRoot is also not
a Debian package (I did not query it by name, so treat as UNVERIFIED).

## 2. What our image already does (read from the repo)

| Pattern | Evidence in repo |
|---|---|
| Tree built from Debian with `mmdebstrap` against a **pinned dated snapshot** | `os/rootfs/Containerfile` lines 19 to 35, `mkbase.sh` |
| Closed firmware kept in its own list, each package must have a licence row, and a **fully open build** (`FIRMWARE=no`) fails if any slips in | `os/rootfs/firmware/README.md`, `licences.txt` |
| A/B update with RAUC, per-board boot route (Raspberry Pi uses `tryboot`) | `os/boards/rpi5/board.yaml`, `os/rauc/` |
| Boards: x86 EFI, arm64 EFI, Raspberry Pi 5, Jetson, cloud, Proxmox, VM | `os/boards/` |
| Security-only automatic updates | `deploy/README.md` (unattended-upgrades limited to Debian-Security) |

So we are already closer to Proxmox/Armbian than to a "Debian with a theme". The patterns below fill the gaps.

## 3. Patterns for OneMind (take / adapt / avoid)

| # | Pattern | Who does it | Verdict | Why for OneMind |
|---|---|---|---|---|
| 1 | Take Debian packages unchanged; put our additions in **one separate signed apt repo** | Raspberry Pi OS, Proxmox, Kali, Devuan | **Take** | Debian asks for exactly this. Keeps upgrades simple and makes it obvious what is ours. Use `reprepro` (checked) or equivalent, offline-mirrorable. |
| 2 | Keep forks of Debian packages to the minimum, each as a `debian` branch that merges Debian updates | Kali | **Take** | Our RAUC 1.15.2 is already a fork-like exception. Record why in a list of "packages we replaced" and retire each when Debian catches up. |
| 3 | Pin to a dated Debian snapshot, update on a schedule we choose | (ours); Tails builds from a snapshot-like state (UNVERIFIED) | **Take (already done)** | Gives repeatable builds and an offline mirror story. |
| 4 | Whole-system A/B updates with rollback | Vanilla OS ABRoot, Endless OS (OSTree), SteamOS 3 | **Take (already done)** | We use RAUC. ABRoot proves the idea works on Debian; OSTree is an alternative we do not need to switch to. |
| 5 | Add software **on top** of a read-only base without touching it (layer / sysext / Flatpak) | Vanilla OS package layer, Endless OS Flatpak, Tails | **Adapt** | We already have k3s apps and a sysext hook in the Containerfile. Define one rule: system parts via image, apps via the app system, never `apt install` on a running box. |
| 6 | In-place `apt full-upgrade` between Debian majors | Raspberry Pi OS says do a clean install | **Avoid** | With an A/B image, a Debian major jump is just a new image. Never offer in-place major upgrades. |
| 7 | Small incremental upgrades (send only what changed) | Tails | **Adapt** | Helps users on slow or radio links. RAUC supports adaptive delta updates in newer versions (UNVERIFIED for 1.15.2). Check before promising. |
| 8 | Recovery partition that "refreshes" the OS and keeps user files | Pop!_OS | **Take** | Matches our recovery kit and whole-box restore work. Keep user data on its own partition. |
| 9 | Board support tiers with a named maintainer per board | Armbian | **Take** | Our board list is long (x86, Pi 5, Jetson, cloud). Label each board Supported / Best-effort / Community so promises match capacity. |
| 10 | Remaster a running system into a bootable image | MX Snapshot | **Adapt** | Useful as "make my box into an installer for a friend's box", but only if secrets and keys are excluded by design. |
| 11 | Old-hardware edition (light boot, no heavy desktop) | MX Linux / antiX | **Adapt** | Doomsday-ready means old laptops. A small "headless node" profile is enough; do not build a second desktop. |
| 12 | Package a theme or purpose as **metapackages** (packages that only depend on others), like Debian Pure Blends | Debian Pure Blends | **Adapt** | Good fit for "kits" (radio, maps, AI, robotics catalog): one metapackage per kit. Watch the known weakness: a missing dependency breaks the whole kit. |
| 13 | Closed firmware as a visible, optional layer plus a free-only build | PureOS (free-only), Proxmox/Raspberry Pi OS (pragmatic) | **Take (already done)** | Our `FIRMWARE=yes/no` split serves both sovereignty and real hardware. Publish the licence list with each release. |
| 14 | Ship a second image for hardware that needs closed drivers | Pop!_OS (NVIDIA ISO) | **Take (already done)** | We have `x86_64-efi-nvidia`. Keep the licence flag on that image visible. |
| 15 | Track Debian testing/unstable for freshness | Kali, PureOS | **Avoid** | We chose Debian 13 stable. SteamOS left Debian because of slow batches, so for hardware that needs newer kernels use **backports** (the index has a `trixie-backports` suite) for the kernel only, as Tails does. |
| 16 | A paid "enterprise" repo vs free repo | Proxmox | **Avoid for now** | Conflicts with the sovereign rule (no outside account). If we ever fund work this way, keep the free repo fully usable offline. |
| 17 | Bundling third-party proprietary apps into the base | deepin | **Avoid** | deepin lost trust with other distributions over packaging policy (Wikipedia). Keep proprietary software out of the base; a user can add it. |

## 4. Debian's own guidance for derivatives

Source: [wiki.debian.org/Derivatives/Guidelines](https://wiki.debian.org/Derivatives/Guidelines) (fetched and summarized). Debian lists these asks:

| Debian asks | What it means | OneMind to do |
|---|---|---|
| **Set your vendor.** Install a file in `/etc/dpkg/origins/`, point `/etc/dpkg/origins/default` at it, set `Parent: Debian` (see `deb-origin(5)`, `dpkg-vendor(1)`) | Debian's tools can tell we are not plain Debian | Add `onemind` origins file in the image. Not found in `os/rootfs` or `deploy/` (UNVERIFIED). Cheap, do it. |
| **Version suffix on rebuilt packages** so they are not confused with Debian's incompatible originals | Never ship a changed package under Debian's exact version | Use a suffix such as `+onemind1` (my suggestion; the page names no format). Applies to our RAUC and any fork. |
| **Change the maintainer fields** on modified source packages: old one moves to `XSBC-Original-Maintainer`, a new `Maintainer` is added | Credits Debian, stops bug mail going to the wrong people | Put in the packaging checklist. |
| **Keep original signatures** on unmodified copied source packages | Do not re-sign other people's work | Mirror, never re-sign. |
| **Give back**: forward bugs and patches to Debian after checking they also hit plain Debian; use usertags like `origin-<distro>` and `patch-<distro>` | Debian wants our fixes | Add a "send upstream" step to the bug loop (live-bug issue to fix to Debian bug report). Our learning: this is the pattern Kali uses. |
| **Redirect bug reports** to our own tracker if we rebuild everything, change core libraries or change configs that affect other packages; adding or changing only leaf packages may redirect just those (use the `Bugs:` field in the origins file or source `debian/control`) | Users must not spam Debian with our bugs | Since we change core pieces (image, RAUC, boot), set `Bugs:` in our origins file. Note `reportbug` supports only email and debbugs. |
| **Do not call it Debian**; Debian's trademark policy bars businesses from using "Debian" in their business name or domain; logo use restricted; change visible Debian references (`/etc/issue`, os-release, boot theme, `desktop-base` artwork) | Name and branding | Check boot screens, os-release and installer text for stray "Debian" branding. UNVERIFIED which ones remain. Say "built on Debian 13" in text only. |
| **Popularity contest (popcon)**: keep it opt-in, unique random host IDs, do not just redirect to somewhere else; Debian may ask big derivatives to turn it off | Counting installs | Keep popcon **off** (offline, no outside account). |
| **Repositories**: use Debian's mirrors for unmodified packages; host a separate repo for our own; make **own keyring packages** instead of patching Debian's; move old suites to an archive; Lintian can be customized per vendor | Hygiene | Matches pattern 1. Our offline mirror counts as a mirror of Debian: keep Debian's signatures intact. |
| **Tell people your relationship to Debian** on your About page | Honesty | Add a short "Built on Debian 13" page and a thank-you list. |
| **Donate / help** | Welcome | Optional; consider once there is a release. |

Checklist to be a good derivative: (1) origins file with `Parent: Debian` and `Bugs:`; (2) `+onemindN` suffix rule;
(3) one list of replaced packages with an owner and a retire date; (4) Debian signatures untouched in mirrors;
(5) branding sweep; (6) popcon off; (7) a step that forwards patches to Debian.

## 5. Licence view of the patterns

- Debian's `main` section means free by Debian's rules. `non-free-firmware` packages (`raspi-firmware`, `firmware-linux`)
  are not free; they stay behind the `FIRMWARE=yes` switch, already implemented.
- The build tools above are LGPL or GPL. Using them to build an image does not make the image GPL, but shipping **their code inside the image**
  (RAUC, OSTree, Flatpak are LGPL) means we owe source and the right to replace them. Debian already provides source for Debian copies; for our own RAUC build we must offer our pinned source.
- Every GPL-3 and AGPL part needs a note in the release licence list. Debsources (the website) is AGPLv3+, which concerns that site, not the packages.
- Tails, Proxmox and Pi OS ship closed firmware; PureOS does not. We keep the choice with the user.

## 6. What I could not confirm

- Tails' use of snapshots, Kali's package-sync tool name, Pop!_OS's and Armbian's apt repo details (no primary page returned them).
- Vanilla OS's exact Debian base and Debian's own mkosi image plans (a page returned 404).
- Licences for packages marked "not fetched". Run the same lookup (`metadata.ftp-master.debian.org/changelogs/main/<letter>/<source>/stable_copyright`) before recommending them.
- RAUC delta/streaming features in our pinned 1.15.2.
- Whether the repo already ships `/etc/dpkg/origins` or an os-release with `ID_LIKE=debian`.
