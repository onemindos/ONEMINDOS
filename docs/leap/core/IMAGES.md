<!-- SPDX-License-Identifier: Apache-2.0 -->
# Images: every deployment boots straight into OneMind (CORE-IMAGE)

**Date:** 2026-11-12 · **Status:** built (x86_64-efi, arm64-efi, vm, vm-do and rpi5 from one Containerfile; rpi5 not yet booted on a Pi, §8); Jetson not yet · **Founder request:** 2026-11-12, "images for every deployment that boot straight into OneMind" · **Serves:** D-007, brief 30 B2.1/B2.2 (layers "… → gate → `onemindd` → …"), B4.2 (updater in the image), BD-DO-1, BD-08; contract `sdk/contracts/poc-v0.md` §1–§3 · **Tests:** `test/qemu/CRITERIA-FIRSTBOOT.md` (F0–F4, pre-registered) on top of `test/qemu/CRITERIA.md` (T0–T11)

> **Explain it like I am the founder**
> Before this change the image was a bare, safe Linux: read-only, A/B updates, k3s and the health gate, but no OneMind on it. Now the same image carries OneMind itself: the node agent, the bus (NATS), the gateway with the dashboard, and the updater.
> Nothing runs until the box knows **what it is**: a **hub** (dashboard + bus), a **worker** (joins a hub) or a **leaf** (an edge device that forwards to a hub). It learns that at first boot from a cloud seed, from a small text file you edit on the flashed disk, or from a setup page at `http://onemind.local:8080/`.
> Everything the box creates (its secrets, database, tokens) lives on the data partition, so an OS update or a rollback never touches it.

## 1. Where each deployment stands

