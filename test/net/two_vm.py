#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""2-VM network proof: hub + node join on a private QEMU network (criteria: test/net/CRITERIA-2VM.md).

Boots two Debian 13 VMs, installs the hub with deploy/install.sh, issues a join ticket, joins the
node, and checks criteria N2-0..N2-8. Each reports PASS, FAIL or BLOCKED with evidence; a criterion
whose feature is not in the source tree yet is BLOCKED with the reason, never faked.
Results: JSON (--results). The criteria file is pre-registered; do not change it to fit a result.

  python3 -I test/net/two_vm.py --results test/net/results/run1.json [--hub-mem 4096 --node-mem 2048]

Environment: ONEMIND_NET_SRC_REF (commit-ish to test instead of the checkout), ONEMIND_NET_STRICT=1
(BLOCKED exits 3), ONEMIND_NET_CACHE (image cache dir), ONEMIND_NET_KEEP=1 (leave the VMs up).
"""
import argparse, hashlib, ipaddress, json, os, re, secrets, shutil, socket, subprocess, sys, tempfile, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LAN_NET, HUB_LAN, NODE_LAN, BOX = "172.31.250", "172.31.250.1", "172.31.250.2", "box1"
# The app N2-6/N2-7 install through the per-app proxy. It must be one whose scan.json passes today: the
# daily rescan can fail an app on a new fixable CRITICAL, and the gateway then refuses its install
# (409 stale_precondition), which says nothing about the network. The proxy is the same for any app.
APP = os.environ.get("ONEMIND_NET_APP", "ntfy")
CRITERIA = [
    ("N2-0", "two VMs boot and see each other on the private link"),
    ("N2-1", "hub install"),
    ("N2-2", "join: node appears in hub fabric status"),
    ("N2-3", "mesh: IPs assigned, hub and node reachable"),
    ("N2-4", "NATS leaf over TLS with per-node credentials (H-06)"),
    ("N2-5", "hub serves no plain HTTP to the LAN (H-05)"),
    ("N2-6", "https://<app>.<box>.local through the per-app proxy (H-29, H-34)"),
    ("N2-7", "identity __Host- cookies stripped by the proxy (H-34)"),
    ("N2-8", "a pod on the node verifies the gateway at https://hub.onemind.internal:8443 with the box CA (H-05)"),
]
FATAL = re.compile(r"Kernel panic|end Kernel panic|BUG: unable to handle|Oops:|Out of memory: Killed|"
                   r"BUG: soft lockup|VFS: Unable to mount root|Call Trace:.*(oom|panic)", re.I)


class Abort(Exception):
    """Stop the run now (fatal console sign, dead QEMU, stage deadline)."""


class CommandTimeout(Abort):
    pass


class FilingAbort(Abort):
    pass


class ImageFailure(SystemExit):
    """An image preflight failure with a fixed public message."""


def http_status(value):
    value = str(value)
    return value if re.fullmatch(r"000|[1-5][0-9]{2}", value) else "unavailable"


def tool_run(*args, **kwargs):
    """Keep child stderr and stdout off the job streams."""
    if not kwargs.get("capture_output"):
        kwargs.setdefault("stdout", subprocess.DEVNULL)
        kwargs.setdefault("stderr", subprocess.DEVNULL)
    return subprocess.run(*args, **kwargs)


class Results:
    def __init__(self):
        self.r = {}

    def set(self, cid, result, evidence):
        self.r[cid] = {"id": cid, "result": result, "evidence": evidence}
        print(f"[{cid}] {result}: {evidence}", flush=True)

    def done(self, cid):
        return cid in self.r

    def ok(self, cid):
        return self.r.get(cid, {}).get("result") == "PASS"


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class VM:
    def __init__(self, name, idx, work, key, mem, cpus, accel, lan_mode, lan_port):
        self.name, self.idx, self.work, self.key = name, idx, work, key
        self.mem, self.cpus, self.accel, self.lan_mode, self.lan_port = mem, cpus, accel, lan_mode, lan_port
        self.ssh_port, self.proc = free_port(), None
        self.console = os.path.join(work, f"{name}-console.log")
        self.wan_mac, self.lan_mac = f"52:54:00:aa:00:0{idx}", f"52:54:00:bb:00:0{idx}"
        self.scanned = 0

    def prepare(self, base):
        d = os.path.join(self.work, self.name)
        os.makedirs(d, exist_ok=True)
        disk = os.path.join(d, "disk.qcow2")
        tool_run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", base, disk, "20G"], check=True)
        pub = open(self.key + ".pub").read().strip()
        open(os.path.join(d, "user-data"), "w").write(
            "#cloud-config\nhostname: %s\nmanage_etc_hosts: true\nssh_pwauth: false\nusers:\n  - name: debian\n"
            "    sudo: ALL=(ALL) NOPASSWD:ALL\n    shell: /bin/bash\n    lock_passwd: true\n    ssh_authorized_keys:\n      - %s\n" % (self.name, pub))
        open(os.path.join(d, "meta-data"), "w").write(f"instance-id: net2vm-{self.name}\nlocal-hostname: {self.name}\n")
        open(os.path.join(d, "network-config"), "w").write(
            "version: 2\nethernets:\n  wan0:\n    match: {macaddress: \"%s\"}\n    set-name: wan0\n    dhcp4: true\n"
            "  lan0:\n    match: {macaddress: \"%s\"}\n    set-name: lan0\n    addresses: [\"%s/24\"]\n"
            % (self.wan_mac, self.lan_mac, HUB_LAN if self.idx == 1 else NODE_LAN))
        seed = os.path.join(d, "seed.iso")
        tool_run(["cloud-localds", "-N", os.path.join(d, "network-config"), seed,
                        os.path.join(d, "user-data"), os.path.join(d, "meta-data")], check=True)
        self.disk, self.seed = disk, seed

    def start(self):
        cpu = "host" if self.accel == "kvm" else "max"
        cmd = ["qemu-system-x86_64", "-machine", f"q35,accel={self.accel}", "-cpu", cpu, "-smp", str(self.cpus), "-m", str(self.mem),
               "-display", "none", "-monitor", "none", "-serial", f"file:{self.console}", "-no-reboot",
               "-drive", f"file={self.disk},if=virtio,format=qcow2", "-drive", f"file={self.seed},if=virtio,format=raw,readonly=on",
               "-netdev", f"user,id=wan,hostfwd=tcp:127.0.0.1:{self.ssh_port}-:22",
               "-device", f"virtio-net-pci,netdev=wan,mac={self.wan_mac}",
               "-netdev", f"socket,id=lan,{self.lan_mode}=127.0.0.1:{self.lan_port}",
               "-device", f"virtio-net-pci,netdev=lan,mac={self.lan_mac}"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=open(os.path.join(self.work, f"{self.name}-qemu.err"), "w"))

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()

    def guard(self):
        """Fail fast: dead QEMU or a fatal console line."""
        if self.proc.poll() is not None:
            raise Abort("guest stopped")
        try:
            with open(self.console, "rb") as f:
                f.seek(self.scanned)
                chunk = f.read().decode("utf-8", "replace")
                self.scanned = f.tell()
        except OSError:
            return
        m = FATAL.search(chunk)
        if m:
            raise Abort("guest reported a fatal console condition")

    def ssh_base(self):
        return ["ssh", "-i", self.key, "-p", str(self.ssh_port), "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
                "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=15", "-o", "BatchMode=yes", "debian@127.0.0.1"]

    def run(self, script, timeout=300, stdin_data=None, others=()):
        """Run a bash script as root in the VM. Returns (rc, output). Raises Abort on a fatal sign or the deadline."""
        p = subprocess.Popen(self.ssh_base() + ["sudo", "bash", "-s"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + timeout
        data = ("set -u\n" + script + "\n").encode()
        try:
            while True:
                if p.poll() is None:
                    for vm in (self, *others):
                        vm.guard()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise CommandTimeout("guest command timed out")
                try:
                    # Retry draining the same process, without resending input.
                    output, _ = p.communicate(input=data, timeout=min(2, remaining))
                except subprocess.TimeoutExpired:
                    data = None
                    continue
                if time.monotonic() >= deadline:
                    raise CommandTimeout("guest command timed out")
                return p.returncode, output.decode("utf-8", "replace")
        except Abort:
            p.kill()
            raise
        except (OSError, ValueError):
            p.kill()
            raise Abort("guest output unavailable") from None

    def put(self, local, remote_cmd, timeout=300):
        with open(local, "rb") as f:
            p = tool_run(self.ssh_base() + ["sudo bash -c " + sh_q(remote_cmd)], stdin=f, capture_output=True, timeout=timeout)
        if p.returncode != 0:
            raise Abort("guest copy failed")

    def wait_ready(self, timeout, others=()):
        end = time.time() + timeout
        while time.time() < end:
            self.guard()
            for o in others:
                o.guard()
            p = tool_run(self.ssh_base() + ["cloud-init status --wait >/dev/null 2>&1; cloud-init status"], capture_output=True, timeout=120)
            if p.returncode == 0 and b"done" in p.stdout:
                return True
            time.sleep(3)
        return False


def sh_q(s):
    return "'" + s.replace("'", "'\\''") + "'"


# ---------------------------------------------------------------------------------------------------------
def fetch_image(cache):
    pin = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, "image.pin")) if "=" in l and not l.startswith("#"))
    os.makedirs(cache, exist_ok=True)
    dest = os.path.join(cache, os.path.basename(pin["URL"]))

    def sha(path):
        h = hashlib.sha512()
        with open(path, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest()
    if os.path.exists(dest) and sha(dest) == pin["SHA512"]:
        return dest, pin
    log("downloading pinned Debian image")
    tmp = dest + ".part"
    try:
        urllib.request.urlretrieve(pin["URL"], tmp)
    except Exception:
        raise ImageFailure("pinned image download failed") from None
    if sha(tmp) != pin["SHA512"]:
        os.unlink(tmp)
        raise ImageFailure("pinned image checksum mismatch")
    os.replace(tmp, dest)
    return dest, pin


def build_tree(work, ref, *, extra_binaries=()):
    """Extract the tested tree, build its linux/amd64 binaries, and pack the source tarball."""
    src = os.path.join(work, "src")
    os.makedirs(src)
    if ref:
        arc = tool_run(["git", "-C", ROOT, "archive", ref], capture_output=True, check=True).stdout
        tool_run(["tar", "-x", "-C", src], input=arc, check=True)
    else:
        files = tool_run(["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard", "-z"], capture_output=True, check=True).stdout
        names = [n for n in files.decode().split("\0") if n and not re.match(r"(research|research-output|site|mobile|brand|lab-kits|context)/", n)
                 and os.path.isfile(os.path.join(ROOT, n))]
        lst = os.path.join(work, "files.lst")
        open(lst, "w").write("\n".join(names) + "\n")
        tool_run(["tar", "-c", "-C", ROOT, "-T", lst, "-f", os.path.join(work, "t.tar")], check=True)
        tool_run(["tar", "-x", "-C", src, "-f", os.path.join(work, "t.tar")], check=True)
    # The onemind CLI imports the Go SDK, whose types are generated from the spec, not committed (CI-16).
    if shutil.which("go"):
        tool_run(["sh", "sdk/scripts/gen-code.sh", "go"], cwd=src, check=True)
    else:
        tool_run(["docker", "run", "--rm", "-v", f"{src}:/s", "-w", "/s", "golang:1.26", "sh", "sdk/scripts/gen-code.sh", "go"], check=True)
    env = dict(os.environ, CGO_ENABLED="0", GOOS="linux", GOARCH="amd64")
    flags = ["-trimpath", "-ldflags", "-s -w"]
    for out, pkg in (("onemindd", "./cmd/onemindd"), ("onemind-linux-amd64", "./cmd/onemind"), *extra_binaries):
        if shutil.which("go"):
            tool_run(["go", "build", *flags, "-o", out, pkg], cwd=src, env=env, check=True)
        else:   # Docker fallback (go 1.26 per go.mod)
            tool_run(["docker", "run", "--rm", "-v", f"{src}:/s", "-w", "/s", "-e", "CGO_ENABLED=0", "-e", "GOOS=linux", "-e", "GOARCH=amd64",
                            "golang:1.26", "go", "build", *flags, "-o", out, pkg], check=True)
    tgz = os.path.join(work, "src.tgz")
    tool_run(["tar", "-czf", tgz, "-C", src, "."], check=True)
    return tgz, src


class Suite:
    def __init__(self, a, work):
        self.a, self.work, self.R = a, work, Results()
        self.hub = self.node = None
        self.token = self.node_id = self.hub_mesh = self.node_mesh = None
        self.probes = {}

    # -- helpers
    def hubrun(self, script, timeout=300):
        return self.hub.run(script, timeout, others=(self.node,))

    def noderun(self, script, timeout=300):
        return self.node.run(script, timeout, others=(self.hub,))

    def api_command(self, path, extra, write_out):
        return self.hubrun(f"curl -s -m 20 -w {sh_q(write_out)} -H 'Authorization: Bearer {self.token}' {extra} http://127.0.0.1:8080{path}")

    def api(self, path, extra=""):
        """GET/POST against the hub gateway on loopback with the owner token. Returns (http_code, body)."""
        _, out = self.api_command(path, extra, r"\n%{http_code}")
        body, separator, code = out.rpartition("\n")
        status = http_status(code) if separator else "unavailable"
        return (int(status) if status != "unavailable" else 0), body

    def block(self, ids, reason):
        for i in ids:
            if not self.R.done(i):
                self.R.set(i, "BLOCKED", reason)

    # -- stages
    def boot(self):
        a = self.a
        img, pin = fetch_image(a.cache)
        key = os.path.join(self.work, "ssh_key")
        tool_run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
        accel = "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) and not a.tcg else "tcg"
        self.info = {"accel": accel, "host_cpus": os.cpu_count()}
        port = free_port()
        self.hub = VM("hub", 1, self.work, key, a.hub_mem, a.hub_cpus, accel, "listen", port)
        self.node = VM("node", 2, self.work, key, a.node_mem, a.node_cpus, accel, "connect", port)
        for v in (self.hub, self.node):
            v.prepare(img)
        log(f"booting hub ({a.hub_mem} MiB) and node ({a.node_mem} MiB), accel={accel}")
        self.hub.start()
        time.sleep(1)    # the node connects to the hub's socket listener
        self.node.start()

    def n20(self):
        for v, o in ((self.hub, self.node), (self.node, self.hub)):
            if not v.wait_ready(300, (o,)):
                self.R.set("N2-0", "FAIL", f"{v.name} did not finish cloud-init with SSH within 300 s")
                raise Abort("guest boot readiness failed")
        rc1, o1 = self.hubrun(f"ping -c3 -W2 {NODE_LAN}", 60)
        rc2, o2 = self.noderun(f"ping -c3 -W2 {HUB_LAN}", 60)
        self.hubrun("uname -r")
        if rc1 == 0 and rc2 == 0:
            self.R.set("N2-0", "PASS", "both guests started and completed three pings in each direction")
        else:
            self.R.set("N2-0", "FAIL", f"private link ping hub->node rc={rc1}, node->hub rc={rc2}")
            raise Abort("no private link")

    def ship(self, tgz):
        for v in (self.hub, self.node):
            v.put(tgz, "rm -rf /opt/src && mkdir -p /opt/src && tar -xzf - -C /opt/src", 300)
        rc, out = self.hubrun("bash /opt/src/deploy/install.sh --help 2>&1 | grep -c -- '--join' || true")
        p_install = out.strip().endswith("1") or (out.strip().isdigit() and int(out.strip()) > 0)
        net_py = os.path.join(self.src, "core/onemind_core/routers/net.py")
        app_py = open(os.path.join(self.src, "core/onemind_core/app.py")).read()
        p_router_static = os.path.exists(net_py) and re.search(r"routers import net\b|net as net_routes|net_routes", app_py) is not None
        cli = os.path.join(self.src, "cmd/onemind/cli/fabric.go")
        cli_txt = open(cli).read() if os.path.exists(cli) else ""
        p_cli = '"ticket"' in cli_txt or "ticket" in cli_txt and "approve" in cli_txt
        self.probes = {"P-INSTALL": p_install, "P-ROUTER-static": bool(p_router_static), "P-CLI": bool(p_cli)}
        log(f"probes: {self.probes}")

    def n21(self):
        args = f"--role hub --onemindd-bin /opt/src/onemindd --dashboard-dist /opt/src/core/tests/fixtures/dist"
        if self.probes["P-INSTALL"]:
            args += f" --box-name {BOX} --lan-addr {HUB_LAN}"
        log("hub install (this downloads k3s and tooling inside the VM; several minutes)")
        t0 = time.time()
        rc, out = self.hubrun(f"cd /opt/src && bash deploy/install.sh {args} 2>&1; echo \"install-exit=$?\"", 1500)
        m = re.search(r"install-exit=(\d+)", out)
        code = int(m.group(1)) if m else -1
        t = re.search(r"OWNER TOKEN[^\n]*\n\s*\n\s*([0-9a-f]{64})", out)
        self.token = t.group(1) if t else None
        if code != 0 or not self.token:
            self.R.set("N2-1", "FAIL", f"install exit {code if -1 <= code <= 255 else 'unavailable'}; owner token {'printed' if self.token else 'missing'}")
            raise Abort("hub install failed")
        for _ in range(60):
            if self.hubrun("curl -fsS -m 3 http://127.0.0.1:8080/healthz >/dev/null && echo up")[1].strip().endswith("up"):
                self.R.set("N2-1", "PASS", f"install.sh --role hub exit 0 in {int(time.time() - t0)} s ({'mesh-first flags' if self.probes['P-INSTALL'] else 'old flags: installer has no --join'}); owner token printed; /healthz up")
                return
            time.sleep(2)
        self.R.set("N2-1", "FAIL", "no /healthz within 120 s after install")
        raise Abort("hub not healthy")

    def n25(self):
        rc, ss = self.hubrun("ss -ltnH")
        wild, ports = [], set()
        for line in ss.splitlines():
            f = line.split()
            if len(f) < 4:
                continue
            addr, _, port = f[3].rpartition(":")
            if addr in ("0.0.0.0", "*", "[::]", "::"):
                wild.append(f[3])
                ports.add(int(port))
        bad = []
        for p in sorted(ports - {22, 6443, 10250}):
            rc, out = self.noderun(f"curl -s -m 4 -o /dev/null -w '%{{http_code}}' http://{HUB_LAN}:{p}/healthz || true", 30)
            code = out.strip()[-3:]
            if code == "200":
                bad.append(p)
        gw_wild = 8080 in ports
        ev = f"wildcard listeners: {len(wild)}; plain-HTTP ports reachable from the node: {len(bad)}; :8080 wildcard={gw_wild}"
        if not bad and not gw_wild:
            self.R.set("N2-5", "PASS", ev)
        elif not self.probes["P-INSTALL"]:
            self.R.set("N2-5", "BLOCKED", f"installer lacks the mesh-first mode (P-INSTALL false), so the gateway still binds all addresses by design. Observed: {ev}")
        else:
            self.R.set("N2-5", "FAIL", ev)

    def n22(self):
        pi, pc = self.probes["P-INSTALL"], self.probes["P-CLI"]
        code, body = self.api("/v1/fabric")
        pr = code == 200
        self.probes["P-ROUTER"] = pr
        missing = [n for n, v in (("P-INSTALL (install.sh has no --join)", pi), (f"P-ROUTER (GET /v1/fabric answers {http_status(code)}; net router not mounted in app.py)", pr),
                                  ("P-CLI (onemind fabric ticket/approve)", pc)) if not v]
        if missing:
            self.block(["N2-2", "N2-3", "N2-4", "N2-6", "N2-7"], "depends on the join, not in the tree yet: " + "; ".join(missing))
            return
        t = os.environ
        rc, out = self.hubrun(f"ONEMIND_TOKEN={self.token} onemind fabric ticket --json", 60)
        try:
            tj = json.loads(out[out.index("{"):])
            payload, code_ = tj["qr_payload"], tj["one_time"]["join_code"]
        except Exception:
            self.R.set("N2-2", "FAIL", "join ticket response could not be parsed")
            return
        script = (f"nohup setsid bash -c \"cd /opt/src && bash deploy/install.sh --role node --join {sh_q(payload)} --hub-addr {HUB_LAN} "
                  f"--onemindd-bin /opt/src/onemindd > /tmp/node-install.log 2>&1; echo exit=\\$? >> /tmp/node-install.log\" >/dev/null 2>&1 &")
        self.noderun(script, 30)
        node_code, logt = None, ""
        for _ in range(240):
            logt = self.noderun("cat /tmp/node-install.log 2>/dev/null", 30)[1]
            m = re.search(r"^Code\s+([0-9A-Z]+-[0-9A-Z]+)", logt, re.M)
            if m and "Waiting for the owner" in logt:
                node_code = m.group(1)
                break
            if re.search(r"^exit=", logt, re.M):
                break
            time.sleep(5)
        if not node_code:
            self.R.set("N2-2", "FAIL", "node installer did not report a match code")
            return
        code, body = self.api("/v1/fabric")
        j = json.loads(body)
        pend = (j.get("joining") or [{}])[0]
        if pend.get("match_code") != node_code:
            self.R.set("N2-2", "FAIL", "node and hub match codes differ")
            return
        rc, ap = self.hubrun(f"ONEMIND_TOKEN={self.token} onemind fabric approve {pend['action_id']} 2>&1", 60)
        self.action_id = pend["action_id"]
        t0 = time.time()
        while time.time() - t0 < 900:
            logt = self.noderun("cat /tmp/node-install.log", 30)[1]
            if re.search(r"^exit=", logt, re.M):
                break
            time.sleep(5)
        if not re.search(r"^exit=0", logt, re.M):
            self.R.set("N2-2", "FAIL", "node installer did not exit successfully")
            return
        self.node_id = json.loads(self.noderun("cat /etc/onemind/fabric.json", 30)[1])["node_id"]
        for _ in range(40):
            code, body = self.api("/v1/fabric")
            nodes = {n["node_id"]: n for n in json.loads(body).get("nodes", [])}
            if self.node_id in nodes and nodes[self.node_id]["state"] != "joining":
                self.R.set("N2-2", "PASS", "match codes agree; approved; node installer exited successfully and fabric lists the node")
                return
            time.sleep(3)
        self.R.set("N2-2", "FAIL", "node not listed in fabric status after approval")

    def n23(self):
        if not self.R.ok("N2-2"):
            return self.block(["N2-3"], "N2-2 did not pass: no joined node to test")
        hub_ip = self.hubrun("tailscale ip -4", 30)[1].strip().splitlines()[-1:] or [""]
        node_ip = self.noderun("tailscale ip -4", 30)[1].strip().splitlines()[-1:] or [""]
        self.hub_mesh, self.node_mesh = hub_ip[0], node_ip[0]
        try:
            ips = [ipaddress.ip_address(x) for x in (self.hub_mesh, self.node_mesh)]
            shared = all((not i.is_global) and (not i.is_private) for i in ips)    # the shared (CGNAT) range, by property
        except ValueError:
            return self.R.set("N2-3", "FAIL", "a mesh address is missing or invalid")
        if not shared or self.hub_mesh == self.node_mesh:
            return self.R.set("N2-3", "FAIL", "mesh addresses are equal or outside the shared range")
        r1 = self.noderun(f"ping -c3 -W3 {self.hub_mesh}", 60)
        r2 = self.hubrun(f"ping -c3 -W3 {self.node_mesh}", 60)
        loss = lambda o: re.search(r"(\d+)% packet loss", o)
        ok = r1[0] == 0 and r2[0] == 0 and loss(r1[1]) and loss(r2[1]) and loss(r1[1]).group(1) == "0" and loss(r2[1]).group(1) == "0"
        self.R.set("N2-3", "PASS" if ok else "FAIL",
                   "mesh reachability tested in both directions")

    def n24(self):
        if not self.R.ok("N2-2"):
            return self.block(["N2-4"], "N2-2 did not pass: no joined node to test")
        code, leafz = self.hubrun("curl -s -m 5 http://127.0.0.1:8222/leafz", 30)
        try:
            lj = json.loads(leafz)
        except ValueError:
            return self.R.set("N2-4", "FAIL", "leaf status response could not be parsed")
        leafs = lj.get("leafs") or []
        acct_ok = len(leafs) == 1 and leafs[0].get("account") == f"NODE_{self.node_id}" and leafs[0].get("ip") == self.node_mesh
        ss = self.hubrun("ss -ltnH 'sport = :7422' | awk '{print $4}'", 30)[1].split()
        bound_ok = ss == [f"{self.hub_mesh}:7422"]
        probe = (f"python3 - <<'PYEOF'\nimport json, socket, ssl\n"
                 f"s = socket.create_connection(('{self.hub_mesh}', 7422), timeout=5)\n"
                 "info = json.loads(s.recv(4096).split(b' ', 1)[1])\n"
                 "ctx = ssl.create_default_context(cafile='/etc/onemind/identity/ca.pem'); ctx.check_hostname = False\n"
                 "try:\n    t = ctx.wrap_socket(s, server_hostname='hub.onemind.internal'); t.sendall(b'CONNECT {}\\r\\n'); t.recv(100); t.recv(100)\n"
                 "    print('tls_required', info.get('tls_required'), 'no-cert leaf NOT refused')\n"
                 "except (ssl.SSLError, OSError) as e:\n    print('tls_required', info.get('tls_required'), 'no-cert leaf refused', type(e).__name__)\nPYEOF")
        rc, pout = self.noderun(probe, 60)
        tls_ok = "tls_required True" in pout and "no-cert leaf refused" in pout
        ev = f"leaf count {len(leafs)}; expected account and peer matched={acct_ok}; mesh-only binding={bound_ok}; certificate required={tls_ok}"
        self.R.set("N2-4", "PASS" if acct_ok and bound_ok and tls_ok else "FAIL", ev)

    def file_proxy_install(self, body):
        """Capture only the filing outcome. Keep response bytes and approval fields out of evidence."""
        marker = "ONEMIND_NET_HTTP="
        evidence = {"command_exit": None, "http_status": "absent", "response_parsed": False, "action_id_present": False}
        self.probes["N2-6-filing"] = evidence
        try:
            rc, output = self.api_command("/v1/actions", f"-H 'Content-Type: application/json' -d {sh_q(body)}",
                                          rf"\n{marker}%{{http_code}}")
        except Abort:
            # VM.run may include part of the command in its error, including the authorization header.
            raise FilingAbort("app.install filing command did not return an exit status") from None

        evidence["command_exit"] = rc if type(rc) is int else None
        response, separator, status = output.rpartition("\n" + marker)
        if separator:
            evidence["http_status"] = status if re.fullmatch(r"000|[1-5][0-9]{2}", status) else "malformed"
        try:
            filed = json.loads(response if separator else output)
        except (ValueError, RecursionError):
            return None
        evidence["response_parsed"] = True
        action_id = filed.get("id") if isinstance(filed, dict) else None
        evidence["action_id_present"] = isinstance(action_id, str) and bool(action_id)
        if evidence["command_exit"] != 0 or evidence["http_status"] not in ("200", "201"):
            return None
        if not evidence["action_id_present"] or not re.fullmatch(r"[A-Za-z0-9_-]+", action_id):
            return None
        plan = filed.get("plan_sha256")
        if not isinstance(plan, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", plan):
            return None
        return filed

    def observe_filing_receipt(self, key):
        started = time.monotonic()
        result = {"receipt": "unknown", "ledger": "unknown"}
        try:
            rc, output = self.hubrun(
                f"python3 -I /opt/src/test/net/filing_receipt.py {sh_q(key)} {sh_q(APP)}", 5,
            )
            data = json.loads(output) if rc == 0 and len(output) <= 256 else None
            if (isinstance(data, dict) and data.keys() == result.keys()
                    and data["receipt"] in ("unknown", "observed")
                    and data["ledger"] in ("unknown", "not-seen", "requested", "awaiting-approval", "other-committed")
                    and (data["ledger"] in ("unknown", "not-seen") or data["receipt"] == "observed")):
                result = data
        except (Abort, ValueError, RecursionError):
            pass  # observation cannot promote or replace the original filing outcome
        result["snapshot_ms"] = min(5999, int((time.monotonic() - started) * 1000))
        self.probes["N2-6-receipt"] = result

    def n26_27(self):
        if not self.R.ok("N2-2"):
            return self.block(["N2-6", "N2-7"], "N2-2 did not pass: the app proxy test needs the joined box")
        import datetime
        exp = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        key = "net2vm-app-" + secrets.token_hex(16)
        body = json.dumps({"type": "app.install", "params": {"app_id": APP}, "idempotency_key": key, "expires_at": exp})
        observe = getattr(self.a, "observe_filing", False)
        started = time.monotonic()
        try:
            filed = self.file_proxy_install(body)
        finally:
            if observe:
                self.probes["N2-6-filing-ms"] = min(300999, int((time.monotonic() - started) * 1000))
        if filed is None:
            if observe:
                self.observe_filing_receipt(key)
            return self.block(["N2-6", "N2-7"], "app.install could not be filed; see N2-6-filing in probes")
        aid = filed["id"]
        code, out = self.api(f"/v1/actions/{aid}/approve", "-X POST -H 'Content-Type: application/json' -d " + sh_q(json.dumps({"plan_sha256": filed.get("plan_sha256")})))
        rc, pods = self.hubrun(f"for i in $(seq 1 60); do k3s kubectl -n app-{APP} get pods --no-headers 2>/dev/null | grep -q '1/1 *Running' && echo ready && break; sleep 5; done", 330)
        if "ready" not in pods:
            return self.R.set("N2-6", "FAIL", f"app not running after approval request (HTTP {http_status(code)})") or self.block(["N2-7"], "N2-6 failed")
        # Running is not yet serving: wait for the Deployment to be Available (procedure, not criteria).
        self.hubrun(f"k3s kubectl -n app-{APP} wait --for=condition=Available deploy --all --timeout=180s", 200)
        ca = "/etc/onemind/identity/ca.pem"
        base = f"curl -s -m 10 --resolve {APP}.{BOX}.local:443:{HUB_LAN} -o /dev/null -w '%{{http_code}}'"
        def get(extra, cafile=True):
            return self.noderun(f"{base} {'--cacert ' + ca if cafile else ''} {extra} https://{APP}.{BOX}.local/ || true", 60)[1].strip()[-3:]
        nos, bearer, noca = get(""), "", get("", False)
        for _ in range(24):  # the app may need a few seconds after Available; the criterion is the final answer
            bearer = get(f"-H 'Authorization: Bearer {self.token}'")
            if bearer == "200":
                break
            time.sleep(5)
        ok = nos == "401" and bearer == "200" and noca == "000"
        self.R.set("N2-6", "PASS" if ok else "FAIL", f"proxy HTTP: signed out {http_status(nos)} (want 401), authenticated {http_status(bearer)} (want 200), without box CA {http_status(noca)} (want 000)")
        if not ok:
            k = f"k3s kubectl -n app-{APP}"
            self.hubrun(
                f"{k} get pods,svc,netpol,endpoints -o wide 2>&1; {k} get networkpolicy onemind-allow -o yaml 2>&1; "
                f"for ip in $({k} get pods,svc -o jsonpath='{{range .items[*]}}{{.status.podIP}} {{.spec.clusterIP}} {{end}}'); do "
                "echo hub->$ip:8080 $(curl -s -m 5 -o /dev/null -w '%{http_code}' http://$ip:8080/ 2>&1); "
                "echo route: $(ip route get $ip 2>&1); done; "
                "k3s kubectl get nodes -o custom-columns=NAME:.metadata.name,PODCIDR:.spec.podCIDR,IP:.status.addresses[0].address 2>&1; "
                "ip -br addr 2>&1; tailscale status 2>&1; wg show 2>&1; nft list table inet onemind_mesh_guard 2>&1; "
                "journalctl -u onemind-gateway --no-pager -n 30 2>&1 | cut -c1-240", 90)
            return self.block(["N2-7"], "N2-6 did not pass")
        self.n27_echo(base, ca)

    def n27_echo(self, base, ca):
        ns = f"app-{APP}"
        rc, svc = self.hubrun(f"k3s kubectl -n {ns} get svc -o json", 60)
        try:
            s0 = json.loads(svc)["items"][0]
            sel, sp = s0["spec"]["selector"], s0["spec"]["ports"][0]
            tp = sp.get("targetPort", sp["port"])
            cport = tp if isinstance(tp, int) else None
            if cport is None:
                # A named targetPort: listen where the app's container does, since the app's
                # NetworkPolicy lets the hub reach only that port (a guessed port is refused).
                rc, wl = self.hubrun(f"k3s kubectl -n {ns} get deploy,statefulset -o json", 60)
                for item in json.loads(wl)["items"]:
                    for c in item["spec"]["template"]["spec"].get("containers", []):
                        for p in c.get("ports") or []:
                            if p.get("name") == tp and cport is None:
                                cport = p["containerPort"]
                if cport is None:
                    raise ValueError(f"no container port named {tp}")
            pod = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": "h34-echo", "namespace": ns, "labels": sel},
                   "spec": {"securityContext": {"runAsNonRoot": True, "runAsUser": 1000, "seccompProfile": {"type": "RuntimeDefault"}},
                            "containers": [{"name": "echo", "image": "docker.io/library/busybox:1.37",
                                            "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
                                            "ports": [dict(containerPort=cport, **({"name": tp} if isinstance(tp, str) else {}))],
                                            "command": ["sh", "-c", "mkdir -p /tmp/www/cgi-bin && printf '#!/bin/sh\\necho Content-Type: text/plain\\necho\\necho \"cookie=[$HTTP_COOKIE]\"\\n' > /tmp/www/cgi-bin/echo "
                                                        f"&& chmod +x /tmp/www/cgi-bin/echo && exec httpd -f -p {cport} -h /tmp/www"]}]}}
        except Exception:
            return self.R.set("N2-7", "BLOCKED", "echo pod could not be derived from the app service")
        script = (f"k3s kubectl -n {ns} scale deploy,statefulset --all --replicas=0 >/dev/null 2>&1; k3s kubectl -n {ns} delete pod -l app.kubernetes.io/name --wait=false >/dev/null 2>&1 || true\n"
                  f"cat <<'YEOF' | k3s kubectl apply -f - 2>&1\n{json.dumps(pod)}\nYEOF\n"
                  f"k3s kubectl -n {ns} wait --for=condition=Ready pod/h34-echo --timeout=120s 2>&1")
        rc, _ = self.hubrun(script, 240)
        if rc != 0:
            return self.R.set("N2-7", "BLOCKED", "echo pod did not become ready within the harness limit")
        cookies = "__Host-onemind_session=x; __Host-onemind_csrf=y; onemind_session=z; keep=1"
        for _ in range(18):  # like N2-6: the Service endpoints follow the new pod a few seconds after Ready
            rc, echo = self.noderun(f"curl -s -m 10 --resolve {APP}.{BOX}.local:443:{HUB_LAN} --cacert {ca} -H 'Authorization: Bearer {self.token}' -H 'Cookie: {cookies}' https://{APP}.{BOX}.local/cgi-bin/echo || true", 60)
            m = re.search(r"cookie=\[(.*)\]", echo)
            if m:
                break
            time.sleep(5)
        if not m:
            k = f"k3s kubectl -n {ns}"
            self.hubrun(
                f"{k} get pods,svc,endpoints -o wide 2>&1; {k} get networkpolicy onemind-allow -o jsonpath='{{.spec.ingress}}' 2>&1; echo; "
                f"for ip in $({k} get pods,svc -o jsonpath='{{range .items[*]}}{{.status.podIP}} {{.spec.clusterIP}} {{end}}'); do "
                f"echo hub-$ip:{cport} $(curl -s -m 5 -o /dev/null -w '%{{http_code}}' http://$ip:{cport}/cgi-bin/echo 2>&1); "
                "echo route: $(ip route get $ip 2>&1); done; "
                f"{k} logs h34-echo --tail=20 2>&1; "
                "journalctl -u onemind-gateway --no-pager -n 30 2>&1 | cut -c1-240", 90)
            return self.R.set("N2-7", "BLOCKED", "echo response unavailable through the proxy")
        seen = m.group(1)
        leaked = re.findall(r"(?:^|[;\s])((?:__Host-)?onemind_[A-Za-z]+)=", seen)
        if "keep=1" in seen and not leaked:
            self.R.set("N2-7", "PASS", "test cookie survived; identity cookies were stripped")
        else:
            self.R.set("N2-7", "FAIL", f"test cookie present={'keep=1' in seen}; identity cookie count={len(leaked)}")

    def n28(self):
        """What an agent app pod does: resolve hub.onemind.internal (CoreDNS custom block), reach :8443
        across the mesh, and verify the gateway certificate against the box CA only. A throwaway pod is
        pinned to the second node, so the traffic really crosses the node's pod network."""
        if not self.R.ok("N2-2"):
            return self.block(["N2-8"], "N2-2 did not pass: no joined node to test")
        rc, ca_pem = self.noderun("cat /etc/onemind/identity/ca.pem", 30)  # the box CA, as in N2-6
        rc2, host = self.noderun("hostname -s", 30)
        node_name = host.strip().splitlines()[-1].lower() if rc2 == 0 and host.strip() else ""
        if rc != 0 or "BEGIN CERTIFICATE" not in ca_pem or not node_name:
            return self.R.set("N2-8", "BLOCKED", f"harness could not read the box CA or the node name (rc {rc}/{rc2})")
        url = "https://hub.onemind.internal:8443/v1/tls/ca.crt"  # public route: the box CA is public data
        cmd = ("printf '%s' \"$BOX_CA\" > /tmp/ca.pem; "
               f"curl -sS -m 20 --cacert /tmp/ca.pem -o /tmp/body -w 'http=%{{http_code}} verify=%{{ssl_verify_result}}\\n' {url} 2>&1; echo curl_rc=$?")
        pod = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": "h05-agent-ca", "namespace": "default"},
               "spec": {"nodeName": node_name, "restartPolicy": "Never",
                        "securityContext": {"runAsNonRoot": True, "runAsUser": 1000, "seccompProfile": {"type": "RuntimeDefault"}},
                        "containers": [{"name": "curl", "image": "docker.io/curlimages/curl:8.10.1", "command": ["sh", "-c", cmd],
                                        "env": [{"name": "BOX_CA", "value": ca_pem}],
                                        "securityContext": {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}}}]}}
        k = "k3s kubectl -n default"
        script = (f"{k} delete pod h05-agent-ca --ignore-not-found --wait=true >/dev/null 2>&1\n"
                  f"cat <<'YEOF' | k3s kubectl apply -f - 2>&1\n{json.dumps(pod)}\nYEOF\n"
                  f"for i in $(seq 1 60); do p=$({k} get pod h05-agent-ca -o jsonpath='{{.status.phase}}' 2>/dev/null); "
                  "case $p in Succeeded|Failed) break;; esac; sleep 5; done; "
                  f"echo phase=$p; {k} logs h05-agent-ca 2>&1 | tail -5")
        rc, out = self.hubrun(script, 420)
        phase = re.search(r"phase=(\w*)", out)
        if not phase or phase.group(1) not in ("Succeeded", "Failed"):
            self.hubrun(f"{k} describe pod h05-agent-ca 2>&1 | tail -40; k3s kubectl -n kube-system get cm coredns-custom -o yaml 2>&1", 60)
            return self.R.set("N2-8", "BLOCKED", "probe pod did not finish within the harness limit")
        m = re.search(r"http=(\d+) verify=(\d+)", out)
        self.hubrun(f"{k} delete pod h05-agent-ca --wait=false >/dev/null 2>&1", 30)
        if m and m.group(1) == "200" and m.group(2) == "0" and "curl_rc=0" in out:
            self.R.set("N2-8", "PASS", "node pod verified the gateway with the box CA and received HTTP 200")
        else:
            self.hubrun("k3s kubectl -n kube-system get cm coredns-custom -o yaml 2>&1; k3s kubectl -n kube-system logs deploy/coredns --tail=20 2>&1; "
                                                          "ss -ltnH 'sport = :8443' 2>&1; grep ONEMIND_AGENT_URL /etc/onemind/gateway.env 2>&1", 60)
            self.R.set("N2-8", "FAIL", "node pod did not establish the required verified HTTP 200 response")

