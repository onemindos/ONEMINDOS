#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""F91 (CRITERIA-FIRSTBOOT.md section 71, WO-101): lift the screen's lock again and again on a busy machine, with the
machine's own labwc and swaylock, and look at the picture each time. One black picture fails it.

It runs on the image (firstboot.py sends it into the VM) and on any Debian 13 machine with labwc, swaylock, grim and
foot; it needs no screen, no hub and no root, and writes only in the folder it makes:

  python3 -I lock_rounds.py [--rounds 100] [--busy 2] [--display /usr/lib/onemind/onemind_display.py]

The lock is started and lifted by onemind_display.py's own boot_lock and boot_open. Only the two answers they ask for
are given here: the box has a role, and nobody has a password yet. The last line is the result, as JSON."""
import argparse, importlib.util, json, os, signal, subprocess, sys, tempfile, time

LOCKED, OPEN = (0x0B, 0x0F, 0x14), (0x20, 0xC0, 0xA0)   # swaylock's colour in onemind_display.py; this test's window
LOCKED_SHARE, OPEN_SHARE, TOLERANCE = 0.98, 0.5, 3
OPENS_WITHIN, LOCKS_AGAIN_WITHIN = 10.0, 30.0
WINDOW = ["/usr/bin/foot", "--config=/dev/null", "--fullscreen", "--override", "colors.background=20c0a0",
          "/bin/sleep", "infinity"]


def share(picture, rgb):
    """The share of a binary PPM's pixels within TOLERANCE per channel of `rgb`."""
    kind, size, depth, pixels = picture.split(b"\n", 3)
    width, height = map(int, size.split())
    if kind != b"P6" or depth != b"255" or len(pixels) != width * height * 3 or not pixels:
        raise ValueError("not a whole binary PPM")
    near = [bytes(int(abs(value - want) <= TOLERANCE) for value in range(256)) for want in rgb]
    hits = zip(*(pixels[channel::3].translate(table) for channel, table in enumerate(near)))
    return sum(1 for hit in hits if hit == (1, 1, 1)) / (width * height)


def shows(picture):
    """What a picture shows: "locked", "open" (this test's window) or "black" (neither)."""
    if share(picture, LOCKED) >= LOCKED_SHARE:
        return "locked"
    return "open" if share(picture, OPEN) >= OPEN_SHARE else "black"


