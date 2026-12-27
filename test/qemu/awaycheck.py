# SPDX-License-Identifier: Apache-2.0
"""Away from home, the hub closes its doors: AW1-AW10 (WO-122). Criteria: test/qemu/CRITERIA-FIREWALL.md section 6
(pre-registered). firewall.py calls away() after FW8, with its two VMs.

The box's second link is home, its third link carries a connection marked "away" and leads to the same scanner. What
got in is judged on the box: a table of this file notes every new packet of the away card before and after
host-away.nft, for the box itself and for what k3s forwards to an app.
"""
import json, re, shlex, time

MAC = {"box": "52:54:00:fe:02:01", "scan": "52:54:00:fe:02:02"}
CON = "onemind-away-test"
V4 = {"box": "192.168.78.1", "scan": "192.168.78.2"}
V6 = {"box": "fd00:78::1", "scan": "fd00:78::2"}
SAME = {"box": "192.168.77.11", "scan": "192.168.77.12"}      # AW5: inside the home link's range
APP, OWNER = 30053, 39094
DOORS = {22, 445, OWNER, APP}
UDP = [67, 123, 137, 138, 1900, 3478, 3479, 3702, 5353, 5355, 8472, 9999, 41641, 51820, 51821]
QUIET = (137, 138, 1900, 3702, 5353, 5355)
MESH = [["udp", 41641]]
IDS = [f"AW{i}" for i in range(1, 11)]
K3S_CHECK = "/usr/lib/onemind/onemind-k3s-check"
SCRIPT = "/usr/lib/onemind/onemind-away"

TABLE = """add table inet onemind_awtest
delete table inet onemind_awtest
table inet onemind_awtest {
  set seen { type inet_proto . inet_service; flags dynamic; size 131072; }
  set passed { type inet_proto . inet_service; flags dynamic; size 131072; }
  counter arrived { }
  chain before {
    type filter hook prerouting priority -151; policy accept;
    iifname "%(card)s" meta l4proto { tcp, udp } ct direction original counter name "arrived" add @seen { meta l4proto . th dport }
  }
  chain after {
    type filter hook prerouting priority -149; policy accept;
    iifname "%(card)s" meta l4proto { tcp, udp } ct direction original add @passed { meta l4proto . th dport }
  }
}
"""

# What the table holds: how many TCP ports arrived, which UDP ports, and everything that got past.
READ_PY = r'''
import json, subprocess
def members(name):
    d = json.loads(subprocess.run(["nft", "-j", "list", "set", "inet", "onemind_awtest", name], capture_output=True, text=True, check=True).stdout)
    out = set()
    for i in d["nftables"]:
        for e in i.get("set", {}).get("elem", []):
            e = e.get("elem", {}).get("val", e) if isinstance(e, dict) else e
            out.add(tuple(e["concat"]))
    return out
s, p = members("seen"), members("passed")
print("AWREAD " + json.dumps({"seen_tcp": sum(x[0] == "tcp" for x in s), "seen_udp": sorted(x[1] for x in s if x[0] == "udp"),
                              "passed_count": len(p), "passed": sorted(map(list, p))[:40]}), flush=True)
'''

# Connects to every port, without waiting for silence longer than needed: a batch is 500 ports and 0.4 s.
SCAN_PY = r'''
import errno, json, select, socket, sys, time
dst, src, dev, tcp, udp = sys.argv[1:6]
ports = range(1, 65536) if tcp == "all" else [int(x) for x in tcp.split(",") if x]
fam = socket.AF_INET6 if ":" in dst else socket.AF_INET
def sock(kind):
    s = socket.socket(fam, kind); s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, dev.encode()); s.bind((src, 0)); s.setblocking(False)
    return s
got = {}
for i in range(0, len(ports), 500):
    poll, live, end = select.poll(), {}, time.time() + (0.4 if tcp == "all" else 1.5)
    for p in ports[i:i + 500]:
        s = sock(socket.SOCK_STREAM); s.connect_ex((dst, p)); live[s.fileno()] = (s, p); poll.register(s, select.POLLOUT)
    while live and time.time() < end:
        for fd, _ in poll.poll(50):
            s, p = live.pop(fd); poll.unregister(fd); e = s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR); s.close()
            if e == 0: got[p] = "open"
            elif e == errno.ECONNREFUSED: got[p] = "refused"
    for s, _ in live.values(): s.close()
for p in [int(x) for x in udp.split(",") if x]:
    s = sock(socket.SOCK_DGRAM)
    for _ in range(3):
        try: s.sendto(b"x", (dst, p))
        except OSError: pass
        time.sleep(0.02)
    s.close()
print("AWSCAN " + json.dumps({"open": sorted(p for p in got if got[p] == "open"), "refused": sorted(p for p in got if got[p] == "refused")}), flush=True)
'''

