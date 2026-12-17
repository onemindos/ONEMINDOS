# OneMind OS: Decision Log

Founder decisions. Each entry is final until Zeus changes it. Reference these IDs from other docs.

---

## D-001 · License: open core, Apache-2.0
**Date:** 2026-11-10 · **Decided by:** Zeus
- **Apache-2.0:** the core OS, SDK, `onemind.app.yaml` format, CLI, and capability gateway.
- **Revenue:** hardware (OneMind boxes), support plans, pro/enterprise features, the OEM program ("Manufacture with OneMind"), education (Circle), and later an optional cloud.
- **Why:** trust and adoption are needed to become the industry standard for sovereign operations, and OEM partners can build on it. The brand, the Market, signed updates and certified hardware stay under OneMind's control.
- **Guardrail:** never copy code from PolyForm-NC (Umbrel), AGPL (Olares, Glance), GPL (Homepage) or unlicensed (umbrel-apps) sources into Apache code. Patterns are fine; code is not.
- **Still to decide:** which features are "pro" (closed or commercial) vs open. Write that ADR before the first paid feature.

## D-002 · Tiers: build all of them together, with one design
**Date:** 2026-11-10 · **Decided by:** Zeus
> "I want them all in mind in development, not leaving anything behind, so it makes sense combined."
- **One image pipeline, many profiles.** Edge (Pi), Lite (mini PC), Pro (GPU), Robotics (Jetson), Omni (sim/training) and Cluster are all built by the same CI from the same layers. Each tier is a profile, not a fork.
- **One app layer.** Every app declares requirements, and NodeCapabilities decides where it can run. Tiers are emergent, not hard-coded.
- **Release readiness is per tier, design is unified.** A tier ships when it passes its acceptance tests, but nothing is designed for one tier alone.
- **Implication for the bake-off:** test x86, ARM (Pi) and Jetson from the start.

## D-003 · Apps: one unified OneMind app with modules, all scaffolded
**Date:** 2026-11-10 · **Decided by:** Zeus
> "All of them … either combined into one, or as the core, or individual ones, but at least scaffold what we need."
- **Approach (hybrid):** one **OneMind app shell** (the dashboard/desktop) that hosts **modules**. Each module is also a normal Market app with its own `onemind.app.yaml`, so it can be installed, removed or used on its own, and other apps and AI can use its capabilities.
- **Scaffold all modules now** (spec + manifest stub). Build depth in order of daily use. See [APPS.md](APPS.md).

## D-004 · Test hardware: use what exists, buy in phases
**Date:** 2026-11-10 · **Decided by:** Zeus
- **Available now:** Mac (dev + client), Android phone (client), Beelink U55, Dell Latitude 5540, cloud access (existing DigitalOcean account/cluster).
- **To buy when needed:** the Jetson and the rest of the phased list in [HARDWARE.md](HARDWARE.md).
- **OneMind box design:** based on competitor specs (also in HARDWARE.md).

## D-005 · iOS alerts: Apple push carrying minimal data only
**Date:** 2026-11-10 · **Decided by:** Zeus
- The iOS app uses APNs for instant alerts. The push payload is **only an opaque/encrypted "new alert" signal**. The app then fetches the real alert content directly from the user's own box.
- Apple sees *that* an alert arrived, never *what* it was.
- Android, desktop and web are fully self-hosted (ntfy/UnifiedPush or in-app).

## D-006 · Partner programs: apply to NVIDIA Inception and the Anthropic MHS preview
**Date:** 2026-11-10 · **Decided by:** Zeus
- Drafts are in [`applications/`](applications/). Zeus submits them himself.
- **Why:** Jetson/GPU discounts and technical access for the Robotics, Pro and Omni tiers, and early access to the Model Hardware Standard for AI-driven robots and IoT.

## D-007 · Base OS: Debian 13 is the shipping base (Z-38 = b)
**Date:** 2026-11-11 · **Decided by:** Zeus
> "Yes, lock Debian."
- **Shipping base for the OneMind image:** Debian 13 "trixie": Debian's kernel on x86_64 and arm64, Raspberry Pi's kernel on Pi 5. A/B updates with RAUC, k3s, restic and E1–E10 are unchanged.
- **Overrides** the research's frozen-protocol result (Ubuntu 26.04 + RAUC: 65 vs bootc 64 vs Debian 63, a statistical tie, conditional on Canonical's permission). Logged in `research-output/evidence/scorecard-weights.md` §8 and `26` Z-38.
- **Other flavors:**
  - Ubuntu 26.04 stays a light CI hedge.
  - Jetson stays on NVIDIA L4T Ubuntu 24.04 (dev kits; Z-01 still needed; Yocto meta-tegra is the test to remove Ubuntu).
  - GPU servers may use Ubuntu + RKE2 after Z-01.
  - Industrial = AlmaLinux/RHEL bootc in year 2.
  - Machines OneMind doesn't own get OneMind installed on top of their unmodified OS.
- **Why:**
  - it ships without anyone's permission
  - it beats Ubuntu 6–5 head-to-head on the rows that hit the first boxes (Pi 5, x86 mini PC)
  - it is the base of the proven competitors that ship their own image (umbrelOS, StartOS, Proxmox, TrueNAS)
  - every lab ran on it
  - it costs about $40 vs $120 per device at 10k units
  - it cannot be revoked: "the operating system for sovereignty"
- **Reopen only if:** bootc passes on a real Pi 5 (W2-HW-3), or Canonical offers a written, non-revocable, affordable agreement.
- Explained in [`learning/03-base-os-debian-vs-ubuntu.md`](learning/03-base-os-debian-vs-ubuntu.md) and [`learning/05-official-route-and-why-not-fedora-arch.md`](learning/05-official-route-and-why-not-fedora-arch.md).

