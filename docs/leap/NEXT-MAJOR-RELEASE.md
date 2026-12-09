<!-- SPDX-License-Identifier: Apache-2.0 -->
# The next major release: plan (founder, 2026-12-08)

**Founder decision, 2026-12-08:** no patch release now. Prepare, then launch full workflows after the usage reset and land everything as **one major release**: the first-run fixes, the onboarding redesign, the Debian-native master plan and the Codex lanes. Until then the alpha loop keeps running cheaply (droplets only while something is being tested).

## Why (what the first real installs showed)
The first signed release (0.1.20261207193752) installed on two real Dells (Inspiron 24 7459, Latitude 5540) and in the x86 lab. All three reached a healthy box, and all three showed a sign-in prompt nobody could use on the box's own screen (live bug #1849).
- **Root cause (proven with logs in the lab, PR #1853):** three of our own settings on `greetd.service`: no memory-lock allowance (PAM could not load `pam_systemd`, so the automatic session died), `/tmp` read-only (labwc could not start Xwayland), and a Chromium kiosk allowlist form the browser does not accept. Not hardware, not a missing Debian package.
- **Test gap:** the only check that the desktop really appears (F36) needs `FDESKTOP=1`, and no workflow passed it (draft PR #1854 adds the leg). The release image was verified over the network only, never on its own display.
- **Onboarding pass (lab, fresh install + fix):** a new owner reaches a desktop, but through 15 screens with 4 blockers. Evidence and screenshots: R530 lab notes, `2026-12-08-onboarding/FINDINGS.md`.

## Founder decisions on onboarding (2026-12-08)
1. **Recovery kit on the box's own screen:** show it as a QR code plus "write these down", offer "save to a USB stick" when one is plugged in; no Download or Print on a box that is not set up yet.
2. **First boot is an experience:** the OneMind logo screen stays up until the desktop starts, with more branding through the whole first run; no kernel text, and no owner token flashed on a box that has a screen.
3. **Order and steps:** Welcome → name → create your account (name and password, **with a "type it again" confirm field**) → recovery kit → desktop. Address, Spaces, apps, approvals practice and backups move to a "finish setting up" card on the desktop. No 6-digit code when setup starts on the box's own screen.
4. **The bar:** "a new box should be pretty straightforward": one person, only the box and its screen, no second device, no jargon, no dead end.

## Scope of the major release
| Track | What | Source |
|---|---|---|
| A. First-run fixes | #1853 (screen session root cause), #1855 (new box opens on "Set up this box"; your name signs in), #1851 (retry + safe screen, merged), #1848 (installer warning, merged) | live bug #1849 |
| B. Onboarding redesign | decisions 1-4 above plus the findings list: address search (New York → York), time zone guess, plain wording, one name for the kit, port 80 → https, update check soon after boot, installer wording, starter lists for Spaces and apps, desktop polish | FINDINGS.md |
| C. Testing loop | the release-mode image is installed from its own installer in the x86 lab and judged **on its own display** every time: F36 desktop leg in CI (#1854), an install-to-desktop walkthrough with screenshots, then the same on real hardware (hardware lab, worklist #71) | this document |
| D. Debian-native master plan | the packages, kits and patterns approved on 2026-12-07 | `research-output/debian-deep/06-NATIVE-MASTER-PLAN.md` (start here) |
| E. Codex lanes | the lanes and models | `research-output/debian-deep/09-CODEX-LANES.md` |
| F. Parked PRs | #1841 (firmware, GPS time; needs the size plan #70), #1842 (signed offline packs) | worklist |
| H. Hub and nodes as one | Prove a real join (Latitude 5540 = hub, Inspiron 24 all-in-one = worker, Beelink U55 = node); finish what `docs/leap/core/IMAGES.md` lists as open: a worker joins the mesh and the NATS bus but **not the hub's k3s cluster** (workers still run their own k3s server), so the hub cannot yet place an app on a chosen box; one design review of the fabric (NATS leaf nodes, Headscale mesh, identity and join approval, k3s agent join and its health-gate variant) before more is built on it; then Home Assistant on a node as the proof | founder, 2026-12-08; `docs/leap/core/IMAGES.md` §3 and "not done yet" |
| G. Customer pipeline pieces | Send diagnostics bundle, safe screen (done in #1851), opt-in hw-probe, supported-hardware list | `docs/learning/customer-bug-reports.md` |

## Images: two tiers (founder, 2026-12-08)
- **Tier 1, every release, gating:** `x86_64-efi` and its installer stick. Every machine the founder owns is x86, so every fix is checked on real hardware.
- **Tier 2, weekly build-check and on demand, never gates a release:** `arm64-efi`, `vm`, `vm-do`, the cloud images, `rpi5`, `jetson-orin`, the NVIDIA and real-time x86 boards, and the light **node** image (worker or leaf only; plumbing only for now: buildable on demand, not released). PR #1859 and the node-image PR.

## Hub, worker, leaf (track H), in plain words
| | Hub | Worker | Leaf |
|---|---|---|---|
| What it is | the brain and front door: dashboard, sign-in, message bus server, the private mesh | a second computer that adds capacity and runs apps | a small edge device that reports in |
| NATS | server on the box; leaf-node listener for the others | a local leaf node linked to the hub | a local leaf node linked to the hub |
| Join | — | join code, then the owner approves on the hub | the same |
Order for track H: (1) real join on the founder's machines from the interim release; (2) k3s agent join so the hub places apps; (3) the fabric design review; (4) Home Assistant on the Beelink node. The Beelink is reinstalled (its Home Assistant is removed; a backup file is taken first).

## The testing loop (track C), in plain words
Every candidate build goes through the same four gates, cheapest first:
1. **Unit and build checks** (minutes, no droplets beyond the basics).
2. **Boot tests in VMs** including the desktop leg (F36) — droplets on only for this.
3. **Install like an owner in the x86 lab:** installer stick → first boot → the box's own screen → setup → desktop → restart, with a screenshot per step compared against the bar in decision 4.
4. **Real hardware:** the two Dells (reinstalled from the new stick), later the hardware lab.
A release is cut only when gate 3 shows the designed first run from power-on to desktop with no blocker.

## Order of work after the reset
1. Land track A and C's CI leg (small, ready).
2. Size plan (#70) so tracks D and F fit under the asset limits.
3. Launch the workflows: B (onboarding redesign), D and E (native plan through the Codex lanes), G; each lane hands in PRs through the normal landing standard.
4. Trains → release candidate → gates 1-4 → the major release → reinstall both Dells → live verification with the founder.

## Money rule while preparing
Droplets are on only while a PR's boot tests or a candidate's gates run, capped and trimmed; the R530 is on only for lab gates; everything off otherwise.
