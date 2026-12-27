# QEMU battery, a worker that runs the hub's agent: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED. Written 2026-12-25 before the check it judges (`os/gate/onemind-agent-check`), the gate change and the harness (`worker.py`) existed. Its sha256 at that moment is in `PREREGISTRATION.sha256`. Nothing here may change afterwards except typo fixes; any other change is a new, dated section at the end. Results never live here (they go to `results.json` and CI logs).

**Serves:** work order WO-56 (design: `docs/architecture/WORKERS-RUN-APPS.md` section 3). A worker with the settings file `/data/onemind/etc/k3s-agent.yaml` runs the hub's k3s agent and no cluster of its own. The health gate must judge it by what an agent has, keep a good update, reject a bad one for good, and never let a silent hub condemn a good image. **Does not replace** `CRITERIA.md` (the hub's update gate) or `CRITERIA-EDGE.md` (the leaf's).

## 1. Starting state and rules

- The edge fixtures (`make fixtures BOARD=x86_64-efi EDGE=1`, fresh): `good` (version 2) and `bad-leaf` (version 8, the `good` tree with `/usr/bin/onemindd` replaced by a program that exits 1 at once). No new bundle.
- One VM, the fixture disk copied into the work folder. A NoCloud seed (label `CIDATA`) holds `onemind: {role: worker, join_code: <a well-formed worker join code for a hub that does not exist>, hub_addr: 192.0.2.10}` (TEST-NET-1, RFC 5737). The join never completes and **the hub does not exist at any time**, so nothing ever answers at its address.
- The harness writes the settings file inside this throwaway VM only: owner root, mode 0600, `server: "https://192.0.2.10:6443"` and a made-up token that opens nothing. No real machine gets this file.
- "A machine that reached the cluster before" is made by placing a throwaway certificate at `/data/k3s/agent/server-ca.crt`, the file k3s writes at first contact. "First contact still open" is the same machine without it.
- The gate's own limits are the shipped ones: 3 passes, 10 s apart, 900 s in all.
- A test that cannot run because of an environment limit is **BLOCKED** with the reason, never PASS. Every verdict records the board, KVM or TCG, and the host CPU count.

## 2. Tests

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| WK1 | First boot as a worker | The console shows `ONEMIND-FIRSTBOOT: configured role=worker source=nocloud`; the gate logs `RESULT committed-boot slot=A version=1` | Either line missing |
| WK2 | Restart with the settings file: the agent waits, the gate uses the agent check | After one restart: `k3s.service` is not `active` and its `Result` is `exec-condition`; `k3s-agent.service` is `activating`; `/data/k3s/server` does not exist; the gate logs `AGENT-FRESH ok` and that line contains `never reached the hub's cluster` | A server running, an agent that is `inactive` or `failed`, a `K3S-FRESH` or `LEAF-FRESH` line on this boot, or no `AGENT-FRESH ok` |
| WK3 | Good update, hub silent, on a machine that reached the cluster before | `good` (v2) installs to B; the trial logs at least one `CHECK wait` line and no `CHECK pass` line, then `RESULT mark-bad slot=B version=2` with `verdict=environment-bad` after 900 s or more; with no input the box returns to `RESULT committed-boot slot=A version=1` | A commit of B, `verdict=image-bad`, a verdict before 900 s, or any input needed |
| WK4 | The same good update while first contact is still open | The certificate of WK3 is removed and `good` (v2) installs to B again; the trial logs at least 3 `CHECK pass n/3` lines that contain `never reached the hub's cluster`, then `RESULT mark-good slot=B version=2` | No commit, fewer than 3 passes, or a pass line that does not say it |
| WK5 | Bad update, hub silent | `bad-leaf` (v8) installs to A; with no input the gate logs `RESULT mark-bad slot=A version=8` with `verdict=image-bad`, the box returns to `RESULT committed-boot slot=B version=2`, and the slot state shows `A_OK=0` | A commit of A, `verdict=environment-bad`, a hang, or any input needed |

## 3. How to run it (a Linux host with KVM; never on a real machine)

```
make image BOARD=x86_64-efi
make fixtures BOARD=x86_64-efi EDGE=1
make worker BOARD=x86_64-efi          # out/worker-x86_64-efi/results.json and serial.log
```

Run it before `make battery`, which boots the fixture disk itself. WK3 and WK5 each wait out the gate's 15 minutes.

## 4. What these tests do not cover (reported, never claimed)

- A **real hub**: an agent that registers, turns Ready and passes the cluster part; a hub that is off for 5 minutes and comes back; a hub that answers while the engine stays down. These rows are held by the unit tests with the shipped scripts, and by the two-VM proof after WO-57.
- The join, the owner's approval and the program that writes the settings file (WO-57).
- Real hardware and ARM64.
