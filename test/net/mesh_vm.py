#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Mesh suite: the hub's own relay, MagicDNS, no Tailscale Inc, device removal (criteria: test/net/CRITERIA-MESH.md).

Reuses the 2-VM harness (two_vm.py) for setup: boot, hub install, owner-approved join. Then checks M-1..M-9, each
PASS, FAIL or BLOCKED with evidence; a criterion whose feature is not in the source tree is BLOCKED with the reason.
The criteria file is pre-registered: do not change it to fit a result.

  python3 -I test/net/mesh_vm.py --results test/net/results/mesh.json [--with-newest-client] [--only M-1]

Environment: as two_vm.py (ONEMIND_NET_SRC_REF, ONEMIND_NET_STRICT, ONEMIND_NET_CACHE, ONEMIND_NET_KEEP).
"""
import argparse, hashlib, json, os, platform, re, shutil, struct, subprocess, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import two_vm as t2  # noqa: E402  (same folder; -I does not add it)

CRITERIA = [
    ("M-1", "config Headscale accepts in every reach mode; the safety-check mirror agrees with Headscale"),
    ("M-2", "only the hub's relay (region 999) in every DERP map"),
    ("M-3", "relay fallback: DERP-only path with 0 loss"),
    ("M-4", "MagicDNS names resolve; the machine's own DNS is kept"),
    ("M-5", "no DNS query or packet to Tailscale Inc"),
    ("M-6", "removing a device cuts it off within 60 s"),
    ("M-7", "phone-style interactive sign-in through the owner's approval"),
    ("M-8", "newest Tailscale client joins the pinned Headscale (informational)"),
    ("M-9", "nothing talks to Tailscale Inc while Headscale is down (join and reconnect)"),
]
INFORMATIONAL = {"M-8"}
TS_INC = re.compile(r"\b((?:controlplane|login)\.tailscale\.com|log\.tailscale\.io|derp[0-9a-z-]*\.tailscale\.com)\.?", re.I)
TS_INC_NAMES = ["controlplane.tailscale.com", "login.tailscale.com", "log.tailscale.io"] + [f"derp{i}.tailscale.com" for i in range(1, 31)]
M1_URLS = ["https://control.onemind.internal:8444", "https://control.onemind.internal",
           "https://onemind.internal:8444", "https://control.onemind-box.internal"]
LIB = "os/rootfs/layers/onemind/usr/lib/onemind"
HS = "/usr/local/bin/headscale -c /etc/onemind/headscale/config.yaml"
CONTROL = "https://control.onemind.internal:8444"
CA = "/etc/onemind/identity/ca.pem"
QUAD100 = ".".join(["100"] * 4)   # quad-100: the MagicDNS resolver every Tailscale client serves
# M-9: the built-in addresses (CRITERIA-MESH.md §5) are the sets of the shipped block list in the tree under test.
NO_TS_INC = "os/rootfs/layers/onemind/usr/lib/onemind/mesh-no-tailscale-inc.nft"
HS_UP = f"for i in $(seq 1 60); do {HS} users list >/dev/null 2>&1 && break; sleep 1; done"


# ---- pure helpers (unit-tested in test/unit/test_mesh_suite.py) ----------------------------------------------
def derp_regions(derp_map_json: str) -> tuple[set, list]:
    """Region IDs and relay host names from `tailscale debug derp-map`."""
    regions = (json.loads(derp_map_json[derp_map_json.index("{"):]).get("Regions") or {}).values()
    return {int(r["RegionID"]) for r in regions}, [n.get("HostName", "") for r in regions for n in r.get("Nodes") or []]


def ping_paths(tailscale_ping_out: str) -> list[str]:
    """The path of each pong line of `tailscale ping`: 'DERP(onemind-hub)' or a direct 'ip:port'."""
    return re.findall(r"^pong from .*? via (\S+)", tailscale_ping_out, re.M)


def nft_counters(nft_text: str) -> list[int]:
    """Packet counts of every `counter packets N bytes M` in `nft list table` output."""
    return [int(n) for n in re.findall(r"counter packets (\d+) bytes \d+", nft_text)]


def ts_inc_queries(dns_log: str) -> list[str]:
    """Tailscale Inc names that appear as queries in a `tcpdump -n` DNS log."""
    return sorted({m.group(1).lower() for line in dns_log.splitlines() if "?" in line for m in TS_INC.finditer(line)})


def dns_query(name: str, qid: int = 0x4f4d) -> bytes:
    labels = b"".join(bytes([len(p)]) + p.encode() for p in name.rstrip(".").split("."))
    return struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + labels + b"\0" + struct.pack(">HH", 1, 1)


def _skip_name(b: bytes, i: int) -> int:
    while b[i] and b[i] & 0xC0 != 0xC0:
        i += 1 + b[i]
    return i + (2 if b[i] & 0xC0 == 0xC0 else 1)


def dns_a_answers(reply: bytes) -> list[str]:
    """IPv4 addresses in the answer section of a DNS reply (enough for MagicDNS A records)."""
    _, _, qd, an, _, _ = struct.unpack(">HHHHHH", reply[:12])
    i = 12
    for _ in range(qd):
        i = _skip_name(reply, i) + 4
    out = []
    for _ in range(an):
        i = _skip_name(reply, i)
        rtype, _, _, rdlen = struct.unpack(">HHIH", reply[i:i + 10])
        i += 10
        if rtype == 1 and rdlen == 4:
            out.append(".".join(str(b) for b in reply[i:i + 4]))
        i += rdlen
    return out


def tls_answers_via(cmd: list, timeout: float = 10.0) -> bool:
    """True when a TLS server answers a ClientHello sent through cmd's stdin and stdout, e.g. `tailscale nc <ip> 443`
    (M-7: "connects" means the far end really answered, not just that nc started). Runs inside the VM."""
    import select, ssl
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE     # reachability only; trust is N2-6's job
    inc, out = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls, answered, end = ctx.wrap_bio(inc, out, server_hostname="hub.onemind.internal"), False, time.time() + timeout
    try:
        while time.time() < end:
            try:
                tls.do_handshake()
                return True
            except ssl.SSLWantReadError:
                pass
            except ssl.SSLError:
                return answered                       # the server spoke TLS back, even if it then refused
            data = out.read()
            if data:
                try:
                    p.stdin.write(data)
                    p.stdin.flush()
                except BrokenPipeError:
                    return answered                   # the pipe command already exited: nothing answered
            if select.select([p.stdout], [], [], 0.5)[0]:
                chunk = os.read(p.stdout.fileno(), 65536)
                if not chunk:
                    return answered
                inc.write(chunk)
                answered = True
        return answered
    finally:
        p.kill()


def hs_field(node: dict, camel: str):
    """A field of one `headscale nodes list -o json` entry. The CLI prints Go's snake_case (ip_addresses,
    given_name); the REST API the gateway reads prints camelCase. Accept either."""
    snake = re.sub(r"([A-Z])", lambda m: "_" + m.group(1).lower(), camel)
    return node.get(camel) if camel in node else node.get(snake)


def approve_args(filed: dict) -> str:
    """curl arguments for POST /v1/actions/{id}/approve: the body names the filed action's plan_sha256 (G-03), so
    the approval is bound to the plan the owner read. An action without a plan fingerprint sends an empty body."""
    body = {"plan_sha256": filed["plan_sha256"]} if filed.get("plan_sha256") else {}
    return "-X POST -H 'Content-Type: application/json' -d " + t2.sh_q(json.dumps(body))


def nft_set_elements(nft_text: str, name: str) -> list[str]:
    """The elements of `set <name> { ... elements = { a, b } }` in an nftables file (comments ignored)."""
    text = re.sub(r"#[^\n]*", "", nft_text)
    m = re.search(r"\bset\s+" + re.escape(name) + r"\s*\{.*?elements\s*=\s*\{([^}]*)\}", text, re.S)
    return [e.strip() for e in m.group(1).split(",") if e.strip()] if m else []


def dns_lines_after(dns_log: str, mark: int) -> str:
    """The lines of a DNS log written after its first `mark` lines (M-9 judges its windows on their own)."""
    return "\n".join(dns_log.splitlines()[mark:])


def pins(path: str) -> dict:
    return dict(re.findall(r'^([A-Za-z0-9_]+)="?([^"\n]*)"?$', open(path).read(), re.M))


# ---- the suite ---------------------------------------------------------------------------------------------
class MeshSuite(t2.Suite):
    def __init__(self, a, work):
        super().__init__(a, work)
        self.M = t2.Results()

    def mblock(self, ids, reason):
        for i in ids:
            if not self.M.done(i):
                self.M.set(i, "BLOCKED", reason)

    # -- M-1: unit level on the host, no VM
    def m1(self, src):
        fb_path = os.path.join(src, LIB, "onemind_firstboot.py")
        txt = open(fb_path).read() if os.path.exists(fb_path) else ""
        self.probes["P-RENDER"] = "def headscale_configtest" in txt and "def server_url_problem" in txt
        if not self.probes["P-RENDER"]:
            return self.M.set("M-1", "BLOCKED", "P-RENDER: onemind_firstboot.py has no headscale_configtest/server_url_problem (TASKS-I I23 not in the tree)")
        p = pins(os.path.join(src, "deploy/pins.env"))
        hs = self.a.headscale_bin or self.fetch_headscale(p)
        ver = subprocess.run([hs, "version"], capture_output=True, text=True).stdout
        if f"v{p['HEADSCALE_VERSION']}" not in ver:
            return self.M.set("M-1", "BLOCKED", f"headscale binary is not the pinned v{p['HEADSCALE_VERSION']}: {ver.strip()[:80]}")
        lib = os.path.join(src, LIB)
        modes = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import onemind_firstboot as fb; "
                                "sys.exit(fb.headscale_configtest(sys.argv[2]))", lib, hs], capture_output=True, text=True, timeout=300)
        disagree, seen = [], []
        with tempfile.TemporaryDirectory(prefix="m1-") as t:
            snippet = ("import json, os, sys; sys.path.insert(0, sys.argv[1]); import onemind_firstboot as fb; t = sys.argv[2]; out = {}\n"
                       "base = fb.headscale_config('192.0.2.10', 'lan')\n"
                       "for real, tmp in (('/var/lib/onemind-headscale', 'state'), ('/run/onemind-headscale', 'run'), (fb.HS_RECORDS_PATH, 'x.json')):\n"
                       "    base = base.replace(real, os.path.join(t, tmp))\n"
                       "open(os.path.join(t, 'x.json'), 'w').write(fb.mesh_extra_records(None))\n"
                       "for i, url in enumerate(sys.argv[3:]):\n"
                       "    open(os.path.join(t, f'c{i}.yaml'), 'w').write(base.replace('server_url: ' + fb.CONTROL_URL, 'server_url: ' + url))\n"
                       "    out[url] = fb.server_url_problem(url) is None\n"
                       "print(json.dumps(out))\n")
            os.makedirs(os.path.join(t, "state")); os.makedirs(os.path.join(t, "run"))
            r = subprocess.run([sys.executable, "-I", "-c", snippet, lib, t, *M1_URLS], capture_output=True, text=True, timeout=60)
            mirror = json.loads(r.stdout.strip().splitlines()[-1])
            for i, url in enumerate(M1_URLS):
                c = subprocess.run([hs, "configtest", "-c", os.path.join(t, f"c{i}.yaml")], capture_output=True, text=True, timeout=60)
                real = c.returncode == 0 and "server_url cannot" not in c.stdout + c.stderr
                seen.append(f"{url}: headscale {'ok' if real else 'refuses'}, mirror {'ok' if mirror[url] else 'refuses'}")
                if real != mirror[url]:
                    disagree.append(url)
        ok = modes.returncode == 0 and not disagree
        self.M.set("M-1", "PASS" if ok else "FAIL", f"configtest per mode: {modes.stdout.strip()} {modes.stderr.strip()[-300:]}; " + "; ".join(seen))

    def fetch_headscale(self, p):
        arch = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}[platform.machine()]
        if platform.system() != "Linux":
            raise SystemExit("M-1 needs a Linux host for the pinned linux binary, or --headscale-bin")
        dest = os.path.join(self.a.cache, f"headscale_{p['HEADSCALE_VERSION']}_linux_{arch}")
        os.makedirs(self.a.cache, exist_ok=True)
        if not os.path.exists(dest):
            urllib.request.urlretrieve(f"https://github.com/juanfont/headscale/releases/download/v{p['HEADSCALE_VERSION']}/"
                                       f"headscale_{p['HEADSCALE_VERSION']}_linux_{arch}", dest + ".part")
            os.replace(dest + ".part", dest)
        if hashlib.sha256(open(dest, "rb").read()).hexdigest() != p[f"HEADSCALE_SHA256_{arch}"]:
            os.unlink(dest)
            raise SystemExit("headscale sha256 does not match deploy/pins.env")
        os.chmod(dest, 0o755)
        return dest

    # -- M-5 monitoring: from right after boot to the end
    def monitor_start(self):
        names = " ".join(TS_INC_NAMES)
        script = f"""export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null && apt-get install -y -qq --no-install-recommends tcpdump nftables >/dev/null || exit 9
