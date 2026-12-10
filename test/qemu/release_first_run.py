#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Install a release rehearsal and drive its real first-run UI over the QEMU display."""
import argparse
import csv
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time

# Python -I omits the script directory. These are repository-local harnesses.
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from firstboot import qmp_command, qmp_screenshot, screenshot_size
    import installer
finally:
    sys.path.pop(0)

BOX_NAME = "releasefirstlab"


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def recognize(tsv):
    """Return OCR lines as (text, x, y, width, height) boxes."""
    lines = {}
    for row in csv.DictReader(tsv.splitlines(), delimiter="\t"):
        if row["level"] == "5" and row["text"].strip():
            key = tuple(row[name] for name in ("page_num", "block_num", "par_num", "line_num"))
            box = tuple(int(row[name]) for name in ("left", "top", "width", "height"))
            lines.setdefault(key, []).append((row["text"], *box))
    for line in lines.values():
        x = min(word[1] for word in line)
        y = min(word[2] for word in line)
        right = max(word[1] + word[3] for word in line)
        bottom = max(word[2] + word[4] for word in line)
        yield " ".join(word[0] for word in line), x, y, right - x, bottom - y


def screen_code(text):
    match = re.match(r"^\s*Code\s*:\s*(\d{3})\s*(\d{3})\s*$", text, re.I)
    return "".join(match.groups()) if match else None


