# QEMU battery, data disk failure: pass/fail criteria (pre-registered)

**Status:** PRE-REGISTERED. Written 2026-11-14 before the recovery mode it judges (`os/recovery/`) was built into any image or booted. Its sha256 at that moment is in `PREREGISTRATION.sha256` and in the commit that adds it, which comes before the code. Nothing here may change afterwards except typo fixes; any other change is a new, dated section at the end. Results never live here (they go to the battery's `results.json` and CI logs).

**Serves:** the gap found in the umbrelOS image study (a failed data disk must not stop a box in a systemd emergency shell), CORE-UPDATE-8 / `docs/leap/core/UPDATES.md` §3.5 (rescue that works with k3s stopped), REC-DEC-45 (the `environment-bad` verdict), D-007. Design: `os/recovery/README.md`. **Does not replace** `CRITERIA.md`: T0–T11 keep their own criteria and run first on the same disk.

## 1. Starting state and rules

- The tests run in `test/qemu/run-tests.py` after the last test the run selected, whenever `--upto` is `T5` or later, on the battery's own disk and VM. They start from whatever committed state the earlier tests left (they read the booted slot and version; they do not assume one).
- **"Detach the data disk"** means: with QEMU stopped, rename the GPT partition `onemind-data` to `onemind-data-detached` in the disk image (`sgdisk -c`), so no partition carries the label the box mounts by. **"Restore"** renames it back. Nothing else in the image changes: the filesystem and its contents are untouched. This is how a missing, unplugged or dead data disk looks to the box.
- "Recovery state" means all of: the console shows `ONEMIND-RECOVERY: entered slot=<S> version=<V> reason=missing decision=<D>`; `onemind-recovery.target` is active; `emergency.target` and `rescue.target` are inactive; `onemind-health-gate.service` and `k3s.service` never started on that boot.
- "Reachable" means all of: the guest has a global IPv4 address; `http://<that address>:8080/` answers from inside the guest with HTTP status 503 and a body that contains `data disk`; the same page answers from the **host** through a QEMU forwarded port (an off-box client), and `/status.json` there returns JSON with `"state": "recovery"`; the same host check passes again at least 60 s later, and the serial shell still answers.
- No human input except the defined power-offs, disk edits and the reboots the test sends.
- Timeouts (wall clock): recovery line 600 s after QEMU starts; gate result as in `CRITERIA.md`.
- A test that cannot run because of an environment limit is **BLOCKED** with the reason, never PASS. A harness bug may be re-run once and is named as such. Every verdict records the board, KVM or TCG, and the host CPU count.

## 2. Tests

| ID | Test | PASS if | FAIL if |
|---|---|---|---|
| TD1 | Committed slot, data disk detached | Power off, detach, boot: the box reaches the recovery state on the committed slot `S` with `decision=committed` and is reachable; the ESP file `/boot/efi/onemind/data-failed` names `slot=S`; the bootloader shows `S_OK=1` and `S_TRY=0` (the try counter was reset, so repeated boots do not walk the box back to the other slot). Power off, restore, boot: the gate logs `RESULT committed-boot slot=S version=V`, the ESP note is gone and its line is in `/data/onemind/data-failures.log` | Emergency or rescue mode, no recovery line, the page not answering (in the guest or from the host), the gate or k3s started, the try counter not reset, or the restored boot not committing `S` |
| TD2 | Update trial, data disk detached | Install `good` (v2) to the other slot `T`, power off (no reboot), detach, boot: the box reaches the recovery state on `T` with `decision=trial` and is reachable; `T_OK=1` (not marked bad); `/boot/efi/onemind/pending` names `T`. Power off, restore, boot: the gate logs `RESULT mark-good slot=T version=2`, and `/data/onemind/bad-releases` has no line with `version=2` | `T` marked bad, a fall-back, a `mark-bad` or `unhealthy` result, or a `version=2` line in `bad-releases` |
| TD3 | Data disk stays failed for the whole trial | Install `good` (v2) to the other slot `T2`, power off, detach, boot: three boots of `T2` each reach the recovery state on `T2` with `decision=trial` (the test reboots after each); the fourth boot reaches the recovery state on the other slot `O` with `decision=fell-back`. Power off, restore, boot: the gate logs `RESULT fell-back slot=O version=2` with `verdict=environment-bad`, and the last line of `/data/onemind/bad-releases` ends with `version=2 verdict=environment-bad` | Any boot not in recovery, a fourth boot not on `O`, `verdict=image-bad`, or no `environment-bad` line |

**Verdicts per board for this change's "done":** `x86_64-efi` and `vm-do` must PASS TD1–TD3 (both run `--upto T5` in `image.yml`). `arm64-efi` runs `--upto T1` and does not run them; that is reported, not required.

## 3. What these tests do not cover (reported, never claimed)

- A **corrupted** filesystem (the partition is there but `fsck` or `mount` fails, reason `unmountable`), a data partition mounted read-only (`read-only`), and a failed bind mount (`layout`). The same guard handles them, but no fixture produces them deterministically in v0: `e2fsck -p` tries the backup superblocks by itself, so a zeroed superblock is not a stable fixture.
- Real hardware (a pulled USB disk, an SSD that dies while running). Hardware runs wait on F-25.
- A box whose data disk comes back while it is in recovery: v0 stays in recovery until the next boot, by design (`os/recovery/README.md`).

## 4. Amendment 2026-12-03: data disk failure on the signed-UKI route (Lane S, part S-K)

**Written before TD1–TD3 ran on the signed-UKI route.** §1–§3 are unchanged and still judge the GRUB route. The starting state, the slot state reading and the one-trial-boot rule are the ones in `CRITERIA.md` §5. Why TD2 and TD3 differ: on GRUB, a trial boot that ran in recovery mode leaves two more tries. On the UKI route the firmware has already used the trial's only `BootNext`, so the next boot is the committed slot, and the gate's fell-back mode judges the trial. Its recovery-mode note makes that verdict `environment-bad` (re-offered, REC-DEC-45), not `image-bad`.

| ID | Test | PASS if (UKI route) | FAIL if |
|---|---|---|---|
| TD1 | Committed slot, data disk detached | As in §2. "The bootloader shows `S_OK=1` and `S_TRY=0`" reads the firmware slot state (`CRITERIA.md` §5) | As in §2 |
| TD2 | Update trial, data disk detached | Install `good` (v2) to the other slot `T` (exits 0), power off (no reboot), detach, boot: the box reaches the recovery state on `T` with `decision=trial` and is reachable; `/boot/efi/onemind/pending` names `T` and version 2; the slot state shows `S_OK=1` (the committed slot is still in `BootOrder`). Power off, restore, boot: the gate logs `RESULT fell-back slot=S version=V` with `verdict=environment-bad`; `/data/onemind/bad-releases` gains exactly one `version=2 verdict=environment-bad` line and no `version=2 verdict=image-bad` line | Not in recovery on `T`, any other gate result, `verdict=image-bad`, or the line counts not as stated |
| TD3 | Data disk stays failed for the whole trial | Let `C` be the slot the gate committed or fell back to at the end of TD2. Install `good` (v2) to the other slot `T2`, power off, detach, boot: **one** boot of `T2` reaches the recovery state with `decision=trial`; the test reboots; the second boot reaches the recovery state on `C` with `decision=fell-back`. Power off, restore, boot: the gate logs `RESULT fell-back slot=C version=<C's version>` with `verdict=environment-bad`; `bad-releases` gains exactly one more `version=2 verdict=environment-bad` line, and its last line ends with `version=2 verdict=environment-bad` | Any boot not in recovery, the second boot not on `C`, `verdict=image-bad`, or no new `environment-bad` line |

**Recorded, not judged:** on the UKI route, an update whose trial boot hit a dead data disk is not committed when the disk comes back; the gate falls back and says "re-offered". On GRUB it is committed on the restored boot (TD2). This goes to the founder (recovery mode could arm `BootNext` again; Lane S part S-IJ owns recovery).

**Verdicts per board:** `x86_64-efi` (UKI route) must PASS TD1–TD3; `vm-do` (GRUB) keeps §2.

## 5. Amendment 2026-12-19: a separate data-failure leg on pull requests and in the merge queue only

**Founder decision 2026-12-19 (Zeus, through Legacy AI; epic #2454).** Written before the harness, the workflow or any run
used it. §1–§4 are unchanged, and they still decide every run this section does not name.

**Why:** the x86_64-efi battery's tests leg (`T0`–`T5`, then TD1–TD3 on the same disk and VM) is the longest job of every
image run: 79 minutes on a GitHub-hosted runner (run 50455598019), of which TD1–TD3 take about 21. It decides how long a
pull request waits for its answer.

**Which runs split (the only change):** image.yml runs started by `pull_request` or `merge_group` run TD1–TD3 in a leg of
their own, called **datafail**:
- The **tests** leg runs everything it ran before, in the same order and with the same rules, except TD1–TD3.
- The **datafail** leg boots its own copy of the same fixtures: the built-once set its run made, checked by SHA-256 like
  every leg. It records `T0` and runs `T1` (first boot to the committed slot) exactly as `CRITERIA.md` judges them. Then
  it runs TD1–TD3 from that committed state, with nothing in between.
- The tables of §2 (GRUB) and §4 (signed-UKI route) judge TD1–TD3 unchanged. §1's rule already covers the new starting
  state: "they read the booted slot and version; they do not assume one". In the datafail leg that state is slot `A`,
  version 1, with no update history, where the full order leaves the state `T5` ended in.
- A split run passes only if both legs pass and the datafail leg recorded TD1, TD2 and TD3, each once. A datafail leg
  that ends without all three fails, even when every verdict it did record is PASS.

**Which runs keep the full order (§1 as written):** the nightly (`schedule`), every push to `main` or `release/next`,
every manual dispatch, the release path (`release.yml`, `security-nightly.yml`) and any other caller of the battery. There
TD1–TD3 run after `T5`, on the battery's own disk and VM, from whatever committed state the earlier tests left.
**A release needs a green full-order run.** A green split run is not evidence for the full order.

**What the split run does not cover (reported, never claimed):** TD1–TD3 on a box that already went through the update
history of `T2`–`T5` (a committed `B`, `image-bad` lines already in `bad-releases`, a used try counter). The full order
covers that every night, on every push to `main`, and in every release run.

## 6. Amendment 2026-12-26: the release run splits too (WO-142)

**Founder order 2026-12-26 (Zeus, through Legacy AI; work order WO-142).** Written before the harness, the workflow or any
run used it. §1–§4 are unchanged. §5 is unchanged for the runs it names.

**Founder decision 2026-12-26, for releases only.** Asked whether the release test may run in parts although §5 says "A
release needs a green full-order run", Zeus answered on December 26, 2026: "yes run it in three parts". So for **one**
caller, the `battery-x86_64-efi` job of `security-nightly.yml`, this section replaces two sentences of §5: that the release
path keeps the full order, and that a release needs a green full-order run. In their place:

**A release needs all three parts green, together covering every case of the full order, on one root filesystem file that
each part and the signed image's build check by SHA-256** (`CRITERIA.md` §13).

**Every other run keeps the full order as §5 says:** `image.yml` on a push to `main` or `release/next`, on its nightly
schedule and on a dispatch, and `nightly.yml`. Nothing in those runs changes.

**Why:** the release's battery is one job that runs its cases one after the other: 109 minutes in run 51748228403. The
order asks for the same cases as parallel legs, each case still run and still able to stop the release.

**What changes:** the release run has three legs (`CRITERIA.md` §13). TD1–TD3 run in the leg `datafail`, on its own disk
and VM: `T0`, `T1`, then `T3` (the good update, committed on `B`), then TD1–TD3 with nothing in between. The tables of §2
and §4 judge them unchanged. The start state is slot `B`, version 2 committed, the same committed slot and version as in the
full order. It is closer to the full order than §5's leg, which starts on slot `A`, version 1.

**A leg passes only if** every verdict is PASS and it recorded exactly the cases `CRITERIA.md` §13 gives it, each once. The
release needs all three legs green.

**What the release run no longer covers (reported, never claimed):** TD1–TD3 on a box that has already refused two bad
updates (`image-bad` lines for versions 3 and 4 in `bad-releases`, version 4 left in slot `A`). The full order of §1
covers that in the runs named above, but on those runs' own builds, not on the release's, and a release does not wait for
them.
