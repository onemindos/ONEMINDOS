<!-- SPDX-License-Identifier: Apache-2.0 -->
# Many images, one fix, and updates that never break a box

**Asked by:** the founder, 2026-12-06 ("having many different images, how would it work to fix bugs in each image or is it all together?"; "how would this work for future users without breaking their setup?"; "can't we ship certain things with the image, like the map and the databases for internal apps?"; "is our OS already structured that way?").
**Status:** founder-requested learning entry. It reopens no decision. Release channels are in [18](18-release-channels.md), release stages in [19](19-alpha-beta-and-release-stages.md), and the bug loop in [docs/leap/PIPELINE.md](../../leap/PIPELINE.md). Items marked UNVERIFIED have not been proven on a running box.

---

## 1. One codebase, many images
```
                 ONE codebase, ONE commit
                           │
   shared (most of it): gateway, node daemon, apps, dashboard/UI, updates, security
                           │
     ┌──────────┬──────────┼──────────┬──────────┬──────────┐
  x86 PC     Proxmox/    Raspberry   Jetson    cloud      servers
  (Dell)     VM image    Pi 5        (NVIDIA)  (AWS…)     (R320/R530)
     └──── board layer: bootloader, kernel, drivers, firmware ────┘
```
- The boards live under `os/boards/<board>/`. They all start from the same root filesystem, `os/rootfs/Containerfile`.
- **A fix in shared code lands once and ships in every image** at the next build. Most bugs are like this: a screen, an approval, the Market.
- **A board-specific bug** (a Pi Wi-Fi driver, the Dell's display, the Jetson GPU) is fixed in that board's layer only.
- Every image is built from the same commit and carries the same version. Each update bundle is signed for its own board, and a box only accepts the bundle whose "compatible" string matches its hardware (RAUC checks this).

## 2. Finding and fixing bugs per board
Each board gets its own **lab ring**: a VM or a spare device that receives every update first. Then it gets its own **live ring**.

| Board | Lab ring | Live ring |
|---|---|---|
| x86 (Dell) | R530 VM (now) | the founder's Dell |
| Pi 5 | a spare Pi | Pi boxes |
| Jetson | a dev kit | Jetson boxes |
| Cloud | a throwaway cloud VM | cloud installs |

- **The bug loop is the same everywhere:** report, reproduce on that board's lab, write the failing test first, fix, train, signed update, lab, then live.
- **A shared-code fix is checked on every board's lab** before it reaches anyone's live box.
- **The order:** x86 first. Each new board adds a lab device and its own bug pass, while fixes keep landing in shared code.

## 3. Shipping more with the image (like macOS and Windows)
macOS and Windows ship large images, so a new machine works out of the box. OneMind can do the same. The one rule is to put each thing in the right place:

| Where | What goes there | Why there |
|---|---|---|
| **The read-only image** (replaced as a whole by each update) | the OS, the gateway, the dashboard, **a small world base map** (zoom 0 to 6, so the map is never blank), the map fonts and icons, **the built-in apps' container images** (k3s already loads its own images from a bundled airgap file, `os/rootfs/fetch-k3s.sh`, and our apps can ride the same way), and **the empty database schemas and starter content** for the internal apps | it is the same for every box of a board, it is signed, and an update replaces it cleanly |
| **The data disk** (`/data`, never touched by an update) | the owner's own data: their files, the internal apps' databases once created, their regional maps, their settings | it belongs to the owner and must survive every update and rollback |
| **Content packs** (signed, separate, optional) | big things not everyone needs: regional or planet maps, AI models, offline Wikipedia | they would make every update huge if put in the image; they install from the box, a USB stick or a drive (the same path as air-gapped updates) |

**Two sizes of installer**
- **Standard installer:** about 2 to 4 GB (estimate). The OS with the base map and the built-in apps, so the box works fully offline on day one.
- **Full installer (later):** a bigger USB stick that also carries a few content packs (for example your region's map), copied onto `/data` at first boot.

**The cost to watch**
- Every byte in the image is downloaded on every update and stored twice, once per A/B slot.
- So keep the image lean and push the big things into packs.
- Delta updates, which download only what changed (RAUC supports adaptive updates), can shrink this later. UNVERIFIED for our images.

## 4. Updates that never break a user's setup: what OneMind already has, and what is still to build
| Protection | Status today |
|---|---|
| **The owner's data lives apart from the system** (`/data`); an update only swaps the read-only system | ✅ built |
| **A/B install with automatic rollback** (new version beside the old; a failed health check goes back by itself) | ✅ built and tested in CI (rollback and power-cut legs); on real hardware with signed updates after the key ceremony |
| **Signed updates** (TUF channels plus a signed RAUC bundle; the box refuses anything else) | ✅ built; live once the key ceremony makes the real keys |
| **The owner approves updates** (or a break-glass local install) | ✅ built (`internal/update`: an approval is filed; `onemind update apply --local` for an emergency) |
| **A snapshot of the data before each update** (restic) | ✅ built, but **only when a backup destination is set up**. A box with no backup gets no snapshot. **Gap:** a fresh box should still get a local snapshot |
| **Forward-compatible database steps** (numbered, safe to repeat, never deleting data) | ✅ how the stores work today; an upgrade from the Dec 4 main was checked on 2026-12-05 |
| **Rolling back after a database step ran** (the old version must still read the newer data, or the pre-update snapshot comes back with it) | ⚠️ **gap to design:** a rollback restores the old system, but not yet automatically the old data. Rule needed: steps are additive only (new columns and tables, never removed in the same release), plus restore-from-snapshot on rollback. UNVERIFIED end to end |
| **Release channels** (dev → security → beta → stable) | 📝 designed (note 18), first channel after the ceremony |
| **Staged rollout** (a stable update reaches a small share of boxes first, pausing on trouble) | ❌ not built (later; any health reporting stays opt-in, sovereignty rule) |
| **Rolling back a single app** | ❌ not built (on the roadmap: "Plugins roll back") |
| **Long-term support line** (security fixes only, for years) | ❌ later |

**Short answer: the foundation is there.** That means separate data, A/B with automatic rollback, signed updates and owner approval. The gaps to close before outside users are:
1. a local data snapshot even without a backup destination;
2. the database rollback rule (additive steps plus restore on rollback);
3. staged rollout.
