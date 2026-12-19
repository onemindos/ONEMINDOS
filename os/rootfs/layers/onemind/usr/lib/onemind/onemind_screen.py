# SPDX-License-Identifier: Apache-2.0
"""The box's own screen (UX-07, #242): what a monitor on the box shows instead of a login prompt.

Setup address and a QR code of it, the role, and whether OneMind is ready. An owner can temporarily
show a one-use phone pairing QR from the console. The phone still signs into its own account after pairing.
The owner token is shown once on the setup page (onemind_setup.py), never here. It changes no file: it reads
files, asks the local gateway or the setup wizard for /healthz and writes only to terminals. Run by onemind-screen.service on tty1.

It also shows the box confirmation code (D-028, N-1 b): a 6-digit code the gateway writes to
/data/onemind/gateway/box-code.json when an L2 approval needs a person standing at the box. It is good
once, for 2 minutes, and no network API ever returns it; reading it here is the proof of presence. A box whose
console is a serial port (a VM with no display, #1724) also gets the code there, one line when it appears and one
when it is gone, but only where first boot allows it (onemind_firstboot.presence_serials: the owner's opt-in, as
for the owner token). Never on standard output, which is the journal.

The QR codes come from Debian's qrencode (founder rule "Debian native first", 2026-12-06; Debian-native audit
row 60): byte mode, error level L or M, versions 1-7 (up to 154 bytes). It prints the module matrix and this file
draws it with terminal blocks; the setup wizard draws the same matrix as SVG (onemind_setup.qr_svg). Without
qrencode the screen shows the address as text only. test/unit/test_screen.py pins what qrencode prints.
"""
import json, os, select, socket, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import onemind_firstboot as fb  # noqa: E402  (same folder; -I does not add it)

PORT = 8080
PHONE_PAIR = ("run", "onemind-phone-pair", "display.json")
BOX_CODE = ("data", "onemind", "gateway", "box-code.json")  # written by the gateway (identity/presence.py)

# ------------------------------------------------------------------ QR code
QRENCODE = "/usr/bin/qrencode"   # Debian's qrencode package (os/rootfs/packages/*-common.txt)
QR_MAX_BYTES = 154               # version 7 at level L: the largest code the 80x25 console has room for
_run = subprocess.run            # the tests swap in what qrencode printed for known payloads


def qr_matrix(text, level="M"):
    """The QR code of `text` as rows of 0/1 (1 = dark), no quiet zone; None when qrencode is missing or fails.

    qrencode prints the matrix as ASCII ('##' dark, two spaces light per module). The payload goes in on standard
    input, never on the command line, where other processes could read a pairing code."""
    data = text.encode("utf-8")
    if level not in ("L", "M"):
        raise ValueError(f"QR error level {level!r}: L or M only")
    if len(data) > QR_MAX_BYTES:
        raise ValueError(f"{len(data)} bytes: too long for a version 1-7 QR code")
    try:
        out = _run([QRENCODE, "-t", "ASCII", "-m", "0", "-l", level, "-8"], input=data,
                   capture_output=True, timeout=5, check=True).stdout.decode("ascii")
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    rows = out.splitlines()
    n = len(rows)
    if not 21 <= n <= 45 or (n - 17) % 4 or any(len(r) != 2 * n or set(r) - {"#", " "} for r in rows):
        return None
    return [[1 if r[i] == "#" else 0 for i in range(0, 2 * n, 2)] for r in rows]


def qr_lines(text, level="M", quiet=2):
    """The code as terminal lines: black modules on a white background, two rows of modules per line.
    Empty when there is no code (qrencode missing)."""
    m = qr_matrix(text, level)
    if m is None:
        return []
    n = len(m) + 2 * quiet
    g = [[0] * n for _ in range(n)]
    for r, row in enumerate(m):
        for c, v in enumerate(row):
            g[r + quiet][c + quiet] = v
    if n % 2:
        g.append([0] * n)
    out = []
    for r in range(0, len(g), 2):
        out.append("\x1b[30;47m" + "".join(" ▀▄█"[g[r][c] | g[r + 1][c] << 1] for c in range(n)) + "\x1b[0m")
    return out


