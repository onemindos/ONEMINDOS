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

UNVERIFIED on hardware: only the programs' behaviour on headless labwc is measured (research/DEBIAN-PACKAGES.md); cage's
support for output power management, a real backlight and kanshi matching a real monitor are checked on the Dell.
"""
import glob, http.client, json, os, re, signal, subprocess, sys, syslog, threading, time, urllib.error, urllib.request

CONF = "/data/onemind/display"
STATE = "/run/onemind-display"
RUNTIMES = ("/run/onemind-kiosk", "/run/user/965")  # cage's runtime directory; the greetd desktop session of the same user
POLL = 3.0
BIN = {"swayidle": "/usr/bin/swayidle", "kanshi": "/usr/bin/kanshi", "wlr-randr": "/usr/bin/wlr-randr",
       "brightnessctl": "/usr/bin/brightnessctl", "grim": "/usr/bin/grim", "swaylock": "/usr/bin/swaylock",
       "busctl": "/usr/bin/busctl"}
GATEWAY = "http://127.0.0.1:8080"
LOCK_REQUEST = "lock-request"   # written by the gateway when an owner locks the screen from anywhere
# Daemonize once locked, show failed attempts, OneMind dark. Live bug 2026-12-13 (Latitude 5540): the start-up lock
# showed only the plain dark colour (swaylock draws its ring only after a key), so a locked box looked dead or broken.
# --indicator-idle-visible (swaylock 1.8.2, swaylock(1)) keeps the ring on screen at rest: a lock screen at a glance.
# The ring is OneMind teal; its inside and line are the background colour, so the screen stays the locked colour
# outside one thin ring (test/qemu/firstboot.py LOCKED_SHARE: 98 % of the pixels, which the ring does not reach).
SWAYLOCK = [BIN["swaylock"], "-f", "-F", "-c", "0b0f14", "--indicator-idle-visible", "--indicator-radius", "60",
            "--indicator-thickness", "8", "--ring-color", "4cad98ff", "--inside-color", "0b0f14ff",
            "--line-color", "0b0f14ff", "--separator-color", "00000000", "--text-color", "eaf5f3ff"]
MAX_PASSWORD = 1024
# Issue #2330: written by onemind-firstboot once the box has a role (0644 in a 0711 folder); until then the setup
# wizard, not the gateway, answers on loopback.
CONFIGURED = "/data/onemind/firstboot/state.json"
BOOT_TRIES, BOOT_PAUSE = 90, 2.0  # wait up to 3 minutes for the gateway at boot, then lock anyway
CATCH_UP_FIRST, CATCH_UP_MAX = 1.0, 30.0  # lock-catch-up: the first pause, doubling up to this, until the gateway answers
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


def post(path, body, opener=urllib.request.urlopen, timeout=10):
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


NO_ROLE_ASK = 3.0  # lock with no role file: how long to ask the gateway whether an owner exists anyway


def lock(env, run=subprocess.run, running=lambda: own_swaylocks(), is_configured=None, later=None, ask=None):
    """swayidle's lock command (issue #2384): fail closed. On a box with a role, show swaylock at once, before and
    whatever the gateway answers; a screen that is already locked (the start-up lock, an owner's lock) is not locked
    twice. Then hand the gateway's side to a detached `lock-catch-up`, so this returns as soon as the screen is locked
    (swayidle -w waits for its before-sleep command). A box with no role yet stays open: its setup runs on this screen.
    Unless the gateway says someone has a password: a box with an owner whose role file is lost never idles open.
    That one question waits at most NO_ROLE_ASK seconds; only on a box without the role file, and never before the
    setup screen (this runs after idle time only)."""
    if not (is_configured or configured)():
        status, body = (ask or (lambda: post("/v1/auth/screen/lock", {}, timeout=NO_ROLE_ASK)))()
        if not (status == 200 and body.get("lock_screen") is True):
            print("display: the box has no role yet: its setup runs on this screen, so it does not lock", file=sys.stderr)
            return 0
        print("display: no role file, but the gateway says someone has a password: the screen locks", file=sys.stderr)
        if running():
            return 0
        try:
            return run(SWAYLOCK, env=env, check=False, timeout=60).returncode   # the gateway's side is already done
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"display: swaylock did not start: {exc}", file=sys.stderr)
            return 1
    code, ours = 0, False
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


def catch_up(ours, post=post, sleep=time.sleep, running=lambda: own_swaylocks(), kill=os.kill,
             first=CATCH_UP_FIRST, cap=CATCH_UP_MAX):
    """`lock-catch-up`: the gateway's side of an idle lock that is already on the screen. Retry while the gateway does
    not answer (no answer, or a 5xx), doubling the pause up to cap; stop once it answered, or once no swaylock runs any
    more (it was unlocked, which took the gateway: a late lock would lock the screen again). On the gateway's word that
    nobody has a password, lift the swaylock this lock showed (`ours`), as boot-open does. Returns the last status."""
    pause, status = first, 0
    while True:
        status, body = post("/v1/auth/screen/lock", {})
        if status == 200:
            if body.get("lock_screen") is False and ours:
                for pid in running():
                    try:
                        kill(pid, signal.SIGUSR1)
                    except OSError:
                        pass
                print("display: nobody has a password yet: the idle lock is lifted", file=sys.stderr)
            return status
        if status and status < 500:
            print(f"display: the gateway refused the screen's lock ({status}); the screen stays locked", file=sys.stderr)
            return status
        sleep(pause)
        pause = min(pause * 2, cap)
        if not running():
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


def boot_lock(env, run=subprocess.run, is_configured=configured):
    """Issue #2330: lock the box's screen the moment the desktop session starts, before the bar or any app. 0 when
    the session may go on (locked, or open because the box has no role yet); then ONEMIND_SCREEN_READY is written and
    the launchers open. Not 0 when swaylock could not lock: autostart then ends the session, and greetd shows the safe
    screen. It never waits for the gateway: `boot-open` asks it afterwards, with the lock already up."""
    ready = env.get("ONEMIND_SCREEN_READY")
    if not ready or not env.get("WAYLAND_DISPLAY"):
        print("display: no ONEMIND_SCREEN_READY or WAYLAND_DISPLAY: not a OneMind desktop session", file=sys.stderr)
        return 1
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
    return 0


def own_swaylocks(proc="/proc", uid=None, name="swaylock"):
    """The pids of this user's swaylock processes (swaylock -f forks, so its pid is not known otherwise), or of the
    program `name`."""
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
        if comm == name and owner == uid:
            pids.append(int(entry))
    return pids


def boot_open(post=post, sleep=time.sleep, is_configured=configured, find=own_swaylocks, kill=os.kill,
              tries=BOOT_TRIES, pause=BOOT_PAUSE):
    """Run in the background after boot-lock. The one case the start-up lock is lifted: the box has a role but no
    account has a password yet (the first owner is made on this screen), on the gateway's own word. SIGUSR1 is
    swaylock's documented "unlock and exit". Anything else (no answer, an error, someone has a password) keeps the
    lock; the password opens it once the gateway answers. True when it lifted the lock."""
    if not is_configured():
        return False  # boot-lock never locked
    status, body = 0, {}
    for n in range(tries):
        status, body = post("/v1/auth/screen/lock", {})
        if status == 200:
            break
        if n + 1 < tries:
            sleep(pause)
    if not (status == 200 and body.get("lock_screen") is False):
        return False
    for pid in find():
        try:
            kill(pid, signal.SIGUSR1)
        except OSError:
            pass
    print("display: nobody has a password yet: the start-up lock is lifted for the first owner's setup", file=sys.stderr)
    return True


def unlock(stdin=None, post=post):
    """swaylock's PAM helper: pam_exec's expose_authtok writes the password, NUL-terminated, to stdin. 0 = accepted."""
    raw = (stdin or sys.stdin.buffer).read(MAX_PASSWORD + 2)
    password = raw.split(b"\0", 1)[0].rstrip(b"\n").decode("utf-8", "replace")
    if not password or len(password) > MAX_PASSWORD:
        return 1
    status, _ = post("/v1/auth/screen/unlock", {"password": password})
    return 0 if status == 200 else 1


def lock_requested(conf=CONF, stat=os.stat):
    """Changes whenever the gateway asks the screen to lock (an owner locked it from anywhere)."""
    try:
        s = stat(f"{conf}/{LOCK_REQUEST}")
        return (s.st_mtime_ns, s.st_size)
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


def follow_screens(env, conf=CONF, run=subprocess.run, kiosk=False, state=STATE, stat=os.stat):
    """One step of the main-screen rule (issue #2347): ask logind for the lid, read the outputs, put the main screen
    at 0,0 (kiosk: alone) and publish it. Returns the main screen's connector, or None."""
    try:
        r = run([BIN["wlr-randr"], "--json"], env=env, capture_output=True, text=True, timeout=10, check=False)
        outputs = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not isinstance(outputs, list):
        return None
    closed = lid_closed(run) is True
    off_file, key = f"{state}/screens-off.json", compositor_key(env, stat)
    ours = load_off(key, off_file)
    main = main_screen(outputs, closed, choice(conf), ours)
    args, keep_off = screen_plan(outputs, main, closed, ours, kiosk, previous_main(key, f"{state}/main.json"))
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


def serve(conf=CONF, sleep=time.sleep, spawn=subprocess.Popen, run=captured, find=wayland, rounds=None,
          screens=None, idle_default=None, until_gone=False, running=lambda: own_swaylocks(), set_with=None):
    """Follow the settings and the screens until stopped. rounds limits the loop for tests; screens replaces
    follow_screens in them. until_gone (the desktop session's own loop, issue #2384): return once the compositor
    it served is gone instead of waiting for the next one. set_with (WO-70): how the brightness is set, when not
    with brightnessctl."""
    options = {k: v for k, v in (("idle_default", idle_default), ("set_with", set_with)) if v is not None}
    children, last, seen, n, main = [], object(), None, 0, object()
    screens = screens or (lambda env: follow_screens(env, conf, kiosk=is_kiosk(env)))
    asked = lock_requested(conf)  # a request from before this service started is not a new one
    try:
        while rounds is None or n < rounds:
            n += 1
            sock = find()
            if sock is None and until_gone and seen is not None:
                return
            if sock is None:
                stop(children), children.clear()
                last = main = object()  # the compositor went away: start over when it comes back
            else:
                env = dict(os.environ, XDG_RUNTIME_DIR=sock[0], WAYLAND_DISPLAY=sock[1])
                sig = signature(conf)
                now_main = screens(env)   # issue #2347: every poll, so a plugged or unplugged screen follows the rule
                fresh = sock != seen or sig != last
                if fresh or any(c.poll() is not None for c in children):
                    stop(children)
                    children.clear()
                    seen, last, main = sock, sig, now_main
                    publish(env)
                    longrun, once = commands(conf, **options)
                    for argv in once if fresh else ():   # not again because a helper ended: one attempt per save or start
                        set_level(argv, env, run)
                    children.extend(spawn(argv, env=env) for argv in longrun)
                elif now_main != main:
                    main = now_main
                    publish(env)          # the gateway's monitor list follows a plug, an unplug or a new main screen
                now = lock_requested(conf)
                if now != asked:
                    asked = now
                    if now is not None and not running():
                        spawn(SWAYLOCK, env=env)  # the gateway already locked the sessions; swaylock exits once unlocked
            sleep(POLL)
    finally:
        stop(children)


def own_session(env):
    """(runtime dir, socket name) of the session this program runs in, while its socket is there; else None."""
    runtime, display = env.get("XDG_RUNTIME_DIR"), env.get("WAYLAND_DISPLAY")
    if not runtime or not display or "/" in display:
        return None
    return (runtime, display) if os.path.exists(os.path.join(runtime, display)) else None


def session(env, serve=serve):
    """`onemind-display session` (issue #2384), started by the desktop's autostart after boot-lock: the service's loop
    run inside the session, for this session's socket only, ending when that compositor ends. 1 outside a session."""
    if own_session(env) is None:
        print("display: no WAYLAND_DISPLAY in XDG_RUNTIME_DIR: not inside a screen session", file=sys.stderr)
        return 1
    serve(find=lambda: own_session(env), idle_default=DEFAULT_IDLE, until_gone=True, set_with=logind_level)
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
    if argv == ["arrange"]:
        return arrange()
    if argv == ["boot-lock"]:
        return boot_lock(dict(os.environ))
    if argv == ["boot-open"]:
        boot_open()
        return 0
    if argv in (["brightness-up"], ["brightness-down"]):
        return brightness_key(argv == ["brightness-up"], dict(os.environ))
    if argv == ["session"]:
        for sig in (signal.SIGTERM, signal.SIGHUP):   # the session ends: serve()'s finally stops the children
            signal.signal(sig, lambda *_: sys.exit(0))
        return session(dict(os.environ))
    if argv:
        print("usage: onemind-display [shot PATH | lock | lock-catch-up ours|theirs | unlock | arrange | boot-lock | boot-open | session"
              " | brightness-up | brightness-down]", file=sys.stderr)
        return 2
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # systemd stop: serve()'s finally stops the children
    serve(idle_default=DEFAULT_IDLE)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
