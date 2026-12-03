#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery, the rescue system in the recovery partition (RS1-RS5). Criteria: test/qemu/CRITERIA-RESCUE.md
(pre-registered; never edited to make a result pass). Reuses secureboot.py (OVMF Secure Boot, throwaway keys) and
dataenc.py (software TPM). One disk copy, one firmware variable store and one TPM for the whole sequence.

  python3 -I rescue.py --disk disk.img --keys DIR --work DIR --log serial.log [--results r.json] [--bundles bundles.img]
"""
import argparse, hashlib, importlib.util, json, os, platform, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sb = _load("secureboot", "secureboot.py")
de = _load("dataenc", "dataenc.py")
battery, uki = sb.battery, sb.uki

READY = r"ONEMIND-RESCUE: ready"
SEALED = r"ONEMIND-RESCUE: tpm sealed pcr7 sha256 before=([0-9a-f]{64}) after=([0-9a-f]{64})"
SEAL_FAILED = "ONEMIND-RESCUE: tpm seal FAILED"
SLOT_SIGNS = r"HEALTH-GATE|RESULT (committed-boot|mark-good|mark-bad|fell-back|unhealthy)"
MENU, ANSWER, READY_WAIT, GATE_WAIT, INSTALL_WAIT, OFF_WAIT = r"RESCUE-MENU>", 120, 600, 1500, 2400, 120
PCR7_CMD = "echo PCR7=$(tr -d ' \\n' < /sys/class/tpm/tpm0/pcr-sha256/7 | tr A-F a-f)"
RESULTS = []


def record(tid, ok, detail):
    verdict = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    RESULTS.append({"test": tid, "verdict": verdict, "detail": detail})
    print(f"===> {tid}: {verdict} {detail}", flush=True)


def parse_entries(text):
    """efibootmgr -v -> {"BootCurrent", "BootNext", "BootOrder": [...], "entries": [(num, label, rest)]}."""
    text = battery.strip_escapes(text)
    st = {k: (m.group(1).upper() if (m := re.search(rf"^{k}: ([0-9A-Fa-f]{{4}})\s*$", text, re.M)) else None)
          for k in ("BootCurrent", "BootNext")}
    m = re.search(r"^BootOrder: (\S+)", text, re.M)
    st["BootOrder"] = [x.upper() for x in m.group(1).split(",")] if m else []
    st["entries"] = []
    for m in re.finditer(r"^Boot([0-9A-Fa-f]{4})[* ] (.+)$", text, re.M):
        label = re.split(r"\t|\s{2,}|\s+(?=HD\()", m.group(2))[0].strip()
        st["entries"].append((m.group(1).upper(), label, m.group(2)))
    return st


def num(st, label):
    found = [n for n, l, _ in st["entries"] if l == label]
    return found[0] if len(found) == 1 else None


def rs1_verdict(st):
    rescue = [(n, rest) for n, l, rest in st["entries"] if l == "Rescue"]
    a, b, order = num(st, "A"), num(st, "B"), st["BootOrder"]
    if len(rescue) != 1 or "\\EFI\\Linux\\onemind-rescue.efi".lower() not in rescue[0][1].lower() or a not in order:
        return False
    i = order.index(a)
    return i + 1 < len(order) and order[i + 1] == rescue[0][0] and (b is None or b not in order)


def rs2_verdict(text):
    """Firmware refusal, then the Secure Boot stub line, then ready; and no sign of a slot booting."""
    r = re.search(sb.REFUSED, text)
    s = r and re.search(sb.SB_ON, text[r.end():])
    ready = s and re.search(READY, text[r.end() + s.end():])
    return bool(ready) and not re.search(SLOT_SIGNS, text)


def rs3_verdict(text, pcr_boot1):
    ready = re.search(READY, text)
    m = re.search(SEALED, text[:ready.start()] if ready else "")
    return bool(m) and SEAL_FAILED not in text and m.group(2) != m.group(1) and m.group(2) != (pcr_boot1 or "").lower()


def rs4_verdict(status, check, off, before, after):
    want = (r"^RESCUE-SLOT A root=ok version=1\b", r"^RESCUE-SLOT B root=empty\b",
            r"^RESCUE-DATA type=crypto_LUKS state=locked\b", r"^RESCUE-FW secure_boot=1\b")
    ok = all(re.search(w, status, re.M) for w in want)
    ok = ok and re.search(r"^RESCUE-CHECK onemind-system-a ok\b", check, re.M) and "RESCUE-CHECK done" in check
    return bool(ok and off and before and before == after)


def rs5_fw_next(text, b):
    m = list(re.finditer(r"RESCUE-REINSTALL ok slot=B version=2\b", text))
    fw = m and re.search(r"^RESCUE-FW .*\bnext=([0-9A-Fa-f]{4})\b", text[m[-1].end():], re.M)
    return bool(fw) and fw.group(1).upper() == (b or "").upper()


def rs5_after(st, rescue_num):
    b = num(st, "B")
    return bool(b) and st["BootCurrent"] == b and st["BootOrder"][:1] == [b] and rescue_num in st["BootOrder"]


def part_range(disk, label):
    """(first byte, end byte) of the partition with this GPT name."""
    for n in range(1, 12):
        info = subprocess.run(["sgdisk", "-i", str(n), disk], capture_output=True, text=True).stdout
        if f"'{label}'" in info:
            first = int(re.search(r"First sector: (\d+)", info).group(1))
            return first * 512, (int(re.search(r"Last sector: (\d+)", info).group(1)) + 1) * 512
    raise SystemExit(f"ERROR: no partition {label} in {disk}")


def range_sha(disk, label):
    start, end = part_range(disk, label)
    h = hashlib.sha256()
    with open(disk, "rb") as f:
        f.seek(start)
        left = end - start
        while left:
            buf = f.read(min(left, 8 << 20))
            if not buf:
                break
            h.update(buf); left -= len(buf)
    return h.hexdigest()


class RVM(sb.SBVM):
    """secureboot.py's VM with a software TPM."""

    def __init__(self, *args, tpm=None, **kw):
        super().__init__(*args, **kw)
        self.tpm = tpm

    def qemu_cmd(self):
        cmd = super().qemu_cmd()
        i = cmd.index("-serial")
        return cmd[:i] + self.tpm.args() + cmd[i:]

    def start(self):
        self.tpm.start()
        super().start()

    def answer(self, value, prompt=MENU):
        self.expect(prompt, ANSWER)
        time.sleep(0.3)
        self.send(value)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--disk", required=True); ap.add_argument("--keys", required=True)
    ap.add_argument("--work", required=True); ap.add_argument("--log", required=True)
    ap.add_argument("--results"); ap.add_argument("--bundles")
    a = ap.parse_args()
    a.bundles = a.bundles or os.path.join(os.path.dirname(os.path.abspath(a.disk)), "bundles.img")
    os.makedirs(a.work, exist_ok=True)
    accel, _ = battery.accel_for(battery.BOARDS["x86_64-efi"])
    env = f"accel={accel} cpus={os.cpu_count()}"
    print(env, flush=True)
    ids = ("RS1", "RS2", "RS3", "RS4", "RS5")
    missing = [w for w, ok in (("swtpm", shutil.which("swtpm")), (f"bundles disk {a.bundles}", os.path.exists(a.bundles)))
               if not ok]
    if missing:
        for t in ids:
            record(t, "BLOCKED", f"needs {' and '.join(missing)} {env}")
        return finish(a, env)

    kd = os.path.join(a.work, "keys"); os.makedirs(kd, exist_ok=True)
    own = uki.make_test_keys(os.path.join(kd, "own"))      # throwaway PK and KEK; db = the image's test cert
    for n in ("PK", "KEK"):
        shutil.copy(own[n][1], os.path.join(kd, f"{n}.crt"))
    shutil.copy(os.path.join(a.keys, "db.crt"), os.path.join(kd, "db.crt"))
    varsf = os.path.join(a.work, "VARS-rescue.fd")
    uki.enroll(sb.VARS, varsf, kd)
    disk = sb.fresh_disk(a.disk, a.work, "rescue.img")
    tpm = de.Tpm(a.work, "tpm")
    broke = None

    def chain(tid):
        record(tid, False, f"chain broke at {broke} {env}")

    with open(a.log, "w") as logf:
        vm = RVM(a.work, logf, disk, varsf, a.bundles, tpm=tpm)
        try:
            # Boot 1 (normal): entries, PCR 7, the recovery key, the bundle copied to /data.
            vm.mark("boot 1: normal"); vm.start()
            try:
                g = vm.wait_gate(GATE_WAIT)
                vm.shell_ready()
                st1 = parse_entries(vm.run("efibootmgr -v")[1])
                pcr1 = de.guest_vals(vm, PCR7_CMD).get("PCR7", "")
                key = de.read_key(vm)
                rc, _ = vm.run("mkdir -p /data/onemind/rescue && cp /run/onemind-test/bundles/good.raucb "
                               "/data/onemind/rescue/good.raucb && sync", 600)
                ok1 = g[0].startswith("committed") and g[1] == "A"
                record("RS1", ok1 and rs1_verdict(st1), f"gate={vm.last_gate!r} efi={st1} {env}")
                if not (ok1 and key and pcr1 and rc == 0):
                    broke = f"boot 1 (gate ok={ok1} key={'yes' if key else 'no'} pcr7={bool(pcr1)} copy rc={rc})"
            except (TimeoutError, RuntimeError) as e:
                record("RS1", False, f"{e} {env}"); broke = "boot 1"
            vm.poweroff()

            if broke:
                for t in ids[1:]:
                    chain(t)
                return finish(a, env)
            # Between boots 1 and 2: slot A's UKI broken by one byte; /data's bytes noted.
            tmp = os.path.join(a.work, "A.efi"); loc = sb.mtools(disk, "onemind-boot-a")
            sb.sh("mcopy", "-o", "-n", "-i", loc, "::/EFI/Linux/onemind-A.efi", tmp)
            with open(tmp, "r+b") as f:
                f.seek(os.path.getsize(tmp) // 2); b = f.read(1); f.seek(-1, 1); f.write(bytes([b[0] ^ 0xFF]))
            sb.sh("mcopy", "-o", "-i", loc, tmp, "::/EFI/Linux/onemind-A.efi")
            sha_before = range_sha(disk, "onemind-data")

            # Boot 2: falls through to rescue; status, check, power off.
            vm.restart("boot 2: slot A refused, rescue expected"); t0 = time.time()
            try:
                vm.expect(READY, READY_WAIT)
                text2 = vm.since(0)
                record("RS2", rs2_verdict(text2), f"seconds={int(time.time() - t0)} {env}")
                record("RS3", rs3_verdict(text2, pcr1), f"pcr7_boot1={pcr1} {env}")
                vm.answer("s"); i = vm.here(); vm.expect(r"RESCUE-FW [^\n]*\n", ANSWER); status = vm.since(i)
                vm.answer("c"); i = vm.here(); vm.expect(r"RESCUE-CHECK done", 600); check = vm.since(i)
                vm.answer("p")
                try:
                    vm.proc.wait(OFF_WAIT); off = True
                except subprocess.TimeoutExpired:
                    off = False; vm.stop()
                sha_after = range_sha(disk, "onemind-data")
                record("RS4", rs4_verdict(battery.strip_escapes(status), battery.strip_escapes(check), off,
                                          sha_before, sha_after),
                       f"off={off} data_unchanged={sha_before == sha_after} {env}")
            except (TimeoutError, RuntimeError) as e:
                for t in ("RS2", "RS3", "RS4"):
                    if t not in [r["test"] for r in RESULTS]:
                        record(t, False, f"{e} {env}")
                broke = "boot 2"
                vm.stop()

            if broke:
                chain("RS5")
                return finish(a, env)
            # Boot 3: rescue again; reinstall slot B from /data; restart into B (boot 4).
            vm.restart("boot 3: rescue, reinstall B from /data")
            try:
                vm.expect(READY, READY_WAIT); mark3 = vm.here()
                vm.answer("r"); vm.answer("d", r"RESCUE-SOURCE>")
                vm.answer(key, r"RESCUE-KEY>")
                vm.expect(r"RESCUE-BUNDLE \d+ good\.raucb version=2 signature=ok", ANSWER)
                n = re.findall(r"RESCUE-BUNDLE (\d+) good\.raucb", vm.since(mark3))[-1]
                vm.answer(n, r"RESCUE-PICK>"); vm.answer("B", r"RESCUE-SLOT>")
                vm.answer("reinstall B", r"RESCUE-CONFIRM>")
                vm.expect(r"RESCUE-REINSTALL (ok|FAILED)[^\n]*\n", INSTALL_WAIT)
                vm.expect(r"RESCUE-FW [^\n]*\n", ANSWER)
                fw_ok = rs5_fw_next(battery.strip_escapes(vm.since(mark3)), num(st1, "B"))
                vm.answer("b"); mark4 = vm.here()
                vm.expect(sb.SB_ON, READY_WAIT)
                g4 = vm.wait_gate(GATE_WAIT)
                vm.shell_ready()
                st4 = parse_entries(vm.run("efibootmgr -v")[1])
                later = vm.since(mark3)
                no_key = key not in later
                ok = (fw_ok and g4[0] == "mark-good" and g4[1] == "B" and g4[2] == "2"
                      and rs5_after(st4, num(st1, "Rescue")) and no_key)
                record("RS5", ok, f"fw_next_ok={fw_ok} gate={vm.last_gate!r} efi={st4} key_hidden={no_key} "
                                  f"boot4_bytes={len(vm.since(mark4))} {env}")
            except (TimeoutError, RuntimeError, IndexError) as e:
                record("RS5", False, f"{e} {env}")
            vm.stop()
        finally:
            vm.stop(); tpm.stop()
    return finish(a, env)


def finish(a, env):
    if a.results:
        json.dump({"env": {"note": env, "host": platform.node()}, "results": RESULTS}, open(a.results, "w"), indent=2)
    return 0 if RESULTS and all(r["verdict"] == "PASS" for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
