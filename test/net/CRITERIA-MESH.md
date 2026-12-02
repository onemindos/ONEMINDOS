<!-- SPDX-License-Identifier: Apache-2.0 -->
# Mesh suite: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED. Written 2026-12-02 before the harness `test/net/mesh_vm.py` existed and before any run of it. The sha256 of this file at that moment is a new line in `test/net/PREREGISTRATION.sha256`, added in a separate commit before the harness (same rule as `CRITERIA-2VM.md` and `test/qemu/CRITERIA*.md`). Nothing in this file may change afterwards except typo fixes; any other change is a new, dated section at the end. `CRITERIA-2VM.md` is not touched by this suite. Results never live here: they go to `test/net/results/` (local) and the CI artifact `net-mesh-results`.

**Serves:** NETWORKING.md tests NT-2, NT-3, NT-12 (the CI part), S12 (nothing talks to Tailscale Inc); dive-mesh §6 (risks R1, R2, R3); CORE-NET-11, CORE-NET-12; TASKS-I I24.

> **In plain words.** The 2-VM suite proves a node can join the hub's private mesh. This suite proves the mesh is really ours: the config the box writes is one Headscale accepts in every reach mode, the only relay any device is told about is the hub's own, traffic still flows when the two machines cannot talk directly, mesh names resolve without taking over the machine's normal DNS, neither machine ever looks up or contacts Tailscale Inc's servers, a phone-style sign-in goes through the owner's approval, removing a device cuts it off, and the newest Tailscale app still joins our pinned coordinator.

## 1. Setup and rules

