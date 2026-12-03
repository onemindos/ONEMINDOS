#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery, the GRUB route's boot lock, owner rollback, recovery mode and factory reset asked again on
the signed-UKI route (U1-U5). Criteria: test/qemu/CRITERIA-UKIFLOWS.md (pre-registered; never edited to make a
result pass). Lane S part S-IJ, D-019.

Reuses secureboot.py's Secure Boot VM and efibootmgr reader, firstboot.py's NoCloud seed, rollback.py's host-socket
calls, dataenc.py's factory-reset arming and run-tests.py's data-disk detach and recovery line. Input is the output
directory of `make secureboot-image` (disk.img, bundles.img, db.crt). Throwaway keys only, made here. Runs in the
tools container:

  python3 -I ukiflows.py --images DIR --work DIR --log serial.log [--results r.json] [--only U3,U4]
"""
import argparse, importlib.util, json, os, re, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, fn):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sb = _load("secureboot_harness", "secureboot.py")    # SBVM, parse_efi, SB_ON, the firmware files, uki
battery = sb.battery                                  # run-tests.py: GATE, RECOV, set_data, install, tag
fb = _load("firstboot_harness", "firstboot.py")      # make_work (disk copy, bundles link, NoCloud seed), CONFIGURED
rb = _load("rollback_harness", "rollback.py")        # host_status, post, op_state, slots over /run/onemind/host.sock
de = _load("dataenc_harness", "dataenc.py")          # ARM_CMD, MARK_CMD, RESET_AFTER, SUBVOLS_CMD, guest_vals

ADVICE = r"ONEMIND-FIRSTBOOT: no boot menu on this box[^\n]*"
PW_LINE = "ONEMIND BOOT MENU PASSWORD"
PLAIN_READY = r"ONEMIND-DATA-CRYPT: data partition ready \(btrfs, unencrypted\)"
GATE_WAIT, INSTALL_WAIT, RECOVERY_WAIT, CONFIG_WAIT, RESET_WAIT = 1500, 2400, 600, 900, 1200
V1, V2 = "1", "2"
ESP_BOOT = "/boot/efi/EFI/BOOT"
ALL = ("U1", "U2", "U3", "U4", "U5")
RESULTS = []


def record(tid, ok, detail):
    verdict = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    RESULTS.append({"test": tid, "verdict": verdict, "detail": detail})
    print(f"===> {tid}: {verdict} {detail}", flush=True)


class UKIVM(sb.SBVM):
    """secureboot.py's VM (Secure Boot OVMF, enrolled throwaway keys, the bundles disk) plus the NoCloud seed disk that
    firstboot.py's make_work leaves in the work directory, when the chain uses one (chain 1)."""

    def __init__(self, work, logf, varsfile, seed):
        super().__init__(work, logf, os.path.join(work, "disk.img"), varsfile, os.path.join(work, "bundles.img"))
        self.seed = seed

    def qemu_cmd(self):
        cmd = super().qemu_cmd()
        seed = os.path.join(self.fx, "seed.img")
        if self.seed and os.path.exists(seed):
            i = cmd.index("-serial")
            cmd[i:i] = ["-drive", f"if=virtio,format=raw,readonly=on,file={seed}"]
        return cmd


# The chain's enrolled variable store. Not "VARS.fd": the battery VM's constructor copies the board's plain store (no
# keys) to <work>/VARS.fd, which overwrote the enrolled one and booted every chain with Secure Boot off (first CI run).
VARS_NAME = "VARS-SB.fd"


def chain_vm(w, logf, enrolled, seed):
    """The chain's VM on a fresh copy of the enrolled store (copied after the VM exists, under its own name)."""
    vs = os.path.join(w, VARS_NAME)
    vm = UKIVM(w, logf, vs, seed)
    shutil.copy(enrolled, vs)
    return vm


# ------------------------------------------------------------------ verdicts (pure, unit-tested)
def on_slot(st, slot):
    """The box booted `slot` from its own firmware entry, that entry leads BootOrder and no BootNext is left."""
    return (st.get(slot) is not None and st.get("BootCurrent") == st[slot]
            and st.get("BootOrder", [])[:1] == [st[slot]] and st.get("BootNext") is None)


