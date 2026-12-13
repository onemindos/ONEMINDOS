# SPDX-License-Identifier: Apache-2.0
"""The box's own screen (UX-07, #242): what a monitor on the box shows instead of a login prompt.

Setup address and a QR code of it, the role, and whether OneMind is ready. An owner can temporarily
show a one-use phone pairing QR from the console. The phone still signs into its own account after pairing.
The owner token is shown once on the setup page (onemind_setup.py), never here. It changes no file: it reads
files, probes local gateway, setup or NATS health and writes only to terminals. Run by onemind-screen.service on tty1.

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
import json, os, re, select, socket, subprocess, sys, textwrap, time, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import onemind_firstboot as fb  # noqa: E402  (same folder; -I does not add it)

PORT = 8080
WORKER_ROLES = ("worker", "leaf")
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


def _get(url, limit=200):
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.status, r.read(limit).decode("utf-8", "replace")
    except (OSError, ValueError):
        return None, ""


def _read_object(path):
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def _hub_name(url):
    try:
        host = urllib.parse.urlsplit(url).hostname if isinstance(url, str) else None
    except ValueError:
        return None
    return host if host and (fb.HOSTNAME_RE.fullmatch(host) or fb._is_ip(host)) else None


def _leaf_link_up():
    # Same loopback monitor and connection test as internal/leaf/supervise.go.
    status, body = _get("http://127.0.0.1:8222/leafz", limit=1 << 20)
    if status != 200:
        return False
    try:
        doc = json.loads(body)
    except ValueError:
        return False
    if not isinstance(doc, dict):
        return False
    count, leafs = doc.get("leafnodes"), doc.get("leafs")
    return type(count) is int and count > 0 and isinstance(leafs, list) and bool(leafs)


def _hub_label(*hosts):
    """"name, address" for the hub from every place the worker knows it (the join code's address, the owner's
    hub_addr, fabric.json's hub_url): a name without ".local", then an IP; one of them when that is all it knows."""
    found = [h for h in (_hub_name(x if "://" in str(x) else f"https://{x}/") for x in hosts if x) if h]
    ips = [h for h in found if fb._is_ip(h)]
    names = [h.removesuffix(".local") for h in found if not fb._is_ip(h)]
    return ", ".join(x for x in (names[:1] + ips[:1])) or None


def _worker_status(paths, role, state=None):
    fabric = _read_object(paths.fabric_state)
    state = state or {}
    if fabric.get("schema") == "onemind.fabric.state/v1" and fabric.get("role") == role:
        return {"joined": True, "hub": _hub_label(fabric.get("hub_url"), state.get("hub"), state.get("hub_addr")),
                "link_up": _leaf_link_up()}
    try:
        with open(paths.join_match_code, encoding="ascii") as f:
            code = f.read(16).strip()
    except (OSError, ValueError):
        code = ""
    if re.fullmatch(fb.MATCH_CODE, code):
        return {"match_code": code}
    return {"join_ended": True} if os.path.exists(paths.join_ended) else {}


def gather(root="/"):
    j = lambda *p: os.path.join(root, *p)
    paths = fb.Paths(root)
    state = _read_object(paths.state)
    info = {"host": socket.gethostname(), "addrs": addresses(), "role": state.get("role"), "name": state.get("name")}
    if info["role"] in ("worker", "leaf"):
        return {**info, **_worker_status(paths, info["role"], state)}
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
    return {**info, "tls": tls, "setup_code": code, "box_code": box, "phone_pair": phone,
            "setup_open": status == 200 and body.strip() == "setup",
            "ready": status == 200 and body.strip() != "setup"}


def worker_card(info):
    """A worker or leaf box's status card from gather()'s facts (a pure function: the tests call it), or None on a
    box that is not one: the name, the job, the hub, the state in plain words and the next steps. The text screen and
    the graphical worker screen (onemind_worker_screen.py) both show it, so they always say the same."""
    role = info.get("role")
    if role not in WORKER_ROLES:
        return None
    out = {"role": role, "name": info.get("name") or info.get("host") or "this box",
           "address": (info.get("addrs") or [None])[0], "hub": info.get("hub") if info.get("joined") else None}
    if info.get("joined") and info.get("link_up"):
        out.update(state="connected", title="Connected to the hub",
                   steps=["Nothing to do here: this box works for its hub.",
                          f"Manage it from the hub's dashboard{' at ' + out['hub'].split(', ')[0] if out['hub'] else ''}: Devices."])
    elif info.get("joined"):
        out.update(state="unreachable", title="The hub cannot be reached",
                   steps=["Check this box's network cable or Wi-Fi, and that the hub is on.",
                          "Nothing needs to be done again: the link comes back by itself within a minute of the "
                          "network returning.",
                          "If the hub moved to another network, open Devices on its dashboard."])
    elif info.get("match_code"):
        out.update(state="joining", title="Waiting for the owner's approval", match_code=info["match_code"],
                   steps=["On the hub's dashboard, open Approvals.",
                          f"Check that the request shows the same match code as this screen: {info['match_code']}.",
                          "Approve it there. This screen then says Connected; nothing needs to be typed here."])
    elif info.get("join_ended"):
        out.update(state="attention", title="Needs attention: not joined yet",
                   steps=["The request to join the hub ended without approval (not approved in time, or the code "
                          "expired).",
                          "Restart this box to ask again, then approve it in the hub's Approvals within 20 minutes.",
                          "If the hub says the code expired or was used, make a new one there (Add a device) and "
                          "follow its steps for this box."])
    else:
        out.update(state="starting", title="Getting ready to join the hub",
                   steps=["This box is starting its request to join. The match code appears here in a moment.",
                          "If nothing changes within a few minutes, check the network cable or Wi-Fi."])
    if not out["address"]:
        out["steps"] = ["This box has no network address yet: check the cable or Wi-Fi.", *out["steps"]]
    return out


JOBS = {"worker": "Worker", "leaf": "Leaf"}


def worker_view(info, show_match=True):
    """(headline, lines, None): the status card as text. Without show_match (the safe screen) the match code and the
    step that names it are left out."""
    card = worker_card(info)
    code = card.get("match_code")
    hub = card["hub"] or ("address unknown" if card["state"] in ("connected", "unreachable") else "not joined yet")
    lines = [f"Box: {card['name']}", f"Job: {JOBS[card['role']]} of a OneMind hub", f"Hub: {hub}",
             f"Address: {card['address'] or 'waiting for a network address'}", ""]
    if show_match and code:
        lines += [f"Match code: {code}", ""]
    steps = [s for s in card["steps"] if show_match or not code or code not in s]
    lines.append("Next:")
    for i, step in enumerate(steps, 1):  # the console is 80 columns and render() indents by 2
        lines += textwrap.wrap(step, 76, initial_indent=f"  {i}. ", subsequent_indent="     ",
                               break_on_hyphens=False)
    return card["title"].upper(), lines, None


def view(info):
    """(headline, lines, url or None) for the facts in `info`. A pure function: the tests call it."""
    role = info.get("role")
    if role in ("worker", "leaf"):
        return worker_view(info)
    addr = info["addrs"][0] if info["addrs"] else None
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
SAFE_USAGE = "Usage: onemind-screen [--safe [--for SECONDS] [--sign-in COMMAND...]]"


def safe_view(info):
    """(lines, URL for the QR or None) for the safe screen. It ignores codes and points workers and leaves to the hub.
    The safe screen may run unprivileged, where state.json and gateway.env are unreadable. Use HTTPS (H-05) for
    hubs and the fallback, or plain HTTP :8080 while the setup wizard is open."""
    host, addrs = info["host"], info["addrs"]
    if info.get("role") in ("worker", "leaf"):
        head, lines, _ = worker_view(info, show_match=False)
        return [head, "", *lines], None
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


def render_safe(info):
    lines, url = safe_view(info)
    out = ["\x1b[2J\x1b[H", "", f"  \x1b[1m{SAFE_HEAD}\x1b[0m", ""] + ["  " + line for line in lines]
    rows = qr_lines(url) if url else []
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


def safe_main(args, gather=gather, clock=time.monotonic, wait=select.select, execv=os.execv):
    """Draw the safe screen every 5 seconds. With --for it returns after that many seconds (onemind-desktop then
    tries the session again). With --sign-in (greetd's greeter) Enter on this terminal starts that command in its
    place, so an owner with a console account can still sign in."""
    seconds, sign_in = safe_options(args)
    end = None if seconds is None else clock() + seconds
    last = None
    with console() as tty:
        keys = sys.stdin if sign_in and sys.stdin.isatty() else None
        while end is None or clock() < end:
            info = {**gather(), "setup_code": None, "box_code": None, "phone_pair": None}
            text = render_safe(info)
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
