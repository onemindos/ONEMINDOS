#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery, Secure Boot and signed UKI (SB1-SB9). Criteria: test/qemu/CRITERIA-SECUREBOOT.md
(pre-registered; never edited to make a result pass). Reuses run-tests.py's VM driver.

Input is one disk built with `assemble.py ... --boot efi` and `--sb-key K --sb-cert C`, and a bundles disk with one
bundle that carries the signed UKIs (make secureboot-image, test/qemu/secureboot-image.sh). This script makes its own
throwaway PK, KEK and db, enrols them in a copy of OVMF's variable store, and boots copies of the disk.
No real key is read or written. Runs in the tools container:

  python3 -I secureboot.py --disk disk.img --keys DIR --work DIR --log serial.log [--results r.json]
                           [--bundles bundles.img]   (default: bundles.img next to the disk; SB5-SB8 need it)
  (--keys: the directory with db.crt, the certificate that signed the image; PK and KEK are made here)
"""
import argparse, importlib.util, json, os, platform, re, shutil, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "os", "assemble"))
import uki  # noqa: E402

_spec = importlib.util.spec_from_file_location("battery", os.path.join(HERE, "run-tests.py"))
battery = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(battery)

# Secure Boot needs the firmware build with the SB code, and q35 with SMM (variables are guarded by SMM).
CODE = os.environ.get("ONEMIND_FW_CODE", "/usr/share/OVMF/OVMF_CODE_4M.secboot.fd")
VARS = os.environ.get("ONEMIND_FW_VARS", "/usr/share/OVMF/OVMF_VARS_4M.fd")
STARTED = r"EFI stub:|Loading, please wait|Welcome to|systemd\[1\]|Kernel panic|ONEMIND-FIRSTBOOT|HEALTH-GATE"
SB_ON = r"EFI stub: UEFI Secure Boot is enabled"
REFUSED = r"Access Denied|Security Violation|cannot load image|Image .* failed to load|Verification failed"
WATCH = 240
GATE_WAIT = 1500
INSTALL_WAIT = 2400
SB5_BUNDLE = "good.raucb"
SB6_BUNDLE = "bad-k3s.raucb"       # version 3: k3s exits at start, the health gate rejects slot B
SB7_BUNDLE = "bad-boot.raucb"      # version 5: PID 1 exits, the kernel panics in slot B's one trial boot
BAD_BOOT_MARK = "BAD-BOOT: broken init exiting"
BOOTED = r"rauc[.]slot=[AB]|Booted from: [^(]*[(]\w+[)]"     # the booted slot as the kernel and RAUC name it
# SB8 and SB9 (CRITERIA-SECUREBOOT.md section 6): the same signed-UKI image with Secure Boot off. SB8 boots the
# T-battery's OVMF build, which has no Secure Boot at all (no SMM); SB9 the Secure Boot build above with its stock
# variable store, which holds no PK, KEK or db (setup mode). Neither enrols a key.
SB_OFF_CODE = battery.BOARDS["x86_64-efi"]["code"]
SB_OFF_VARS = battery.BOARDS["x86_64-efi"]["vars"]
EFI_GLOBAL = "8be4df61-93ca-11d2-aa0d-00e098032b8c"     # EFI_GLOBAL_VARIABLE: SecureBoot, SetupMode
# Prints "EFIVAR <name>=<od bytes>|absent" per variable and the kernel's own Secure Boot line as "KERNEL-SB: ...".
# The printf format keeps the echoed command from matching the parser (the serial console echoes what it is sent).
SB_STATE_CMD = ("for v in SecureBoot SetupMode; do f=/sys/firmware/efi/efivars/$v-" + EFI_GLOBAL + "; "
                "if [ -e \"$f\" ]; then printf 'EFIVAR %s=%s\\n' \"$v\" \"$(od -An -tu1 \"$f\")\"; "
                "else printf 'EFIVAR %s=%s\\n' \"$v\" absent; fi; done; "
                "{ journalctl -k -b 0 -o cat --no-pager 2>/dev/null; dmesg 2>/dev/null; } | "
                "grep -m1 -oE 'Secure boot (disabled|enabled|could not be determined)' | sed 's/^/KERNEL-SB: /'")
RESULTS = []


def record(tid, ok, detail):
    verdict = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    RESULTS.append({"test": tid, "verdict": verdict, "detail": detail})
    print(f"===> {tid}: {verdict} {detail}", flush=True)


class SBVM(battery.VM):
    """The battery's VM driver with one disk and Secure Boot firmware (or, for SB8, the battery's firmware without
    Secure Boot: code=SB_OFF_CODE, smm=False)."""

    def __init__(self, work, logf, disk, varsfile, bundles=None, code=CODE, smm=True):
        super().__init__("x86_64-efi", work, logf, work)
        self.disk, self.vars, self.bundles, self.code, self.smm = disk, varsfile, bundles, code, smm

    def qemu_cmd(self):
        c = self.cfg
        # The Secure Boot build guards its variables with SMM; the plain build has no SMM code, so its variable
        # store must not be SMM-only or the firmware could not write boot entries (efibootmgr, RAUC's BootNext).
        machine = ["-machine", "q35,smm=on", "-global", "driver=cfi.pflash01,property=secure,value=on"] if self.smm \
            else ["-machine", "q35"]
        cmd = [c["qemu"], *machine,
               "-accel", self.accel, "-cpu", self.cpu, "-smp", "4", "-m", "3072", "-nodefaults", "-display", "none",
               "-vga", "none", "-nic", "user,model=virtio-net-pci,restrict=on", "-device", "i6300esb",
               "-action", "watchdog=reset",
               "-drive", f"if=pflash,format=raw,readonly=on,file={self.code}",
               "-drive", f"if=pflash,format=raw,file={self.vars}",
               "-drive", f"if=virtio,format=raw,cache=writeback,file={self.disk}"]
        if self.bundles:   # SB5-SB8: the bundles disk (ext4 "onemind-test"), read-only, as in the T-battery
            cmd += ["-drive", f"if=virtio,format=raw,readonly=on,file={self.bundles}"]
        # Like every battery VM, opt in to the first-boot secrets on serial (run-tests.py SECRETS_SERIAL, CRITERIA-FIRSTBOOT.md
        # section 34): U1 counts boot menu password lines on the console, which only means something if one could reach it.
        return cmd + battery.SECRETS_SERIAL + ["-serial", "stdio", "-monitor", "none"]

    def start(self):
        cmd = self.qemu_cmd()
        self.mark(f"QEMU START {' '.join(cmd)}")
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, bufsize=0)
        threading.Thread(target=self._reader, daemon=True).start()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()


def sh(*cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def esp_offset(disk, label):
    """Byte offset of the partition with this GPT name (sgdisk), so mtools can open it inside the disk file."""
    for n in range(1, 12):
        info = subprocess.run(["sgdisk", "-i", str(n), disk], capture_output=True, text=True).stdout
        if f"'{label}'" in info:
            return int(re.search(r"First sector: (\d+)", info).group(1)) * 512
    raise SystemExit(f"ERROR: no partition {label} in {disk}")


def mtools(disk, label):
    return f"{disk}@@{esp_offset(disk, label)}"


def fresh_disk(src, work, name):
    dst = os.path.join(work, name)
    sh("cp", "--sparse=always", src, dst)
    return dst


# efibootmgr output -> {"BootCurrent", "BootNext", "BootOrder": [...], "A"/"B": boot number, "A_line"/"B_line"}. One
# parser for every harness: the battery reads slot state on the signed-UKI route with it too (slotstate.py, Lane S).
parse_efi = battery.slotstate.parse_efi


def sb5_verdict(installed, gate1, gate2, after):
    """SB5 PASS rule (CRITERIA-SECUREBOOT.md section 4): A committed first, `rauc install` set BootNext to B's entry,
    then slot B booted its own UKI (BootCurrent = B, loader onemind-B.efi), the gate committed it as version 2 and
    B leads BootOrder. Secure Boot being on in that boot is checked by the caller (the EFI stub line)."""
    return (gate1[0].startswith("committed") and gate1[1] == "A"
            and installed["B"] is not None and installed["BootNext"] == installed["B"]
            and tuple(gate2) == ("mark-good", "B", "2")
            and after["B"] is not None and after["BootCurrent"] == after["B"]
            and "onemind-B.efi" in after["B_line"]
            and after["BootOrder"][:1] == [after["B"]])


def back_on_a(installed, gate1, gate3, after):
    """The shared tail of SB6 and SB7: slot A committed first, `rauc install` set BootNext to B's entry, and after the
    failed trial the box is on slot A again (BootCurrent = A's entry, A leads BootOrder, the gate committed or fell
    back to A at version 1)."""
    return (gate1[0].startswith("committed") and gate1[1] == "A"
            and installed["B"] is not None and installed["BootNext"] == installed["B"]
            and after["A"] is not None and after["BootCurrent"] == after["A"]
            and after["BootOrder"][:1] == [after["A"]]
            and gate3[1:] == ("A", "1"))


def sb6_verdict(installed, gate1, gate2, gate3, after):
    """SB6 PASS rule (CRITERIA-SECUREBOOT.md section 5): the gate rejected slot B (`mark-bad`, version 3) and the next
    boot, back on A, committed version 1. Secure Boot being on in all three boots is checked by the caller."""
    return (back_on_a(installed, gate1, gate3, after) and tuple(gate2) == ("mark-bad", "B", "3")
            and gate3[0] == "committed-boot")


def sb7_verdict(installed, gate1, gate3, after, panics):
    """SB7 PASS rule (CRITERIA-SECUREBOOT.md section 5): slot B's trial boot panicked exactly once (BootNext is used up
    by the firmware, so there is no second try) and A came back, with the gate's `fell-back` decision for version 1."""
    return back_on_a(installed, gate1, gate3, after) and gate3[0] == "fell-back" and panics == 1