# Sends without a pause until the stop file is there. An answer of any kind means a packet got in.
FLOOD_PY = r'''
import collections, errno, json, os, socket, sys, time
dst, src, dev, stop, out = sys.argv[1:6]
def sock(kind):
    s = socket.socket(socket.AF_INET, kind); s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, dev.encode()); s.bind((src, 0)); s.setblocking(False)
    return s
u, live, got, sent, n = sock(socket.SOCK_DGRAM), collections.deque(), [], 0, 0
u.connect((dst, 5353))
def look(s):
    if s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) == errno.ECONNREFUSED: return "refused"
    try: s.getpeername(); return "open"
    except OSError: return None
while not os.path.exists(stop):
    n += 1
    for p in (443, 8443, 30053):
        try:
            s = sock(socket.SOCK_STREAM); sent += 1
            if s.connect_ex((dst, p)) == errno.ECONNREFUSED: got.append(["tcp", p, "refused"]); s.close()
            else: live.append((time.time(), s, p))
        except OSError: pass
    try: u.send(b"x"); sent += 1
    except OSError as e:
        if e.errno == errno.ECONNREFUSED: got.append(["udp", 5353, "refused"])
    try: u.recv(64); got.append(["udp", 5353, "answer"])
    except OSError as e:
        if e.errno == errno.ECONNREFUSED: got.append(["udp", 5353, "refused"])
    while live and time.time() - live[0][0] > 1:
        _, s, p = live.popleft(); r = look(s); s.close()
        if r: got.append(["tcp", p, r])
    time.sleep(0.005)
time.sleep(1)
for _, s, p in live:
    r = look(s)
    if r: got.append(["tcp", p, r])
json.dump({"sent": sent, "got": got[:20], "got_count": len(got)}, open(out, "w"))
'''

# Brings a connection up and times it: when is the address there, when is the card in the open list, when is it up.
UP_PY = r'''
import json, subprocess, sys, threading, time
con, card, lead, tail = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
def out(*a): return subprocess.run(a, capture_output=True, text=True).stdout
rows, stop = [], threading.Event()
def sample():
    while not stop.is_set():
        addr = " inet " in out("ip", "-4", "-o", "addr", "show", "dev", card, "scope", "global")
        listed = '"%s"' % card in out("nft", "list", "set", "inet", "onemind_host", "home_cards")
        c = out("nft", "list", "counter", "inet", "onemind_awtest", "arrived").split()
        rows.append((time.monotonic(), addr, listed, int(c[c.index("packets") + 1]) if "packets" in c else 0))
t = threading.Thread(target=sample); t.start()
time.sleep(lead)
rc = subprocess.run(["nmcli", "--wait", "45", "connection", "up", con], capture_output=True, text=True).returncode
up = time.monotonic()
time.sleep(tail); stop.set(); t.join()
a = next((r for r in rows if r[1]), None)
b = next((r for r in rows if r[2] and a and r[0] >= a[0]), None)
last = [r for r in rows if r[0] <= up][-1]
print("AWUP " + json.dumps({"rc": rc, "samples": len(rows), "address_to_up_s": round(up - a[0], 3) if a else None,
      "address_to_open_s": round(b[0] - a[0], 3) if b else None,
      "before": a[3] - rows[0][3] if a else 0, "between": last[3] - a[3] if a else 0, "after": rows[-1][3] - last[3]}), flush=True)
'''

# Listeners for the doors nothing answers on in the fixture image. 39094 answers with what it is sent.
LISTEN_PY = r'''
import socket, threading
def talk(c):
    try:
        while True:
            d = c.recv(64)
            if not d: break
            c.sendall(d)
    except OSError: pass
    c.close()
def serve(p):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try: s.bind(("0.0.0.0", p))
    except OSError: return
    s.listen(16)
    while True: threading.Thread(target=talk, args=(s.accept()[0],), daemon=True).start()
for p in (22, 445, 39094): threading.Thread(target=serve, args=(p,), daemon=True).start()
threading.Event().wait(5400)
'''

