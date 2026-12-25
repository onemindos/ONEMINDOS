#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery, a worker that runs the hub's agent (WK1-WK5, WO-56). Criteria: test/qemu/CRITERIA-WORKER.md
(pre-registered).

The image first boots as a worker whose hub does not exist (TEST-NET-1), then gets the k3s agent's settings file and
restarts, so the agent waits for a hub that never answers. The same good update is then judged twice: on a machine that
reached the cluster before (goes back, "environment-bad") and on one whose first contact is still open (kept). A bad
update ends it. Needs fixtures made with EDGE=1. Run: make worker BOARD=x86_64-efi (Linux with KVM). Never on a real
machine: the settings file is written inside the throwaway VM only.
"""
import argparse, base64, importlib.util, json, os, platform, re, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, fn):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


edge = _load("edge_h", "edge.py")
fb, battery = edge.fb, edge.battery

ORDER = ["WK1", "WK2", "WK3", "WK4", "WK5"]
HUB_ADDR = edge.HUB_ADDR                                                    # TEST-NET-1 (RFC 5737)
JOIN_CODE = edge.JOIN_CODE.replace("&role=leaf&", "&role=worker&")
SETTINGS = "/data/onemind/etc/k3s-agent.yaml"
CA_FILE = "/data/k3s/agent/server-ca.crt"
NEVER = "never reached the hub's cluster"
CONFIGURED_AS = "ONEMIND-FIRSTBOOT: configured role=worker source=nocloud"
ALREADY = r"ONEMIND-FIRSTBOOT: already configured role=worker[^\n]*"
FRESH = re.compile(r"HEALTH-GATE: \S+ (AGENT|LEAF|K3S)-FRESH (ok|ALERT)([^\n]*)")
WAITS = re.compile(r"CHECK wait at \d+s: wait C\d: [^\n]*")
PASSES = re.compile(r"CHECK pass \d/3 at \d+s: ok \([^\n]*")
LOCAL_PASSES = re.compile(r"CHECK pass \d/3 at \d+s: ok \([^\n]*" + re.escape(NEVER))
LIMIT_S = 900                                                               # the gate's own limit on a trial
RESULTS = []


def record(tid, ok, detail):
    verdict = "PASS" if ok else "FAIL"
    RESULTS.append({"test": tid, "verdict": verdict, "detail": detail})
    print(f"===> {tid}: {verdict} {detail}", flush=True)


def seed_userdata():
    return f'#cloud-config\nonemind:\n  role: worker\n  join_code: "{JOIN_CODE}"\n  hub_addr: {HUB_ADDR}\n'


def decided_after(line):
    m = re.search(r" after (\d+)s ", line)
    return int(m.group(1)) if m else -1


def put(vm, path, text):
    """Write a root-only file in the VM, on disk before the restart that needs it."""
    b = base64.b64encode(text.encode()).decode()
    rc, _ = vm.run(f"mkdir -p {os.path.dirname(path)} && (umask 077; echo {b} | base64 -d > {path}) && "
                   f"chmod 600 {path} && sync {path}", 60)
    if rc:
        raise RuntimeError(f"could not write {path} in the VM (exit {rc})")


def throwaway_certificate():
    with tempfile.TemporaryDirectory() as d:
        crt = os.path.join(d, "ca.crt")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                        "-days", "2", "-subj", "/CN=no-such-cluster", "-keyout", os.path.join(d, "ca.key"), "-out", crt],
                       check=True, capture_output=True)
        with open(crt) as f:
            return f.read()


def wk2(vm):
    put(vm, SETTINGS, f'server: "https://{HUB_ADDR}:6443"\ntoken: "opens-nothing"\n')
    seg = edge.reboot(vm)
    vm.expect(ALREADY, 900)
    vm.pos = seg                         # first boot's line and the gate's can come in either order
    vm.wait_gate()
    vm.expect(FRESH.pattern, 900)        # always after the gate's result (watch_only)
    vm.shell_ready()
    _, o = vm.run("echo \"K3S $(systemctl show -p ActiveState --value k3s)/$(systemctl show -p Result --value k3s)\"; "
                  "echo \"AGENT $(systemctl show -p ActiveState --value k3s-agent)\"; "
                  "[ -e /data/k3s/server ] && echo SERVER-DIR present; true", 120)
    server = (re.findall(r"^K3S (\S+)", o, re.M) or ["?"])[-1]
    agent = (re.findall(r"^AGENT (\S+)", o, re.M) or ["?"])[-1]
    left = "SERVER-DIR present" in o
    fresh = FRESH.findall(vm.since(seg))
    record("WK2", not server.startswith("active/") and server.endswith("/exec-condition") and agent == "activating"
           and not left and [f[:2] for f in fresh] == [("AGENT", "ok")] and NEVER in fresh[0][2],
           f"k3s={server} agent={agent} server_dir_left={left} fresh={[f[:2] for f in fresh]}")


def update(vm, bundle):
    """Install a bundle and restart. -> (install exit code, the trial's gate result, its whole line, the trial's log)."""
    rc, seg = battery.update_and_reboot(vm, bundle)
    vm.pos = seg
    gate = vm.wait_gate()
    return rc, gate, vm.last_gate, vm.since(seg)


def verdict_of(line):
    return (re.findall(r"verdict=(\S+)", line) or [None])[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True, choices=sorted(battery.BOARDS))
    ap.add_argument("--fixtures", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--results")
    a = ap.parse_args()
    fb.make_work(a.fixtures, a.work)
    edge.seed_userdata = seed_userdata   # the edge's NoCloud seed with a worker's settings
    edge.make_seed(a.work)
    logf = open(a.log, "w")
    t0 = time.time()
    vm = battery.VM(a.board, a.work, logf, a.work)
    env = {"board": a.board, "accel": vm.accel, "cpu": vm.cpu, "host_cpus": os.cpu_count(), "host_machine": platform.machine()}
    print(f"ENV {json.dumps(env)}", flush=True)
    rc = 1
    try:
        vm.mark("WK1 first boot as a worker")
        vm.start()
        first = vm.wait_gate()
        vm.pos = 0
        vm.expect(re.escape(CONFIGURED_AS), 900)
        vm.shell_ready()
        record("WK1", first == ("committed-boot", "A", "1"), f"gate={first}")

        vm.mark("WK2 restart with the agent's settings file")
        wk2(vm)
        _, o = vm.run(f"for b in good bad-leaf; do [ -f {battery.B}/$b.raucb ] && echo \"HAVE $b\"; done; true", 60)
        if set(re.findall(r"^HAVE (\S+)", o, re.M)) != {"good", "bad-leaf"}:
            raise RuntimeError("good.raucb or bad-leaf.raucb missing from the fixtures (make fixtures EDGE=1)")

        vm.mark("WK3 good update, hub silent, on a machine that reached the cluster before")
        put(vm, CA_FILE, throwaway_certificate())
        code, gate, line, log = update(vm, "good.raucb")
        back = vm.wait_gate()
        waits, passes, secs = len(WAITS.findall(log)), len(PASSES.findall(log)), decided_after(line)
        record("WK3", code == 0 and gate == ("mark-bad", "B", "2") and verdict_of(line) == "environment-bad" and waits >= 1
               and passes == 0 and secs >= LIMIT_S and back == ("committed-boot", "A", "1"),
               f"install_rc={code} gate={gate} verdict={verdict_of(line)} after_s={secs} waits={waits} passes={passes} then={back}")
        vm.shell_ready()

        vm.mark("WK4 the same good update, first contact still open")
        vm.run(f"rm -f {CA_FILE} && sync", 60)
        code, gate, line, log = update(vm, "good.raucb")
        passes, local = len(PASSES.findall(log)), len(LOCAL_PASSES.findall(log))
        record("WK4", code == 0 and gate == ("mark-good", "B", "2") and local >= 3 and local == passes,
               f"install_rc={code} gate={gate} passes={passes} of_them_local_only={local}")
        vm.shell_ready()

        vm.mark("WK5 bad update, hub silent (bad-leaf: onemindd exits at start)")
        code, gate, line, _ = update(vm, "bad-leaf.raucb")
        back = vm.wait_gate()
        vm.shell_ready()
        slots = battery.slot_env(vm)
        record("WK5", code == 0 and gate == ("mark-bad", "A", "8") and verdict_of(line) == "image-bad"
               and back == ("committed-boot", "B", "2") and "A_OK=0" in slots,
               f"install_rc={code} gate={gate} verdict={verdict_of(line)} then={back} slot_env={slots}")
        rc = 0
    except (TimeoutError, RuntimeError) as e:
        record("HARNESS", False, f"aborted: {e}")
    if vm.proc and vm.proc.poll() is None:
        vm.kill() if rc else vm.poweroff()
    total = (time.time() - t0) / 60
    print("\nSUMMARY (total %.0f min, accel=%s)" % (total, env["accel"]))
    for r in RESULTS:
        print(" | ".join((r["test"], r["verdict"], r["detail"])))
    logf.close()
    if a.results:
        with open(a.results, "w") as f:
            json.dump({"env": env, "minutes": round(total, 1), "criteria": "test/qemu/CRITERIA-WORKER.md", "results": RESULTS}, f, indent=2)
    shutil.rmtree(os.path.join(a.work, "seed"), ignore_errors=True)
    return 0 if [r["test"] for r in RESULTS] == ORDER and all(r["verdict"] == "PASS" for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