| Deployment | Board | Built by CI | Boots OneMind (QEMU) | Real hardware | Next step |
|---|---|---|---|---|---|
| Beelink / any UEFI x86 PC | `x86_64-efi` | yes (`image.yml`) | F0–F4 (§6) | kit LT-X86-01, not yet run | founder runs LT-X86-01 with this image |
| Generic arm64 UEFI (servers, VMs, Ampere) | `arm64-efi` | yes | F0–F4 (§6) | none | — |
| Local VMs (UTM, Proxmox, VirtualBox; qcow2/vhdx/vmdk/vdi/ova) | `vm` | yes | same tree as x86_64-efi; battery not run on `vm` | n/a | — |
| DigitalOcean droplet (BIOS, cloud-init) | `vm-do` | yes | T0–T5 + TC1; first-boot test not run on it yet (cloud-init's user-data path is supported, §3) | kit LT-DO-01, not yet run | founder runs LT-DO-01; put `onemind: {role: hub}` in the droplet's user-data |
| Raspberry Pi 5 (also CM5, Pi 500) | `rpi5` | yes (`image.yml`, arm64 runner): `.img.xz` + Raspberry Pi Imager entry; structure test in CI (§8) | not possible (QEMU cannot run the Pi firmware); desk check of the A/B path in a VM (§8) | kit LT-PI5-01 route P, not yet run | founder runs LT-PI5-01 route P |
| Jetson Orin (dev kit) | `jetson-orin` | OneMind **layer** only (`make jetson-layer`); the flash package is built on the owner's x86 Linux host from the owner's own NVIDIA downloads and never published (D-007, Z-01; §7) | no (NVIDIA boot chain; gate and verifier unit-tested) | LT-JET-01 steps 1–6 runnable, not yet run | founder runs LT-JET-01 |
| Clouds: AWS, Google Cloud, Azure, Hetzner, Proxmox VE | `cloud-aws`, `cloud-gcp`, `cloud-azure`, `cloud-hetzner`, `cloud-proxmox` (one `cloud` rootfs) | yes (`image.yml` job `cloud`) | C0–C4 PASS on each uploaded artifact, C5 (Hetzner) and C6 A/B update (AWS) PASS (`CLOUD-IMAGES.md` §5) | no real account yet | founder runs `os/cloud/<cloud>-import.sh` (`CLOUD-IMAGES.md` §3) |
| Machines OneMind does not own | none | — | — | — | developer install (`deploy/install.sh`, branch `feat/deploy-v0`) |

## 2. What is in the image (the OneMind layer)

Built by `os/rootfs/Containerfile` in builder stages; every download is pinned (version + sha256) in `os/versions.lock.yaml` → `onemind_layer` and fetched by `os/rootfs/fetch-onemind.sh`.

| Path in the slot (read-only) | What | Built from |
|---|---|---|
| `/usr/bin/onemindd`, `/usr/bin/onemind` | node agent (+ `onemindd update`) and CLI, static | `cmd/`, `internal/` with Go 1.26.11 (`go mod verify`, `-trimpath`) |
| `/usr/bin/nats-server` | NATS v2.15.2 | release tarball, tarball **and** binary sha256 checked |
| `/usr/lib/onemind/gateway/venv` | gateway (`onemind_core`) in a venv on Debian 13's own `python3` (3.13, from the pinned snapshot; the venv's `bin/python3` links to `/usr/bin/python3`). Only the Ubuntu 26.04 CI hedge, whose Python is 3.14, adds `gateway/python` with a uv-managed CPython 3.13.18 | `core/uv.lock` exported with hashes by uv on the build machine, installed by the target's own pip with `--require-hashes --only-binary :all:` (uv crashes under qemu-user, so it never runs emulated) |
| `/usr/lib/onemind/dashboard/` | built dashboard, served by the gateway at `/` | `dashboard/` with Node v24.22.3, `npm ci` from `package-lock.json` |
| `/usr/lib/onemind/apps/`, `/usr/lib/onemind/sdk/schema/` | Market seed catalog and app manifest schema | `apps/`, `sdk/schema/` |
| `/usr/lib/onemind/tuf/<channel>/root.json` | the update channel's trust root (os/update/CHANNEL.md §2) | placed by the release pipeline; **empty in dev images**, so the updater stays inert |
| `/usr/lib/onemind/onemind-firstboot`, `onemind-setup` | first boot and setup wizard (Python, stdlib + PyYAML) | `os/rootfs/layers/onemind/` |
| `/usr/lib/onemind/manifests/onemind-gateway.yaml` | the gateway's Kubernetes identity (admin role + namespaces, not cluster-admin) | applied by k3s |
| `/etc/avahi/services/onemind.service` + `avahi-daemon` | the box answers as `onemind.local`, announces :8080 | Debian package |
| units: `onemind-firstboot` (enabled), `onemind-nats`, `onemindd`, `onemind-gateway`, `onemind-gateway-kube`, `onemind-update`, `onemind-setup` (all **disabled**) | | `os/rootfs/layers/onemind/usr/lib/systemd/system/` |
| health gate: `onemind-health-gate`, `onemind-local-api` (enabled, unchanged) | | `os/gate/` |

The image units are the developer-install units (`deploy/systemd/`) adapted to a read-only root: binaries in `/usr/bin`, no `StateDirectory` (it would write to `/var/lib` on the read-only slot), settings and state on `/data`.

## 3. First boot

`onemind-firstboot.service` runs on **every** boot (after `/data` is mounted):