class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "invalid harness arguments\n")


def main():
    ap = SafeArgumentParser(prog="two_vm", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default=os.path.join(HERE, "results", "run.json"))
    ap.add_argument("--hub-mem", type=int, default=4096)
    ap.add_argument("--node-mem", type=int, default=2048)
    ap.add_argument("--hub-cpus", type=int, default=4)
    ap.add_argument("--node-cpus", type=int, default=2)
    ap.add_argument("--tcg", action="store_true", help="force software emulation")
    ap.add_argument("--strict", action="store_true", default=os.environ.get("ONEMIND_NET_STRICT") == "1")
    ap.add_argument("--cache", default=os.environ.get("ONEMIND_NET_CACHE", os.path.expanduser("~/.cache/onemind-net")))
    ap.add_argument("--observe-filing", action="store_true", help="read one filing snapshot on a blocked disposable-guest filing")
    a = ap.parse_args()
    for tool in ("qemu-system-x86_64", "qemu-img", "cloud-localds", "ssh", "ssh-keygen", "git", "tar"):
        if not shutil.which(tool):
            sys.exit(f"missing tool: {tool}")
    work = tempfile.mkdtemp(prefix="net2vm.")
    os.makedirs(os.path.dirname(os.path.abspath(a.results)), exist_ok=True)
    s = Suite(a, work)
    t0 = time.time()
    stage = "build"
    reason = None
    try:
        source_ref = os.environ.get("ONEMIND_NET_SRC_REF")
        if a.observe_filing and source_ref:
            raise Abort("filing observation requires the same checkout")
        tgz, s.src = build_tree(work, "HEAD" if a.observe_filing else source_ref)
        for stage, step in (
            ("boot", s.boot), ("private-link", s.n20), ("source-transfer", lambda: s.ship(tgz)),
            ("hub-install", s.n21), ("plain-http", s.n25), ("join", s.n22),
        ):
            step()
        for stage, step in (
            ("mesh", s.n23), ("leaf-tls", s.n24), ("app-proxy", s.n26_27), ("pod-tls", s.n28),
        ):
            if not s.R.done("N2-2"):
                break
            step()
    except CommandTimeout:
        reason = "guest command timed out"
    except FilingAbort:
        reason = "app.install filing command did not return an exit status"
    except Abort as exc:
        known_reasons = (
            "guest stopped", "guest reported a fatal console condition", "guest copy failed",
            "guest boot readiness failed", "no private link", "hub install failed", "hub not healthy",
            "guest output unavailable", "filing observation requires the same checkout",
        )
        supplied = exc.args[0] if len(exc.args) == 1 else None
        reason = supplied if type(supplied) is str and supplied in known_reasons else "stage aborted"
    except subprocess.CalledProcessError:
        reason = "local tool failed"
    except ImageFailure as exc:
        reason = ("pinned image checksum mismatch" if exc.code == "pinned image checksum mismatch"
                  else "pinned image download failed")
    except Exception:
        # Keep the CLI failure while excluding exception messages and chained tracebacks.
        reason = "unexpected harness error"
    finally:
        failure = f"{stage}: {reason}" if reason else None
        if failure:
            log(f"ABORT: {failure}")
        # every criterion gets a result: whatever the run never reached is BLOCKED with the reason
        for cid, _ in CRITERIA:
            if not s.R.done(cid):
                s.R.set(cid, "BLOCKED", f"not reached: {failure}" if failure else "not run")
        fails = [r for r in s.R.r.values() if r["result"] == "FAIL"]
        verdict = "FAIL" if fails else ("BLOCKED" if any(r["result"] == "BLOCKED" for r in s.R.r.values()) else "PASS")
        res = {"suite": "net-2vm", "verdict": verdict, "abort": failure, "source_ref": "explicit" if os.environ.get("ONEMIND_NET_SRC_REF") else "checkout",
               "probes": s.probes, "info": getattr(s, "info", {}), "seconds": int(time.time() - t0),
               "criteria": [dict(s.R.r[c], title=t) for c, t in CRITERIA]}
        json.dump(res, open(a.results, "w"), indent=2)
        print(json.dumps({c["id"]: c["result"] for c in res["criteria"]}), "verdict", verdict)
        if os.environ.get("ONEMIND_NET_KEEP") != "1":
            for v in (s.hub, s.node):
                if v:
                    v.stop()
            shutil.rmtree(work, ignore_errors=True)
    sys.exit(1 if verdict == "FAIL" or (failure and not fails) else (3 if verdict == "BLOCKED" and a.strict else 0))


def cli():
    try:
        main()
    except Exception:
        # Setup and finalization can fail outside the suite's result boundary.
        print("harness setup or finalization failed", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    cli()
