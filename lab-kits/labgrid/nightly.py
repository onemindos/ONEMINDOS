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


KIT = Path(__file__).resolve().parent
CONTROL = "/usr/local/bin/latitude-control"
CLIENT = ("labgrid-client", "-c", str(KIT / "latitude.yaml"), "-p", "latitude-5540")
MARKER = re.compile(rb"(?:ONEMIND-NETBOOT|ONEMIND-INSTALLER): [^\x00-\x1f\x7f]{1,200}")


def run(args, *, timeout=30, **options):
    return subprocess.run(args, check=True, timeout=timeout, **options)


def save_screen_events(stream, output):
    names = set()
    for line in stream:
        event = json.loads(line)
        name = event["name"]
        if name not in {"disk-menu", "finish"} or name in names:
            raise ValueError("Unexpected installer screen event")
        png = base64.b64decode(event["png"], validate=True)
        if not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) > 2_000_000:
            raise ValueError("Invalid installer screenshot")
        (output / f"{name}.png").write_bytes(png)
        names.add(name)
    return names


def wait_for_hub(url):
    deadline = time.monotonic() + 180
    trust = ssl._create_unverified_context()
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url + "/healthz", context=trust, timeout=5) as response:
                if json.load(response) == {"ok": True}:
                    return
        except (OSError, urllib.error.URLError, ValueError):
            pass
        time.sleep(3)
    raise TimeoutError("Latitude did not return healthy after install")


def take_console(strategy, output, command):
    """Drain the labgrid console while holding the PXE place."""
    markers = []
    partial = b""
    console_error = None
    with subprocess.Popen([CONTROL, command], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as installer:
        # Pipe reading happens off the console's polling thread. The installer
        # outputs at most two cropped PNG records and neither contains login data.
        with ThreadPoolExecutor(max_workers=1) as pool:
            screens = pool.submit(save_screen_events, installer.stdout, output)
            deadline = time.monotonic() + 65 * 60
            try:
                while installer.poll() is None:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Latitude install exceeded its time budget")
                    try:
                        # ExternalConsoleDriver in labgrid 26.0 passes this
                        # timeout directly to poll(), which takes milliseconds.
                        chunk = strategy.console.read(size=4096, timeout=200)
                    except Exception as error:
                        console_error = console_error or type(error).__name__
                        time.sleep(0.25)
                        continue
                    partial += chunk
                    entries = partial.split(b"\n")
                    partial = entries.pop()[-512:]
                    for entry in entries:
                        if match := MARKER.search(entry):
                            # Never store the full raw SOL stream.
                            marker = match.group()
                            if b"code" not in marker.lower() and b"password" not in marker.lower():
                                markers.append(marker)
            finally:
                if installer.poll() is None:
                    installer.stdin.close()
                    try:
                        installer.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        installer.kill()
                        installer.wait()
                (output / "console.txt").write_bytes(b"\n".join(markers) + b"\n")
            result = screens.result(timeout=5)
    if installer.returncode:
        raise RuntimeError(f"Latitude KVM installer exited {installer.returncode}")
    return result, len(markers), console_error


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
            boot_requested = False
            try:
                strategy.prepare_pxe()
                boot_requested = True
                command = "install" if args.install else "install-probe"
                screens, markers, console_error = take_console(strategy, args.output, command)
                report.update(screenshots=sorted(screens), console_markers=markers, console_error=console_error)
            finally:
                try:
                    strategy.close_pxe()
                finally:
                    try:
                        target.cleanup()
                    finally:
                        if args.menu_only and boot_requested:
                            run([CONTROL, "cycle"], timeout=75)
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
