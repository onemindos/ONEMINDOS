#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Port scan of the host firewall (os/.../onemind/host.nft) from a second machine, with real nftables.

A "box" network namespace gets the ruleset and a listener on every port we care about. Two "client"
namespaces stand in for second machines: one on a LAN address, one on a public address. A third stands in for an
app pod: it reaches the box over an interface named cni0 from a k3s pod address (10.42.x, inside the LAN's 10/8) and
dials the box's LAN address, as a pod does. Each port is probed:
a listener that answers means the firewall let it through, silence (timeout) means it was dropped. A
refused connection would mean "no listener", which is why every port has one.

The scan runs first on host.nft alone, which is what a networkd image loads: nothing is closed. Then the away phase
(WO-122) adds host-away.nft, as a NetworkManager image has it: a card that is not in home_cards is closed for IPv4 and
IPv6, for the ports of apps too, and a card that is in it answers exactly as before. Needs root, `ip` and `nft`:

  sudo python3 -I test/net/host_firewall_scan.py          (exit 0 = every expectation held)
"""
import os, re, shlex, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RULES = os.path.join(ROOT, "os/rootfs/layers/onemind/usr/lib/onemind/host.nft")
AWAY_RULES = os.path.join(ROOT, "os/rootfs/layers/networkmanager/usr/lib/onemind/host-away.nft")
SMB_UNIT = os.path.join(ROOT, "os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-smb.service")
TCP = [22, 80, 445, 443, 631, 8080, 8443, 8444, 7443, 6443, 10250, 4222, 7422]
UDP = [5353, 3478, 41641, 8472, 51820, 9999]
# Expected from each client (everything else must be dropped).
LAN_TCP, LAN_UDP = {443, 631, 8443, 8444, 7443}, {5353, 3478, 41641}
PUB_TCP, PUB_UDP = set(), set()
POD_TCP, POD_UDP = {443, 8443, 6443}, set()   # the gateway and the k3s API; never rescue, CUPS, Headscale, Samba
NS = {"box": "ofw-box", "lan": "ofw-lan", "pub": "ofw-pub", "pod": "ofw-pod"}
BOX_LAN, BOX_PUB = "172.31.250.1", "198.51.100.1"


def sh(*a, check=True, **k):
    return subprocess.run(a, check=check, capture_output=True, text=True, **k)


def ns(name, *cmd, **k):
    return sh("ip", "netns", "exec", NS[name], *cmd, **k)


def setup():
    for n in NS.values():
        sh("ip", "netns", "add", n)
    for peer, net, box_ip, cl_ip in (("lan", "172.31.250", "172.31.250.1", "172.31.250.2"),
                                     ("pub", "198.51.100", "198.51.100.1", "198.51.100.2")):
        sh("ip", "link", "add", f"v{peer}b", "type", "veth", "peer", "name", f"v{peer}c")
        sh("ip", "link", "set", f"v{peer}b", "netns", NS["box"])
        sh("ip", "link", "set", f"v{peer}c", "netns", NS[peer])
        ns("box", "ip", "addr", "add", box_ip + "/24", "dev", f"v{peer}b")
        ns(peer, "ip", "addr", "add", cl_ip + "/24", "dev", f"v{peer}c")
        for n, dev in (("box", f"v{peer}b"), (peer, f"v{peer}c")):
            ns(n, "ip", "link", "set", dev, "up")
            ns(n, "ip", "link", "set", "lo", "up")
    # The pod: the box end is named cni0, like the k3s bridge, and the pod routes everything through it.
    sh("ip", "link", "add", "cni0", "type", "veth", "peer", "name", "vpodc")
    sh("ip", "link", "set", "cni0", "netns", NS["box"])
    sh("ip", "link", "set", "vpodc", "netns", NS["pod"])
    ns("box", "ip", "addr", "add", "10.42.0.1/24", "dev", "cni0")
    ns("pod", "ip", "addr", "add", "10.42.0.5/24", "dev", "vpodc")
    for n, dev in (("box", "cni0"), ("pod", "vpodc"), ("pod", "lo")):
        ns(n, "ip", "link", "set", dev, "up")
    ns("pod", "ip", "route", "add", "default", "via", "10.42.0.1")
    ns("box", "nft", "-f", RULES)


def teardown():
    for n in NS.values():
        sh("ip", "netns", "delete", n, check=False)


LISTENER = r"""
import socket, selectors, sys
sel = selectors.DefaultSelector()
for p in %r:
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("0.0.0.0", p)); s.listen(8)
    sel.register(s, selectors.EVENT_READ, "t")
