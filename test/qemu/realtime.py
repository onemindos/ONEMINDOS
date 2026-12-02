#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Boot the Debian site board and record real-time scheduler evidence (CRITERIA-REALTIME.md)."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

_spec = importlib.util.spec_from_file_location(
    "firstboot", Path(__file__).with_name("firstboot.py"))
fb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fb)
battery = fb.battery

BOARD = "x86_64-efi-rt"
PROFILE = "Current active profile: onemind-site-realtime"
CRITERIA = "test/qemu/CRITERIA-REALTIME.md"
TESTS = ("RT1", "RT2", "RT3")
CYCLICTEST = (
    "timeout 30s cyclictest --default-system --mlockall --policy=fifo "
    "--prio=80 --threads=1 --interval=1000 --loops=10000 --quiet"
)
SUMMARY = re.compile(
    r"^T: *\d+ *\( *\d+\) +P: *(?P<priority>\d+) +I: *(?P<interval_us>\d+)"
    r" +C: *(?P<samples>\d+) +Min: *(?P<min_us>-?\d+) +Act: *-?\d+"
    r" +Avg: *(?P<avg_us>-?\d+) +Max: *(?P<max_us>-?\d+) *$", re.M)


def latency_stats(output):
    rows = list(SUMMARY.finditer(output))
    if len(rows) != 1:
        return None
    return {key: int(value) for key, value in rows[0].groupdict().items()}


def boot(vm):
    vm.start()
    vm.expect(fb.CONFIGURED, 900)
    vm.pos = 0  # The gate can commit before first boot configures the hub.
    gate = vm.wait_gate()
    vm.shell_ready()
    return gate


def rt1(vm, gate_result):
    gate, slot, _ = gate_result
    _, output = vm.run(
        "for i in $(seq 30); do systemctl is-active -q tuned.service && break; sleep 1; done; "
        "printf 'RT_KERNEL=%s\\nRT_VERSION=%s\\n' \"$(uname -r)\" \"$(uname -v)\"; "
        "printf 'RT_TUNED=%s\\n' \"$(systemctl is-active tuned.service)\"; "
        "printf 'RT_PROFILE=%s\\n' \"$(LC_ALL=C tuned-adm active)\"; "
        "printf 'RT_RUNTIME=%s\\n' \"$(sysctl -n kernel.sched_rt_runtime_us)\"", 90)
    state = dict(re.findall(r"^RT_(KERNEL|VERSION|TUNED|PROFILE|RUNTIME)=([^\n]*)$", output, re.M))
    passed = (gate == "committed-boot" and slot == "A"
              and state.get("KERNEL", "").endswith("-rt-amd64")
              and "PREEMPT_RT" in state.get("VERSION", "").split()
              and state.get("TUNED") == "active" and state.get("PROFILE") == PROFILE
              and state.get("RUNTIME") == "-1")
    fb.record("RT1", passed, f"gate={gate} slot={slot} {json.dumps(state)}")
    return passed


def rt2(vm):
    status, output = vm.run(CYCLICTEST, 60)
    statistics = latency_stats(output)
    passed = (status == 0 and statistics is not None
              and statistics["priority"] == 80 and statistics["interval_us"] == 1000
              and statistics["samples"] >= 10000)
    fb.record("RT2", passed, f"cyclictest exit={status} {json.dumps(statistics)}")


def rt3(vm):
    bus = ("busctl --system --timeout=5s call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus")
    name = "org.freedesktop.PolicyKit1"
    status, output = vm.run(
        "printf 'POLKIT_UNIT=%s\\n' \"$(systemctl is-enabled polkit.service)\"; "
        f"{bus} StartServiceByName su {name} 0; printf 'POLKIT_START=%s\\n' \"$?\"; "
        f"owner=$({bus} NameHasOwner s {name}) && printf 'POLKIT_OWNER=%s\\n' \"$owner\"", 30)
    state = dict(re.findall(r"^POLKIT_(UNIT|START|OWNER)=([^\n]*)$", output, re.M))
    passed = status == 0 and state == {"UNIT": "masked", "START": "1", "OWNER": "b false"}
    fb.record("RT3", passed, json.dumps(state))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    args = parser.parse_args()
    cfg = battery.BOARDS[BOARD]
    accel, cpu = battery.accel_for(cfg)
    env = {"board": BOARD, "accel": accel, "cpu": cpu, "smp": cfg["smp"]}
    print(f"ENV {json.dumps(env)}", flush=True)
    inputs = [args.fixtures / name for name in ("disk.img", "bundles.img")]
    inputs += [Path(os.environ.get(f"ONEMIND_FW_{key.upper()}", cfg[key])) for key in ("code", "vars")]
    missing = [path.name for path in inputs if not path.is_file()]

    with args.log.open("w") as log:
        if accel != "kvm" or missing or not shutil.which(cfg["qemu"]):
            reason = ("KVM unavailable" if accel != "kvm"
                      else f"Missing {', '.join(missing) if missing else cfg['qemu']}")
            log.write(reason + "\n")
            for test in TESTS:
                fb.record(test, "BLOCKED", reason)
        else:
            with tempfile.TemporaryDirectory(prefix="work-", dir=args.log.parent) as work:
                vm = None
                try:
                    fb.make_work(args.fixtures, work)
                    vm = battery.VM(BOARD, work, log, work)
                    vm.failfast = True
                    if rt1(vm, boot(vm)):
                        rt2(vm)
                    else:
                        fb.record("RT2", "BLOCKED", "RT1 failed")
                    rt3(vm)
                    vm.poweroff()
                except (OSError, RuntimeError, TimeoutError, subprocess.CalledProcessError) as error:
                    remaining = TESTS[len(fb.RESULTS):]
                    fb.record(remaining[0] if remaining else "HARNESS", False, str(error))
                    for test in remaining[1:]:
                        fb.record(test, "BLOCKED", "Harness aborted")
                finally:
                    if vm and vm.proc and vm.proc.poll() is None:
                        vm.kill()

    proof = {"env": env, "criteria": CRITERIA, "results": fb.RESULTS}
    args.results.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    return 0 if all(record["verdict"] == "PASS" for record in fb.RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