# ------------------------------------------------------------------ what the box knows
def addresses():
    """IPv4 addresses a person on the same network could use: not loopback, not the cluster's own links."""
    try:
        out = subprocess.run(["ip", "-j", "-4", "addr", "show", "scope", "global"], capture_output=True, text=True, timeout=5).stdout
        links = json.loads(out)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    skip = ("cni", "flannel", "veth", "docker", "kube", "cali", "tailscale", "ts", "br-", "virbr", "lxc")
    return [a["local"] for link in links if not link.get("ifname", "").startswith(skip)
            for a in link.get("addr_info", []) if a.get("family") == "inet"]


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.status, r.read(200).decode("utf-8", "replace")
    except (OSError, ValueError):
        return None, ""


def gather(root="/"):
    j = lambda *p: os.path.join(root, *p)
    state = None
    try:
        with open(j("data", "onemind", "firstboot", "state.json")) as f:
            state = json.load(f)
    except (OSError, ValueError):
        pass
    tls = False
    try:
        with open(j("data", "onemind", "etc", "gateway.env")) as f:
            tls = any(line.strip() == "ONEMIND_NET_TLS=1" for line in f)
    except OSError:
        pass
    # Health is always probed on loopback: with TLS on, plain HTTP :8080 is bound to loopback only (H-05).
    status, body = _get(f"http://127.0.0.1:{PORT}/healthz")
    code = None
    if status == 200 and body.strip() == "setup":
        try:
            with open(j("run", "onemind", "setup-code")) as f:
                code = f.read().strip() or None
        except OSError:
            pass
    box = None
    try:
        with open(j(*BOX_CODE)) as f:
            doc = json.load(f)
        if str(doc.get("code", "")).isdigit() and int(doc.get("expires_at", 0)) > time.time():
            box = {"code": str(doc["code"]), "what": str(doc.get("what") or "")[:120]}
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    phone = None
    try:
        with open(j(*PHONE_PAIR)) as f:
            display = json.load(f)
        payload = display["payload"]
        if (isinstance(payload, str) and 0 < len(payload) <= 154
                and payload.startswith("onemind-join:v2?") and float(display["expires_at"]) > time.time()):
            phone = payload
    except (OSError, KeyError, ValueError, TypeError):
        pass
    return {"tls": tls, "setup_code": code, "box_code": box, "phone_pair": phone, "host": socket.gethostname(), "addrs": addresses(),
            "role": state.get("role") if isinstance(state, dict) else None,
            "name": state.get("name") if isinstance(state, dict) else None,
            "setup_open": status == 200 and body.strip() == "setup",
            "ready": status == 200 and body.strip() != "setup"}


def view(info):
    """(headline, lines, url or None) for the facts in `info`. A pure function: the tests call it."""
    addr = info["addrs"][0] if info["addrs"] else None
    role = info.get("role")
    setup = info["setup_open"] or (role is None and not info["ready"])
    # Plain HTTP :8080 is only the setup wizard. Once set up on a hub (ONEMIND_NET_TLS=1, H-05) the gateway
    # serves the LAN over HTTPS on :443 and :8080 is loopback only, so the screen must never point at it.
    https = not setup and (info.get("tls") or role == "hub")
    if https:
        url = f"https://{addr}/" if addr else None
        names = f"https://{info['host']}.local/  /  https://onemind.local/"
    else:
        url = f"http://{addr}:{PORT}/" if addr else None
        names = f"http://{info['host']}.local:{PORT}/  /  http://onemind.local:{PORT}/"
    if setup:
        head = "FINISH SETUP"
        lines = ["On a phone or computer on the same network, open:", "",
                 f"   {url}" if url else "   (no network yet: plug in the network cable)",
                 f"   or {names}", "",
                 *([f"Setup code (the page asks for it): {info['setup_code']}", ""] if info.get("setup_code") else []),
                 "Choose what this box is. The page then shows your owner token ONCE:",
                 "copy it. It is never shown on this screen."]
    elif role in ("worker", "leaf"):
        head = f"ONEMIND {role.upper()}" if info["ready"] else "ONEMIND IS STARTING"
        lines = [f"This box is a {role} of a OneMind hub.", "", "Manage it from the hub's dashboard."]
        url = None
    elif info["ready"]:
        head = "ONEMIND IS RUNNING"
        lines = ["Open the dashboard on a phone or computer on this network:", "",
                 f"   {url}" if url else "   (no network address yet)",
                 f"   or {names}", "",
                 "Sign in with your owner token (shown once when you set this box up)."]
    else:
        head = "ONEMIND IS STARTING"
        lines = ["The first start takes a few minutes.", "",
                 f"The address will be: {url}" if url else "Waiting for a network address."]
    box = info.get("box_code")
    if box:  # a person at the box confirms an approval or a change that needs a proven key (N-1 b)
        code = box["code"]
        head = "CONFIRM AT THE BOX"
        lines = [f"Code:  {code[:3]} {code[3:]}", "", f"For: {box['what']}" if box.get("what") else "",
                 "Type it where OneMind asks for it. It works once, for 2 minutes.",
                 "Didn't ask for this? Ignore it: nothing happens without the code.", "", *lines]
    elif role == "hub" and info["ready"] and not setup and info.get("phone_pair"):
        head = "PAIR A PHONE"
        lines = ["Scan in OneMind, then sign in with your passkey or enrolment code."]
        url = info["phone_pair"]
    return head, lines, url