def u1_verdict(c):
    """U1: configured, one advice line naming the firmware admin password, no password line or file, A committed;
    after the reboot `already configured`, A committed, and neither line again."""
    return (c["sb_on"] and c["configured"] and c["advice"] == 1 and c["advice_ok"] and c["pw_lines"] == 0
            and c["gate1"] == ("committed-boot", "A", V1) and c["files"] == {"user.cfg": "no", "grub.cfg": "no", "pw": "no"}
            and c["already"] and c["gate2"] == ("committed-boot", "A", V1) and c["advice2"] == 0 and c["pw_lines2"] == 0)


def u2_verdict(c):
    """U2: B committed after the update, rollback offered and taken, the box back on A at version 1 with no trial,
    version 2 recorded as owner-rollback, no marker, the operation succeeded, and still A after a plain reboot."""
    return (c["install_rc"] == 0 and c["installed"].get("B") is not None and c["installed"]["BootNext"] == c["installed"]["B"]
            and c["gate_b"] == ("mark-good", "B", V2) and c["offered"] and c["post"] == "202"
            and c["gate_rb"] == ("committed-boot", "A", V1) and on_slot(c["after_rb"], "A")
            and f"version={V2}_verdict=owner-rollback" in c["bad"] and c["pending"] == "no" and c["op"] == "succeeded"
            and c["gate_again"] == ("committed-boot", "A", V1) and on_slot(c["after_again"], "A"))


def u3_verdict(c):
    """U3: recovery on committed A (`missing`, `committed`), reachable in the guest, ESP note, no drift to B; the
    restored boot commits A and moves the note to data-failures.log."""
    d = c["recovery"]
    return (c["gate1"] == ("committed-boot", "A", V1)
            and (d["slot"], d["version"], d["reason"], d["decision"]) == ("A", V1, "missing", "committed")
            and d["recovery_active"] and d["no_emergency"] and d["gate_k3s_never_started"] and d["guest_page"]
            and d["esp_note"] and on_slot(d["efi"], "A")
            and c["gate_restored"] == ("committed-boot", "A", V1) and c["note_moved"])


def u4_verdict(c):
    """U4: the one trial boot of B ran in recovery (`trial`, marker B:2); the restored boot is on A, the gate fell back
    with verdict environment-bad, and bad-releases' last line says so."""
    d = c["recovery"]
    return (c["install_rc"] == 0 and c["installed"].get("B") is not None and c["installed"]["BootNext"] == c["installed"]["B"]
            and (d["slot"], d["version"], d["reason"], d["decision"]) == ("B", V2, "missing", "trial")
            and d["recovery_active"] and d["esp_marker"] == f"B:{V2}"
            and c["gate_restored"] == ("fell-back", "A", V1) and "verdict=environment-bad" in c["gate_line"]
            and c["last_bad"] == f"version={V2}:verdict=environment-bad" and on_slot(c["after"], "A"))


def u5_verdict(c):
    """U5: CRITERIA-DATARESET.md R1's plain-box rule, Secure Boot on in every boot, and the slots untouched (A)."""
    v = c["after"]
    return (c["ready1"] and c["gate1"] == ("committed-boot", "A", V1) and c["armed"] not in ("", "0") and bool(c["old_uuid"])
            and bool(v.get("UUID")) and v.get("UUID") != c["old_uuid"] and v.get("ARMED") == "no" and v.get("DONE") == "yes"
            and v.get("MA") == "no" and v.get("MB") == "no" and v.get("STOR") == "1" and v.get("FAILED") == "0"
            and "/dev/mapper" not in v.get("SRC", "") and c["plain_line"] and not c["recovered"]
            and c["sb_boots"] >= 3 and c["gate_last"] == ("committed-boot", "A", V1) and on_slot(c["efi"], "A"))


# ------------------------------------------------------------------ guest reads
def efi(vm):
    return sb.efi_state(vm)