1. **Already configured** (`/data/onemind/firstboot/state.json` exists): print `ONEMIND-FIRSTBOOT: already configured role=…` and start the role's units. Nothing is regenerated.
2. Otherwise read the settings, first match wins:
   1. **cloud-init / NoCloud seed:** the `onemind:` mapping of the `#cloud-config` user-data. On cloud boards cloud-init's copy (`/var/lib/cloud/instance/user-data.txt`); elsewhere a filesystem labelled `CIDATA`/`cidata` is mounted read-only and read directly.
      ```yaml
      #cloud-config
      onemind:
        role: hub          # hub | worker | leaf
        name: Home         # optional
      ```
   2. **`/boot/efi/onemind.conf`:** every image ships this file on its FAT partition (any computer can open it after flashing), all lines commented out. Set `role = hub`; for a worker or leaf also `join_code = onemind-join:v1?…` (on the hub: `onemind fabric ticket`, or Add a device on the dashboard; the code is one-use and expires, 15 min by default, so use `--ttl 1h` when flashing takes longer) and, if the box cannot find the hub by its `.local` name, `hub_addr = <the hub's LAN IP>`. The keys `hub`, `join_token` and `nats_tls` of the first images are refused now. After use it is renamed `onemind.conf.applied`.
   3. **Nothing:** start the setup wizard on `:8080` (`http://onemind.local:8080/`): pick the role (a worker or leaf also takes the join code and, optionally, the hub's IP), and for a hub the page shows the owner token once. The wizard then exits and the gateway takes the port.
      **With no network** this takes a few minutes, because first boot waits up to a minute for a LAN address and then for the clock before it makes the box CA, and goes on without them. After 10 seconds the page says "Still setting up this box" and asks again by itself every 3 seconds. The result, with the owner token, goes only to the browser that sent the form (it holds a random cookie from the form page). A client without that cookie, such as `curl`, waits for the answer in its own request. If nobody fetches the answer, the wizard still leaves 2 minutes after the box is set up, so the gateway always gets the port without a restart; the owner then sets up their account with the code on the box's screen. If applying the form failed, the page shows the form again.
      **On the box's own monitor** the browser opens `/?kiosk=1`, and every address the setup page gives it keeps that marker, because the dashboard knows the box's own screen only by it. The marker is a fixed text, given only to the box itself. When another device did the setup, the form on the monitor opens the dashboard by itself once the gateway answers; the page with the owner token never leaves by itself. The default monitor choice is what a fresh box already has, so first boot does not touch `/data/onemind/kiosk` for it: `onemind-kiosk.path` watches that folder, and even a `chmod` that changes nothing restarts the screen, which would lose the browser that waits for the token. The other choice, the text screen, does change the screen during setup, so there the monitor does not show the owner token.
3. **Configure** (writes, in this order, `state.json` last so a power cut just reruns it):
   - a node id (`/data/onemind/etc/node-id`; the read-only root has no persistent machine-id, so the agent and the gateway are told this id),
   - hub: **one box CA**, made by the gateway's own code (`core/onemind_core/ca.py`, as `deploy/install.sh` does) in the gateway's `tls/` directory, with the HTTPS certificate and Headscale's control certificate. Its certificate is copied to `/data/onemind/identity/ca.pem`, the file `tailscaled` trusts. The CA key exists only in `tls/`,
   - hub: NATS service nkeys for the gateway and the hub's `onemindd` (`/data/onemind/nats/keys`, CORE-SEC-4), the first accounts file, and `nats.conf` with clients on loopback only; no passwords anywhere,
   - hub: the owner token (only its sha256 is stored, `core/onemind_core/auth.py`), `gateway.env` (HTTPS with the box CA, mDNS, fabric joins), the gateway's data directory, the box name (from the hostname) and the LAN address (the IPv4 of the default route, read once),
   - worker or leaf: the join code (`/data/onemind/secrets/join-code`, 0600), and `/data/onemind/identity` as a link to `/data/onemind/etc/identity`, where the join writes the box CA,
   - shows `ONEMIND OWNER TOKEN: …` **on the screen's terminals only** (never in the journal, never on a serial console, rv7 OS-03); the wizard gets it through `/run` (tmpfs, deleted when shown). A hub also prints its box CA fingerprint and how to join another box (with its LAN IP).
4. **Start the role's units** (runtime `systemctl start`; enabling would write to the read-only `/etc`):

| Role | Units | NATS |
|---|---|---|
| hub | `onemind-nats`, `onemind-nats-accounts.path`, `onemindd`, `onemind-gateway`, `onemind-gateway-kube`, `tailscaled`, `onemind-headscale`, `onemind-mesh-setup` | server on 127.0.0.1:4222, an nkey per service; leaf nodes on `<hub mesh IP>:7422`, TLS from the box CA, client certificate required |
| worker, leaf | `tailscaled`, `onemind-nats-leaf`, `onemindd`, `onemind-fabric-join` | after the join: a local leaf on 127.0.0.1:4222, linked to the hub over the mesh with the node's own certificate and nkey |

A unit whose condition is not met yet (no box CA for `tailscaled`, no `leaf.conf` before the join) is skipped; whoever writes the missing file starts it.

5. **The mesh (hub):** `onemind-mesh-setup.service` (`onemind-firstboot mesh`) does what `deploy/install.sh` does in `headscale_install` and `mesh_hub`, on every boot, skipping what is done. It writes Headscale's config (port 8444, embedded DERP on the LAN address) and starts Headscale; writes the managed `/etc/hosts` block (`control.onemind.internal` on 127.0.0.1); mints a 10-minute pre-auth key over Headscale's local socket into `/run/onemind/hub-authkey`, runs `tailscale up` with it and deletes the file; waits with `onemindd mesh wait-ip`; issues the NATS leaf certificate for the mesh address; and creates the gateway's Headscale API key (`/data/onemind/etc/headscale.key`, 0600, user `onemind`). Then `nats.conf` gets the leaf listener, `gateway.env` gets the `ONEMIND_MESH_*` lines, and the changed services restart. Neither key reaches the journal or the console.
6. **The join (worker, leaf):** `onemind-fabric-join.service` (`onemind-firstboot join`) runs `onemind fabric join` with the saved code and `ONEMIND_ETC_DIR=/data/onemind/etc` (`/etc` is read-only). The console shows the match code; the owner approves the request on the hub's dashboard (Approvals) within 20 minutes. The join writes the identity, restarts `tailscaled` and enrolls in the mesh, writes and starts the NATS leaf, and points `onemindd` at it; then the code file is deleted. If it fails (not approved in time, code expired or used), the console says so: make a new code, write it to `/data/onemind/secrets/join-code` and run `systemctl start onemind-fabric-join` (or reboot).

**No screen: how the owner gets the owner token** (rv7 OS-03, second review V-1612-1). The owner token, the boot menu password and the wizard's setup code are shown only on the screen's own terminals, never on `/dev/console` or a serial port, because serial logs are stored where other people read them (a hypervisor's serial log, a cloud's console output, a terminal server). A box with no screen therefore uses one of these, all set **before** the first boot:

| Box | How the owner gets the token |
|---|---|
| Hardware hub, no screen, set up from `onemind.conf` | **Recommended:** on your own computer make a token, `openssl rand -hex 32`, keep it in your password manager, and put only its hash in `onemind.conf`: `owner_token_sha256 = <printf %s TOKEN \| sha256sum>`. First boot stores that hash and makes no token, so nothing secret is shown, logged or stored. The token is the one you made. **Or**, with a serial cable you own end to end: `secrets_serial = yes` in `onemind.conf`, then read the `ONEMIND OWNER TOKEN:` line on that serial port. The risk: anyone who can read that serial line or a stored log of it gets the token, the boot menu password and the setup code, so never use it where the serial output is captured by something you do not control. |
| Proxmox VM from the cloud image (`os/cloud/proxmox-template.sh`) | **Recommended:** the same `owner_token_sha256: <hash>` under `onemind:` in the cicustom user-data snippet; the lab (or you) already has the token. **Or** `ssh admin@<vm-ip> sudo cat /run/onemind/owner-token` before the VM's first reboot (the snippet carries your SSH key). **Or** read it on the VM's display (Proxmox noVNC console, `Console` in the web UI). `qm terminal <vmid>` (the serial port) no longer shows it unless the user-data says `secrets_serial: yes` (same risk as above: Proxmox users who may open the VM's serial console see it). |
| Box with a screen, or the setup wizard | The screen (kiosk or text console) or the wizard's page shows it once, as before. |

These two keys are refused from the wizard's form: only the person who wrote `onemind.conf` or the user-data can set them. The QEMU battery keeps its own opt-in, the `onemind.secrets-serial` systemd credential (`test/qemu/run-tests.py`), which no image sets.

**Boxes set up before the mesh** (their `state.json` has no `mesh` entry) keep running as they were, with the units they were set up with; first boot prints a note on the console. Moving such a box onto the mesh means reinstalling it (or wiping `/data/onemind` and booting again): there is no migration from the old shared NATS password and the old separate CA.

## 4. State on /data (read-only root)

| Path | Contents | Mode |
|---|---|---|
| `/data/onemind/firstboot/state.json` | role, source, node id, box name, mesh, when | 0644 |
| `/data/onemind/etc/` | `role`, `node-id`, `lan-addr`, `onemindd.env`, `gateway.env`, `nats.conf`, `headscale/config.yaml`, `headscale.key`; on a node also what the join writes (`identity/`, `nats/`, `fabric.json`, `leaf-config.json`) | dir 0711 (services open their own files by name, nobody lists it), secrets 0600; `headscale/` 0750 and its config 0640, user `onemind-headscale` |
| `/data/onemind/secrets/join-code` | worker or leaf: the join code until the join succeeds | 0600 |
| `/data/onemind/identity/ca.pem` | hub: copy of the box CA certificate; node: link to `etc/identity` | 0644, no key |
| `/data/onemind/nats/keys/` | hub: service nkeys (`gateway.nk` owned by `onemind`, `onemindd.nk` by root) | dir 0755 root, seeds 0600 |
| `/data/onemind/gateway/` | `tokens.yaml` (hashes only), `onemind.db`, `audit.jsonl`, `kubeconfig`, `tls/` (the box CA and its certificates), `nats/accounts.conf` | owned by `onemind` (uid/gid 961, fixed so updates keep ownership) |
| `/data/storage/apps/` | hub: what the built-in apps (Notes, Calendar, ...) save, one folder per app | 0700, owned by `onemind` |
| `/data/storage/` | the folder above it. On btrfs it is the mounted `@storage` subvolume. On an ext4 data disk (ARM64, Raspberry Pi 5, most cloud images) first boot makes it a plain folder and marks it with `.onemind-plain-storage` | btrfs: as mounted, first boot leaves it alone. ext4: `root:onemind` 0710, set again on every boot. First boot runs with `UMask=0077`, so a folder it makes is closed to everyone but root until it is opened on purpose; the gateway only has to pass through this one to reach `apps/`, so its group may enter and not list, and nobody else gets in |
| `/data/state/localtime`, `/data/state/timezone` | the box's time zone. `localtime` is a link to the zone's file and is the one truth; `/etc/localtime` points at it. `timezone` holds the zone's name on one line; `/etc/timezone` points at it. Many programs (the desktop bar, Files' dates, Flatpak apps) want the name, and `/etc/localtime` cannot tell them because it is a link to a link. The host changes both together, and every start writes the name again from the link. `timedatectl` shows "n/a" on a box: do not ask it for the zone | written by root, readable by all (0644) |

An A/B update replaces only the slot; F4 proves `/data` and the owner token survive it.

## 5. v0 shortcuts (known, tracked)

- **Workers still run their own k3s server.** The image now has the other half, `k3s-agent.service`, but nothing writes its settings file yet, so `ONEMIND_FABRIC_K3S` stays off on an image hub: a worker joins the mesh and the bus, not the hub's cluster. How it works ([design](../../architecture/WORKERS-RUN-APPS.md)):
  - **One file decides:** `/data/onemind/etc/k3s-agent.yaml` (0600, root). On a machine whose role is `worker`, the file makes `k3s-agent.service` run and `k3s.service` skip itself. On a hub or a leaf the file does nothing. A file with the wrong owner or mode starts neither.
  - **The changeover** happens at the restart after the file appears. The worker's old server folder and certificates move to `/data/onemind/k3s-recovery/`, never deleted; app data and the image store stay. If an app lives in the old server, or its database cannot be read, nothing moves, neither service starts and the console says why.
  - **The way back:** remove the file and restart. `k3s.service` makes a new, empty server.
  - **Not on a real machine yet:** the health gate's G1–G3 still expect a server, so a worker with the file would refuse every update until the gate has its own check for agents.
- **Wizard:** plain HTTP, first come first served on the LAN (the HAOS onboarding model) until the owner passkey flow (D-B9.1, BM2).
- **mDNS names:** every box is `onemind`; a second box on the same LAN gets avahi's `onemind-2.local`.
- **Health gate G6** still uses the stand-in local API (`onemind-local-api`); switching it to `onemindd`'s `/healthz` is a separate gate change with its own battery run.
- **Updater:** inert until the release pipeline ships a channel's `root.json`.

## 6. Test results (2026-11-12, local Lima VM on an Apple-silicon Mac)

Criteria `test/qemu/CRITERIA-FIRSTBOOT.md` (sha256 `4a312852…5a`, committed before the code). Raw results: `test/qemu/results/`. Build: Debian 13 leg, snapshot `20261111T000000Z`, rootfs built in the VM (amd64 through qemu-user), QEMU from the arm64 tools image.

| Board | Accel | F0 contents | F1 first boot as hub | F2 dashboard | F3 reboot keeps state | F4 A/B update keeps /data | Minutes |
|---|---|---|---|---|---|---|---|
| arm64-efi | KVM (nested) | PASS | PASS (gateway up 31 s after boot start) | PASS | PASS | PASS (`mark-good slot=B version=2`) | 3 |
| x86_64-efi | TCG | PASS | PASS (58 s) | PASS | PASS | PASS (gate committed B after 123 s, inside the 300 s budget) | 7 |

The existing battery on the same image, T0, T1, T2, T11, T3, T4, T4v, T5, T5v: **all PASS on arm64-efi** (KVM, 16 min) and **all PASS on x86_64-efi** (TCG, 30 min; T4/T5 decided at about 350 s after the reboot, as designed). The OneMind layer does not disturb the gate. CI (`image.yml`) runs F0–F4 on x86_64-efi (KVM) and arm64-efi on every change to `os/`, `core/`, `dashboard/`, `cmd/` or `internal/`.

**Not tested yet:** worker and leaf roles end to end (unit tests only: `test/unit/test_firstboot.py`); the setup wizard in a booted image (unit-tested over HTTP); `/boot/efi/onemind.conf` in a booted image (unit-tested); `vm-do` first boot through cloud-init's user-data path; the gateway's kubeconfig and an app install from the image.

## 7. Jetson Orin: a layer and a builder, not an image (2026-11-12)

**Why no image.** D-007 keeps Jetson on NVIDIA L4T. NVIDIA's BSP may be redistributed only unmodified, with its licence, for NVIDIA hardware [C-LIC-002, C-LIC-003], and NVIDIA's rootfs is Ubuntu, which may not be redistributed modified without Canonical's approval [C-LIC-011]; Z-01 is still open (`research-output/evidence/license-matrix.md` H-3, H-4). So OneMind publishes only what it owns: the **OneMind layer** (`make jetson-layer` → `out/onemind-layer-jetson-orin-<version>.tar.gz`, the same agent, NATS, gateway, dashboard, catalog, first boot and k3s as §2, plus the Jetson gate) and the scripts in `os/boards/jetson-orin/`. The owner downloads NVIDIA's files, and `build-flash-package.sh` checks them against the pins in `os/versions.lock.yaml` → `jetson`, installs the layer into NVIDIA's rootfs and flashes with `ROOTFS_AB=1`. The combined rootfs never leaves the owner's host.

**How updates work there.** NVIDIA's rootfs A/B (`APP`, `APP_b`) and image-based OTA do the slot work; OneMind adds the release contract around them (01 §4.2 item 1, brief 30 B4.7): a signed manifest (CMS, same CA as RAUC) checked on the box before NVIDIA's `nv_ota_start.sh` runs, the trial marker on `/data`, the same gate checks as §3 inside NVIDIA's hook `/usr/sbin/user_rootfs_validation.sh`, and `nvbootctrl verify` held back until the gate passes. Details, verified facts and open items: `os/boards/jetson-orin/README.md`.

**Tested:** `test/unit/test_jetson_orin.py` (gate decisions, verifier, signer, layout tool, pins); the layer build in the Lima VM. **Not tested:** anything on a Jetson; that is LT-JET-01.

## 8. Raspberry Pi 5: `rpi5` (2026-11-12)

> **Explain it like I am the founder.** A Pi 5 has no GRUB and no UEFI. Its own firmware (in the EEPROM chip on the board) reads a tiny file, `autoboot.txt`, on the first partition: "boot partition 2" (copy A) or "boot partition 3" (copy B). It also has a one-shot mode, **tryboot**: "boot the other copy once; if that boot never confirms, the next power-on goes back". OneMind's update engine (RAUC) drives that through a small script, so a Pi gets the same "a bad update rolls itself back" promise as the x86 box, with one difference: a new version gets **one** try, not three.

**What the image is.** Debian 13 arm64 (the same Containerfile and OneMind layer as every board, §2) with **Raspberry Pi's kernel 6.18.60** from `archive.raspberrypi.com`. Both kernel flavours ship in every boot slot: `kernel_2712.img` (16 KiB pages, the Pi 5 default, used) and `kernel8.img` (4 KiB pages, the fallback if k3s fails on 16 KiB pages, LT-PI5-01 step A1). Output: `onemind-rpi5-<version>.img.xz`, two bundles, and `os_list.json` for Raspberry Pi Imager (`make imager-json`).

| Choice | What | Why |
|---|---|---|
| A/B method | RAUC 1.15.2 `bootloader=custom` + `os/boards/rpi5/rootfs/usr/lib/onemind/rpi-tryboot-ab.sh`; firmware `tryboot_a_b=1` switches **whole boot partitions** | 01 §4.2 item 1 and brief 30's rpi5 row name this; it is the vendor-documented layout (autoboot.adoc) and the backend is the F-PI5 kit's, desk-checked [C-LAB-rauc-1152-013, -017]. The documented alternatives were weaker for us: HAOS's single boot partition with `os_prefix` folders shares one FAT for both slots; Rugix is a different engine (01 §6.7, kept as the fallback if LT-PI5-01 fails); U-Boot adds a bootloader the Pi does not need |
| Layout (BD-07) | MBR: p1 64 MiB FAT `ONEMIND` (`autoboot.txt`, `slot-A.good`/`slot-B.good`, `onemind.conf`), p2/p3 512 MiB FAT boot A/B, p5/p6 8 GiB ext4 root A/B, p7 ext4 data; 20 GiB image | the kit's layout with 04 §11's labels. MBR because Pi 5 tryboot on GPT is UNVERIFIED. Partitions are found by PARTUUID `4f4d5035-NN` (MBR has no names) |
| SD, USB SSD, NVMe | one image for all three; `root=PARTUUID=…` works on each; `onemind-rpi5-grow` grows p4 and p7 to the device at every boot (no-op once grown) | a hub belongs on NVMe or USB SSD (BD-07); worker and leaf may run from a ≥ 32 GB SD card |
| `config.txt` / `cmdline` per slot | one `config.txt` in both slots, `[boot_partition=2] cmdline=cmdline_a.txt` / `[boot_partition=3] cmdline=cmdline_b.txt`; `force_eeprom_read=0`, camera and display auto-detect off, no `os_prefix` | brief 30 B2 rpi5 row (E10). Generated and unit-tested in `os/boards/rpi5/rpi5_boot.py` |
| Kernel pins | four debs pinned by pool path + sha256 (`os/versions.lock.yaml` → `rpi5`), read from the trixie index whose InRelease verified with the Raspberry Pi Archive Signing Key `CF8A1AF5…7FA3303E`; `pin-rpi.sh` re-derives them | the archive has no snapshot service, but its pool keeps old versions, so a pin stays buildable |
| EEPROM | **not shipped** (no `rpi-eeprom`, so no vendor auto-update, E10); the image targets bootloader 2026-09-25 (rpi-eeprom 28.36-1) and warns on the console if the Pi's is older | the owner updates the EEPROM on purpose (Imager → Bootloader). An EEPROM update inside an OS release is out of scope (22 LT-PI5-01 "Not covered") |
| Watchdog | `RuntimeWatchdogSec=10s` | the Pi's `bcm2835_wdt` accepts about 15 s at most; the base layer's 30 s would not arm (F-PI5 kit value) |
| Gate | the same `onemind-health-gate`; on rpi5 it sources `/usr/lib/onemind/gate-slot-env`, which reads slot state from the backend's markers instead of grubenv | one gate for every board (F-PI5 kit §5) |

**Test results (2026-11-12, arm64 Lima VM on an Apple-silicon Mac; QEMU cannot boot the Pi firmware, so no boot test):**
- `make image BOARD=rpi5` → `onemind-rpi5-0.1.0-dev.img` (20 GiB, **515 MB** as `.img.xz`), two verity bundles (boot + rootfs, ~540 MiB each), `os_list.json`. Pinned kernel debs sha256-verified in the build; the Debian kernel and GRUB EFI removed.
- `make rpi5-check` (`os/boards/rpi5/check-image.py`, also in CI): **37/37 PASS**: the MBR as planned (sfdisk reads it back with "No errors detected"), both kernels, `bcm2712*` device trees and overlays in boot A, `config.txt`/`cmdline_*.txt` byte-equal to the generator, boot B empty, RAUC custom backend and PARTUUID slots, OneMind binaries, no Debian kernel, no `rpi-eeprom` updater, bundle verified.
- `make fixtures BOARD=rpi5 UPTO=T10 HW=1`: T0 PASS, the 8 LT-PI5-01 bundles built.
- `os/boards/rpi5/desk-check.sh` on that disk (loop devices, the image's own RAUC 1.15.2 as a D-Bus service): **PASS**. `wrong-key` and `plain-good` refused; `good` installed from slot A into boot B + root B, trial marker `B 2`, one-shot `0 tryboot` armed, `autoboot.txt` untouched; with a faked device tree (tryboot boot of partition 3) `rauc status mark-good booted` swapped `autoboot.txt` to B.
- **Found and fixed by the desk check:** the kit's backend synced only the directory after renaming `autoboot.txt.new`. On vfat the renamed file's directory entry is written only when that file is synced, so after a "successful" commit the medium still held the old `autoboot.txt`, pointing at a freed cluster (`fsck.vfat`: "cluster chain length is 0"). A power cut in the following seconds would have lost the commit and left the FAT inconsistent. The backend now fsyncs the renamed file and then the whole filesystem; the desk check reads the medium after the commit and requires the new content and a clean FAT.
- `onemind-rpi5-grow` on a loop device standing in for a larger card: /data 2.9 → 6.8 GiB online, a no-op on the second run. Unit tests: `test/unit/test_rpi5.py` (17: layout, MBR round trip, boot config, backend state machine with a faked device tree, pins, Imager entry).
- **Not tested:** anything on a real Pi 5 (firmware `tryboot`, the watchdog, 16 KiB pages with k3s, NVMe/SD boot). That is LT-PI5-01 route P.

**Known limits (v0):** one tryboot try per update, so a power cut during the trial abandons the update (expected; re-offering it is B4.2/REC-DEC-32, not built); no Wi-Fi or Bluetooth firmware yet (Debian `main` only; Ethernet works); no Pi secure boot (irreversible OTP, out of scope); the console is `serial0` + HDMI `tty1`.

## Cloud images (AWS, Google Cloud, Azure, Hetzner, Proxmox), 2026-11-12

One `cloud` rootfs (the `vm-do` cloud layer: cloud-init on a read-only root, sshd, `admin` user) and five boards assembled from it, each with its own cloud-init datasource order and RAUC `compatible`, packaged in the format that cloud imports (raw, `disk.raw` in a tar.gz, fixed VHD, qcow2; Hetzner by rescue-mode snapshot). The role comes from user-data as in §3; the owner token is never on the serial console; until the first reboot it is in `/run/onemind/owner-token` over SSH. Details, import scripts and results: [`CLOUD-IMAGES.md`](CLOUD-IMAGES.md).