class Screen:
    def __init__(self, socket, frame):
        self.socket = socket
        self.frame = frame
        self.size = None

    def scan(self):
        qmp_screenshot(self.socket, self.frame)
        self.size = screenshot_size(self.frame)
        res = subprocess.run(["tesseract", self.frame, "stdout", "-l", "eng", "--psm", "11", "tsv"],
                             capture_output=True, text=True, timeout=20)
        if res.returncode:
            raise RuntimeError("screen OCR failed")
        return list(recognize(res.stdout))

    def wait(self, match, label, timeout=90):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                lines = self.scan()
            except (FileNotFoundError, ConnectionRefusedError, ValueError):
                time.sleep(1)
                continue
            for line in lines:
                if match(line[0]):
                    return line
            time.sleep(1)
        raise TimeoutError(f"display did not show {label}")

    def find(self, label, *, exact=False, timeout=90):
        needle = words(label)

        def match(text):
            line = words(text)
            if exact:
                return line == needle
            return any(line[i:i+len(needle)] == needle for i in range(len(line)))

        return self.wait(match, label, timeout)

    def key(self, *keys):
        qmp_command(self.socket, "send-key",
                    {"keys": [{"type": "qcode", "data": key} for key in keys], "hold-time": 35})
        time.sleep(0.08)

    def type(self, text):
        for char in text:
            self.key({" ": "spc", "-": "minus"}.get(char, char))

    def click_at(self, x, y):
        width, height = self.size
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError("click is outside the framebuffer")
        events = [
            {"type": "abs", "data": {"axis": axis, "value": round(pixel * 32767 / (size - 1))}}
            for axis, pixel, size in (("x", x, width), ("y", y, height))
        ]
        events.append({"type": "btn", "data": {"button": "left", "down": True}})
        qmp_command(self.socket, "input-send-event", {"events": events})
        time.sleep(0.05)  # Let the guest's USB tablet observe the press before releasing it.
        qmp_command(self.socket, "input-send-event", {
            "events": [{"type": "btn", "data": {"button": "left", "down": False}}],
        })

    def click(self, label, *, timeout=90):
        _, x, y, w, h = self.find(label, exact=True, timeout=timeout)
        self.click_at(x + w // 2, y + h // 2)

    def fill(self, label, value):
        _, x, y, w, h = self.find(label)
        self.click_at(x + min(w // 2, 25), y + h + 16)
        self.key("ctrl", "a")
        self.type(value)


def install(vm, sha):
    vm.start()
    vm.expect(installer.READY, 600)
    vm.expect(installer.PROMPT, 120)
    vm.send("1")
    installer.answer(vm, r"Role: [^\n]*: ", "hub")
    installer.answer(vm, r"Name shown in the dashboard[^\n]*: ", BOX_NAME)
    installer.confirm(vm, "ERASE")
    written = vm.expect_line(r"ONEMIND-INSTALLER: verified sha256=([0-9a-f]{64}) bytes=(\d+)",
                             installer.WRITE_BUDGET)
    if written[1] != sha or int(written[2]) == 0:
        raise RuntimeError("installer readback did not match the release-mode image")
    vm.expect(r"reboot: Restarting system", 300)


def boot(vm, screen, version):
    vm.kill()
    vm.with_stick = False
    Path(vm.display).unlink(missing_ok=True)
    vm.restart("boot the installed disk")
    vm.expect(r"ONEMIND-FIRSTBOOT: configured role=hub source=esp\b", 900)
    gate = vm.wait_gate(900, since=0)
    if gate[:3] != ("committed-boot", "A", version):
        raise RuntimeError("expected release version to commit slot A")
    screen.find("Set up this box", timeout=300)


def claim(screen):
    screen.click("Show a code on the box")
    screen.find("Enter the six digits")
    # The physical code is drawn on VT1. The PC desktop session is on VT7.
    screen.key("ctrl", "alt", "f1")
    code = screen_code(screen.wait(screen_code, "box challenge", timeout=30)[0])
    screen.key("ctrl", "alt", "f7")
    screen.fill("Code on the box", code)
    screen.click("Continue")
    screen.fill("Your name", "release lab")
    screen.fill("Password", secrets.token_hex(16))
    screen.click("Create the owner")
    screen.click("Continue to recovery kit")
    screen.click("Download kit")
    screen.click("I saved the recovery kit somewhere safe")
    screen.click("Finish")
    screen.find("Welcome to OneMind")


def wizard(screen):
    for heading, button in (
        ("Welcome to OneMind", "Start"),
        ("Name your place", "Draw my map"),
        ("Where is your place", "Skip"),
        ("Make your first Space", "Skip"),
        ("Make it yours", "Continue"),
        ("Pick your first apps", "Continue"),
        ("AI can ask", "Skip"),
        ("A few new things", "Skip"),
    ):
        screen.find(heading)
        if heading == "Name your place":
            screen.fill("Box name", BOX_NAME)
        screen.click(button)
    screen.find("Protect your data")
    # Use the actual opt-out if the wizard offers a separate backup recovery kit.
    try:
        screen.click("Skip for now", timeout=5)
    except TimeoutError:
        pass
    screen.click("Finish setup")
    screen.find("Your place is ready")
    screen.click("Open my map")
    screen.find(BOX_NAME)
    screen.key("ctrl", "k")
    screen.find("Search or type", timeout=30)


def checksum(directory, name):
    for line in (directory / "SHA256SUMS").read_text().splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1] == name and re.fullmatch(r"[0-9a-f]{64}", fields[0]):
            return fields[0]
    raise ValueError("expected image is absent from SHA256SUMS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--version", required=True)
    args = ap.parse_args()
    image = args.out / "image-x86_64-efi"
    stick = args.out / "installer-x86_64"
    stage = "RF1"
    try:
        has_release_ca = (image / "release-ca.cert.pem").is_file()
        if not has_release_ca or (image / "dev-ca.cert.pem").exists() or "-dev" in args.version:
            raise ValueError("release-mode rehearsal image required")
        expected = checksum(image, f"onemind-x86_64-efi-{args.version}.img")
        stick_name = stick / f"onemind-installer-amd64-{args.version}.img"
        checksum(stick, stick_name.name)
        if not stick_name.is_file():
            raise ValueError("expected release installer image is missing")
        with tempfile.TemporaryDirectory(prefix="om-rf-") as temp, open(os.devnull, "w") as serial:
            work = Path(temp)
            target = work / "disk.img"
            with target.open("wb") as disk:
                disk.truncate(installer.TARGET_GIB << 30)
            vm = installer.InstVM(temp, serial, str(stick_name), str(target), display=str(work / "qmp"))
            if vm.accel != "kvm":
                raise RuntimeError("nested KVM required")
            vm.failfast = True
            screen = Screen(vm.display, str(work / "screen.ppm"))
            try:
                for stage, action in (
                    ("RF1", lambda: install(vm, expected)),
                    ("RF2", lambda: boot(vm, screen, args.version)),
                    ("RF3", lambda: claim(screen)),
                    ("RF4", lambda: wizard(screen)),
                ):
                    action()
                    print(f"{stage}: PASS", flush=True)
            finally:
                if vm.proc is not None and vm.proc.poll() is None:
                    vm.kill()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        # QMP input, console replies and OCR can carry setup and recovery material.
        print(f"{stage}: FAIL ({type(exc).__name__})", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
