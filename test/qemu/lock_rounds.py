#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""F91 (CRITERIA-FIRSTBOOT.md section 71, WO-101): lift the screen's lock again and again on a busy machine, with the
machine's own labwc and swaylock, and look at the picture each time. One black picture fails it.

It runs on the image (firstboot.py sends it into the VM) and on any Debian 13 machine with labwc, swaylock, grim and
foot; it needs no screen, no hub and no root, and writes only in the folder it makes:

  python3 -I lock_rounds.py [--rounds 100] [--busy 2] [--display /usr/lib/onemind/onemind_display.py]

The lock is started and lifted by onemind_display.py's own boot_lock and boot_open. Only the two answers they ask for
are given here: the box has a role, and nobody has a password yet. The last line is the result, as JSON.

Since WO-72 (section 72) the lock's first window is the sign-in screen, and swaylock is its fallback. F91 keeps testing
swaylock: it starts the image's own keeper without the sign-in screen (`--keeper-of-swaylock`, run by this file for
itself). F94 is `--sign-in --rounds 30`: the keeper as it is, the sign-in screen's picture, and its three deaths."""
import argparse, importlib.util, json, os, signal, subprocess, sys, tempfile, time

LOCKED, OPEN = (0x0B, 0x0F, 0x14), (0x20, 0xC0, 0xA0)   # swaylock's colour in onemind_display.py; this test's window
LOCKED_SHARE, OPEN_SHARE, TOLERANCE = 0.98, 0.5, 3
SIGN_IN, SIGN_IN_SHARE, SIGN_IN_NAME = (0x0D, 0x0E, 0x10), 0.80, "onemind-sign-in"   # its background and process name
SWAYLOCK_WITHIN, LEAST_PICTURES, GONE_WITHIN = 60.0, 10, 5.0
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


def shows_sign_in(picture):
    """As shows(), for the sign-in screen: "locked" is mostly its background, without one pixel of the test's window."""
    window = share(picture, OPEN)
    if not window and share(picture, SIGN_IN) >= SIGN_IN_SHARE:
        return "locked"
    return "open" if window >= OPEN_SHARE else "black"


class Screen:
    """A labwc without a monitor, in a folder of its own, with one bright window on it."""

    def __init__(self, disp, folder, tell=shows):
        self.disp, self.folder, self.tell = disp, folder, tell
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

    def picture(self):
        got = subprocess.run(["/usr/bin/grim", "-t", "ppm", "-"], env=self.env, capture_output=True, timeout=60)
        if got.returncode:
            raise RuntimeError("no picture: " + got.stderr.decode("utf-8", "replace").strip()[-200:])
        return got.stdout

    def look(self):
        return self.tell(self.picture())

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

    def sign_in(self):
        """The process number of the sign-in screen that the keeper wrote down, or None. It never waits for the next one."""
        try:
            entry = self.disp.read_note(self.env)["window"]
            return entry[0] if self.disp.still_runs(entry, names=(SIGN_IN_NAME,)) else None
        except self.disp.NO_NOTE:
            return None

    def noted(self):
        """[pid, start time] of the lock's window and of its keeper, as the session's note has them now; None without one."""
        try:
            note = self.disp.read_note(self.env)
            return [note["window"], note["keeper"]]
        except self.disp.NO_NOTE:
            return None

    def gone(self, noted, seconds=GONE_WITHIN):
        """True once none of these processes runs, whatever its name is. False without a note: nothing is known then."""
        if not noted:
            return False
        end = time.monotonic() + seconds
        while any(self.disp.still_runs(entry) for entry in noted):
            if time.monotonic() > end:
                return False
            time.sleep(0.05)
        return True

    def helper(self, window):
        """The password helper of the lock's window: its child of the same name."""
        for pid in self.disp.own_swaylocks():
            with open(f"/proc/{pid}/stat") as f:
                if int(f.read().rpartition(")")[2].split()[1]) == window:
                    return pid
        raise RuntimeError("the lock's window has no password helper")


