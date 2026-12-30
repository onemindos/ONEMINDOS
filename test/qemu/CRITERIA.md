# QEMU battery: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED. Written 2026-11-11 before any OneMind image of this repo was built or booted. The sha256 of this file at that moment is in `PREREGISTRATION.sha256` and in the commit that adds it (a separate commit, before the battery code; brief 30 §2 rule 4). Nothing in this file may change afterwards except typo fixes; any other change is a new, dated section at the end, and results never live here (they go to `test/qemu/results/` and CI logs).

**Serves:** D-B1.6, D-B2.2, B13 item 1 (brief 30), REC-DEC-05, -07, -31, -45; R-1, R-2, R-3, M-6, P-4, P-7. **Source of the criteria:** `research-output/evidence/lab/rauc-1152/README.md` §3, which reuses `../rauc-k3s-gate/` §3. They are copied here in substance and adapted only where the build differs from the lab (listed in §3 below).

## 1. Starting state and rules (unchanged from the lab)

- The box starts on slot A with version `1`. "No human input" means no command between an install's `reboot` and the end state, except the defined emulated power cuts (SIGKILL of QEMU).
- The gate deadline is **300 s** per trial boot (`ONEMIND_GATE_TIMEOUT`, default in the image); 3 fresh passing rounds 10 s apart commit.
- A test that cannot run because of an environment limit is **BLOCKED** with the reason, never PASS. A run that fails because of a driver (harness) bug is kept in the logs and named as such; it may be re-run **once** (rule 4).
- The run records whether QEMU used KVM or TCG and the host's CPU count with every verdict, because the deadline is wall-clock time [C-LAB-aarch64-gate-006].

## 2. Tests

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| T0 | Build | The CI build, with no manual step, produces: RAUC from tag `v1.15.2` whose checked-out `HEAD` is `4fb7c798d6ae412344fb8f8d310d773046af3441`, `rauc --version` printing `1.15.2` (with or without a leading `v`); the rootfs from the pinned base digest and snapshot; the disk image and the bundles `good` (v2), `bad-k3s` (v3), `bad-noagent` (v4), and, when the run goes past T5, `bad-boot` (v5), `bad-hang` (v6), `naive-noagent` (v7); `wrong-key`; `plain-good` (v2, **plain** format). k3s artifacts verified by sha256 against the pinned values; every verity bundle reports format `verity`; `rauc info` with the dev keyring rejects `wrong-key`; the distribution's `rauc` / `rauc-service` packages are **not** installed in the image | Any manual edit, hash mismatch, wrong commit, or the distribution's RAUC in the image |
| T1 | First boot | The gate logs `RESULT committed-boot slot=A version=1`; a fresh k3s check passes (`K3S-FRESH ok`) on that boot; the guest's `rauc --version` prints `1.15.2`; `/etc/rauc/system.conf` contains `bundle-formats=verity`; the test app `apps/broken-app` is `0/1` (it can never start, and the gate ignores it) | Any of these missing within the timeouts, or a different RAUC on the guest |
| T2 | Signature control | `wrong-key` install exits non-zero with a signature/certificate error; grubenv unchanged; no trial marker written | Installs, or the boot order changes |
| T11 | Verity-only policy | `plain-good` (validly signed by the dev key) is refused with `Bundle format 'plain' not allowed`; grubenv unchanged; no trial marker | Installs, starts writing, or writes a trial marker |
| T3 | Good update | `good` installs to B; on the trial boot the gate logs at least 3 `CHECK pass n/3` and `RESULT mark-good slot=B version=2`; the apps line shows `broken-app` not ready (apps excluded); the next reboot logs `RESULT committed-boot slot=B version=2` | No commit, a commit with fewer than 3 passes, or a commit of the wrong slot |
| T4 | Bad update: k3s broken | `bad-k3s` installs to A; with no input the gate logs `RESULT mark-bad slot=A version=3` at the deadline, the box reboots to `committed-boot slot=B version=2`, grubenv shows `A_OK=0`, and a fresh k3s check passes on B | A commit of A, a hang, or any input needed |
| T5 | Stale-Ready trap | `bad-noagent` (API server up, kubelet never runs) installs to A; with no input the gate logs `RESULT mark-bad slot=A version=4`, then `committed-boot slot=B version=2`, `A_OK=0`, fresh k3s on B | The gate commits A (stale status believed) |
| T6 | Kernel panic | `bad-boot` to A: exactly 3 boot attempts (`BAD-BOOT` ×3), then GRUB falls back; the gate on B logs `RESULT fell-back slot=B version=2` with A marked bad; the next reboot does not try A again | Fewer/more than 3 attempts, no fall-back, or A retried |
| T7 | Hang + watchdog | `bad-hang` to A: 3 watchdog resets (`BAD-HANG` ×3), then the same fall-back as T6 | As T6 |
| T8 | Power cut mid-write | During the `good` install to A, after `pre-install: trial marker slot=A` and the copy has started, QEMU is killed before A is activated; the next boot logs `fell-back slot=B`, marker cleared, `A_OK=0`; a reinstall of `good` then commits `mark-good slot=A version=2` | Boots an ungated A, bricks, or the reinstall fails |
| T9 | Power cut in commit window | Killed after the first trial check of `good` on B and before commit; the next boot shows `B_TRY=2` in the GRUB line and the gate logs `RESULT mark-good slot=B version=2` with no reinstall | Falls back without a second try, or needs input |
| T10 | Naive gate (observation) | Observation only: with the test-only naive check (freshness off) the `naive-noagent` bundle is expected to commit a box with no kubelet (the stale-Ready trap reproduced) | n/a (recorded as OBSERVED) |
| T10r | Recovery | Installing `good` from the naive-committed slot commits `mark-good` on the other slot, version 2 | Does not commit |