def parse_sb_state(text):
    """SB_STATE_CMD output -> {"SecureBoot", "SetupMode": data byte (int), "absent", "short" or None (not printed),
    "kernel": the kernel's "Secure boot ..." line or None}. An efivarfs file starts with 4 attribute bytes; the 5th
    is the value."""
    text = battery.strip_escapes(text)
    st = {"SecureBoot": None, "SetupMode": None, "kernel": None}
    for m in re.finditer(r"^EFIVAR (SecureBoot|SetupMode)=(absent|[0-9 ]*?)\s*$", text, re.M):
        v = m.group(2).strip()
        b = v.split()
        st[m.group(1)] = "absent" if v == "absent" else (int(b[4]) if len(b) >= 5 else "short")
    m = re.search(r"^KERNEL-SB: (Secure boot [a-z ]+?)\s*$", text, re.M)
    st["kernel"] = m.group(1) if m else None
    return st


def sb_reads_off(st):
    """Secure Boot reads off in the guest (section 6): the SecureBoot variable is absent or 0, and the kernel did not
    log "Secure boot enabled". A variable that was not printed at all is not off: the harness must have read it."""
    return st["SecureBoot"] in ("absent", 0) and st["kernel"] != "Secure boot enabled"


def committed_a(gate):
    return tuple(gate) == ("committed-boot", "A", "1")


