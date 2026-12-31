# SPDX-License-Identifier: Apache-2.0
"""I17: the screen session's side of the display settings (core/onemind_core/display.py), run by onemind-display.service.

The gateway writes swayidle.conf, kanshi.conf and brightness in /data/onemind/display. This program runs as the kiosk user
next to the compositor (cage on the kiosk, labwc on the desktop): it finds the Wayland socket, publishes the monitors
(`wlr-randr --json`) for the gateway to read, starts swayidle (blank and wake through wlopm) and kanshi (monitor profiles),
sets the backlight (WO-70 below), and restarts them within seconds when the owner saves new settings. It reads
files and runs fixed programs with fixed arguments: no owner text ever reaches a shell. `shot PATH` takes a grim
screenshot of the screen, for the first-boot check.

Worklist 60, the screen lock: `lock` (swayidle's timeout and before-sleep command) shows swaylock first, at once, on any
box with a role, whatever the gateway does; it fails closed (issue #2384). Then a detached `lock-catch-up` asks the
gateway to lock the screen's sessions too (POST /v1/auth/screen/lock, loopback), retrying with backoff while the gateway
does not answer, so its lock state catches up (a new hub restarts its gateway once after its mesh setup). The one
answer that lifts that swaylock is the gateway's word that nobody has a password yet (nobody could unlock it), as
boot-open's. An owner's lock from anywhere comes the other way: the gateway writes `lock-request` and the loop shows
swaylock. `unlock` is swaylock's PAM helper (onemind-screen-unlock): it posts the typed password to
/v1/auth/screen/unlock and exits 0 only when the gateway accepted it. A box with no role yet does not lock: its setup
wizard runs on this screen.

Issue #2330, the screen starts locked: `boot-lock` runs first in the desktop session (labwc's autostart), before the
bar, the dashboard and any app. Once the box has a role it shows the same swaylock at once, without waiting for the
gateway, and the session's launchers stay shut until it is up (ONEMIND_SCREEN_READY, checked by onemind-desktop). If
swaylock cannot lock, the session ends to the safe screen. `boot-open` then asks the gateway in the background and
lifts the lock only on its word that no account has a password yet (the first owner is made on this screen, and
nobody could unlock it then). A gateway that does not answer keeps the lock; the password opens it once it is up.

WO-101, a lock that is always there and never in the way. swaylock is two processes: the window, and a helper that
checks passwords. The compositor keeps the screen black and shut when the window ends without unlocking, and it does
that when the helper is killed (swaylock 1.8.2, "Password checking subprocess crashed; exiting."). So:
- a small program, `lock-keeper`, starts swaylock as its own child, says "locked" once swaylock's --ready-fd did, and
  stays until the screen is open. It writes the window's process number and start time in the session's runtime folder;
- `boot-open` and `lock-catch-up` signal that window only, after checking that it is still the same process, and only
  when the gateway answered while that very window was up: a window that came later is asked about again. Both ask the
  gateway in one loop (`hub_says`) until it answers, however long its first start takes;
- a window that ends without unlocking is replaced by a new one, which takes over the shut screen. After RELOCKS in a
  row the session ends, and greetd shows the safe screen.
Nothing here opens the lock but swaylock's own unlock: the password, or the gateway's word that nobody has one yet.

Issue #1952, a laptop with its lid closed: the compositor keeps the closed panel on (wlroots does not read the lid), so
the desktop spans a panel nobody can see and new windows, the dashboard and its setup code first, open on it (labwc
places a window on the output under the pointer, which starts at 0,0 on the panel).

Issue #2347, the main screen (docs/learning/box-screen-design.md): `follow_screens` runs every poll, and `arrange` once
before the session's first window. It asks logind for LidClosed, picks the main screen (the owner's choice in
main-screen, an external monitor while the lid is closed, the built-in panel, the first output) and with one wlr-randr
call puts it at 0,0, so the pointer and every new window start there. In the desktop the other screens stay on to its
right and a closed lid's panel goes off (back on when the lid opens; one the owner turned off stays off). In the kiosk
only the main screen is on, because cage stretches its window over every screen. kanshi still applies the owner's saved
modes and rotations: it re-applies a profile only when the set of connected screens changes (kanshi 1.5.1
match_and_apply), so the two do not fight.

Issue #2384, the desktop's lock and idle timer run inside the session: onemind-display.service has ProtectHome=yes,
which makes /run/user inaccessible to it (systemd.exec(5); reproduced on the Latitude 5540 with systemd 257:
`systemd-run -p ProtectHome=yes ls /run/user` is refused). The greetd desktop's Wayland socket is
/run/user/965/wayland-0, so the service never saw that compositor: no swayidle, no monitor list, and no swaylock for
an owner's remote lock (the lock-request check sits behind the compositor check). The service still serves cage's
own runtime directory (/run/onemind-kiosk). The desktop runs the same loop itself: labwc's autostart starts
`onemind-display session`, which serves only its own session's socket (WAYLAND_DISPLAY in XDG_RUNTIME_DIR) and ends
when that compositor goes. The sandbox is not loosened. Until the owner saves screen settings, swayidle uses the
image's default (DEFAULT_IDLE: lock after 10 minutes, the gateway's DEFAULT_LOCK_MINUTES, and before sleep).

WO-70, how a saved brightness reaches the panel. The gateway writes the percent; one program per kind of screen sets it,
when the screen session starts and within one poll of each save:
- the desktop (labwc): its own loop (`onemind-display session`) asks logind to set the backlight of its seat
  (org.freedesktop.login1(5), Session.SetBrightness, through busctl). logind, which runs as root, writes the file, and
  only for the user of the session in the foreground. So the session needs no group and no write access: its user is not
  in video, and greetd's sandbox (ProtectKernelTunables=yes) keeps /sys read-only in there. onemind-display.service is
  in video but cannot see the desktop's session (issue #2384 above), so it could not know when to set it.
- the kiosk (cage in /run/onemind-kiosk): onemind-display.service runs brightnessctl, as before; it is in video.
A level that cannot be set is one line in the system log with the command's exit code, and is not tried again until the
next save or the next session start. A box with no built-in panel has nothing to set.

WO-71, the brightness keys (the desktop only; cage has no key bindings). labwc's rc.xml binds the two keys, also at the
lock screen, to `onemind-display brightness-up` and `brightness-down`. Each press moves the panel to the next multiple of
KEY_STEP percent through logind, as above, never under 5 percent and never over 100; a held key repeats.
A press asks the gateway first (POST /v1/system/screen-keys, loopback, no sign-in): which of the two keys, and the percent
it leads to. The gateway answers only this program on the box's own screen, checks both and logs one line for one hold.
Yes: the panel is set. Any other answer, also one that cannot be read, is a no: nothing happens. Only when there is no
gateway to ask does the key work without it, so that a person can read the screen that says what is wrong: nobody answers
within KEY_WAIT, the gateway says that it is unavailable (503), or the box is not set up yet (the setup page has the
gateway's port then, so it is not asked). Each such press is one line in the system log. A press that would change nothing
asks nothing. The keys do not change the number in Settings. So when the screen session starts, and whenever the owner
saves screen settings, the saved number is set again; with none saved, the panel keeps the level the hardware has. No
panel: nothing happens.

WO-72, one sign-in screen (the desktop only; cage has no session lock, so the kiosk keeps its own). The lock-keeper's first
window is the sign-in screen (onemind_sign_in.py); swaylock is its fallback. Where this file says swaylock or "the lock's
window" above, the desktop shows the sign-in screen first, and every rule of WO-101 holds for it: the keeper starts it as
its own child, writes it down, and only that process gets "unlock and exit". It fails closed:
- it cannot start, or ends before the screen is locked: swaylock, at once;
- it dies while the screen is locked: the compositor keeps the screen shut and the keeper starts it again. After RELOCKS
  quick deaths swaylock shows, with its own RELOCKS new windows before the session ends;
- swaylock cannot lock either: the session ends and greetd shows the safe screen. At start-up autostart does that, as
  before; after idle time or an owner's lock from anywhere the keeper does it, so a lock that was asked for and cannot be
  shown never leaves the desktop open.

The end of a seat (F100). When a person signs out at the box, the gateway writes `seat-ended` beside `lock-request`. GLib,
which the loop already sleeps in, watches that folder, so the loop wakes at once and does nothing more while nobody signs
out. EndedSeatCover then starts the lock and stays with it until the lock says that the screen is shut: a slow lock keeps
its session. If no lock is up SEAT_SHUT seconds after the seat ended, the session ends, so the desktop is gone either way.

UNVERIFIED on hardware: only the programs' behaviour on headless labwc is measured (research/DEBIAN-PACKAGES.md); cage's
support for output power management, a real backlight and kanshi matching a real monitor are checked on the Dell.
"""
import fcntl, glob, http.client, json, os, re, select, signal, socket, socketserver, stat, subprocess, sys, syslog, threading, time
import urllib.error, urllib.request
from datetime import datetime
from pathlib import Path

CONF = "/data/onemind/display"
STATE = "/run/onemind-display"
RUNTIMES = ("/run/onemind-kiosk", "/run/user/965")  # cage's runtime directory; the greetd desktop session of the same user
POLL = 3.0
BIN = {"swayidle": "/usr/bin/swayidle", "kanshi": "/usr/bin/kanshi", "wlr-randr": "/usr/bin/wlr-randr",
       "brightnessctl": "/usr/bin/brightnessctl", "grim": "/usr/bin/grim", "swaylock": "/usr/bin/swaylock",
       "busctl": "/usr/bin/busctl", "wlopm": "/usr/bin/wlopm"}
GATEWAY = "http://127.0.0.1:8080"
LOCK_REQUEST = "lock-request"   # written by the gateway to ask for the lock, removed by it when a password opens the screen
LOCK_ANSWER = "lock-request-answer"
LOCK_ANSWER_RECOVERY = "lock-request-answer-recovery"
BOOT_WORD = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
LOCK_TIME = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z"
RETAINED_ANSWERS = 8
REPLACED_IDS = r"(?: via ([0-9a-f]{32}(?:,[0-9a-f]{32}){0,7}))?"
LEGACY_REQUEST = re.compile(rf"{LOCK_TIME}\n(?:(setup|owner) ([0-9a-f]{{32}})\n)?")
DURABLE_REQUEST = re.compile(
    rf"pending ({BOOT_WORD}|-) ([0-9]{{1,20}}) ([0-9a-f]{{32}})(?: ([1-9][0-9]{{0,18}}){REPLACED_IDS})?\n"
    r"(setup|owner) ([0-9a-f]{32})\n"
)
DURABLE_ANSWER = re.compile(
    rf"answered ({BOOT_WORD}) (0|[1-9][0-9]{{0,18}}){REPLACED_IDS}\n([0-9a-f]{{32}}) ([0-9a-f]{{32}})\n"
)
LEGACY_ANSWER = re.compile(rf"{LOCK_TIME}\n([0-9a-f]{{32}}) ([0-9a-f]{{32}})\n")
LEGACY_UNREADABLE = (0o640, (21, 28))    # an older gateway's request: for its own account alone, and only a time in it
REQUEST_UNAVAILABLE = object()
REQUEST_CORRUPT = (0, 0, ("-", 0, "", 0), None)
SEAT_ENDED = "seat-ended"         # written by the gateway when the person at the screen is signed out
# Seconds after the end of a seat until its session ends too if no lock is up. F100 allows 10; the rest is for labwc's exit.
SEAT_SHUT, SEAT_LOOK = 9.0, 0.2   # and the pause between two looks at the lock that is coming up
# Return once locked (-f; the lock-keeper sees to that, see WINDOW), show failed attempts, OneMind dark. Live bug
# 2026-12-13 (Latitude 5540): the start-up lock showed only the plain dark colour (swaylock draws its ring only after a
# key), so a locked box looked dead or broken.
# --indicator-idle-visible (swaylock 1.8.2, swaylock(1)) keeps the ring on screen at rest: a lock screen at a glance.
# The ring is OneMind teal; its inside and line are the background colour, so the screen stays the locked colour
# outside one thin ring (test/qemu/firstboot.py LOCKED_SHARE: 98 % of the pixels, which the ring does not reach).
SWAYLOCK = [BIN["swaylock"], "-f", "-F", "-c", "0b0f14", "--indicator-idle-visible", "--indicator-radius", "60",
            "--indicator-thickness", "8", "--ring-color", "4cad98ff", "--inside-color", "0b0f14ff",
            "--line-color", "0b0f14ff", "--separator-color", "00000000", "--text-color", "eaf5f3ff"]
