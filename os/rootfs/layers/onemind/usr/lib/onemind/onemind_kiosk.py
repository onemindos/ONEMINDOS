# SPDX-License-Identifier: Apache-2.0
"""Kiosk mode of the box's own screen (UX-07, #242 part 2): the OneMind desktop full screen on the box's monitor.

On by default on the boards that ship a compositor and a browser (founder decision 2026-11-28): first boot
creates the flag file below once (onemind_firstboot.kiosk_default), so a monitor on a fresh box shows the setup
page and then the desktop, not the text screen. The owner can turn it off in setup, with `onemind kiosk
disable` or over the API; first boot never turns it back on. The kiosk browser opens only the local gateway
address, http://localhost:8080 (Chromium's managed policy /etc/chromium/policies/managed/onemind-kiosk.json blocks every other URL,
developer tools, downloads, file dialogs, printing and saved passwords), in a private profile on tmpfs that is
gone at stop. The launcher holds no token; a person who signs in at the box holds that session's token in the
browser until it ends, and the dashboard locks it after an idle time it will not let anyone switch off here
(the URL's kiosk=1 marker). With no monitor connected, or if the compositor (cage) or a
browser is not in the image, the launcher shows the text screen (onemind_screen.py) instead, so the kiosk never
leaves a blank monitor; a monitor plugged in later is picked up within a few seconds.

Issue #2347 (the all-in-one showed Chromium's "localhost" error page at first boot: the launcher waited 60 s for the
gateway, then opened it once, and nothing reloaded it): the launcher waits a few seconds at most. If the gateway has not
answered by then, the browser opens the "OneMind is starting" page shipped in the image, which asks /healthz every second
for as long as it takes and then opens the dashboard. cage stretches its one window over every screen;
onemind-display.service keeps only the main screen on (onemind_display.py, follow_screens).
Run by onemind-kiosk.service.
"""
import glob, os, re, shutil, subprocess, sys, time, urllib.parse, urllib.request

PORT = 8080
FLAG = "/data/onemind/kiosk/enabled"
URL = f"http://127.0.0.1:{PORT}/"
# What the browser opens: kiosk=1 tells the dashboard it runs on the box's own screen (forced idle lock).
# localhost, not 127.0.0.1 (founder "Not built" list: passkeys on the Dell's screen): both are secure contexts with
# no certificate, but WebAuthn refuses an IP address as the relying party ID, so a security key could never sign in
# at 127.0.0.1. At localhost the gateway's relying party is "localhost" (identity/service.py rp() allows
# http://localhost). Chromium resolves localhost itself to loopback, never through DNS. The gateway counts this
# browser's loopback connections as the home network because the kernel says the onemind-kiosk account opened them
# (core/onemind_core/screenpeer.py). A key registered on this screen is bound to "localhost": a key registered from a
# phone at https://<box>.local is a different registration (WebAuthn scopes keys per name); one YubiKey can hold both.
KIOSK_URL = f"http://localhost:{PORT}/?kiosk=1"
# Issue #2347: the page shown while the gateway starts. A file in the image, so it needs no server; the kiosk's
# Chromium policy allows exactly this file (chromium-kiosk/onemind-kiosk.json). It opens only a path on the gateway.
STARTING_PAGE = "/usr/share/onemind/screen/starting.html"
STARTING_URL = "file://" + STARTING_PAGE + "?next=" + urllib.parse.quote(KIOSK_URL.split(f":{PORT}", 1)[1], safe="")
READY_TRIES = 5   # seconds the launcher waits before it shows the starting page instead
# Issue #2347: a worker or leaf has no gateway; onemind-worker-screen serves its screen page on the same loopback
# address, in the single-window kiosk (never the hub's desktop, whose lock only the gateway can open).
ROLE_FILE = "/data/onemind/etc/role"   # written by first boot, 0644 in a 0711 folder
SCREEN_ROLES = ("worker", "leaf")


def box_role(path=ROLE_FILE):
    """The role first boot gave this box ("hub", "worker", "leaf"), or None before it has one."""
    try:
        with open(path, encoding="ascii") as f:
            role = f.read(16).strip()
    except (OSError, ValueError):
        return None
    return role if role in ("hub", *SCREEN_ROLES) else None