for p in %r:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0", p)); sel.register(s, selectors.EVENT_READ, "u")
print("ready", flush=True)
while True:
    for k, _ in sel.select():
        if k.data == "t":
            k.fileobj.accept()[0].close()
        else:
            d, a = k.fileobj.recvfrom(64); k.fileobj.sendto(d, a)
"""


def probe(client, ip):
    got_t, got_u = set(), set()
    for p in TCP:
        c = ns(client, sys.executable, "-I", "-c",
               f"import socket;s=socket.socket();s.settimeout(1.5)\n"
               f"try: s.connect(('{ip}',{p}));print('open')\nexcept Exception: print('closed')")
        if c.stdout.strip() == "open":
            got_t.add(p)
    for p in UDP:
        c = ns(client, sys.executable, "-I", "-c",
               f"import socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(1.5)\n"
               f"s.sendto(b'x',('{ip}',{p}))\n"
               f"try: s.recvfrom(8);print('open')\nexcept Exception: print('closed')")
        if c.stdout.strip() == "open":
            got_u.add(p)
    return got_t, got_u


def tcp_open(client, ip, port):
    c = ns(client, sys.executable, "-I", "-c",
           f"import socket;s=socket.socket();s.settimeout(1.5)\n"
           f"try: s.connect(('{ip}',{port}));print('open')\nexcept Exception: print('closed')")
    return c.stdout.strip() == "open"


def setup_wizard_phase():
    """The wizard (8080) is open to the LAN only while onemind-setup.service has its rule in the setup chain."""
    ok = True
    for label, rule, want_lan in (("no role yet (wizard running)", True, True), ("wizard exited", False, False)):
        if rule:
            ns("box", "nft", "add", "rule", "inet", "onemind_host", "setup", "tcp", "dport", "8080", "accept")
        else:
            ns("box", "nft", "flush", "chain", "inet", "onemind_host", "setup")
        lan, pub, pod = tcp_open("lan", BOX_LAN, 8080), tcp_open("pub", BOX_PUB, 8080), tcp_open("pod", BOX_LAN, 8080)
        good = lan == want_lan and not pub and not pod
        ok &= good
        print(f"8080 {label}: lan={lan} want={want_lan} public={pub} pod={pod} want=False -> {'PASS' if good else 'FAIL'}")
    return ok


def smb_unit_nft(key):
    """The nft command lines onemind-smb.service runs for one Exec key, prefixes ("-", "+") removed."""
    with open(SMB_UNIT, encoding="utf-8") as f:
        lines = re.findall(rf"(?m)^{key}=[-+@:!]*(/usr/sbin/nft .*)$", f.read())
    assert lines, f"onemind-smb.service has no nft {key}"
    return [shlex.split(l) for l in lines]


def samba_phase():
    """Samba (445, D-017) is open to the LAN only while onemind-smb.service runs: replay the unit's own nft lines."""
    ok = True
    for label, key, want_lan in (("Samba off (no share approved)", None, False),
                                 ("Samba running", "ExecStartPre", True),
                                 ("Samba stopped", "ExecStopPost", False)):
        for cmd in smb_unit_nft(key) if key else []:
            ns("box", *cmd)
        lan, pub, pod = tcp_open("lan", BOX_LAN, 445), tcp_open("pub", BOX_PUB, 445), tcp_open("pod", BOX_LAN, 445)
        good = lan == want_lan and not pub and not pod
        ok &= good
        print(f"445 {label}: lan={lan} want={want_lan} public={pub} pod={pod} want=False -> {'PASS' if good else 'FAIL'}")
    return ok


