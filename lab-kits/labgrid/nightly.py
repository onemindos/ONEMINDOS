# SPDX-License-Identifier: Apache-2.0
"""Run the pinned Latitude Mode B installer and public checks from CT 120."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import signal
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from xml.etree import ElementTree

from labgrid import Environment
from labgrid.driver.exception import ExecutionError


KIT = Path(__file__).resolve().parent
CONTROL = "/usr/local/bin/latitude-control"
CLIENT = ("labgrid-client", "-c", str(KIT / "latitude.yaml"), "-p", "latitude-5540")


def run(args, *, timeout=30, **options):
    return subprocess.run(args, check=True, timeout=timeout, **options)


def save_installer_events(stream, controller, output):
    names = set()
    markers = 0
    blocked = None
    with (output / "console.txt").open("w", encoding="utf-8") as console:
        for line in stream:
            event = json.loads(line)
            if marker := event.get("marker"):
                console.write(marker + "\n")
                console.flush()
                markers += 1
                continue
            name = event["name"]
            if name not in {"disk-menu", "finish", "boot-blocked"} or name in names:
                raise ValueError("Unexpected installer screen event")
            png = base64.b64decode(event["png"], validate=True)
            if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > 2_000_000:
                raise ValueError("Invalid installer screenshot")
            (output / f"{name}.png").write_bytes(png)
            names.add(name)
            if name == "disk-menu":
                # The installer ISO is already in RAM. With PXE stopped, its
                # automatic reboot can fall through to the internal NVMe.
                run([CONTROL, "pxe-stop"])
                controller.write(b"PXE_STOPPED\n")
                controller.flush()
            if name == "boot-blocked":
                blocked = event["reason"]
                print(f"Latitude boot needs Zeus ({blocked}). Screenshot: {output / 'boot-blocked.png'}",
                      file=sys.stderr, flush=True)
    return names, markers, blocked


def wait_for_hub(url):
    deadline = time.monotonic() + 300
    trust = ssl._create_unverified_context()
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url + "/healthz", context=trust, timeout=5) as response:
                if json.load(response) == {"ok": True}:
                    return
        except (OSError, urllib.error.URLError, ValueError):
            pass
        time.sleep(3)
    raise TimeoutError("Latitude did not reach healthy OneMind within the five-minute fall-through budget")


def run_installer(output, command):
    with subprocess.Popen([CONTROL, command], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as installer:
        with ThreadPoolExecutor(max_workers=1) as pool:
            captured = pool.submit(save_installer_events, installer.stdout, installer.stdin, output)
            try:
                result = captured.result(timeout=65 * 60)
                installer.wait(timeout=10)
            finally:
                if installer.poll() is None:
                    installer.stdin.close()
                    try:
                        installer.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        installer.kill()
                        installer.wait()
    if installer.returncode and not result[2]:
        raise RuntimeError(f"Latitude KVM installer exited {installer.returncode}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True, help="Git SHA of the selected image workflow run")
    parser.add_argument("--url", required=True, help="Latitude HTTPS origin")
    parser.add_argument("--output", required=True, type=Path, help="new private report directory")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check-staged", action="store_true", help="read and verify the staged build manifest only")
    action.add_argument("--menu-only", action="store_true", help="boot to and capture the disk menu without erasing")
    action.add_argument("--install", action="store_true", help="erase the approved internal Latitude NVMe")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.commit):
        parser.error("expected a full lowercase Git SHA")
    if not args.url.startswith("https://"):
        parser.error("expected the lab HTTPS URL")
    args.output.mkdir(mode=0o700)
    report = {"commit": args.commit, "mode": "B", "result": "failed"}
    started = time.monotonic()
    try:
        manifest = json.loads(run([CONTROL, "manifest"], capture_output=True, text=True).stdout)
        if manifest["commit"] != args.commit:
            raise ValueError("Staged build does not match the nightly workflow run")
        report["image_version"] = manifest["version"]
        report["iso_sha256"] = manifest["iso_sha256"]
        if args.check_staged:
            report["result"] = "staged"
            return 0
        run([*CLIENT, "acquire"])
        try:
            environment = Environment(str(KIT / "latitude.yaml"))
            target = environment.get_target()
            strategy = target.get_driver("LatitudeStrategy")
            restore_internal_boot = False
            try:
                strategy.prepare_pxe(open_console=False)
                command = "install" if args.install else "install-probe"
                screens, markers, blocked = run_installer(args.output, command)
                report.update(screenshots=sorted(screens), console_markers=markers)
                if blocked:
                    report.update(result="boot-blocked", boot_blocker=blocked)
                    return 2
                restore_internal_boot = args.menu_only and screens == {"disk-menu"}
            finally:
                try:
                    strategy.close_pxe()
                finally:
                    try:
                        target.cleanup()
                    finally:
                        if restore_internal_boot:
                            strategy.check_boot(preflight=True, output=args.output)
                            run([CONTROL, "cycle"], timeout=75)
                            strategy.check_boot(output=args.output)
        finally:
            run([*CLIENT, "release"])
        if args.menu_only:
            wait_for_hub(args.url)
            report["result"] = "disk-menu"
            return 0
        if screens != {"disk-menu", "finish"}:
            raise RuntimeError("Missing verified installer screenshots")
        wait_for_hub(args.url)
        env = dict(os.environ, LATITUDE_URL=args.url, LATITUDE_SETUP_STATE="unclaimed",
                   LATITUDE_EXPECTED_VERSION=manifest["version"])
        env.pop("LATITUDE_INSTALL_CONSOLE", None)
        if markers:
            env["LATITUDE_INSTALL_CONSOLE"] = str(args.output / "console.txt")
        xml = args.output / "checks.xml"
        result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rs", "-o", "junit_family=xunit1",
                                 str(KIT / "test_latitude.py"), f"--junitxml={xml}"],
                                env=env, timeout=300, check=False)
        if xml.exists():
            cases = ElementTree.parse(xml).findall(".//testcase")
            report["checks"] = {
                case.get("name"): next((kind for kind in ("failure", "error", "skipped")
                                        if case.find(kind) is not None), "passed")
                for case in cases
            }
        report["result"] = "passed" if result.returncode == 0 else "check-failed"
        return result.returncode
    except KeyboardInterrupt:
        report["result"] = "cancelled"
        return 130
    except ExecutionError as error:
        if (args.output / "boot-blocked.png").exists():
            report.update(result="boot-blocked", screenshots=["boot-blocked", "disk-menu"])
            print(error, file=sys.stderr)
            return 2
        report["error"] = type(error).__name__
        print(f"Latitude nightly failed: {type(error).__name__}", file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        report["error"] = type(error).__name__
        print(f"Latitude nightly failed: {type(error).__name__}", file=sys.stderr)
        return 1
    finally:
        report["duration_seconds"] = round(time.monotonic() - started)
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    def stop(_signal, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    raise SystemExit(main())