# One open connection: a line in the file for every answer.
HOLD_PY = r'''
import socket, sys, time
s = socket.socket(); s.settimeout(1); s.connect((sys.argv[1], 39094)); f = open(sys.argv[2], "w")
for _ in range(120):
    try:
        s.sendall(b"b")
        if s.recv(64): f.write("alive\n"); f.flush()
    except OSError: pass
    time.sleep(0.25)
'''

# Everything the box sends on a link, by kind.
HEAR_PY = r'''
import collections, json, socket, struct, sys, threading, time
def hear(dev, mac, res):
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)); s.bind((dev, 0)); s.settimeout(0.5)
    end = time.time() + 40
    while time.time() < end:
        try: d = s.recv(2048)
        except OSError: continue
        if d[6:12] != bytes.fromhex(mac.replace(":", "")): continue
        et = struct.unpack("!H", d[12:14])[0]
        if et == 0x800: proto, off = d[23], 14 + (d[14] & 15) * 4
        elif et == 0x86dd: proto, off = d[20], 54
        else: res["ether-%04x" % et] += 1; continue
        if proto in (6, 17) and len(d) >= off + 4: res[("tcp-" if proto == 6 else "udp-") + str(struct.unpack("!H", d[off + 2:off + 4])[0])] += 1
        else: res["ip-%d" % proto] += 1
out = [collections.Counter(), collections.Counter()]
th = [threading.Thread(target=hear, args=(sys.argv[1 + 2 * i], sys.argv[2 + 2 * i], out[i])) for i in (0, 1)]
[t.start() for t in th]; [t.join() for t in th]
print("AWHEAR " + json.dumps(out), flush=True)
'''

SERVICE = """apiVersion: v1
kind: Service
metadata: {name: onemind-away-test, namespace: kube-system}
spec:
  type: NodePort
  selector: {k8s-app: kube-dns}
  ports: [{name: dns-tcp, protocol: TCP, port: 53, targetPort: 53, nodePort: 30053}]
"""


# ---- verdicts (test/unit/test_qemu_awaycheck.py) ----

def line(out, tag):
    """The JSON after a tag at the start of a line, or {}."""
    m = re.findall(rf"^{tag} (.*?)\s*$", out, re.M)
    try:
        return json.loads(m[-1]) if m else {}
    except ValueError:
        return {}


def nothing_past(read, allowed=()):
    """Something arrived, and nothing but `allowed` got past the away list."""
    return bool(read) and (read["seen_tcp"] > 0 or bool(read["seen_udp"])) and read["passed_count"] == len(read["passed"]) \
        and all(p in allowed for p in read["passed"])


def aw1(up, read):
    return up.get("rc") == 0 and min(up.get("before", 0), up.get("between", 0), up.get("after", 0)) > 0 and nothing_past(read)


def aw2(up, reached):
    return up.get("rc") == 0 and up.get("address_to_open_s") is not None and up["address_to_open_s"] <= 5 and reached


def aw3(read, scan):
    return nothing_past(read, MESH) and read["passed"] == MESH and read["seen_tcp"] == 65535 and set(read["seen_udp"]) >= set(UDP) \
        and scan == {"open": [], "refused": []}


def aw10(away, home):
    return not any(away.get(f"udp-{p}") for p in QUIET) and home.get("udp-5353", 0) > 0


# ---- the run ----

def link_args(who, port):
    nd = f"socket,id=awlink,{'listen' if who == 'box' else 'connect'}=127.0.0.1:{port}"
    return ["-netdev", nd, "-device", f"virtio-net-pci,netdev=awlink,mac={MAC[who]}"]