def recovery_boot(vm):
    """One recovery boot: the console line, then the state CRITERIA-DATAFAIL.md §1 reads, from inside the guest only
    (this VM forwards no host port), plus the ESP notes and the firmware entries."""
    slot, ver, reason, decision = vm.expect_line(battery.RECOV, RECOVERY_WAIT).groups()
    vm.shell_ready()
    d = {"slot": slot, "version": ver, "reason": reason, "decision": decision}
    _, o = vm.run("for u in onemind-recovery.target emergency.target rescue.target; do echo \"ACT_${u%%.*}=$(systemctl is-active $u)\"; done; "
                  "for u in onemind-health-gate k3s; do echo \"RAN_$u=$(systemctl show -p InactiveExitTimestampMonotonic --value $u.service)\"; done; "
                  "ip=$(ip -4 -o addr show scope global | awk '{print $4}' | cut -d/ -f1 | head -n1); "
                  "for i in $(seq 60); do c=$(curl -s -o /dev/null -w '%{http_code}' http://$ip:8080/); [ \"$c\" = 503 ] && break; sleep 2; done; "
                  "echo \"CODE=$c\"; "
                  f"echo \"NOTE=$(grep -c ' slot={slot} version={ver} ' /boot/efi/onemind/data-failed)\"; "
                  "echo \"MARKER=$(cat /boot/efi/onemind/pending 2>/dev/null | tr ' ' :)\"", 300)
    t = lambda k: battery.tag(o, k) or ""
    d["recovery_active"] = t("ACT_onemind-recovery") == "active"
    d["no_emergency"] = t("ACT_emergency") != "active" and t("ACT_rescue") != "active"
    d["gate_k3s_never_started"] = t("RAN_onemind-health-gate") == "0" and t("RAN_k3s") == "0"
    d["guest_page"] = t("CODE") == "503"
    d["esp_note"] = t("NOTE") not in ("", "0")
    d["esp_marker"] = t("MARKER")
    d["efi"] = efi(vm)
    return d


def short(d):
    """The detail line: firmware states cut to the entries and orders, nested dicts the same way."""
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            v = sb.short(v) if "BootOrder" in v else short(v)
        out[k] = v
    return out


# ------------------------------------------------------------------ chains
def chain1(vm, want):
    """U1 then U2 (seeded first boot as hub)."""
    c = {}
    vm.mark("U1 first boot on the UKI route: no GRUB password, the firmware advice once")
    vm.start()
    c["configured"] = bool(vm.expect(fb.CONFIGURED, CONFIG_WAIT))
    time.sleep(3)
    vm.pos = 0                      # the gate line may come before the first-boot line (bootlock.py does the same)
    c["gate1"] = vm.wait_gate(GATE_WAIT)
    vm.shell_ready()
    text = vm.since(0)
    # The Secure Boot line is judged on the whole first boot's console, not waited for first: a missing line fails
    # U1 (u1_verdict) without stopping the chain, so U2 still gets its own verdict. The firmware's own reading is
    # kept next to it for the record only (it is not part of the PASS rule).
    c["sb_on"] = bool(re.search(sb.SB_ON, text))
    c["sb_state"] = sb.parse_sb_state(vm.run(sb.SB_STATE_CMD)[1])
    advice = re.findall(ADVICE, text)
    c["advice"], c["advice_ok"] = len(advice), bool(advice) and "firmware admin password" in advice[0]
    c["pw_lines"] = text.count(PW_LINE)
    _, o = vm.run(f"echo \"F_USER=$(test -e {ESP_BOOT}/user.cfg && echo yes || echo no)\"; "
                  f"echo \"F_GRUB=$(test -e {ESP_BOOT}/grub.cfg && echo yes || echo no)\"; "
                  "echo \"F_PW=$(test -e /run/onemind/boot-menu-password && echo yes || echo no)\"")
    c["files"] = {"user.cfg": battery.tag(o, "F_USER"), "grub.cfg": battery.tag(o, "F_GRUB"), "pw": battery.tag(o, "F_PW")}
    seg = vm.here()
    vm.send("systemctl reboot")
    vm.pos = seg
    c["already"] = bool(vm.expect(fb.ALREADY, CONFIG_WAIT))
    c["gate2"] = vm.wait_gate(GATE_WAIT, since=seg)
    vm.shell_ready()
    c["advice2"], c["pw_lines2"] = len(re.findall(ADVICE, vm.since(seg))), vm.since(seg).count(PW_LINE)
    record("U1", u1_verdict(c), f"{short(c)}")
    if "U2" not in want:
        return

    vm.mark("U2 owner rollback on the UKI route")
    c = {}
    rb.ensure_bundles(vm)
    c["install_rc"], _ = battery.install(vm, sb.SB5_BUNDLE, INSTALL_WAIT)
    c["installed"] = efi(vm)
    vm.send("systemctl reboot")
    c["gate_b"] = vm.wait_gate(GATE_WAIT)
    vm.shell_ready()
    # CRITERIA-ROLLBACK.md §4: slot A has no RAUC record of its version, so the update engine's note names it.
    note = json.dumps({"channel": "security", "current_version": V2, "available_version": None, "state": "committed",
                       "last_check": None, "last_result": f"committed {V2} (health gate passed)", "previous_version": V1,
                       "from_version": V1, "target_version": V2})
    vm.run(f"mkdir -p /data/onemind/update && echo '{note}' > /data/onemind/update/status.json; sync")
    vm.run("systemctl start onemind-host.socket", 60)
    c["offered"], c["reason"], _ = rb.host_status(vm)
    c["post"], _ = rb.post(vm, "u2-rollback", V1)
    c["gate_rb"] = vm.wait_gate(GATE_WAIT)
    vm.shell_ready()
    c["after_rb"] = efi(vm)
    _, _, c["pending"], c["bad"] = rb.slots(vm)
    c["op"], _ = rb.op_state(vm, "u2-rollback", 120)
    seg = vm.here()
    vm.send("systemctl reboot")
    c["gate_again"] = vm.wait_gate(GATE_WAIT, since=seg)
    vm.shell_ready()
    c["after_again"] = efi(vm)
    record("U2", u2_verdict(c), f"{short(c)}")