# The harness resolves the Tailscale Inc names for the counter table BEFORE the DNS log starts: its own lookups
# are not the product's, and logging them made every run fail M-5 with exactly TS_INC_NAMES (combined train #1647).
python3 - {names} <<'PYEOF' > /run/m5-addrs
import socket, sys
def addrs(n):
    try: return {{a[4][0] for a in socket.getaddrinfo(n, 443)}}
    except OSError: return set()
pkgs = addrs("pkgs.tailscale.com")
got = set().union(*(addrs(n) for n in sys.argv[1:])) - pkgs
print(" ".join(sorted(a for a in got if ":" not in a))); print(" ".join(sorted(a for a in got if ":" in a))); print(" ".join(sorted(pkgs)))
PYEOF
v4=$(sed -n 1p /run/m5-addrs | tr ' ' ','); v6=$(sed -n 2p /run/m5-addrs | tr ' ' ',')
setsid nohup tcpdump -i any -n -l -U 'port 53' > /var/log/m5-dns.log 2>/dev/null < /dev/null &
nft add table inet m5
for hook in output forward; do
  nft add chain inet m5 $hook "{{ type filter hook $hook priority -10; policy accept; }}"
  [ -z "$v4" ] || nft add rule inet m5 $hook ip daddr "{{ $v4 }}" counter
  [ -z "$v6" ] || nft add rule inet m5 $hook ip6 daddr "{{ $v6 }}" counter
