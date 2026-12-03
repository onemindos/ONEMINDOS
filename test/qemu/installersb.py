#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery, USB installer and Secure Boot (I6, I8). Criteria: test/qemu/CRITERIA-INSTALLER.md section 4
(pre-registered; never edited to make a result pass). I7 runs inside installer.py's I1-I5 run.

I6: the Secure Boot OVMF build with its stock variable store (no PK, KEK or db: setup mode), plus stand-in vendor
keys in dbDefault and KEKDefault. The installer enrols the stick's keys, the installed disk boots with Secure Boot
on, and the variable store is read from outside after QEMU stops. I8: the stick boots with Secure Boot on and
the stick's own keys enrolled. Every key here is a throwaway made by `make installer` or by this run. Runs in the
tools container:

  python3 -I installersb.py --stick-dir DIR --image-dir DIR --work DIR --log serial.log [--results r.json] [--only I6,I8]
  (--stick-dir: `make installer` output, with secureboot/ holding the stick's public certificates)
"""
import argparse, importlib.util, json, os, re, subprocess, sys, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "os", "assemble"))
sys.path.insert(0, os.path.join(ROOT, "os", "boards", "installer-x86_64", "rootfs", "usr", "lib", "onemind-installer"))
import sb_enrol  # noqa: E402  (signature-list parser, the same code the installer runs)
import uki  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


inst = _load("installer", os.path.join(HERE, "installer.py"))
sbt = _load("secureboot", os.path.join(HERE, "secureboot.py"))
battery = inst.battery

SB_ON, REFUSED, CODE, VARS = sbt.SB_ON, sbt.REFUSED, sbt.CODE, sbt.VARS
ENROLLED = r"ONEMIND-INSTALLER: secure boot: enrolled db, KEK, PK[^\n]*"
SB_WAIT = 600          # criteria section 4: each Secure Boot line within 600 s of the start or reboot that prints it
GATE_WAIT = 1800
NV_BS_RT = 7
VENDOR_OWNER = "77fa9abd-0359-4d32-bd60-28f4e78f784b"   # the owner GUID a real Microsoft dbDefault entry carries
RESULTS = []


def record(tid, ok, detail):
    verdict = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    RESULTS.append({"test": tid, "verdict": verdict, "detail": detail})
    print(f"===> {tid}: {verdict} {detail}", flush=True)


def der(path):
    with open(path, encoding="ascii") as f:
        return sb_enrol.pem_to_der(f.read())


def stick_certs(stick_dir):
    """The stick's public certificates (build.sh copies them to <out>/secureboot/): {name: DER}."""
    d = os.path.join(stick_dir, "secureboot")
    return {n[:-4]: der(os.path.join(d, n)) for n in sorted(os.listdir(d)) if n.endswith(".crt")}


def defaults_json(path, vendor_db, vendor_kek):
    """A virt-fw-vars --set-json file that puts the stand-in vendor keys in dbDefault and KEKDefault."""
    var = lambda name, d: {"name": name, "guid": sb_enrol.GLOBAL, "attr": NV_BS_RT,
                           "data": sb_enrol.esl([d], uuid.UUID(VENDOR_OWNER)).hex()}
    with open(path, "w") as f:
        json.dump({"version": 2, "variables": [var("dbDefault", vendor_db), var("KEKDefault", vendor_kek)]}, f)


def read_store(vars_file, work):
    """{name: [certificate DER, ...]} for PK, KEK and db in a stopped VM's variable store."""
    out = os.path.join(work, "vars-after.json")
    subprocess.run(["virt-fw-vars", "--input", vars_file, "--output-json", out], check=True, capture_output=True)
    with open(out) as f:
        variables = json.load(f).get("variables", [])
    got = {"PK": [], "KEK": [], "db": []}
    for v in variables:
        if v.get("name") in got:
            got[v["name"]] = [d for t, _, d in sb_enrol.parse_esl(bytes.fromhex(v.get("data", "")))
                              if t == sb_enrol.CERT_X509]
    return got


def i6_verdict(store, certs, vendor):
    """PK = exactly the stick's PK; KEK has the stick's KEK + vendor KEK; db has every stick db + the vendor db."""
    dbs = [d for n, d in certs.items() if n.startswith("db")]
    pk_ok = store["PK"] == [certs["PK"]]
    kek_ok = all(c in store["KEK"] for c in (certs["KEK"], vendor["KEK"]))
    db_ok = bool(dbs) and all(c in store["db"] for c in dbs + [vendor["db"]])
    return pk_ok and kek_ok and db_ok, (f"PK_exact={pk_ok} KEK_has_stick_and_vendor={kek_ok} "
                                        f"db_has_stick_image_vendor={db_ok} counts=" +
                                        str({k: len(v) for k, v in store.items()}))


def new_target(work, name):
    t = os.path.join(work, name)
    if os.path.exists(t):
        os.remove(t)
    with open(t, "wb") as f:
        f.truncate(inst.TARGET_GIB << 30)
    return t


def sb_vm(work, logf, stick, target, vars_file):
    vm = inst.InstVM(work, logf, stick, target)
    vm.code, vm.smm, vm.vars, vm.failfast = CODE, True, vars_file, True
    return vm


def run_i6(a, logf, stick, want_sha, certs):
    vd = uki.make_test_keys(os.path.join(a.work, "vendor"))      # stand-ins for Microsoft's db and KEK
    vendor = {"db": der(vd["db"][1]), "KEK": der(vd["KEK"][1])}
    js = os.path.join(a.work, "defaults.json")
    defaults_json(js, vendor["db"], vendor["KEK"])
    vars_file = os.path.join(a.work, "VARS-I6.fd")
    subprocess.run(["virt-fw-vars", "--input", VARS, "--output", vars_file, "--set-json", js], check=True)
    vm = sb_vm(a.work, logf, stick, new_target(a.work, "target-i6.img"), vars_file)
    steps = []
    try:
        vm.mark("I6 setup mode: the installer enrols the keys"); vm.start()
        vm.expect(inst.READY, 600); vm.expect(inst.PROMPT, 60)
        states = re.findall(inst.SB_STATE, vm.since(0))
        steps.append(f"states={states}")
        vm.send("1")
        inst.answer(vm, r"Role: [^\n]*: ", "hub")
        inst.answer(vm, r"Name shown in the dashboard[^\n]*: ", "")
        asked = inst.confirm(vm, "ERASE", sb_answer="yes")
        steps.append(f"asked={asked}")
        slack = 1 if vm.accel == "kvm" else inst.TCG_SLACK
        ver = vm.expect(r"ONEMIND-INSTALLER: verified sha256=([0-9a-f]{64})", inst.WRITE_BUDGET * slack).group(1)
        steps.append(f"sha_ok={ver == want_sha}")
        line = vm.expect(rf"({ENROLLED}|{inst.SB_LINE})", 600).group(0)
        enrolled = re.fullmatch(ENROLLED, line) is not None
        steps.append(f"line={line[:160]!r}")
        vm.expect(r"reboot: Restarting system", 600)
        seg = vm.here()
        first = vm.expect(rf"({SB_ON}|{REFUSED})", SB_WAIT).group(0)
        # The stick's own UKI also prints the Secure Boot line. If the firmware booted the stick again instead of
        # the target (BootNext ignored), its menu comes next: restart without the stick, as I5 does.
        if re.match(SB_ON, first) and vm.expect(rf"({inst.READY}|{battery.GATE}|ONEMIND-FIRSTBOOT)",
                                                 GATE_WAIT).group(0).startswith("ONEMIND-INSTALLER"):
            steps.append("stick_booted_again=restart_without_it")
            vm.kill(); vm.with_stick = False; vm.restart("I6 restart without the stick"); seg = 0
            first = vm.expect(rf"({SB_ON}|{REFUSED})", SB_WAIT).group(0)
        sb_on = re.match(SB_ON, first) is not None
        steps.append(f"secure_boot_on={sb_on}")
        g = vm.wait_gate(GATE_WAIT, since=seg) if sb_on else ("none", "-", "-")
        steps.append(f"gate={g}")
        vm.kill()
        ok_store, d_store = i6_verdict(read_store(vars_file, a.work), certs, vendor)
        steps.append(d_store)
        record("I6", "setup" in states and asked and ver == want_sha and enrolled and sb_on
               and g[0] == "committed-boot" and g[1] == "A" and ok_store, " ".join(steps) + f" accel={vm.accel}")
    except (TimeoutError, RuntimeError, AttributeError, subprocess.CalledProcessError) as e:
        record("I6", False, " ".join(steps) + f" aborted: {e}")
        if vm.proc and vm.proc.poll() is None:
            vm.kill()


def run_i8(a, logf, stick, certs):
    owner, src = str(sb_enrol.OWNER), os.path.join(a.stick_dir, "secureboot")
    cmd = ["virt-fw-vars", "--input", VARS, "--output", os.path.join(a.work, "VARS-I8.fd"),
           "--set-pk", owner, os.path.join(src, "PK.crt"), "--add-kek", owner, os.path.join(src, "KEK.crt")]
    for n in sorted(certs):
        if n.startswith("db"):
            cmd += ["--add-db", owner, os.path.join(src, f"{n}.crt")]
    vm = None
    try:
        subprocess.run(cmd + ["--secure-boot"], check=True)
        vm = sb_vm(a.work, logf, stick, new_target(a.work, "target-i8.img"), os.path.join(a.work, "VARS-I8.fd"))
        vm.mark("I8 the signed stick boots under Secure Boot"); vm.start()
        first = vm.expect(rf"({SB_ON}|{REFUSED})", SB_WAIT).group(0)
        sb_on = re.match(SB_ON, first) is not None
        n = vm.expect(inst.READY, 600).group(1) if sb_on else "-"
        vm.expect(inst.PROMPT, 60) if sb_on else None
        menu = vm.since(0)
        states = re.findall(inst.SB_STATE, menu)
        offered = re.findall(r"^\s*\[(\d+)\] (/dev/\S+)", menu, re.M)
        vm.kill()
        record("I8", sb_on and states == ["on"] and n == "1" and len(offered) == 1 and offered[0][1].startswith("/dev/nvme"),
               f"first={first[:80]!r} states={states} ready_disks={n} offered={offered} accel={vm.accel}")
    except (TimeoutError, RuntimeError, AttributeError, subprocess.CalledProcessError) as e:
        record("I8", False, f"aborted: {e}")
        if vm and vm.proc and vm.proc.poll() is None:
            vm.kill()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stick-dir", required=True); ap.add_argument("--image-dir", required=True)
    ap.add_argument("--work", required=True); ap.add_argument("--log", required=True)
    ap.add_argument("--results"); ap.add_argument("--only", default="")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    want = set(a.only.split(",")) - {""}
    with open(os.path.join(a.stick_dir, "SHA256SUMS")) as f:
        stick = os.path.join(a.stick_dir, f.read().split()[1])
    with open(os.path.join(a.image_dir, "SHA256SUMS")) as f:
        want_sha = re.search(r"^([0-9a-f]{64})  onemind-x86_64-efi-\S+\.img$", f.read(), re.M).group(1)
    t0 = time.time()
    with open(a.log, "w") as logf:
        if not os.path.isdir(os.path.join(a.stick_dir, "secureboot")):
            record("HARNESS", False, "the stick has no secureboot/ certificates: it was built without Secure Boot keys")
        else:
            certs = stick_certs(a.stick_dir)
            if not want or "I8" in want:
                run_i8(a, logf, stick, certs)
            if not want or "I6" in want:
                run_i6(a, logf, stick, want_sha, certs)
    total = (time.time() - t0) / 60
    print("\nSUMMARY (total %.0f min)" % total)
    for r in sorted(RESULTS, key=lambda r: r["test"]):
        print(" | ".join((r["test"], r["verdict"], r["detail"])))
    if a.results:
        with open(a.results, "w") as f:
            json.dump({"minutes": round(total, 1), "criteria": "test/qemu/CRITERIA-INSTALLER.md",
                       "results": sorted(RESULTS, key=lambda r: r["test"])}, f, indent=2)
    return 0 if RESULTS and all(r["verdict"] == "PASS" for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