def chain2(vm, want):
    """U3 then U4 (no seed): a dead data disk on a committed slot, then during the one trial boot."""
    c = {}
    vm.mark("U3 data disk detached on committed slot A")
    vm.start()
    c["gate1"] = vm.wait_gate(GATE_WAIT)
    vm.shell_ready()
    vm.poweroff(); battery.set_data(vm, False); vm.restart("U3 boot with the data disk detached")
    c["recovery"] = recovery_boot(vm)
    vm.poweroff(); battery.set_data(vm, True); vm.restart("U3 boot with the data disk restored")
    c["gate_restored"] = vm.wait_gate(GATE_WAIT)
    vm.shell_ready()
    _, o = vm.run("echo \"ESPNOTE=$(ls /boot/efi/onemind/data-failed 2>/dev/null | wc -l)\"; "
                  f"echo \"MOVED=$(grep -c ' slot=A version={V1} decision=committed ' /data/onemind/data-failures.log)\"")
    c["note_moved"] = battery.tag(o, "ESPNOTE") == "0" and (battery.tag(o, "MOVED") or "0") != "0"
    ok3 = u3_verdict(c)
    record("U3", ok3, f"{short(c)}")
    if "U4" not in want:
        return

    vm.mark("U4 data disk detached for the one trial boot of slot B")
    c = {}
    c["install_rc"], _ = battery.install(vm, sb.SB5_BUNDLE, INSTALL_WAIT)
    c["installed"] = efi(vm)
    vm.poweroff(); battery.set_data(vm, False); vm.restart("U4 trial boot with the data disk detached")
    c["recovery"] = recovery_boot(vm)
    vm.poweroff(); battery.set_data(vm, True); vm.restart("U4 boot with the data disk restored")
    c["gate_restored"] = vm.wait_gate(GATE_WAIT)
    c["gate_line"] = vm.last_gate
    vm.shell_ready()
    _, o = vm.run("echo \"LAST_BAD=$(tail -n1 /data/onemind/bad-releases | cut -d' ' -f2- | tr ' ' :)\"")
    c["last_bad"] = battery.tag(o, "LAST_BAD") or ""
    c["after"] = efi(vm)
    record("U4", u4_verdict(c), f"{short(c)}")