done
echo "m5 started: v4=[$v4] v6=[$v6] left out (pkgs.tailscale.com)=[$(sed -n 3p /run/m5-addrs)]"
"""
        self.m5 = {}
        for vm in (self.hub, self.node):
            rc, out = vm.run(script, 300, others=tuple(v for v in (self.hub, self.node) if v is not vm))
            self.m5[vm.name] = out.strip()[-400:] if rc == 0 and "m5 started" in out else None

    def m5_check(self):
        bad = [n for n, v in self.m5.items() if v is None]
        if bad:
            return self.M.set("M-5", "BLOCKED", f"monitoring could not start on {bad}")
        ev, fail = [], False
        for vm in (self.hub, self.node):
            _, log = vm.run("cat /var/log/m5-dns.log", 60)
            _, nft = vm.run("nft list table inet m5", 60)
            q, cnt = ts_inc_queries(log), nft_counters(nft)
            fail |= bool(q) or any(cnt)
            ev.append(f"{vm.name}: {len(log.splitlines())} DNS lines, Tailscale Inc queries {q or 'none'}, counters {cnt} ({self.m5[vm.name]})")
        self.M.set("M-5", "FAIL" if fail else "PASS", "; ".join(ev))

    # -- setup gate
    def mesh_ips(self):
        self.hub_mesh = self.hubrun("tailscale ip -4", 30)[1].strip().splitlines()[-1]
        self.node_mesh = self.noderun("tailscale ip -4", 30)[1].strip().splitlines()[-1]

    def m2(self):
        ev, ok = [], True
        for vm, run in (("hub", self.hubrun), ("node", self.noderun)):
            rc, out = run("tailscale debug derp-map", 30)
            try:
                ids, hosts = derp_regions(out)
            except (ValueError, KeyError) as e:
                return self.M.set("M-2", "FAIL", f"{vm}: derp-map not readable ({e}): {out[:120]}")
            ok &= ids == {999} and not any(h.lower().endswith("tailscale.com") for h in hosts)
            ev.append(f"{vm}: regions {sorted(ids)}, hosts {hosts}")
        self.M.set("M-2", "PASS" if ok else "FAIL", "; ".join(ev))

    def m3(self):
        drop = (f"nft add table inet m3 && nft add chain inet m3 o '{{ type filter hook output priority -5; }}' && "
                f"nft add chain inet m3 i '{{ type filter hook input priority -5; }}' && "
                f"nft add rule inet m3 o ip daddr {t2.HUB_LAN} udp dport != 3478 drop && "
                f"nft add rule inet m3 i ip saddr {t2.HUB_LAN} udp sport != 3478 drop && systemctl restart tailscaled && "
                "for i in $(seq 1 60); do tailscale status --json 2>/dev/null | grep -q '\"BackendState\": *\"Running\"' && break; sleep 1; done; sleep 5; "
                f"tailscale ping -c 3 --timeout 5s {self.hub_mesh} 2>&1; echo ===; ping -c 5 -W 3 {self.hub_mesh} 2>&1")
        rc, out = self.noderun(drop, 180)
        self.noderun("nft delete table inet m3 2>/dev/null; true", 30)
        tsping, _, icmp = out.partition("===")
        paths = ping_paths(tsping)
        loss = re.search(r"(\d+)% packet loss", icmp)
        ok = len(paths) == 3 and all(p == "DERP(onemind-hub)" for p in paths) and loss and loss.group(1) == "0"
        self.M.set("M-3", "PASS" if ok else "FAIL", f"pong paths {paths} (want 3x DERP(onemind-hub)); ICMP loss {loss.group(1) if loss else '?'}%: {out.strip()[-200:]}")
        self.noderun("for i in $(seq 1 60); do tailscale status --json 2>/dev/null | grep -q '\"BackendState\": *\"Running\"' && break; sleep 1; done", 90)

    def m4(self):
        rc, out = self.hubrun(f"{HS} nodes list -o json", 30)
        try:
            given = next(hs_field(n, "givenName") for n in json.loads(out[out.index("["):]) if self.hub_mesh in (hs_field(n, "ipAddresses") or []))
        except (ValueError, StopIteration, KeyError) as e:
            return self.M.set("M-4", "FAIL", f"hub not found in headscale nodes list ({e})")
        q = "import socket, sys; sys.path.insert(0, '/opt/m'); import mesh_vm as m\n" \
            "for n in sys.argv[1:]:\n    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(5); s.sendto(m.dns_query(n), (m.QUAD100, 53))\n" \
            "    print(n, ','.join(m.dns_a_answers(s.recv(1500))))\n"
        self.helper()
        rc, out = self.noderun(f"python3 -I -c {t2.sh_q(q)} {given}.onemind.internal hub.onemind.internal 2>&1; echo ===; "
                               f"grep -cF {QUAD100} /etc/resolv.conf; getent hosts deb.debian.org >/dev/null && echo lan-dns-ok", 60)
        answers = dict(l.split(" ", 1) for l in out.split("===")[0].strip().splitlines() if " " in l)
        tail = out.split("===")[-1]
        ok = (answers.get(f"{given}.onemind.internal") == self.hub_mesh and answers.get("hub.onemind.internal") == self.hub_mesh
              and tail.strip().splitlines()[0] == "0" and "lan-dns-ok" in tail)
        self.M.set("M-4", "PASS" if ok else "FAIL", f"answers {answers} (want the hub's mesh IP); resolv.conf names quad-100: {tail.split()[0]}; normal DNS: {'ok' if 'lan-dns-ok' in tail else 'FAILED'}")

    def helper(self):
        """This file and two_vm.py on the node, so VM-side checks reuse the same parsers (/opt/m)."""
        self.node.put(os.path.abspath(__file__), "mkdir -p /opt/m && cat > /opt/m/mesh_vm.py && cp /opt/src/test/net/two_vm.py /opt/m/")

    def userspace(self, d, bin_dir="/usr", extra="", env=""):
        """Start a userspace tailscaled with its own state and socket, trusting the box CA only, and with the product's
        no-log flags (tailscaled.service): a log upload attempt would rightly fail M-5. The braces keep `&` on tailscaled
        alone: `mkdir && tailscaled ... &` backgrounds the whole list in a subshell that keeps the ssh output pipe open
        until tailscaled exits, so the command never returns (the 60 s abort before M-5 to M-7)."""
        return (f"mkdir -p {d} && {{ SSL_CERT_FILE={CA} TS_NO_LOGS_NO_SUPPORT=true {env}setsid nohup {bin_dir}/sbin/tailscaled --no-logs-no-support --tun=userspace-networking "
                f"--state={d}/state --statedir={d} --socket={d}/sock --port=0 {extra} > {d}/d.log 2>&1 < /dev/null & }}; sleep 3")

    def m7(self):
        if not self.probes.get("P-DEVICES"):
            return self.mblock(["M-7", "M-6"], f"P-DEVICES: GET /v1/mesh/devices answers {self.probes.get('devices_code')} (people's devices not in the tree)")
        d, ts = "/run/m7", "tailscale --socket=/run/m7/sock"
        self.noderun(self.userspace(d) + f"; SSL_CERT_FILE={CA} setsid nohup {ts} up --login-server {CONTROL} "
                     "--hostname m7-phone --accept-dns=false > /run/m7/up.log 2>&1 < /dev/null & sleep 8", 60)
        rc, st = self.noderun(f"{ts} status --json", 30)
        url = (json.loads(st[st.index("{"):]).get("AuthURL") or "") if "{" in st else ""
        auth_id = url.rstrip("/").rsplit("/", 1)[-1] if "/register/" in url else ""
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", auth_id):
            return self.M.set("M-7", "FAIL", f"no registration auth id from the interactive login: {url or st[-150:]}") or self.mblock(["M-6"], "M-7 did not pass")
        body = json.dumps({"method": "register", "auth_id": auth_id, "label": "m7-phone"})
        code, out = self.api("/v1/mesh/devices", f"-X POST -H 'Content-Type: application/json' -H 'Idempotency-Key: m7-{auth_id[:16]}' -d {t2.sh_q(body)}")
        try:
            filed = json.loads(out)
            aid = filed["id"]
        except (ValueError, KeyError):
            return self.M.set("M-7", "FAIL", f"POST /v1/mesh/devices answered {code}: {out[:200]}") or self.mblock(["M-6"], "M-7 did not pass")
        # One approval, bound to the plan the owner read (G-03, contract §12.4): POST /v1/actions/{id}/approve
        # without plan_sha256 is 409 plan_unchecked and leaves the action waiting, so no device ever joined.
        acode, aout = self.api(f"/v1/actions/{aid}/approve", approve_args(filed))
        if acode != 200:
            return self.M.set("M-7", "FAIL", f"the approval answered HTTP {acode}: {aout[:200]}") or self.mblock(["M-6"], "M-7 did not pass")
        ip = ""
        for _ in range(45):
            rc, st = self.noderun(f"{ts} ip -4 2>/dev/null", 30)
            ip = st.strip().splitlines()[-1] if st.strip() else ""
            if ip:
                break
            time.sleep(2)
        if not ip:
            return self.M.set("M-7", "FAIL", f"approved (HTTP {acode}) but the device got no mesh IP") or self.mblock(["M-6"], "M-7 did not pass")
        rc, nl = self.hubrun(f"{HS} nodes list -o json", 30)
        node = next((n for n in json.loads(nl[nl.index("["):]) if ip in (hs_field(n, "ipAddresses") or [])), {})
        user = (node.get("user") or {}).get("name", "")
        self.helper()
        q443 = ("import sys; sys.path.insert(0, '/opt/m'); import mesh_vm as m; "
                f"print('443', 'answered' if m.tls_answers_via(['tailscale', '--socket=/run/m7/sock', 'nc', '{self.hub_mesh}', '443']) else 'silent')")
        rc, out = self.noderun(f"python3 -I -c {t2.sh_q(q443)} 2>&1; echo; sleep 6 | timeout 8 {ts} nc {self.hub_mesh} 22 2>/dev/null | head -c 40; echo", 60)
        p443 = "443 answered" in out
        ssh = "SSH-" in out
        ok = user.startswith("person-") and p443 and not ssh
        self.device = {"ip": ip, "id": str(node.get("id", ""))}
        self.M.set("M-7", "PASS" if ok else "FAIL", f"auth id shown; approved (HTTP {acode}); mesh IP {ip}; Headscale user {user!r} (want person-<id>); "
                   f"tailscale nc hub:443 {'answered TLS' if p443 else 'got no answer'} (want an answer); hub:22 {'sent an SSH banner' if ssh else 'silent'} (want silent)")

    def m6(self):
        if not self.M.ok("M-7"):
            return self.mblock(["M-6"], "M-7 did not pass: no device to remove")
        ping = f"tailscale ping -c 1 --timeout 5s {self.device['ip']} 2>&1"
        before = "pong" in self.hubrun(ping, 30)[1]
        code, _ = self.api(f"/v1/mesh/devices/{self.device['id']}", "-X DELETE -H 'Idempotency-Key: m6-remove'")
        gone_at = None
        t0 = time.time()
        while time.time() - t0 < 60:
            if "pong" not in self.hubrun(ping, 30)[1]:
                gone_at = int(time.time() - t0)
                break
            time.sleep(3)
        rc, nl = self.hubrun(f"{HS} nodes list -o json", 30)
        listed = self.device["ip"] in nl
        ok = before and code == 204 and gone_at is not None and not listed
        self.M.set("M-6", "PASS" if ok else "FAIL", f"pong before removal: {before}; DELETE answered {code}; no pong after {gone_at} s (limit 60); still in nodes list: {listed}")
        self.noderun("pkill -f 'socket=/run/m7/sock' || true", 30)

    def mint_key(self, user):
        """A single-use pre-auth key (10 min, tag:onemind-leaf) minted over the hub's local Headscale socket."""
        rc, key = self.hubrun(f"{HS} users create {user} >/dev/null 2>&1; uid=$({HS} users list -o json | python3 -c "
                              f"'import json,sys; print(next(u[\"id\"] for u in json.load(sys.stdin) if u[\"name\"] == \"{user}\"))'); "
                              f"{HS} preauthkeys create --user $uid --tags tag:onemind-leaf --expiration 10m -o json | python3 -c 'import json,sys; print(json.load(sys.stdin)[\"key\"])'", 60)
        return key.strip().splitlines()[-1] if key.strip() else ""

    def delete_nodes(self, given):
        self.hubrun(f"for id in $({HS} nodes list -o json | python3 -c 'import json,sys; print(\" \".join(str(n[\"id\"]) for n in json.load(sys.stdin) if (n.get(\"givenName\") or n.get(\"given_name\")) == \"{given}\"))'); "
                    f"do {HS} nodes delete -i $id --force >/dev/null; done", 60)

    def m8(self):
        try:
            idx = json.load(urllib.request.urlopen("https://pkgs.tailscale.com/stable/?mode=json", timeout=30))
            ver, tgz = idx["TarballsVersion"], idx["Tarballs"]["amd64"]
        except Exception as e:
            return self.M.set("M-8", "BLOCKED", f"newest release not readable: {e}")
        base, d = f"https://pkgs.tailscale.com/stable/{tgz}", "/run/m8"
        rc, out = self.noderun(f"mkdir -p /opt/m8 && cd /opt/m8 && curl -fsSL -o t.tgz {base} && curl -fsSL -o t.sha {base}.sha256 && "
                               "echo \"$(cat t.sha)  t.tgz\" | sha256sum -c - && tar -xzf t.tgz --strip-components=1 && mkdir -p sbin && mv tailscaled sbin/", 300)
        if rc != 0:
            return self.M.set("M-8", "BLOCKED", f"tailscale {ver} download or checksum failed: {out.strip()[-150:]}")
        key = self.mint_key("m8-skew")
        ts = f"/opt/m8/tailscale --socket={d}/sock"
        rc, out = self.noderun(self.userspace(d, "/opt/m8") + f"; (umask 077; printf '%s' {t2.sh_q(key)} > {d}/key); "
                               f"SSL_CERT_FILE={CA} {ts} up --login-server {CONTROL} --auth-key file:{d}/key --hostname m8-newest --timeout 60s 2>&1; "
                               f"rm -f {d}/key; {ts} ip -4; {ts} ping -c 3 --timeout 5s {self.hub_mesh} 2>&1", 180)
        ip = next((l for l in out.splitlines() if re.fullmatch(r"100\.\d+\.\d+\.\d+", l.strip())), "")
        ok = bool(ip) and "pong" in out
        self.M.set("M-8", "PASS" if ok else "FAIL", f"tailscale {ver} (newest stable) -> mesh IP {ip or 'none'}; pong: {'pong' in out}: {out.strip()[-160:]}")
        self.noderun(f"pkill -f 'socket={d}/sock' || true", 30)
        self.delete_nodes("m8-newest")

    # -- M-9: Headscale down during reconnect and join (CRITERIA-MESH.md §5, issue #1648)
    def m9(self):
        if any(v is None for v in self.m5.values()):
            return self.M.set("M-9", "BLOCKED", f"M-5's monitoring could not start on {[n for n, v in self.m5.items() if v is None]}")
        path = os.path.join(self.src, NO_TS_INC)
        text = open(path).read() if os.path.exists(path) else ""
        v4, v6 = nft_set_elements(text, "ts_inc4"), nft_set_elements(text, "ts_inc6")
        if not v4 or not v6:
            return self.M.set("M-9", "BLOCKED", f"the built-in address list is not in the tree ({NO_TS_INC}: {len(v4)} IPv4, {len(v6)} IPv6)")
        # Counters at priority -10: before the product's reject (priority filter), so every attempt is counted.
        table = "nft add table inet m9\nfor hook in output forward; do\n" \
                "  nft add chain inet m9 $hook \"{ type filter hook $hook priority -10; policy accept; }\"\n" \
                f"  nft add rule inet m9 $hook ip daddr \"{{ {', '.join(v4)} }}\" counter\n" \
                f"  nft add rule inet m9 $hook ip6 daddr \"{{ {', '.join(v6)} }}\" counter\ndone\necho m9 started; wc -l < /var/log/m5-dns.log"
        marks = {}
        for vm in (self.hub, self.node):
            rc, out = vm.run(table, 60, others=tuple(v for v in (self.hub, self.node) if v is not vm))
            if rc != 0 or "m9 started" not in out:
                return self.M.set("M-9", "BLOCKED", f"{vm.name}: the built-in-address counter table could not be created: {out.strip()[-200:]}")
            marks[vm.name] = int(out.strip().splitlines()[-1])
        down = []
        # Reconnect window: both clients start a fresh control connection with no coordinator (and no relay: it is
        # embedded in Headscale).
        self.hubrun("systemctl stop onemind-headscale", 60)
        self.hubrun("systemctl restart tailscaled", 120)
        self.noderun("systemctl restart tailscaled", 120)
        time.sleep(90)
        down.append(self.hubrun("systemctl is-active onemind-headscale", 30)[1].strip().splitlines()[-1:])
        # Join window: a key minted while Headscale runs, then a new device tries to join with Headscale stopped.
        self.hubrun(f"systemctl start onemind-headscale; {HS_UP}", 120)
        key = self.mint_key("m9-join")
        self.hubrun("systemctl stop onemind-headscale", 60)
        d, ts = "/run/m9", "tailscale --socket=/run/m9/sock"
        rc, up = self.noderun(self.userspace(d, env="TS_FORCE_NOISE_443=true ") + f"; (umask 077; printf '%s' {t2.sh_q(key)} > {d}/key); "
                              f"SSL_CERT_FILE={CA} {ts} up --login-server {CONTROL} --auth-key file:{d}/key --hostname m9-join --timeout 60s 2>&1; "
                              f"echo up-rc=$?; rm -f {d}/key; sleep 30; echo ip=$({ts} ip -4 2>/dev/null)", 180)
        down.append(self.hubrun("systemctl is-active onemind-headscale", 30)[1].strip().splitlines()[-1:])
        joined = bool(re.search(r"^ip=\S", up, re.M)) or "up-rc=0" in up
        # The windows end: read every counter and the DNS lines written since the first window began.
        ev, leak, unread = [], False, []
        for vm in (self.hub, self.node):
            _, t5 = vm.run("nft list table inet m5", 60)
            _, t9 = vm.run("nft list table inet m9", 60)
            _, log = vm.run("cat /var/log/m5-dns.log", 60)
            c5, c9, q = nft_counters(t5), nft_counters(t9), ts_inc_queries(dns_lines_after(log, marks[vm.name]))
            leak |= any(c5) or any(c9) or bool(q)
            unread += [f"{vm.name}: {t}" for t, c in (("M-5 table", c5), ("built-in-address table", c9)) if not c]
            ev.append(f"{vm.name}: M-5 counters {c5}, built-in-address counters {c9}, Tailscale Inc queries in the windows {q or 'none'}")
        # Headscale back: the existing device must reach the hub again.
        self.hubrun(f"systemctl start onemind-headscale; {HS_UP}", 120)
        self.noderun(f"pkill -f 'socket={d}/sock' || true", 30)
        back_at, t0 = None, time.time()
        while time.time() - t0 < 120:
            if "pong" in self.noderun(f"tailscale ping -c 1 --timeout 5s {self.hub_mesh} 2>&1", 30)[1]:
                back_at = int(time.time() - t0)
                break
            time.sleep(3)
        self.delete_nodes("m9-join")
        states = [x[0] if x else "?" for x in down]
        windows = f"Headscale during the windows: {states} (want inactive); join completed with Headscale down: {joined}; up: {up.strip()[-160:]!r}"
        evidence = f"{windows}; " + "; ".join(ev) + f"; pong from the hub {back_at} s after Headscale came back (limit 120)"
        if leak:   # a packet or query to Tailscale Inc fails M-9 whatever else happened in the windows
            return self.M.set("M-9", "FAIL", evidence)
        if any(st == "active" for st in states) or joined:
            return self.M.set("M-9", "BLOCKED", f"a window had a coordinator, so it did not test what it should: {evidence}")
        if unread:
            return self.M.set("M-9", "BLOCKED", f"counters not readable ({unread}): {evidence}")
        self.M.set("M-9", "PASS" if back_at is not None else "FAIL", evidence)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default=os.path.join(HERE, "results", "mesh.json"))
    ap.add_argument("--hub-mem", type=int, default=4096)
    ap.add_argument("--node-mem", type=int, default=2048)
    ap.add_argument("--hub-cpus", type=int, default=4)
    ap.add_argument("--node-cpus", type=int, default=2)
    ap.add_argument("--tcg", action="store_true", help="force software emulation")
    ap.add_argument("--strict", action="store_true", default=os.environ.get("ONEMIND_NET_STRICT") == "1")
    ap.add_argument("--cache", default=os.environ.get("ONEMIND_NET_CACHE", os.path.expanduser("~/.cache/onemind-net")))
    ap.add_argument("--only", choices=["M-1"], help="run M-1 alone (no VMs)")
    ap.add_argument("--with-newest-client", action="store_true", help="also run M-8 (weekly job)")
    ap.add_argument("--headscale-bin", help="M-1: use this headscale binary (must print the pinned version)")
    a = ap.parse_args()
    work = tempfile.mkdtemp(prefix="netmesh.")
    os.makedirs(os.path.dirname(os.path.abspath(a.results)), exist_ok=True)
    s, failure, t0 = MeshSuite(a, work), None, time.time()
    wanted = [c for c, _ in CRITERIA if (c == "M-1" if a.only else (c != "M-8" or a.with_newest_client))]
    try:
        ref = os.environ.get("ONEMIND_NET_SRC_REF")
        src = t2.ROOT
        if ref:
            src = os.path.join(work, "m1src")
            os.makedirs(src)
            arc = subprocess.run(["git", "-C", t2.ROOT, "archive", ref, "deploy/pins.env", LIB], capture_output=True, check=True).stdout
            subprocess.run(["tar", "-x", "-C", src], input=arc, check=True)
        s.m1(src)
        if not a.only:
            for tool in ("qemu-system-x86_64", "qemu-img", "cloud-localds", "ssh", "ssh-keygen", "git", "tar"):
                if not shutil.which(tool):
                    sys.exit(f"missing tool: {tool}")
            tgz, s.src = t2.build_tree(work, ref)
            s.boot()
            s.n20()
            s.monitor_start()
            s.ship(tgz)
            s.n21()
            s.n22()
            setup = [i for i in ("N2-0", "N2-1", "N2-2") if not s.R.ok(i)]
            if setup:
                s.mblock(["M-2", "M-3", "M-4", "M-6", "M-7", "M-8", "M-9"], f"setup did not complete: {', '.join(setup)} {[s.R.r.get(i, {}).get('evidence', '')[:120] for i in setup]}")
            else:
                s.mesh_ips()
                code, _ = s.api("/v1/mesh/devices")
                s.probes.update({"P-DEVICES": code == 200, "devices_code": code})
                for step in (s.m2, s.m3, s.m4, s.m7, s.m6, *((s.m8,) if a.with_newest_client else ()), s.m9):
                    step()
            s.m5_check()
    except t2.Abort as e:
        failure = str(e)
        t2.log(f"ABORT: {failure}")
    except subprocess.CalledProcessError as e:
        failure = f"harness error: {e}"
        t2.log(failure)
    finally:
        for cid in wanted:
            if not s.M.done(cid):
                s.M.set(cid, "BLOCKED", f"not reached: {failure}" if failure else "not run")
        judged = [s.M.r[c] for c in wanted if c not in INFORMATIONAL]
        fails = [r for r in judged if r["result"] == "FAIL"]
        blocked = any(r["result"] == "BLOCKED" for r in judged)
        if (fails or failure or blocked) and s.hub:
            s.dump(os.path.splitext(a.results)[0] + "-logs")
        verdict = "FAIL" if fails else ("BLOCKED" if blocked else "PASS")
        res = {"suite": "net-mesh", "verdict": verdict, "abort": failure, "source_ref": os.environ.get("ONEMIND_NET_SRC_REF") or "checkout",
               "probes": s.probes, "info": getattr(s, "info", {}), "seconds": int(time.time() - t0),
               "setup": [s.R.r[c] for c in ("N2-0", "N2-1", "N2-2") if c in s.R.r],
               "criteria": [dict(s.M.r[c], title=t, informational=c in INFORMATIONAL) for c, t in CRITERIA if c in wanted]}
        json.dump(res, open(a.results, "w"), indent=2)
        print(json.dumps({c["id"]: c["result"] for c in res["criteria"]}), "verdict", verdict)
        if os.environ.get("ONEMIND_NET_KEEP") != "1":
            for v in (s.hub, s.node):
                if v:
                    v.stop()
            shutil.rmtree(work, ignore_errors=True)
    sys.exit(1 if verdict == "FAIL" or (failure and not fails) else (3 if verdict == "BLOCKED" and a.strict else 0))


if __name__ == "__main__":
    main()