def sb8_verdict(installed, gate1, gate2, after, st1, st2, sb_on_seen):
    """SB8 PASS rule (CRITERIA-SECUREBOOT.md section 6): SB5's A-to-B update rule, with A committed as version 1 and
    Secure Boot reading off in both boots and never announced by the EFI stub."""
    return (committed_a(gate1) and sb5_verdict(installed, gate1, gate2, after)
            and sb_reads_off(st1) and sb_reads_off(st2) and not sb_on_seen)


def sb9_verdict(gate1, st, sb_on_seen):
    """SB9 PASS rule (section 6): setup mode (SetupMode = 1), Secure Boot off, and slot A committed."""
    return committed_a(gate1) and st["SetupMode"] == 1 and sb_reads_off(st) and not sb_on_seen


def boot_order_lost(st):
    """The read came back torn (F-33): entries or BootCurrent parsed but BootOrder did not. An escape fragment from
    the serial console can land in front of the `BootOrder:` line so its `^BootOrder:` anchor misses; the firmware
    state is fine, the captured text is not."""
    return not st["BootOrder"] and any(st[k] is not None for k in ("BootCurrent", "A", "B"))


EFI_READ_TRIES, EFI_READ_PAUSE = 3, 2


def efi_state(vm, tries=EFI_READ_TRIES, pause=EFI_READ_PAUSE, sleep=time.sleep):
    """`efibootmgr -v` in the guest, parsed. A torn read (boot_order_lost) is read again, up to `tries` reads `pause`
    seconds apart, before any verdict sees it. The criteria do not change: the last read is returned as it is, so a
    BootOrder that really is empty still fails "A (or B) leads BootOrder"."""
    st = None
    for i in range(max(1, tries)):
        if i:
            sleep(pause)
        _, out = vm.run("efibootmgr -v")
        st = parse_efi(out)
        if not boot_order_lost(st):
            break
    return st


