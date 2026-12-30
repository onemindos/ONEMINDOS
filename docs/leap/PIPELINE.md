<!-- SPDX-License-Identifier: Apache-2.0 -->
# The live pipeline: use it, report it, prove it, fix it, update it

**Founder standard, 2026-12-05.** From the alpha on, OneMind OS is developed by running it for real on the founder's own devices, not by adding features in bulk. Every agent (Claude, Codex, GPT, Hermes or any other) follows this page. Landing rules (trains, quick merges) stay as in CLAUDE.md / AGENTS.md "How work lands".

## Why
OneMind was built fast: about 600,000 lines of code and tests in 24 days, mostly AI-written and tested on VMs. The tests prove the code does what its author intended. They do not prove a feature works when a person picks up the phone and uses it. Real daily use finds those bugs. The pipeline makes each real bug turn into a permanent test, and makes every fix arrive as an update, never a reflash.

## The two rings
| Ring | Where | Who acts | Gets a release |
|---|---|---|---|
| **Lab** | a OneMind VM on the R530 (Proxmox pool `ai-lab`), throwaway CI VMs, and the Dell Latitude 5540 during development (see below) | AI may install, break, reset and test freely (lab only) | first, as soon as a release is built |
| **Live** | the founder's own deployment: the Dell hub (once moved back, see below), the R530 production VM, the S24 phone, the Mac desktop app and every other joined device | the founder; AI reads only, and any change goes through the normal approval (AI never actuates without human approval) | after the same release has been healthy on the lab ring (24 hours by default, shorter for urgent security fixes with the founder's yes) |

**The Dell Latitude 5540 is in the lab ring during development** (founder decision, 2026-12-12). AI may install, test and use the lab tools on it (for example `scripts/lab-dev.sh`) like any lab box. It stays in the lab ring until the founder moves it back to live; from then on the live-ring rules apply to it again.

R530 power and host changes still need the founder's yes every time (see the r530 rules).

## The bug loop
1. **Report.** The founder says what broke, in plain words (chat, a GitHub issue, or later the in-app "Report a problem"). The issue gets the label `live-bug`.
2. **Look at the real device, read-only.** The AI pulls the redacted support bundle (`onemind system diagnostics`, `GET /v1/system/diagnostics`, owner only), versions of every client, logs and state. No change on a live device without the owner's approval.
3. **Reproduce in the lab** on the same release. If it only happens on the live device, write down why (hardware, data, network) in the issue.
4. **Write the failing test first.** Unit, integration, e2e or QEMU battery case, whatever reaches the bug. It must fail before the fix and pass after. It stays forever. Never weaken an existing test.
5. **Fix**, one issue per PR, `Refs #n`, change fragment, DCO sign-off, as today.
6. **Land** in a train (CI must be green on the exact head, quick merge rules unchanged).
7. **Release to the lab ring**, run the daily-task suite there, then **update the live ring** with the signed A/B update (RAUC; a failed health check rolls back on its own). Close the issue only after the founder's device runs the fixed release.

## No reflash after the alpha install
The Dell is flashed once, after the key ceremony, with the first signed release. Everything after that is an update: OS image (RAUC A/B), gateway and apps (k3s), phone app and desktop app (their own signed updates). Reflashing is only for disaster recovery, and that path is tested in the lab, not used on the live ring. A change that would force a reflash (partition layout, boot chain, key rotation) needs a written migration path and the founder's yes before it is built.

## The daily-task suite (what "it works" means)
A short list of things the founder does every day, run by AI on the lab ring every night and on every release candidate, across the box, the dashboard, the phone app and the desktop app:
1. Box boots and the dashboard opens; health is green.
2. Pair a new phone; the phone shows the box.
3. Approve an action from the phone (biometric).
4. Install an app from Market, open it, remove it.
5. Upload and open a file and a photo from the phone; see it on the desktop.
6. Take a backup, then restore one file.
7. Join the desktop app over the mesh from outside the LAN.
8. Take an OS update, then roll it back.
9. Pull the power during normal use; the box heals by itself.
10. Ask Legacy a question and get an answer with sources.

Each task is an automated check (Playwright for the dashboard, the Android emulator or the S24 over USB for the phone, the desktop app's own test driver, QEMU for power and update cases). The nightly run files one report; a red task opens or reopens a `live-bug` issue. Coverage is honest: automation proves that what passed keeps passing; daily use finds what nobody wrote a test for.

## Versions stay in step
Every release lists the box version and the phone and desktop app versions built with it. The clients show a clear message when they talk to a box version they were not tested with. The diagnostics bundle includes every joined client's version.

## How features still land
There is no total freeze. Fixes for `live-bug` issues come first. A new feature (for example XR, when the founder starts it) lands only when the founder picks it, and only if the daily-task suite stays green with it. Each feature adds its own daily task once the founder uses it.

## Cadence and cost
- Small releases, about weekly, plus urgent fixes. No large trains of unrelated work.
- CI droplets and the R530 run only when there is a real fix to prove (founder spend rule: only for real fixes and issues).
- One image first: `x86_64-efi` for the Dell. Other boards (Pi 5, Jetson, cloud, arm64) get their own bug passes later, each with its own lab VM or device.

## Later: air-gapped updates
Planned after the alpha: export a signed release to a USB stick, plug it into a box with no internet, verify the signature against the box's own trust root, show the change to the owner, approve, install, and roll back on a failed health check. Uses the same signed bundles as online updates; no new trust path.