- **Same harness as net-2vm.** Two VMs (hub, node) from `test/net/image.pin`, the same private link `172.31.250.0/24`, the same source-under-test rules, the same hub install and owner-approved join (`CRITERIA-2VM.md` §1 and steps N2-0 to N2-2). Those steps are **setup** here, not judged again; if setup fails, every VM criterion is BLOCKED with the reason.
- **Terms.** *DERP map*: the list of relays a Tailscale client is told to use (`tailscale debug derp-map`, JSON). *Region 999*: the hub's embedded relay (`onemind-hub`). *Mesh IP*: an address in the shared CGNAT range, found by property (not global, not RFC 1918), never written as a literal. *Tailscale Inc names*: `controlplane.tailscale.com`, `login.tailscale.com`, `log.tailscale.io`, and every name matching `derp*.tailscale.com`. `pkgs.tailscale.com` is not in this list: `install.sh` downloads the pinned client tarball from it during setup, which is a pinned, sha256-checked download, not a control, log or relay contact.
- **Result states, fail fast, dumps, masking:** exactly as `CRITERIA-2VM.md` §1 (PASS, FAIL, BLOCKED; BLOCKED is never PASS; a harness bug may be re-run once).
- **Prerequisite probes** (recorded, never judged by themselves). A criterion is BLOCKED, not FAIL, only when its probe shows the feature is not in the source tree:
  - **P-RENDER** `os/rootfs/layers/onemind/usr/lib/onemind/onemind_firstboot.py` defines `headscale_configtest` and `server_url_problem` (TASKS-I I23).
  - **P-DEVICES** a signed-in `GET /v1/mesh/devices` on the hub answers 200, not 404 or 405 (people's devices, NETWORKING §5.5).
- **Monitoring for M-5** starts on both VMs right after they boot and before the hub install, and runs to the end of the run: a DNS log (`tcpdump -n -l` on UDP and TCP port 53, any interface) and an nftables counter table that counts packets sent to every IPv4 and IPv6 address the Tailscale Inc names resolve to at that moment (resolved inside each VM; addresses that `pkgs.tailscale.com` also resolves to are recorded and left out of the counters, so the pinned download cannot be mistaken for a contact). Installing `tcpdump` in the test VMs is part of the harness, not of the product.

## 2. Criteria

| ID | Criterion | PASS if | FAIL if | BLOCKED if |
|---|---|---|---|---|
| M-1 | Config Headscale accepts in every reach mode (R1, R2). Unit level, no VM: runs on the CI host with the pinned `headscale` linux binary (`deploy/pins.env`, sha256 checked) | `headscale configtest` exits 0 with no error and no deprecation warning on the config the source renders for each reach mode `lan`, `relay` and `direct` (`headscale_configtest`); **and** for each of these server URLs with base domain `onemind.internal`, the source's `server_url_problem` refuses exactly when the real `headscale configtest` refuses: `https://control.onemind.internal:8444`, `https://control.onemind.internal`, `https://onemind.internal:8444`, `https://control.onemind-box.internal` | Any mode's configtest fails or warns, or the mirror and Headscale disagree on any URL | P-RENDER does not hold |
| M-2 | Only the hub's relay | `tailscale debug derp-map` on the hub and on the node each list region IDs `{999}` exactly, and no region node's `HostName` ends in `tailscale.com` | Any other region ID, or any `tailscale.com` relay host | Setup did not complete |
| M-3 | Relay fallback works | With every UDP packet between the node and the hub's LAN address dropped by an nftables table on the node (except UDP 3478, STUN), and the node's `tailscaled` restarted so it cannot keep an earlier direct path: `tailscale ping -c 3 <hub mesh IP>` on the node shows every reply `via DERP(onemind-hub)`, and `ping -c 5 <hub mesh IP>` shows 0% loss. The table is removed afterwards | A reply over a direct path, no reply, or any loss | Setup did not complete |
| M-4 | Mesh names, own DNS kept | From the node, A queries sent straight to quad-100 (the MagicDNS resolver address every Tailscale client serves) for the hub's MagicDNS name (its Headscale given name + `.onemind.internal`, read from `headscale nodes list -o json`) and for `hub.onemind.internal` each answer the hub's mesh IP; and the node's `/etc/resolv.conf` does not name quad-100, while `getent hosts deb.debian.org` still resolves through the node's normal resolver | A wrong or missing answer, MagicDNS in `resolv.conf`, or the normal name not resolving | Setup did not complete |
| M-5 | Nothing talks to Tailscale Inc (S12) | Over the whole monitored run, neither VM's DNS log shows a query for any Tailscale Inc name, and every counter in both VMs' counter tables is 0 | Any such query, or any non-zero counter | Monitoring could not start on a VM (reason recorded) |
| M-6 | Removal cuts a device off | The device M-7 joined is removed by the owner with `DELETE /v1/mesh/devices/{id}` (204). Before removal the hub's `tailscale ping -c 1` to the device's mesh IP gets a pong; within 60 s after removal it gets none, and the device's node is gone from `headscale nodes list -o json` | The device still answers after 60 s, its node is still listed, or the removal is refused | P-DEVICES does not hold, or M-7 did not PASS (no device to remove) |
| M-7 | Phone-style sign-in through approval | A third, userspace `tailscaled` on the node (own state and socket, trusting the box CA only), standing in for an iPhone, runs the **interactive** login against the hub's control URL and shows a registration auth id; the owner files `POST /v1/mesh/devices` with method `register` and that auth id and approves the action; the device then gets a mesh IP, belongs to Headscale user `person-<id>`, and from it `tailscale nc <hub mesh IP> 443` connects while `tailscale nc <hub mesh IP> 22` does not | No auth id, the registration is refused or never joins, a wrong user, port 443 unreachable, or port 22 reachable | P-DEVICES does not hold |
| M-8 | Newest client against the pinned coordinator (R3) | A userspace `tailscaled` from the newest stable Tailscale release (version from `pkgs.tailscale.com/stable/?mode=json`, tarball checked against its published `.sha256`) joins the hub with a single-use pre-auth key the harness mints over the hub's local Headscale socket, gets a mesh IP, and `tailscale ping -c 3 <hub mesh IP>` from it gets pongs; the node is deleted afterwards | No join, no mesh IP or no pong | The newest release cannot be read or its checksum does not match (recorded) |

**Verdict rule.** As net-2vm: the suite PASSES when M-1 to M-7 are all PASS in one run on fresh VMs; any FAIL fails the run (exit 1); no FAIL with a BLOCKED is reported BLOCKED and exits 0 unless strict (exit 3). **M-8 is informational**: it is recorded with its result, runs in the weekly job and on manual dispatch, and does not change the verdict, because a new Tailscale release is not a change in this repository. A failing M-8 is still shown in the job summary and is the signal to bump the Headscale pin (dive-mesh R3).

## 3. Not in CI (hardware, NT-12)

These need real phones and are listed for the hardware run, not judged here: on the Samsung S24 (box CA installed with `adb`, then the pre-auth key flow) and on an iPhone (CA profile with full trust turned on, then the web flow above), each against both `:8444` and `:443` control URLs; plus a packet capture during each to check the apps honour the server's log-off setting (dive-mesh R5).

## 4. How to run

```
python3 -I test/net/mesh_vm.py --results test/net/results/mesh.json             # same tools as two_vm.py
python3 -I test/net/mesh_vm.py --only M-1                                       # unit level only: no VMs
python3 -I test/net/mesh_vm.py --with-newest-client --results test/net/results/mesh-weekly.json
```

CI: `.github/workflows/net-mesh.yml` (pull requests touching the mesh harness, pushes to main touching mesh code, weekly with M-8, and manual dispatch).