RUNTIME = "/run/onemind-kiosk"
PROFILE = RUNTIME + "/profile"
# The owner's keyboard layout (P-11), the file onemind-console-keyboard also reads: /etc/default/keyboard format.
KEYBOARD = "/data/onemind/console/keyboard"
XKB = {"XKBMODEL": "XKB_DEFAULT_MODEL", "XKBLAYOUT": "XKB_DEFAULT_LAYOUT", "XKBVARIANT": "XKB_DEFAULT_VARIANT",
       "XKBOPTIONS": "XKB_DEFAULT_OPTIONS"}
# (executable, flags that put it full screen with no chrome and no saved state), first one found wins.
# Offline first (final review 2, C-10): the kiosk only talks to the local gateway. The NO_CALL_OUT flags stop
# Chromium's own background requests (component and field-trial updates, reliability reports, hyperlink pings,
# sync); the managed policy file turns off metrics, Safe Browsing lookups, translate, spelling and suggestions.
NO_CALL_OUT = ["--disable-background-networking", "--disable-component-update", "--disable-domain-reliability",
               "--disable-sync", "--no-pings", "--disable-features=Translate,OptimizationHints,MediaRouter"]
BROWSERS = [
    ("chromium", ["--ozone-platform=wayland", "--kiosk", "--incognito", "--no-first-run",
                  "--no-default-browser-check", "--disable-infobars", "--noerrdialogs", "--password-store=basic",
                  *NO_CALL_OUT, "--overscroll-history-navigation=0",
                  "--user-data-dir=" + PROFILE]),
    ("firefox-esr", ["--kiosk", "--private-window", "--profile", PROFILE]),
    ("firefox", ["--kiosk", "--private-window", "--profile", PROFILE]),
]
NO_MONITOR = "kiosk: no monitor is connected; showing the text screen until one is"
NO_BROWSER = "kiosk: cage or a browser is not installed; showing the text screen instead"


def enabled(root="/"):
    return os.path.exists(os.path.join(root, FLAG.lstrip("/")))


