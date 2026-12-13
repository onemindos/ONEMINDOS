# SPDX-License-Identifier: Apache-2.0
"""I17: the screen session's side of the display settings (core/onemind_core/display.py), run by onemind-display.service.

The gateway writes swayidle.conf, kanshi.conf and brightness in /data/onemind/display. This program runs as the kiosk user
next to the compositor (cage on the kiosk, labwc on the desktop): it finds the Wayland socket, publishes the monitors
(`wlr-randr --json`) for the gateway to read, starts swayidle (blank and wake through wlopm) and kanshi (monitor profiles),
sets the backlight through brightnessctl, and restarts them within seconds when the owner saves new settings. It reads
files and runs fixed programs with fixed arguments: no owner text ever reaches a shell. `shot PATH` takes a grim
screenshot of the screen, for the first-boot check.

Worklist 60, the screen lock: `lock` (swayidle's timeout command, and what follows an owner's lock from anywhere, the
gateway's `lock-request` file) asks the gateway to lock the screen's sessions (POST /v1/auth/screen/lock, loopback) and
then shows swaylock; `unlock` is swaylock's PAM helper (onemind-screen-unlock): it posts the typed password to
/v1/auth/screen/unlock and exits 0 only when the gateway accepted it. Before anyone has a password, or when the gateway
does not answer, the screen does not lock: nobody could unlock it.

Issue #2330, the screen starts locked: `boot-lock` runs first in the desktop session (labwc's autostart), before the
bar, the dashboard and any app. Once the box has a role it shows the same swaylock at once, without waiting for the
gateway, and the session's launchers stay shut until it is up (ONEMIND_SCREEN_READY, checked by onemind-desktop). If
swaylock cannot lock, the session ends to the safe screen. `boot-open` then asks the gateway in the background and
lifts the lock only on its word that no account has a password yet (the first owner is made on this screen, and
nobody could unlock it then). A gateway that does not answer keeps the lock; the password opens it once it is up.

Issue #1952, a laptop with its lid closed: the compositor keeps the closed panel on (wlroots does not read the lid), so
the desktop spans a panel nobody can see and new windows, the dashboard and its setup code first, open on it (labwc
places a window on the output under the pointer, which starts on the panel). `follow_lid` asks logind (LidClosed) every
poll: while the lid is closed and another monitor is on, it turns the built-in panel (eDP, LVDS or DSI) off with
wlr-randr, which moves its windows to that monitor; when the lid opens, or the last other monitor goes, it turns back
on only the panels it turned off. Monitor layouts the owner saved (kanshi profiles) are left alone.

UNVERIFIED on hardware: only the programs' behaviour on headless labwc is measured (research/DEBIAN-PACKAGES.md); cage's
support for output power management, a real backlight and kanshi matching a real monitor are checked on the Dell.
"""
import glob, json, os, signal, subprocess, sys, time, urllib.error, urllib.request

CONF = "/data/onemind/display"
STATE = "/run/onemind-display"
RUNTIMES = ("/run/onemind-kiosk", "/run/user/965")  # cage's runtime directory; the greetd desktop session of the same user
POLL = 3.0
BIN = {"swayidle": "/usr/bin/swayidle", "kanshi": "/usr/bin/kanshi", "wlr-randr": "/usr/bin/wlr-randr",
       "brightnessctl": "/usr/bin/brightnessctl", "grim": "/usr/bin/grim", "swaylock": "/usr/bin/swaylock",
       "busctl": "/usr/bin/busctl"}
GATEWAY = "http://127.0.0.1:8080"
LOCK_REQUEST = "lock-request"   # written by the gateway when an owner locks the screen from anywhere
SWAYLOCK = [BIN["swaylock"], "-f", "-F", "-c", "0b0f14"]  # daemonize once locked, show failed attempts, OneMind dark
MAX_PASSWORD = 1024
# Issue #2330: written by onemind-firstboot once the box has a role (0644 in a 0711 folder); until then the setup
# wizard, not the gateway, answers on loopback.
CONFIGURED = "/data/onemind/firstboot/state.json"
BOOT_TRIES, BOOT_PAUSE = 90, 2.0  # wait up to 3 minutes for the gateway at boot, then lock anyway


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


def commands(conf=CONF, have=lambda p: has_rule(p, "timeout"), kanshi_have=lambda p: has_rule(p, "profile"), level=brightness):
    """Every command the session runs for the settings in conf, as argument lists: (long-running, one-shot)."""
    running = []
    if have(f"{conf}/swayidle.conf"):
        running.append([BIN["swayidle"], "-w", "-C", f"{conf}/swayidle.conf"])
    if kanshi_have(f"{conf}/kanshi.conf"):
        running.append([BIN["kanshi"], "-c", f"{conf}/kanshi.conf"])
    once = []
    pct = level(f"{conf}/brightness")
    if pct is not None:
        once.append([BIN["brightnessctl"], "--quiet", "set", f"{pct}%"])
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
    with open(tmp, "w") as f:
        f.write(r.stdout)
    os.replace(tmp, out)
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


def lock(env, post=post, run=subprocess.run):
    """Lock the screen's sessions at the gateway, then show swaylock. Only when the gateway says someone can unlock."""
    status, body = post("/v1/auth/screen/lock", {})
    if status != 200 or body.get("lock_screen") is not True:
        print("display: the screen stays unlocked (the gateway did not lock it, or nobody could unlock it)", file=sys.stderr)
        return 0
    return run(SWAYLOCK, env=env, check=False, timeout=60).returncode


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