# WO-101: the lock-keeper runs the same command as its own child: without -f, which would hide the window's process number.
WINDOW = [word for word in SWAYLOCK if word != "-f"]
# WO-72: the sign-in screen, drawn by Debian's own GTK binding, so it runs on the system's Python, not the gateway's.
SIGN_IN = ["/usr/bin/python3", "-I", "/usr/lib/onemind/onemind_sign_in.py"]
LOCK_NAMES = ("swaylock", "onemind-sign-in")   # the process names of the lock's windows
UNLOCKED = 10                     # the sign-in screen's one exit code that means "the screen is open"
LOCK_HELD = 2                     # swaylock's exit code when another program holds the lock
KEEPER = [sys.executable, "-I", os.path.abspath(__file__), "lock-keeper"]
LOCK_NOTE = "onemind-lock.json"   # in the session's XDG_RUNTIME_DIR, 0600: the window and its keeper, [pid, start time]
LOCK_ASKED = "onemind-lock-asked"  # there too: a new word for every lock that is asked for (note_asked)
ASKED_WAIT = 5.0                  # note_asked waits this long at most for that file: the sign-in screen gives it up in 3 s
ASKED_HELD = "ONEMIND_LOCK_ASKED_HELD"   # from a lock command that waited in vain to its keeper: do not wait again
WINDOW_WAIT = 50.0                # how long swaylock may take to lock the screen (its caller waits 60 s)
SIGN_IN_WAIT = 20.0               # the sign-in screen's part of that; swaylock has the rest when it is needed
RELOCKS, RELOCK_PAUSE, STEADY = 3, 2.0, 60.0   # new windows in a row; before each; a window this old starts a new row
LIFT_LOOKS, LIFT_PAUSE = 20, 0.5  # after "unlock and exit": how often to look whether a new window came up instead
MAX_PASSWORD = 1024
# Issue #2330: written by onemind-firstboot once the box has a role (0644 in a 0711 folder); until then the setup
# wizard, not the gateway, answers on loopback.
CONFIGURED = "/data/onemind/firstboot/state.json"
CATCH_UP_FIRST, CATCH_UP_MAX = 1.0, 30.0  # hub_says: the first pause, doubling up to this, until the gateway answers
# Issue #2384: the image's idle timer, used until the owner saves screen settings (the gateway then writes its own
# swayidle.conf in CONF, with the same lock command): lock after 10 minutes without input and before the box sleeps.
DEFAULT_IDLE = "/usr/share/onemind/display/swayidle.conf"


def wayland(runtimes=RUNTIMES, listing=glob.glob):
    """(runtime dir, socket name) of the first running compositor, or None."""
    for d in runtimes:
        found = sorted(p for p in listing(os.path.join(d, "wayland-*")) if not p.endswith(".lock"))
        if found:
            return d, os.path.basename(found[0])
    return None


def _read(path):
    with open(path) as f:
        return f.read()


def has_rule(path, word, read=_read):
    """True when a generated config has a line starting with `word` (a comment-only file means: nothing to run)."""
    try:
        return any(line.split(None, 1)[:1] == [word] for line in read(path).splitlines())
    except OSError:
        return False


def brightness(path, read=_read):
    """The percent in the brightness file as an integer in 5..100, or None."""
    try:
        v = int(read(path).strip())
    except (OSError, ValueError):
        return None
    return v if 5 <= v <= 100 else None


BACKLIGHT = "/sys/class/backlight"
# The kernel's order when a panel has several controls (Documentation/ABI/stable/sysfs-class-backlight).
BACKLIGHT_KINDS = ("firmware", "platform", "raw")
# "auto": the caller's own session, or else its user's display session. busctl waits for logind's answer, so its exit
# code says whether the level was written.
SET_BRIGHTNESS = [BIN["busctl"], "--quiet", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
                  "org.freedesktop.login1.Session", "SetBrightness", "ssu", "backlight"]


def brightnessctl_level(pct):
    """The command that sets the panel to pct percent from a service in the video group (the kiosk)."""
    return [[BIN["brightnessctl"], "--quiet", "set", f"{pct}%"]]


def panels(read=_read):
    """(name, highest level) of the built-in panel's backlight, as the kernel lists it; [] when the box has none. Of
    several controls the kernel's preferred kind counts; two of that kind (two graphics chips) are both returned."""
    found = {}
    for path in sorted(glob.glob(f"{BACKLIGHT}/*")):
        try:
            top, kind = int(read(f"{path}/max_brightness")), read(f"{path}/type").strip()
        except (OSError, ValueError):
            continue
        if top > 0 and kind in BACKLIGHT_KINDS:
            found.setdefault(kind, []).append((os.path.basename(path), top))
    return next((found[kind] for kind in BACKLIGHT_KINDS if kind in found), [])