def rounds(screen, count, result, window=None):
    """window: also needed in every round, when given: it answers with the sign-in screen's process number (F94).
    Then the lock's window and its keeper must also be gone after each lift (section 72, amendment)."""
    for n in range(1, count + 1):
        code = screen.lock()
        if code == 0:
            screen.look()   # thrown away: it can still be the last frame from before the lock (section 71, amendment)
        locked = screen.look() if code == 0 else f"boot-lock ended with {code}"
        if locked == "locked" and window and not window():
            locked = "locked by another program"
        noted = screen.noted() if window else None
        lifted = screen.lift() if code == 0 else False
        opened = screen.comes_to_show("open", OPENS_WITHIN)
        more = {"gone": screen.gone(noted)} if window else {}
        result["rounds"] = n
        if locked != "locked" or not lifted or opened != "open" or not all(more.values()):
            result["bad"].append({"round": n, "locked": locked, "lifted": lifted, "then": opened, **more})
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


def three_deaths(screen, kill=os.kill, now=time.monotonic):
    """F94 (c) and (d): kill the sign-in screen three times, each time as soon as a new one is up, and look all the while."""
    if screen.lock() != 0:
        return {"locked": False}
    screen.look()               # thrown away, as in every round
    killed, third, seen = [], None, {"pictures": 0, "window_seen": 0, "swaylock_after": None}
    end = now() + 180
    while now() < end:
        up = screen.sign_in() if len(killed) < 3 else None
        if up and up not in killed:
            kill(up, signal.SIGKILL)
            killed.append(up)
            if len(killed) == 3:
                third = now()
                end = third + SWAYLOCK_WITHIN
        if not killed:
            continue
        picture = screen.picture()
        seen["pictures"] += 1
        seen["window_seen"] += share(picture, OPEN) > 0
        if third is not None and share(picture, LOCKED) >= LOCKED_SHARE:
            seen["swaylock_after"] = round(now() - third, 1)
            break
    noted = screen.noted()
    return {"locked": True, "killed": len(killed), **seen, "lifted": screen.lift(),
            "then": screen.comes_to_show("open", OPENS_WITHIN), "gone": screen.gone(noted)}


def judge_sign_in(result, count):
    """F94's checks (a pure function: test/unit tests it)."""
    whole = result.get("rounds") == count and result.get("problem") is None and isinstance(result.get("bad"), list)
    bad, deaths = result.get("bad") or [], result.get("deaths") or {}
    after = deaths.get("swaylock_after")
    return {"a_locked_by_the_sign_in_screen": whole and all(b.get("locked") == "locked" for b in bad),
            "b_every_lift_shows_the_window": whole and all(b.get("lifted") is True and b.get("then") == "open"
                                                           and b.get("gone") is True for b in bad),
            "c_three_deaths_show_nothing": (deaths.get("locked") is True and deaths.get("killed") == 3
                                            and deaths.get("pictures", 0) >= LEAST_PICTURES and deaths.get("window_seen") == 0
                                            and after is not None and after <= SWAYLOCK_WITHIN),
            "d_then_it_opens": deaths.get("lifted") is True and deaths.get("then") == "open" and deaths.get("gone") is True}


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
    ap.add_argument("--sign-in", action="store_true", help="F94: the sign-in screen instead of swaylock")
    ap.add_argument("--keeper-of-swaylock", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location("onemind_display", a.display)
    disp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(disp)
    if a.keeper_of_swaylock:
        return disp.lock_keeper(dict(os.environ), disp.say_locked)
    if not a.sign_in:
        disp.KEEPER = [sys.executable, "-I", os.path.abspath(__file__), "--display", a.display, "--keeper-of-swaylock"]
    result = {"rounds": 0, "bad": [], "problem": None}
    began, screen, load = time.monotonic(), None, []
    with tempfile.TemporaryDirectory(prefix="lock-rounds-") as folder:
        try:
            screen = Screen(disp, folder, shows_sign_in if a.sign_in else shows)
            if screen.comes_to_show("open", 60) != "open":
                raise RuntimeError("the test's own window never showed")
            load = [subprocess.Popen([sys.executable, "-I", "-c", "while True: pass"])
                    for _ in range(a.busy * (os.cpu_count() or 1))]
            if a.sign_in:
                rounds(screen, a.rounds, result, window=screen.sign_in)
                result["deaths"] = three_deaths(screen)
            else:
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
    checks = (judge_sign_in if a.sign_in else judge)(result, a.rounds)
    print("LOCK_ROUNDS=" + json.dumps({"checks": checks, **result}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