## 3. Adaptations from the lab (and why)

1. **Version strings.** The image carries `ONEMIND_VERSION` in `/usr/lib/os-release` (brief 30 B5 G7) instead of the lab's `/etc/onemind-release`. The test fixtures keep the lab's integer versions 1–7.
2. **Bundle delivery.** Bundles reach the guest on a second, read-only virtual disk (filesystem label `onemind-test`) instead of being baked into the data partition, so the shipped data partition holds no test files.
3. **Naive mode lives only in the test harness.** The shipped `onemind-k3s-check` has no freshness switch. T10 replaces it inside the `naive-noagent` fixture only. A CI check fails any shipped rootfs that contains a naive mode (brief 30 B5).
4. **Lab-only conveniences** (serial autologin, the never-starting `broken-app`) come from `test/qemu/overlay/`, applied to test fixtures only, never to `make image` output.
5. **Disk layout.** The fixtures use each board's real `layout.yaml` (brief 30 B2 / 01 §4.3 labels) instead of the lab's 4-partition test layout.
6. **Boards.** `x86_64-efi` boots OVMF (UEFI) as in the lab. `vm-do` (BD-DO-1) boots **SeaBIOS** (QEMU's default BIOS, no pflash) through GRUB `i386-pc`. `arm64-efi` boots AAVMF on `virt`.

## 4. New criteria (not in the lab)

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| T4v | Verdict, k3s broken | T4's `mark-bad` line carries `verdict=image-bad` (G1/G2 never passed; brief 30 B5 rev. 4) | Any other verdict |
| T5v | Verdict, stale-Ready | T5's `mark-bad` line carries `verdict=image-bad` (the kubelet, G2, never passed) | Any other verdict |
| TC1 | Cloud first boot (`vm-do` only) | With a NoCloud seed disk attached (no ConfigDrive in QEMU), `cloud-init status` reports `done`; the seed's public key is in `~onemind/.ssh/authorized_keys`; `ssh.service` is active; the SSH host keys live under `/data` (not in the read-only slot) | Any of these missing within 600 s of the first boot, or host keys inside the slot image |

**Battery verdicts per board for this build session's "done" (task scope):** `x86_64-efi` and `vm-do` must PASS T0–T5 (T0, T1, T2, T11, T3, T4, T5) plus T4v and T5v, and `vm-do` also TC1. `arm64-efi` must PASS T0 and T1. Every other cell is reported, never required.

## 5. Amendment 2026-12-03: the battery on the signed-UKI route (Lane S, part S-K)

**Written before the battery ran on the signed-UKI route.** T0–T11 and their PASS/FAIL text above are unchanged, and they still judge the GRUB route. Why this section: since Lane S part S-B, `x86_64-efi` builds the signed-UKI route by default (founder decision D-019). `make fixtures` now follows the board's route. `x86_64-efi` fixtures are on the signed-UKI route; `make fixtures SECUREBOOT=0` still makes GRUB-route fixtures. `vm`, `vm-do`, the cloud boards, `x86_64-efi-nvidia` and `x86_64-efi-rt` stay on GRUB. This section says how the same tests are judged on the UKI route.

**Starting state on the UKI route.**
- The tree is built with `--boot efi`. The disk carries one UKI per slot, signed with a **throwaway** db key made inside the fixture build and deleted with it. Only its public certificate (`db.crt`) is kept next to the fixtures. Every bundle carries the signed UKIs of the root it writes (`[image.efi]`, file `efi.vfat`).
- Firmware: the same OVMF build as the GRUB route, **without** Secure Boot. Secure Boot is optional per box; `CRITERIA-SECUREBOOT.md` (SB1–SB9) tests it on and off.
- The fixtures directory holds a file `boot-route` with the word `efi` or `grub`. The harness reads the route from it, never from the board name.

**Slot state on the UKI route.** Where a test reads "grubenv", it reads the firmware boot entries (`efibootmgr`) the way the health gate does (`os/gate/gate-slot-env-efi`):
- `<S>_OK=1` when the entry labelled `<S>` is in `BootOrder`, else `<S>_OK=0`;
- `<S>_TRY=1` when `BootNext` points at that entry, else `<S>_TRY=0`;
- `ORDER=` the labels `A` and `B` in `BootOrder` order (a slot not in `BootOrder` is not listed).

"grubenv unchanged" (T2, T11) means these five values are the same before and after, and they could be read (at least one entry labelled `A` or `B` exists).

**What differs, and why.** The firmware gives a new slot **exactly one** trial boot. `rauc install` sets `BootNext`; the firmware clears it when it uses it; any boot that ends without a commit lands on `BootOrder`'s first entry, which is the committed slot. GRUB gives three tries. So these tests are judged differently on the UKI route:

| ID | Test | PASS if (UKI route) | FAIL if |
|---|---|---|---|
| T0 | Build | As in §2, plus: the tree's RAUC system.conf says `bootloader=efi`, and every verity bundle that verifies carries the signed UKI image (`efi.vfat`) | As in §2, a GRUB-route tree, or a verifying verity bundle without the UKI image |
| T6 | Kernel panic | `bad-boot` to A: exactly **1** boot attempt (`BAD-BOOT` ×1), then the firmware boots B; the gate on B logs `RESULT fell-back slot=B version=2`; the slot state shows `A_OK=0`; the next reboot does not try A again | No attempt or more than 1, no fall-back, or A retried |
| T7 | Hang + watchdog | `bad-hang` to A: exactly **1** watchdog reset (`BAD-HANG` ×1), then the same fall-back as T6 | As T6 |
| T9 | Power cut in commit window | `good` installs to the other slot (B in the standard order). QEMU is killed after the first trial check on B and before the commit. The next boot is the slot `C` that was committed before the install (A after T8), and the gate logs `RESULT fell-back slot=C version=<C's version before the install>`; no gate `start slot=B` line appears after the cut; the slot state shows `B_OK=0`; no input | B started again, a commit of B, any other gate result, or input needed |

T1, T2, T3, T4, T5, T8, T10, T10r, T11, T4v and T5v keep their text; "grubenv shows `A_OK=0`" reads the slot state above. TC1 is a cloud-board test and stays on GRUB.

**Recorded, not judged:** on the UKI route a power cut during the trial (T9) ends the trial. The gate marks the update bad (`verdict=image-bad` unless that boot ran in recovery mode), so it is not retried on its own. The GRUB route retries it. T9 does not judge the verdict; this goes to the founder.

**Verdicts per board for this change's "done":** `x86_64-efi` (UKI route) must PASS T0–T5 plus T4v and T5v, as §4 asks. The nightly T6–T10 on the UKI route are reported. The GRUB route keeps the nightly `vm-do` run (T0–T10) and the Ubuntu-leg nightly on `x86_64-efi` with `SECUREBOOT=0` (T0–T5).

## 6. Amendment 2026-12-06: the data comes back with an automatic rollback (T4d)

**Written before the code it judges** (`internal/datasnap`, `onemind-data-snapshot.service`, `onemind-data-rollback.service`) was built or booted. T0–T11, T4v, T5v and every PASS/FAIL text above are unchanged. Why this section: until now a rollback put the old system back but left `/data` as the new version had written it (founder learning note 20, section 4, gaps 1 and 2). The update engine now takes a read-only local btrfs snapshot of the data subvolume `@` before every install, and the boot after an automatic rollback puts it back before `/data` is mounted, keeping what the new version wrote as a second read-only snapshot. T4d proves that on the real image, on top of T4 (the `bad-k3s` bundle boots, fails the gate and is rolled back with no human input).

**Starting state.** T4's own starting state (after T3: version `2` committed on B). The fixture's data partition is the default btrfs layout of `CRITERIA-DATABTRFS.md` (`@` mounted at `/data`). The harness installs the bundle with `rauc install` as T4 always did, so it asks for the local snapshot the way the update engine does just before its install: it writes `/data/onemind/update/local-snapshot-request.json` with `from` `2`, `to` `3` and `keep` `2`, and runs `systemctl start onemind-data-snapshot.service`. "Marker" means 32 random bytes compared by sha256.

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| T4d | Data back after T4's rollback | Before T4's install: marker M1 is written to `/data/onemind/t4d-old`, the snapshot service exits 0 and `local-snapshot-result.json` names a snapshot. On T4's trial boot (after the gate's `start slot=A version=3 mode=trial` line, before its verdict): marker M2 is written to `/data/onemind/t4d-new` and M3 over `/data/onemind/t4d-old`. After the gate's `mark-bad` and the reboot to B: the console shows a line starting `ONEMIND-DATA-ROLLBACK: restored` on that boot, before the gate's `RESULT committed-boot slot=B version=2`; `/data/onemind/t4d-old` holds M1 and `/data/onemind/t4d-new` does not exist; `/data/onemind/bad-releases` still has a `version=3 verdict=image-bad` line (the gate's verdict survives the restore); `btrfs subvolume get-default /data` names `@`; with the btrfs top level mounted (`subvolid=5`), `onemind-update-snapshots/` holds exactly one snapshot whose name ends `_post-update_2_to_3`, `btrfs property get -ts` on it says `ro=true`, and it holds M2 in `onemind/t4d-new` and M3 in `onemind/t4d-old` | No snapshot before the install, no restore line or one after the gate's verdict, M3 or M2 in the live `/data`, the gate's verdict lost, a different default subvolume, the post-update snapshot missing, writable or without M2 and M3, or T4 itself failing |

**Not judged here.** A box whose `/data` is ext4 (installed before #152) or whose encrypted data disk stays locked keeps no local snapshot; the snapshot service then exits 0 with a `skipped` reason in its result file, and T4d is **BLOCKED** with that reason, never PASS (the unit tests in `internal/datasnap` cover the skip reasons). The fell-back path (a trial that crashes before the gate decides, T6/T7) restores by the same rule from the trial marker; it is covered by the unit tests, not booted here.

**Verdicts for this change's "done":** `x86_64-efi` must PASS T4d alongside T4 and T4v. Every other board is reported.

## 7. Amendment 2026-12-07: when T4d applies, and how a BLOCKED T4d counts

**Written before the harness change it describes ran anywhere.** Sections 1–6 and every PASS/FAIL text above are unchanged. Why this section: the first real-key dry run of the security nightly (run 47808290279) ran the battery on `vm-do`, whose shipped layout formats the data partition as ext4. T4d was reported BLOCKED with the snapshot service's ext4 reason, exactly as section 6 says, but the battery's exit status counted that BLOCKED as a failure, although section 6 says such a box is "not judged here" and that boards other than `x86_64-efi` are reported.

- **T4d applies** on a board whose shipped layout (`os/boards/<board>/board.yaml` → its `layout`) gives `onemind-data` `fs: luks2` (shipped blank; first boot makes btrfs, D-020): today `x86_64-efi`, `x86_64-efi-rt`, `x86_64-efi-nvidia` and `cloud-proxmox`. There a BLOCKED T4d fails the battery, whatever its reason, as before.
- **T4d does not apply** on a board whose shipped layout gives `onemind-data` `fs: ext4` (today `vm`, `vm-do`, `arm64-efi`, `rpi5` and the `cloud*` boards other than `cloud-proxmox`): the product keeps no local snapshot there by design. The battery still runs T4d's first step (marker M1 and the snapshot request) and T4 in full. T4d is then recorded **BLOCKED** with the service's reason, never PASS, and marked `reported_only` in `results.json` (shown as "reported only" in the summary); such a BLOCKED does not fail the battery's exit status only when all of these hold: the snapshot service exited 0, its result file names no snapshot, and its `skipped` reason begins `the data disk is ext4, not btrfs`.
- Anything else on an ext4 board (the service exiting non-zero, any other skip reason, or a snapshot taken) is judged by section 6's table as before: a snapshot taken there must PASS T4d or the battery fails. A board whose layout cannot be read counts as a board where T4d applies.
- Every other verdict keeps its rule: the battery exits 0 only when every other result is PASS or OBSERVED.

## 8. Note 2026-12-08: two tiers of boards; which boards the batteries still run on

**No criterion changes.** Sections 1–7 and every PASS/FAIL text above are unchanged. Why this note: on 2026-12-08 the founder decided "remove the cloud image from being built, period, because we want to focus on the foundation images", and split the boards into two tiers. **Tier 1** is `x86_64-efi` and its installer stick: built and tested on every OS change and by every release. **Tier 2** is every other board (`arm64-efi`, `vm`, `vm-do`, the `cloud*` boards of `CRITERIA-CLOUD.md`, `rpi5`, `jetson-orin`, the GPU and realtime variants): it never gates a merge or a release, and `boards-weekly.yml` only builds it, once a week and on demand. The board folders, `os/cloud/` and the `make` targets stay in the repository.

- **What still runs is judged exactly as before:** `x86_64-efi`: T0–T5 with T4v, T5v and T4d on every image run and in the security nightly, T0–T11 nightly. `arm64-efi`: T0–T1, now only on a full dispatch of `image.yml` (run by hand), no longer in the security nightly.
- **What no longer runs, and so has no verdict:** every line above that names `vm-do` (section 3 item 6, TC1, the per-board verdicts of sections 3 and 5, the T4d rule of section 7 for `vm-do`), all of `CRITERIA-CLOUD.md` (C0–C6), and the `arm64-efi` verdict as a condition of a release. They are kept as written and apply again, unchanged, on the day such a board is tested again.
- **Coverage this removes, said plainly:** the nightly T0–T10 and the security nightly's T0–T5 on a GRUB-route Debian image (`vm-do` was the only GRUB-route board with a battery), TC1 (cloud-init first boot), the cloud tests C0–C6, and T0–T1 on `arm64-efi` before a release. The GRUB route itself stays under test through the boot menu lock on GRUB-route fixtures in every image run and the nightly Ubuntu leg (T0–T5, GRUB-route fixtures on `x86_64-efi`).
- **Follow-up, not part of this note:** a nightly Debian battery on GRUB-route `x86_64-efi` fixtures (`route: grub`), to put T6–T10 back on the GRUB route without a tier 2 board.

## 9. Amendment 2026-12-13: a bounded start for K3s on a trial boot (T12)

**Pre-registered before the gate or T12 changes.** Serves the A/B commit gate (brief 30 B5)
and issue #2374. A real K3s offline import can take longer than the original 300 s
before the kubelet will answer. The K3s trial now has an absolute 900 s deadline. Its
300 s fresh-health budget starts when the API and kubelet first pass G1 and G2 and
ends by the absolute deadline. Leaf trials keep the existing deadline. The committed
slot's report-only watch and every T1–T11 verdict and freshness check stay as written.

On an isolated x86_64-efi VM, use the normal version 1 disk and correctly signed
version 2 bundle. On the trial boot only, a QEMU-provided systemd drop-in defers K3s
startup for 310 seconds. After install, give the guest no commands until the gate
decides. **T12 passes** when the health gate observes K3s startup after the old 300 s
deadline, then records three consecutive full passes and marks B/version 2 good
before the 900 s ceiling. The pre-install data marker must match and another boot
must report B/version 2 as committed. An earlier decision, a late commit, a reboot
to A, or a health gate that passes without all three checks fails T12. Existing T4
and T5 still require rollback with `image-bad` when the API or kubelet never starts.

## 10. Amendment 2026-12-13: T10r on the signed-UKI route goes through the owner's rollback (T10g, T10m)

**Pre-registered before the harness change runs.** Serves the A/B commit gate (brief 30 B5) and the light
anti-downgrade check of Lane S part S-E (`CRITERIA-SECUREBOOT.md` section 7, SE3 and SE4). Since that check
landed (b14d47020, 2026-12-02), the nightly's T10r on `x86_64-efi` failed every night: T10 commits the naive
bundle (version 7), and the gate then rightly refuses `good` (version 2) with `fail G9: version 2 is older than
the committed floor 7 and no rollback was requested` (nightly runs 48632430108, 48874427096, 49018084480). The
refusal is the behaviour SE3 asks for; T10r's text predates it. On the signed-UKI route T10r therefore runs in
three steps. On the GRUB route (no anti-downgrade check) T10r runs as written in section 2, unchanged.

| ID | Check | PASS if | FAIL if |
|---|---|---|---|
| T10g | Downgrade refused at boot (the boot proof SB10 of `CRITERIA-SECUREBOOT.md`) | Installing `good` (version 2) from the naive-committed slot with no `/data/onemind/rollback-requested` ends the trial with `mark-bad` on the other slot, version 2, the gate's line names `fail G9: version 2 is older than the committed floor <naive version>`, the next boot is `committed-boot` on the naive slot and version, and `/data/onemind/uki-floor` reads the naive version before and after | It commits version 2, fails for another reason, does not return to the naive slot, or the floor changes |
| T10r | Recovery | The owner's approved rollback is written first, as `internal/host/rollback.go` writes it (`/data/onemind/rollback-requested`, one line `<RFC3339 UTC> version=2`, written to a `.tmp` file, synced and renamed). Then section 2's text applies unchanged: installing `good` commits `mark-good` on the other slot, version 2 | Does not commit |
| T10m | The rollback is used once | After T10r's commit, `/data/onemind/rollback-requested` is gone and `/data/onemind/uki-floor` reads `2` | The marker stays, or the floor is not 2 |

No other test changes. T10g adds one `image-bad` line for version 2 to `bad-releases`; TD1–TD3 compare that file
before and after their own boots, so their verdicts do not change. Cost: one more install and two more boots in the
nightly (about 4 minutes).

## 11. Amendment 2026-12-13: build once, check before use (CI provenance of the rootfs, fixtures and Secure Boot image)

**Pre-registered before the first CI run that uses it. No criterion changes.** Every test ID, every PASS/FAIL text,
every harness, timeout and gate in this file and in `CRITERIA-FIRSTBOOT.md`, `-ROLLBACK.md`, `-BOOTLOCK.md`,
`-FIREWALL.md`, `-SECUREBOOT.md`, `-UKIFLOWS.md` and `-RESCUE.md` stay as written. What changes is only where the disks
the tests boot are built, in `image.yml` (pull requests, pushes and the nightly image run):

- **Before:** each leg built its own rootfs tar (11 times a run), the same signed-UKI-route fixtures (`make fixtures
  BOARD=x86_64-efi UPTO=T5`, 5 times), the GRUB-route fixtures and the Secure Boot test image (`make
  secureboot-image`, 3 times). On the R530 runner pool these parallel builds took 50 to 75 minutes each.
- **Now:** the x86 Debian rootfs, the UKI/T5 and GRUB/T1 fixture sets, and the Secure Boot test image each have a
  single producer. A full dispatch also shares its arm64 Debian rootfs between the image and battery. Each upload
  publishes its immutable artifact ID and the producer publishes the payload SHA-256. The downloader selects that
  single ID in the current workflow run, uses a fresh directory, and verifies the expected filename and digest.
  A fixture archive also has an exact file layout, a recipe, run and commit record, and the build's disk and
  certificate checksums. The consumer installs it only after verification. Missing inputs fail CI instead of
  invoking Make's standalone rebuild path.
- **T0** is checked once, in `build-fixtures` (or `build-fixtures-grub`). Its `t0.json` travels inside the checked
  set, and `run-tests.py` reads it exactly as before. The battery `tests` leg still uploads it.
- **Throwaway keys: one set per run instead of one per leg.** `mkfixtures.sh` and `secureboot-image.sh` make fresh
  throwaway keys on every build, so today's legs were never byte-identical to each other either. No check can pass
  with a shared set that would fail with per-leg keys. Every leg boots its own copy of the disk in its own VM, with
  its own firmware variables, and no test compares keys across legs. Each check compares the box only with the keys
  of the build it booted: signed versus wrong key (T2, T3), the db certificate in its own firmware (SB1 to SB9) and the
  dev CA on its own disk. Those relations are the same in one build whether one leg or five use it.
- **Standalone runs:** nightly, security-nightly and direct battery dispatch keep their own builds. The encrypted
  data test uses the shared x86 rootfs and makes its own LUKS fixtures. The USB installer uses the shared rootfs and
  assembles its own disk and matching throwaway CA and bundles. Pi 5 builds its own rootfs for its single image job.
- **Completeness:** the smoke and Secure Boot gates still check the same suite commands and verdicts. The unit tests
  check producer wiring, sparse archives, missing and changed inputs, and the workflow-run and recipe checks.

## 12. Note 2026-12-26: the arm64-efi battery is back in the security nightly, apart from x86

**No criterion changes.** Sections 1–11 and every PASS/FAIL text above are unchanged. Why this note: section 8 says that
`arm64-efi` no longer runs in the security nightly. The founder has since made ARM64 an equal target: it is built and
tested with every release run, and a fault on it never holds back an x86 release.

- **What runs again:** `arm64-efi`, T0–T1 of this file and the first-boot battery (`CRITERIA-FIRSTBOOT.md`, F4 with a
  real update from slot A to slot B included), in the job `battery-arm64-efi` of `security-nightly.yml`, from the run's
  own snapshot and on `ubuntu-24.04-arm`. The runner's exit rules are unchanged: a FAIL makes the job red.
- **What its verdict decides:** nothing for `x86_64-efi`. No job that builds, signs or publishes x86 waits for an ARM64
  job, neither directly nor through another job (`test/unit/test_nightly_publish_assets.py`). It is not a condition of
  a release, as section 8 says. A red ARM64 job does make the run as a whole red, and `scripts/release/promote.py`
  promotes only a run that is green as a whole.
- **What stays as section 8 has it:** every other board of tier 2 is built weekly and on demand and has no battery here.
  `arm64-efi` keeps its place in that weekly list.

## 13. Amendment 2026-12-26: the release's x86_64-efi battery runs as three legs on the build's own rootfs (WO-142)

**Written before the harness, the workflow or any run used it. No PASS/FAIL text changes.** Founder order 2026-12-26
(Zeus, through Legacy AI; work order WO-142). It covers one caller, the job `battery-x86_64-efi` of `security-nightly.yml`;
every other run keeps its own sections. For that caller it replaces section 11's line that security-nightly keeps its own
build.

**The cases.** The one job ran sixteen cases: T0, T1, TN0, TN1, TN2, T2, T11, T3, T4d, T4, T4v, T5, T5v, TD1, TD2, TD3.
Each is now owned by exactly one leg. A leg first brings its own box to the state its cases start from, with the cases
named under "start"; they are judged by the same text and fail the leg just the same.

| Leg | Start (repeated) | Owns |
|---|---|---|
| `updates` | none | T0, T1, TN0, TN1, TN2, T2, T11, T3, T4d, T4, T4v |
| `stale-ready` | T0, T1, T3 | T5, T5v |
| `datafail` | T0, T1, T3 | TD1, TD2, TD3 (`CRITERIA-DATAFAIL.md` section 6) |

- **A leg passes only if** every verdict passes and it recorded exactly its start and own cases, each once. A leg that
  ends early, runs one case too few or one too many fails.
- **All three legs must be green** before `tuf` can start. A failed, cancelled, timed-out or skipped leg stops the release.
- **The bytes.** One job builds the rootfs. The `build` job makes the signed image from that file, and every leg makes its
  fixtures from that file, each after checking its SHA-256. What a leg boots is therefore that rootfs with the test
  overlay, a test version number and throwaway keys, as fixtures always were. It is not the finished, release-signed bundle.
- **T0** checks a fixture build, and each leg builds its own fixtures, so each leg records T0 for the fixtures it boots.
- **T5's start state differs from the full order in one way:** slot `A` holds the committed version 1 (`A_OK=1`), not a
  version 3 already marked bad (`A_OK=0`). Its PASS text asks for `A_OK=0` afterwards. **Not covered by the release run any
  more (reported, never claimed):** a second bad update directly after a first. The full order on `main` still covers it.
