#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery, the bar of the box's own screen (F99). Criteria: test/qemu/CRITERIA-FIRSTBOOT.md section 78
(pre-registered; never edited to make a result pass).

firstboot.py --desktop calls run() after F96, on the same boot. The judges and the picture's measures are pure functions:
test/unit/test_qemu_screenbar.py. A press is written into the bar's own pipe, the same word a click in the bar writes."""
import json, os, re, time, types

BAR = 36                                                   # rows; "height" in onemind.conf (test/unit holds the two equal)
STOP_RED, RED_WITHIN, RED_WIDE = (0xCC, 0x1F, 0x2B), 24, 28
MARK, JOIN, NEAR = 30, 6, 200                              # a mark differs by more than MARK; gaps of JOIN belong to it
BRIGHT, BRIGHT_MOST = 176, 40
PANELS = ("onemind", "space", "app-notes", "health", "network", "sound", "controls", "stop", "notifications")
WORDS = ("space", "app", "notes", "health", "stop", "clock", "count")


def runs(columns, join=1):
    """The first and last of each run in a sorted list of numbers; numbers at most `join` apart belong together."""
    out = []
    for x in columns:
        if out and x - out[-1][1] <= join:
            out[-1][1] = x
        else:
            out.append([x, x])
    return out


def bar_measures(width, height, pixels):
    """What F99 (c) and (d) read from a picture of the desktop: the red blocks and the marks of the bar, and what stands
    in the rows right under it."""
    def at(x, y):
        i = 3 * (width * y + x)
        return pixels[i:i + 3]

    def red_blocks(top, bottom):
        found = set()
        for y in range(top, bottom):
            red = [x for x in range(width) if all(abs(at(x, y)[k] - STOP_RED[k]) <= RED_WITHIN for k in range(3))]
            found.update(x for a, b in runs(red) if b - a + 1 >= RED_WIDE for x in range(a, b + 1))
        return runs(sorted(found))
    own = [at(width // 2, y) for y in range(BAR)]          # nothing stands in the middle of the bar
    marks = runs([x for x in range(width) if any(abs(at(x, y)[k] - own[y][k]) > MARK for y in range(6, 30) for k in range(3))], JOIN)
    under = pixels[3 * width * BAR:3 * width * 80]
    return {"size": [width, height], "stop": red_blocks(6, 30), "marks": marks, "under_red": red_blocks(BAR, 80),
            "under_bright": sum(1 for i in range(0, len(under), 3) if min(under[i:i + 3]) >= BRIGHT)}


def every_item(seen, battery):
    """F99 (c)."""
    if len(seen.get("stop") or []) != 1:
        return False
    left, right = seen["stop"][0]
    box = [m for m in seen["marks"] if m[1] < left and m[0] >= left - NEAR]
    return (len(box) == (6 if battery else 5) and sum(1 for m in seen["marks"] if m[1] < NEAR) >= 2
            and any(m[0] > right for m in seen["marks"]))


def says(words, name):
    """(text, classes) of one item as the bar's own file has it, or (None, []) when it cannot be read."""
    try:
        line = json.loads((words or {}).get(name) or "")
        return line["text"].strip() if name != "notes" else line["text"], list(line["class"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return None, []


def from_the_page(words):
    """F99 (b)."""
    return (says(words, "space")[0] not in (None, "", "OneMind") and says(words, "notes")[0] not in (None, "")
            and says(words, "health")[0] is not None and "unknown" not in says(words, "health")[1]
            and "STOP" in (says(words, "stop")[0] or "") and bool(says(words, "clock")[0]))


def nothing_said(words):
    """F99 (f): what the bar shows when no page may speak."""
    return (says(words, "space")[0] == "OneMind" and says(words, "notes")[0] == "" and says(words, "count")[0] == ""
            and "unknown" in says(words, "health")[1])


def f99_judge(fb, facts, seen, lock, menu_lock, out_lock):
    """F99's checks. facts: the guest's own; seen: bar_measures of the desktop; the three locks: firstboot's locked_state."""
    pressed = facts.get("pressed") or {}
    held = facts.get("held") or {}
    return {
        "a_one_bar": facts.get("bars") == 1 and facts.get("helpers") == 1,
        "b_the_page_speaks": from_the_page(facts.get("words")),
        "c_every_item": every_item(seen or {}, facts.get("battery") is True),
        "d_no_second_bar_and_no_loose_button": bool(seen) and seen["under_red"] == [] and seen["under_bright"] < BRIGHT_MOST,
        "e_each_opens_its_panel": (all(pressed.get(name) == [1, 0, True] for name in PANELS) and facts.get("moved") == 1
                                   and says({"app": facts.get("app")}, "app")[0] == "Terminal"),
        "f_a_lock_ends_it": (held.get("before") == 1 and held.get("rc") == 0 and held.get("panels") == 0
                             and nothing_said(held.get("words")) and held.get("pressed_at_the_lock") == 0
                             and fb.is_locked(lock) and facts.get("after_password") == [0, 0]),
        "g_lock_from_the_menu": facts.get("menu_opened") == 1 and fb.is_locked(menu_lock) and facts.get("menu_left") == 0,
        "h_sign_out_from_the_menu": facts.get("seat_after") == "gone" and fb.is_locked(out_lock)}


SETUP = r"""
import json, subprocess
GW, PASSWORD = "http://127.0.0.1:8080", typed_secret()
AS_SCREEN = ["setpriv", "--reuid=onemind-kiosk", "--regid=onemind-kiosk", "--clear-groups"]
def curl(method, path, body=None, token=None):
    # The body and the token go to curl on its standard input, never on its command line.
    private = [("data", json.dumps(body))] if body is not None else []
    private += [("header", "Authorization: Bearer " + token)] if token else []
    told = "".join(f"{k} = {json.dumps(v)}\n" for k, v in private).encode()
    out = subprocess.run(AS_SCREEN + ["curl", "-s", "-o", "-", "-w", "\n%{http_code}", "-X", method, "-H", "Content-Type: application/json",
                         "--config", "-", GW + path], input=told, capture_output=True, timeout=30).stdout.decode("utf-8", "replace")
    text, _, code = out.rpartition("\n")
    try:
        return int(code), json.loads(text or "{}")
    except ValueError:
        return int(code) if code.isdigit() else 0, {}
login, made = curl("POST", "/v1/auth/login", {"username": "f81owner", "password": PASSWORD, "client": "cli"})
token = made.get("access_token") if isinstance(made, dict) else None
saved = out = 0
if token:
    saved, _ = curl("PUT", "/v1/onboarding/settings", {"box_name": "f99", "time_zone": "UTC", "backup_choice": "later"}, token)
    out, _ = curl("POST", "/v1/auth/logout", {}, token)
print("F99PRE " + json.dumps({"login": login, "saved": saved, "logout": out}), flush=True)
"""
AGAIN = r"""
old=$(pgrep -u $u -x labwc | head -n1)
systemctl start --no-block onemind-kiosk-apply.service
wait_for '[ -n "$(pgrep -u $u -x labwc)" ] && ! pgrep -u $u -x labwc | grep -qx "$old"' 90
wait_for any_lock 60
sleep 3
ok AGAIN "$(any_lock | wc -l)"
"""

# In the guest, as root. Every question goes to the image's own programs, as the screen's account.
GUEST = "WORDS = " + repr(WORDS) + "\nPANELS = " + repr(PANELS) + r"""
import glob, json, os, pwd, re, subprocess, sys, time
uid = pwd.getpwnam("onemind-kiosk").pw_uid
rt = f"/run/user/{uid}"
here = rt + "/onemind-bar/"
def session():
    w = sorted(n for n in os.listdir(rt) if re.fullmatch(r"wayland-\d+", n))
    return ["setpriv", "--reuid=onemind-kiosk", "--regid=onemind-kiosk", "--clear-groups", "env", "XDG_RUNTIME_DIR=" + rt,
            "WAYLAND_DISPLAY=" + (w[0] if w else "none"), "HOME=/home/onemind-kiosk"]
def ask(*argv):
    return subprocess.run([*session(), *argv], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
def panels():
    listed = ask("wlrctl", "toplevel", "list")
    if listed.returncode:
        return -1
    return sum(1 for line in listed.stdout.splitlines() if re.search(r": (OneMind panel|about:blank#onemind-panel-)", line))
def own_windows():           # STOP and the control centre have a window of their own for a page that hangs
    return sum(1 for line in ask("wlrctl", "toplevel", "list").stdout.splitlines() if "__desktop-stop-" in line or "__desktop-panel-" in line)
def press(name):
    # Without a reader the write would wait for ever: main has no such pipe.
    try:
        pipe = os.open(here + "press", os.O_WRONLY | os.O_NONBLOCK)
    except OSError:
        return
    os.write(pipe, name.encode() + b"\n")
    os.close(pipe)
def until(good, seconds):
    end, got = time.monotonic() + seconds, None
    while True:
        got = good()
        if got or time.monotonic() >= end:
            return got
        time.sleep(0.1)
def settled(count, seconds=5):
    until(lambda: panels() == count, seconds)
    time.sleep(0.4)          # a second one would be here by now
    return panels()
def words():
    out = {}
    for name in WORDS:
        try:
            with open(here + name) as f:
                out[name] = f.read().strip()
        except OSError:
            out[name] = None
    return out
def running(program):
    out = subprocess.run(["pgrep", "-u", "onemind-kiosk", "-f", program], capture_output=True, text=True).stdout.split()
    return len(out)
def front(app_id):
    return ask("wlrctl", "toplevel", "find", "app_id:" + app_id, "state:active").returncode == 0
def tell(**facts):
    print("F99FACTS " + json.dumps(facts), flush=True)
"""
LOOK = GUEST + r"""
def speaks():
    got = words()
    return got["space"] and '"OneMind"' not in got["space"] and '"text": ""' not in got["space"] and "unknown" not in (got["health"] or "unknown")
until(speaks, 40)
time.sleep(3)
ask("wlrctl", "pointer", "move", "-9000", "9000")
battery = any(open(p).read().strip() == "Battery" for p in glob.glob("/sys/class/power_supply/*/type"))
tell(words=words(), bars=running("^/usr/bin/waybar "), helpers=running("/usr/lib/onemind/onemind-bar$"), battery=battery)
"""
PRESS = GUEST + r"""
ask("wlrctl", "toplevel", "maximize", "app_id:foot")
ask("wlrctl", "toplevel", "focus", "app_id:foot")
time.sleep(1)
pressed = {}
for name in PANELS:
    press(name); opened = settled(1)
    press(name); left = settled(0)
    pressed[name] = [opened, left, bool(until(lambda: front("foot"), 3))]
app = words()["app"]
press("controls"); settled(1); press("stop"); time.sleep(1.5)
moved = settled(1)
press("stop"); settled(0)
tell(pressed=pressed, moved=moved, app=app)
"""
HOLD = GUEST + r"""
press("controls"); before = settled(1)
# The lock's keeper stays, and would hold a pipe of ours open.
rc = subprocess.run([*session(), "/usr/lib/onemind/onemind-display", "lock"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, timeout=30).returncode
until(lambda: panels() == 0 and '"OneMind"' in (words()["space"] or ""), 5)
now, said = panels(), words()
press("stop"); time.sleep(4)
tell(held={"before": before, "rc": rc, "panels": now, "words": said, "pressed_at_the_lock": panels() + own_windows()})
"""
AFTER = GUEST + r"""
tell(after_password=[panels(), own_windows()])
"""
MENU = GUEST + r"""
if sys.argv[1:]:
    ask("wlrctl", "toplevel", "close", "app_id:foot")
    until(lambda: not running("^/usr/bin/foot"), 10)
    time.sleep(1)
    press("onemind")
    time.sleep(1.5)          # with OneMind itself in front the menu stands in the page: what it does is the proof
else:
    press("onemind")
    tell(menu_opened=settled(1))
"""


def run(vm, work, owner, record, harness):
    """F99, on the boot F96 leaves. harness: firstboot.py's globals()."""
    fb, facts, seen, locks = types.SimpleNamespace(**harness), {}, {}, [None, None, None]

    def guest(script, *args, seconds=120):
        fb.send_file(vm, "/run/f99-step.py", script.strip() + "\n")
        _, out = vm.run(f"{fb.PY} -I /run/f99-step.py {' '.join(args)}", seconds)
        for line in re.findall(r"^F99FACTS (\{.*\})\s*$", out, re.M):
            facts.update(json.loads(line))

    def password():
        fb.f8x_type(vm, "+secret", "+enter")
        return fb.probe_facts(fb.run_probe(vm, fb.F8X_OPEN, timeout=60), ("LEFT",)).get("LEFT")

    try:
        vm.mark("F99 the box's screen has one bar, OneMind's, and each item opens its panel over a program")
        if not owner:
            raise RuntimeError("harness precondition not met: F81 made no owner with a password on this disk")
        fb.send_file(vm, "/run/f99-setup.py", fb.F8X_ASK.strip() + "\n" + SETUP.strip() + "\n")
        _, out = fb.run_with_secret(vm, f"{fb.PY} -I /run/f99-setup.py", vm.owner_password, 90)
        found = re.findall(r"^F99PRE (\{.*\})\s*$", out, re.M)
        pre = json.loads(found[-1]) if found else {}
        fb.send_file(vm, "/run/f8x-type.py", fb.F8X_TYPE.strip() + "\n")
        fb.run_probe(vm, fb.SCREEN_ENV + AGAIN, timeout=200)
        if pre.get("saved") != 200 or not fb.is_locked(fb.locked_state(vm, work, "f99-start")):
            raise RuntimeError(f"harness precondition not met: setup finished and the screen locked: {pre}")
        password()
        if fb.probe_facts(fb.run_probe(vm, fb.F81_NATIVE_SEAT, timeout=45), ("LIVE",)).get("LIVE") != "yes":
            raise RuntimeError("harness precondition not met: the owner's password gave no live seat")
        guest(LOOK)
        for _ in range(5):
            time.sleep(3)
            seen = bar_measures(*fb.read_ppm(fb.f8x_image(work, "f99-desktop")))
            if every_item(seen, facts.get("battery") is True) and seen["under_bright"] < BRIGHT_MOST:
                break
        fb.run_probe(vm, fb.F81_OPEN, timeout=120)      # the terminal, as F81 opens it
        guest(PRESS, seconds=240)
        guest(HOLD)
        locks[0] = fb.locked_state(vm, work, "f99-locked-over-a-panel")
        password()
        time.sleep(5)
        guest(AFTER)
        guest(MENU)
        fb.f8x_type(vm, "+end", "+up", "+enter")
        fb.run_probe(vm, fb.SCREEN_ENV + "wait_for any_lock 15\nsleep 3\n", timeout=60)
        locks[1] = fb.locked_state(vm, work, "f99-locked-from-the-menu")
        left = password()
        facts["menu_left"] = int(left) if (left or "").isdigit() else None
        time.sleep(3)
        guest(MENU, "alone")
        fb.f8x_type(vm, "+end", "+enter")
        facts["seat_after"] = fb.probe_facts(fb.run_probe(vm, fb.F81_NATIVE_SEAT.replace("wait_for live_owner 30\n", GONE), timeout=60),
                                             ("SEAT",)).get("SEAT")
        locks[2] = fb.locked_state(vm, work, "f99-signed-out")
        checks = f99_judge(fb, facts, seen, *locks)
        record("F99", all(checks.values()), f"checks={checks} facts={facts} picture={seen} locks={locks}")
    except Exception as exc:  # noqa: BLE001
        record("F99", False, f"{exc} facts={facts} picture={seen} locks={locks}")


GONE = 'wait_for "! live_owner" 30\nlive_owner && ok SEAT live || ok SEAT gone\nwait_for any_lock 20\nsleep 3\n'
