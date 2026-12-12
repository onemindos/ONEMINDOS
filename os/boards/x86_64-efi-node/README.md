<!-- SPDX-License-Identifier: Apache-2.0 -->
# x86_64-efi-node: the node image (plumbing only, not released)

A light image for a PC that joins a hub as a **worker** or a **leaf** (an edge box) and never is the hub itself. Founder, 2026-12-07 (call 3, the light edition is a node profile) and 2026-12-08: build the plumbing now, deploy it when it is needed. Build it on demand with `make image BOARD=x86_64-efi-node` on a Linux build machine, or run the `boards-weekly` workflow by hand with `board=x86_64-efi-node` (the image is kept 14 days as the artifact `tier2-x86_64-efi-node`). That workflow also builds it once a week with the other tier 2 boards, so a change that breaks it is seen. It is **not released**: no release, per-PR or nightly workflow builds it, nothing publishes it, no update channel carries it and the installer does not offer it (`test/unit/test_node_image.py` keeps it that way).

**Same as `x86_64-efi`:** the Debian kernel, the boot chain (one signed UKI per slot by default, GRUB with `SECUREBOOT=0`), the A/B slots and partition layout (the same `layout.yaml` file), RAUC with the health gate, the data partition (shipped blank; first boot makes btrfs on it, inside LUKS2 when the box has a TPM) and the update path. It has its own RAUC `compatible` strings, so a node box only ever takes node images.

**Cut:**

| Cut | How |
|---|---|
| The screen stack: desktop, kiosk, browser, greeter (labwc, cage, Chromium, greetd, Thunar, foot), sound and Bluetooth, spoken alerts, video decode drivers | `packages-debian.txt` lists none of them and `post-install.sh` never copies `os/rootfs/layers/desktop-pc`; the build stops if one is in the image |
| The built-in world map and place index, the dashboard's static files, the starter apps' images | `post-install.sh` removes `/usr/lib/onemind/maps`, `dashboard` and `starter-images`: only a hub's gateway reads them |
| The hub role | `rootfs/usr/lib/onemind/image-roles` names `worker` and `leaf`; first boot, `onemind.conf`, a cloud-init seed, the setup page and its helper refuse `hub` (`onemind_firstboot.image_roles`) |

**Kept:** `onemindd` and the `onemind` CLI, the join (`onemind-fabric-join`), the NATS leaf, the mesh (`tailscaled`), k3s, updates (RAUC, `onemind-update`), backups (restic), the firewall and the other security parts, NetworkManager and firmware, first boot with its setup page, and the text status screen on the box's own monitor (`onemind-screen`).

**Still in it, not cleanly separable today (follow-ups):** the gateway's Python environment (first boot runs on it) and Headscale (the build checks it for every board); the hub-side services in the shared package list (Samba, CUPS, coturn, Radicale, the radio tools) and their units; the Market catalogue and the machines extension; the kiosk unit files (inert without a compositor). The three removed folders are still built and fetched, then deleted, so the cut saves image size, not build time. A worker still runs its own k3s server (`docs/leap/core/IMAGES.md` section 5).

**How it will be judged** when a node is first deployed: `test/qemu/CRITERIA-EDGE.md` section 5 (ND0 to ND8), pre-registered; its harness is not implemented yet, and no image of this board has been built or booted.
