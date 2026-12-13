<!-- SPDX-License-Identifier: Apache-2.0 -->
# Machine roles: how every machine belongs to a OneMind (the standard)

**Date:** 2026-12-12 · **Status:** founder standard, [D-047](../DECISIONS.md). **Design issue:** [#2354](https://github.com/onemindos/ONEMINDOS/issues/2354) (the build pieces are its sub-issues).
**Builds on:** [FABRIC.md](FABRIC.md) (roles, join, NATS, drain and remove), [`docs/leap/core/IMAGES.md`](../leap/core/IMAGES.md) §3 (first boot), the node image (PR #1861), D-037 (sharing between hubs, later).

## 1. Three questions, not one role word

| Question | Who answers it | When | Can it change? |
|---|---|---|---|
| **What can this machine do?** Memory, disk, graphics, a screen or none, architecture | the box itself, from its hardware (`internal/detect`, the heartbeat's capabilities) | at every boot | it follows the hardware |
| **What is its job?** Hub, worker or leaf | the owner, in the browser or on the box's own screen | **after** install | yes, without erasing |
| **Which build does it carry?** Full (with a screen) or the lean node image | follows from the two answers above | at install (or a later update to the other build) | by an update, never a reflash |

In plain words: a **hub** is the brain (dashboard, sign-in, the message bus server, the private mesh; one per OneMind today); a **worker** is the muscle (another always-on machine that adds capacity and runs apps); a **leaf** is the outpost (a small, remote or sometimes-offline machine that reports in). A **build** is which image is on the disk: the full one has the desktop and screen stack, the node one (`x86_64-efi-node`) leaves them out and can only be a worker or a leaf.

## 2. The setup flow

1. **Install the same way on every box.** The installer writes the image and leaves the job open (`setup`, "decide later"). A role can still be set at install for unattended installs: `onemind.conf` on the ESP, cloud user-data, or typed at the installer prompt.
2. **The box comes up unassigned** and its setup page (on its own screen, or from a phone or computer with the setup code shown on that screen) offers two choices:
   - **Start a new OneMind:** the box becomes the hub. The owner is created here, as today.
   - **Join one:** the box finds the hub on the network, suggests **worker** or **leaf** from its hardware (the owner can override), takes the **short** join code (`7KQ4-M2XP-9D3F`, from Add a device on the hub) as well as the **long** one (`onemind-join:v1?…` or `v2?…`), shows the **match code** on its own screen, and waits for the owner to approve it on the hub (FABRIC.md §4).
   A box on the node image offers only Join.
3. **Change the job later without erasing:**
   - worker → leaf and back (the hub drains the worker first, FABRIC.md §8);
   - leave and **rejoin**, for example after the hub was reinstalled (new box CA): the box sets its old fabric identity aside and joins again, keeping its data;
   - a worker **promoted to hub**, which also covers a dead hub. This touches data and identity (the box CA, owner accounts, the database, every other node's trust) and gets its own design first. Until then, moving the hub is "restore the box onto another machine" ([BACKUPS.md](BACKUPS.md) §7.3).

## 3. Three ways for any machine to belong

| The machine | How it belongs | Examples | Where in the code today |
|---|---|---|---|
| **Can run OneMind OS** | it becomes a hub, worker or leaf | PCs, mini PCs, Raspberry Pi, Jetson, servers, VMs | `onemind_firstboot.py`, `onemind fabric join`, FABRIC.md |
| **Runs its own system** | it joins through a OneMind app | phones, tablets, Macs, Windows laptops | join QR kinds `phone`, `desktop`, `browser` (FABRIC.md §4.3); `mobile/`, `desktop/` |
| **Too small to run anything** | it connects through a nearby hub or leaf | sensors, cameras, radios, drones, robots, vehicles | join QR kind `sensor`, `onemind device join` (publish-only leaf); integrations through the hub or a leaf |

Nothing about a machine's kind is decided by its brand or type alone: what it can do (question 1) decides which of the three ways it uses.

## 4. Later, not now: hubs linking to hubs

Home, Homestead and Village are several OneMinds that link hub to hub. D-037 designs hub-to-hub sharing in (signed invites each owner approves; nothing shared by default). **Today no hub-to-hub link exists in the code** (read from code, 2026-12-12). A link between hubs will never be a role change: every hub stays the only brain of its own OneMind. Tracked as research in #2356.

## 5. Build pieces

| Piece | Issue | When |
|---|---|---|
| Installer defaults to decide later; the setup page offers Start a new OneMind or Join one | #2355 | Now |
| Join suggests worker or leaf from the hardware, takes the short code, shows the match code on the box | #2357 | Now |
| Leave and rejoin without erasing (a reinstalled hub) | #2358 | Now |
| Worker ↔ leaf (`node.set_role` with drain) | #2359 | Next |
| Every box reports what it can do; the hub shows it | #2360 | Next |
| Join finds the hub on the network (mDNS) | #2361 | Next |
| Design: promote a worker to hub, including a dead hub | #2362 | Later |
| Hubs linking to hubs | #2356 | Later |