class Run:
    def __init__(self, fw, fb, box, scan):
        self.fw, self.fb, self.box, self.scan = fw, fb, box, scan
        self.home = {k: fw.ADDR["lan"][k] for k in ("box", "scan")}
        for vm, scripts in ((box, (("read", READ_PY), ("up", UP_PY), ("listen", LISTEN_PY))),
                            (scan, (("scan", SCAN_PY), ("flood", FLOOD_PY), ("hold", HOLD_PY), ("hear", HEAR_PY)))):
            for name, text in scripts:
                fb.send_file(vm, f"/run/aw{name}.py", text)
        self.card = {w: {"away": self.by_mac(vm, MAC[w]), "home": self.by_mac(vm, fw.MAC[w])} for w, vm in (("box", box), ("scan", scan))}

    def by_mac(self, vm, mac):
        _, out = vm.run(f"ip -o link | awk '/{mac}/ {{sub(\":\",\"\",$2); print \"CARD=\" $2; exit}}'")
        m = re.findall(r"^CARD=(\S+)", out, re.M)
        if not m:
            raise RuntimeError(f"no network card with MAC {mac}")
        return m[-1]

    def py(self, vm, name, *args, timeout=120):
        return vm.run(f"{self.fb.PY} -I /run/aw{name}.py {' '.join(shlex.quote(str(a)) for a in args)}", timeout)[1]

    def bg(self, vm, name, *args):
        vm.run(f"(nohup {self.fb.PY} -I /run/aw{name}.py {' '.join(shlex.quote(str(a)) for a in args)} >/dev/null 2>&1 &)")

    def nmcli(self, args, timeout=90):
        return self.box.run(f"nmcli --wait 45 {args} >/dev/null 2>&1", timeout)[0]

    def table(self):
        self.fb.send_file(self.box, "/run/awtable.nft", TABLE % {"card": self.card["box"]["away"]})
        if self.box.run("nft -f /run/awtable.nft")[0] != 0:
            raise RuntimeError("the counting table was not loaded")

    def reset(self):
        self.box.run("nft flush set inet onemind_awtest seen; nft flush set inet onemind_awtest passed")

    def read(self):
        return line(self.py(self.box, "read"), "AWREAD")

    def scan_home(self, ports):
        out = self.py(self.scan, "scan", self.home["box"], self.home["scan"], self.card["scan"]["home"], ",".join(map(str, ports)), "")
        return line(out, "AWSCAN").get("open")

    def scan_away(self, dst, src, tcp, udp=(), timeout=300):
        tcp = tcp if tcp == "all" else ",".join(map(str, tcp))
        return line(self.py(self.scan, "scan", dst, src, self.card["scan"]["away"], tcp, ",".join(map(str, udp)), timeout=timeout), "AWSCAN")

    def wait(self, look, timeout):
        """Seconds until look() is true, or None."""
        t0 = time.time()
        while time.time() - t0 <= timeout:
            if look():
                return round(time.time() - t0, 1)
            time.sleep(1)
        return None

    def home_open(self, timeout=60):
        return self.wait(lambda: self.scan_home([443]) == [443], timeout)

    def flood(self):
        self.scan.run("rm -f /run/awstop /run/awflood.json")
        self.bg(self.scan, "flood", V4["box"], V4["scan"], self.card["scan"]["away"], "/run/awstop", "/run/awflood.json")
        time.sleep(2)

    def flood_end(self):
        _, out = self.scan.run("touch /run/awstop; sleep 4; echo \"AWFLOOD $(cat /run/awflood.json)\"")
        return line(out, "AWFLOOD")

    def doors(self, rules_only=False):
        """Sharing, SSH and an owner port, as their units write them, and an app's node port."""
        self.box.run("nft add rule inet onemind_host samba tcp dport 445 accept; nft add rule inet onemind_host ssh tcp dport 22 accept")
        self.bg(self.box, "listen")
        if rules_only:
            return
        self.fw.host_api(self.box, "POST", "/v1/firewall/allow", {"id": "aw-1", "proto": "tcp", "port": OWNER, "scope": "lan"})
        self.fw.host_api(self.box, "POST", "/v1/firewall/allow/aw-1/confirm")
        self.fb.send_file(self.box, "/run/awsvc.yaml", SERVICE)
        self.box.run("k3s kubectl apply -f /run/awsvc.yaml; sleep 5", 60)

    def link(self):
        """The away link: an ordinary connection on the scanner, one marked away (not connected yet) on the box."""
        s, b = self.card["scan"]["away"], self.card["box"]["away"]
        add = "nmcli connection add type ethernet con-name {c} ifname {i} ipv4.method manual ipv4.addresses {a}/24 ipv4.never-default yes " \
              "ipv6.method manual ipv6.addresses {a6}/64 ipv6.never-default yes {more}"
        rc, _ = self.box.run(add.format(c=CON, i=b, a=V4["box"], a6=V6["box"], more="connection.zone away connection.autoconnect no "
                                        "ipv4.route-metric 900 ipv6.route-metric 900")   # AW5: home answers over the home card
                             + f"; rc=$?; nmcli device disconnect {b}; [ $rc = 0 ]", 60)
        rc2, _ = self.scan.run(add.format(c=CON, i=s, a=V4["scan"], a6=V6["scan"], more="") + f" && nmcli --wait 45 connection up {CON}", 60)
        # What leaves by the away card always goes to the box's away card, whatever the address (AW5).
        rc3, _ = self.scan.run(f"ip route replace default dev {s} table 78 && ip rule add oif {s} lookup 78 && "
                               + " && ".join(f"ip neigh replace {a} lladdr {MAC['box']} dev {s} nud permanent"
                                             for a in (V4["box"], V6["box"], SAME["box"], self.home["box"])))
        if rc or rc2 or rc3:
            raise RuntimeError(f"the away link was not set up: box={rc} scanner={rc2} routes={rc3}")