def keyboard_env(path=KEYBOARD):
    """The XKB_DEFAULT_* variables for the compositor (cage, through libxkbcommon), from the owner's keyboard file.
    The file is read as data, never sourced; one value outside [A-Za-z0-9_,:+-] refuses the whole file, as the console
    script does, and the compositor then keeps its own default (US). Empty values are left out."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read(65536).splitlines()
    except OSError:
        return {}
    vals = {}
    for line in lines:
        m = re.match(r'^\s*(XKB[A-Z]+)="?([^"]*)"?\s*$', line)
        if m and m.group(1) in XKB:
            vals[m.group(1)] = m.group(2)
    if any(re.search(r"[^A-Za-z0-9_,:+-]", v) for v in vals.values()):
        print("kiosk: refusing the keyboard file (a value has odd characters); using the default layout", file=sys.stderr)
        return {}
    return {XKB[k]: v for k, v in vals.items() if v}


def monitor_connected(root="/"):
    """True when a display connector reports a monitor (/sys/class/drm/card*-*/status). A box with no GPU
    output at all (a server, the battery's VM with -vga none) has none, and then the text screen runs."""
    for status in glob.glob(os.path.join(root, "sys", "class", "drm", "card*-*", "status")):
        try:
            with open(status) as f:
                if f.read().strip() == "connected":
                    return True
        except OSError:
            pass
    return False


# Live bug #1849: on a hybrid-graphics PC (the Dell Inspiron 24 7459: Intel HD 530 drives the panel, an NVIDIA 940MX
# sits beside it and nouveau faults on it) wlroots opens every DRM card it finds, and the broken one takes the whole
# compositor down. WLR_DRM_DEVICES (wlroots docs/env_vars.md) limits wlroots, so cage and labwc, to the cards listed,
# the first being the primary. The screen uses only the cards with a connected connector.
CONNECTOR = re.compile(r"(card[0-9]+)-.+")


def panel_cards(root="/"):
    """/dev/dri paths of the DRM cards that have a connected connector (/sys/class/drm/card*-*/status), in card
    order. Empty when none has one (a headless box, or the kernel cannot tell): then nothing changes."""
    cards = set()
    for status in glob.glob(os.path.join(root, "sys", "class", "drm", "card*-*", "status")):
        m = CONNECTOR.fullmatch(os.path.basename(os.path.dirname(status)))
        try:
            with open(status) as f:
                connected = f.read().strip() == "connected"
        except OSError:
            continue
        if m and connected and os.path.exists(os.path.join(root, "dev", "dri", m.group(1))):
            cards.add(m.group(1))
    return ["/dev/dri/" + c for c in sorted(cards, key=lambda c: int(c[4:]))]


def drm_env(base, root="/"):
    """{"WLR_DRM_DEVICES": ...} naming the cards with a connected panel, or {} when the variable is already set
    (a person's own choice wins) or no card has a connected connector (wlroots keeps picking by itself)."""
    if base.get("WLR_DRM_DEVICES"):
        return {}
    cards = panel_cards(root)
    return {"WLR_DRM_DEVICES": ":".join(cards)} if cards else {}


def plan(which=shutil.which, url=KIOSK_URL):
    """The command to run: cage around a browser, or None when either is missing (then the text screen runs)."""
    cage = which("cage")
    if not cage:
        return None
    for name, flags in BROWSERS:
        path = which(name)
        if path:
            return [cage, "--", path, *flags, url]
    return None


def start_url(ready):
    """The dashboard when the gateway answered, else the starting page that opens it once it does (issue #2347)."""
    return KIOSK_URL if ready else STARTING_URL


def environment(base):
    """The browser's environment: everything it writes stays in the unit's runtime directory (tmpfs, 0700,
    removed at stop), because the kiosk user has no home and the root filesystem is read-only."""
    env = dict(base)
    env.update({"HOME": RUNTIME, "XDG_RUNTIME_DIR": RUNTIME, "XDG_CONFIG_HOME": RUNTIME + "/config",
                "XDG_CACHE_HOME": RUNTIME + "/cache", "XDG_DATA_HOME": RUNTIME + "/data"})
    return env


def wait_for_gateway(url=URL + "healthz", tries=60, pause=1.0, fetch=None, sleep=time.sleep):
    """The gateway unit is Type=simple, so it can still be starting when this unit runs, and no browser reloads an
    error page by itself. Wait (up to tries x pause seconds) until /healthz answers; True when it did. Before setup the
    wizard answers it on loopback, so first boot opens the setup page. The screens wait only READY_TRIES seconds and
    then show the starting page (issue #2347)."""
    fetch = fetch or (lambda u: urllib.request.urlopen(u, timeout=2).status)
    for _ in range(tries):
        try:
            if fetch(url) == 200:
                return True
        except Exception:
            pass
        sleep(pause)
    return False


def text_screen_until_monitor(screen, connected=monitor_connected, spawn=subprocess.Popen, sleep=time.sleep,
                              pause=5.0, rounds=None):
    """Run the text screen while no monitor is connected. When one shows up, stop it and return 1, so
    systemd restarts this unit (Restart=always) and the next start opens the browser. `rounds` bounds the
    loop for the tests; the service passes None and waits for as long as it takes."""
    child = spawn([sys.executable, "-I", screen])
    n = 0
    try:
        while rounds is None or n < rounds:
            n += 1
            if connected():
                return 1
            if child.poll() is not None:            # the text screen died: let systemd start everything again
                return 1
            sleep(pause)
        return 0
    finally:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()


def main():
    if not enabled():
        print("kiosk is not enabled (onemind kiosk enable)", file=sys.stderr)
        return 0
    screen = os.path.join(os.path.dirname(os.path.abspath(__file__)), "onemind_screen.py")
    argv = plan()
    if argv is None:
        print(NO_BROWSER, file=sys.stderr, flush=True)
        os.execv(sys.executable, [sys.executable, "-I", screen])
    if not monitor_connected():
        print(NO_MONITOR, file=sys.stderr, flush=True)
        return text_screen_until_monitor(screen)
    argv = plan(url=start_url(wait_for_gateway(tries=READY_TRIES)))
    os.environ.update(keyboard_env())
    env = environment(os.environ)
    env.update(drm_env(env))
    for d in (PROFILE, env["XDG_CONFIG_HOME"], env["XDG_CACHE_HOME"], env["XDG_DATA_HOME"]):
        os.makedirs(d, exist_ok=True)
    os.execve(argv[0], argv, env)


if __name__ == "__main__":
    sys.exit(main())
