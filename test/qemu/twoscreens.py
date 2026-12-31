#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery, two screens at the lock (F97) and a lock that fails once (F98). Criteria:
test/qemu/CRITERIA-TWO-SCREENS.md (pre-registered; never edited to make a result pass).

firstboot.py --desktop calls run() last, on the disk its other checks used. The guest starts once more with one display
device that has two heads. QEMU connects only the first by itself; plug_in() connects the second. Every picture is a
screendump of one head, and it counts only when it matches what the compositor shows on that output at that moment, so a
missing, unused, blank, old or doubled picture fails. The judges are pure functions: test/unit/test_qemu_twoscreens.py."""
import base64, inspect, json, os, re, socket, struct, time, types

DEVICE, MODES = "screens", ((1280, 800), (1024, 768))
DISPLAY = f"virtio-vga,id={DEVICE},max_outputs={len(MODES)},xres={MODES[0][0]},yres={MODES[0][1]}"
COLUMNS, ROWS = 32, 20
SAME_FIELD, SAME_SHARE, BLANK_SHARE, TRIES = 8, 0.98, 0.999, 6
WINDOW, WINDOW_SHARE, OPEN_TRIES = ((0xD0, 0x60, 0x20), (0x20, 0x60, 0xD0)), 0.4, 20   # section 5
SUMMARY, BODY = "Screen lock could not be confirmed", "Try Lock again."
NOTICE_BORDER, NOTICE_GROUND, NOTICE_TEXT = (0x4C, 0xAD, 0x98), (0x15, 0x25, 0x2C), (0xEA, 0xF5, 0xF3)   # mako/onemind.conf


def fields(width, height, pixels):
    """The picture averaged over COLUMNS by ROWS fields, 3 bytes each (every second line). Runs in the guest too."""
    out = bytearray()
    for r in range(ROWS):
        lines = [pixels[3 * width * y:3 * width * (y + 1)] for y in range(r * height // ROWS, (r + 1) * height // ROWS, 2)]
        for c in range(COLUMNS):
            a, b = 3 * (c * width // COLUMNS), 3 * ((c + 1) * width // COLUMNS)
            out += bytes(sum(sum(line[a + k:b:3]) for line in lines) // (len(lines) * (b - a) // 3) for k in range(3))
    return bytes(out)


def alike(one, two):
    """The share of fields that are the same within SAME_FIELD in every channel; 0.0 when either is not a whole picture."""
    size = 3 * COLUMNS * ROWS
    if len(one or b"") != size or len(two or b"") != size:
        return 0.0
    return sum(all(abs(one[i + k] - two[i + k]) <= SAME_FIELD for k in range(3)) for i in range(0, size, 3)) / (size // 3)


# In the guest, as root: the outputs, and the compositor's own picture of each. Each grim asks labwc for a new frame, and
# virtio copies a frame to QEMU only when it is shown, so a few in a row also bring QEMU's copy up to date.
LOOK = f"COLUMNS, ROWS = {COLUMNS}, {ROWS}\n" + inspect.getsource(fields) + r"""
import base64, json, pwd, os, re, subprocess
uid = pwd.getpwnam("onemind-kiosk").pw_uid
rt = f"/run/user/{uid}"
w = sorted(n for n in os.listdir(rt) if re.fullmatch(r"wayland-\d+", n))[0]
def ask(*argv):
    r = subprocess.run(["setpriv", "--reuid=onemind-kiosk", "--regid=onemind-kiosk", "--clear-groups", "env",
                        "XDG_RUNTIME_DIR=" + rt, "WAYLAND_DISPLAY=" + w, *argv], stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    return r.stdout if r.returncode == 0 else b""
seen = {}
for o in json.loads(ask("/usr/bin/wlr-randr", "--json") or b"[]"):
    mode = next((m for m in o.get("modes") or [] if m.get("current")), {})
    seen[o["name"]] = {"enabled": bool(o.get("enabled")), "size": [mode.get("width"), mode.get("height")]}
    if o.get("enabled"):
        for _ in range(4):
            picture = ask("/usr/bin/grim", "-t", "ppm", "-o", o["name"], "-")
        head = re.match(rb"P6\n(\d+) (\d+)\n255\n", picture)
        if head:
            seen[o["name"]]["view"] = base64.b64encode(fields(int(head[1]), int(head[2]), picture[head.end():])).decode()
print("LOOK=" + json.dumps(seen), flush=True)
"""


# In the guest, as the desktop's user (section 5): the desktop has no wallpaper, so an open second screen is one colour until
# a window is on it. This one fills the second screen, says its process number once a frame is painted, and stays until it is
# ended. GTK's own style paints it: the image has no cairo binding for Python, so a "draw" handler cannot run (section 6).
SHOW = f"SIZE, COLOURS = {MODES[1]}, {WINDOW}\n" + r"""
import os, sys, gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk
display = Gdk.Display.get_default()
sizes = [(g.width, g.height) for g in (display.get_monitor(n).get_geometry() for n in range(display.get_n_monitors()))]
if SIZE not in sizes:
    sys.exit(f"no second screen: {sizes}")
style = Gtk.CssProvider()
style.load_from_data("".join("#half%d { background: rgb(%d, %d, %d); }" % (n, *c) for n, c in enumerate(COLOURS)).encode())
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style, Gtk.STYLE_PROVIDER_PRIORITY_USER)
window, halves = Gtk.Window(title="F97"), Gtk.Box(homogeneous=True)
for n in range(len(COLOURS)):
    halves.pack_start(Gtk.EventBox(name="half%d" % n), True, True, 0)