def own_swaylocks(proc="/proc", uid=None):
    """The pids of this user's swaylock processes (swaylock -f forks, so its pid is not known otherwise)."""
    uid = os.getuid() if uid is None else uid
    pids = []
    for entry in os.listdir(proc):
        if not entry.isdigit():
            continue
        try:
            with open(os.path.join(proc, entry, "comm")) as f:
                comm = f.read().strip()
            owner = os.stat(os.path.join(proc, entry)).st_uid
        except OSError:
            continue
        if comm == "swaylock" and owner == uid:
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


def lid_plan(closed, outputs, turned_off):
    """(panel, on) changes for the lid state and the monitors (`wlr-randr --json`): while the lid is closed and another
    monitor is on, the built-in panels go off; otherwise only the panels this program turned off come back on."""
    panels = {o["name"]: bool(o.get("enabled")) for o in outputs if str(o.get("name", "")).startswith(BUILT_IN)}
    others_on = any(o.get("enabled") for o in outputs if o.get("name") and o["name"] not in panels)
    if closed and others_on:
        return [(name, False) for name, enabled in sorted(panels.items()) if enabled]
    return [(name, True) for name in sorted(turned_off) if name in panels and not panels[name]]


def saved_panel(path, outputs, read=_read):
    """True when the owner's saved layouts (kanshi.conf, written by the gateway's Displays setting) name a built-in
    panel, by its connector or by the "make model serial" id the gateway uses (core/onemind_core/display.py). A layout
    saved only for the external monitor does not count: kanshi matches a profile only when every connected output is
    in it, so with the closed panel still connected it would never apply and the dashboard would stay on the panel."""
    try:
        text = read(path)
    except OSError:
        return False
    names = set()
    for o in outputs:
        if str(o.get("name", "")).startswith(BUILT_IN):
            names.add(o["name"])
            ident = " ".join(" ".join(str(o.get(k) or "").split()) for k in ("make", "model", "serial") if o.get(k))
            if ident:
                names.add(ident)
    return any(f'output "{n}"' in text for n in names)


def follow_lid(env, turned_off, conf=CONF, run=subprocess.run):
    """One poll of the lid (issue #1952). turned_off is the set of panels this program switched off; updated here."""
    closed = lid_closed(run)
    if closed is None or (not closed and not turned_off):
        return
    try:
        r = run([BIN["wlr-randr"], "--json"], env=env, capture_output=True, text=True, timeout=10, check=False)
        outputs = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return
    if not isinstance(outputs, list):
        return
    outputs = [o for o in outputs if isinstance(o, dict)]
    if saved_panel(f"{conf}/kanshi.conf", outputs):
        return                                   # the owner saved a layout for the built-in panel: kanshi decides
    for name, on in lid_plan(closed, outputs, turned_off):
        try:
            done = run([BIN["wlr-randr"], "--output", name, "--on" if on else "--off"], env=env,
                       capture_output=True, timeout=10, check=False).returncode == 0
        except (OSError, subprocess.SubprocessError):
            done = False
        if done:
            (turned_off.discard if on else turned_off.add)(name)
            print(f"display: lid {'open' if not closed else 'closed'}: built-in panel {name} turned "
                  f"{'on' if on else 'off'}", file=sys.stderr, flush=True)


def serve(conf=CONF, sleep=time.sleep, spawn=subprocess.Popen, run=subprocess.run, find=wayland, rounds=None, lid=None):
    """Follow the settings until stopped. rounds limits the loop for tests; lid replaces follow_lid in them."""
    children, last, seen, n = [], object(), None, 0
    lid = lid or (lambda env, turned_off: follow_lid(env, turned_off, conf))
    turned_off = set()   # built-in panels switched off for a closed lid (issue #1952)
    asked = lock_requested(conf)  # a request from before this service started is not a new one
    try:
        while rounds is None or n < rounds:
            n += 1
            sock = find()
            if sock is None:
                stop(children), children.clear()
                turned_off.clear()  # a new compositor starts with every panel on
                last = object()  # the compositor went away: start over when it comes back
            else:
                env = dict(os.environ, XDG_RUNTIME_DIR=sock[0], WAYLAND_DISPLAY=sock[1])
                sig = signature(conf)
                if sock != seen or sig != last or any(c.poll() is not None for c in children):
                    stop(children)
                    children.clear()
                    seen, last = sock, sig
                    publish(env)
                    running, once = commands(conf)
                    for argv in once:
                        run(argv, env=env, check=False, timeout=10)
                    children.extend(spawn(argv, env=env) for argv in running)
                lid(env, turned_off)
                now = lock_requested(conf)
                if now != asked:
                    asked = now
                    if now is not None:
                        spawn(SWAYLOCK, env=env)  # the gateway already locked the sessions; swaylock exits once unlocked
            sleep(POLL)
    finally:
        stop(children)


def main(argv):
    if argv[:1] == ["shot"] and len(argv) == 2:
        found = wayland()
        if found is None:
            print("display: no compositor is running", file=sys.stderr)
            return 1
        return screenshot(argv[1], dict(os.environ, XDG_RUNTIME_DIR=found[0], WAYLAND_DISPLAY=found[1]))
    if argv == ["lock"]:
        found = wayland()
        if found is None:
            print("display: no compositor is running", file=sys.stderr)
            return 1
        return lock(dict(os.environ, XDG_RUNTIME_DIR=found[0], WAYLAND_DISPLAY=found[1]))
    if argv == ["unlock"]:
        return unlock()
    if argv == ["boot-lock"]:
        return boot_lock(dict(os.environ))
    if argv == ["boot-open"]:
        boot_open()
        return 0
    if argv:
        print("usage: onemind-display [shot PATH | lock | unlock | boot-lock | boot-open]", file=sys.stderr)
        return 2
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # systemd stop: serve()'s finally stops the children
    serve()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