def render(info, width=80, height=None):
    head, lines, url = view(info)
    if head == "PAIR A PHONE":
        rows = qr_lines(url, level="L", quiet=4)
        if not rows or (height is not None and height < len(rows) + 2):
            head, lines, url = view({**info, "phone_pair": None})
            lines.append("Open Phone in Add a machine for the pairing QR.")
        else:
            return "\x1b[2J\x1b[H" + "\n".join([f"  {head}", *rows, *lines])
    out = ["\x1b[2J\x1b[H", "", f"  \x1b[1m{head}\x1b[0m   ({info['name'] or info['host']})", ""]
    out += ["  " + line for line in lines]
    rows = qr_lines(url) if url else []
    if rows:
        out += [""] + ["  " + row for row in rows]
    out += ["", "  OneMind OS. Development build screens may differ."]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ the safe screen (live bug #1849)
# When the desktop or kiosk session cannot start on this display, onemind-desktop shows this page in its place
# (and greetd shows it instead of a sign-in prompt), so the owner always sees how to reach the box. It never
# shows a secret: no owner token, recovery key, setup code, box code or pairing code.
SAFE_HEAD = "THE SCREEN COULD NOT START. THIS BOX IS STILL RUNNING."
SAFE_LINE = "Open this address on your phone or computer to finish setup or send diagnostics."
# Issue #2385: greetd shows this page after a sign-out too. The desktop session (onemind-desktop) leaves a mark when
# it ends cleanly and removes it before every start; a fresh mark means the person signed out, nothing failed.
SIGNED_OUT_HEAD = "SIGNED OUT OF THE BOX'S SCREEN. THIS BOX IS STILL RUNNING."
SIGNED_OUT_LINE = "Open this address on your phone or computer to keep using OneMind."
SIGN_IN_LINE = "Press Enter to sign in on this screen."
SESSION_ENDED = "/run/onemind-session/ended"
SIGNED_OUT_FRESH_S = 60   # greetd starts its greeter within a second or two of the session's end
SAFE_USAGE = "Usage: onemind-screen [--safe [--for SECONDS] [--sign-in COMMAND...]]"


def signed_out(path=SESSION_ENDED, now=time.time, stat=os.stat, read=lambda p: open(p).read(64)):
    """True when the screen's session just ended by a sign-out: a mark that says so, written in the last minute.
    Anything else (no mark, an old one, an unreadable one) is a start that failed."""
    try:
        st = stat(path)
        text = read(path)
    except OSError:
        return False
    return text.strip() == "signed-out" and 0 <= now() - st.st_mtime <= SIGNED_OUT_FRESH_S


def safe_view(info):
    """(lines, url for the QR or None) for the safe screen. A pure function of the box name, its addresses and
    whether setup is still open; any secret in `info` is ignored. The safe screen may run unprivileged, where
    state.json and gateway.env are unreadable, so only an open setup wizard (plain HTTP :8080) changes the scheme:
    every set-up box serves the network over HTTPS (H-05)."""
    host, addrs = info["host"], info["addrs"]
    if info["setup_open"]:
        names = [f"http://{host}.local:{PORT}/", *(f"http://{a}:{PORT}/" for a in addrs)]
    else:
        names = [f"https://{host}.local/", *(f"https://{a}/" for a in addrs)]
    # The QR holds the IP address when there is one, as on the main screen: phones do not all resolve .local names.
    url = names[1] if len(names) > 1 else names[0]
    lines = [f"Box: {info.get('name') or host}", "", *(f"   {n}" for n in names)]
    if not addrs:
        lines.append("   (no network address yet: plug in the network cable)")
    return [*lines, "", SAFE_LINE], url


def render_safe(info, ended_by_sign_out=False, sign_in=False):
    lines, url = safe_view(info)
    head = SAFE_HEAD
    if ended_by_sign_out:
        head = SIGNED_OUT_HEAD
        lines = [*lines[:-1], SIGNED_OUT_LINE] + ([SIGN_IN_LINE] if sign_in else [])
    out = ["\x1b[2J\x1b[H", "", f"  \x1b[1m{head}\x1b[0m", ""] + ["  " + line for line in lines]
    rows = qr_lines(url)
    if rows:
        out += [""] + ["  " + row for row in rows]
    return "\n".join(out) + "\n"


def safe_options(args):
    """(seconds or None, sign-in command or None) from the safe screen's arguments."""
    seconds, sign_in, i = None, None, 0
    while i < len(args):
        if args[i] == "--for" and i + 1 < len(args) and args[i + 1].isdigit():
            seconds, i = int(args[i + 1]), i + 2
        elif args[i] == "--sign-in" and i + 1 < len(args):
            sign_in = args[i + 1:]
            break
        else:
            raise SystemExit(SAFE_USAGE)
    return seconds, sign_in


def safe_main(args, gather=gather, clock=time.monotonic, wait=select.select, execv=os.execv, ended=signed_out):
    """Draw the safe screen every 5 seconds. With --for it returns after that many seconds (onemind-desktop then
    tries the session again). With --sign-in (greetd's greeter) Enter on this terminal starts that command in its
    place, so an owner with a console account can still sign in."""
    seconds, sign_in = safe_options(args)
    end = None if seconds is None else clock() + seconds
    by_sign_out = ended()   # read once: the page keeps its first answer while it is up
    last = None
    with console() as tty:
        keys = sys.stdin if sign_in and sys.stdin.isatty() else None
        while end is None or clock() < end:
            info = {**gather(), "setup_code": None, "box_code": None, "phone_pair": None}
            text = render_safe(info, by_sign_out, bool(sign_in))
            if text != last:
                tty.write(text)
                tty.flush()
                last = text
            ready, _, _ = wait([keys] if keys else [], [], [], 5)
            if ready and keys.readline() is not None:
                tty.write("\x1b[2J\x1b[H")
                tty.flush()
                execv(sign_in[0], sign_in)
    return 0


def serial_notice(shown, info):
    """(line or None, code now shown) for the serial consoles: a line when a new box code appears, one when the code
    on show is used or expired, nothing otherwise. A pure function: the tests call it."""
    box = info.get("box_code")
    code = box["code"] if box else None
    if code == shown:
        return None, shown
    if code:
        what = "".join(ch for ch in box.get("what") or "" if ch.isprintable())   # no terminal escapes from a request
        return (f"ONEMIND BOX CODE: {code[:3]} {code[3:]}" + (f" for: {what}" if what else "")
                + " (type it where OneMind asks; it works once, for 2 minutes)"), code
    return "ONEMIND BOX CODE: used or expired, nothing to type now", None


def to_serials(line, root="/"):
    """Show one line on the serial consoles first boot allows; the screen's own terminal is drawn by main()."""
    return fb.write_terminals(fb.presence_serials(fb.Paths(root)), line)


def console():
    """Where to draw. Inside the kiosk (onemind-kiosk.service, unprivileged) the console is already this
    process's standard output, opened by systemd before it dropped privileges; reopening /dev/tty1 by name
    would be refused (root:tty 0620). onemind-screen.service runs as root with its output in the journal, so
    it opens the console by name as before. ONEMIND_SCREEN_TTY still wins when set."""
    path = os.environ.get("ONEMIND_SCREEN_TTY")
    if path is None and sys.stdout.isatty():
        return os.fdopen(os.dup(sys.stdout.fileno()), "w")
    return open(path or "/dev/tty1", "w")


def main():
    args = sys.argv[1:]
    if args[:1] == ["--safe"]:
        return safe_main(args[1:])
    if args:
        raise SystemExit(SAFE_USAGE)
    last, shown = None, None
    with console() as tty:
        while True:
            try:
                size = os.get_terminal_size(tty.fileno())
                height = size.lines or None
            except OSError:
                height = None
            info = gather()
            line, shown = serial_notice(shown, info)
            if line:
                to_serials(line)
            text = render(info, height=height)
            if text != last:
                tty.write(text)
                tty.flush()
                last = text
            time.sleep(5)


if __name__ == "__main__":
    sys.exit(main())