window.add(halves)
window.fullscreen_on_monitor(Gdk.Screen.get_default(), sizes.index(SIZE))
window.connect("destroy", Gtk.main_quit)
said = []
def painted(_clock):
    if not said:
        said.append(print("WINDOW=" + str(os.getpid()), flush=True))
window.connect("map", lambda w: w.get_frame_clock().connect("after-paint", painted))
window.show_all()
Gtk.main()
"""
OPEN_WINDOW = r"""
in_session GDK_BACKEND=wayland setsid /usr/bin/python3 -I /run/f97-window.py >/run/f97-window.out 2>&1 </dev/null &
wait_for "grep -q ^WINDOW= /run/f97-window.out" 30
ok SHOWN "$(sed -n 's/^WINDOW=//p' /run/f97-window.out | head -n1)"
"""
WINDOW_SAID = r"""
ok SAID "$(tail -c 1500 /run/f97-window.out 2>&1 | tr -c '[:print:]' ' ')"
"""
# Section 6: F82 leaves a one-minute idle lock on this disk. The gateway's two files are changed in place (same owner and
# mode); the session starts its idle timer again when they change. IDLE is the time the running timer has.
IDLE_MINUTES = 60
IDLE_LONG = r"""
d=/data/onemind/display; k=/run/f97-display
[ -e $k ] || { mkdir $k; for f in settings.json swayidle.conf; do [ ! -e $d/$f ] || cp -p $d/$f $k/$f; done; }
[ -e $k/swayidle.conf ] && [ -e $k/settings.json ] && ok KEPT yes || ok KEPT no
sed -E "s|^timeout [0-9]+ ('/usr/lib/onemind/onemind-display lock')$|timeout $((MINUTES * 60)) \1|" $k/swayidle.conf > $d/swayidle.conf
sed -E "s|(\"lock_after_minutes\": )[0-9]+|\1$MINUTES|" $k/settings.json > $d/settings.json
""".replace("$((MINUTES * 60))", str(IDLE_MINUTES * 60)).replace("$MINUTES", str(IDLE_MINUTES))
IDLE_NOW = r"""
idle() { c=$(pgrep -u $u -a -x swayidle | sed -n 's/.* -C //p'); [ "$(printf '%s\n' "$c" | grep -c .)" = 1 ] &&
  sed -nE "s|^timeout ([0-9]+) '/usr/lib/onemind/onemind-display lock'$|\1|p" "$c"; }
