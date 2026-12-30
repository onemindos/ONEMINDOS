#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""T12 (CRITERIA.md §9), a correctly signed trial with deliberately late K3s startup."""
import argparse
import base64
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from firstboot import battery, make_work


def run(vm):
    if vm.wait_gate() != ("committed-boot", "A", "1"):
        raise RuntimeError("The baseline did not boot committed on A/version 1")
    vm.shell_ready()
    marker = "/data/onemind/t12-before-update"
    before = battery.t4d_marker(vm, marker, "T12_HASH")
    if not before:
        raise RuntimeError("Could not record the data marker")

    rc, boot = battery.update_and_reboot(vm, "good.raucb")
    decision = vm.wait_gate(since=boot)
    trial = vm.since(boot)
    ready = re.search(r"K3S-READY after (\d+)s; trial deadline (\d+)s", trial)
    commit = re.search(r"after (\d+)s", vm.last_gate)
    stable = re.findall(r"CHECK pass ([1-3])/3 at \d+s", trial)
    if (rc or decision != ("mark-good", "B", "2") or ready is None or commit is None
            or not 300 < int(ready[1]) <= int(commit[1]) < int(ready[2]) <= 900
            or stable[-3:] != ["1", "2", "3"]):
        raise RuntimeError(f"Install exit {rc}, gate {vm.last_gate}, readiness {ready}, passes {stable}")
    vm.shell_ready()
    _, result = vm.run(f'echo "T12_HASH=$(sha256sum {marker} | cut -c1-64)"')
    if battery.tag(result, "T12_HASH") != before:
        raise RuntimeError("The pre-install data marker changed")
    reboot = vm.here()
    vm.send("systemctl reboot")
    if vm.wait_gate(since=reboot) != ("committed-boot", "B", "2"):
        raise RuntimeError("The committed slot did not survive a second boot")
    return f"K3s ready at {ready[1]}s, B/version 2 committed at {commit[1]}s, data and second boot verified"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--results", required=True)
    args = parser.parse_args()
    if (Path(args.fixtures) / "boot-route").read_text(encoding="utf-8").strip() != "efi":
        parser.error("T12 requires signed-UKI fixtures")
    make_work(args.fixtures, args.work)
    with open(args.log, "w", encoding="utf-8") as log:
        vm = battery.VM("x86_64-efi", args.work, log, args.work)
        dropin = b"[Service]\nExecStartPre=/bin/sh -ec 'test ! -s /data/onemind/pending || sleep 310'\n"
        credential = base64.b64encode(dropin).decode("ascii")
        vm.extra_args += ["-smbios", "type=11,value=io.systemd.credential.binary:"
                          f"systemd.unit-dropin.k3s.service={credential}"]
        vm.start()
        try:
            battery.record("T12", True, run(vm))
        except (RuntimeError, TimeoutError, OSError) as err:
            battery.record("T12", False, str(err))
        finally:
            if vm.proc.poll() is None:
                vm.poweroff()
    Path(args.results).write_text(json.dumps({
        "env": {"board": vm.board, "accel": vm.accel},
        "criteria": "CRITERIA.md §9",
        "results": battery.RESULTS,
    }, indent=2) + "\n", encoding="utf-8")
    return 0 if battery.exit_ok(battery.RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