## D-008 · Rescue console sign-in: the owner token until passkeys
**Date:** 2026-11-15 · **Decided by:** Zeus
> "keep the owner token for the rescue console"
- The rescue console in onemindd (CORE-UPDATE-8, #157, PR #268) signs the owner in with the **existing owner token**. It checks the token against the gateway's hash-only tokens file (`/etc/onemind/tokens.yaml`), so it works with k3s and the gateway down. **No separate rescue credential.**
- Only a person with role owner passes; agent tokens never do (AI never actuates without human approval).
- **Why:**
  - nothing new to provision or lose;
  - no new secret on disk (the file stores only hashes);
  - no new privilege: the same token already controls the gateway.
- **Until:** owner passkeys land with Kanidm (BD-03; UPDATES §3.5 plans a locally cached owner passkey). Then the console moves to the passkey.

## D-009 · Z-41: the Ubuntu Secure Boot test is dropped
**Date:** 2026-11-14 · **Decided by:** Zeus
> "Accept all six" (the recommendations in [`learning/founder/05-decision-briefs-nov-2026.md`](learning/founder/05-decision-briefs-nov-2026.md); applies to D-009 to D-014). Confirmed to the Opus gate on 2026-11-15: "everything else is correct"; D-014 was then changed (see below).
- **Z-41 = (d):** LT-VM-20 (U-SB) is not run. The lock record says "U-SB not run; not needed under D-007".
- **Why:** D-007 reopens only for a bootc pass on a real Pi 5 or a Canonical agreement, so no U-SB result can change the base.
- If the Ubuntu CI hedge ever needs Secure Boot, the kit can join that CI leg later.

## D-010 · Z-04 / F-27: the signing-key ceremony runs now, on key files, then rotates onto hardware keys
**Date:** 2026-11-14 · **Decided by:** Zeus

**Note (D-031, 2026-11-25; sole holder 2026-11-27):** for the first ceremony, D-031 replaces the USB sticks with YubiKeys and the trusted-person holder with Zeus as sole key holder (three YubiKeys in three different places). Unchanged: 2-of-3, the offline root, the three online role keys as secrets of the GitHub Environment `tuf-signing` (main only), and the sealed succession note, which still applies.
- **Z-04 = (a′):** the offline TUF root has three keys, each on its own encrypted USB stick, with a **2-of-3** threshold. The keys are made offline with `scripts/tuf-bootstrap-root.sh`: rehearse first, then `create`.
- The sticks are kept in three places: home, off-site, and a trusted person. The succession note stays in a sealed envelope, never in the repo.
- `root.json` (public) is committed. Only the three online role keys become GitHub environment secrets; the root never touches CI.
- **Later:** a root rotation moves the root onto hardware keys once the token signer exists (#272). That rotation counts as Z-04's required drill.
- **Sovereign mode** (owners replace their box's Secure Boot keys): yes in principle, designed under Z-19 (#148), not built now.
- **Why:** the hardware-token signer isn't built yet (`os/update/README.md`). This unblocks signed releases now and keeps the 2-of-3 and offline rules.

## D-011 · F-25 / #214: the hardware order is phased
**Date:** 2026-11-14 · **Decided by:** Zeus
- **Now:** a Raspberry Pi 5 16 GB and a Pi 5 4 GB, each with an NVMe HAT, the official 27 W PSU and a case, plus a spare SSD for the bootc test.
- **Jetson Orin Nano Super:** once NVIDIA Inception (D-006) answers, or by G2.
- **Meshtastic/LoRa radios and the Zigbee/Thread dongle:** when TAK is unparked.
- Serials go in the inventory (LT-X86-00), never in the public repo.
- **Why:** the smallest order that meets the Pi soak start (2026-12-11) and the bootc test.

## D-012 · Z-40: four scoring rules are fixed before the bootc Pi test
**Date:** 2026-11-14 · **Decided by:** Zeus
- **Z-40 = (a):**
  1. The tie-break counts rows across the full table, and a draw comes back to Zeus.
  2. "Experimental" vendor support with a documented path scores 3 (`doc-only`) until W2-HW-3 measures it.
  3. "Proven in production" (C4) is scored on the base layer.
  4. No third candidate may enter a tie.
- To be copied into `research-output/evidence/scorecard-weights.md` §8 before LT-PI5-02 runs.
- **Why:** under D-007 these rules only decide how a bootc pass is read. Fixing them before the result is known keeps the reading fair.

## D-013 · Z-10: the bootc test on a real Pi 5 (W2-HW-3) is approved
**Date:** 2026-11-14 · **Decided by:** Zeus
- **Z-10 = (a):** LT-PI5-02 runs before G1 (2026-12-13), on the 16 GB Pi with its own SSD or card, after D-012 is logged. bootc stays the year-2 Industrial profile (D-007).
- **Why:** this is the test for D-007's own reopen condition. A fail confirms Debian; a pass reopens D-007, read under D-012.

## D-014 · #253: VMs, a web terminal and Tor (as an optional app) are built now
**Date:** 2026-11-15 · **Decided by:** Zeus
> "i want the 013 now and its needs to be something we build now" · "lets do it as optional please but lets add it now" (said to the Opus gate, recorded on PR #271; this replaces the 2026-11-14 "later" answer for VMs and Tor)
- **Virtual machines: build now (#281).** Measure on real KVM hardware first (LT-MACH-2 on the Beelink). The runtime follows F-56's default, with KubeVirt as an optional signed extension; it goes back to Zeus if LT-MACH-2 fails. Off by default; x86 hubs with KVM and ≥ 16 GB only, never on a Pi. Every machine action waits for owner approval; agents may only request.
- **Web terminal: build now (#273).** Owner-only, behind a passkey with re-auth, inside the rescue console, with every session audited. Off by default and never reachable by agents, the SDK or AI tools. It stays disabled until passkey sign-in exists (#236).
- **Tor: build now, as an optional Market app, never in the core OS (#284).** A remote-access fallback for homes behind CGNAT.
  - An onion service for the dashboard only, with Tor client authorization required (per-device keys) and normal sign-in behind it.
  - Never an outbound proxy for apps, agents or AI (`SocksPort 0`).
  - Installed and removed only by owner-approved actions. Its egress lives in the app's own NetworkPolicy, so the core keeps default-deny egress.
- **Why:** Zeus wants all three in the product now. The guardrails keep the locked rules: small boxes, AI never actuates without approval, default-deny egress.

## D-015 · F-34: Kanidm runs as a host service on the hub OS
**Date:** 2026-11-19 · **Decided by:** Zeus
> "F34 YES ON THE HUB OS" (in chat, while lane 4 was being finished)
- **F-34 = host service:** Kanidm (BD-03) runs as a systemd service in the hub's OS image, not as a chart inside k3s. This settles ACCT-D2 in `docs/umbrel2/accounts.md`; the `kanidm` chart listed in research 30's file tree is not built.
- **Why:** sign-in must keep working when k3s is down or being updated, which is when the owner most needs to get in.
- **Unblocks:** UMB-ACCT-1 (the Kanidm lab test) and CORE-SEC-10. #236 (SEC-SSO-01) still waits on UMB-ACCT-1 and #139. Background: `docs/learning/founder/06-kanidm-and-single-sign-on.md` (PR #399).

## D-016 · The dashboard is a desktop, not a console: wallpaper, windows, dock
**Date:** 2026-11-20 · **Decided by:** Zeus
> "what if we wanted to change this immediately to this particular layout?" · "Do it now !" (said in a Claude session after comparing OneMind with umbrelOS 2.0.1 in a lab VM; [docs/learning/umbrelos-2-teardown.md](learning/umbrelos-2-teardown.md))
- **Desktop is the default frame.** `/` is the wallpaper desktop: greeting, "Needs you", widgets, your apps. Every other screen (Market, Approvals, Settings, Nodes, …) opens as a window over the wallpaper, keeps its own URL, and closes with ✕ or Esc back to the desktop.
- **The dock is the main navigation.** The same items, roles and badges as the old sidebar, plus the apps pinned on Home. On phones it replaces the bottom tab bar.
- **The sidebar stays as the "Console" view,** one click away in the top bar and remembered per person.
- **This replaces** IA §1 "sidebar on desktop, bottom tabs on phones" and `docs/strategy/umbrel-parity.md` PU-04 "a dock is not proposed".
- **Unchanged:** every action is still a request, approvals still come first on Home, and freshness pills still show. umbrelOS is studied for the pattern only (PolyForm NC): no code, asset or text is copied.
- **Why:** umbrelOS 2.0.1 runs on the same base as OneMind (Debian 13, A/B updates). What makes it feel like an operating system is its desktop frame. OneMind's sidebar made it read as an admin dashboard.

## D-017 · F-45: Samba file sharing is built into the OS image
**Date:** 2026-11-20 · **Decided by:** Zeus
> "Built into OS" (said in a Claude session, answering F-45 after the File sharing screen landed as PR #443)
- **Samba ships in the OneMind OS image** (Debian 13 package, GPL-3.0, a separate program; OneMind does not link to it). It is masked and off until an owner approves the first share.
- **The root host service runs it** (`onemindd host serve`, docs/leap/core/HOST-ACTIONS.md): it renders the config under `/data`, checks it, and reloads. It updates with the OS through RAUC, not through the Market.
- **Unchanged guardrails:** every share is an owner-approved action and AI can never request one; SMB2 or newer only, no guest access, one person's own credentials per share; reachable on the LAN and the OneMind mesh only, never from the internet.
- **This replaces** F-45's proposed default, a separately updatable system app `apps/samba`.
- **Why:** file sharing is a basic OS feature (umbrelOS treats it the same way). Built in, the box shows up in Finder and File Explorer reliably, and shares map directly to OneMind people without routing an app's network through k3s.

## D-018 · The D-016 desktop is the only front door; Backstage is retired
**Date:** 2026-11-21 · **Decided by:** Zeus
> "Backstage is retired everywhere; the D-016 desktop is the only front door, including developer and cluster tiers." (approved by Zeus in a Claude session on 2026-11-21, after the portal-to-OneMind front-door study)
- **One front door.** The D-016 desktop (wallpaper Home, windows, dock, Launchpad) is the only front door on every tier, including developer and cluster. Nothing ships a second portal with its own sidebar, theme or sign-in.
- **Typed lists, not a generic catalog.** What the old portal listed comes in as typed lists: apps, plugins, nodes, links, devices and people. Anything else goes to a private archive, outside this repo.
- **Dropped from core:** the Ops globe, OpenCost, the DigitalOcean page, GitHub cards, Tech Radar, Tech Insights, the Visualizer and DevTools. Any of them may return later as an optional plugin; none is built in core.
- **OneMind supersedes the portal, it does not copy it.** Only Backstage's open formats are reused (Apache-2.0, with attribution under D-001): the entity YAML for a one-time import and the docs-build approach.
- **Every change stays an approval request.** Agents read and request; only a person approves.
- **This supersedes** "Backstage stays a developer portal" in `docs/ARCHITECTURE.md` (Dashboard row) and `docs/APPS.md` (Infrastructure tier row), and the same wording in `research-output/24` Q141 and Q255 (those files are left as written; this entry is the pointer).
- **Tracking:** the front-door issues FD-00 to FD-20 (parent: FD-00).
- **Why:** two front doors break D-016 and the "every change is an approval" rule, and the portal's cloud-only pages do not serve a home or small-business box.

## D-019 · Z-18 / Z-19: Secure Boot uses the `efi` route with signed UKIs, plus an owner "sovereign mode"
**Date:** 2026-11-22 · **Decided by:** Zeus
> Recorded as the founder decision on [#148](https://github.com/onemindos/ONEMINDOS/issues/148) (IMG-01), answering Z-18 and Z-19.
- **The research recommendation stands:** x86 boxes boot through RAUC's `efi` route with signed unified kernel images (UKIs, the kernel, initrd and command line in one signed file), and OneMind's key is enrolled at the factory.
- **Sovereign mode:** an owner may take over their box's Secure Boot keys, with guard rails:
  - it needs physical presence at the machine;
  - it shows a clear warning first;
  - the key state is shown in the dashboard;
  - OneMind updates keep working when OneMind's key stays enrolled next to the owner's.
- **Test keys until the key ceremony.** Build and test with throwaway keys now; real keys come after the ceremony ([#153](https://github.com/onemindos/ONEMINDOS/issues/153), D-010).
- **What it changes:** #148 is no longer waiting on Zeus. Slot choice under Secure Boot, anti-downgrade and sovereign mode land as separate PRs on #148.
- **Why:** a signed boot chain is the default that protects most owners; sovereign mode keeps the box the owner's own without breaking updates.

## D-020 · Disk encryption: on by default with a TPM, opt-in with a passphrase without one
**Date:** 2026-11-22 · **Decided by:** Zeus
> Recorded as the founder decision on [#152](https://github.com/onemindos/ONEMINDOS/issues/152) (IMG-05, LUKS2 + btrfs).
- **With a TPM** (the chip that stores keys inside the machine): the data partition is encrypted by default and unlocks by itself after a restart. The recovery key goes into the emergency kit.
- **Without a TPM** (for example a Raspberry Pi 5): the data partition stays unencrypted unless the owner turns encryption on and accepts typing a passphrase at every restart. The setup screen says that plainly.
- **What it changes:** #152 is no longer waiting on Zeus; the TPM / no-TPM rule and the opt-in passphrase backend are built on it.
- **Why:** a home hub has to come back by itself after a power cut or an update restart.

## D-021 · iPhone push moves to 1.1; 1.0 ships with Android
**Date:** 2026-11-22 · **Decided by:** Zeus
> Recorded as the founder decision on [#208](https://github.com/onemindos/ONEMINDOS/issues/208) (UX-03).
- **1.0 ships with the Android app** (the founder's phone). The Apple Developer account, the push key and the content-free relay are 1.1 work.
- **What it changes:** #208 and the issues that wait on it move to 1.1. D-005 (content-free Apple push) still holds for when it is built.
- **Why:** the founder's phone is Android, and the Apple Developer account and push signing identity (F-4) are not in place.

## D-022 · An app's own tokens pass through the gateway; Fleetbase is packaged after that
**Date:** 2026-11-22 · **Decided by:** Zeus
> Recorded as the founder decision on [#824](https://github.com/onemindos/ONEMINDOS/issues/824) (Market: Fleetbase).
- **Fix the gateway first.** The app proxy treated an app's own `Authorization: Bearer` header as a OneMind token and rejected it, which breaks any app that uses its own tokens.
- **The rule (security-reviewed):** once the person is signed in to OneMind (a valid session cookie), the app proxy passes the app's own Authorization header through to that app only.
- **Then package Fleetbase** as #824 specifies.
- **Why:** the blocker is in OneMind, not in Fleetbase, and the same fix unblocks every app that brings its own sign-in tokens.

## D-023 · OpenVitals moves to 1.1, as a OneMind-built on-box copy
**Date:** 2026-11-22 · **Decided by:** Zeus
> Recorded as the founder decision on [#826](https://github.com/onemindos/ONEMINDOS/issues/826) (Market: OpenVitals).
- **Not part of 1.0.** The upstream code (GPL-3.0) sends document text to a hosted AI service and expects hosted email, storage and a worker.
- **Plan for 1.1:** once the local model router is in, build a OneMind copy from a pinned upstream commit with those parts replaced by on-box ones.
- **Nothing that sends health data off the box is ever packaged.**
- **Why:** so no health data leaves the box; packaging the upstream code as it is would send document text to a hosted service.

## D-024 · LoRa messaging: MeshCore in 1.0, the Meshtastic bridge in 1.1
**Date:** 2026-11-22 · **Decided by:** Zeus
> Recorded on [#131](https://github.com/onemindos/ONEMINDOS/issues/131) (NMD-06) and its LoRa messenger issues, and in the 1.0 plan's founder additions.
- **1.0 messenger is MeshCore** (MIT licence): in OneMind and in the Android app, both dock mode (a USB radio on the hub, [#740](https://github.com/onemindos/ONEMINDOS/issues/740)) and direct mode (the phone talks to its own radio over Bluetooth LE, [#865](https://github.com/onemindos/ONEMINDOS/issues/865)). The two-way proof needs a second radio ([#860](https://github.com/onemindos/ONEMINDOS/issues/860)).
- **Meshtastic is 1.1:** a bridge in its own GPL-3.0 repo feeding the Messages module ([#739](https://github.com/onemindos/ONEMINDOS/issues/739)).
- **Guard rails:** a radio only ever transmits on the owner's tap; agents only draft. OneMind never writes RF settings (region, frequency, power) in 1.0; the owner sets them once in MeshCore's own tools.
- **This replaces** D-011's "radios when TAK is unparked" for a radio the owner already has.
- **Why:** Zeus owns a LoRa radio, so D-011's reason to wait is gone. MeshCore's MIT licence fits D-001; Meshtastic is GPL-3.0, so its bridge lives in its own repo.

## D-025 · Service picks: Backblaze B2 behind neutral S3, Headscale, and no SMS provider yet
**Date:** 2026-11-22 · **Decided by:** Zeus
> Recorded in the 1.0 plan's founder additions ("Picks"), answering the B2-checkpoint picks.
- **Off-site backup: Backblaze B2**, reached through a provider-neutral S3 layer ([#870](https://github.com/onemindos/ONEMINDOS/issues/870)). restic already speaks S3; tests use a local S3-compatible stand-in, and the owner types the bucket keys himself.
- **Remote access: Headscale** (already on the hub in the image, #292). The neutral mesh layer in the gateway ([#876](https://github.com/onemindos/ONEMINDOS/issues/876)) serves Headscale; NetBird is not built.
- **SMS: no provider now.** The SMS alert channel is built behind a provider-neutral adapter and tested with a fake transport only ([#869](https://github.com/onemindos/ONEMINDOS/issues/869)). Twilio may come later; the real text proof waits for that pick.
- **Why:** the code stays provider-neutral so an owner can switch providers, and the picks let the B2 services wave build without waiting.

## D-026 · Backstage is kept and runs on OneMind; custom apps are first-class
**Date:** 2026-11-25 · **Decided by:** Zeus
> "no we are not going to retire we are acually going to move it over after we have it stable not removing" and "for the move it over; when the OS is done I want to run it on the OS, also keep in mind I want to be able to run custom apps in OneMindOS not just marketplace apps so people can deploy anything they want through our process, etc" (founder, in a Claude session on 2026-11-25; quoted as written).
- **Backstage is not retired or removed.** When the OS is done, the founder's Backstage portal runs on OneMind OS. This amends D-018: its "Backstage is retired" part no longer holds. The rest of D-018 and D-016 is unchanged.
- **FD-00 ([#518](https://github.com/onemindos/ONEMINDOS/issues/518)):** its retirement and shutdown steps no longer apply.
- **The move comes after the OS is done.** It is not a 1.0 gate.
- **Custom apps are first-class.** People can deploy any app they want, not only Market apps, through OneMind's own gated process (every install is an owner approval). That path is built in [#643](https://github.com/onemindos/ONEMINDOS/issues/643) (pack, sideload and publish) and [#252](https://github.com/onemindos/ONEMINDOS/issues/252) (deploy a custom app from a Git repo).
- **Why:** the founder wants to run Backstage on the founder's own OS, and wants people to be able to deploy anything they want through OneMind's process, not only what the Market lists.

## D-027 · Permission modes: approve in advance, bypass only for low-risk digital actions, physical actions keep a person or a certified safety control, biometrics for certain actions
**Date:** 2026-11-25 · **Decided by:** Zeus
> "i agree with the assement of your flagging and i agree ; approve in advance, bypass only for low risk digital actions and robotics and anything physical always keep a person or a certified safey control. make sure the gateway is prep for this we also need add biomertics something up for certain actions we need to keep face id and finger printing,etc whatever the device provides in the future we will add our own custom devices but certain actions will require thismetc" (founder, in a Claude session on 2026-11-25; quoted as written). It answers a flag raised on his earlier request: "i thinking for the gateway and permissions we should have settings for that like always ask, bypass permissions like claude has,etc the agent can be automatcally approved for certain actions once in the future the same thing for the robotics and humans,etc." (quoted as written).
- **The flag he agreed with said:** a standing approval is a human approval given in advance, and it is scoped, limited, expiring, revocable, audited and notified; bypass is only for low-risk digital actions inside a sandbox; robotics and anything physical keep a person or a certified safety control in the loop.
- **Approve in advance.** An owner can approve a kind of action ahead of time. That standing approval is still a human approval. D-027 confirms the standing pre-approval design already in `docs/architecture/AUTOMATION.md` (§3.2 to 3.3: owner-only `policy.create` with a passkey, a count per period, a required expiry, a never list; the code caps the expiry at 90 days) and [#771](https://github.com/onemindos/ONEMINDOS/issues/771).
- **Bypass only for low-risk digital actions,** inside a sandbox. Bypassed actions stay in the audit log, as every auto-approved action already does (`docs/architecture/AUTOMATION.md` §3.4).
- **Robotics and anything physical always keep a person or a certified safety control.** Bypass never covers a physical action. The existing rule that a physical action is approved by a person each time and never by a standing approval ([#723](https://github.com/onemindos/ONEMINDOS/issues/723); build brief) is unchanged. Whether a certified safety control may ever stand in for that per-command approval is an open question for the founder.
- **Biometrics for certain actions.** Certain actions require the verification the person's device provides (for example Face ID or a fingerprint), and later OneMind's own devices. This builds on the passkey (WebAuthn) step-up the gateway enforces today for physical actions and identity approvals, which the contract makes required for high and critical risk once passkeys exist ([#528](https://github.com/onemindos/ONEMINDOS/issues/528)). WebAuthn tells the gateway that the person was verified on the device, not whether by face, fingerprint or the device PIN.
- **Earlier owner-approval rules are unchanged:** D-008, D-014, D-017 and D-026, and the never list (for example restore, key rotation, `policy.*`, removing a node). "Low-risk" never covers them.
- **The gateway must be prepared for all of this.**
- **This refines the locked rule "AI never actuates without human approval":** approvals given in advance count as human approval, and the one exception is bypass for low-risk digital actions.
- **Still to define (design in progress):** which actions are low-risk, and which actions need biometrics.

## D-028 · Gateway permission defaults, biometric levels and recovery
**Date:** 2026-11-25 · **Decided by:** Zeus
> Answers given in a Claude session on 2026-11-25 to the open calls in the gateway permissions design (quoted as written where short): "yes but we can change at most 30 days ,15 days or 7 days we choose"; "yes always ask"; "maybe add the different options maybe a forever version is okay like 14 days if unsed options for 30,90,180 and forver"; "yes agreed we can also allow to modify in os"; "yes and anything related to security"; on recovery, "keep in mind the user is going to have their data on this box so its important that they can access and not lose anything", and a trusted person "shouldnt need [in] person but can be added in some way as a legacy users,etc something that apple does ... super encrpyed mode that require you to confirm terms and download a secret or recovery mode ... we can also include the process of in person as well"; and for the rest, "go with your recommendations on gateway and nats". Builds on D-027 and settles its "still to define" items on biometrics and bypass.
- **Every new agent, app and person starts on "Always ask".** Nothing can be loosened before the owner has a passkey.
- **Remembered approvals** last 30, 90 or 180 days or forever; the default is 30 days, with "end if unused for 14 days" on by default and a review reminder at 90 days. Forever is only for T0 and T1 actions: never T2 and up, never a hard-floor item, never `accept_injection_risk`. A forever rule is always listed, ends in one tap, and pauses when the agent's identity or token changes. This replaces the 90-day cap in `MAX_POLICY_DAYS` (`policies.py`) and the one-year caps in `docs/architecture/AUTOMATION.md` §3.2 item 7 and `docs/leap/core/AUTOMATION.md` §4 for remembered approvals.
- **Agents write Notes only under a Notes rule** (F-6 = b, decided earlier the same day). Notes an agent wrote count as outside text for the next agent that reads them.
- **App installs:** `sensitive` only for a named, verified-catalogue `app.install`, at most 30 days (the owner picks 7, 15 or 30), with a notice on every use. This changes the contract §12.3 ceiling. Not available to iPhone-only households until 1.1 push (D-021).
- **Agents that read outside text on their own** (web, email, files) are always treated as tainted; the owner may accept the risk per action type.
- **Biometric levels:** L1 = device user verification (today's passkey); L2 = an authenticator whose make and model the gateway can prove, bound to one device (the default for "requires biometrics"); L3 = a biometric-only authenticator (owner opt-in per action). L2 covers destructive and physical approvals, every security-related setting, break-glass, and permission modes and rules, with one exception: an L1 key may create a dated T0 (read-only) "Approve and remember" rule; T1 and up, any Forever rule, loosening a mode and bypass need L2. Adding an authenticator, approver or contact is L2. Revoking a key, rule or token, removing a contact, Stop and every tightening stay L0, so a lost key can always be cut off from a password sign-in. Synced passkeys count as L1 only. The owner can edit the per-action table in Settings; editing it needs L2 and cannot go below each row's minimum. The phone key may approve destructive or reboot actions only as an L3 key, never physical ones. Before the first L2 key exists, an L1 key plus a confirmation at the box stands in (at the box only; never for physical actions; remote approvals stay at L2). No biometric data is ever stored.
- **Rules stay as database rows** in the gateway; no outside policy engine for now.
- **Bypass** (closes D-027's other open item): T0 and T1 only, inside a sandbox the gateway can prove, at most 8 hours, L2 to start.
- **Extra approvers** (1.1): per action type, never their own requests, never radio transmit, never destructive types (owner only). Physical actions stay owner-only until #1107. This is narrower than option N-5 in the design doc (which let the owner opt an adult in per destructive type), by the founder's choice: he was shown "Can a 1.1 approver approve irreversible actions? (no, owner only)" and answered "go with your recommendations".
- **Recovery puts the owner's data first.** Reading, exporting, restoring and unlocking the disk never depend on a strong key. Ways back: a second key; the printed recovery kit at the box (immediate full access); recovery contacts, including people outside the household, who confirm remotely or in person (up to 5) without ever getting data access (the owner picks each wait from set options; defaults in brackets: a cooling-off after adding of 3, 7 or 14 days [7], then a wait of 24, 48 or 72 hours [24, rising to 72 automatically if a strong key was used recently]); remote recovery with a 72-hour or 7-day wait [72 hours] that only restores remote high-risk approvals. No path deletes data or bypasses disk encryption. The disk recovery key goes into the printed kit (as D-020 already says; for the kit path only: shown once, printed, never stored; the general recovery-key route stays off). The kit path at the rescue console extends D-008 (the console's sign-in), and the kit no longer requires a backup destination, and the rescue console no longer dead-ends for an owner who has lost every passkey.
- **Legacy contact:** after a claim with a 30-day wait (owner picks 14 to 90), notices and owner inactivity, and a second person's confirmation (another legacy contact or a household adult) when one exists, the contact gets a read-only export of the owner's personal data. The export window is 12 months; the data is never deleted afterwards. Who owns the box after death is for 1.1.
- **Advanced protection (opt-in):** the owner types a confirmation of the terms and keeps a recovery key; personal files go into a vault the box cannot open alone. Standard mode does not protect a stolen whole box beyond the sign-in screen; Advanced protection and Secure Boot are the answer for that.
- **Still open:** a certified safety control standing in for per-command approval of physical actions (#1107, decided when there is a robot).

## D-029 · The gateway decides; NATS enforces and carries
**Date:** 2026-11-25 · **Decided by:** Zeus
> "go with your recommendations on gateway and nats" (founder, in a Claude session on 2026-11-25), after the NATS role review; he also asked whether adding NATS to the gateway or leaving it custom was the move, and the answer recorded here is both: the custom gateway decides, NATS enforces.
- **The gateway is the only decision point; NATS enforces and carries what the gateway signed. Every NATS identity mirrors a gateway principal. Nothing on NATS approves.**
- **How NATS learns who may connect:** today's gateway-written static config now; later a hybrid where machines and hub services keep their own keys and agents, apps and devices go through a NATS auth callout to the gateway; operator/JWT mode only when there is more than one hub.
- **"Stop everything" also cuts AI agents off the bus** until the owner resumes.
- **Audit witnesses:** other OneMind machines always, the owner's phone when online, and the backup as the last copy.
- **Apps get their own bus accounts in 1.1,** opt-in per app and approved at install; the MQTT listener (#199) also comes in 1.1, only for apps that declare it. In 1.0 apps use the gateway relay only.
- **Machines enforce a signed stop and revoke snapshot while offline.** It can only ever add a "no".
- **A per-box fabric root key,** owner-held and never a OneMind-held key (D-019); separate from OneMind's release root (#153, D-010). It is made at first boot, its backup goes into the D-020 emergency kit, and machines pin it when they join. It signs only key rotations and revocations; under it sits one key per purpose (jobs, policy snapshot, audit head, callout issuer), each with its own `kid`.
- **First fix:** on a joined machine, local programs must sign in to NATS (today they do not).

## D-030 · Kanidm: one sign-in name (onemind.local), passkeys only for new people, version 1.12.1
**Date:** 2026-11-25 · **Decided by:** Zeus
> "kandim - 1.yes 2.yes 3.yes" (founder, in a Claude session on 2026-11-25), answering the three recommendations of the Kanidm lab result (UMB-ACCT-1 run 2, PR #1141, "Anything Zeus must decide"). Settles F-33.
- **1. One canonical sign-in name: `onemind.local`.** It is Kanidm's domain and so the passkey RP ID. At home and over the mesh the hub is reached under that name or a sub-name of it, so one passkey works everywhere (lab PK-1 to PK-7, PK-9). It is fixed before the first owner enrols, because changing it later breaks every passkey. Option (b), a second passkey per name, is not available inside one Kanidm. Still open: whether real phones resolve `onemind.local` over the mesh (UMB-ACCT-13), and who answers DNS for it at home and on the mesh (CORE-NET).
- **2. Passkeys only for people invited from now on.** Every new invitee joins a Kanidm group with the account policy `credential-type-minimum = passkey`, which blocks a new password or TOTP for them (lab AK-8c). People who already have TOTP keep it, as a fallback only; the policy does not remove it (AK-8b). This answers the failed TOTP-replay criterion (AK-8) for everyone new and fits B1 ("passkeys first, TOTP only as a fallback", `docs/umbrel2/accounts.md` §3.2).
- **3. Kanidm moves from 1.12.0 to 1.12.1** (upstream 2026-11-13, "Security: HIGH": an unauthenticated denial of service through SCIM filter parsing). Pinned in `os/versions.lock.yaml` (`identity.kanidm`).
- **Amended by D-034 (2026-11-27):** point 2 (passkeys only for new people) is replaced by D-034's simple sign-in; the provisioning plan's `onemind_passkey_only` policy must change before Kanidm ships (see D-034).
- **Where it is built:** `os/identity/kanidm/provision.yaml` (the plan CORE-SEC-10 runs when it installs `kanidmd`). Re-run AK-1 to AK-10 on 1.12.1 when the image carries it.

## D-031 · The first key ceremony runs on YubiKeys, in Step 5
**Date:** 2026-11-25 · **Decided by:** Zeus
> "also we are going to be doing yubi key" (founder, in a Claude session on 2026-11-25), answering whether the first ceremony uses the three USB sticks of D-010 or his three YubiKeys. Earlier the same day: "i want to include the key ceremony in step 5 to be able to test updates as well."
- **This changes D-010 in one point:** the first ceremony creates the three root keys **inside the founder's three YubiKeys** (any two sign), not on encrypted USB key files. The secret keys never leave the devices. Three keys, any two sign, kept in three places: unchanged.
- **D-010's later rotation onto hardware keys is no longer needed,** because the keys start there. What replaces that rotation as the drill Z-04 asks for is not decided here; it stays open for the founder.
- **The ceremony is part of Step 5** (the install on the daily hub), so the first real signed update can be installed on that box and then rolled back. That a tampered, wrong-key or older update is refused is proven before that, with throwaway keys on a virtual machine (#1188).
- **The key holders run it with their own hands.** No AI agent ever holds, sees or types a real root key or PIN. Agents prepare and rehearse the script with throwaway keys only (YubiKey path: #1172; signed-update test: #1188; runbook: #1178).
  **Updated 2026-11-27 (Zeus, founder call):** sole key holder; three YubiKeys in three different places; a PIN is never stored with its YubiKey.
- **Before the real run:** one rehearsal on a spare YubiKey, because the YubiKey steps are still marked UNVERIFIED until then.

## D-032 · OneMind is TAK native: a native CoT bridge on the OneMind map; TAK Server and TAKX as optional apps
**Date:** 2026-11-26 · **Decided by:** Zeus
> "do something like TAK server and even TAKX maybe or add TAKX as apps and TAK server built in so we can use the power of it ... native cot" and later the same day: "send up and a native cot bridge please it will also connect to our map as well native one mind map we have inside of onemind build a pr for it and explain it in detail so we can later add it in and maybe make it as a plugin? or as native as we can i guess as we can say onemindos is tak native" (founder, in a Claude session on 2026-11-26; quoted as written).
- **OneMind is TAK native** through a **native CoT (Cursor on Target) bridge**, built as close to the OS as possible, that connects to the OneMind map.
- **TAK Server and TAKX are optional apps,** not part of the base image. This changes his first "TAK server built in": between the two quotes he agreed, in the same session, to the recommendation that TAK Server and TAKX become optional Market apps and that OneMind gets a native CoT bridge instead (his exact words for that agreement are not recorded here; this sentence is the recording agent's summary). Reason given to him: both are GPL-3.0, so under D-001 they are packaged in their own repos, as the Meshtastic bridge is under D-024.
- **Unchanged:** AI never actuates without human approval (D-027, D-028); the gateway decides and NATS enforces (D-029); no GPL code in OneMind's Apache-2.0 code (D-001).
- **Still open** (design and questions in [docs/architecture/TAK-NATIVE-COT-BRIDGE.md](architecture/TAK-NATIVE-COT-BRIDGE.md) §13): built-in service vs plugin packaging (the design recommends a native built-in, off by default); 1.0 or 1.1; whether PLAN-E14 and D-011's "TAK parked" are unparked as a whole; default feeds; which TAK Server to link first; per-person sharing rules; TAK Protocol v1 (protobuf); whether TAKX is packaged; CoT over LoRa.

## D-034 · Simple sign-in with optional passkeys

**Date** 2026-11-27 · **Decided by** Zeus · Refs #1232 · Refs #234

This amends D-028 and point 2 of D-030. A person can choose a password, a password and an authenticator app, or a passkey. We recommend passkeys and keep the Kanidm passkey domain `onemind.local`. The separate Kanidm provisioning change must replace `credential-type-minimum = passkey` with a policy that accepts both password-only and password plus authenticator codes for new people. Check whether the `any` setting meets both requirements in the lab and rerun the credential checks in #1163.

- At home, a password alone covers reading and reversible actions. From outside, including the mesh, sign-in needs an authenticator code with the password or a passkey. New passwords need at least 12 characters, with spaces allowed and no character-mix rules. The gateway keeps scrypt password hashing, limits failed attempts, and accepts each authenticator code once.
- L1 means a fresh check with both the password and an authenticator code, or a passkey that confirmed its user. L2 means a proven key, or L1 plus the six-digit code visible on the box's own screen when confirming locally. L2 from outside still needs a proven key. L3 and action-specific safety floors stay in effect. Always ask remains the starting mode. Owners can loosen rules or approve actions once they meet the required proof, regardless of whether they enrolled a passkey.
- On first run, the owner types the six-digit setup code from the box's screen and chooses a name and password. They can add email, an authenticator app and a passkey as optional steps. The owner downloads or prints the recovery kit and confirms they saved it before setup can finish. Family members get a one-time invitation link or QR valid for 24 hours and set their own passwords.
- The box can send verification codes and optional notices through the owner's configured SMTP channel. Email never grants sign-in or a password reset.
- To reset a forgotten password at the box, the owner uses the screen code and a recovery-kit code. A reset leaves the data and disk encryption intact. To recover remote high-risk approvals, an owner who can still prove L1 uses the kit code, waits 72 hours and then enrols a proven key. The remote path only restores approvals under D-028.

## D-035 · OneMind's own apps: complete inside the OneMind app, foundation first, solid licences, one repo, API/CLI/MCP native
**Date:** 2026-11-26 · **Decided by:** Zeus
> "lets do it !!" (founder, in a Claude session on 2026-11-26), accepting the design review in [`docs/design/ONEMIND-APPS.md`](design/ONEMIND-APPS.md) (PR #1289). Earlier the same day: "these apps … will be ours forever and it'll be one of our main moats … make sure the licensing is solid … when the person uses the OneMind apps like Android, iOS and anything else they will have function and 100% use of the app within the OneMind app … confirm if they should be in the same repo which I think is the move", and "every app should be API, CLI, MCP native, period."
- **Every OneMind app is complete inside the OneMind app on every platform** (web and desktop, Android, iOS, the headset later): it works offline, uses the device properly and never shows an engine's web page. It builds on D-003 (one app with modules); it does not change it.
- **Every app is API, CLI and MCP native:** a typed REST API in the public OpenAPI, an `onemind <app>` CLI group, and MCP tools (read tools, plus request-only tools that a person approves), all in the same PR as the app.
- **The foundation comes before the apps:** OneMind Sync (D-033; offline store, outbox, conflict copies), the screen schema and web renderer (#641), the phone renderer (#642), the device bridge, and an app template. Reminders is the first app built on it, as the proof.
- **Engine licence rules:** the phone and desktop app binaries contain only permissive licences (MIT, BSD, Apache-2.0, MPL-2.0, and public-domain or CC0 dedications such as SQLite's). The phone's own system frameworks (Android `android.*` APIs, Apple frameworks) are part of the OS, not bundled code, and are allowed. Bundled closed-source SDKs are not, Google Play Services included, so OneMind works on phones without Google (clarified 2026-11-26 for #1290). Engines we will change deeply are permissive. GPL or AGPL engines run only unmodified (or with changes published in a public fork), in their own container, behind a standard protocol, with the data in open formats. Never: non-commercial-only APIs, "testing only" builds, features locked to a paid edition, someone else's trademark. Every engine goes in one register.
- **One repo for everything OneMind writes;** an engine fork, if ever needed, lives in its own repo under the onemindos org.
- **Still open for the founder:** the weather source (the Open-Meteo free API is non-commercial only), Passwords (Vaultwarden or our own), the office engine (LibreOffice proposed), and the app names.

## D-036 · Open data export is a standard for every app, forever
**Date:** 2026-11-29 · **Decided by:** Zeus
> "i want all types to be offline friendly on the box including the notes meaning any apps we have if a person wants to export their data is it should be structured in a format that allows them to export and save it and move where ever they want. this is not a feature this is a standard and forever rule" (founder, in a Claude session on 2026-11-27; accepted with "Yes do it" on 2026-11-29).
- **It applies to every app that keeps data through OneMind:** the built-in apps, custom apps made from the OneMind template, and community apps that store data through the gateway (D-039). For Market apps that run their own engine, the Market page says how that app exports its data, and the engine's data stays in an open format (D-035).
- **Everything lives on the box and works offline.** A person's data is never only in a cloud, a phone or an engine's private database.
- **A person can export all of their own data at any time:** offline, on the box, with nothing else installed, from the dashboard, the phone, the API and the `onemind <app> export` CLI command.
- **The export is open and documented:** Markdown for notes (attachments as files), iCalendar for calendars and tasks, vCard for contacts, CSV for tables, JSON with a published schema for everything else, and original files and photos with their details next to them. One export is one folder (or zip) with a `manifest.json` listing the app, the format version and a sha256 for every file, so it can be read, checked and moved without OneMind.
- **No app ships without it.** Every app's tests export a full set of data and import it back with nothing lost. The gate refuses an app PR without that test. Sovereignty checklist question 4 (`docs/design/SOVEREIGNTY.md`) becomes a hard pass, with no "written reason" way out.
- **No later feature, plan or paid edition can switch it off.** This builds on D-035's rule that the data is the person's, in open formats; it does not change D-035.

## D-037 · Sharing between hubs: OneMind users share items and asks with each other (designed in now, built later)
**Date:** 2026-11-29 · **Decided by:** Zeus
> "we also want to be able to share peer to peer with other onemindos users like shared notes,etc also like shared asks from different hubs" (founder, in a Claude session on 2026-11-27; accepted with "Yes do it" on 2026-11-29).
- **This moves "federation between separate households or sites"** out of "parked" (`docs/leap/core/FABRIC.md`, `docs/leap/README.md`) and into the plan. Build timing is not decided; the rules below apply from today so nothing built now blocks it.
- **Hub to hub.** Two owners connect their hubs with a signed invite that each owner approves. Nothing is shared by default.
- **Share one item or one list at a time** (a note, a reminder list, an album), as read-only or editable, and stop sharing at any time. Each hub keeps its own copy (D-036), so a person who leaves a share keeps what they had.
- **Shared asks:** a request from another hub lands in the receiving hub's approval queue, and that hub's owner decides. It never acts on its own (AI never actuates without human approval; D-027, D-028).
- **Edits several people make merge without losing any** (CRDT updates, Yjs as proven in spike 2 of `docs/design/ONEMIND-APPS.md`).
- **Ready now:** before OneMind Sync (D-033, #1299) ships, every record gets an ID that is unique across all hubs (made on the device as a UUID) and names the hub it was created on, and people are named as person-at-hub. That costs nothing today and avoids a data migration later.
- **Open for research:** the hub-to-hub transport and how hubs find each other (over the internet or the mesh), and how far sharing goes beyond items and asks.

## D-038 · Not used
This number was drafted for a tile-system decision and removed before merge: it is superseded by D-041 (the founder's Spaces decision, 2026-11-30). Apps live in Spaces. D-039 and D-040 keep their numbers so references stay stable.

## D-039 · Community apps combine OneMind's native features through the plugin doors
**Date:** 2026-11-29 · **Decided by:** Zeus
> "the community will also be able to build in their own apps and combine the native features if they need to its maybe through our plugin system" (founder, in a Claude session on 2026-11-27; accepted with "Yes do it" on 2026-11-29).
- **A community app is a plugin** (`docs/leap/dev/PLUGIN-SDK.md`, `docs/design/PLUGIN-UI.md`). It runs sandboxed (in its own container on the box, and in a sandboxed frame on its own origin in the desktop) and never reaches inside OneMind.
- **It uses OneMind's native features through the same doors as our own apps:** the public API, `@onemind/sdk`, the `onemind` CLI and MCP. It can read or add notes, reminders, files, map places or device features only with permissions the owner grants per app. Every new app starts on "Always ask" (D-028), and anything that changes something goes through the approval queue.
- **The same rules as our own apps:** D-036 export, the sovereignty checklist, and the D-035 licence rules for anything that ships inside OneMind's own app binaries.
- **The same starting point:** the app template (F5 in `docs/design/ONEMIND-APPS.md`), with Reminders as the reference app (`docs/apps/README.md`).
- **Open:** how community apps are published and found (owner catalogs, S3 in `docs/design/SOVEREIGNTY.md`), and review and signing for a community catalog.

## D-040 · On the record for later: a OneMind mobile OS, import and migration, and cloud connectors that keep an offline copy
**Date:** 2026-11-29 · **Decided by:** Zeus
> "at some point we are going to make a mobile distribution when the time comes even if its custom and it takes time", "in the future we will have cloud app route and native routes for importing when we want people to transition and also include a migration onboarding", and "in the future we will have external integrations from cloud apps where it syncs everything its saved everything in our format so just in case the cloud app disappears they will have their data all offline" (founder, in a Claude session on 2026-11-27; accepted with "Yes do it" on 2026-11-29).
- **A OneMind mobile OS, later, Android based** (D-021: Android first). Today's phone rules already prepare for it: no Google Play Services, push through the box (UnifiedPush), and our own location code (D-035, #1300), so the app runs on Android without Google.
- **Import and migration:** import routes from cloud apps (their export files or their APIs) and from native files, into OneMind's open formats, with a migration onboarding that walks a new owner through moving in. Every app first imports its own D-036 export, then the common formats of the apps people leave.
- **Cloud connectors keep a full offline copy:** when OneMind syncs with an outside cloud app, everything it syncs is also stored on the box in OneMind's open format (D-036), so the owner keeps their data if that service changes or disappears. The owner's own account and keys are used, connectors are optional and off by default (sovereignty checklist question 3), and AI reaches them only through the gateway.
- **None of this is scheduled.** Each becomes issues when it is planned. Until then, nothing built may make them harder.

## D-041 · The desktop is built from Spaces and kits
**Date:** 2026-11-30 (decided) · recorded 2026-12-03 · **Decided by:** Zeus
> "The desktop is built from Spaces and kits. A Space holds a place, its apps and widgets, and kits; the owner customizes it. Customization is key." Omarchy-style tiling and a fixed map home screen were considered and rejected.
- **A Space holds a place, its apps and widgets, and kits.** The owner customizes it.
- **Rejected:** Omarchy-style tiling and a fixed map home screen. This supersedes the tile-system draft (D-038, not used).
- **Built today (on `main`):** Spaces saved on the hub (#1372), named layouts per Space (changes fragments `codex-d4b-spaces-layouts`, `codex-a11-saved-space-layouts`), Space kits created from built-in kits or a shared kit file (#1404, A12), the interactive offline OneMap in the overview (#1416, A14), and the Spaces desktop as the default on a real hub (`fix-spaces-default-on`, #1479).
- **What this means for builders:** apps open in their own window inside a Space; new screens fit the Spaces model; no new tiling window manager.

## D-042 · The Synadia Agent Protocol is OneMind's agent wire; the gateway stays the decision point
**Date:** 2026-12-02 · **Decided by:** Zeus
> Founder-requested entry (Meta harness MH-0). The two flags below are decided by the founder's standing recommendation of 2026-12-02 ("go with your recommendations"). Design: `META-HARNESS.md` §2.4.
- **The Synadia Agent Protocol is OneMind's agent wire.** Agents talk to the hub over it. **The gateway stays the decision point** (D-029): nothing on the wire approves, and "AI never actuates without human approval" (D-027, D-028) is unchanged.
- **Permission questions always go to a person.** When an agent asks "may I do this?", the answer comes from a human on the Approvals screen, never from another model. OneMind's agent-to-agent guard refuses a model-written answer to a permission question. The hub tells permission questions from clarifying ones by the harness's known question shapes; **a question of unknown shape counts as a permission** (fail closed).
- **An agent keeps only its own machine's powers.** OneMind governs what it hands out (bus access, tools, data, devices) and contains the agents it installs (Market agents run sandboxed). For an agent it did not install, the Agents view says it acts on that machine with its own permissions and recommends the harness's permission mode. OneMind does not claim more control than that.
- **Not decided here (stay open in `META-HARNESS.md` §2.4):** the spec is a 0.x draft (pin 0.3, expect a migration); do not copy the spec text into this repo; the manual paste-a-key path stays for air-gapped setups.

## D-043 · Lane S starts: the signed-UKI route is the x86 default, rescue and whole-box restore come with it, one release path
**Date:** 2026-12-02 · **Decided by:** Zeus
> "recovery parition and one release path recommendations approved", "Recovery partition and whole-box restore with the Secure Boot lane?" and "launch what you need to do the work we need incluing the secure boot ! no more hesitation get it done" (founder, in a Claude session on 2026-12-02), answering the final review's founder items 1 and 2 and the Secure Boot sizing (UKI route with Secure Boot optional).
- **This builds on D-019; it does not change it.** Lane S (Secure Boot) starts now instead of last. It moves x86 boxes from the GRUB route to the signed-UKI route.
- **The signed-UKI route is the default for the x86_64-efi board** (`board.yaml` `boot: efi`, Lane S part S-B). The vm, cloud, cloud-proxmox, GPU (`x86_64-efi-nvidia`) and realtime (`x86_64-efi-rt`) boards stay on GRUB. The two routes never cross in an update (different RAUC compatible strings).
- **Secure Boot is optional on each box** (build default, see "Still open"). The signed UKI boots with Secure Boot off too, so a box can turn it on later without a re-install. Turning it on or off asks for the recovery key once (PCR 7 changes).
- **The rescue system on the recovery partition and whole-box restore are built with Lane S** (final review rv7 OS-16; the 1 GiB `onemind-recovery` partition is empty today).
- **One release path** (final review rv8 F2): one pipeline builds and signs releases, and the other becomes the step that promotes a release between channels. The founder asked the team to shape it for the long term; it can be revisited as OneMind grows.
- **Still open, built to these defaults (Assumed, needs Zeus):**
  - the db (kernel-signing) key lives in a GitHub Environment that only `main` can use, so nightly updates are signed without a person;
  - Microsoft's keys stay enrolled next to OneMind's;
  - PK and KEK stay offline (YubiKey slots or encrypted sticks; [os/update/KEYS.md](../os/update/KEYS.md) recommends sticks first);
  - Secure Boot is optional per box, as above;
  - the one key ceremony makes every key, Secure Boot keys included, after Lane S is green.
  The key plan is written once, in KEYS.md, as "Proposed, needs Zeus". Confirming or changing it there closes these points.
- **Why:** a box installed on the GRUB route would need a full-disk wipe and restore to get Secure Boot later, and the GRUB route's TPM unlock protects a pulled disk but not a stolen box (rv7 OS-05). The UKI route removes that debt now, without making Secure Boot a blocker for any box.

## D-044 · Mesh engine: Headscale plus our own hardened client build, inside every OneMind app, swappable
**Date:** 2026-12-03 · **Decided by:** Zeus
> Founder-approved on 2026-12-03 after the mesh engine comparison ([research-output/fabric/16-MESH-ENGINE-COMPARISON-2026-12-03.md](../research-output/fabric/16-MESH-ENGINE-COMPARISON-2026-12-03.md)). Builds on D-025 (Headscale) and "reach from anywhere" (2026-12-02); tracked in issue #1648.

**Terms.** The *mesh* is a private network between your devices, even when they sit behind home routers. The *control server* hands out addresses, keys and access rules (Headscale, on the box). The *client* is the program on each device that joins the mesh (the open-source Tailscale client). A *relay* forwards already-encrypted packets when two devices cannot reach each other directly.

- **Engine:** Headscale (our own control server, on the box) plus the open-source Tailscale client as **our own hardened build**. No Tailscale company servers, accounts or branded apps anywhere in the product.
- **Inside everything:** the mesh client ships inside every OneMind image and app: a system service on the box, `tsnet` (the client as a Go library) inside the desktop app, a VPN service inside the phone apps (Android first, then our own iOS VPN extension). A person installs only OneMind.
- **Next to NATS:** the mesh is the private IP network between devices; NATS (leaf nodes, accounts, JetStream) is the message layer on top. Neither replaces the other.
- **Swappable:** apps, dashboard and agents talk only to the gateway and `onemind mesh`, never to Headscale or the client directly.
- **Proof, not trust:** a CI check watches all outbound traffic from hub and node; any packet to a Tailscale company address fails the build, including with Headscale stopped.

**Why** (comparison of 2026-12-03, primary sources; `pw` = person-weeks):

| | Headscale + Tailscale client | NetBird | Nebula | Plain WireGuard, own control |
|---|---|---|---|---|
| Licences | BSD-3 (server, client, Android) | server AGPL-3.0 since 2025-08, apps GPL-3.0, CLA | MIT; mobile app has no licence file | ours |
| Through home NAT / carrier NAT | best: own relay on 443 | good, less proven | weakest: relays experimental | we build it |
| Company-server contact | can be turned off; fallback narrowed upstream in 1.106 | usage stats on by default | none found | none |
| Cost | 0.5 pw now, 1-2 pw own build | 8-12 pw | 14-20 pw | 30-50 pw + upkeep |

Anything the report could not confirm from a primary source stays labelled UNVERIFIED there.

**Risks**
- Tailscale Inc controls the client and protocol; a protocol change can break Headscale until it catches up.
- iOS: until our own VPN extension ships, iPhones need Tailscale's closed app pointed at the box.
- Upkeep: about one client rebuild and test per upstream release.

**Switch triggers** (review at each major release): the client licence or protocol stops being open; Headscale lags new clients by more than 6 months; patching costs more than replacing. Then evaluate Nebula or plain WireGuard with our own control service.

**First steps** (all tracked in issue #1648; PR #1650): bump the client to 1.106.3, add the "Headscale down" mesh test, a firewall stopgap, our own client build, and the outbound-traffic CI check.

## D-045 · Password-only approvals for now; the authenticator comes later (#1735)
**Date:** 2026-12-06 · **Decided by:** Zeus
> "Password only for approvals for now" (founder, 2026-12-06), after his lab box could not approve anything: the owner finished setup with a username and password only (passkeys and the authenticator are optional under D-034), and all four approve taps (a time zone, AdGuard Home, BentoPDF, Grafana) were refused with 401 because L1 needed a passkey or a password plus an authenticator code. Authenticator follow-up: [#1735](https://github.com/onemindos/ONEMINDOS/issues/1735).

This amends D-034's L1 for approvals only, for now.
- **What changes:** a person whose account has a password and **neither a passkey nor an authenticator** may confirm an approval by typing the account password again. It is asked for each approval, over a challenge bound to that action and its plan (no remembered window).
- **Which approvals:** only the tiers an L1 passkey approves by default, when no other row raises the action: T0 read, T1 reversible, T2 sensitive (for example `app.install`, a backup destination), T4 restart (for example a time zone, `system.restart`, `service.restart`), and data access.
- **Never with the password alone, though their tier is L1:** a factory reset, and everything that widens who or what can reach the box or its data: the hard floor's "grants access" list (data and host grants, plugin keys, agent resume, joining a machine, a machine's role, certificates, update settings, the recovery kit, agent browser sites, automation rules), SSH keys and turning SSH on, adding a mesh device or changing mesh reach, exposing an app publicly or on the mesh, opening a port and changing the network. These keep needing a passkey or a password with an authenticator code, or more. The founder can move types between the two lists (`PASSWORD_NEVER_TYPES` in `identity/levels.py`).
- **Same protections as password sign-in:** the same failure count and lockout (shared with sign-in), only from the person's own signed-in session (never an API or static token), and only on the home network, as password sign-in is (D-034; not over the onion address, the mesh or the internet). Each try is audited as `auth.step_up.succeeded` or `auth.step_up.failed` with `approval: "password"`.
- **What stays unchanged:** everything that needs L2 or L3 still needs a proven key (D-028): destructive actions (T3, including factory reset), physical actions, security settings and permission rules, high-risk administration (adding a key, approver or contact, a person's role, family invitations, the recovery kit), the verification table, network and firewall changes, OS update settings and rollback, signing-trust changes, a Red app and an owner override. The password never pairs with the box's screen code to reach L2. "Approve and remember" still needs a passkey or the phone's approval key. Accounts that have a passkey or an authenticator keep using it. Always ask stays the starting mode; AI never actuates without human approval.
- **Where:** the gateway (`identity/service.py`, `identity/levels.py` `PASSWORD_APPROVAL_ROWS`), the dashboard approval prompt and first-run setup note, and the phone app's approval card.

## D-046 · Password bootstrap: until a stronger factor is enrolled, the owner's password approves every action
**Date:** 2026-12-06 · **Decided by:** Zeus
> "all of them on password for now; we need to access the full feature set; later we can add the security, but keep this structure, and then we add 2FA and passkeys in permissions" (founder, 2026-12-06, after reading the list of action types D-045 covered and did not cover, in PR #1738). Follow-up for the authenticator and passkeys in Permissions: [#1735](https://github.com/onemindos/ONEMINDOS/issues/1735).

This builds on D-045 and changes D-028's levels in practice, for a password-only owner, for now.
- **The policy `password_bootstrap`:** while an owner's account has **no stronger factor** (no passkey of any level, no authenticator app, no phone approval key), typing the account password again for one approval, or for one owner change (a step-up), meets **every** verification level. That covers everything D-045 left out: destructive actions including factory reset, physical actions (still held to approve, by a person), security settings and permission rules and modes, the verification table, the hard floor's "grants access" list, SSH keys, mesh devices and reach, exposure, ports, the network, family invitations, recovery and legacy contacts, "approve and remember" (including Forever rules), Red apps and owner overrides. F-8 ("nothing is loosened before the owner has a passkey") counts this owner's password as the owner's proof.
- **The structure stays as code and data:** the D-028 level table, `PASSWORD_APPROVAL_ROWS`, `PASSWORD_NEVER_TYPES`, the hard floor's `GRANTS_ACCESS`, the proven-key types, the box-code path and the vouching rules for proven keys are unchanged. A password grant never vouches for a new proven key; that still takes a proven key or the box's screen.
- **It ends per account, at once:** as soon as that owner enrols a passkey, an authenticator or a phone approval key, the normal level rules apply to that account again, and the password reaches only what it reached before (D-045 with the policy off: nothing, because the account then has a factor to use).
- **One setting turns it off for the whole box:** `password_bootstrap` in the identity settings (`ONEMIND_IDENTITY_PASSWORD_BOOTSTRAP=false`). With it off, D-045 applies (password alone for L1 tiers only). Settings > Permissions says in plain words when it is in force: "Approvals use your password. Add an authenticator or passkey to protect high-risk actions."
- **Unchanged safety:** only the person's own signed-in session (never a static or API token, never an agent; agents can never approve), on the home network only, as password sign-in is under D-034 (not over the onion address, the mesh or the internet). The same failure count and lockout as sign-in. One single-use challenge per action and plan (or per exact owner change). Each use is audited with `factor: "password"`, `policy: "password_bootstrap"` and the level the action normally needs. AI never actuates without human approval; a physical action still needs a person's approval each time.
- **Not changed here:** shortening a recovery wait still needs a fresh passkey (`require_fresh_passkey`), and changing your own sign-in (password, authenticator) keeps its own checks.

## D-047 · Machine roles: what a machine can do, what its job is, which build it carries (the standard)
**Date:** 2026-12-12 · **Decided by:** Zeus
> "yes ... i agree with your plan do it" (founder, 2026-12-12 about 10:30 PM ET, to the plan below, relayed by Legacy AI as its item 56), after asking how hub, worker and leaf should be organized so that every machine in the world can be used. He asked for it to be the standard now.

One "role" word typed at install becomes **three separate questions**:
1. **What can this machine do?** The box works it out itself from its hardware (memory, disk, graphics, a screen or none) and reports it. It is never typed in.
2. **What is its job?** **Hub** (the brain: dashboard, sign-in, bus server, mesh), **worker** (the muscle: adds capacity and runs apps) or **leaf** (the outpost: a small or remote device that reports in). It is chosen **after** install, in the browser or on the box's own screen, and it can be changed later **without erasing** the disk.
3. **Which build does it carry?** The full build (with a screen) or the lean node image (`x86_64-efi-node`, PR #1861). It follows from 1 and 2; nobody has to know it in advance.

**Setup flow (the target):**
- **Every box installs the same way and comes up unassigned.** The installer stops defaulting to hub: its existing `setup` choice ("choose later in the browser") becomes the default. Typing a role at install stays possible for unattended installs (`onemind.conf`, cloud user-data, the installer prompt).
- **An unassigned box offers two choices:** "Start a new OneMind" (it becomes a hub) or "Join one". A box on the node image offers only Join.
- **Join** finds the hub on the network, suggests worker or leaf from the box's hardware, takes the short join code (`7KQ4-M2XP-9D3F`) as well as the long one (`onemind-join:v1?…`/`v2?…`), shows the match code on the box's own screen (not only on a serial console), and is approved on the hub, as today (FABRIC.md §4).
- **A role changes without erasing:** worker to leaf and back; a worker promoted to hub (which also covers a dead hub); a box rejoining after its hub was reinstalled. Worker ↔ leaf and rejoin come first. Promoting a worker to hub touches the box's data and identity (the CA, owner accounts, the database) and gets its own design before anything is built; until then moving the hub stays "restore the box onto another machine" (BACKUPS.md §7.3).

**Three ways for any machine to belong** (the architecture standard: [`docs/architecture/MACHINE-ROLES.md`](architecture/MACHINE-ROLES.md)):
- **Can run OneMind OS:** it becomes a hub, worker or leaf (PCs, mini PCs, Raspberry Pi, Jetson, servers, VMs).
- **Runs its own system:** it joins through a OneMind app (phones, tablets, Macs, Windows laptops).
- **Too small to run anything:** it connects through a nearby hub or leaf (sensors, cameras, radios, drones, robots, vehicles).

**Later, not now:** hubs linking to hubs (Home, Homestead, Village). D-037 already designs hub-to-hub sharing in; no hub-to-hub link exists in the code today (2026-12-12, read from code).

**What this changes elsewhere:** `docs/architecture/FABRIC.md` §2 says hub ↔ worker is not offered in phase 1; it now points here (promotion is planned, after its own design). `docs/leap/core/IMAGES.md` §3 (the wizard picks the role, hub first) changes in the PR that changes the installer and setup page. PR #1860 (hub-and-nodes track) and PR #1861 (node image) agree with this; #1860's table gains one line ("the job is chosen after install, D-047") when it next changes. Design issue: [#2354](https://github.com/onemindos/ONEMINDOS/issues/2354), with one sub-issue per build piece.