wait_for '[ "$(idle)" = WANTED ]' 30
ok IDLE "$(idle | tr '\n' ' ' | sed 's/ $//')"
""".replace("WANTED", str(IDLE_MINUTES * 60))
IDLE_BACK = r"""
d=/data/onemind/display; k=/run/f97-display
for f in settings.json swayidle.conf; do cat $k/$f > $d/$f; done
cmp -s $k/settings.json $d/settings.json && cmp -s $k/swayidle.conf $d/swayidle.conf && ok BACK yes || ok BACK no
sync
"""
LOCKS = r"""
ok LOCKS "$(any_lock | wc -l)"
"""
CAME_UP = "a lock came up during the look"
CLOSE_WINDOW = r"""
p=$(sed -n 's/^WINDOW=//p' /run/f97-window.out | head -n1)
[ -n "$p" ] && kill "$p"
wait_for "! kill -0 $p" 10
kill -0 "$p" 2>/dev/null && ok CLOSED no || ok CLOSED yes
"""


def exactly(conn, count):
    data = b""
    while len(data) < count:
        piece = conn.recv(count - len(data))
        if not piece:
            raise RuntimeError("QEMU's VNC server closed the connection")
        data += piece
    return data


def ask_for_size(conn, width, height):
    """RFB 3.8 on an open connection: SetDesktopSize, which QEMU hands to the display device as the size of a monitor that
    is there now. Returns when QEMU says it forwarded the request, or raises."""
    if not exactly(conn, 12).startswith(b"RFB 003."):
        raise RuntimeError("no VNC server at the display's socket")
    conn.sendall(b"RFB 003.008\n")
    if 1 not in exactly(conn, exactly(conn, 1)[0]):
        raise RuntimeError("the VNC server at the display's socket asks for a password")
    conn.sendall(b"\x01")
    if exactly(conn, 4) != bytes(4):
        raise RuntimeError("the VNC server refused the connection")
    conn.sendall(b"\x01")
    exactly(conn, struct.unpack(">20xI", exactly(conn, 24))[0])
    conn.sendall(struct.pack(">BxHi", 2, 1, -308))   # we understand ExtendedDesktopSize
    conn.sendall(struct.pack(">BxHHBxIHHHHI", 251, width, height, 1, 0, 0, 0, width, height, 0))
    while True:
        kind, count = struct.unpack(">BxH", exactly(conn, 4))
        if kind != 0:
            raise RuntimeError(f"unexpected VNC message {kind}")
        for _ in range(count):
            reason, answer, _, _, encoding = struct.unpack(">HHHHi", exactly(conn, 12))
            if encoding != -308:
                raise RuntimeError(f"unexpected VNC encoding {encoding}")
            exactly(conn, 16 * exactly(conn, 4)[0])
            if reason == 1:
                if answer != 4:   # 4: forwarded to the display device
                    raise RuntimeError(f"QEMU did not plug the second screen in (answer {answer})")
                return


def connect(path, seconds=20):
    end = time.time() + seconds
    while True:
        conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        conn.settimeout(10)
        try:
            conn.connect(path)
            return conn
        except OSError:
            conn.close()
            if time.time() > end:
                raise
            time.sleep(0.2)


def plug_in(path, size):
    """The connection stays open while the guest runs, as a viewer's does; the caller closes it."""
    conn = connect(path)
    try:
        ask_for_size(conn, *size)
    except BaseException:
        conn.close()
        raise
    return conn


def screendumps(path, images):
    """One screendump of each head, by device and head. None for a head QEMU has no picture of, else its image."""
    got = []
    with connect(path) as conn, conn.makefile("rwb") as wire:
        def ask(command):
            wire.write(json.dumps(command).encode() + b"\n")
            wire.flush()
            while True:
                line = wire.readline()
                if not line:
                    raise RuntimeError("QMP closed before replying")
                reply = json.loads(line)
                if "return" in reply or "error" in reply:
                    return "return" in reply
        wire.readline()   # the greeting
        if not ask({"execute": "qmp_capabilities"}):
            raise RuntimeError("QMP refused the connection")
        for head, image in enumerate(images):
            if os.path.lexists(image):
                os.unlink(image)
            took = ask({"execute": "screendump", "arguments": {"filename": image, "device": DEVICE, "head": head}})
            got.append(image if took and os.path.isfile(image) else None)
    return got