def away(box, scan, record, fw, fb):
    rc, _ = box.run('[ "$(cat /usr/lib/onemind/network-stack)" = networkmanager ]')
    if rc != 0:
        for i in IDS:
            record(i, "BLOCKED", "a networkd image: no network card is closed there")
        return False
    r = Run(fw, fb, box, scan)
    here, there = r.card["box"]["home"], r.card["box"]["away"]
    ports = sorted(set(fw.TCP) | {APP, OWNER})

    box.mark("AW: the away link and the doors that are open at home")
    r.link(); r.table(); r.doors()
    baseline = r.scan_home(ports)

    box.mark("AW1 no open moment on the away card")
    r.flood()
    up = line(r.py(box, "up", CON, there, 3, 10), "AWUP")
    got, read = r.flood_end(), r.read()
    record("AW1", aw1(up, read) and got.get("got_count") == 0, f"{up} {read} flood={got}")
    box.run(f"nmcli connection modify {CON} connection.autoconnect yes")     # it must come back by itself in AW6 and AW8

    box.mark("AW2 how long the doors stay shut at home")
    r.nmcli(f"connection down {fw.LINK_CON}")
    up = line(r.py(box, "up", fw.LINK_CON, here, 0.5, 6), "AWUP")
    record("AW2", aw2(up, r.home_open(10) is not None), f"{up}")

    box.mark("AW3 every TCP port and the named UDP ports from the away side")
    verdicts, detail = [], []
    for name, a in (("ipv4", V4), ("ipv6", V6)):
        r.reset()
        s = r.scan_away(a["box"], a["scan"], "all", UDP)
        read = r.read()
        if read.get("seen_tcp") != 65535:                                   # the second try of the criteria
            again = r.scan_away(a["box"], a["scan"], "all", UDP)
            s = {k: sorted(set(s.get(k, [])) | set(again.get(k, ["none"]))) for k in ("open", "refused")}
            read = r.read()
        verdicts.append(aw3(read, s)); detail.append(f"{name}: {read} scanner={s}")
    record("AW3", all(verdicts), " ".join(detail))

    box.mark("AW4 the home side finds what it found before")
    now = r.scan_home(ports)
    record("AW4", bool(now) and now == baseline and DOORS <= set(now), f"before={baseline} now={now} doors={sorted(DOORS)}")

    box.mark("AW5 the same address range on both cards")
    r.nmcli(f"connection modify {CON} ipv4.addresses {SAME['box']}/24"); a = r.nmcli(f"connection up {CON}")
    scan.run(f"ip addr add {SAME['scan']}/32 dev {r.card['scan']['away']}")
    r.reset()
    s1 = r.scan_away(SAME["box"], SAME["scan"], ports); s2 = r.scan_away(r.home["box"], SAME["scan"], ports)
    read, h = r.read(), r.home_open(10)
    record("AW5", a == 0 and nothing_past(read) and read["seen_tcp"] == len(ports) and h is not None, f"{read} away={s1} home_address={s2} home_443_after={h}s")
    r.nmcli(f"connection modify {CON} ipv4.addresses {V4['box']}/24"); r.nmcli(f"connection up {CON}")

    box.mark("AW6 restart the firewall, NetworkManager and the box while the scanner sends")
    r.reset(); r.flood()
    closed = lambda: f'"{there}"' not in box.run("nft list set inet onemind_host home_cards")[1]
    steps = {}
    for unit in ("onemind-firewall", "NetworkManager"):
        rc, _ = box.run(f"systemctl restart {unit}", 90)
        steps[unit] = {"rc": rc, "home_after_s": r.home_open(), "closed": closed()}
    connected = r.wait(lambda: box.run(f"nmcli -t -f DEVICE,STATE device | grep -qx {there}:connected")[0] == 0, 60) is not None
    read = r.read()
    box.failfast = False                                                    # a restart is what this step does
    fb.reboot_and_wait(box); box.shell_ready()
    hz = fb.http_code(box, f"{fb.GW}/healthz", timeout=900)
    steps["box"] = {"rc": 0 if hz == "200" else 1, "home_after_s": r.home_open(), "closed": closed()}
    back = r.wait(lambda: box.run(f"nmcli -t -f DEVICE,STATE device | grep -qx {there}:connected")[0] == 0, 60) is not None
    got = r.flood_end()
    record("AW6", all(s["rc"] == 0 and s["home_after_s"] is not None and s["closed"] for s in steps.values()) and connected and back
           and nothing_past(read) and got.get("sent", 0) > 0 and got.get("got_count") == 0, f"{steps} away_connected={connected}/{back} {read} flood={got}")
    for name, text in (("read", READ_PY), ("up", UP_PY), ("listen", LISTEN_PY)):
        fb.send_file(box, f"/run/aw{name}.py", text)                        # /run is new after a restart
    r.table(); r.doors(rules_only=True)

    box.mark("AW7 the mark changes while the card is connected")
    reach = lambda: r.scan_away(V4["box"], V4["scan"], [443, OWNER]).get("open")
    r.nmcli(f"connection modify {CON} connection.zone ''")
    opened = r.wait(lambda: reach() == [443, OWNER], 30)
    r.bg(scan, "hold", V4["box"], "/run/awhold")
    alive = lambda: int((re.findall(r"^ALIVE=(\d+)", scan.run("echo ALIVE=$(grep -c alive /run/awhold)")[1], re.M) or ["0"])[-1])
    time.sleep(3); before = alive()
    r.nmcli(f"connection modify {CON} connection.zone away")
    time.sleep(5)
    at5 = alive(); r.reset(); shut = reach(); time.sleep(4); later, read = alive(), r.read()
    record("AW7", opened is not None and before > 0 and later == at5 and shut == [] and nothing_past(read),
           f"open_after={opened}s session_answers before={before} at_5s={at5} later={later} reached_after_5s={shut} {read}")

    box.mark("AW8 without the script, and a card that comes back")
    r.reset(); r.flood()
    hid, _ = box.run(f"mount --bind /dev/null {SCRIPT}")
    r.nmcli(f"connection down {CON}"); a = r.nmcli(f"connection up {CON}")
    time.sleep(3); without = r.read()
    shown, _ = box.run(f"umount {SCRIPT}")
    r.reset()
    b, _ = box.run(f"D=$(basename $(readlink -f /sys/class/net/{there}/device)); cd /sys/bus/virtio/drivers/virtio_net && echo $D > unbind && sleep 2 && "
                   f"! test -e /sys/class/net/{there} && echo $D > bind; rc=$?; cd /; [ $rc = 0 ]")
    back = r.wait(lambda: box.run(f"nmcli -t -f DEVICE,STATE device | grep -qx {there}:connected")[0] == 0, 60)
    time.sleep(3); plugged, got = r.read(), r.flood_end()
    record("AW8", hid == a == shown == b == 0 and back is not None and nothing_past(without) and nothing_past(plugged) and got.get("got_count") == 0,
           f"without_script={without} plugged_in={plugged} connected_after={back}s flood={got}")

    box.mark("AW9 it says so, and the health check would send an update back")

    def says():
        _, d = fw.host_api(box, "GET", "/v1/network")
        by = {i["name"]: [i.get("zone"), i.get("doors")] for i in (d or {}).get("interfaces", [])}
        return by.get(here), by.get(there)
    check = lambda: (re.findall(r"^(ok .*|fail G\d+: .*?)\s*$", box.run(K3S_CHECK, 60)[1], re.M) or ["none"])[-1]
    r.wait(lambda: check().startswith("ok"), 180)
    s1 = says()
    box.run(f"nft 'destroy element inet onemind_host home_cards {{ \"{here}\" }}'")
    s2, c2 = says(), check()
    box.run("systemctl start onemind-away.service", 60)
    s3, c3 = says(), check()
    record("AW9", s1 == s3 == (["home", "open"], ["away", "closed"]) and s2[0] == ["home", "closed"] and c2.startswith("fail G6:") and here in c2
           and c3.startswith("ok"), f"at_first={s1} taken_out={s2} {c2!r} afterwards={s3} {c3!r}")

    box.mark("AW10 the box keeps quiet on the away link")
    box.run("(nohup sh -c 'sleep 5; systemctl restart avahi-daemon' >/dev/null 2>&1 &)")
    heard = line(r.py(scan, "hear", r.card["scan"]["away"], MAC["box"], r.card["scan"]["home"], fw.MAC["box"], timeout=90), "AWHEAR")
    a, h = heard if isinstance(heard, list) else ({}, {})
    record("AW10", aw10(a, h), f"away={a} home={h}")
    return True