def short(st):
    return {k: st[k] for k in ("BootCurrent", "BootNext", "BootOrder", "A", "B")}


def watch_refusal(vm, seconds=WATCH):
    """(refused text seen, started match) after watching the console for `seconds`."""
    time.sleep(seconds)
    with vm.lock:
        text = vm.buf
    return bool(re.search(REFUSED, text)), re.search(STARTED, text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--disk", required=True); ap.add_argument("--keys", required=True)
    ap.add_argument("--work", required=True); ap.add_argument("--log", required=True)
    ap.add_argument("--results"); ap.add_argument("--only", default="")
    ap.add_argument("--bundles", help="bundles disk for SB5 (default: bundles.img next to --disk)")
    ap.add_argument("--kernel-only", action="store_true",
                    help="harness self-test on an image with no usable root: SB1 only waits for the kernel to start "
                         "and is reported as SELFTEST, never PASS")
    a = ap.parse_args()
    a.bundles = a.bundles or os.path.join(os.path.dirname(os.path.abspath(a.disk)), "bundles.img")
    os.makedirs(a.work, exist_ok=True)
    accel, _ = battery.accel_for(battery.BOARDS["x86_64-efi"])
    print(f"accel={accel} cpus={os.cpu_count()}", flush=True)

    # Throwaway PK + KEK are made here; the db is the image's signing certificate (copied in, key not needed).
    kd = os.path.join(a.work, "keys"); os.makedirs(kd, exist_ok=True)
    pk = uki.make_test_keys(os.path.join(kd, "own"))
    for n in ("PK", "KEK"):
        shutil.copy(pk[n][1], os.path.join(kd, f"{n}.crt"))
    shutil.copy(os.path.join(a.keys, "db.crt"), os.path.join(kd, "db.crt"))
    enrolled = os.path.join(a.work, "VARS-enrolled.fd")
    uki.enroll(VARS, enrolled, kd)
    wrong = uki.make_test_keys(os.path.join(a.work, "wrong"))["db"]   # a key that is NOT in db
    want = set(a.only.split(",")) - {""}

    def boot(tid, disk, bundles=None, vars_src=None, code=CODE, smm=True):
        vs = os.path.join(a.work, f"VARS-{tid}.fd"); shutil.copy(vars_src or enrolled, vs)
        vm = SBVM(a.work, logf, disk, vs, bundles, code=code, smm=smm); vm.mark(f"{tid}: boot"); vm.start()
        return vm

    def sb_state(vm):
        return parse_sb_state(vm.run(SB_STATE_CMD)[1])

    with open(a.log, "w") as logf:
        try:
            if not want or "SB1" in want:
                vm = boot("SB1", fresh_disk(a.disk, a.work, "sb1.img"))
                try:
                    if a.kernel_only:
                        m = vm.expect(STARTED, 600)
                        vm.expect(SB_ON, 60)
                        record("SB1", "SELFTEST", f"kernel started, Secure Boot on ({m.group(0)}) accel={accel}")
                        raise StopIteration
                    vm.expect(SB_ON, 600)
                    slot_ok = vm.wait_gate(GATE_WAIT)
                    record("SB1", slot_ok[0].startswith("committed") and slot_ok[1] == "A",
                           f"secure_boot_on=True gate={vm.last_gate!r} accel={accel}")
                except StopIteration:
                    pass
                except (TimeoutError, RuntimeError) as e:
                    record("SB1", False, f"{e} accel={accel}")
                vm.stop()

            def refusal(tid, mutate):
                d = fresh_disk(a.disk, a.work, f"{tid.lower()}.img")
                mutate(d)
                vm = boot(tid, d)
                refused, started = watch_refusal(vm)
                vm.stop()
                record(tid, refused and not started,
                       f"refusal_text={refused} started={started.group(0) if started else None} accel={accel}")

            ESP, BOOTFILE = "onemind-esp", "::/EFI/BOOT/BOOTX64.EFI"

            def fetch(d, name):
                tmp = os.path.join(a.work, name)
                sh("mcopy", "-o", "-n", "-i", mtools(d, ESP), BOOTFILE, tmp)
                return tmp

            def put(d, tmp):
                sh("mcopy", "-o", "-i", mtools(d, ESP), tmp, BOOTFILE)

            def flip(d):   # one byte in the middle of the signed UKI
                tmp = fetch(d, "boot-flip.efi")
                with open(tmp, "r+b") as f:
                    f.seek(os.path.getsize(tmp) // 2); b = f.read(1); f.seek(-1, 1); f.write(bytes([b[0] ^ 0xFF]))
                put(d, tmp)

            def resign(d):   # signature from a key that is not in db
                tmp = fetch(d, "boot-wrong.efi")
                sh("sbattach", "--remove", tmp)
                uki.sign_efi(tmp, tmp + ".s", wrong[0], wrong[1])
                put(d, tmp + ".s")

            def unsigned(d):
                tmp = fetch(d, "boot-unsigned.efi")
                sh("sbattach", "--remove", tmp)
                put(d, tmp)

            for tid, fn in (("SB2", flip), ("SB3", resign), ("SB4", unsigned)):
                if not want or tid in want:
                    refusal(tid, fn)

            # SB5 (#148 slice 1): slot B boots its own signed UKI, chosen by RAUC's efi backend (BootNext).
            if (not want or "SB5" in want) and not a.kernel_only:
                if not os.path.exists(a.bundles):
                    record("SB5", "BLOCKED", f"no bundles disk at {a.bundles} (make secureboot-image builds it)")
                else:
                    vm = boot("SB5", fresh_disk(a.disk, a.work, "sb5.img"), a.bundles)
                    try:
                        vm.expect(SB_ON, 600)
                        gate1 = vm.wait_gate(GATE_WAIT)
                        first = vm.last_gate
                        if not (gate1[0].startswith("committed") and gate1[1] == "A"):
                            raise RuntimeError(f"slot A did not commit first: {first!r}")
                        vm.shell_ready()
                        before = efi_state(vm)
                        rc, out = battery.install(vm, SB5_BUNDLE, INSTALL_WAIT)
                        if rc:
                            raise RuntimeError(f"rauc install {SB5_BUNDLE} rc={rc}: {out.strip()[-300:]!r}")
                        installed = efi_state(vm)
                        vm.send("systemctl reboot")
                        vm.expect(SB_ON, 600)
                        gate2 = vm.wait_gate(GATE_WAIT)
                        second = vm.last_gate
                        vm.shell_ready()
                        after = efi_state(vm)
                        _, cmd = vm.run("grep -o 'rauc\\.slot=[AB]' /proc/cmdline; rauc status 2>&1 | grep -m1 'Booted from'")
                        record("SB5", sb5_verdict(installed, gate1, gate2, after),
                               f"gate1={first!r} before={short(before)} after_install={short(installed)} "
                               f"secure_boot_on_after_reboot=True gate2={second!r} after={short(after)} "
                               f"b_entry={after['B_line']!r} booted={re.findall(BOOTED, cmd)} "
                               f"accel={accel}")
                    except (TimeoutError, RuntimeError) as e:
                        record("SB5", False, f"{e} accel={accel}")
                    vm.stop()
            # SB6 and SB7 (#148, rollback under Secure Boot): a bad update must come back to slot A.
            def failed_update(tid, bundle):
                vm = boot(tid, fresh_disk(a.disk, a.work, f"{tid.lower()}.img"), a.bundles)
                try:
                    vm.expect(SB_ON, 600)
                    gate1 = vm.wait_gate(GATE_WAIT)
                    if not (gate1[0].startswith("committed") and gate1[1] == "A"):
                        raise RuntimeError(f"slot A did not commit first: {vm.last_gate!r}")
                    first = vm.last_gate
                    vm.shell_ready()
                    rc, out = battery.install(vm, bundle, INSTALL_WAIT)
                    if rc:
                        raise RuntimeError(f"rauc install {bundle} rc={rc}: {out.strip()[-300:]!r}")
                    installed = efi_state(vm)
                    seg = vm.here()
                    vm.send("systemctl reboot")
                    return vm, gate1, first, installed, seg
                except BaseException:
                    vm.stop()
                    raise

            if (not want or "SB6" in want) and not a.kernel_only and os.path.exists(a.bundles):
                try:
                    vm, gate1, first, installed, seg = failed_update("SB6", SB6_BUNDLE)
                    try:
                        vm.expect(SB_ON, 600)                    # slot B's own signed UKI starts (BootNext)
                        gate2 = vm.wait_gate(GATE_WAIT * 2); second = vm.last_gate   # the gate rejects it, reboots
                        vm.expect(SB_ON, 900)                    # and the firmware returns to slot A, still signed
                        gate3 = vm.wait_gate(GATE_WAIT); third = vm.last_gate
                        vm.shell_ready()
                        after = efi_state(vm)
                        record("SB6", sb6_verdict(installed, gate1, gate2, gate3, after),
                               f"gate1={first!r} after_install={short(installed)} secure_boot_on_all_boots=True "
                               f"gate2={second!r} gate3={third!r} after={short(after)} accel={accel}")
                    finally:
                        vm.stop()
                except (TimeoutError, RuntimeError) as e:
                    record("SB6", False, f"{e} accel={accel}")
            elif (not want or "SB6" in want) and not a.kernel_only:
                record("SB6", "BLOCKED", f"no bundles disk at {a.bundles}")

            if (not want or "SB7" in want) and not a.kernel_only and os.path.exists(a.bundles):
                try:
                    vm, gate1, first, installed, seg = failed_update("SB7", SB7_BUNDLE)
                    try:
                        vm.expect(SB_ON, 600)                    # slot B starts and panics ...
                        vm.expect(SB_ON, 900)                    # ... the firmware has used BootNext: A, still signed
                        gate3 = vm.wait_gate(GATE_WAIT); third = vm.last_gate
                        panics = vm.since(seg).count(BAD_BOOT_MARK)
                        vm.shell_ready()
                        after = efi_state(vm)
                        record("SB7", sb7_verdict(installed, gate1, gate3, after, panics),
                               f"gate1={first!r} after_install={short(installed)} panics={panics} "
                               f"gate3={third!r} after={short(after)} accel={accel}")
                    finally:
                        vm.stop()
                except (TimeoutError, RuntimeError) as e:
                    record("SB7", False, f"{e} accel={accel}")
            elif (not want or "SB7" in want) and not a.kernel_only:
                record("SB7", "BLOCKED", f"no bundles disk at {a.bundles}")

            # SB8 (section 6, Lane S): the signed-UKI route boots and takes an A-to-B update on firmware without
            # Secure Boot, so a box can run this route with Secure Boot off and turn it on later.
            if (not want or "SB8" in want) and not a.kernel_only and os.path.exists(a.bundles):
                vm = boot("SB8", fresh_disk(a.disk, a.work, "sb8.img"), a.bundles, vars_src=SB_OFF_VARS,
                          code=SB_OFF_CODE, smm=False)
                start = vm.here()
                try:
                    gate1 = vm.wait_gate(GATE_WAIT); first = vm.last_gate
                    if not committed_a(gate1):
                        raise RuntimeError(f"slot A did not commit first: {first!r}")
                    vm.shell_ready()
                    st1 = sb_state(vm)
                    rc, out = battery.install(vm, SB5_BUNDLE, INSTALL_WAIT)
                    if rc:
                        raise RuntimeError(f"rauc install {SB5_BUNDLE} rc={rc}: {out.strip()[-300:]!r}")
                    installed = efi_state(vm)
                    vm.send("systemctl reboot")
                    gate2 = vm.wait_gate(GATE_WAIT); second = vm.last_gate
                    vm.shell_ready()
                    after = efi_state(vm)
                    st2 = sb_state(vm)
                    sb_on = bool(re.search(SB_ON, vm.since(start)))
                    record("SB8", sb8_verdict(installed, gate1, gate2, after, st1, st2, sb_on),
                           f"gate1={first!r} sb_state_a={st1} after_install={short(installed)} gate2={second!r} "
                           f"after={short(after)} b_entry={after['B_line']!r} sb_state_b={st2} "
                           f"secure_boot_line_seen={sb_on} accel={accel}")
                except (TimeoutError, RuntimeError) as e:
                    record("SB8", False, f"{e} accel={accel}")
                vm.stop()
            elif (not want or "SB8" in want) and not a.kernel_only:
                record("SB8", "BLOCKED", f"no bundles disk at {a.bundles}")

            # SB9 (section 6): setup mode, the firmware state right before keys are enrolled.
            if (not want or "SB9" in want) and not a.kernel_only:
                vm = boot("SB9", fresh_disk(a.disk, a.work, "sb9.img"), vars_src=VARS)
                start = vm.here()
                try:
                    gate1 = vm.wait_gate(GATE_WAIT); first = vm.last_gate
                    vm.shell_ready()
                    st = sb_state(vm)
                    sb_on = bool(re.search(SB_ON, vm.since(start)))
                    record("SB9", sb9_verdict(gate1, st, sb_on),
                           f"gate1={first!r} sb_state={st} secure_boot_line_seen={sb_on} accel={accel}")
                except (TimeoutError, RuntimeError) as e:
                    record("SB9", False, f"{e} accel={accel}")
                vm.stop()
        finally:
            if a.results:
                json.dump({"board": "x86_64-efi", "results": RESULTS, "accel": accel, "cpus": os.cpu_count()},
                          open(a.results, "w"), indent=1)
    sys.exit(0 if RESULTS and all(r["verdict"] in ("PASS", "SELFTEST") for r in RESULTS) else 1)


if __name__ == "__main__":
    main()