class Screen:
    """A labwc without a monitor, in a folder of its own, with one bright window on it."""

    def __init__(self, disp, folder):
        self.disp, self.folder = disp, folder
        config = os.path.join(folder, "labwc")
        os.makedirs(config)
        with open(os.path.join(config, "rc.xml"), "w") as f:
            f.write('<?xml version="1.0"?>\n<labwc_config/>\n')
        with open(os.path.join(folder, "log"), "w") as log:
            self.labwc = subprocess.Popen(
                ["/usr/bin/labwc", "--config-dir", config], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                env={"PATH": "/usr/bin:/bin", "HOME": folder, "XDG_RUNTIME_DIR": folder, "WLR_BACKENDS": "headless",
                     "WLR_LIBINPUT_NO_DEVICES": "1", "WLR_RENDERER": "pixman", "LANG": "C.UTF-8"})
        self.env = {"PATH": "/usr/bin:/bin", "HOME": folder, "XDG_RUNTIME_DIR": folder, "LANG": "C.UTF-8",
                    "LABWC_PID": str(self.labwc.pid), "ONEMIND_SCREEN_READY": os.path.join(folder, "screen-ready")}
        os.environ["XDG_RUNTIME_DIR"] = folder   # boot-open reads the session's folder from its own environment
        self.env["WAYLAND_DISPLAY"] = self.until(self.socket, 60, "labwc made no Wayland socket")
        self.window = subprocess.Popen(WINDOW, env=self.env, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def socket(self):
        return next((n for n in sorted(os.listdir(self.folder)) if n.startswith("wayland-") and not n.endswith(".lock")), None)

    @staticmethod
    def until(what, seconds, problem):
        end = time.monotonic() + seconds
        while True:
            got = what()
            if got:
                return got
            if time.monotonic() > end:
                raise RuntimeError(problem)
            time.sleep(0.05)

    def look(self):
        got = subprocess.run(["/usr/bin/grim", "-t", "ppm", "-"], env=self.env, capture_output=True, timeout=60)
        if got.returncode:
            raise RuntimeError("no picture: " + got.stderr.decode("utf-8", "replace").strip()[-200:])
        return shows(got.stdout)

    def comes_to_show(self, want, seconds):
        """The picture once it shows `want`, or the last one after `seconds`."""
        end = time.monotonic() + seconds
        while True:
            seen = self.look()
            if seen == want or time.monotonic() > end:
                return seen
            time.sleep(0.05)

    def lock(self):
        return self.disp.boot_lock(dict(self.env), is_configured=lambda: True)

    def lift(self):
        return self.disp.boot_open(post=lambda path, body: (200, {"lock_screen": False}), is_configured=lambda: True)

    def helper(self, window):
        """The password helper of the lock's window: its child of the same name."""
        for pid in self.disp.own_swaylocks():
            with open(f"/proc/{pid}/stat") as f:
                if int(f.read().rpartition(")")[2].split()[1]) == window:
                    return pid
        raise RuntimeError("the lock's window has no password helper")


def rounds(screen, count, result):
    for n in range(1, count + 1):
        code = screen.lock()
        if code == 0:
            screen.look()   # thrown away: it can still be the last frame from before the lock (section 71, amendment)
        locked = screen.look() if code == 0 else f"boot-lock ended with {code}"
        lifted = screen.lift() if code == 0 else False
        opened = screen.comes_to_show("open", OPENS_WITHIN)
        result["rounds"] = n
        if locked != "locked" or not lifted or opened != "open":
            result["bad"].append({"round": n, "locked": locked, "lifted": lifted, "then": opened})
            screen.lock()   # a new lock takes over a screen that stayed shut, so the next round starts clean
            screen.lift()


def killed(screen, which):
    """Kill the window or its helper by hand: the screen is locked again by a new window, which can be lifted."""
    if screen.lock() != 0:
        return {"locked": False}
    old = screen.disp.lock_window()[0]
    os.kill(old if which == "window" else screen.helper(old), signal.SIGKILL)
    found = []

    def fresh():
        found[:] = screen.disp.lock_window()
        return bool(found) and found[0] != old
    try:
        screen.until(fresh, LOCKS_AGAIN_WITHIN, "no new window")
    except RuntimeError as exc:
        return {"locked": str(exc)}
    again = screen.comes_to_show("locked", LOCKS_AGAIN_WITHIN)
    return {"locked": again, "lifted": screen.lift(), "then": screen.comes_to_show("open", OPENS_WITHIN)}


def judge(result, count):
    """F91's checks (a pure function: test/unit tests it)."""
    good = {"locked": "locked", "lifted": True, "then": "open"}
    whole = result.get("rounds") == count and result.get("problem") is None
    return {"a_b_no_black_picture": whole and result.get("bad") == [],
            "c_window_killed": result.get("window") == good, "d_helper_killed": result.get("helper") == good}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--display", default="/usr/lib/onemind/onemind_display.py")
    ap.add_argument("--rounds", type=int, default=100)
    ap.add_argument("--busy", type=int, default=2, help="busy processes per processor")
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location("onemind_display", a.display)
    disp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(disp)
    result = {"rounds": 0, "bad": [], "problem": None}
    began, screen, load = time.monotonic(), None, []
    with tempfile.TemporaryDirectory(prefix="lock-rounds-") as folder:
        try:
            screen = Screen(disp, folder)
            if screen.comes_to_show("open", 60) != "open":
                raise RuntimeError("the test's own window never showed")
            load = [subprocess.Popen([sys.executable, "-I", "-c", "while True: pass"])
                    for _ in range(a.busy * (os.cpu_count() or 1))]
            rounds(screen, a.rounds, result)
            for which in ("window", "helper"):
                result[which] = killed(screen, which)
        except Exception as exc:  # noqa: BLE001  (said in the result, which then fails)
            result["problem"] = f"{type(exc).__name__}: {exc}"
        finally:
            for child in [*load, *((screen.window, screen.labwc) if screen else ())]:
                child.kill()
                child.wait()
            time.sleep(1)   # the lock's keeper sees that its compositor is gone
    result["seconds"] = round(time.monotonic() - began)
    checks = judge(result, a.rounds)
    print("LOCK_ROUNDS=" + json.dumps({"checks": checks, **result}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
