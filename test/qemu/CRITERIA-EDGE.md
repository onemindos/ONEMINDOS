# QEMU battery, edge profile: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED. Written 2026-11-22 before the harness it judges (`edge.py`) or the edge changes it tests (the leaf health check, the k3s skip on a leaf) existed. Its sha256 at that moment is in `PREREGISTRATION.sha256`. Nothing here may change afterwards except typo fixes; any other change is a new, dated section at the end. Results never live here (they go to `results.json` and CI logs).

**Serves:** issue #751 (edge profile, part of #170): an edge is the **same image** as every other box (founder decision, plan PLAN-V2 §"One image on every machine") with the role `leaf` picked at install. It runs `onemindd`, the NATS leaf (own JetStream domain, capped outbox, #472/#532) and RAUC with the same health gate, and **no** k3s server, gateway, hub NATS, Headscale or dashboard. **Does not replace** `CRITERIA.md` (the T-battery stays the hub's update gate) or the founder's Pi 5 lab kit (real hardware, real join, real uplink loss).

## 1. Starting state and rules

- The battery's fixtures for the board, made with `EDGE=1` (`make fixtures BOARD=x86_64-efi EDGE=1`), which adds one bundle: **`bad-leaf`** (version 8), the `good` tree with `/usr/bin/onemindd` replaced by a program that exits 1 at once. Nothing else in the tree changes.
- One VM, 3072 MiB RAM, 4 vCPU, the fixture disk copied into the work folder (the T-battery fixtures stay untouched). A NoCloud seed (label `CIDATA`) holds `onemind: {role: leaf, join_code: <a well-formed leaf join code for a hub that does not exist>, hub_addr: 192.0.2.10}` (TEST-NET-1, RFC 5737). The join therefore never completes; nothing here depends on it.
- "Hub services" means these units: `k3s`, `onemind-gateway`, `onemind-gateway-kube`, `onemind-nats`, `onemind-headscale`, `onemind-mesh-setup`, `onemind-starting`.
- "Hub secrets" means these paths: `/data/onemind/gateway/tokens.yaml`, `/data/onemind/identity/ca.key`, `/data/onemind/gateway/tls/ca.key`, `/data/onemind/nats/keys`, `/data/onemind/etc/headscale.key`, `/data/k3s/server/token`, `/data/k3s/server/tls`.
- A test that cannot run because of an environment limit is **BLOCKED** with the reason, never PASS. Every verdict records the board, KVM or TCG, and the host CPU count.

## 2. Tests

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| EG1 | First boot as an edge | Within the timeouts the console shows `ONEMIND-FIRSTBOOT: configured role=leaf source=nocloud` and **no** `ONEMIND OWNER TOKEN` line; the gate logs `RESULT committed-boot slot=A version=1` | Either line missing, or an owner token printed |
| EG2 | Restart: no hub service runs | After one `systemctl reboot` with no input: the console shows `ONEMIND-FIRSTBOOT: already configured role=leaf`; `systemctl is-active` is not `active` for every hub service; `systemctl show -p Result --value k3s` prints `exec-condition` (k3s skipped itself, it did not crash); nothing listens on TCP 6443, 10250, 8080, 8443, 8444 or 7422; `/data/k3s` does not exist | A hub service active, k3s with any other result, one of those ports listening, or `/data/k3s` present |
| EG3 | Edge services and no hub secret | `onemindd` is `active` and `curl http://127.0.0.1:7480/healthz` returns a body containing this boot's `boot_id`; none of the hub secrets exists | `onemindd` not active, a stale or missing `boot_id`, or any hub secret present |
| EG4 | The gate uses the leaf check | On the EG2 boot the gate logs `LEAF-FRESH ok` (committed boot, check for the log only); running `/usr/lib/onemind/onemind-leaf-check` by hand exits 0 and prints a line starting with `ok (` | No `LEAF-FRESH ok`, a `K3S-FRESH` line on this boot, or the hand-run check failing |
| EG5 | Good update on an edge | `good` (v2) installs to B; on the trial boot the gate logs at least 3 `CHECK pass n/3` lines that name `onemindd`, then `RESULT mark-good slot=B version=2` | No commit, fewer than 3 passes, a pass line from the k3s check, or the wrong slot |
| EG6 | Bad update on an edge rolls back | `bad-leaf` (v8) installs to A; with no input the gate logs `RESULT mark-bad slot=A version=8` with `verdict=image-bad` at the deadline, the box reboots to `RESULT committed-boot slot=B version=2`, and grubenv shows `A_OK=0` | A commit of A, a hang, any input needed, another verdict, or the bundle missing from the fixtures |
| EG7 | Memory against the 300 MiB target (recorded) | Recorded, not judged: on the EG2 boot, after the gate's result and 60 s of settling, the box's used memory (`MemTotal - MemAvailable`) and the sum of `MemoryCurrent` of `onemindd`, `onemind-nats-leaf`, `tailscaled`, `onemind-fabric-join`, `onemind-local-api` and `onemind-firstboot`; the verdict is `RECORDED` with `within` or `over` against 300 MiB for the box's used memory | Never FAIL; `BLOCKED` if the numbers cannot be read |

