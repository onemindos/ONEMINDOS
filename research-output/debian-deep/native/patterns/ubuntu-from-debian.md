# How Ubuntu is built from Debian, and what OneMind OS can take

Research only, written 2026-12-07. Nothing here is decided or built. Tied to D-007 (Debian 13 is the shipping base), the Debian-native-first rule, and the sovereign rule. Licence notes are not legal advice.

## The answer first
Ubuntu is not a separate operating system written from scratch. Canonical (Ubuntu's company) takes Debian's packages every six months, adds its own choices on top, tests the result as one product, and sells support. OneMind is doing the same thing with a different "top layer": Debian underneath, our own image, updates, desktop and AI on top. Ubuntu is therefore the best worked example of what a Debian derivative has to build around Debian to become a product.

The seven things Ubuntu builds around Debian, and what each means for us:

| Ubuntu builds... | Plain meaning | OneMind should... |
|---|---|---|
| A package-import pipeline | Debian's work flows in automatically | Take: we use Debian packages as they are, from a pinned snapshot |
| Seeds and metapackages | One short list says what a product contains | Take: our kit manifests are the same idea |
| An image factory | Scripts that turn the lists into ISOs and cloud images | Already built (our own image build) |
| A hardware kernel track | Newer kernels reach old releases | Adapt: optional Debian backports kernel track |
| Staged updates | Updates reach 10% of machines first, then more | Adapt: we have rings; add a percentage inside the live ring later |
| Snaps and Ubuntu Pro | Canonical's app format and paid support | Avoid: not sovereign |
| Telemetry and certified hardware | Learn what people use; bless specific machines | Adapt without the spying: opt-in, local, our own certified list |

## Terms (one line each)
- **Package:** a bundle of software plus instructions to install it (a `.deb` file). **apt** is the tool that installs packages and their dependencies.
- **Archive / suite:** the online store of packages. Debian suites: stable (trixie, Debian 13), testing (forky), unstable (sid), plus trixie-backports.
- **Derivative:** a distribution built on another one. Debian's wiki calls this a loose term for distributions that reuse or rebuild most Debian packages and add their own (Debian wiki, Derivatives).
- **Delta:** the difference between Ubuntu's version of a package and Debian's.
- **Seed:** a text file listing the packages one kind of system should contain. **Germinate** expands a seed into the full list including dependencies.
- **Metapackage:** an empty package whose only job is to depend on other packages, so installing it installs the whole set.
- **Snap:** Canonical's app bundle format, run through `snapd`, with the store controlled by Canonical.

## 1. Importing packages from Debian
- **What it is:** Ubuntu's archive is filled mostly by copying Debian unstable. A **sync** copies a Debian package as is, used when Ubuntu has no changes to it. A **merge** is done by hand when Ubuntu carries a delta: someone re-applies Ubuntu's changes on top of the new Debian version. Source: Ubuntu "Merges & syncs" documentation.
- **Debian Import Freeze:** automatic syncing runs from the day the archive opens for a new release until the Debian Import Freeze; after it, a sync or merge needs an explicit freeze exception from the release team (same source).
- **Why Ubuntu does this:** a small team cannot maintain tens of thousands of packages. It keeps the delta small and lets Debian do the work.
- **Take:** the lesson is "keep your delta small". OneMind already does this: the image is Debian packages from a pinned snapshot (`os/versions.lock.yaml`) plus our own layer under `os/rootfs/layers/`. Every package we patch ourselves is a merge job forever, so a patch should be the last resort and each one should be listed.
- **Adapt:** Ubuntu merges from unstable (always moving). We follow stable (trixie) plus security, which is calmer and is what a read-only box wants. The Debian 14 migration plan (`docs/learning/debian-14-migration.md`) is our equivalent of the "new release cycle".
- **Avoid:** forking a Debian package to change behaviour when a config file or a systemd drop-in would do.

## 2. Components: main, restricted, universe, multiverse versus Debian's main, contrib, non-free
| Ubuntu | Meaning (Ubuntu package archive docs) | Closest Debian |
|---|---|---|
| main | Core software Canonical maintains and secures | main (but Debian has no company promise) |
| universe | Community-maintained free software | also main |
| restricted | Proprietary drivers for devices | non-free / non-free-firmware |
| multiverse | Software that is not free | non-free and contrib |

- **Key difference:** Ubuntu splits by who promises to maintain a package (Canonical or the community). Debian splits by licence (free, free-but-needs-non-free, not free). Debian trixie also has `non-free-firmware` as its own section, so the common "I need firmware to boot" case is separate from non-free apps.
- **Take:** Debian's licence split is the better fit for a sovereign product, because the section name already answers the licence question. Our `licence-gate.py` (`os/update/`) fails the image build if a package comes from non-free or contrib or carries a non-open licence, which is the same rule enforced by code.
- **Adapt:** add a "support promise" label for ourselves, not for Debian: which packages OneMind promises to keep patched (the base image) versus packages that arrive through the Market (the owner's risk). This is Ubuntu's main/universe idea applied to our own kits.
- **Real example for us (checked in the index):** `firmware-linux`, `intel-microcode`, `amd64-microcode`, `firmware-amd-graphics` and `raspi-firmware` are all `non-free-firmware`; `nvidia-driver` and `nvidia-kernel-dkms` are `non-free`; `nvidia-open-kernel-dkms` is `contrib`. Firmware blobs are the one place a working box usually needs non-free; they should be listed on purpose, not by accident.

## 3. Seeds, germinate, metapackages and tasks
- **What it is:** seeds are text files, one per kind of system, kept per release; the `platform` collection holds the basics (`required`, `minimal`, `boot`) and each flavour has its own. A STRUCTURE file says which seed inherits from which. Germinate expands a seed to the full dependency-closed list. A `<flavor>-meta` source package turns seeds into metapackages such as `ubuntu-desktop` and `ubuntu-server`; the metapackage's dependencies also stop `apt autoremove` from deleting the selection. Source: Ubuntu "Seeds" documentation.
- **Debian's own version:** Debian has "tasks" (`task-gnome-desktop` 3.81, `task-ssh-server` 3.81, both main) (UNVERIFIED how they are built), and `germinate` itself is in Debian (2.46, main, GPL-2+). So we do not need Ubuntu's tool; Debian ships it.
- **Why Ubuntu does it:** one reviewed list drives the ISO, the metapackage, the offline install pool and even which packages Canonical promises to support.
- **Take:** this is the pattern with the most value. Our kit manifests (D-041: a Space holds apps, widgets and kits) should be the single source that says which packages each kit needs. From one manifest we can derive: the image package list (`os/rootfs/packages/debian-common.txt` today is a hand-kept list), the offline pack, the licence report and the size budget.
- **Adapt:** keep inheritance (base, then desktop, then robotics, then AI) but write it as plain YAML in our repo, and generate real Debian metapackages only if we ever run our own apt repository. Our own apt repository would be done with `reprepro` (5.4.6, main) or `aptly` (1.6.1, main), both in the index; not needed before 1.0.
- **Avoid:** copying Launchpad. The seed idea is text files in git; the hosted build service is not required.

## 4. How images are produced (livecd-rootfs)
- **What it is:** `livecd-rootfs` runs germinate on a flavour's seeds, then picks packages and snaps for each image part. Desktop ISOs are built in layers (`minimal`, `standard`, `live`); cloud and WSL images are single-part. Source: Ubuntu "Seeds" documentation. `livecd-rootfs` is not in Debian 13 (index: not in trixie, backports or forky), so it is Ubuntu's own tool.
- **Debian equivalents in the index:** `debootstrap` 1.0.141 (Expat/MIT), `mmdebstrap` 1.5.7, `live-build` (GPL-3+), `debos` 1.1.5, `fai-client` 6.4.3. All main.
- **OneMind today:** our own build (`os/assemble`, `os/rootfs/Containerfile`, `make image`), a read-only image assembled in layers, with a reproducibility check (`os/rootfs/repro-check.sh`). Debian-native first says: if we ever replace our scripts, use `mmdebstrap` or `debos`, not a new tool.
- **Take:** layers and "one build, many board outputs" (x86_64-efi, arm64, rpi5, jetson, cloud under `os/boards/`). We already have it.
- **Avoid:** the single big ISO installer as the main route. A box ships as a signed image, then updates.

## 5. Release cadence, LTS, ESM and Ubuntu Pro
- **Facts (ubuntu.com/about/release-cycle):** a release every six months; interim releases get 9 months; an LTS (long-term support) every two years gets 5 years of standard security maintenance for main packages; Ubuntu Pro adds Expanded Security Maintenance (ESM) for main and universe, and a Legacy add-on, for up to 15 years in total; Pro includes Kernel Livepatch, Landscape, FIPS and CIS hardening, and is free for personal use on up to five machines. The page itself is inconsistent on whether ESM is 5 or 10 years; read the table, not the sentence.
- **Why:** companies want one version for many years and will pay for it.
- **Debian's version:** a stable release every about two years, 3 years of full support, then LTS by volunteers and paid helpers (UNVERIFIED here: dates not re-checked).
- **Take:** the idea of a long support promise as a product feature. Our promise is the signed `security` channel: nightly rebuilds with Debian security fixes, same features (`os/update/CHANNEL.md`).
- **Avoid:** Ubuntu Pro. It is a subscription and an account with Canonical, so it fails "no outside account" and "swappable". Replace it with: our security channel (free, owner-held keys), `debsecan` and a VEX report in the build (`os/update/debian-vex.py`), and honest end-of-support dates on the box.
- **Note for the founder:** the "free for personal use" Pro offer does not change the sovereignty answer: it still needs a Canonical login.

## 6. Hardware enablement (HWE) and how new hardware reaches an LTS
- **What it is:** an LTS ships with a kernel that is frozen at release (the GA kernel). Each point release (24.04.1, .2 ...) also offers a newer kernel and graphics stack so new laptops and chips work; it is a rolling track, not several parallel ones. HWE kernels get security updates only for a short window (about six months) before the next one replaces them; the last HWE kernel equals the next LTS's GA kernel. Opt-in on desktop is the metapackage `linux-generic-hwe-24.04`. Sources: ubuntu.com kernel pages, Ubuntu wiki LTS Enablement Stack.
- **Why:** an LTS that cannot run next year's hardware is useless to OEMs.
- **Debian equivalent, checked in the index:** trixie ships `linux-image-amd64` 6.12.117-1 (main); `trixie-backports` has `linux-image-amd64` 7.3.4-1~bpo13+1 (main). That is Debian's HWE: an opt-in newer kernel, built for stable, not enabled by default.
- **Take / adapt:** add an optional "newer kernel" track for new boards: same signed image recipe, kernel from backports, flagged in the update channel as `hwe`. Default stays 6.12. Two cautions: our Secure Boot route uses signed UKIs (D-019, D-043), so every kernel on the track must be built into a UKI and signed by our keys; and out-of-tree modules (NVIDIA through `dkms`, `nvidia-kernel-dkms` 550.163.01) must be rebuilt per kernel.
- **Raspberry Pi:** Pi 5 uses Raspberry Pi's kernel (D-007), a separate track from either of the above.
- **Avoid:** promising HWE on every board before it is tested; the boards list in `os/boards/` is the real test surface.

## 7. ubuntu-drivers and restricted drivers (NVIDIA)
- **What it is:** `ubuntu-drivers` detects the GPU and installs the recommended pre-built, signed driver (works with Secure Boot); `--gpgpu` selects the compute driver. cloud-init can call it through a `drivers` key. Sources: Ubuntu server docs on NVIDIA installation, cloud-init source.
- **Debian equivalent:** `nvidia-detect` (550.163.01, non-free) says which driver a card needs; `nvidia-driver` is the non-free metapackage; `nvidia-open-kernel-dkms` is contrib. `ubuntu-drivers-common` is not in Debian 13 (index). Note NVIDIA's open modules are the route for newer cards; check licence and version before use.
- **OneMind today:** a separate board `x86_64-efi-nvidia` that only builds when selected; the default image contains none of it (`os/versions.lock.yaml`, gpu section; NVIDIA Container Toolkit has no Debian 13 package and is pinned by hash).
- **Take:** the pattern "detect, then offer, never auto-install a licence surprise". The box should tell the owner "a GPU was found; installing its non-free driver is your choice" and log the licence.
- **Avoid:** bundling the proprietary NVIDIA driver into the default image; it would make the default image non-free and break the licence gate.

## 8. Certified hardware and OEM kernels
- **What it is:** Canonical certifies named laptops and servers and ships OEM kernel metapackages for pre-install on those machines (UNVERIFIED in detail: the OEM metapackage naming was not fetched).
- **Why:** it makes "it works" a promise and gives OEMs a reason to ship Ubuntu.
- **Take:** a OneMind certified-hardware list is a trust and revenue lever the founder already named (D-001: certified hardware stays under OneMind control). Start tiny: the Dell AIO hub, the R530, Pi 5, Jetson Orin as lab-tested entries with the exact kernel and firmware.
- **Adapt:** publish the list and test evidence as a signed JSON in the update channel so the box can say "this machine is on the tested list".

## 9. PPAs, extra repositories
- **What it is:** a PPA is a personal package repository on Launchpad that anyone can add. Convenient, and a well-known way to install unreviewed code as root.
- **Debian equivalent:** `extrepo` 0.14 (main) manages external repositories from a reviewed list, and `apt-cacher-ng` 3.7.5 or `aptly` can mirror. Debian backports is the official "newer version" lane.
- **Take:** one reviewed way to add outside software. In OneMind that is the Market and kits through the gateway, with approval, not apt repositories added by hand.
- **Avoid:** letting owners or apps add apt sources on a read-only box; a package that needs one is a Market app (runs in k3s) instead.

## 10. Snaps and Ubuntu Core
- **What Ubuntu Core is (Ubuntu Core docs):** an Ubuntu built from the same artifacts as the matching LTS, but everything is a snap. A signed **model assertion** defines the device: it names the gadget snap (board and boot setup), the kernel snap, the base snap (root filesystem), and optional extra snaps; it is signed by the brand account and drives image creation with `ubuntu-image` and first-boot verification. Updates are transactional with automatic rollback (UNVERIFIED in detail: not fetched).
- **Why it is smart:** one signed file describes the whole device, and every piece updates and rolls back independently.
- **How OneMind already has this shape without snaps:** our RAUC A/B image with health-gated rollback is the "transactional update"; our TUF-signed channel and per-box fabric root key (D-029) are the "signed assertion"; the `os/boards/*` directories are the "gadget" idea; k3s apps are the "extra snaps".
- **Take:** the idea of a signed device definition. A signed `device-model.json` per image (board, kernel, kits, channel) would give first-boot verification and make support questions answerable.
- **Avoid:** snaps and `snapd`. Debian has `snapd` (2.68.3, main), so it is installable, but the Snap Store backend is Canonical-controlled and closed; that fails "no outside account, swappable". `flatpak` 1.16.6 (main) is the Debian-native app format for desktop apps if ever needed; we use k3s for apps instead.
- **Note:** the immutable idea is right, the vendor lock is wrong. Debian 13 plus RAUC is the sovereign way to the same property.

## 11. Installer and first boot (subiquity, autoinstall, cloud-init)
- **What it is:** Ubuntu Server's installer is `subiquity`; a YAML "autoinstall" file answers its questions for unattended installs; `cloud-init` configures cloud machines on first boot, and Subiquity can take autoinstall data through cloud-config (Ubuntu autoinstall docs). `subiquity` is not in Debian 13 (index).
- **Debian equivalents:** `debian-installer` with preseed, `fai-client` 6.4.3, `cloud-init` 25.1.4 (main; licence GPL-3 or Apache-2.0, dual).
- **OneMind today:** `os/boards/installer-x86_64` and the first-boot service `onemind-firstboot` with `onemind_setup.py`; the cloud boards use cloud-init style images.
- **Take:** one declarative first-boot file (owner name, network, kits, channel) that the same code reads from the installer, from a USB stick, or from a QR scan. This matches D-027 style approvals and the config-as-code stack (#1324).
- **Avoid:** an interactive text installer as the default; a box should reach "setup in the browser" by itself.

## 12. Update tooling: unattended-upgrades, Livepatch, phased updates
- **unattended-upgrades:** installs security updates automatically. Debian ships it (2.12, main, GPL-2+). It is not in our image (index: "in our image: no"), correctly, because a read-only image updates by whole slot instead of package by package.
- **Livepatch:** applies kernel security fixes without a reboot; Canonical's service is part of Ubuntu Pro (above) and `canonical-livepatch` is not in Debian 13. Debian has `kpatch` 0.9.10 (main) tools, but a ready patch service does not exist. RAUC A/B with a quick reboot is our answer; the box should pick a quiet window.
- **Phased updates:** an update's Phased-Update-Percentage starts at 10% and a job raises it every 6 hours if no regressions appear, reaching 100% after about 54 hours; a regression drops it to 0%. Each machine is placed by hashing its machine ID with the package, so the order is stable and random. apt supports it since 21.04, and `APT::Machine-ID` can group machines (Ubuntu phased-updates docs).
- **Take / adapt:** this is the best update pattern for us, and we already have a version of it: the lab ring, then the live ring after 24 hours healthy (`docs/leap/PIPELINE.md`). When there are many customer boxes, add a percentage in the TUF `targets` metadata: each box hashes its own ID and installs when its number is below the current percentage; a failed health check reports and the percentage returns to 0 (the owner's own box never phones home without opt-in).
- **Avoid:** automatic installs on the owner's machine without the gateway approval rules (`CHANNEL.md`: `notify` by default).

## 13. Telemetry: apport, popcon and the privacy line
- **apport** collects crash reports; **popularity-contest** (`popcon`, 1.78, main, also in Debian) counts which packages are used; Ubuntu also has an opt-out installer data report (UNVERIFIED: details not fetched).
- **Why:** the project learns what to fix and what to keep in main.
- **OneMind rule:** sovereign means nothing leaves the box by default (D-036 style data rules; "nothing that sends health data off the box is ever packaged").
- **Take:** local-only crash and health reports shown to the owner, who can choose to send one case to us. The live-bug pipeline (`docs/leap/PIPELINE.md`) already works from owner-approved diagnostics.
- **Avoid:** `popularity-contest` and any silent reporting; do not install it.

## 14. AI, NVIDIA and robotics positioning
- **Jetson:** NVIDIA's JetPack 7 is built on Ubuntu 24.04 with kernel 6.8; Jetson Linux 39.x is the current line (NVIDIA JetPack pages). Canonical also publishes Ubuntu for Jetson. This is why D-007 keeps Jetson on L4T.
- **ROS (Robot Operating System):** ROS 2 officially targets Ubuntu releases (UNVERIFIED here: REP 2000 not fetched); NVIDIA's forum recommends ROS 2 Jazzy for JetPack 7.2.1 on Ubuntu 24.04 (community answer). In Debian 13, the index has a ROS 1 metapackage set (`ros-base`, `ros-desktop`, 1.18, main) and the ROS 2 build tool `ament-cmake` 2.7.2 (main), but **not** `ros-jazzy-desktop`, `ros2` or `rclcpp` ("Not in Debian 13"). So a full ROS 2 stack on Debian 13 means building from source or a container.
- **Kubernetes:** Canonical's MicroK8s is not in Debian 13 (index); we use k3s already.
- **Take:** robotics and AI hardware are a "board plus kit" story: a Jetson board profile that reuses NVIDIA's L4T, and a robotics kit that runs ROS 2 in a k3s container so Debian underneath stays clean. Robotics build work is parked (founder, 2026-11-14), so this is catalog only.
- **Avoid:** moving the whole base to Ubuntu for ROS. A container gives ROS its Ubuntu without making the base Ubuntu.

## 15. Licensing and trademark: what Ubuntu teaches
- Debian's licence guidelines drive section names; Ubuntu adds a trademark policy that restricts redistributing modified Ubuntu without Canonical's approval (our own analysis: `docs/learning/03-base-os-debian-vs-ubuntu.md`, G1). That was a main reason Debian won (D-007).
- Tools we would copy are fine: germinate GPL-2+, debootstrap Expat, live-build GPL-3+, unattended-upgrades GPL-2+, RAUC LGPL-2.1+ with some GPL-3+ files (all checked on Debian copyright files). Using them as separate programs in a build does not affect OneMind's Apache-2.0 code (D-001), but linking GPL-3 code into our Go or Python is a different question and needs review. cloud-init is dual GPL-3 or Apache-2.0.
- Flags: Ubuntu Pro and the Snap Store are services, not licences; `non-free` firmware and NVIDIA drivers are redistributable only under their own terms; patent-encumbered codecs and "research only" model licences go through our licence gate before they reach any image.

## Pattern to OneMind equivalent, status, next step
| Pattern | OneMind equivalent | Status in our repo | Next step |
|---|---|---|---|
| Sync from Debian, small delta | Pinned Debian snapshot plus our layer | Built: `os/versions.lock.yaml`, layers | List every patched package with a reason; add to the licence gate report |
| Import freeze, merge cycle | Debian 14 test build each month | Planned: `docs/learning/debian-14-migration.md` | Decide when the forky test build starts |
| Components (main/universe) | Debian sections plus our own "we maintain it" label | Gate built: `os/update/licence-gate.py` | Add a support label per package and per kit |
| Seeds and germinate | Kit manifests drive the package list | Partly: kits exist (D-041), package lists hand-kept in `os/rootfs/packages/` | Make one manifest generate package list, offline pack and licence report; use Debian's `germinate` only if lists get deep |
| Metapackages and tasks | Debian `task-*` for desktops; our kits for the rest | Not built | Only if we run our own apt repo (`reprepro`); not before 1.0 |
| livecd-rootfs image factory | Our image build, layered, per board | Built: `os/assemble`, `os/boards/*` | If replaced, use `mmdebstrap` or `debos` |
| Release cadence | Two channels: security (nightly), stable | Built: `os/update/CHANNEL.md` | Publish end-of-support dates on the box |
| LTS, ESM, Ubuntu Pro | Signed security channel plus debsecan and VEX | Built in the build; first signed release waits for the ceremony | Finish Step 5 ceremony; do not add a paid tier |
| HWE kernel | Optional backports kernel track as UKI | Not built; trixie 6.12.117 vs backports 7.3.4 | Prove one backports UKI boots signed on the lab ring |
| ubuntu-drivers, NVIDIA | Detect, ask owner, log licence; separate NVIDIA board | Partly: `x86_64-efi-nvidia` board | Add "GPU found" prompt and licence note in the dashboard |
| Certified hardware, OEM kernels | Signed tested-hardware list | Not built | Start with Dell AIO, R530, Pi 5, Jetson entries |
| PPAs | Market and kits through the gateway; `extrepo` for the rare case | Market exists; no apt sources by hand | Keep apt sources locked on the read-only image |
| Snaps, Ubuntu Core | RAUC A/B plus TUF plus signed device model | RAUC and TUF built; no device model file | Design a signed `device-model` per image |
| Installer, autoinstall, cloud-init | First-boot setup file, installer image | Partly: `installer-x86_64`, `onemind-firstboot` | One declarative setup file from USB or QR (ties to #1324) |
| unattended-upgrades | Whole-slot RAUC update with approval | Built; `notify` default | Quiet-window reboot setting |
| Livepatch | Fast A/B reboot | Built via RAUC | None now; no patch service exists in Debian |
| Phased updates | Rings now, percentage later | Rings in `docs/leap/PIPELINE.md`; percentage not built | Add percentage field to TUF targets when many boxes exist |
| apport, popcon | Local diagnostics, owner sends | Live-bug pipeline | Keep popcon out; write the "what leaves the box" page |
| Ubuntu AI/NVIDIA/ROS | Jetson board on L4T; ROS 2 in a container kit | Jetson board built; robotics parked | Catalog only; confirm REP 2000 before listing ROS releases |

## What this means for the decision with Zeus
1. D-007 stands: nothing here makes Ubuntu a better base for us. It shows the product layers Ubuntu built on top of Debian.
2. The one pattern worth building soon is seeds: a kit manifest as the single source of the package list.
3. The one to design next is staged rollout inside the live ring.
4. The ones to refuse are snaps, Ubuntu Pro and default telemetry.