def chain3(vm):
    """U5 (no seed): an armed factory reset on the UKI route."""
    c = {}
    vm.mark("U5 factory reset of a plain box on the UKI route")
    vm.start()
    c["ready1"] = bool(vm.expect(PLAIN_READY, CONFIG_WAIT))
    vm.pos = 0
    c["gate1"] = vm.wait_gate(GATE_WAIT)
    vm.shell_ready()
    c["old_uuid"] = de.guest_vals(vm, "echo UUID=$(blkid -s UUID -o value /dev/disk/by-partlabel/onemind-data)").get("UUID", "")
    de.guest_vals(vm, de.MARK_CMD.format(path="/data/onemind/e-marker", name="MA"))
    de.guest_vals(vm, de.MARK_CMD.format(path="/data/storage/e-marker2", name="MB"))
    c["armed"] = de.guest_vals(vm, de.ARM_CMD).get("ARMED", "")
    seg = vm.here(); vm.send("systemctl reboot"); vm.pos = seg
    vm.expect(PLAIN_READY, RESET_WAIT)
    c["gate_last"] = vm.wait_gate(GATE_WAIT)
    s = vm.since(seg)
    vm.shell_ready()
    c["after"] = de.guest_vals(vm, de.RESET_AFTER + de.SUBVOLS_CMD)
    c["plain_line"] = "making it plain btrfs, NOT encrypted" in s
    c["recovered"] = bool(re.search(battery.RECOV, s))
    # Every boot of the chain: the first, the arming reboot (wipe, then the unit restarts the box) and the fresh boot.
    c["sb_boots"] = len(re.findall(sb.SB_ON, vm.since(0)))
    c["sb_state"] = sb.parse_sb_state(vm.run(sb.SB_STATE_CMD)[1])   # for the record only, not in u5_verdict
    c["efi"] = efi(vm)
    record("U5", u5_verdict(c), f"{short(c)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", required=True, help="make secureboot-image's output: disk.img, bundles.img, db.crt")
    ap.add_argument("--work", required=True); ap.add_argument("--log", required=True)
    ap.add_argument("--results"); ap.add_argument("--only", default="")
    a = ap.parse_args()
    want = (set(a.only.split(",")) - {""}) or set(ALL)
    os.makedirs(a.work, exist_ok=True)
    accel, _ = battery.accel_for(battery.BOARDS["x86_64-efi"])
    print(f"accel={accel} cpus={os.cpu_count()}", flush=True)
    # Throwaway PK and KEK made here; db is the image's throwaway signing certificate (as secureboot.py does).
    kd = os.path.join(a.work, "keys"); os.makedirs(kd, exist_ok=True)
    pk = sb.uki.make_test_keys(os.path.join(kd, "own"))
    for n in ("PK", "KEK"):
        shutil.copy(pk[n][1], os.path.join(kd, f"{n}.crt"))
    shutil.copy(os.path.join(a.images, "db.crt"), os.path.join(kd, "db.crt"))
    enrolled = os.path.join(a.work, "VARS-enrolled.fd")
    sb.uki.enroll(sb.VARS, enrolled, kd)
    t0 = time.time()

    def run_chain(name, tids, seed, fn):
        if not want & set(tids):
            return
        w = os.path.join(a.work, name)
        fb.make_work(a.images, w)                      # disk.img copy, bundles.img link, seed.img
        vm = chain_vm(w, logf, enrolled, seed)
        # Fail fast only on chain 1: recovery mode fails onemind-data-check.service on purpose (U3, U4), and the reset
        # restarts the box from inside a unit (U5), as dataenc.py's R1 does with fail-fast off.
        vm.failfast = seed
        n = len(RESULTS)
        try:
            fn(vm)
        except (TimeoutError, RuntimeError, ValueError) as e:
            done = {r["test"] for r in RESULTS[n:]}
            first = True
            for tid in tids:
                if tid in want and tid not in done:   # the step that broke is FAIL; later ones in the chain BLOCKED
                    record(tid, False if first else "BLOCKED", f"aborted: {e} accel={accel}" if first else f"{tids[0]} chain stopped earlier")
                    first = False
        finally:
            if vm.proc and vm.proc.poll() is None:
                vm.stop()
            if os.path.lexists(os.path.join(w, "disk.img")):
                os.remove(os.path.join(w, "disk.img"))

    with open(a.log, "w") as logf:
        try:
            run_chain("chain1", ("U1", "U2"), True, lambda vm: chain1(vm, want))
            run_chain("chain2", ("U3", "U4"), False, lambda vm: chain2(vm, want))
            run_chain("chain3", ("U5",), False, chain3)
        finally:
            if a.results:
                json.dump({"board": "x86_64-efi", "criteria": "test/qemu/CRITERIA-UKIFLOWS.md", "results": RESULTS,
                           "accel": accel, "cpus": os.cpu_count(), "minutes": round((time.time() - t0) / 60, 1)},
                          open(a.results, "w"), indent=1)
    sys.exit(0 if RESULTS and all(r["verdict"] == "PASS" for r in RESULTS) else 1)


if __name__ == "__main__":
    main()