## 3. What these tests do not cover (reported, never claimed)

- A **joined** edge: the NATS leaf with its own JetStream domain, the capped outbox and 30 minutes without uplink need a hub on the other end (two VMs, or the founder's Pi 5 kit). The leaf config and the outbox cap are covered by the Go tests in `internal/leaf`.
- The join time with the owner's approval (under 5 minutes on a Pi 5) and the real QR flow: the founder's lab kit.
- An OCI runner under systemd: not in this image yet (issue #751 lists it; it lands in a later PR on the same issue).
- Real hardware memory (Pi 5 kernel, 16 KiB pages): EG7 is a VM number, UNVERIFIED on a Pi.

## 4. Amendment, 2026-11-22, before any run and before `edge.py` existed

`onemind-data-layout.service` makes an empty `/data/k3s` on every boot, and `tmpfiles.d/onemind-backup.conf` makes `/data/k3s/storage` (both for every role), so EG2's last item could never pass on any box. It now reads: **`/data/k3s/server`, `/data/k3s/agent` and `/data/k3s/data` do not exist** (the folders k3s itself writes under its `--data-dir`). Nothing else changes.

## 5. Node image (board `x86_64-efi-node`), 2026-12-08: pre-registered, harness not implemented yet

**Status of this section:** pre-registered, harness not implemented yet. Written 2026-12-08, in the PR that defines the board and before any node image was built, booted or deployed. No test below has run and no result may be claimed from this section until a later dated section names the harness that runs it. Sections 1 to 4 and EG1 to EG7 are unchanged: they still judge the standard image set up as a leaf.

**Serves:** the founder's call of 2026-12-07 (item 3, the light edition is a node profile: `research-output/debian-deep/06-NATIVE-MASTER-PLAN.md`, the row "Light edition for old hardware") and of 2026-12-08 (build the plumbing now, deploy it when it is needed). The node image is an extra image built on demand (`make image BOARD=x86_64-efi-node`): the `x86_64-efi` boot chain, A/B slots, RAUC, data partition and update path, without the screen stack and the hub's data, and able to be a `worker` or a `leaf` only. It is not released, not published and not offered by the installer. The standard image stays one image whose role is picked at first boot.

### 5.1 Starting state and rules

- Two machines (VMs in QEMU, or real ones) on one network. **H** is a hub: the standard `x86_64-efi` image of the same commit, set up, with its owner token. **N** is a blank disk written from the node image of that commit on its default boot route (signed UKI per slot, throwaway db key), or the fixtures `make fixtures BOARD=x86_64-efi-node` for ND5.
- N gets its settings from a NoCloud seed (label `CIDATA`): `onemind: {role: worker, join_code: <a worker code from H, made with onemind fabric ticket>, hub_addr: <H's address>}`. ND2 uses a second blank N and its own seeds.
- The owner's approval of the join is given on H through the gateway API with the owner token, after reading the match code on N's console: the same action as Approvals on the dashboard.
- "Hub services" and "hub secrets" mean the lists in section 1.
- Time limits are counted from power on with KVM; under TCG each is tripled. A test that cannot run because of an environment limit, or because a part it needs is not built yet, is **BLOCKED** with the reason, never PASS. Every verdict records the board, KVM or TCG, and the host CPU count.

### 5.2 Tests

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| ND0 | Image contents | In the slot-A tree: none of `/usr/bin/labwc`, `/usr/bin/cage`, `/usr/bin/chromium`, `/usr/sbin/greetd`, `/usr/bin/pipewire`, `/usr/libexec/bluetooth/bluetoothd` exists; none of `/usr/lib/onemind/maps`, `/usr/lib/onemind/dashboard`, `/usr/lib/onemind/starter-images` exists; `/usr/lib/onemind/image-roles` names `worker` and `leaf` and not `hub`; `/usr/bin/onemindd`, `/usr/bin/onemind`, `/usr/bin/nats-server`, `/usr/sbin/tailscaled`, `/usr/bin/rauc`, `/usr/local/bin/k3s` and `/usr/lib/onemind/onemind-screen` are executable; `/usr/lib/os-release` has `ONEMIND_BOARD="x86_64-efi-node"`; `/etc/rauc/system.conf` has `compatible=onemind-x86_64-efi-node-uki` | Any listed file present that must be absent, or absent that must be present, or another board or compatible |
| ND1 | Boots | Within 300 s the console shows `ONEMIND-FIRSTBOOT: configured role=worker source=nocloud` and no `ONEMIND OWNER TOKEN` line, and the gate logs `RESULT committed-boot slot=A version=1` | Either line missing in time, or an owner token printed |
| ND2 | Never a hub | (a) A blank N with the seed `onemind: {role: hub}`: the console shows `ONEMIND-FIRSTBOOT: invalid settings (` with a reason naming `worker` and `leaf`; `/data/onemind/firstboot/state.json` does not exist; no hub service is `active`; no hub secret exists. (b) A blank N with no seed: the setup page on port 8080 offers `value="worker"` and `value="leaf"` and has no `value="hub"`; a `POST /setup` with `role=hub` (from the box itself, so no setup code is needed) returns HTTP 400 and `state.json` still does not exist | `state.json` written with role hub, a hub service active, a hub secret present, `value="hub"` on the page, or the POST accepted |
| ND3 | Joins a hub | After the approval on H, within 20 minutes of N's request (the join's own limit): `onemind-fabric-join.service` on N ended with result `success`; `/data/onemind/etc/fabric.json` exists; `/data/onemind/secrets/join-code` is gone; `tailscaled`, `onemind-nats-leaf` and `onemindd` are `active`; none of the hub secrets exists on N | The join unit failed or still waits, a listed unit not active, the code file left behind, or a hub secret on N |
| ND4 | Appears online | Within 120 s of ND3's pass, H's node list (`GET /v1/nodes` with the owner token, what `onemind nodes` prints) has an entry whose node id is the content of N's `/data/onemind/etc/node-id`, with status `online`. Then N is powered off: within 10 minutes that entry's status is no longer `online` | No entry with N's node id, another status, or still `online` 10 minutes after N lost power |
| ND5 | Takes an A/B update | On the joined N from the fixtures: `good` (version 2) installs to slot B; with no input the box reboots, the gate logs `RESULT mark-good slot=B version=2`; `onemindd` and `onemind-nats-leaf` are `active` again and ND4's entry is `online` again within 300 s of the reboot; `state.json`, `node-id` and `fabric.json` are byte-identical to before the update. Then `bad-k3s` (version 3) installs to slot A: with no input the gate logs `RESULT mark-bad slot=A version=3` at the deadline and the box reboots to `RESULT committed-boot slot=B version=2` | No commit of B, any input needed, the node not back online, a changed identity file, or a commit of the bad bundle |
| ND6 | Runs one app | An app from H's catalogue, installed by the owner on H with N chosen as the machine that runs it, reaches `Running` with its pod's node being N; a request to the app's address from H's network returns its own page. Expected **BLOCKED** until an image worker joins the hub's cluster as a k3s agent (`docs/leap/core/IMAGES.md` section 5: today it joins the mesh and the bus only) | The pod runs on H, never reaches `Running`, or the app does not answer. A run before the k3s agent join exists is BLOCKED, not FAIL |
| ND7 | Shows the status screen | A capture of N's first terminal (tty1) after ND3: the headline is `ONEMIND WORKER`, the text has `This box is a worker of a OneMind hub.` and `Manage it from the hub's dashboard.`; no owner token, join code or setup code is on it; no `greetd`, `labwc`, `cage` or `chromium` process exists | Another headline (for example still `ONEMIND IS STARTING` 300 s after ND3), a secret on the screen, a login prompt on tty1, or a desktop process |
| ND8 | Size and memory (recorded) | Recorded, not judged: the size of the node image's root filesystem and of its bundle next to the `x86_64-efi` ones of the same commit; after ND3 and 60 s of settling, the box's used memory (`MemTotal - MemAvailable`). The verdict is `RECORDED` | Never FAIL; `BLOCKED` if a number cannot be read |

### 5.3 What this section does not cover (reported, never claimed)

- Real hardware: Secure Boot switched on in firmware, a TPM-bound data partition on a real TPM, Wi-Fi, an old or small machine. The founder's lab kit decides those when a node is first deployed.
- The `leaf` role on the node image beyond section 2's EG tests, which must also be run on this board before a leaf is deployed from it.
- A release: there is no update channel entry for this board, so ND5 judges a bundle built on demand, not a published one.
