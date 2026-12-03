# SPDX-License-Identifier: Apache-2.0
"""I17: the screen session's side of the display settings (core/onemind_core/display.py), run by onemind-display.service.

The gateway writes swayidle.conf, kanshi.conf and brightness in /data/onemind/display. This program runs as the kiosk user
next to the compositor (cage on the kiosk, labwc on the desktop): it finds the Wayland socket, publishes the monitors
(`wlr-randr --json`) for the gateway to read, starts swayidle (blank and wake through wlopm) and kanshi (monitor profiles),
sets the backlight through brightnessctl, and restarts them within seconds when the owner saves new settings. It reads
files and runs fixed programs with fixed arguments: no owner text ever reaches a shell. `shot PATH` takes a grim
screenshot of the screen, for the first-boot check.

UNVERIFIED on hardware: only the programs' behaviour on headless labwc is measured (research/DEBIAN-PACKAGES.md); cage's
support for output power management, a real backlight and kanshi matching a real monitor are checked on the Dell.
"""
import glob, json, os, signal, subprocess, sys, time

CONF = "/data/onemind/display"
STATE = "/run/onemind-display"
RUNTIMES = ("/run/onemind-kiosk", "/run/user/965")  # cage's runtime directory; the greetd desktop session of the same user
POLL = 3.0
BIN = {"swayidle": "/usr/bin/swayidle", "kanshi": "/usr/bin/kanshi", "wlr-randr": "/usr/bin/wlr-randr",
       "brightnessctl": "/usr/bin/brightnessctl", "grim": "/usr/bin/grim"}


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


def serve(conf=CONF, sleep=time.sleep, spawn=subprocess.Popen, run=subprocess.run, find=wayland, rounds=None):
    """Follow the settings until stopped. rounds limits the loop for tests."""
    children, last, seen, n = [], object(), None, 0
    try:
        while rounds is None or n < rounds:
            n += 1
            sock = find()
            if sock is None:
                stop(children), children.clear()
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
    if argv:
        print("usage: onemind-display [shot PATH]", file=sys.stderr)
        return 2
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # systemd stop: serve()'s finally stops the children
    serve()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