def spots(pixels, colour, tol=6):
    """One byte per pixel: 1 where it is within `tol` per channel of `colour` (whole planes at once: this has to be quick)."""
    planes = [int.from_bytes(pixels[k::3].translate(bytes(abs(v - colour[k]) <= tol for v in range(256))), "big") for k in range(3)]
    return (planes[0] & planes[1] & planes[2]).to_bytes(len(pixels) // 3, "big")


def notice_box(width, height, pixels):
    """The lines of text in a notice with mako's border and background, or 0 when none is drawn."""
    border, ground, text = (spots(pixels, c) for c in (NOTICE_BORDER, NOTICE_GROUND, NOTICE_TEXT))
    edges = []   # (line, first, last column) of each border-coloured stretch of 200 pixels or more
    for y in range(height):
        found = re.search(rb"\x01{200,}", border[y * width:(y + 1) * width])
        if found:
            edges.append((y, found.start(), found.end()))
    for top, left, right in edges:
        for bottom, left2, right2 in edges:
            if not 30 <= bottom - top <= 200 or abs(left - left2) > 4 or abs(right - right2) > 4:
                continue
            rows = [slice(y * width + left, y * width + right) for y in range(top + 4, bottom - 3)]
            if sum(ground[r].count(1) for r in rows) >= 0.6 * len(rows) * (right - left):
                lit = [text[r].count(1) >= 3 for r in rows]
                return sum(1 for k, on in enumerate(lit) if on and not (k and lit[k - 1]))
    return 0


def measure(fb, image, view):
    """One head's capture in numbers, or {} when there is none."""
    try:
        width, height, pixels = fb.read_ppm(image)
    except (OSError, TypeError, ValueError):
        return {}
    look = fb.sign_in_measures(image)
    return {"size": [width, height], "view": round(alike(fields(width, height, pixels), view), 4), "look": look,
            "sum": hash(pixels), "fallback": round(fb.locked_share(image), 4), "notice": notice_box(width, height, pixels),
            "window": [round(spots(pixels, colour).count(1) / (width * height), 4) for colour in WINDOW]}


def capture_problems(seen, shots):
    """Why the two captures do not count, [] when they do."""
    out = []
    for head in range(len(MODES)):
        name, shot = f"Virtual-{head + 1}", shots[head] if head < len(shots) else {}
        there = seen.get(name)
        if not there:
            out.append(f"{name}: not connected")
        elif not there.get("enabled") or not all(there.get("size") or [None]):
            out.append(f"{name}: not in use by the compositor")
        elif not shot:
            out.append(f"{name}: not captured")
        elif shot["size"] != there["size"]:
            out.append(f"{name}: the capture is {shot['size']}, the screen {there['size']}")
        elif shot["look"]["single"] > BLANK_SHARE:
            out.append(f"{name}: blank")
        elif shot["view"] < SAME_SHARE:
            out.append(f"{name}: not what the compositor shows now ({shot['view']})")
    whole = [s for s in shots if s]
    if len(whole) == 2 and (whole[0]["size"] == whole[1]["size"] or whole[0]["sum"] == whole[1]["sum"]):
        out.append("both captures are of one screen")
    return out


def is_covered(fb, shot):
    m = shot.get("look")
    return bool(m) and (m["around"] >= fb.SIGN_IN_AROUND and m["background"] >= fb.SIGN_IN_MOSTLY
                        and m["foreign"] <= fb.SIGN_IN_FOREIGN and m["red"] >= fb.SIGN_IN_RED)


def both_covered(fb, state):
    """Both captures count, both screens are covered, and the form is on exactly one of them."""
    shots = state["shots"]
    return (not state["problems"] and all(is_covered(fb, s) for s in shots)
            and sum(s["look"]["accent"] >= fb.SIGN_IN_BUTTON for s in shots) == 1)


def both_open(fb, state):
    return not state["problems"] and not any(is_covered(fb, s) or s["fallback"] >= fb.LOCKED_SHARE for s in state["shots"])


def shows_window(shot):
    """The harness's own window is what this screen shows (section 5)."""
    return min(shot.get("window") or [0]) >= WINDOW_SHARE


def lock_holds(lock):
    return bool(lock.get("SIGNIN", "").split()) and lock.get("SECOND") == "2"


def f97_judge(fb, before, lock, wrong, lock_after, left, opened):
    return {"a_two_screens_in_use": not before["problems"],
            "b_both_covered_before_sign_in": both_covered(fb, before) and lock_holds(lock),
            "c_both_covered_after_a_wrong_password": (both_covered(fb, wrong) and lock_holds(lock_after)
                                                      and lock_after.get("SIGNIN") == lock.get("SIGNIN")),
            "d_both_open_after_the_right_password": (left == "0" and both_open(fb, opened)
                                                      and shows_window(opened["shots"][1]))}


def f98_missing(facts):
    """Why F98 does not apply to this image, "" when it does. Raises when the guest did not answer."""
    if any(facts.get(key) not in ("yes", "no") for key in ("COMMAND", "NOTICE")):
        raise RuntimeError(f"the guest did not say what the image has: {facts}")
    return "; ".join(text for key, text in (("COMMAND", "the desktop has no Lock command with a notice of its own"),
                                            ("NOTICE", "mako's settings do not show that notice")) if facts[key] != "yes")


def notices(text):
    """[(app, summary, body)] of busctl's JSON answer to mako's ListNotifications, or None when it is not that."""
    try:
        return [tuple(n[k]["data"] for k in ("app-name", "summary", "body")) for n in json.loads(text)["data"][0]]
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def f98_judge(fb, before, facts, listed, drawn, after, lock):
    """drawn: the notice's lines of text on each screen, for every look within the 5 s."""
    ours = [n for n in listed or [] if n[0] == "OneMind"]
    return {"a_open_and_no_notice_before": both_open(fb, before) and not any(s["notice"] for s in before["shots"]),
            "b_the_lock_command_fails_once": (facts.get("FAILED") == "1" and facts.get("LEFT") == "0"
                                              and facts.get("STILL") == "0"),
            "c_mako_has_the_notice": ours == [("OneMind", SUMMARY, BODY)],
            "d_the_notice_is_on_a_screen": any(lines >= 2 for look in drawn for lines in look),
            "e_the_next_lock_works": facts.get("LOCKED") == "0" and lock_holds(lock) and both_covered(fb, after)}


F98_HAS = f"""
grep -qF '{SUMMARY}' /usr/lib/onemind/onemind-desktop && ok COMMAND yes || ok COMMAND no
grep -qF 'summary="{SUMMARY}"' /etc/xdg/mako/onemind.conf && ok NOTICE yes || ok NOTICE no
"""
# The helper that shows the lock ends with 1, for this one command, in a mount namespace that ends with it. The trap runs
# the ordinary Lock whatever happened before it.
F98_STEP = r"""
helper=/usr/lib/onemind/onemind_display.py; t=$(mktemp -d /run/f98.XXXXXX); chmod 755 "$t"
src=$(pgrep -u $u -x waybar | head -n1); [ -n "$src" ] || src=$(pgrep -u $u -x labwc | head -n1)
mapfile -d '' senv < /proc/$src/environ
as_seat() { setpriv --reuid=$u --regid=$u --clear-groups env -i "${senv[@]}" "$@" </dev/null 2>/dev/null; }
lock_again() { as_seat /usr/lib/onemind/onemind-desktop lock >/dev/null; ok LOCKED "$?"; rm -rf "$t"; }
trap lock_again EXIT
{ printf 'import sys\nif __name__ == "__main__" and sys.argv[1:] == ["lock-keeper"]:\n    sys.exit(1)\n'; cat $helper; } > "$t/helper.py"
chmod 644 "$t/helper.py"
unshare --mount --propagation private bash -c 'mount --bind "$1" "$2" && shift 2 && exec "$@"' - "$t/helper.py" $helper \
  setpriv --reuid=$u --regid=$u --clear-groups env -i "${senv[@]}" /usr/lib/onemind/onemind-desktop lock </dev/null >/dev/null 2>&1
ok FAILED "$?"
ok LEFT "$(any_lock | wc -l)"
echo "NOTICES=$(as_seat busctl --user --json=short call org.freedesktop.Notifications /fr/emersion/Mako fr.emersion.Mako ListNotifications)"
echo "F98-STEP-DONE"
s=$SECONDS; while [ $((SECONDS - s)) -lt 5 ]; do in_session /usr/bin/grim -t ppm - >/dev/null 2>&1; sleep 0.2; done
ok STILL "$(any_lock | wc -l)"
"""


def run(vm, work, owner, record, env, harness):
    """F97 and F98 on one more boot of the disk. vm is powered off and stays so; harness: firstboot.py's globals()."""
    fb, had = types.SimpleNamespace(**harness), list(vm.extra_args)
    qmp, vnc = (os.path.abspath(os.path.join(work, n)) for n in ("f97.qmp", "f97.vnc"))
    done, viewer, idle, output = [], None, "untouched", ""

    def ask(script, keys, seconds):
        return fb.probe_facts(fb.run_probe(vm, fb.SCREEN_ENV + script, timeout=seconds), keys)

    def captures(name):
        images = [os.path.abspath(os.path.join(work, f"{name}-screen{h + 1}.ppm")) for h in range(len(MODES))]
        return screendumps(qmp, images)

    def locks():
        """How many lock processes there are now; None when the guest did not say."""
        return ask(LOCKS, ("LOCKS",), 30).get("LOCKS")

    def state(name, tries=TRIES, is_open=False):
        """The two captures, measured, and why they do not count. The last of `tries` looks is the one judged. is_open: the
        screens should be open, so a lock that is there after the look ends it (section 6)."""
        for left in reversed(range(tries)):
            _, out = vm.run(f"{fb.PY} -I /run/f97-look.py", 120)
            found = re.findall(r"^LOOK=(\{.*\})\s*$", out, re.M)
            try:
                seen = json.loads(found[-1]) if found else {}
            except ValueError:   # a console message in the middle of the line
                seen = {}
            views = [base64.b64decode(seen.get(f"Virtual-{h + 1}", {}).pop("view", "")) for h in range(len(MODES))]
            shots = [measure(fb, image, view) for image, view in zip(captures(name), views)]
            got = {"problems": capture_problems(seen, shots), "outputs": seen, "shots": shots}
            if is_open and (now := locks()) != "0":
                got["problems"].append(f"{CAME_UP} ({now} lock processes)" if now else "the guest did not say whether it is locked")
                return got
            if not got["problems"] or not left:
                return got
            time.sleep(1)

    def put_back():
        return "restored" if ask(IDLE_BACK, ("BACK",), 30).get("BACK") == "yes" else "not restored"

    def lock():
        return fb.probe_facts(fb.run_probe(vm, fb.LOCKED_PROBE, timeout=60), ("SIGNIN", "SECOND"))

    try:
        vm.mark("F97 two screens: both covered before sign-in and after a wrong password, both open after the right one")
        if not owner:
            raise RuntimeError("harness precondition not met: F81 made no owner with a password on this disk")
        at = vm.extra_args.index(fb.DISPLAY_DEVICE)
        vm.extra_args[at] = DISPLAY
        vm.extra_args[vm.extra_args.index("-qmp") + 1] = f"unix:{qmp},server=on,wait=off"
        vm.extra_args += ["-vnc", f"unix:{vnc},display={DEVICE},head=1"]
        vm.restart("F97 the same disk, one display device with two heads")
        viewer = plug_in(vnc, MODES[1])
        vm.expect(fb.ALREADY, 900)
        vm.shell_ready()
        fb.send_file(vm, "/run/f97-look.py", LOOK)
        fb.send_file(vm, "/run/f97-window.py", SHOW)
        fb.send_file(vm, "/run/f8x-type.py", fb.F8X_TYPE.strip() + "\n")
        fb.run_probe(vm, fb.F84_BOOT, timeout=420)   # F84's own wait: the desktop, then its lock
        idle = "changed"
        kept = ask(IDLE_LONG + IDLE_NOW, ("KEPT", "IDLE"), 60)
        if kept != {"KEPT": "yes", "IDLE": str(IDLE_MINUTES * 60)}:
            raise RuntimeError(f"the idle lock could not be kept out of this boot: {kept}")
        time.sleep(3)
        before, first = state("f97-before"), lock()
        fb.f8x_type(vm, "notthepassword", "+enter")
        time.sleep(5)
        wrong, second = state("f97-wrong-password"), lock()
        fb.f8x_type(vm, "+secret", "+enter")
        left = fb.probe_facts(fb.run_probe(vm, fb.F8X_OPEN, timeout=60), ("LEFT",)).get("LEFT")
        shown = ask(OPEN_WINDOW, ("SHOWN",), 60).get("SHOWN") if left == "0" else "not tried"
        time.sleep(3)
        opened = state("f97-open", OPEN_TRIES if shown else 1, is_open=left == "0")
        output = ask(WINDOW_SAID, ("SAID",), 30).get("SAID", "")
        if not shown:
            opened["problems"].append(f"the harness's window did not come up: {output or 'it said nothing'}")
        checks = f97_judge(fb, before, first, wrong, second, left, opened)
        done.append("F97")
        record("F97", all(checks.values()), f"checks={checks} before={before} lock={first} wrong={wrong} lock_after={second} "
               f"left={left} window={shown} window_output={output!r} open={opened}")

        vm.mark("F98 a lock that fails once says so, and the next one works")
        why = f98_missing(ask(F98_HAS, ("COMMAND", "NOTICE"), 30))
        if why:
            if (idle := put_back()) != "restored":
                raise RuntimeError(f"the screen settings were not put back: {idle}")
            env.setdefault("not_applicable", {})["F98"] = why
            done.append("F98")
            print(f"===> F98: NOT APPLICABLE {why}", flush=True)
            return
        if ask(CLOSE_WINDOW, ("CLOSED",), 30).get("CLOSED") != "yes":
            raise RuntimeError("the harness's own window on the second screen did not close")
        if (now := locks()) != "0":
            raise RuntimeError(f"{CAME_UP}: {now} lock processes before the lock was made to fail")
        fb.send_file(vm, "/run/f98-step.sh", fb.SCREEN_ENV + F98_STEP)
        start, looks = vm.here(), []
        vm.send("bash /run/f98-step.sh; echo __R''C=$?__")
        vm.expect(r"F98-STEP-DONE", 60)
        end = time.time() + 5
        while time.time() < end:   # take them first, look at them when the guest is locked again
            looks.append(captures(f"f98-notice-{len(looks) + 1}"))
            time.sleep(0.5)
        vm.expect(r"__RC=\d+__", 120)
        said = vm.since(start)
        facts = fb.probe_facts(said, ("FAILED", "LEFT", "NOTICES", "STILL", "LOCKED"))
        time.sleep(3)
        after, last = state("f98-locked"), lock()
        drawn = [[notice_box(*fb.read_ppm(image)) if image else 0 for image in look] for look in looks]
        checks = f98_judge(fb, opened, facts, notices(facts.get("NOTICES", "")), drawn, after, last)
        came = "" if facts.get("STILL") in (None, "0") else f"{CAME_UP}: {facts['STILL']} lock processes "
        idle = put_back()
        done.append("F98")
        record("F98", all(checks.values()) and idle == "restored", f"{came}checks={checks} idle_setting={idle} facts={facts} lines_of_text={drawn} after={after} lock={last}")
    except Exception as exc:  # noqa: BLE001
        if "F97" not in done:
            record("F97", False, str(exc))
        if "F98" not in done:
            record("F98", False, f"not reached: {exc}" if "F97" not in done else str(exc))
    finally:
        alive = vm.proc and vm.proc.poll() is None
        if alive and idle == "changed":
            try:
                idle = put_back()
            except Exception as exc:  # noqa: BLE001
                idle = f"not restored: {exc}"
            print(f"F97 and F98: the screen settings: {idle}", flush=True)
        fb.failed_journal(vm, work, {"window's output": output} if output else {})
        if viewer:
            viewer.close()
        vm.extra_args[:] = had
        if vm.proc and vm.proc.poll() is None:
            vm.kill()