def level_for(pct, top):
    return max(1, (top * pct + 50) // 100)


def logind_level(pct):
    """The commands that set the panel to pct percent from inside a screen session, through logind (WO-70)."""
    return [[*SET_BRIGHTNESS, name, str(level_for(pct, top))] for name, top in panels()]


KEY_STEP, KEY_FLOOR = 5, 5   # percent; the floor is the one Settings has (core/onemind_core/display.py)


def next_level(raw, top, up):
    """The level one key press leads to from raw (of top): the next multiple of KEY_STEP percent, and at least one level
    on a panel with few of them. A level already under the floor is not lowered further; up brings it to the floor."""
    floor = -(-top * KEY_FLOOR // 100)          # rounded up, so never under 5 percent
    pct = (200 * raw + top) // (2 * top)        # to the nearest percent
    if up:
        return min(top, max(floor, raw + 1, level_for((pct // KEY_STEP + 1) * KEY_STEP, top)))
    return max(floor, min(raw - 1, level_for((-(-pct // KEY_STEP) - 1) * KEY_STEP, top))) if raw > floor else raw


KEY_ASK, KEY_WAIT = "/v1/system/screen-keys", 1.0   # seconds; the longest a press waits for the gateway


def ask_about_key(body, wait, opener=urllib.request.urlopen):
    """The gateway's answer to one press: (status, parsed body, or None when it is not JSON). (0, None) only when nobody
    answered. Not post(): that calls an answer it cannot read "no answer", and here only a missing one may count so."""
    req = urllib.request.Request(GATEWAY + KEY_ASK, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        r = opener(req, timeout=wait)
    except urllib.error.HTTPError as e:
        r = e
    except OSError:                       # refused, reset, closed without a word, or too late
        return 0, None
    except http.client.HTTPException:     # something answered, but not in HTTP
        return -1, None
    with r:
        if r.status not in (200, 503):
            return r.status, None         # a refusal, whatever its text
        try:
            return r.status, json.loads(r.read())
        except TimeoutError:
            return 0, None
        except (OSError, ValueError, http.client.HTTPException):
            return r.status, None


def key_allowed(up, pct, ask=ask_about_key, is_configured=None, wait=KEY_WAIT):
    """May this press set the panel to pct percent? The gateway's answer; True, with a log line, when there is none."""
    if not (is_configured or configured)():
        log("brightness key: the box is not set up yet; set without asking the gateway")
        return True
    answers = []                    # in a thread: urllib's timeout is per read, so a slow answer could take longer
    body = {"key": "brighter" if up else "dimmer", "level": pct}
    asking = threading.Thread(target=lambda: answers.append(ask(body, wait)), daemon=True)
    asking.start()
    asking.join(wait)
    if answers:
        status, said = answers[0]
    else:
        status, said = 0 if asking.is_alive() else -1, None   # still waiting: too late. Ended without an answer: a no
    said = said if isinstance(said, dict) else {}
    if status == 0:
        log("brightness key: no answer from the gateway; set without it")
        return True
    if status == 503 and said.get("error") == "unavailable":
        log("brightness key: the gateway is not ready (503); set without it")
        return True
    return status == 200 and said.get("allowed") is True


def brightness_key(up, env, run=None, read=_read, allowed=key_allowed):
    """`onemind-display brightness-up|brightness-down` (WO-71): one press of a brightness key. Always 0."""
    moves = []
    for name, top in panels():
        try:
            raw = int(read(f"{BACKLIGHT}/{name}/brightness"))
        except (OSError, ValueError) as exc:
            log(f"brightness key: the level of {name} cannot be read: {exc}")
            continue
        level = next_level(raw, top, up)
        if level != raw:
            moves.append((name, level, top))
    if moves and allowed(up, min(100, max(KEY_FLOOR, (200 * moves[0][1] + moves[0][2]) // (2 * moves[0][2])))):
        for name, level, _ in moves:
            set_level([*SET_BRIGHTNESS, name, str(level)], env, run or captured)
    return 0


def log(line):
    """One line in the system log. Not a print: greetd connects the desktop session's stderr to its terminal."""
    syslog.syslog(syslog.LOG_WARNING, f"display: {line}")


def captured(argv, **kw):
    """subprocess.run, keeping what the command prints for the log line."""
    return subprocess.run(argv, capture_output=True, text=True, **kw)


def set_level(argv, env, run=captured):
    """Run one brightness command. A failure is one log line and never stops the screen."""
    try:
        r = run(argv, env=env, check=False, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"brightness not set: {' '.join(argv)}: did not run: {exc}")
        return
    if r is not None and r.returncode != 0:
        why = (r.stderr or "").strip().partition("\n")[0]
        log(f"brightness not set: {' '.join(argv)}: exit code {r.returncode}: {why}")


def owner_idle(conf=CONF, read=_read):
    """True once the owner saved screen settings: the gateway's swayidle.conf exists (even one that says never)."""
    try:
        read(f"{conf}/swayidle.conf")
    except OSError:
        return False
    return True


def commands(conf=CONF, have=lambda p: has_rule(p, "timeout"), kanshi_have=lambda p: has_rule(p, "profile"), level=brightness,
             idle_default=None, saved=owner_idle, set_with=brightnessctl_level):
    """Every command the session runs for the settings in conf, as argument lists: (long-running, one-shot).
    idle_default (issue #2384): the image's swayidle file, used while the owner has saved no screen settings; a saved
    file wins, also one in which the owner chose never to lock. set_with: percent to the commands that set it."""
    running = []
    if have(f"{conf}/swayidle.conf"):
        running.append([BIN["swayidle"], "-w", "-C", f"{conf}/swayidle.conf"])
    elif idle_default and not saved(conf) and have(idle_default):
        running.append([BIN["swayidle"], "-w", "-C", idle_default])
    if kanshi_have(f"{conf}/kanshi.conf"):
        running.append([BIN["kanshi"], "-c", f"{conf}/kanshi.conf"])
    once = []
    pct = level(f"{conf}/brightness")
    if pct is not None:
        once.extend(set_with(pct))
    return running, once


def signature(conf=CONF, stat=os.stat):
    """Changes whenever the owner saves (settings.json is written last, atomically)."""
    try:
        s = stat(f"{conf}/settings.json")
        return (s.st_mtime_ns, s.st_size)
    except OSError:
        return None


def publish(env, out=f"{STATE}/outputs.json", run=subprocess.run):
    """Write the monitors for the gateway; an unreadable answer leaves the old file."""
    try:
        r = run([BIN["wlr-randr"], "--json"], env=env, capture_output=True, text=True, timeout=10, check=False)
        json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    tmp = out + ".tmp"
    try:
        with open(tmp, "w") as f:
            f.write(r.stdout)
        os.replace(tmp, out)
    except OSError:
        return False   # no state folder (the display service is not running): the session goes on without it
    return True


class StayHere(urllib.request.HTTPRedirectHandler):
    """An answer that points somewhere else is a refusal (its 3xx status), not a question to the next address."""
    def redirect_request(self, *_args, **_kwargs):
        return None


# WO-101: the gateway on loopback itself answers, never a proxy named in the environment and never another address.
ask_loopback = urllib.request.build_opener(urllib.request.ProxyHandler({}), StayHere).open


def seat_answer(value):
    if not isinstance(value, dict) or value.get("state") not in ("setup", "waiting", "ended", "locked", "live", "switching"):
        return None
    if value["state"] == "live" and type(value.get("owner")) is not bool:
        return None
    return value


def seat_socket(env):
    ready = env.get("ONEMIND_SCREEN_READY")
    return os.path.join(os.path.dirname(ready), "seat.sock") if ready else None


def launch_seat(env):
    """Ask the keeper over its private runtime socket, including from AF_UNIX-only launch units."""
    address = seat_socket(env)
    if address is None:
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(address)
            with client.makefile("rb") as stream:
                return seat_answer(json.loads(stream.readline(256)))
    except (OSError, ValueError):
        return None


class SeatStatusRequest(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(1)
        try:
            value = desktop_seat()
            if value and value["state"] == "live" and desktop_lock_showing(self.server.seat_env):
                value = {"state": "locked"}
            fields = ("state", "owner", "fallback", "launch_generation")
            state = {key: value[key] for key in fields if key in value} if value else None
            self.request.sendall(json.dumps(state).encode("ascii") + b"\n")
        except OSError:
            pass


def post(path, body, opener=ask_loopback, timeout=10):
    """POST JSON to the gateway on loopback: (status, parsed body or {}). (0, {}) when it does not answer."""
    req = urllib.request.Request(GATEWAY + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with opener(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}
    except (OSError, ValueError):
        return 0, {}


def desktop_seat(opener=ask_loopback, question=""):
    """Read the real seat once per native desktop loop, with a bounded wait."""
    try:
        with opener(GATEWAY + "/v1/auth/screen/handoff/state" + question, timeout=1.5) as response:
            seat = json.loads(response.read(8192))
    except (OSError, ValueError, http.client.HTTPException):
        return None
    return seat if isinstance(seat, dict) else None


def desktop_idle_config(argv, ready, seconds, read=_read, lid_guard=False):
    """Apply the verified lock timeout and keep desktop idle wake from waking a closed panel."""
    if not ready or not (seconds or lid_guard):
        return argv, False
    dest = os.path.join(os.path.dirname(ready), "desktop-swayidle.conf")
    rule = re.compile(r"""(?m)^timeout (\d+) ('/usr/lib/onemind/onemind-display lock')$""")
    try:
        content = read(argv[-1])
        matches = list(rule.finditer(content))
        verified = bool(seconds and len(matches) == 1 and seconds <= int(matches[0][1]))
        adjusted = rule.sub(lambda match: f"timeout {seconds} {match[2]}", content) if verified else content
        if lid_guard:
            adjusted = adjusted.replace("""resume 'wlopm --on "*"'""",
                                        """resume '/usr/lib/onemind/onemind-display wake-outputs'""")
        if adjusted == content:
            return argv, verified
        fd = os.open(dest + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(adjusted)
        os.replace(dest + ".tmp", dest)
        return [*argv[:-1], dest], verified
    except OSError:
        return argv, False


def process(pid, proc="/proc"):
    """(name, start time, owner) of a running process, or None. Name and start time are proc_pid_stat(5) fields 2 and
    22; a process number is used again after its process ended, its start time is not."""
    try:
        with open(os.path.join(proc, str(pid), "stat")) as f:
            head, _, tail = f.read().rpartition(")")
        owner = os.stat(os.path.join(proc, str(pid))).st_uid
        fields = tail.split()
        return None if fields[0] in "ZX" else (head.split("(", 1)[1], int(fields[19]), owner)
    except (OSError, ValueError, IndexError):
        return None


def catches(pid, sig, proc="/proc"):
    """True once the process has its own handler for `sig` (proc_pid_status(5), SigCgt)."""
    try:
        with open(os.path.join(proc, str(pid), "status")) as f:
            caught = next(line for line in f if line.startswith("SigCgt:")).split()[1]
        return bool(int(caught, 16) >> (sig - 1) & 1)
    except (OSError, ValueError, IndexError, StopIteration):
        return False


def this_compositor(env, proc="/proc"):
    """Which labwc this session's screen belongs to: [socket, process number, start time]; None outside labwc (the kiosk).
    A new session has the same runtime folder and the same socket name, but not the same labwc."""
    pid = env.get("LABWC_PID")
    found = process(pid, proc) if pid else None
    return [env.get("WAYLAND_DISPLAY"), pid, found[1] if found else None] if pid else None


def note_lock(pid, env, proc="/proc"):
    """Write down the window that locks this session's screen, this keeper, and the desktop's compositor."""
    window, keeper = process(pid, proc), process(os.getpid(), proc)
    if window is None or keeper is None:
        return
    note = {"window": [pid, window[1]], "keeper": [os.getpid(), keeper[1]]}
    if compositor := this_compositor(env, proc):
        note["compositor"] = compositor
    try:
        path = os.path.join(env["XDG_RUNTIME_DIR"], LOCK_NOTE)
        fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(note, f)
        os.replace(path + ".new", path)
    except (OSError, KeyError) as exc:
        log(f"the lock's window was not written down ({exc}); only a password opens it")


def note_asked(env, word=lambda: os.urandom(16).hex(), wait=ASKED_WAIT):
    """A lock is asked for now. While the sign-in screen waits for the page behind it, its password is already accepted;
    this new word tells it that the password is from before this lock, and the screen stays shut. Both sides hold the
    file's lock: this waits until a sign-in screen that is opening has gone, and then its name is not taken for a lock.
    It waits `wait` seconds at most, a lock command and its keeper together: whoever holds the file, the new word is
    written and the screen locks."""
    waited = env.pop(ASKED_HELD, None)
    try:
        fd = os.open(os.path.join(env["XDG_RUNTIME_DIR"], LOCK_ASKED), os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            end = time.monotonic() + (0 if waited else wait)
            while True:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= end:
                        if not waited:
                            log(f"another program held {LOCK_ASKED} for {wait:g} s; the screen locks all the same")
                            env[ASKED_HELD] = "1"
                        break
                time.sleep(0.02)
            f.write(word())    # over the old word, which is as long: whoever reads without the file's lock never sees it empty
            f.flush()
            f.truncate()
    except (OSError, KeyError) as exc:
        log(f"the new lock was not written down ({exc})")


def read_note(env):
    with open(os.path.join(env["XDG_RUNTIME_DIR"], LOCK_NOTE)) as f:
        return json.load(f)


def still_runs(entry, proc="/proc", names=None):
    """True while the process written down as [pid, start time] runs: this account's, and not a later one that got the
    same number."""
    pid, started = entry
    found = process(int(pid), proc)
    return found is not None and found[1:] == (started, os.getuid()) and (names is None or found[0] in names)


NO_NOTE = (OSError, ValueError, KeyError, TypeError)   # no note, half a note, or something else in its place


def lock_window(env=None, proc="/proc", sleep=time.sleep):
    """[pid] of the lock's window, or [] when no lock of ours runs. Only the process the keeper wrote down counts: still
    swaylock or the sign-in screen, still this account's, started at that time. While the keeper is putting up a new
    window, wait for it."""
    env = os.environ if env is None else env
    while True:
        try:
            note = read_note(env)
            if still_runs(note["window"], proc, LOCK_NAMES):
                return [note["window"][0]]
            if not still_runs(note["keeper"], proc):
                return []
        except NO_NOTE:
            return []
        sleep(0.2)


def another_keeper(env, proc="/proc"):
    """True when the lock on this screen is written down by another keeper that still runs."""
    try:
        keeper = read_note(env)["keeper"]
        return keeper[0] != os.getpid() and still_runs(keeper, proc)
    except NO_NOTE:
        return False


def signal_window(pid, sig, find=lock_window):
    """Signal the lock's window. pidfd_open(2) holds on to the process first and the check comes after, so the signal
    reaches the checked process or nobody. False when `pid` is not the window any more: nothing was sent."""
    try:
        held = os.pidfd_open(pid)
    except OSError:
        return False
    try:
        if find() != [pid]:
            return False
        signal.pidfd_send_signal(held, sig)
    except OSError:
        return False
    finally:
        os.close(held)
    return True


def compositor_there(env):
    """True while the compositor this lock belongs to runs. labwc puts its process number in its session's environment;
    a restarted one is another compositor, which starts with its own lock."""
    if env.get("LABWC_PID"):
        found = process(env["LABWC_PID"])
        return found is not None and found[0] == "labwc"
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        try:
            s.connect(os.path.join(env.get("XDG_RUNTIME_DIR", ""), env.get("WAYLAND_DISPLAY", "")))
        except TimeoutError:
            return True    # there, and busy
        except OSError:
            return False
    return True


def said(fd, word, child, seconds):
    """True once `child` wrote `word` to the pipe `fd`; False when it ended without it, or took too long."""
    end, got = time.monotonic() + seconds, b""
    while time.monotonic() < end:
        if select.select([fd], [], [], 0.2)[0]:
            piece = os.read(fd, 64)
            got += piece
            if word in got:
                return True
            if not piece:
                return False
        elif child.poll() is not None:
            return False
    return False


def start_window(env, spawn=subprocess.Popen, seconds=WINDOW_WAIT, command=None, extra_fds=()):
    """Start swaylock, or `command`, and wait until it says that the screen is locked: (process, locked)."""
    r, w = os.pipe()
    try:
        try:
            child = spawn([*(command or WINDOW), "--ready-fd", str(w)], env=env, pass_fds=(w, *extra_fds), stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL)
        finally:
            os.close(w)
        locked = said(r, b"\n", child, seconds)
    finally:
        os.close(r)
    if not locked and child.poll() is None:
        child.kill()
    end = time.monotonic() + 5
    while locked and child.poll() is None and not catches(child.pid, signal.SIGUSR1) and time.monotonic() < end:
        time.sleep(0.01)   # swaylock handles "unlock and exit" just after it said ready; a signal before that kills it
    return child, locked


def sign_in_env(env):
    """The sign-in screen's whole environment: this session's display and fixed values. No folder of the screen's account
    (its GTK settings could load a module), no session bus, no input method, no proxy."""
    return {"XDG_RUNTIME_DIR": env.get("XDG_RUNTIME_DIR", ""), "WAYLAND_DISPLAY": env.get("WAYLAND_DISPLAY", ""),
            "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/nonexistent", "GDK_BACKEND": "wayland",
            "GTK_IM_MODULE": "gtk-im-context-simple", "GSETTINGS_BACKEND": "memory", "NO_AT_BRIDGE": "1",
            "DBUS_SESSION_BUS_ADDRESS": "disabled:"}


def start_sign_in(env, start=start_window):
    """Start the sign-in screen (WO-72) and wait until it says that the screen is locked: (process, locked)."""
    clean = sign_in_env(env)
    if env.get("ONEMIND_DESKTOP_MODE") != "desktop" or not env.get("ONEMIND_SCREEN_READY"):
        return start(clean, seconds=SIGN_IN_WAIT, command=SIGN_IN)
    parent, socket_to_form = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        clean["ONEMIND_HANDOFF_FD"] = str(socket_to_form.fileno())
        clean["ONEMIND_SCREEN_READY"] = env["ONEMIND_SCREEN_READY"]
        child, locked = start(clean, seconds=SIGN_IN_WAIT, command=SIGN_IN, extra_fds=(socket_to_form.fileno(),))
    except BaseException:
        parent.close()
        raise
    finally:
        socket_to_form.close()
    child.onemind_handoff = parent
    return child, locked


def cleanup_desktop_switch(env):
    """Bound the existing supervised cleanup hook. No hooks, no uncovered switch."""
    ack = os.path.join(os.path.dirname(env["ONEMIND_SCREEN_READY"]), "dashboard-closed-for-switch")
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        try:
            with open(ack, encoding="ascii") as stream:
                if stream.read(33) == env["ONEMIND_DESKTOP_SWITCH_ID"]:
                    break
        except OSError:
            pass
        time.sleep(0.1)
    else:
        return False
    command = ("import os,sys; sys.path.insert(0,'/usr/lib/onemind'); "
               "from onemind_desktop_lifecycle import cleanup_for_switch; "
               "sys.exit(0 if cleanup_for_switch(dict(os.environ)) else 1)")
    try:
        return subprocess.run([sys.executable, "-I", "-c", command], env=env, timeout=8,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def receive_handoff(channel, env, launch=None):
    """Take each accepted password's page from the sign-in screen until that program ends. True when the last one was taken."""
    sys.path.insert(0, "/usr/lib/onemind")
    from onemind_screen_handoff import CODE, NONCE, end_is_clear, prepare_switch

    accepted = helper = None
    with channel:
        while packet := channel.recv(2048):
            try:
                message = json.loads(packet)
                code, profile = message["grant"], message["profile"]
                deadline = float(message["deadline"])
                switch = message.get("switch")
                prior_end = message.get("prior_end")
                ready = bool(CODE.fullmatch(code) and NONCE.fullmatch(profile)
                             and end_is_clear(env["ONEMIND_SCREEN_READY"], prior_end))
                if ready and switch is not None:
                    ready = prepare_switch(env, switch, code, cleanup_desktop_switch)
                ready = ready and end_is_clear(env["ONEMIND_SCREEN_READY"], prior_end)
            except (OSError, ValueError, KeyError, TypeError):
                ready = False
            accepted = (code, deadline, profile, prior_end) if ready else None
            channel.sendall(b"ok" if ready else b"refused")
            if accepted:
                helper = (launch or launch_handoff)(env, accepted, helper)
    return accepted is not None


def launch_handoff(env, accepted, before=None, spawn=subprocess.Popen):
    """Open the person's page while the lock still covers it: the sign-in screen opens when that page is ready. `before` is
    the helper of an earlier password at the same lock; it gives way, because only one can hand a page over."""
    if before is not None and before.poll() is None:
        before.terminate()
        try:
            before.wait(timeout=2)
        except subprocess.TimeoutExpired:
            before.kill()
            before.wait()
    code, deadline, profile, prior_end = accepted
    try:
        helper = spawn(["/usr/lib/onemind/onemind-desktop", "handoff"], env=env,
                       stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       start_new_session=True)
        with helper.stdin:
            helper.stdin.write(f"{code} {deadline} {profile} {prior_end or '-'}\n".encode("ascii"))
        return helper
    except OSError:
        return None   # the dashboard still accepts ordinary sign-in, after the sign-in screen's time limit


def front_dashboard(env, spawn=subprocess.Popen):
    """The screen is open: OneMind's window comes to the front, or opens when somebody had closed it."""
    from onemind_screen_handoff import end_is_clear

    if not end_is_clear(env["ONEMIND_SCREEN_READY"]):
        return
    try:
        spawn(["/usr/lib/onemind/onemind-desktop", "dashboard"], env=env, stdin=subprocess.DEVNULL,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def start_fallback(env, start=start_window):
    """swaylock after a sign-in screen that did not lock: together they stay within the time their caller waits."""
    return start(env, seconds=WINDOW_WAIT - SIGN_IN_WAIT)


def end_session(env, run=subprocess.run):
    """As autostart does when the lock cannot be shown: labwc ends, and greetd shows the safe screen."""
    if not env.get("LABWC_PID"):
        return
    try:
        run(["/usr/bin/labwc", "--exit"], env=env, check=False, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"the session did not end: {exc}")


def lock_keeper(env, say, start=start_window, note=note_lock, there=compositor_there, end=end_session,
                other=another_keeper, sleep=time.sleep, now=time.monotonic, sign_in=None):
    """`onemind-display lock-keeper` (WO-101): keep this session's screen locked until its window itself opened it. say()
    is called once, when the screen is locked. 0 when the screen is open, or when it is somebody else's to lock.
    sign_in (WO-72) starts the sign-in screen, which has the first turn; `start` starts swaylock, which takes over when
    the sign-in screen cannot lock or died RELOCKS times in a row. It does not get another turn after that."""
    locked_once, row = False, 0
    while True:
        began, ours = now(), sign_in is not None    # ours: it is the sign-in screen's turn
        try:
            child, locked = (sign_in or start)(env)
        except OSError as exc:
            log(f"{'the sign-in screen' if ours else 'swaylock'} did not start: {exc}")
            if not locked_once and not ours:
                return 1
            code, locked = None, False
        else:
            if locked:
                note(child.pid, env)
                if not locked_once:
                    locked_once = True
                    say()
            channel = getattr(child, "onemind_handoff", None)
            accepted = False
            if channel is not None:
                try:
                    accepted = receive_handoff(channel, env)
                except OSError:
                    pass
            code = child.wait()
            if locked and code == (UNLOCKED if ours else 0):
                if accepted:
                    front_dashboard(env)
                return 0                        # the window unlocked the screen: a password, or boot-open's signal
            if not locked and code == LOCK_HELD and not ours:   # swaylock: another program has locked the screen
                if not locked_once:
                    return 2
                if other(env):
                    return 0                    # it has a keeper of its own; without one, nobody would be left: go on
            if not locked_once and code > 0 and not ours:
                return code                     # it could not lock: nothing is shut yet, and the caller is told
        if not there(env):
            return 0 if locked_once else 1      # the session is over
        if ours and not locked:
            log(f"the sign-in screen did not lock the screen ({code}); swaylock is tried")
            sign_in, row = None, 0
            continue                            # at once: the screen may still be open
        row = row + 1 if not locked or now() - began < STEADY else 1
        if ours and row >= RELOCKS:
            log(f"the sign-in screen ended {row} times in a row; swaylock takes over")
            sign_in, row = None, 0
        elif row > RELOCKS:
            log(f"the lock's window ended {row} times in a row; the session ends")
            end(env)
            return 1
        log(f"the lock's window ended ({code}) and the screen is shut: a new one comes up")
        sleep(RELOCK_PAUSE)
        if not there(env):
            return 0 if locked_once else 1


def keep_locked(env, end=end_session, there=compositor_there):
    """What `lock-keeper` runs. The desktop gets the sign-in screen first (WO-72), the kiosk only what it had. A lock that
    was asked for and cannot be shown ends the session, whoever asked: the desktop is never left open for it."""
    note_asked(env)
    env.pop(ASKED_HELD, None)      # for this keeper only, not for what it starts
    options = {} if is_kiosk(env) else {"start": start_fallback, "sign_in": start_sign_in}
    code = lock_keeper(env, say_locked, **options)
    if code not in (0, LOCK_HELD) and there(env):
        log("nothing could lock the screen; the session ends")
        end(env)
    return code


def say_locked(fd=1):
    try:
        os.write(fd, b"locked\n")
    except OSError:
        pass    # the command that started the lock is gone; the screen is locked all the same


def start_lock(argv, env, check=False, timeout=60, spawn=subprocess.Popen):
    """Run SWAYLOCK as `swaylock -f` would: come back once the screen is locked (exit code 0) or could not be. The
    lock-keeper stays behind, in a session of its own, so the lock outlives this command. Should it take longer than
    `timeout`, the keeper goes on trying: the caller has to treat the screen as not locked."""
    keeper = spawn(KEEPER, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, start_new_session=True)
    with keeper.stdout:
        if said(keeper.stdout.fileno(), b"locked\n", keeper, timeout):
            return subprocess.CompletedProcess(argv, 0)
    return subprocess.CompletedProcess(argv, keeper.wait(timeout=1) or 1)


def start_program(argv, env):
    """serve's programs. The lock gets its keeper; the others are started as they are."""
    if argv is SWAYLOCK:
        return subprocess.Popen(KEEPER, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, start_new_session=True)
    return subprocess.Popen(argv, env=env)


def hub_word(status, body):
    """The gateway's word whether somebody has a password: True, False, or None when this is not that word."""
    word = body.get("lock_screen") if status == 200 and isinstance(body, dict) else None
    return word if isinstance(word, bool) else None


def boot_seconds():
    return time.clock_gettime(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC))


def password_since(began, seat=None):
    """True when the gateway accepted a password for this screen after `began`, and its sign-in screen is about to open."""
    opening = ((seat() if seat else desktop_seat(question="?opening=1")) or {}).get("opening")
    seconds = opening.get("seconds") if isinstance(opening, dict) else None
    return type(seconds) in (int, float) and seconds < boot_seconds() - began


def hub_says(post, sleep, running, first=CATCH_UP_FIRST, cap=CATCH_UP_MAX, final=(200,), tries=None, windows=(),
             opening=password_since):
    """Ask the gateway to lock the screen's sessions until it answers with a status in `final`, doubling the pause up to
    cap. It ends too once no lock of ours runs any more: it was unlocked, which took the gateway, and a late question
    would lock the sessions again; the same when a password was accepted since and the lock waits for the page behind it
    (`opening`). (status, hub_word, the lock's windows that were known to be up when it was asked)."""
    pause, asked, began = first, 0, boot_seconds()
    while True:
        status, body = post("/v1/auth/screen/lock", {})
        asked += 1
        if status in final or asked == tries:
            return status, hub_word(status, body), windows
        sleep(pause)
        pause = min(pause * 2, cap)
        windows = running()
        if not windows or opening(began):
            return status, None, windows


def lift_lock(find, post, windows, kill=signal_window, sleep=time.sleep):
    """Open the lock without a password, after the gateway said that nobody has one while `windows` were up: SIGUSR1,
    swaylock's documented "unlock and exit", to its window. For any other window (its keeper's new one, or a new lock)
    that word is too old, somebody may have a password by now: the gateway is asked again before that one gets the
    signal. True when a signal was sent."""
    sent = set()
    for _ in range(LIFT_LOOKS):
        up = find()
        if not up:
            break
        for pid in set(up) - sent:
            if pid not in windows and hub_word(*post("/v1/auth/screen/lock", {})) is not False:
                return bool(sent)
            if kill(pid, signal.SIGUSR1) is not False:
                sent.add(pid)
        sleep(LIFT_PAUSE)
    return bool(sent)


NO_ROLE_ASK = 3.0  # lock with no role file: how long to ask the gateway whether an owner exists anyway


def lock(env, run=start_lock, running=lambda: own_swaylocks(), is_configured=None, later=None, ask=None):
    """swayidle's lock command (issue #2384): fail closed. On a box with a role, show swaylock at once, before and
    whatever the gateway answers; a screen that is already locked (the start-up lock, an owner's lock) is not locked
    twice. Then hand the gateway's side to a detached `lock-catch-up`, so this returns as soon as the screen is locked
    (swayidle -w waits for its before-sleep command). A box with no role yet stays open: its setup runs on this screen.
    Unless the gateway says someone has a password: a box with an owner whose role file is lost never idles open.
    That one question waits at most NO_ROLE_ASK seconds; only on a box without the role file, and never before the
    setup screen (this runs after idle time only)."""
    if not (is_configured or configured)():
        status, body = (ask or (lambda: post("/v1/auth/screen/lock", {}, timeout=NO_ROLE_ASK)))()
        if hub_word(status, body) is not True:
            print("display: the box has no role yet: its setup runs on this screen, so it does not lock", file=sys.stderr)
            return 0
        print("display: no role file, but the gateway says someone has a password: the screen locks", file=sys.stderr)
        note_asked(env)
        if running():
            return 0
        try:
            return run(SWAYLOCK, env=env, check=False, timeout=60).returncode   # the gateway's side is already done
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"display: swaylock did not start: {exc}", file=sys.stderr)
            return 1
    code, ours = 0, False
    note_asked(env)
    if not running():
        try:
            code = run(SWAYLOCK, env=env, check=False, timeout=60).returncode
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"display: swaylock did not start: {exc}", file=sys.stderr)
            code = 1
        ours = code == 0
    (later or catch_up_later)(env, ours)
    return code


def catch_up_later(env, ours, spawn=subprocess.Popen):
    """Start `lock-catch-up` on its own, outside swayidle's wait; it ends by itself."""
    try:
        spawn([sys.executable, "-I", os.path.abspath(__file__), "lock-catch-up", "ours" if ours else "theirs"], env=env,
              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        print(f"display: the gateway's lock was not sent: {exc}", file=sys.stderr)


def catch_up(ours, post=post, sleep=time.sleep, running=lambda: lock_window(), kill=signal_window,
             first=CATCH_UP_FIRST, cap=CATCH_UP_MAX):
    """`lock-catch-up`: the gateway's side of an idle lock that is already on the screen. Ask until the gateway answers
    (hub_says); a definite refusal is not asked again. On its word that nobody has a password, lift the lock this lock
    showed (`ours`), as boot-open does. Returns the last status."""
    status, word, windows = hub_says(post, sleep, running, first, cap, final=(200, 401, 403))
    if status in (401, 403):
        print(f"display: the gateway refused the screen's lock ({status}); the screen stays locked", file=sys.stderr)
    if word is False and ours and lift_lock(running, post, windows, kill, sleep):
        print("display: nobody has a password yet: the idle lock is lifted", file=sys.stderr)
    return status


def configured(path=CONFIGURED, stat=os.stat):
    """True once the box has a role. Only a file that is surely missing means no: a folder this user may not
    enter counts as configured, so the screen locks (fail closed)."""
    try:
        stat(path)
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def boot_lock(env, run=start_lock, is_configured=configured):
    """Issue #2330: lock the box's screen the moment the desktop session starts, before the bar or any app. 0 when
    the session may go on (locked, or open because the box has no role yet); then ONEMIND_SCREEN_READY is written and
    the launchers open. Not 0 when swaylock could not lock: autostart then ends the session, and greetd shows the safe
    screen. It never waits for the gateway: `boot-open` asks it afterwards, with the lock already up."""
    ready = env.get("ONEMIND_SCREEN_READY")
    if not ready or not env.get("WAYLAND_DISPLAY"):
        print("display: no ONEMIND_SCREEN_READY or WAYLAND_DISPLAY: not a OneMind desktop session", file=sys.stderr)
        return 1
    setup_marker(env).unlink(missing_ok=True)
    locks = is_configured()  # no role yet: the setup wizard runs on this screen, and nobody could unlock it
    if locks:
        try:
            code = run(SWAYLOCK, env=env, check=False, timeout=60).returncode
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"display: swaylock did not start: {exc}", file=sys.stderr)
            return 1
        if code != 0:
            print(f"display: swaylock could not lock the screen (exit {code})", file=sys.stderr)
            return code
    with open(ready, "w") as f:
        f.write("locked\n" if locks else "open: the box has no role yet\n")
    if not locks:
        open_setup(env)
    return 0


def own_swaylocks(proc="/proc", uid=None, name=None):
    """The pids of this user's processes that lock the screen (the sign-in screen, which takes its name once it has locked;
    swaylock's window and its password helper), or of the program `name`: is the screen locked already? Never the
    processes to signal; lock_window knows the window."""
    uid = os.getuid() if uid is None else uid
    pids = []
    try:
        entries = os.listdir(proc)
    except OSError:
        return pids
    for entry in entries:
        if not entry.isdigit():
            continue
        try:
            with open(os.path.join(proc, entry, "comm")) as f:
                comm = f.read().strip()
            owner = os.stat(os.path.join(proc, entry)).st_uid
        except OSError:
            continue
        if comm in ((name,) if name else LOCK_NAMES) and owner == uid:
            pids.append(int(entry))
    return pids


def setup_marker(env):
    return Path(env["ONEMIND_SCREEN_READY"]).with_name("desktop-setup-open")


def open_setup(env):
    if env.get("ONEMIND_DESKTOP_MODE") == "desktop" and env.get("ONEMIND_SCREEN_READY"):
        setup_marker(env).touch(mode=0o600)


def boot_open(post=post, sleep=time.sleep, is_configured=configured, find=lock_window, kill=signal_window, tries=None,
              env=None):
    """Run in the background after boot-lock. The one case the start-up lock is lifted: the box has a role but no
    account has a password yet (the first owner is made on this screen), on the gateway's own word. It asks until the
    gateway answers, however long its first start takes, or until no lock of ours runs any more. Anything else (no
    answer, an error, half an answer, someone has a password) keeps the lock. True when it lifted the lock."""
    if not is_configured():
        return False  # boot-lock never locked
    _, word, windows = hub_says(post, sleep, find, tries=tries, windows=find())
    if word is not False or not lift_lock(find, post, windows, kill, sleep):
        return False
    # Publish after the lift so the watcher cannot mistake the outgoing boot lock for the new one.
    open_setup(os.environ if env is None else env)
    print("display: nobody has a password yet: the start-up lock is lifted for the first owner's setup", file=sys.stderr)
    return True


def pam_end_receipt(runtime=None, uid=None):
    """Find the one private desktop of this PAM account without relying on inherited environment."""
    uid = os.getuid() if uid is None else uid
    runtime = runtime or f"/run/user/{uid}"

    def owned(info, is_kind):
        return is_kind(info.st_mode) and info.st_uid == uid and not info.st_mode & 0o077

    try:
        if not owned(os.lstat(runtime), stat.S_ISDIR):
            return None
        seats = []
        for directory in glob.glob(os.path.join(runtime, "onemind-desktop-*")):
            if owned(os.lstat(directory), stat.S_ISDIR):
                ready = os.path.join(directory, "screen-ready")
                if os.path.lexists(ready) and owned(os.lstat(ready), stat.S_ISREG):
                    seats.append(directory)
        if len(seats) != 1:
            return None

        def held():
            return any(os.path.lexists(os.path.join(seats[0], name))
                       for name in ("desktop-ending", "desktop-restart-in-flight"))

        if held():
            return None
        path = os.path.join(seats[0], "desktop-end-complete")
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as receipt:
            if not owned(os.fstat(receipt.fileno()), stat.S_ISREG):
                return None
            value = receipt.read(34).removesuffix(b"\n")
        if re.fullmatch(rb"[0-9a-f]{32}", value) and not held():
            return value.decode("ascii")
    except OSError:
        pass
    return None


def started_by(pid, window, proc="/proc"):
    """True when `window` is among the processes that started `pid` (proc_pid_stat(5) field 4)."""
    for _ in range(8):    # swaylock's window, its password process, pam_exec's program
        try:
            with open(os.path.join(proc, str(pid), "stat")) as f:
                pid = int(f.read().rpartition(")")[2].split()[1])
        except (OSError, ValueError, IndexError):
            return False
        if pid == window or pid <= 1:
            return pid == window
    return False


def native_request(runtimes=None, conf=CONF, proc="/proc", pid=None):
    """For swaylock's PAM helper, which gets no environment: the id of the lock request that is there now. Only when the
    window that started it is the one that its compositor confirmed (note_lock); any other caller gets None."""
    for runtime in runtimes or ("/run/onemind-kiosk", f"/run/user/{os.getuid()}"):
        try:
            note = read_note({"XDG_RUNTIME_DIR": runtime})
            window, compositor = note["window"], note.get("compositor")
            if (still_runs(window, proc, ("swaylock",)) and (compositor is None or still_runs(compositor[1:], proc))
                    and started_by(os.getpid() if pid is None else pid, window[0], proc)):
                return (request_word(conf) or (None, None))[1]
        except (*NO_NOTE, AttributeError):
            continue
    return None


def unlock(stdin=None, post=post, receipt=pam_end_receipt, request=native_request):
    """swaylock's PAM helper: pam_exec's expose_authtok writes the password, NUL-terminated, to stdin. 0 = accepted."""
    raw = (stdin or sys.stdin.buffer).read(MAX_PASSWORD + 2)
    password = raw.split(b"\0", 1)[0].rstrip(b"\n").decode("utf-8", "replace")
    if not password or len(password) > MAX_PASSWORD:
        return 1
    body = {"password": password}
    if completed_end := receipt():
        body["completed_end"] = completed_end
    if asked := request():
        body["lock_request"] = asked    # the one this password answers; it opens nothing by itself
    status, _ = post("/v1/auth/screen/unlock", body)
    return 0 if status == 200 else 1


def legacy_lock_record(pattern, text):
    match = pattern.fullmatch(text)
    if match:
        try:
            datetime.fromisoformat(text.partition("\n")[0])
        except ValueError:
            return None
    return match


def unreadable_request(conf):
    """The request that this account may not open. An older gateway left its request like that, and its mode and size tell:
    then the same answer as when it can be read, so it does not matter whether the gateway is up yet. This gateway makes a
    request readable before it puts it there, and none of its requests is that short."""
    try:
        s = os.stat(f"{conf}/{LOCK_REQUEST}")
    except FileNotFoundError:
        return None
    except OSError:
        return REQUEST_UNAVAILABLE
    mode, sizes = LEGACY_UNREADABLE
    if stat.S_ISREG(s.st_mode) and stat.S_IMODE(s.st_mode) == mode and s.st_size in sizes:
        return s.st_mtime_ns, s.st_size, (None, None)
    return REQUEST_UNAVAILABLE


def lock_requested(conf=CONF):
    """Changes whenever the gateway asks the screen to lock (an owner locked it from anywhere, or setup finished). None
    when nothing is asked: the gateway takes the request away when a password opens the screen (RequestCover)."""
    try:
        with open(f"{conf}/{LOCK_REQUEST}", "rb") as stream:
            s = os.fstat(stream.fileno())
            text = stream.read(512).decode("ascii", errors="replace")
    except FileNotFoundError:
        return None
    except PermissionError:
        return unreadable_request(conf)
    except OSError:
        return REQUEST_UNAVAILABLE
    stamp = (s.st_mtime_ns, s.st_size)
    if durable := DURABLE_REQUEST.fullmatch(text):
        return (*stamp, (durable[1], int(durable[2]), durable[3], int(durable[4] or 0)), durable[7])
    if legacy := legacy_lock_record(LEGACY_REQUEST, text):
        return (*stamp, legacy.groups())
    return (*stamp, ("-", 0, "", 0), None)


def request_word(conf=CONF):
    """(kind, id) that the gateway wrote in the lock request (screenlock.py): "setup" when setup finished, "owner" when an
    owner locked the screen. None when there is no request, or none with an id."""
    try:
        with open(f"{conf}/{LOCK_REQUEST}", encoding="ascii", newline="") as f:
            text = f.read(512)
    except (OSError, ValueError):
        return None
    if durable := DURABLE_REQUEST.fullmatch(text):
        return durable[6], durable[7]
    if (legacy := legacy_lock_record(LEGACY_REQUEST, text)) and legacy[2]:
        return legacy.groups()
    return None


def lock_answer(conf):
    return read_lock_answers(conf, LOCK_ANSWER) + read_lock_answers(conf, LOCK_ANSWER_RECOVERY)


def read_lock_answers(conf, name):
    try:
        with open(f"{conf}/{name}", encoding="ascii", newline="") as stream:
            text = stream.read(4096)
    except (OSError, ValueError):
        return ()
    records = tuple(DURABLE_ANSWER.finditer(text))
    if len(records) <= RETAINED_ANSWERS and "".join(record[0] for record in records) == text:
        return tuple((record[1], int(record[2]), record[4], record[5],
                      (record[3] or "").split(",") if record[3] else ()) for record in records)
    if name == LOCK_ANSWER:
        if answer := legacy_lock_record(LEGACY_ANSWER, text):
            return ((None, 0, answer[1], answer[2], ()),)
    return ()


def request_answered(answers, request, boot, *, missing=False):
    record_boot, _, first, revision = request[2]
    number = request[3]
    if boot == "-" or not number:
        return False
    if record_boot != boot:
        # From before a restart: only its own password, accepted and recorded after that restart, answers it.
        answers, missing = [answer for answer in answers if answer[0] == boot], False
    for answer_boot, answer_revision, answer_first, answer_number, replaced in answers:
        if answer_first != first or answer_boot not in (None, boot):
            continue
        if answer_revision == revision and answer_number == number:
            return True
        if missing and answer_boot == boot and answer_revision > revision and number in replaced:
            return True
    return False


def lock_evidence(conf, request):
    """Retry once if the writer moved between the first request read and receipt read."""
    pending = [request] if isinstance(request, tuple) and len(request) == 4 else []
    observed_answers = []
    for _ in range(2):
        answers = lock_answer(conf)
        current = lock_requested(conf)
        if current == request:
            return request, answers, True
        observed_answers.extend(answers)
        if isinstance(current, tuple) and len(current) == 4:
            pending.append(current)
        request = current
    return pending, observed_answers, False


def lock_boot_clock():
    """Use the gateway's boot clock, including suspend, in the same kernel boot."""
    try:
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as stream:
            boot = stream.read(64).strip()
        return boot, time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    except (OSError, AttributeError, ValueError):
        return "-", 0


def seat_ended_ago(conf=CONF, stat=os.stat, clock=time.time):
    """Seconds since the gateway wrote that a seat ended; None when it never did."""
    try:
        return clock() - stat(f"{conf}/{SEAT_ENDED}").st_mtime
    except OSError:
        return None


def screenshot(path, env, run=subprocess.run):
    return run([BIN["grim"], path], env=env, check=False, timeout=30).returncode


def stop(children):
    for c in children:
        c.terminate()
    for c in children:
        try:
            c.wait(timeout=5)
        except subprocess.TimeoutExpired:
            c.kill()


# Issue #1952: the built-in panel of a laptop or all-in-one, by its DRM connector type (eDP, LVDS, DSI).
BUILT_IN = ("eDP", "LVDS", "DSI")
LID_CLOSED = [BIN["busctl"], "get-property", "org.freedesktop.login1", "/org/freedesktop/login1",
              "org.freedesktop.login1.Manager", "LidClosed"]


def lid_closed(run=subprocess.run):
    """logind's LidClosed: True or False, or None when logind cannot be asked (then nothing changes)."""
    try:
        r = run(LID_CLOSED, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    answer = r.stdout.split() if r.returncode == 0 else []
    return {"true": True, "false": False}.get(answer[1]) if answer[:1] == ["b"] and len(answer) == 2 else None


# Issue #2347, the box's screen design (docs/learning/box-screen-design.md): the dashboard, its setup code, the claim
# card and sign-in open on one main screen. First match wins: the owner's choice when connected (a closed lid's panel
# never counts while another screen is there), an external monitor while the lid is closed, the built-in panel, the
# first output in connector order. The rule follows GNOME mutter's find_primary_monitor and KWin's lid-closed setup.
MAIN_SCREEN = "main-screen"                 # the owner's choice, written by the gateway: a monitor id or a connector
MAIN_NOW = f"{STATE}/main.json"             # the main screen now, for the gateway
SCREENS_OFF = f"{STATE}/screens-off.json"   # the outputs this program turned off, per compositor
_ODD = re.compile(r"[^A-Za-z0-9._,/() +-]")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$")
_CHOICE = re.compile(r"^[A-Za-z0-9._,/() +-]{1,120}$")


def _clean(v, limit=120):
    return _ODD.sub("", v)[:limit].strip() if isinstance(v, str) else ""


def monitor_id(o):
    """What the gateway lists as the monitor's id (core/onemind_core/display.py monitors()): make, model and serial,
    or the connector name when the monitor reports none. The owner's choice is matched on it, like kanshi matches."""
    ident = " ".join(x for x in (_clean(o.get("make")), _clean(o.get("model")), _clean(o.get("serial"))) if x)
    return ident if _CHOICE.match(ident) else o.get("name")


def builtin(o):
    return str(o.get("name", "")).startswith(BUILT_IN)


def connector_order(name):
    """HDMI-A-2 before HDMI-A-10: the numbers in a connector name compare as numbers."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"([0-9]+)", name) if p]


def heads(outputs):
    """The outputs `wlr-randr --json` lists, with a sane name, in connector order."""
    found = [o for o in outputs if isinstance(o, dict) and isinstance(o.get("name"), str) and _NAME.match(o["name"])]
    return sorted(found, key=lambda o: connector_order(o["name"]))


def choice(conf=CONF, read=_read):
    """The owner's main screen (one line in main-screen), or None for automatic or a file that is missing or odd."""
    try:
        line = (read(f"{conf}/{MAIN_SCREEN}").splitlines() or [""])[0].strip()
    except OSError:
        return None
    return line if _CHOICE.match(line) else None


def main_screen(outputs, closed, chosen=None, ours=frozenset()):
    """The connector of the main screen, or None when no output is connected. A screen the owner turned off (off, and
    not by this program) is skipped unless nothing else is left: the box never ends up with no screen on."""
    hs = [o for o in heads(outputs) if o.get("enabled") or o["name"] in ours] or heads(outputs)
    externals = [o for o in hs if not builtin(o)]
    usable = [o for o in hs if not (closed and externals and builtin(o))]
    if chosen:
        for o in usable:
            if chosen in (monitor_id(o), o["name"]):
                return o["name"]
    if closed and externals:
        return externals[0]["name"]
    panels = [o for o in hs if builtin(o)]
    return (panels or hs or [{"name": None}])[0]["name"]


def logical_size(o):
    """(width, height) the output takes on the layout: its current mode (else the preferred, else the first), turned
    by its rotation and divided by its scale."""
    modes = [m for m in o.get("modes") or [] if isinstance(m, dict)]
    mode = next((m for m in modes if m.get("current")), None) or next((m for m in modes if m.get("preferred")), None) \
        or (modes[:1] or [{}])[0]
    w, h = mode.get("width"), mode.get("height")
    if not all(isinstance(x, int) and not isinstance(x, bool) and 0 < x < 100000 for x in (w, h)):
        w, h = 1920, 1080
    if str(o.get("transform", "normal")).endswith(("90", "270")):
        w, h = h, w
    scale = o.get("scale")
    scale = scale if isinstance(scale, (int, float)) and not isinstance(scale, bool) and 0.25 <= scale <= 10 else 1
    return max(1, round(w / scale)), max(1, round(h / scale))


def screen_plan(outputs, main, closed, ours, kiosk, previous=None):
    """(wlr-randr arguments, outputs this program keeps off). One wlr-randr call applies every change together.

    Desktop (labwc): the main screen on at 0,0, the other screens that are on to its right in connector order; a closed
    lid's panel off while another screen is connected (issue #1952); a panel this program turned off comes back when
    the lid opens. An output the owner turned off stays off. Kiosk (cage sizes its one window to the whole layout): only
    the main screen is on.

    Moving the dashboard (issue #2347): labwc 0.8.3 keeps a window on its output and has no command to move one, but it
    moves the windows of an output that goes away to the nearest one left (src/view.c, view_adjust_for_layout_change).
    When the main screen changes while the `previous` main screen is still on (the owner picked another one, or the
    chosen monitor came back), the previous one is turned off in the same call that puts the new one at 0,0, so its
    windows, the dashboard first, land on the new main screen; it is one of `ours`, so the next poll turns it back on
    to the right."""
    hs = heads(outputs)
    if main is None or main not in {o["name"] for o in hs}:
        return [], set(ours)
    on = {o["name"]: bool(o.get("enabled")) for o in hs}
    externals = any(not builtin(o) for o in hs)
    if kiosk:
        want = {n: n == main for n in on}
    else:
        want = {n: on[n] or n in ours for n in on}
        for o in hs:
            if closed and externals and builtin(o):
                want[o["name"]] = False
        if previous and previous != main and on.get(previous) and want.get(previous):
            want[previous] = False   # one poll off: labwc moves its windows to the main screen at 0,0
        want[main] = True
    keep_off = {n for n in on if not want[n] and (on[n] or n in ours)}
    args, x = [], 0
    for o in sorted(hs, key=lambda o: o["name"] != main):   # stable: the main screen first, then connector order
        n = o["name"]
        if not want[n]:
            if on[n]:
                args += ["--output", n, "--off"]
            continue
        pos = o.get("position") if isinstance(o.get("position"), dict) else {}
        if not on[n]:
            args += ["--output", n, "--on", "--pos", f"{x},0"]
        elif (pos.get("x"), pos.get("y")) != (x, 0):
            args += ["--output", n, "--pos", f"{x},0"]
        x += logical_size(o)[0]
    return args, keep_off


def compositor_key(env, stat=os.stat):
    """Tells one compositor run from the next: the Wayland socket's path and inode (a new compositor makes a new one)."""
    path = os.path.join(env.get("XDG_RUNTIME_DIR", ""), env.get("WAYLAND_DISPLAY", ""))
    try:
        return f"{path}:{stat(path).st_ino}"
    except OSError:
        return path


def load_off(key, path=SCREENS_OFF, read=_read):
    """The outputs this program turned off in this compositor run; empty for another run or an unreadable file."""
    try:
        doc = json.loads(read(path))
    except (OSError, ValueError):
        return set()
    if not isinstance(doc, dict) or doc.get("compositor") != key or not isinstance(doc.get("off"), list):
        return set()
    return {n for n in doc["off"] if isinstance(n, str) and _NAME.match(n)}


def previous_main(key, path=MAIN_NOW, read=_read):
    """The main screen of the last step in this compositor run, or None (another run, or no file yet)."""
    try:
        doc = json.loads(read(path))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("compositor") != key:
        return None
    name = doc.get("connector")
    return name if isinstance(name, str) and _NAME.match(name) else None


def _write(path, text):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        pass   # no state folder (the display service is not running): the next poll starts from what it sees


def panel_power(env, action, panel, run=subprocess.run):
    try:
        return run([BIN["wlopm"], action, panel], env=env, capture_output=True, timeout=3, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def dark_panel_file(ready):
    return os.path.join(os.path.dirname(ready), "lid-dark-panel")


def wake_outputs(env, run=subprocess.run):
    """Wake immediately unless logind confirms that the laptop panel should stay dark."""
    if lid_closed(run) is not True:
        return 0 if panel_power(env, "--on", "*", run) else 1
    try:
        result = run([BIN["wlr-randr"], "--json"], env=env, capture_output=True, text=True, timeout=3, check=False)
        outputs = json.loads(result.stdout) if result.returncode == 0 else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return 1
    if not isinstance(outputs, list):
        return 1
    for output in heads(outputs):
        if not builtin(output) and output.get("enabled"):
            panel_power(env, "--on", output["name"], run)
    return 0


class LidEvents:
    """Wake the existing loop on logind lid changes, including a close and reopen between polls, and when the gateway
    asks for the lock or says that the seat ended."""

    def __init__(self, conf=CONF):
        from gi.repository import Gio, GLib

        self.glib = GLib
        self.loop = GLib.MainLoop()
        self.closed_edge = self.stop_requested = self.woken = False
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.bus.set_exit_on_close(False)
        self.subscription = self.bus.signal_subscribe(
            "org.freedesktop.login1", "org.freedesktop.DBus.Properties", "PropertiesChanged",
            "/org/freedesktop/login1", "org.freedesktop.login1.Manager", Gio.DBusSignalFlags.NONE, self.changed, None)
        try:
            self.folder = Gio.File.new_for_path(conf).monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self.folder.connect("changed", self.told)
        except GLib.Error as exc:
            log(f"{conf} is not watched, it is read every {POLL:g} seconds: {exc}")
        for signum in (signal.SIGTERM, signal.SIGHUP):
            GLib.unix_signal_add(GLib.PRIORITY_HIGH, signum, self.request_stop, None)

    def request_stop(self, _data=None):
        self.stop_requested = True
        self.loop.quit()
        return True  # Keep handling these signals while serve() stops its children.

    def changed(self, _bus, _sender, _path, _interface, _signal, parameters, *_):
        closed = parameters.unpack()[1].get("LidClosed")
        if isinstance(closed, bool):
            self.closed_edge |= closed
            self.loop.quit()

    def told(self, _monitor, file, *_):
        if file.get_basename() in (LOCK_REQUEST, SEAT_ENDED):
            self.woken = True   # also when the loop is not asleep now: its next wait() returns at once
            self.loop.quit()

    def take_close(self):
        context = self.loop.get_context()
        for _ in range(8):
            if not context.iteration(False):
                break
        if self.stop_requested:
            raise SystemExit(0)  # Outside GLib's callback, so serve() unwinds and stops its children.
        edge, self.closed_edge = self.closed_edge, False
        return edge

    def wait(self, seconds):
        if self.stop_requested:
            raise SystemExit(0)

        if self.woken:
            self.woken = False
            return

        def expired(*_):
            self.loop.quit()
            return False

        timer = self.glib.timeout_source_new(int(seconds * 1000))
        timer.set_callback(expired)
        timer.attach(None)
        try:
            self.loop.run()
        finally:
            timer.destroy()
        self.woken = False
        if self.stop_requested:
            raise SystemExit(0)


def native_lid_events():
    try:
        from gi.repository import GLib
        try:
            return LidEvents()
        except GLib.Error:
            pass
    except (ImportError, OSError):
        pass
    log(f"logind lid events unavailable, polling every {POLL:g} seconds")
    return None


def external_screen_on(outputs):
    return any(not builtin(o) and o.get("enabled") for o in heads(outputs))


class DesktopLid:
    def __init__(self, ready, events=None):
        self.dark = dark_panel_file(ready)
        self.events = events
        self.covered = False

    def prepare(self, env, outputs, closed, cover=None):
        """Cover the sole internal output before its power or layout changes."""
        edge = self.events.take_close() if self.events is not None else False
        panel = any(builtin(o) for o in heads(outputs))
        external = external_screen_on(outputs)
        if (closed or edge) and panel and not external and not self.covered:
            if not (cover or cover_lid)(env):
                return False
            self.covered = True
        if not closed or external:
            self.covered = False
        return True

    def power(self, env, outputs, closed, run=subprocess.run):
        if closed and self.covered:
            panel = next((o["name"] for o in heads(outputs) if builtin(o)), None)
            if panel:
                _write(self.dark, panel + "\n")
                panel_power(env, "--off", panel, run)
        elif not closed:
            try:
                panel = _read(self.dark).strip()
            except OSError:
                return
            if _NAME.fullmatch(panel) and lid_closed(run) is False and panel_power(env, "--on", panel, run):
                try:
                    os.unlink(self.dark)
                except FileNotFoundError:
                    pass


def follow_screens(env, conf=CONF, run=subprocess.run, kiosk=False, state=STATE, stat=os.stat, desktop_lid=None):
    """One step of the main-screen rule (issue #2347): ask logind for the lid, read the outputs, put the main screen
    at 0,0 (kiosk: alone) and publish it. Returns the main screen's connector, or None."""
    try:
        r = run([BIN["wlr-randr"], "--json"], env=env, capture_output=True, text=True, timeout=10, check=False)
        outputs = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not isinstance(outputs, list):
        return None
    sensed = lid_closed(run)
    closed = sensed is True
    off_file, key = f"{state}/screens-off.json", compositor_key(env, stat)
    if desktop_lid is not None:
        if sensed is None or not desktop_lid.prepare(env, outputs, closed):
            return previous_main(key, f"{state}/main.json")
    ours = load_off(key, off_file)
    # Only an enabled external screen can replace the built-in panel in the closed-lid layout.
    layout_closed = closed and (desktop_lid is None or external_screen_on(outputs))
    main = main_screen(outputs, layout_closed, choice(conf), ours)
    args, keep_off = screen_plan(outputs, main, layout_closed, ours, kiosk, previous_main(key, f"{state}/main.json"))
    if args:
        try:
            r = run([BIN["wlr-randr"], *args], env=env, capture_output=True, text=True, timeout=10, check=False)
            done = r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            done = False
        if not done:
            return main
        print(f"display: main screen {main} (lid {'closed' if closed else 'open'}{', kiosk' if kiosk else ''}): "
              f"wlr-randr {' '.join(args)}", file=sys.stderr, flush=True)
    if keep_off != ours:
        _write(off_file, json.dumps({"compositor": key, "off": sorted(keep_off)}) + "\n")
    if desktop_lid is not None:
        desktop_lid.power(env, outputs, closed, run)
    hs = {o["name"]: o for o in heads(outputs)}
    _write(f"{state}/main.json", json.dumps({"connector": main, "id": monitor_id(hs[main]) if main in hs else None,
                                              "lid_closed": closed, "kiosk": kiosk, "compositor": key}) + "\n")
    return main


def is_kiosk(env, find=lambda: own_swaylocks(name="cage")):
    """True when the compositor is cage (one window, stretched over every screen): onemind-kiosk.service's, in its own
    runtime directory, or the desktop session's kiosk mode (onemind-desktop kiosk), which runs cage as this user."""
    return env.get("XDG_RUNTIME_DIR") == RUNTIMES[0] or bool(find())


def arrange(find=wayland, run=subprocess.run, sleep=time.sleep, tries=20, pause=0.5, base=None):
    """`onemind-display arrange`: run once in the session before its first window (labwc's autostart, the kiosk), so
    the dashboard opens on the main screen. Inside a session it uses that session's display; waits up to tries x pause
    seconds for the compositor to list an output. Always 0: a screen that cannot be arranged must still start."""
    base = os.environ if base is None else base
    own = (base["XDG_RUNTIME_DIR"], base["WAYLAND_DISPLAY"]) if base.get("XDG_RUNTIME_DIR") and base.get(
        "WAYLAND_DISPLAY") else None
    for n in range(tries):
        found = own or find()
        if found is not None:
            env = dict(base, XDG_RUNTIME_DIR=found[0], WAYLAND_DISPLAY=found[1])
            if follow_screens(env, run=run, kiosk=is_kiosk(env)) is not None:
                return 0
        if n + 1 < tries:
            sleep(pause)
    print("display: no output to arrange; the session starts as it is", file=sys.stderr)
    return 0


def serve(conf=CONF, sleep=time.sleep, spawn=start_program, run=captured, find=wayland, rounds=None,
          screens=None, idle_default=None, until_gone=False, running=lambda: own_swaylocks(), set_with=None,
          watch_seat=None, desktop_ready=None, read_seat=desktop_seat, acknowledge=post, desktop_lid=None,
          cover_request=None):
    """Follow the settings and the screens until stopped. rounds limits the loop for tests; screens replaces
    follow_screens in them. until_gone (the desktop session's own loop, issue #2384): return once the compositor
    is gone instead of waiting for the next one. set_with (WO-70): how the brightness is set, when not
    with brightnessctl. cover_request: session's own RequestCover, which outlives this call."""
    options = {k: v for k, v in (("idle_default", idle_default), ("set_with", set_with)) if v is not None}
    children, last, seen, n, main = [], object(), None, 0, object()
    idle_child, idle_key, verified_idle = None, None, False
    screens = screens or (lambda env: follow_screens(env, conf, kiosk=is_kiosk(env), desktop_lid=desktop_lid))
    wait = desktop_lid.events.wait if desktop_lid is not None and desktop_lid.events is not None else sleep
    cover_request = cover_request or RequestCover()
    cover_request.follow(spawn, running, conf)
    reads_seat = bool(desktop_ready) or watch_seat is not None
    try:
        while rounds is None or n < rounds:
            n += 1
            sock = find()
            if sock is None and until_gone:
                return
            if sock is None:
                stop(children), children.clear()
                if idle_child is not None:
                    stop([idle_child])
                    idle_child = None
                last = main = object()  # the compositor went away: start over when it comes back
            else:
                env = dict(os.environ, XDG_RUNTIME_DIR=sock[0], WAYLAND_DISPLAY=sock[1])
                seat = cover_request.seat = read_seat() if reads_seat else None
                if watch_seat is not None:
                    watch_seat(seat)
                # A failed gateway read cannot reset an already-running native idle clock. It also never renews
                # the browser lease, so the normal dashboard refusal remains available when verification expires.
                profile, seconds = None, idle_key if seat is None and idle_key else 0
                if desktop_ready and seat and seat.get("state") in ("live", "locked") and not seat.get("pending"):
                    candidate, value = seat.get("profile"), seat.get("idle_seconds")
                    if (isinstance(candidate, str) and re.fullmatch(r"[0-9a-f]{32}", candidate)
                            and type(value) is int and 0 < value <= 7200):
                        profile, seconds = candidate, value
                sig = signature(conf)
                now_main = screens(env)   # issue #2347: every poll, so a plugged or unplugged screen follows the rule
                fresh = sock != seen or sig != last
                reload = fresh or any(c.poll() is not None for c in children)
                idle_restart = bool(desktop_ready) and (fresh or seconds != idle_key
                                                        or (idle_child is not None and idle_child.poll() is not None))
                if reload or idle_restart:
                    longrun, once = commands(conf, **options)
                if reload:
                    stop(children)
                    children.clear()
                    seen, last, main = sock, sig, now_main
                    publish(env)
                    for argv in once if fresh else ():   # not again because a helper ended: one attempt per save or start
                        set_level(argv, env, run)
                    for argv in longrun:
                        if not desktop_ready or argv[0] != BIN["swayidle"]:
                            children.append(spawn(argv, env=env))
                if idle_restart:
                    if idle_child is not None:
                        stop([idle_child])
                    idle_child, idle_key, verified_idle = None, seconds, False
                    idle_argv = next((arg for arg in longrun if arg[0] == BIN["swayidle"]), None)
                    if idle_argv is not None:
                        argv, verified_idle = desktop_idle_config(idle_argv, desktop_ready, seconds,
                                                                lid_guard=desktop_lid is not None)
                        try:
                            idle_child = spawn(argv, env=env)
                        except OSError:
                            verified_idle = False
                            idle_key = None
                elif profile and verified_idle and idle_child is not None:
                    covered = seat.get("state") == "locked" and desktop_idle_covered(env)
                    acknowledge("/v1/auth/screen/handoff/idle-active",
                                {"profile": profile, "seconds": seconds, "covered": covered}, timeout=0.5)
                if now_main != main:
                    main = now_main
                    publish(env)          # the gateway's monitor list follows a plug, an unplug or a new main screen
                # The gateway already locked the sessions. The request is read last: an unlock during this look took it away.
                cover_request(env, lock_requested(conf), seat, reads_seat)
            wait(cover_request.pause())
    finally:
        stop(children)
        if idle_child is not None:
            stop([idle_child])


def desktop_idle_covered(env):
    """The verified lock window publishes this process record only after compositor lock."""
    try:
        return still_runs(read_note(env)["window"], names=LOCK_NAMES)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def own_session(env):
    """(runtime dir, socket name) of the session this program runs in, while its socket is there; else None."""
    runtime, display = env.get("XDG_RUNTIME_DIR"), env.get("WAYLAND_DISPLAY")
    if not runtime or not display or "/" in display:
        return None
    return (runtime, display) if os.path.exists(os.path.join(runtime, display)) else None


def desktop_lock_showing(env):
    try:
        note = read_note(env)
        return still_runs(note["window"], names=LOCK_NAMES) or still_runs(note["keeper"])
    except NO_NOTE:
        return False


class EndedSeatCover:
    """Lock the screen of a seat that ended, or end its session: the desktop is not there SEAT_SHUT seconds after the end.
    One call stays with its lock until one of the two is true, so it needs no second answer from the gateway and never
    starts a second lock beside its own. A keeper counts for nothing: only a lock that the compositor confirmed does."""

    def __init__(self, start=start_program, covered=desktop_idle_covered, end=end_session, pause=time.sleep,
                 now=time.monotonic, ended_ago=seat_ended_ago):
        self.start, self.covered, self.end, self.pause, self.now, self.ended_ago = start, covered, end, pause, now, ended_ago
        self.open_until = now()    # the last time that nothing had to be covered, or that it was

    def look(self, seat):
        """Every answer about the seat comes by here first. No answer says nothing about the end."""
        if seat and seat.get("state") not in ("ended", "switching"):
            self.open_until = self.now()

    def __call__(self, env):
        now = self.now()
        longest = now - self.open_until
        ago = self.ended_ago()
        # Only a note of this end counts; without one, or after a change of the clock, take the longest it can have been.
        deadline = now + SEAT_SHUT - (ago if ago is not None and 0 <= ago <= longest else longest)
        keeper = status = None
        while not self.covered(env):
            status = keeper.poll() if keeper is not None else None
            if status == LOCK_HELD:    # swaylock's word that the compositor is locked already
                break
            if self.now() >= deadline:
                log(f"no lock came up {SEAT_SHUT:g} seconds after the seat ended; the session ends")
                self.end(env)
                return False
            if keeper is None or status is not None:
                try:
                    keeper = self.start(SWAYLOCK, env=env)
                except OSError as exc:
                    log(f"the lock did not start: {exc}")
            self.pause(SEAT_LOOK)
        self.open_until = self.now()
        return True


def confirmed_lock(env):
    """True while a window runs that this session's own compositor said has locked the screen (note_lock). The name of a
    process, or the note of another session, is not that word."""
    here = this_compositor(env)
    try:
        ours = (here is None or here[2] is not None) and read_note(env).get("compositor") == here
        return ours and desktop_idle_covered(env)
    except (*NO_NOTE, AttributeError):
        return False


def keeper_there(env):
    """True while the keeper that this session's lock was written down with still runs. When its window died, it puts up a
    new one. After a window that opened the screen it ends."""
    here = this_compositor(env)
    try:
        note = read_note(env)
        return (here is None or here[2] is not None) and note.get("compositor") == here and still_runs(note["keeper"])
    except (*NO_NOTE, AttributeError):
        return False


class RequestCover:
    """Follow the gateway's lock request until it is met; one call for each look of serve().

    Only a lock that the compositor of this session confirmed meets a request (confirmed_lock). A desktop that has none in
    time ends its session. After setup that time is SEAT_SHUT, as in EndedSeatCover: nobody works there yet. An owner's
    lock may find somebody's open work, so it gets the keeper's own time (WINDOW_WAIT): the sign-in screen's turn, then
    swaylock's. A lock that was started, its exit code LOCK_HELD, a process with a lock's name, or a newer request does
    not stop the clock, nor does a new start of serve(): session keeps this object.

    The gateway removes a request when the box's own lock sent its id with an accepted password. A request that goes away
    before any lock met it was not answered at a lock, so it still counts. The lock that was started here for it, when it
    came up and was opened, is an answer too. A live desktop is none: another password can make it live. It only shows
    that a request from before this loop is an old one. A lock that cannot start is tried again at the next look; after
    RELOCKS times in a row the session ends. The kiosk has no session to end: it only gets its lock.

    A confirmed lock can lose its window, for example when the sign-in program dies. Its keeper then gets WINDOW_WAIT for a
    new one, counted from the last look that saw the lock; nothing is started beside it. After RELOCKS windows in a row
    that did not last (STEADY), as the keeper counts them, the session ends."""

    def __init__(self, covered=confirmed_lock, relocks=keeper_there):
        self.covered, self.relocks = covered, relocks
        self.shown = None    # the request that a confirmed lock met, the first and the last look at that lock
        self.lost, self.relock_by = 0, None    # its windows that went away in a row; until when its keeper has for a new one
        self.keepers = []    # the locks started here that still run, each with the request it was started for
        self.before = self.answered = self.unmet = None    # unmet: the request that waits for its lock
        self.failed = 0
        self.looked = time.monotonic()    # the last look
        self.since = self.deadline = None    # of the unmet request: the first look at it, and when the session ends
        self.started = False
        self.seat = None    # what the gateway said in this look; again() needs it when the look fails after that
        self.obligation = None  # latest pending gateway record, kept through incomplete reads
        self.legacy_pending = None  # an observed exact id (if available) and its cutoff during migration
        self.refresh_request = False

    def follow(self, start, running, conf):
        self.start, self.running, self.conf = start, running, conf
        if not self.started:
            self.started, self.before = True, lock_requested(conf)
            if self.before is REQUEST_UNAVAILABLE:
                self.before = REQUEST_CORRUPT

    def pause(self):
        """Seconds until the next look: sooner when the time of an unmet request is up before that."""
        until = self.deadline if self.relock_by is None else self.relock_by
        left = until - time.monotonic() if until is not None else POLL
        interval = SEAT_LOOK if self.refresh_request else POLL
        return min(interval, left) if left > 0 else interval

    def wanted(self, request, seat, reads_seat):
        if request is None or request == self.answered:
            return False
        if not reads_seat:
            return request != self.before    # the kiosk follows the requests that come after this start
        if request != self.before or request == self.unmet:
            return True
        # From before this start: only on the gateway's word that nobody has the desktop and somebody can open the lock.
        state = seat.get("state") if seat else None
        return bool(seat) and state != "live" and (state != "waiting" or seat.get("enrolled") is True)

    def met(self):
        self.unmet = self.since = self.deadline = self.shown = self.relock_by = None
        self.failed, self.lost, self.looked = 0, 0, time.monotonic()

    def time_for(self, request, seat, now):
        """When the session ends for want of this request's lock. Without the gateway's word what kind it is, only a desktop
        that somebody has gets the longer time."""
        word = request[2] if isinstance(request, tuple) and len(request) == 3 else request_word(self.conf)
        owners = word[0] == "owner" if word and word[0] else bool(seat) and seat.get("state") in ("live", "locked")
        # The request's own time counts when it can be right; else take the longest that it can have been there.
        longest, ago = now - self.looked, time.time() - request[0] / 1e9
        return now - (ago if 0 <= ago <= longest else longest) + (WINDOW_WAIT if owners else SEAT_SHUT)

    def remember_legacy(self, request, limit):
        number = request[2][1] if isinstance(request, tuple) and len(request) == 3 else None
        if self.legacy_pending:
            limit = min(limit, self.legacy_pending[1])
        self.legacy_pending = (number, limit)

    def again(self, env, reads_seat):
        """The look at the request that a system error in serve took away: an open request and its clock need no other
        part of the look. An error here too leaves it to the next one."""
        try:
            self(env, lock_requested(self.conf), self.seat, reads_seat)
        except OSError:
            pass

    def read_obligation(self, request):
        if self.obligation or request is REQUEST_UNAVAILABLE or isinstance(request, tuple) and len(request) == 4:
            request, answers, stable = lock_evidence(self.conf, request)
            if not stable:
                self.refresh_request = True
                # A changing file cannot release or postpone a known cutoff. Only an
                # authenticated receipt naming its exact id can settle it in this look.
                boot, _ = lock_boot_clock()
                if self.obligation and request_answered(answers, self.obligation, boot, missing=True):
                    self.obligation = self.legacy_pending = None
                    self.met()
                known = self.obligation
                if known is None:
                    known = next((pending for pending in request
                                  if not request_answered(answers, pending, boot, missing=True)), None)
                if known is not None and known[3] is not None:
                    self.obligation = known
                return known
        elif self.legacy_pending or isinstance(request, tuple) and len(request) == 3:
            answers = lock_answer(self.conf)
        else:
            return request
        incoming = isinstance(request, tuple) and len(request) == 4
        legacy_number = request[2][1] if isinstance(request, tuple) and len(request) == 3 else None
        boot, _ = lock_boot_clock()
        latest_answered = incoming and request_answered(answers, request, boot)
        if self.legacy_pending and boot != "-":
            number, _ = self.legacy_pending
            if number and (boot, 0, number, number, ()) in answers:
                self.legacy_pending = None
                self.met()
            elif not number and request is None and self.unmet is None:
                # An old request without an id has no receipt. A confirmed lock met it, and then the gateway took it
                # away for an accepted password. Its time does not count for a later request.
                self.legacy_pending = None
        if self.obligation and request_answered(answers, self.obligation, boot,
                                                missing=request is None or latest_answered):
            self.obligation = None
            self.legacy_pending = None  # the authenticated durable answer settles the carried cutoff as well
            self.met()
        if incoming:
            if latest_answered:
                request = None
            elif request[3] is not None:
                self.obligation = request
            else:
                return request  # malformed evidence may tighten the cutoff, but cannot replace the known id
        elif legacy_number and boot != "-" and (boot, 0, legacy_number, legacy_number, ()) in answers:
            request = None
        elif request is REQUEST_UNAVAILABLE:
            if self.obligation is None and self.unmet is None:
                return REQUEST_CORRUPT
            request = self.unmet
        return self.obligation if self.obligation is not None else request

    def saw_lock(self, request, now):
        first = self.shown[1] if self.shown and self.relock_by is None else now
        self.shown, self.relock_by, self.failed = (request[2:], first, now), None, 0

    def comes_back(self, env, request, now):
        """The confirmed lock of this request lost its window, and its keeper still has time to put up a new one."""
        if self.shown is None or self.shown[0] != request[2:] or not self.relocks(env):
            return False
        if self.relock_by is None:
            _, first, last = self.shown
            self.lost = 1 if last - first >= STEADY else self.lost + 1
            self.relock_by = last + WINDOW_WAIT
        if now < self.relock_by and self.lost <= RELOCKS:
            return True
        self.deadline = min(self.deadline, now)
        return False

    def answered_since(self, request):
        """The last read before the session ends: a password accepted during this look is recognized. The gateway records it
        before the lock opens. Only the exact answer of this boot counts, and only while no other request came."""
        answers, current = lock_answer(self.conf), lock_requested(self.conf)
        return current in (None, request) and request_answered(answers, request, lock_boot_clock()[0])

    def __call__(self, env, request, seat, reads_seat):
        self.seat = None
        self.refresh_request = False
        if reads_seat:
            request = self.read_obligation(request)
        elif request is REQUEST_UNAVAILABLE:
            request = REQUEST_CORRUPT
        durable = reads_seat and isinstance(request, tuple) and len(request) == 4
        still, opened = [], False
        for keeper, shown in self.keepers:
            status = keeper.poll()
            if status is None:
                still.append((keeper, shown))
                continue
            if status == 0 and not durable:
                opened = True
                if shown == request:
                    self.answered = request
            # LOCK_HELD is no failed start, and no cover either: swaylock 1.8.2 also ends with 2 when its connection fails.
            self.failed = self.failed + 1 if status not in (0, LOCK_HELD) else 0
        self.keepers = still
        if request is None and reads_seat and not opened:
            request = self.unmet
        if not durable and not self.wanted(request, seat, reads_seat):
            self.met()
            return
        now = time.monotonic()
        covered = self.covered(env)
        if covered and not durable:
            if reads_seat and request != self.unmet:
                self.remember_legacy(request, self.time_for(request, seat, now))
            self.met()
            return
        self.since = now if self.since is None else self.since
        if durable:
            boot, tick = lock_boot_clock()
            recorded_boot, deadline, _, _ = request[2]
            left = (deadline - tick) / 1e9
            limit = now + left if boot == recorded_boot and boot != "-" and left <= WINDOW_WAIT else now
            if self.legacy_pending:
                limit = min(limit, self.legacy_pending[1])
            self.deadline = limit if self.deadline is None else min(self.deadline, limit)
        elif reads_seat and request != self.unmet:
            limit = self.time_for(request, seat, now)
            self.deadline = limit if self.deadline is None else min(limit, self.deadline)    # never later for a newer one
            self.remember_legacy(request, self.deadline)
        self.unmet, self.looked = request, now
        if covered:
            self.saw_lock(request, now)
            return
        if durable and self.comes_back(env, request, now):
            return
        if self.deadline is not None and now >= self.deadline:
            if durable and not self.refresh_request and self.answered_since(request):
                self.obligation = self.legacy_pending = None
                self.met()
                return
            log("no lock came up in time after it was asked for; the session ends")
            end_session(env)
            return
        if self.refresh_request:
            return
        if any(shown == request for _, shown in still):
            return    # it is starting; it ends the session itself when it cannot lock
        # A process with a lock's name may be a window that is closing. That takes one look; then it is not waited for.
        if self.failed < RELOCKS and (now - self.since >= POLL or not self.running()):
            try:
                keeper = self.start(SWAYLOCK, env=env)
                if keeper is not None:
                    self.keepers.append((keeper, request))
            except OSError as exc:
                self.failed += 1
                log(f"the lock that was asked for did not start: {exc}")
        if self.failed >= RELOCKS:
            self.failed = 0
            log("the lock that was asked for cannot be shown; the session ends")
            end_session(env)


class AgedSeatCover:
    """An age lock lets the supervised keeper finish starting without tearing down work."""

    def __init__(self, start=start_program, covered=desktop_idle_covered):
        self.start = start
        self.covered = covered
        self.keeper = None

    def __call__(self, env):
        if self.covered(env):
            return True
        if self.keeper is not None:
            status = self.keeper.poll()
            if status is None:
                return False
            self.keeper = None
            if status == LOCK_HELD:
                return True
        try:
            self.keeper = self.start(SWAYLOCK, env=env)
        except OSError:
            pass  # The next observation can retry. Only the keeper ends a desktop it cannot lock.
        return False


def finish_setup_cover(env, seat, cover):
    """Close the one compositor that opened for setup. A gateway reply cannot unlock it or grant native rights."""
    if not seat or seat.get("state") != "waiting" or seat.get("enrolled") is not True or seat.get("pending"):
        return
    marker = setup_marker(env)
    if marker.exists() and cover(env):
        marker.unlink(missing_ok=True)
        log("first-owner setup finished; the desktop is covered for native sign-in")


def cover_lid(env, request=lock, covered=desktop_idle_covered, end=end_session):
    if request(env, running=lambda: covered(env)) in (0, LOCK_HELD):
        return True
    end(env)
    return False


def request_desktop_restart(env, nonce, post=post):
    from onemind_desktop_lifecycle import marker, seat_directory, write_marker
    from onemind_screen_handoff import publication_lock

    directory = seat_directory(env)
    in_flight = directory / "desktop-restart-in-flight"
    # The switch keeper holds this same lock until it has an authenticated
    # cleanup acknowledgment. Arm the old compositor before contacting the hub.
    with publication_lock(directory / "screen-ready", "desktop-switch-keeper", nonblocking=True):
        prior = marker(in_flight)
        if prior is not None and prior != nonce:
            return False
        if prior is None:
            write_marker(in_flight, nonce)
        status, _ = post("/v1/auth/screen/handoff/restart", {"nonce": nonce}, timeout=1.5)
        if status == 204:
            return True
        if status == 208:
            write_marker(directory / "desktop-restart-exhausted", nonce)
            if prior is None:   # This is the fresh compositor, not a retry after a lost reply.
                in_flight.unlink()
            return True
        if status == 404 and prior is None:
            in_flight.unlink()  # Cleanup won first, so the gateway did not schedule a restart.
        return False


def session(env, serve=serve):
    """`onemind-display session` (issue #2384), started by the desktop's autostart after boot-lock: the service's loop
    run inside the session, for this session's socket only, ending when that compositor ends. 1 outside a session."""
    if own_session(env) is None:
        print("display: no WAYLAND_DISPLAY in XDG_RUNTIME_DIR: not inside a screen session", file=sys.stderr)
        return 1
    desktop_ready = env.get("ONEMIND_SCREEN_READY") if env.get("ONEMIND_DESKTOP_MODE") == "desktop" else None
    desktop_lid = DesktopLid(desktop_ready, native_lid_events()) if desktop_ready else None
    cover_request = RequestCover()    # one for every start of serve below: an open request and its clock go on

    def follow(watch_seat=None):
        options = {"cover_request": cover_request, **({"desktop_ready": desktop_ready} if desktop_ready else {})}
        if desktop_lid is not None:
            options["desktop_lid"] = desktop_lid
        if watch_seat is not None:
            options["watch_seat"] = watch_seat
        # A system error does not end the watch over a desktop that is still there. The request is looked at
        # after every error; the first one starts serve again at once, every later one after a pause.
        told = None
        while own_session(env) is not None:
            try:
                return serve(find=lambda: own_session(env), idle_default=DEFAULT_IDLE, until_gone=True,
                             set_with=logind_level, **options)
            except OSError as exc:
                first, line = told is None, f"the screen's loop failed and starts again: {exc}"
            if line != told:
                log(line)
            told = line
            if own_session(env) is not None:
                cover_request.again(env, bool(desktop_ready) or watch_seat is not None)
                if not first:
                    time.sleep(cover_request.pause())

    address = seat_socket(env) if desktop_ready else None
    if address is None:
        follow()
        return 0
    # The installed display script runs with Python's isolated mode.
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from onemind_desktop_lifecycle import SeatEnd, seat_operation
    from onemind_sound import SoundReport

    lifecycle = SeatEnd(env, restart=lambda _state, nonce: request_desktop_restart(env, nonce))
    cover_age = AgedSeatCover()
    events = desktop_lid.events
    cover_end = EndedSeatCover(pause=events.wait if events is not None else time.sleep)

    sound = SoundReport(env)   # WO-91: in a thread of its own, so nothing here waits for it

    def observe(seat):
        sound.observe(seat)
        cover_end.look(seat)
        finish_setup_cover(env, seat, cover_end)
        lifecycle.observe(seat, cover_end, cover_age=cover_age)

    try:
        with seat_operation(env, "seat-server-lock"):
            if os.path.lexists(address):
                if not stat.S_ISSOCK(os.lstat(address).st_mode):
                    raise OSError("unsafe seat socket")
                os.unlink(address)  # The exclusive keeper lock identifies this as a stale socket.
            with socketserver.UnixStreamServer(address, SeatStatusRequest) as server:
                server.seat_env = env
                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                sound.start()
                try:
                    follow(observe)
                finally:
                    sound.stop()
                    server.shutdown()
    except BlockingIOError:
        return 1  # Another keeper already serves this compositor.
    except OSError:
        # Keep covering ended sessions even if launches cannot reach the keeper.
        follow(observe)
    return 0


def main(argv):
    if argv[:1] == ["shot"] and len(argv) == 2:
        found = wayland()
        if found is None:
            print("display: no compositor is running", file=sys.stderr)
            return 1
        return screenshot(argv[1], dict(os.environ, XDG_RUNTIME_DIR=found[0], WAYLAND_DISPLAY=found[1]))
    if argv == ["lock"]:
        found = own_session(os.environ) or wayland()   # swayidle inside a session passes that session's display on
        if found is None:
            print("display: no compositor is running", file=sys.stderr)
            return 1
        return lock(dict(os.environ, XDG_RUNTIME_DIR=found[0], WAYLAND_DISPLAY=found[1]))
    if argv[:1] == ["lock-catch-up"] and len(argv) == 2 and argv[1] in ("ours", "theirs"):
        catch_up(argv[1] == "ours")
        return 0
    if argv == ["unlock"]:
        return unlock()
    if argv == ["wake-outputs"]:
        return wake_outputs(dict(os.environ))
    if argv == ["arrange"]:
        return arrange()
    if argv == ["boot-lock"]:
        return boot_lock(dict(os.environ))
    if argv == ["boot-open"]:
        boot_open()
        return 0
    if argv == ["lock-keeper"]:
        return keep_locked(dict(os.environ))
    if argv in (["brightness-up"], ["brightness-down"]):
        return brightness_key(argv == ["brightness-up"], dict(os.environ))
    if argv == ["session"]:
        for sig in (signal.SIGTERM, signal.SIGHUP):   # the session ends: serve()'s finally stops the children
            signal.signal(sig, lambda *_: sys.exit(0))
        return session(dict(os.environ))
    if argv:
        print("usage: onemind-display [shot PATH | lock | lock-catch-up ours|theirs | lock-keeper | unlock |"
              " arrange | boot-lock | boot-open | session | brightness-up | brightness-down]", file=sys.stderr)
        return 2
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # systemd stop: serve()'s finally stops the children
    serve(idle_default=DEFAULT_IDLE)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