# ---- away from home (WO-122): the "pub" client is now a stranger in a hotel, on a private address ----

HOTEL_BOX, HOTEL_CLIENT = "172.31.251.1", "172.31.251.2"
HOTEL6_BOX, HOTEL6_CLIENT, LAN6_BOX, LAN6_CLIENT = "fd00:251::1", "fd00:251::2", "fd00:250::1", "fd00:250::2"
APP_PORT = 30080      # an app's own port on the box, forwarded to the pod as k3s does it (dstnat in prerouting)
QUIET = [137, 138, 1900, 3702, 5353, 5355]
V6_ECHO = r"""
import socket, threading
def t(p):
    s = socket.socket(socket.AF_INET6); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1); s.bind(("::", p)); s.listen(8)
    while True: s.accept()[0].close()
def e():
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("0.0.0.0", 8443 + 1000)); s.listen(8)
    while True:
        c = s.accept()[0]
        def echo(c=c):
            while True:
                d = c.recv(64)
                if not d: return
                c.sendall(d)
        threading.Thread(target=echo, daemon=True).start()
for p in (22, 443, 6443): threading.Thread(target=t, args=(p,), daemon=True).start()
threading.Thread(target=e, daemon=True).start()
print("ready", flush=True); threading.Event().wait()
"""
SERVE_ONE = """
import socket
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("0.0.0.0", %d)); s.listen(8)
print("ready", flush=True)
while True: s.accept()[0].close()
"""
# Opens a connection, says so, and answers "alive" or "cut" for every line it is asked.
HOLD = """
import socket, sys
s = socket.socket(); s.settimeout(2); s.connect(("%s", 9443)); s.sendall(b"a"); s.recv(8); print("held", flush=True)
for _ in sys.stdin:
    try:
        s.sendall(b"b"); print("alive" if s.recv(8) else "cut", flush=True)
    except OSError:
        print("cut", flush=True)
"""
# Counts the box's announcements that arrive on this machine.
HEAR = """
import socket, sys, time
socks = []
for p in %r:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0", p)); s.settimeout(0.05); socks.append((p, s))
print("ready", flush=True)
got, end = set(), time.time() + 3
while time.time() < end:
    for p, s in socks:
        try: s.recvfrom(64); got.add(p)
        except OSError: pass
print(sorted(got), flush=True)
"""


def py(name, code, **k):
    return subprocess.Popen(["ip", "netns", "exec", NS[name], sys.executable, "-I", "-c", code],
                            stdout=subprocess.PIPE, text=True, **k)


def tcp6_open(client, ip, port):
    c = ns(client, sys.executable, "-I", "-c",
           f"import socket;s=socket.socket(socket.AF_INET6);s.settimeout(1.5)\n"
           f"try: s.connect(('{ip}',{port}));print('open')\nexcept Exception: print('closed')")
    return c.stdout.strip() == "open"


def home(card, on):
    """What onemind-away does when NetworkManager connects or disconnects a card."""
    ns("box", "nft", f"{'add' if on else 'destroy'} element inet onemind_host home_cards {{ \"{card}\" }}")


def load_nm_image():
    """The two files in one transaction, as the include in host.nft loads them (and as a firewall restart does)."""
    with open(RULES, encoding="utf-8") as f, open(AWAY_RULES, encoding="utf-8") as g:
        text = re.sub(r"(?m)^include .*$", "", f.read()) + g.read()
    ns("box", "nft", "-f", "-", input=text)


def hears(client, box_ip, ip):
    p = py(client, HEAR % (QUIET,))
    assert p.stdout.readline().strip() == "ready"
    ns("box", sys.executable, "-I", "-c", "import socket\ns=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)\n"
       f"s.bind(('{box_ip}',0))\nfor p in {QUIET}:\n try: s.sendto(b'x',('{ip}',p))\n except OSError: pass")
    return p.communicate(timeout=20)[0].strip()


def away_phase():
    results = []

    def judge(what, got, want):
        good = got == want
        results.append(good)
        print(f"away: {what}: got={got} want={want} -> {'PASS' if good else 'FAIL'}")

    ns("box", "ip", "addr", "add", HOTEL_BOX + "/24", "dev", "vpubb")
    ns("pub", "ip", "addr", "add", HOTEL_CLIENT + "/24", "dev", "vpubc")
    for who, dev, a in (("box", "vpubb", HOTEL6_BOX), ("pub", "vpubc", HOTEL6_CLIENT), ("box", "vlanb", LAN6_BOX), ("lan", "vlanc", LAN6_CLIENT)):
        ns(who, "ip", "-6", "addr", "add", a + "/64", "dev", dev, "nodad")
    ns("box", "sysctl", "-qw", "net.ipv4.ip_forward=1")
    ns("box", "nft", "-f", "-", input="table ip apptest { chain pre { type nat hook prerouting priority dstnat; "
       f"tcp dport {APP_PORT} dnat to 10.42.0.5:8080; }}\n}}\n")
    helpers = [py("box", V6_ECHO), py("pod", SERVE_ONE % 8080), py("pub", SERVE_ONE % 7777)]
    try:
        for h in helpers:
            assert h.stdout.readline().strip() == "ready"
        for card in ("lan", "pub"):
            ns(card, "ip", "route", "replace", "default", "via", BOX_LAN if card == "lan" else HOTEL_BOX)
        t, u = probe("pub", HOTEL_BOX)
        judge("a networkd image, a stranger on a private address reaches what the LAN does (as today)", (t, u), (LAN_TCP, LAN_UDP))
        judge("  and the app's port", tcp_open("pub", HOTEL_BOX, APP_PORT), True)

        load_nm_image()
        judge("no card connected yet: home card, tcp and udp", probe("lan", BOX_LAN), (set(), {41641}))
        home("vlanb", True)
        judge("home card open: exactly what it was before", probe("lan", BOX_LAN), (LAN_TCP, LAN_UDP))
        judge("the pod still reaches what it did", probe("pod", BOX_LAN), (POD_TCP, POD_UDP))
        judge("away card: only the mesh port", probe("pub", HOTEL_BOX), (set(), {41641}))
        judge("home app port", tcp_open("lan", BOX_LAN, APP_PORT), True)
        judge("away app port (forwarded, never reaches input)", tcp_open("pub", HOTEL_BOX, APP_PORT), False)
        judge("away, but aimed at the box's home address", [tcp_open("pub", BOX_LAN, p) for p in (443, APP_PORT)], [False, False])
        judge("IPv6 home 443, 22, 6443", [tcp6_open("lan", LAN6_BOX, p) for p in (443, 22, 6443)], [True, False, False])
        judge("IPv6 away 443, 22, 6443", [tcp6_open("pub", HOTEL6_BOX, p) for p in (443, 22, 6443)], [False, False, False])
        judge("ping still answers away, IPv4 and IPv6", [ns("pub", "ping", *v, "-c1", "-W2", a, check=False).returncode
              for v, a in (((), HOTEL_BOX), (("-6",), HOTEL6_BOX))], [0, 0])
        judge("the box's own request on the away card is answered", ns("box", sys.executable, "-I", "-c",
              f"import socket;s=socket.socket();s.settimeout(3);s.connect(('{HOTEL_CLIENT}',7777));print('ok')", check=False).stdout.strip(), "ok")

        # Sharing, SSH and a port the owner opened: the same lines their units write.
        for cmd in smb_unit_nft("ExecStartPre"):
            ns("box", *cmd)
        ns("box", "nft", "add", "rule", "inet", "onemind_host", "ssh", "tcp", "dport", "22", "accept")
        ns("box", "nft", "add", "rule", "inet", "onemind_host", "owner_lan", "tcp", "dport", "{ 4222, 9443 }", "accept")
        extra = LAN_TCP | {22, 445, 4222}
        judge("sharing, SSH and an owner port at home", probe("lan", BOX_LAN)[0], extra)
        judge("sharing, SSH and an owner port away", probe("pub", HOTEL_BOX), (set(), {41641}))

        # The mark changes while a session is open: it is cut, not only new ones.
        hold = py("lan", HOLD % BOX_LAN, stdin=subprocess.PIPE)
        assert hold.stdout.readline().strip() == "held"

        def ask():
            hold.stdin.write("x\n"); hold.stdin.flush()
            return hold.stdout.readline().strip()
        judge("an open session at home", ask(), "alive")
        home("vlanb", False)
        judge("the same session after the card stops being home", ask(), "cut")
        hold.kill()
        judge("the card that was home, now away", probe("lan", BOX_LAN), (set(), {41641}))
        home("vlanb", True)

        # A firewall restart: no open moment on the away card, and the home card stays open.
        flood = py("pub", "import socket,time\nn=0;end=time.time()+4\nprint('ready',flush=True)\nwhile time.time()<end:\n"
                   f" s=socket.socket();s.settimeout(0.05)\n try: s.connect(('{HOTEL_BOX}',443)); n+=1\n except OSError: pass\n s.close()\nprint(n)")
        assert flood.stdout.readline().strip() == "ready"
        for _ in range(20):
            load_nm_image()
            time.sleep(0.1)
        judge("connections that got in on the away card during 20 firewall restarts", flood.communicate(timeout=30)[0].strip(), "0")
        judge("home after the restarts, without the script", tcp_open("lan", BOX_LAN, 443), True)

        # The table is lost: the next start of the firewall closes every card until onemind-away.service has run.
        ns("box", "nft", "delete", "table", "inet", "onemind_host")
        load_nm_image()
        judge("after a lost table, home", tcp_open("lan", BOX_LAN, 443), False)
        judge("after a lost table, away", tcp_open("pub", HOTEL_BOX, 443), False)
        home("vlanb", True)

        judge("announcements heard at home", hears("lan", BOX_LAN, "172.31.250.2"), str(QUIET))
        judge("announcements heard away", hears("pub", HOTEL_BOX, HOTEL_CLIENT), "[]")

        for c in ("away", "away_quiet"):     # recovery mode (onemind-recovery.service.d/10-networkmanager.conf)
            ns("box", "nft", "flush", "chain", "inet", "onemind_host", c)
        judge("recovery mode answers as before", probe("pub", HOTEL_BOX), (LAN_TCP, LAN_UDP))
    finally:
        for h in helpers:
            h.kill()
    return all(results)


def main():
    if os.geteuid() != 0:
        print("needs root"); return 2
    teardown()
    ok, srv = True, None
    try:
        setup()
        srv = subprocess.Popen(["ip", "netns", "exec", NS["box"], sys.executable, "-I", "-c", LISTENER % (TCP, UDP)],
                               stdout=subprocess.PIPE, text=True)
        assert srv.stdout.readline().strip() == "ready"
        time.sleep(0.3)
        for client, ip, wt, wu in (("lan", BOX_LAN, LAN_TCP, LAN_UDP), ("pub", BOX_PUB, PUB_TCP, PUB_UDP),
                                   ("pod", BOX_LAN, POD_TCP, POD_UDP)):
            t, u = probe(client, ip)
            good = t == wt and u == wu
            ok &= good
            print(f"{client}: tcp open={sorted(t)} want={sorted(wt)} udp open={sorted(u)} want={sorted(wu)} -> "
                  f"{'PASS' if good else 'FAIL'}")
        ok &= setup_wizard_phase()
        ok &= samba_phase()
        ok &= away_phase()
    finally:
        if srv:
            srv.kill()
        teardown()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
