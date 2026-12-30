#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery, first boot (F0-F25, F29-F32, F34, F37, F40-F43, F45, F47-F49, F58, F60-F61, F66, F68, F72-F74, FB1, FP1-FP3; F85, F36, F44, F67, F68, F90, F91, F94, F95, F81-F84, F86, F87, F92 F93 and F96 with --desktop; F26-F28 are powercut.py's). Criteria:
test/qemu/CRITERIA-FIRSTBOOT.md
(pre-registered; never edited to make a result pass). Reuses run-tests.py's VM driver.

Input: the battery's fixtures (`make fixtures`: disk.img = slot A v1 + test overlay, bundles.img with
good.raucb = v2). The disk is copied (sparse) into --work so the T-battery fixtures stay untouched;
a NoCloud seed (label CIDATA, `onemind: {role: hub}`) is made there. Runs in the tools container:

  python3 -I firstboot.py --board x86_64-efi --fixtures DIR --work DIR --log serial.log [--results r.json]
"""
import argparse, base64, collections, gzip, importlib.util, json, os, platform, re, shlex, shutil, socket, subprocess, sys, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(os.path.dirname(HERE))
_spec = importlib.util.spec_from_file_location("battery", os.path.join(HERE, "run-tests.py"))
battery = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(battery)
_spec = importlib.util.spec_from_file_location("netcheck", os.path.join(HERE, "netcheck.py"))
netcheck = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(netcheck)       # NW1-NW4, CRITERIA-NETWORK.md
_spec = importlib.util.spec_from_file_location("netset", os.path.join(HERE, "netset.py"))
netset = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(netset)         # NS1-NS3, CRITERIA-NETWORK-SET.md
_spec = importlib.util.spec_from_file_location("recoveryconsole", os.path.join(HERE, "recoveryconsole.py"))
recoveryconsole = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(recoveryconsole)  # RC1, CRITERIA-RECOVERY.md
_spec = importlib.util.spec_from_file_location("screen_browser", os.path.join(HERE, "screen_browser.py"))
screen_browser = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(screen_browser)   # the box screen's browser, for F36, F44 (g) and F96 (section 74)
_spec = importlib.util.spec_from_file_location("twoscreens", os.path.join(HERE, "twoscreens.py"))
twoscreens = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(twoscreens)       # F97 and F98, CRITERIA-TWO-SCREENS.md

PY = "/usr/lib/onemind/gateway/venv/bin/python3"
GW = "http://127.0.0.1:8080"
CONFIGURED = r"ONEMIND-FIRSTBOOT: configured role=hub source=nocloud[^\n]*"
ALREADY = r"ONEMIND-FIRSTBOOT: already configured role=hub[^\n]*"
TOKEN = re.compile(r"ONEMIND OWNER TOKEN: ([0-9a-f]{64})")
UNITS = ["onemind-firstboot", "onemind-gateway", "onemind-nats", "onemindd", "onemind-update"]
ARCH = {"x86_64-efi": "amd64", "vm": "amd64", "vm-do": "amd64", "arm64-efi": "arm64"}
RESULTS = []


def record(tid, ok, detail):
    verdict = ok if isinstance(ok, str) else ("PASS" if ok else "FAIL")
    RESULTS.append({"test": tid, "verdict": verdict, "detail": detail})
    print(f"===> {tid}: {verdict} {detail}", flush=True)


def reboot_and_wait(vm, timeout=900, gate_timeout=1800):
    """Reboot a configured box; return (segment start, its first-boot line, its gate result).

    On a committed boot the health gate decides at once (os/gate/onemind-health-gate, "committed-boot"), and
    nothing orders onemind-health-gate.service against onemind-firstboot.service, which waits for cloud-init.
    So on a fast host the gate's line can come BEFORE "already configured". expect() moves the read position past
    the line it matched, so waiting for the gate after ALREADY skipped that boot's only gate line and hung for
    wait_gate's 1800 s (#1159). Search for the gate from the reboot on instead, as F1 (vm.pos = 0), edge.py and
    cloudboot.py already do. Both lines are still required, and both must come from this boot."""
    seg = vm.here()
    vm.send("systemctl reboot")
    al = vm.expect(ALREADY, timeout).group(0)
    vm.pos = seg                # this boot's buffer only: the earlier boots' gate lines lie before seg
    return seg, al, vm.wait_gate(gate_timeout)


def make_work(fx, work):
    os.makedirs(work, exist_ok=True)
    subprocess.run(["cp", "--sparse=always", os.path.join(fx, "disk.img"), os.path.join(work, "disk.img")], check=True)
    # boot-route: the fixtures' boot route (slotstate.py), so a VM on this work copy reads slot state the right way.
    for f in ("bundles.img", "boot-route"):
        dst = os.path.join(work, f)
        if os.path.lexists(dst):
            os.remove(dst)
        if f == "bundles.img" or os.path.exists(os.path.join(fx, f)):
            os.symlink(os.path.abspath(os.path.join(fx, f)), dst)
    seed = os.path.join(work, "seed.img")
    d = os.path.join(work, "seed")
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "meta-data"), "w").write("instance-id: onemind-f1\nlocal-hostname: onemind\n")
    open(os.path.join(d, "user-data"), "w").write("#cloud-config\nonemind:\n  role: hub\n")
    if os.path.exists(seed):
        os.remove(seed)
    subprocess.run(["mkfs.fat", "-n", "CIDATA", "-C", seed, "2048"], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(["mcopy", "-i", seed, os.path.join(d, "meta-data"), os.path.join(d, "user-data"), "::/"], check=True)


def http_code(vm, url, token=None, timeout=900):
    """Poll until HTTP 200 or the timeout; returns the last code seen."""
    auth = f"-H 'Authorization: Bearer {token}' " if token else ""
    # Fail fast: a gateway in a crash loop (NRestarts, Restart=always) will not answer; stop waiting (failfast.py).
    lim = battery.failfast.RESTART_LIMIT
    _, out = vm.run(f"t0=$SECONDS; while :; do c=$(curl -s -o /dev/null -w '%{{http_code}}' {auth}{url}); "
                    f"[ \"$c\" = 200 ] || [ $((SECONDS - t0)) -ge {timeout} ] && break; "
                    f"n=$(systemctl show -p NRestarts --value {battery.failfast.GATEWAY_UNIT} 2>/dev/null); "
                    f"[ \"${{n:-0}}\" -ge {lim} ] 2>/dev/null && {{ c=crashloop-$n; break; }}; sleep 5; done; echo CODE=$c",
                    timeout + 60)
    m = re.findall(r"CODE=(\S+)", out)
    return m[-1] if m else "none"


def diagnose(vm, why):
    """Best effort: put the journal of the unit that failed (named in `why`, if any) and the gateway's into
    the log (the serial log and stdout) so the cause is visible."""
    units = [battery.failfast.GATEWAY_UNIT]
    m = re.search(r"Failed to start (?:\x1b?\[[0-9;]*m)?(onemind[\w@.-]*)", why)    # systemd colours the name
    unit = m and m.group(1).removesuffix(".service") + ".service"
    if unit and unit not in units:
        units.insert(0, unit)
    vm.mark(f"DIAGNOSE ({why}): journal of {' '.join(units)}")
    vm.failfast = False
    try:
        # The fatal sign can come before the console has logged in; a command sent then is lost.
        vm.send("")
        vm.expect(r"root@[a-z0-9-]+:~# ", 120)  # any name: F21 renames the box
    except (TimeoutError, RuntimeError, OSError) as e:
        vm.mark(f"DIAGNOSE: no shell prompt ({e}); trying anyway")
    for unit in units:
        try:
            _, out = vm.run(battery.failfast.dump_cmd(unit), 90)
            print(out[-6000:], flush=True)
        except (TimeoutError, RuntimeError, OSError) as e:
            vm.mark(f"DIAGNOSE failed: {e}")


def nodes(vm, token, want_id, timeout=600):
    """Poll /v1/nodes until want_id is listed; returns [(node_id, role, status)] of the last answer."""
    script = (f"t0=$SECONDS; while :; do curl -s -H 'Authorization: Bearer {token}' {GW}/v1/nodes > /run/f-nodes.json; "
              f"grep -q '\"{want_id}\"' /run/f-nodes.json || [ $((SECONDS - t0)) -lt {timeout} ] || break; "
              f"grep -q '\"{want_id}\"' /run/f-nodes.json && break; sleep 5; done; "
              f"{PY} -I -c 'import json; [print(\"NODE\", n[\"node_id\"], n[\"role\"], n[\"status\"]) "
              f"for n in json.load(open(\"/run/f-nodes.json\"))]' || echo NODES-UNREADABLE")
    _, out = vm.run(script, timeout + 60)
    return re.findall(r"^NODE (\S+) (\S+) (\S+)\s*$", out, re.M)


def ident(vm):
    _, out = vm.run("echo ID=$(cat /data/onemind/etc/node-id); "
                    "echo TOK=$(sha256sum /data/onemind/gateway/tokens.yaml | cut -c1-64); "
                    "echo STATE=$(sha256sum /data/onemind/firstboot/state.json | cut -c1-64)")
    get = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or [""])[-1]
    return {"node_id": get("ID"), "tokens_sha256": get("TOK"), "state_sha256": get("STATE")}


def f0(vm, board):
    import yaml
    lock = yaml.safe_load(open(os.path.join(SRC, "os", "versions.lock.yaml")))
    nats = lock["onemind_layer"]["nats_server"]
    want = nats[ARCH[board]]["binary"]
    # The version comes from the same lock the image build reads (fetch-onemind.sh), so a pin bump cannot
    # leave a stale hard-coded string here.
    nats_ver = re.escape(str(nats["version"]))
    _, out = vm.run("onemindd -version; onemind version; nats-server --version; "
                    "echo NATSSHA=$(sha256sum /usr/bin/nats-server | cut -c1-64); "
                    f"{PY} -I -c 'import onemind_core; print(\"GATEWAY-IMPORT ok\")'; "
                    "test -f /usr/lib/onemind/dashboard/index.html && echo DASH ok; test -d /usr/lib/onemind/tuf && echo TUF ok; "
                    "for u in " + " ".join(UNITS) + "; do echo UNIT $u $(systemctl is-enabled $u.service 2>&1 | head -1); done")
    c = {
        "onemindd": re.search(r"^onemindd \S+", out, re.M) is not None,
        "onemind_cli": re.search(r"^onemind \S+", out, re.M) is not None,
        "nats_server_runs": re.search(rf"nats-server: {nats_ver}\s*$", out, re.M) is not None,
        "nats_sha256_pinned": f"NATSSHA={want}" in out,
        "gateway_imports": "GATEWAY-IMPORT ok" in out,
        "dashboard": "DASH ok" in out,
        "tuf_dir": "TUF ok" in out,
    }
    units = dict(re.findall(r"^UNIT (onemind[\w-]*) ([\w-]+)\s*$", out, re.M))
    c["units_exist"] = all(units.get(u) not in (None, "", "not-found") for u in UNITS) and len(units) == len(UNITS)
    c["only_firstboot_enabled"] = units.get("onemind-firstboot") == "enabled" and all(
        units.get(u) != "enabled" for u in UNITS if u != "onemind-firstboot")
    record("F0", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" units={units}")


PRIV_POD = ("apiVersion: v1\\nkind: Pod\\nmetadata: {name: f5-priv}\\nspec:\\n  containers:\\n"
            "  - {name: c, image: registry.invalid/f5:1, securityContext: {privileged: true}}\\n")
PLAIN_POD = ("apiVersion: v1\\nkind: Pod\\nmetadata: {name: f5-plain}\\nspec:\\n  containers:\\n"
             "  - {name: c, image: registry.invalid/f5:1}\\n")


def f5(vm):
    """H-01: the booted k3s enforces the cluster-wide Pod Security default (CRITERIA-FIRSTBOOT.md section 4)."""
    k = "k3s kubectl -n default apply --dry-run=server -f -"
    # The pod admission chain looks up the namespace's default ServiceAccount first; on a fast boot (CI) the
    # controller has not created it yet, which would refuse both pods for that reason and not for policy.
    _, out = vm.run("for i in $(seq 1 90); do k3s kubectl -n default get serviceaccount default >/dev/null 2>&1 && break; sleep 2; done; "
                    f"printf '{PRIV_POD}' | {k} 2>&1; echo PRIV_RC=$?; "
                    f"printf '{PLAIN_POD}' | {k} 2>&1; echo PLAIN_RC=$?; "
                    "echo UNIT=$(systemctl cat k3s.service | grep -c 'admission-control-config-file=/etc/rancher/k3s/psa.yaml')", 300)
    priv_rc = (re.findall(r"PRIV_RC=(\d+)", out) or ["?"])[-1]
    plain_rc = (re.findall(r"PLAIN_RC=(\d+)", out) or ["?"])[-1]
    unit = (re.findall(r"UNIT=(\d+)", out) or ["0"])[-1]
    refused = "violates PodSecurity" in out and "baseline" in out
    record("F5", priv_rc != "0" and priv_rc != "?" and refused and plain_rc == "0" and unit != "0",
           f"privileged_rc={priv_rc} violates_PodSecurity_baseline={refused} plain_rc={plain_rc} unit_has_psa_flag={unit != '0'} "
           f"out={out.strip()[-300:]!r}")


F6_STATUS_HEADER = r"^[ \t]*Encryption Status[ \t]*:"
F6_ENABLED_LINE = "Encryption Status: Enabled"
F6_ATTEMPT_S = 20
F6_WAIT_S = 120   # CRITERIA-FIRSTBOOT.md section 65: k3s answers Enabled only once its status handler can run


def f6_judge(out):
    """F6's verdict from the guest's output (pure, so test/unit can feed it canned text): (passed, detail)."""
    g = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or [""])[-1]
    try:
        status = base64.b64decode(g("SEC_B64"), validate=True).decode("utf-8", "replace")
    except ValueError:
        status = ""
    headers = [line for line in status.splitlines() if re.match(F6_STATUS_HEADER, line)]
    enabled = (g("SEC_ENABLED") == "yes" and g("SEC_RC") == "0" and g("SEC_INVALID") == "no"
               and headers == [F6_ENABLED_LINE])
    num = lambda k: int(g(k)) if g(k).isdigit() else -1
    passed = (enabled and g("CREATE_RC") == "0" and g("READBACK") == "yes" and num("DBSIZE") > 0
              and g("PLAIN") == "0" and num("ENVELOPE") >= 1 and g("DELETE_RC") == "0")
    return passed, (f"status_enabled={enabled} status_tries={g('SEC_TRIES')} status_rc={g('SEC_RC')} "
                    f"status_invalid_reply={g('SEC_INVALID')} create_rc={g('CREATE_RC')} "
                    f"readback={g('READBACK')} db_bytes={g('DBSIZE')} plaintext_hits={g('PLAIN')} "
                    f"envelope_hits={g('ENVELOPE')} delete_rc={g('DELETE_RC')} status={status.strip()!r}")


def f6_status_command():
    # Inspect all output and preserve the timeout/k3s exit status before limiting the diagnostic to 12 lines.
    # A successful but non-enabled reply is definitive evidence; a later reply cannot erase it.
    awk = (f'/{F6_STATUS_HEADER}/ {{ count++; enabled = ($0 == "{F6_ENABLED_LINE}") }} '
           'END { exit !(count == 1 && enabled) }')
    return (
        f'( end=$((SECONDS + {F6_WAIT_S})); n=0; rc=; s=; invalid=no; enabled=no; '
        'while (( (left = end - SECONDS) > 0 )); do n=$((n+1)); '
        f'limit=$((left < {F6_ATTEMPT_S} ? left : {F6_ATTEMPT_S})); '
        's=$(timeout -s KILL "$limit" k3s secrets-encrypt status --data-dir /data/k3s 2>&1); rc=$?; '
        'if [ "$rc" = 0 ]; then '
        f'if printf "%s\\n" "$s" | LC_ALL=C awk {shlex.quote(awk)}; then '
        '[ "$invalid" = no ] && enabled=yes; break; fi; invalid=yes; fi; '
        'left=$((end - SECONDS)); (( left > 0 )) || break; sleep "$((left < 2 ? left : 2))"; done; '
        # The serial console echoes the command. Only its output contains literal SEC_* field assignments.
        'printf "SEC_%s=%s\\n" TRIES "$n" RC "$rc" ENABLED "$enabled" INVALID "$invalid" '
        'B64 "$(printf "%s" "$s" | head -12 | base64 -w0)" )'
    )


def f6(vm):
    """H-12: Secrets are encrypted at rest in the k3s datastore (CRITERIA-FIRSTBOOT.md sections 4 and 65)."""
    db = "/data/k3s/server/db/state.db"
    _, out = vm.run(f6_status_command() + "; "
                    "v=$(head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \\n'); "
                    "k3s kubectl -n default create secret generic f6-probe --from-literal=v=$v >/dev/null 2>&1; echo CREATE_RC=$?; "
                    "echo READBACK=$(encoded=$(k3s kubectl -n default get secret f6-probe -o jsonpath='{.data.v}') "
                    "&& decoded=$(printf '%s' \"$encoded\" | base64 -d) "
                    "&& [ \"${#v}\" = 64 ] && [ \"$decoded\" = \"$v\" ] && echo yes || echo no); "
                    f"sync; echo DBSIZE=$(stat -c %s {db} 2>/dev/null || echo 0); "
                    f"echo PLAIN=$(cat {db} {db}-wal 2>/dev/null | grep -a -c \"$v\"); "
                    f"echo ENVELOPE=$(cat {db} {db}-wal 2>/dev/null | grep -a -c 'k8s:enc:aescbc:v1:'); "
                    "k3s kubectl -n default delete secret f6-probe >/dev/null 2>&1; echo DELETE_RC=$?", 300 + F6_WAIT_S)
    record("F6", *f6_judge(out))


HS = "headscale -c /data/onemind/etc/headscale/config.yaml"
MESH_RE = re.compile(r"^MESHIP=(100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.\d{1,3}\.\d{1,3})\s*$", re.M)  # 100.64.0.0/10


def mesh_ip(vm, timeout=600):
    """Poll `tailscale ip -4` until onemind-mesh-setup has put the hub on its mesh; '' if never."""
    _, out = vm.run(f"t0=$SECONDS; while :; do a=$(tailscale ip -4 2>/dev/null | head -1); "
                    f"case $a in 100.*) break;; esac; [ $((SECONDS - t0)) -ge {timeout} ] && break; sleep 5; done; "
                    "echo MESHIP=$a", timeout + 60)
    m = MESH_RE.search(out)
    return m.group(1) if m else ""


def f7(vm):
    """The hub is on its own mesh, serves HTTPS with the box CA, and Headscale refuses a made-up key (section 5)."""
    ip = mesh_ip(vm)
    if not ip:
        _, out = vm.run("systemctl status --no-pager -n 20 onemind-mesh-setup onemind-headscale tailscaled 2>&1 | tail -40", 60)
        print(out[-3000:], flush=True)
    url = "https://onemind.local:8443/healthz"
    _, out = vm.run(f"t0=$SECONDS; while :; do c=$(curl -s -o /dev/null -w '%{{http_code}}' --cacert /data/onemind/identity/ca.pem "
                    f"--resolve onemind.local:8443:127.0.0.1 {url}); [ \"$c\" = 200 ] || [ $((SECONDS - t0)) -ge 300 ] && break; "
                    "sleep 5; done; echo HTTPS=$c", 400)
    https = (re.findall(r"HTTPS=(\S+)", out) or ["none"])[-1]
    # A second Tailscale client, userspace networking (it never touches tailscale0 or the firewall), state in /run,
    # trusting only the box CA, tries to enroll with a key of the right shape that Headscale never issued.
    count = (f"{HS} nodes list -o json 2>/dev/null | {PY} -I -c 'import json,sys; d=json.load(sys.stdin) or []; "
             "print(len(d), sum(1 for n in d if \"f7-intruder\" in json.dumps(n)))'")
    _, out = vm.run(
        f"echo BEFORE=$({count}); rm -rf /run/f7; mkdir -m 0700 /run/f7; "
        "SSL_CERT_FILE=/data/onemind/identity/ca.pem TS_NO_LOGS_NO_SUPPORT=true /usr/sbin/tailscaled --no-logs-no-support "
        "--tun=userspace-networking --statedir=/run/f7 --socket=/run/f7/ts.sock --port=0 >/run/f7/log 2>&1 & "
        "for i in $(seq 1 30); do [ -S /run/f7/ts.sock ] && break; sleep 1; done; "
        "k=hskey-auth-$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \\n'); "
        "timeout 60 tailscale --socket=/run/f7/ts.sock up --login-server=https://control.onemind.internal:8444 "
        "--auth-key=$k --hostname=f7-intruder --accept-dns=false --timeout=30s >/run/f7/up 2>&1; echo UP_RC=$?; "
        "tail -c 300 /run/f7/up | tr '\\n' ' '; echo; "
        f"pkill -f 'tailscaled.*--socket=/run/f7/ts.sock'; sleep 2; rm -rf /run/f7; echo AFTER=$({count})", 180)
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    before, after, up_rc = g("BEFORE").split(), g("AFTER").split(), g("UP_RC")
    refused = up_rc not in ("", "0")
    same = len(before) == 2 and before[0] == (after[:1] or [None])[0] and after[1:] == ["0"]
    record("F7", bool(ip) and https == "200" and refused and same,
           f"mesh_ip={ip or 'none'} https_healthz={https} madeup_key_up_rc={up_rc} nodes_before={before} "
           f"nodes_after={after} out={out.strip()[-300:]!r}")
    return ip


# F8's client, run in the guest with the gateway venv's Python (stdlib + cryptography + onemind_core).
# NATS speaks a line protocol: INFO from the server (with a nonce), CONNECT from the client; a leaf
# connection reads the plain-text INFO, then upgrades to TLS (nats-server's default for leaf nodes).
F8_PY = r'''
import base64, datetime, json, os, socket, ssl, sys
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from onemind_core import natsconf
from onemind_core.ca import BoxCA
IP, D, CA = sys.argv[1], "/run/f8", "/data/onemind/identity/ca.pem"

def client(seed=None):
    s = socket.create_connection(("127.0.0.1", 4222), 5); f = s.makefile("rb")
    info = json.loads(f.readline().split(b" ", 1)[1])
    c = {"verbose": False, "pedantic": False, "protocol": 1, "name": "f8"}
    if seed:
        pub, sign = natsconf.load_seed(Path(seed))
        # The same signature the gateway sends (core/onemind_core/bus.py, through nats-py's signature_cb).
        c.update(nkey=pub, sig=base64.b64encode(sign(info["nonce"].encode())).decode())
    s.sendall(b"CONNECT " + json.dumps(c).encode() + b"\r\nPING\r\n")
    for _ in range(5):
        line = f.readline().decode().strip()
        if line.startswith(("PONG", "-ERR")):
            break
    s.close()
    return line

def pem(obj, key=False):
    if key:
        return obj.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return obj.public_bytes(serialization.Encoding.PEM)

def save(name, data):
    p = os.path.join(D, name); open(p, "wb").write(data); return p

def foreign():
    """A CA that is not the box CA, and a client certificate from it."""
    now = datetime.datetime.now(datetime.timezone.utc)
    cak, k = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    name = lambda n: x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, n)])
    ca = (x509.CertificateBuilder().subject_name(name("f8 other CA")).issuer_name(name("f8 other CA"))
          .public_key(cak.public_key()).serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(hours=1))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True).sign(cak, hashes.SHA256()))
    crt = (x509.CertificateBuilder().subject_name(name("node-f8other")).issuer_name(ca.subject)
           .public_key(k.public_key()).serial_number(2).not_valid_before(now).not_valid_after(now + datetime.timedelta(hours=1))
           .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False).sign(cak, hashes.SHA256()))
    return save("other.crt", pem(crt) + pem(ca)), save("other.key", pem(k, True))

def boxca_client():
    """A client certificate the box CA signs, as for an approved node (the control: this one must pass TLS)."""
    box = next(l.split("=", 1)[1].strip() for l in open("/data/onemind/etc/gateway.env") if l.startswith("ONEMIND_NET_BOX_NAME="))
    k = ec.generate_private_key(ec.SECP256R1())
    csr = x509.CertificateSigningRequestBuilder().subject_name(
        x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "node-f8probe")])).sign(k, hashes.SHA256())
    crt = BoxCA(Path("/data/onemind/gateway/tls"), box).sign_node_csr(pem(csr), "f8probe")
    return save("box.crt", pem(crt)), save("box.key", pem(k, True))

def leaf(cert=None):
    """'refused' (TLS alert, handshake error or close within 3 s) or 'accepted' (TLS up, server waits for CONNECT)."""
    s = socket.create_connection((IP, 7422), 5)
    info = s.makefile("rb").readline()
    if not info.startswith(b"INFO"):
        return "no-info"
    ctx = ssl.create_default_context(cafile=CA); ctx.check_hostname = False
    if cert:
        ctx.load_cert_chain(*cert)
    try:
        t = ctx.wrap_socket(s); t.settimeout(3)
        return "accepted-data" if t.recv(1) else "refused"
    except socket.timeout:
        return "accepted"
    except (ssl.SSLError, OSError):
        return "refused"
    finally:
        s.close()

os.makedirs(D, mode=0o700, exist_ok=True)
try:
    print("NOKEY=" + client())
    print("WITHKEY=" + client("/data/onemind/nats/keys/onemindd.nk"))
    print("LEAF_NOCERT=" + leaf())
    print("LEAF_FOREIGN=" + leaf(foreign()))
    print("LEAF_BOXCA=" + leaf(boxca_client()))
finally:
    for f in os.listdir(D):
        os.remove(os.path.join(D, f))
    os.rmdir(D)
'''


def send_file(vm, path, text, chunk=800):
    """Put a file into the guest over the serial shell: base64 in short lines, then decoded."""
    import base64
    b64 = base64.b64encode(text.encode()).decode()
    vm.run(f"rm -f {path}.b64")
    for i in range(0, len(b64), chunk):
        vm.run(f"printf %s '{b64[i:i + chunk]}' >> {path}.b64")
    vm.run(f"base64 -d {path}.b64 > {path} && rm -f {path}.b64")


def f8(vm, ip):
    """Hub NATS refuses clients without a key and leaf connections without a box-CA certificate (section 5)."""
    send_file(vm, "/run/f8.py", F8_PY)
    _, out = vm.run(f"{PY} -I /run/f8.py {ip or '0.0.0.0'} 2>&1 | tail -20; rm -f /run/f8.py; "
                    "echo PW=$(grep -c password /data/onemind/etc/nats.conf)", 120)
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    c = {"nokey_refused": "Authorization Violation" in g("NOKEY"), "onemindd_key_pong": g("WITHKEY") == "PONG",
         "leaf_nocert_refused": g("LEAF_NOCERT") == "refused", "leaf_foreign_refused": g("LEAF_FOREIGN") == "refused",
         "leaf_boxca_accepted": g("LEAF_BOXCA").startswith("accepted"), "no_password": g("PW") == "0"}
    record("F8", bool(ip) and all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" mesh_ip={ip or 'none'} out={out.strip()[-400:]!r}")


def f9(vm):
    """One box CA: identity/ca.pem is the gateway's CA, no CA key outside the gateway's tls dir (section 5)."""
    t = "/data/onemind/gateway/tls"
    _, out = vm.run("echo ID=$(sha256sum /data/onemind/identity/ca.pem | cut -c1-64); "
                    f"echo GW=$(sha256sum {t}/ca.crt | cut -c1-64); "
                    "echo KEY=$(test -e /data/onemind/identity/ca.key && echo present || echo absent); "
                    f"openssl verify -CAfile /data/onemind/identity/ca.pem {t}/https.crt {t}/control.crt {t}/nats.crt 2>&1 | "
                    "sed 's/^/VERIFY /'")
    g = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or [""])[-1]
    oks = re.findall(r"^VERIFY \S+\.crt: OK\s*$", out, re.M)
    record("F9", len(g("ID")) == 64 and g("ID") == g("GW") and g("KEY") == "absent" and len(oks) == 3,
           f"identity_sha={g('ID')[:16]} gateway_ca_sha={g('GW')[:16]} identity_ca_key={g('KEY')} verified={len(oks)}/3 "
           f"out={out.strip()[-300:]!r}")


def f10(vm, token):
    """The rescue console answers with k3s stopped: 401 without the owner token, 200 with it (section 6)."""
    base = ("curl -s -o /dev/null -w '%{http_code}' --cacert /data/onemind/identity/ca.pem "
            "--resolve onemind.local:7443:127.0.0.1")
    url = "https://onemind.local:7443"
    auth = f"-H 'Authorization: Bearer {token}'"
    _, out = vm.run("echo ENABLED=$(systemctl is-enabled onemind-rescue); echo ACTIVE=$(systemctl is-active onemind-rescue); "
                    "systemctl stop k3s; echo K3S=$(systemctl is-active k3s); "
                    # the unit may still be starting after first boot: give it a minute to answer
                    f"for i in $(seq 1 30); do c=$({base} {url}/); [ \"$c\" = 401 ] && break; sleep 2; done; echo NOAUTH=$c; "
                    f"echo WITH=$({base} {auth} {url}/); "
                    f"echo JSON=$({base} {auth} {url}/status.json); "
                    f"{base.replace('-o /dev/null', '-o /run/f10.json')} {auth} {url}/status.json >/dev/null; "
                    f"echo JSONOK=$({PY} -I -c 'import json; json.load(open(\"/run/f10.json\")); print(\"yes\")' 2>/dev/null || echo no); "
                    "rm -f /run/f10.json; systemctl start k3s; echo AFTER=$(systemctl is-active onemind-rescue)", 400)
    g = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or [""])[-1]
    # The image's root is read-only: first boot starts the unit at runtime on every boot, never enables it in
    # /etc (F0 holds only onemind-firstboot enabled). So "not enabled, yet active" is the expected state here;
    # deploy/install.sh is the path that enables it.
    c = {"runtime_started": g("ENABLED") not in ("", "enabled", "not-found", "masked") and g("ACTIVE") == "active",
         "active": g("ACTIVE") == "active", "k3s_stopped": g("K3S") != "active",
         "noauth_401": g("NOAUTH") == "401", "token_200": g("WITH") == "200", "json_200": g("JSON") == "200",
         "json_valid": g("JSONOK") == "yes", "still_active": g("AFTER") == "active"}
    record("F10", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" out={out.strip()[-200:]!r}")


# F11's probe, run in the guest (section 7): connect to :443 every 100 ms; the first answer from the gateway itself ends it.
F11_PY = r'''
import json, re, socket, ssl, subprocess, sys, time
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
t0, ev, ok_once, bad = time.time(), [], False, []
probe_start_us = time.monotonic_ns() // 1000
first_response_ms = None
lifespan_message = r"(?:INFO:[ \t]+)?(Waiting for application startup|Application startup complete)[.]"

def report(seconds):
    # Collect only timestamps, after measuring the first gateway 200 (or the probe deadline).
    phases = {"first_response_ms": first_response_ms}
    for unit, prop, phase in (
        ("onemind-starting", "ActiveEnterTimestampMonotonic", "page_ready_ms"),
        ("onemind-gateway", "ExecMainStartTimestampMonotonic", "gateway_exec_ms"),
    ):
        try:
            value = int(subprocess.check_output(
                ["systemctl", "show", "--value", "-p", prop, unit + ".service"],
                stderr=subprocess.DEVNULL, timeout=5))
        except (OSError, ValueError, subprocess.SubprocessError):
            continue
        if value:
            phases[phase] = round((value - probe_start_us) / 1000)
    try:
        journal = subprocess.check_output(
            ["journalctl", "-b", "-u", "onemind-gateway.service", "-n", "4",
             rf"--grep=\A{lifespan_message}\z",
             "--output=json", "--output-fields=MESSAGE", "--no-pager"],
            stderr=subprocess.DEVNULL, timeout=5)
        for line in journal.splitlines():
            entry = json.loads(line)
            message = entry.get("MESSAGE")
            match = re.fullmatch(lifespan_message, message) if isinstance(message, str) else None
            if not match:
                continue
            stamp = int(entry["__MONOTONIC_TIMESTAMP"])
            offset_ms = round((stamp - probe_start_us) / 1000)
            if "gateway_exec_ms" in phases and offset_ms >= phases["gateway_exec_ms"]:
                phase = ("lifespan_begin_ms" if match[1] == "Waiting for application startup"
                         else "lifespan_end_ms")
                phases[phase] = offset_ms
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        pass
    print("RESULT " + json.dumps({"seconds": seconds, "page_seen": "page" in ev,
                                  "first": ev[0] if ev else None, "bad": bad, "n": len(ev), "phases": phases}))

while time.time() - t0 < 180:
    try:
        raw = socket.create_connection(("127.0.0.1", 443), 3)
        with ctx.wrap_socket(raw) as s:
            s.sendall(b"GET /healthz HTTP/1.1\r\nHost: onemind.local\r\nConnection: close\r\n\r\n")
            buf = b""
            while True:
                c = s.recv(4096)
                if not c: break
                buf += c
        ok_once = True
        head = buf.split(b"\r\n\r\n")[0].decode("latin-1")
        code = head.split(" ")[1] if head.startswith("HTTP/") else "?"
        marker = "x-onemind-starting: 1" in head.lower()
        if not ev:
            first_response_ms = (time.monotonic_ns() // 1000 - probe_start_us) // 1000
        ev.append("page" if marker else "gw")
        if marker and code != "503": bad.append("marker-status-" + code)
        if not marker and code == "200":
            report(round(time.time() - t0, 1)); sys.exit(0)
    except (ConnectionRefusedError, ConnectionResetError, socket.timeout, ssl.SSLError, OSError) as e:
        if ok_once: bad.append(type(e).__name__)
    time.sleep(0.1)
report(None)
'''


def f11(vm, results_dir):
    """The starting page holds :443 while the gateway starts, then hands over with no refused connection (section 7)."""
    _, out = vm.run("systemctl show --all -p After -p Wants -p Requires onemind-gateway.service; "
                    "systemctl stop onemind-gateway.service onemind-starting.service; "
                    "cat > /run/f10.py <<'PYEOF'\n" + F11_PY + "\nPYEOF\n"
                    "systemctl start --no-block onemind-starting.service; sleep 1; systemctl start --no-block onemind-gateway.service; "
                    f"{PY} -I /run/f10.py; rm -f /run/f10.py", 300)
    # Serial includes the typed command. Only complete systemctl property lines are evidence.
    # --all prints a set-but-empty property as "Wants=", so no line means no answer, and a second line means
    # the answer is not this one unit's. After= is never empty here: the gateway starts after the starting page.
    order = {name: re.findall(rf"^{name}=([^\r\n]*)\r?$", out, re.M) for name in ("After", "Wants", "Requires")}
    order_read = (len(order["After"]) == len(order["Wants"]) == 1 and len(order["Requires"]) <= 1
                  and bool(order["After"][0].strip()))
    m = re.findall(r"^RESULT (\{.*\})\s*$", out, re.M)
    r = json.loads(m[-1]) if m else {}
    sec = r.get("seconds")
    budget = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "perf", "budget.json")))
    limit = budget.get("time_to_dashboard_s")
    ok = (sec is not None and not r.get("bad") and order_read
          and all("network-online.target" not in value.split() for values in order.values() for value in values)
          and limit is not None and sec <= limit)
    phases = r.get("phases", {})
    if results_dir:
        with open(os.path.join(results_dir, "perf-dashboard.json"), "w") as f:
            json.dump({"kind": "dashboard", "time_to_dashboard_s": sec, "phases": phases}, f)
    record("F11", ok, f"time_to_dashboard_s={sec} budget={limit} page_seen={r.get('page_seen')} first={r.get('first')} "
                      f"probes={r.get('n')} bad={r.get('bad')} phases_ms={phases} gateway_order={order}")



# F12's reader, run in the guest (section 8): the gateway's GET /v1/status (and, with the helper gone, GET /v1/os/updates).
F12_PY = r"""
import json, sys, time, urllib.error, urllib.request
phase, token, wait = sys.argv[1], sys.argv[2], float(sys.argv[3])
def get(path):
    req = urllib.request.Request("http://127.0.0.1:8080" + path, headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None
    except (OSError, ValueError):
        return None, None
t0 = time.time()
while True:
    code, body = get("/v1/status")
    host = (body or {}).get("host") or {}
    if phase == "down" or (code == 200 and host.get("helper") == "reachable") or time.time() - t0 >= wait:
        break
    time.sleep(3)
out = {"code": code, "helper": host.get("helper"), "state": host.get("state"), "hostname": host.get("hostname"),
       "summary": host.get("summary"), "seconds": round(time.time() - t0, 1)}
if phase == "down":
    c2, upd = get("/v1/os/updates")
    out.update({"updates_code": c2, "install": (upd or {}).get("install")})
print("RESULT " + phase + " " + json.dumps(out))
"""


def f12(vm, token):
    """The gateway reaches the host helper over /run/onemind/host.sock; without it, it says missing and the
    install is refused with a plain sentence; started again, it is reachable (section 8)."""
    read = lambda phase, wait: f"{PY} -I /run/f12.py {phase} '{token}' {wait}; "
    _, out = vm.run("cat > /run/f12.py <<'PYEOF'\n" + F12_PY + "\nPYEOF\n"
                    "echo BOX=$(hostname); " + read("up", 120) +
                    "systemctl stop onemind-host.service onemind-host.socket; rm -f /run/onemind/host.sock; "
                    "echo SOCK=$(test -e /run/onemind/host.sock && echo present || echo gone); " + read("down", 0) +
                    "systemctl start onemind-host.socket; " + read("again", 60) + "rm -f /run/f12.py", 400)
    box = (re.findall(r"^BOX=(\S+)\s*$", out, re.M) or [""])[-1]
    res = {m[0]: json.loads(m[1]) for m in re.findall(r"^RESULT (up|down|again) (\{.*\})\s*$", out, re.M)}
    up, down, again = res.get("up", {}), res.get("down", {}), res.get("again", {})
    inst = down.get("install") or {}
    msg = inst.get("message") if isinstance(inst.get("message"), str) else ""
    summary = down.get("summary") if isinstance(down.get("summary"), str) else ""
    c = {"up_reachable": up.get("code") == 200 and up.get("helper") == "reachable" and up.get("state") == "ok",
         "hostname_matches": bool(box) and up.get("hostname") == box,
         "socket_gone": "SOCK=gone" in out,
         "down_missing": down.get("code") == 200 and down.get("helper") == "missing" and down.get("state") != "ok"
         and down.get("hostname") is None and summary.startswith("host helper: missing") and "/run/" not in summary,
         "install_refused": down.get("updates_code") == 200 and inst.get("available") is False
         and inst.get("reason") == "engine_unreachable" and bool(msg)
         and not any(x in msg for x in ("Traceback", "Errno", "/run/")),
         "again_reachable": again.get("code") == 200 and again.get("helper") == "reachable"}
    record("F12", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" box={box!r} up={up} down_summary={summary[:80]!r} engine_unreachable={inst.get('reason')}")

def f13(vm):
    """Step 2 PRs 4 and 7: the disk and admin tools run on the booted image (CRITERIA-FIRSTBOOT.md section 9; its smartd-masked clause is replaced by F25, section 19)."""
    _, out = vm.run(
        'D=$(lsblk -no PKNAME "$(findmnt -no SOURCE /)" 2>/dev/null | head -1); '
        '[ -n "$D" ] || D=$(lsblk -dno NAME,TYPE | awk \'$2=="disk"{print $1; exit}\'); D=/dev/$D; echo DISK=$D; '
        'smartctl --version >/dev/null 2>&1; echo SMARTV_RC=$?; smartctl --scan >/dev/null 2>&1; echo SCAN_RC=$?; '
        'smartctl -H $D 2>&1 | head -3; echo SMARTH_BANNER=$(smartctl -H $D 2>&1 | grep -c "^smartctl"); '
        'sgdisk -p $D >/tmp/f13.sg 2>&1; echo SGDISK_RC=$?; echo SGDISK_TABLE=$(grep -c "^Number" /tmp/f13.sg); '
        'btrfs --version >/dev/null 2>&1; echo BTRFS_RC=$?; '
        'for t in jq htop rsync nano less ethtool dmidecode lspci lsusb; do $t --version >/dev/null 2>&1; echo TOOL $t $?; done; '
        'ping -V >/dev/null 2>&1; echo TOOL ping $?; '
        'test -r /usr/share/bash-completion/bash_completion; echo BASHCOMP_RC=$?', 120)
    get = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or ["?"])[-1]
    tools = dict((t, rc) for t, rc in re.findall(r"^TOOL (\S+) (\d+)\s*$", out, re.M))
    want = ["jq", "htop", "rsync", "nano", "less", "ethtool", "dmidecode", "lspci", "lsusb", "ping"]
    c = {"smartctl_version": get("SMARTV_RC") == "0", "smartctl_scan": get("SCAN_RC") == "0",
         "smartctl_H_runs": get("SMARTH_BANNER") not in ("0", "?"),
         "sgdisk_p": get("SGDISK_RC") == "0" and get("SGDISK_TABLE") not in ("0", "?"),
         "btrfs": get("BTRFS_RC") == "0",
         "admin_tools": all(tools.get(t) == "0" for t in want),
         "bash_completion": get("BASHCOMP_RC") == "0"}  # smartd is no longer masked: CRITERIA-FIRSTBOOT.md section 19 (F25)
    record("F13", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" disk={get('DISK')} tools={tools}")

# F37 (section 33): the OneMind AppArmor profiles (os/rootfs/layers/onemind/etc/apparmor.d) and the units they confine.
AA_PROFILES = ("onemind-gateway", "onemindd", "onemind-host", "onemind-firewall-read", "onemind-setup-helper")
AA_RUNNING = ("onemind-gateway", "onemindd", "onemind-host")      # unit name == profile name
F37_FW = ("import json,socket\ns=socket.socket(socket.AF_UNIX);s.settimeout(15);s.connect('/run/onemind/firewall-read.sock')\n"
          "b=b''\nwhile True:\n c=s.recv(65536)\n if not c: break\n b+=c\n"
          "try: print('FWJSON=%d' % isinstance(json.loads(b).get('nftables'), list))\nexcept Exception: print('FWJSON=0')\n")


def f37_judge(out):
    """F37's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    loaded = dict(re.findall(r"^AAPROF (\S+) \((\w+)\)\s*$", out, re.M))
    c = {"apparmor_enabled": g("AAENABLED") == "Y",
         "profiles_enforce": all(loaded.get(p) == "enforce" for p in AA_PROFILES)}
    for u in AA_RUNNING:
        c[u + "_confined"] = g("ACTIVE_" + u) == "active" and g("LABEL_" + u) == f"{u} (enforce)"
    c["firewall_reader_works"] = g("FWJSON") == "1"
    c["gateway_healthz"] = g("HEALTHZ") == "200"
    return c


def f37(vm):
    """The five profiles are loaded in enforce mode and the gateway, the agent and the host helper run under them."""
    send_file(vm, "/tmp/f37fw.py", F37_FW)
    cmd = ["echo AAENABLED=$(cat /sys/module/apparmor/parameters/enabled 2>/dev/null)",
           "grep -E '^onemind' /sys/kernel/security/apparmor/profiles 2>/dev/null | sed 's/^/AAPROF /'"]
    for u in AA_RUNNING:
        cmd += [f"echo ACTIVE_{u}=$(systemctl is-active {u}.service)",
                f"P=$(systemctl show -p MainPID --value {u}.service); A=/proc/$P/attr/apparmor/current; "
                f"[ -r $A ] || A=/proc/$P/attr/current; echo LABEL_{u}=$(tr -d '\\0' < $A 2>/dev/null)"]
    cmd += [f"{PY} -I /tmp/f37fw.py", f"echo HEALTHZ=$(curl -s -o /dev/null -w '%{{http_code}}' {GW}/healthz)",
            "echo DENIED=$(journalctl -k -b --no-pager -o cat 2>/dev/null | grep 'apparmor=\"DENIED\"' | grep -c 'profile=\"onemind')",
            "rm -f /tmp/f37fw.py; true"]
    _, out = vm.run("; ".join(cmd), 120)
    c = f37_judge(out)
    denied = (re.findall(r"^DENIED=(\d+)\s*$", out, re.M) or ["?"])[-1]
    record("F37", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" denied_lines={denied} (information)")

# F41 (section 38, alpha live bug): the gateway's own kubectl runs under the gateway's profile, and the kernel refused
# the gateway nothing this boot. The alpha lab box refused it 433 times, so no app could ever install.
# Standard input is /dev/null and standard output a pipe: with --pipe the unit inherits the caller's descriptors, and
# the harness shell's stdin is the serial console (/dev/ttyS0). The profile rightly does not allow that terminal, so
# inheriting it would itself be logged as a onemind-gateway denial (file_inherit) and fail (b) for the check's sake.
F41_RUN = ("systemd-run --wait --pipe --quiet --collect -p User=onemind -p Group=onemind -p AppArmorProfile=onemind-gateway "
           "-p EnvironmentFile=/data/onemind/etc/gateway.env -p Environment=HOME=/data/onemind/gateway "
           "/bin/sh -c '[ -n \"$ONEMIND_KUBECTL\" ] || exit 64; exec \"$ONEMIND_KUBECTL\" get --raw /version' </dev/null")
# Each kind of denial once (pid, time and audit id differ between repeats), at most 12, so the detail names them.
F41_DENIALS = ("journalctl -k -b --no-pager -o cat 2>/dev/null | grep 'apparmor=\"DENIED\"' | grep 'profile=\"onemind-gateway\"' "
               "| sed -E 's/^.*apparmor=/apparmor=/; s/ (pid|fsuid|ouid|tid)=[0-9]+//g' | sort | uniq -c | sort -rn | head -12 "
               "| sed 's/^ */GWDENY /'")
F41_FIELDS = ("operation", "class", "info", "name", "requested_mask", "denied_mask", "capname", "comm", "peer")


def f41_judge(out):
    """F41's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    try:
        version = json.loads(g("VERSION") or "null")
    except ValueError:
        version = None
    return {"kubectl_runs_confined": g("KRC") == "0" and isinstance(version, dict) and "k3s" in str(version.get("gitVersion", "")),
            "no_gateway_denials": g("GWDENIED") == "0"}


def f41_denials(out):
    """The denials F41 saw, one short entry per kind: "<count>x operation=... name=... requested_mask=..."."""
    seen = []
    for count, rest in re.findall(r"^GWDENY (\d+) (.*?)\s*$", out, re.M):
        fields = {k: q or v for k, q, v in re.findall(r'(\w+)=(?:"([^"]*)"|(\S+))', rest)}   # info="Failed name lookup - ..."
        seen.append(f"{count}x " + " ".join(f"{k}={fields[k]}" for k in F41_FIELDS if fields.get(k)))
    return seen


def f41(vm):
    """The gateway's kubectl, run with the gateway's identity and profile, reaches k3s; no onemind-gateway denials."""
    cmd = [f"V=$({F41_RUN} 2>/dev/null); echo KRC=$?; echo \"VERSION=$(printf %s \"$V\" | tr -d '\\n')\"",
           "echo GWDENIED=$(journalctl -k -b --no-pager -o cat 2>/dev/null | grep 'apparmor=\"DENIED\"' "
           "| grep -c 'profile=\"onemind-gateway\"')", F41_DENIALS]
    _, out = vm.run("; ".join(cmd), 120)
    c = f41_judge(out)
    seen = f41_denials(out)
    record("F41", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + (" denied: " + "; ".join(seen) if seen else ""))

# F43 (section 40, alpha live review E3): the node agent and the host helper are refused nothing this boot. GET /v1/time
# on the host socket is the call that ran chronyc; onemindd's heartbeat (and so the old login-shell lookup) runs at once.
F43_PROFILES = ("onemindd", "onemind-host")


def f43_judge(out):
    """F43's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    up = g("UP")
    return {"host_time_200": g("TIME") == "200",
            "agent_up_60s": g("ACTIVE") == "active" and up.isdigit() and int(up) >= 60,
            "no_denials": g("DENIED") == "0"}


def f43(vm):
    """GET /v1/time on the host helper answers, and no onemindd or onemind-host line says apparmor="DENIED"."""
    profiles = "|".join(f'profile="{p}"' for p in F43_PROFILES)
    cmd = ["for i in $(seq 1 120); do T=$(systemctl show -p ActiveEnterTimestampMonotonic --value onemindd.service); "
           "N=$(cut -d' ' -f1 /proc/uptime | cut -d. -f1); [ -n \"$T\" ] && [ \"$T\" -gt 0 ] && "
           "[ $((N - T / 1000000)) -ge 60 ] && break; sleep 1; done",
           "echo ACTIVE=$(systemctl is-active onemindd.service)",
           "T=$(systemctl show -p ActiveEnterTimestampMonotonic --value onemindd.service); "
           "N=$(cut -d' ' -f1 /proc/uptime | cut -d. -f1); [ -n \"$T\" ] && [ \"$T\" -gt 0 ] && echo UP=$((N - T / 1000000))",
           f"echo TIME=$({HOSTSOCK} -o /dev/null -w '%{{http_code}}' http://host/v1/time)",
           "echo DENIED=$(journalctl -k -b --no-pager -o cat 2>/dev/null | grep 'apparmor=\"DENIED\"' "
           f"| grep -cE '{profiles}')"]
    _, out = vm.run("; ".join(cmd), 240)
    c = f43_judge(out)
    lines = ""
    if not c["no_denials"]:  # say which access was refused, so a red run names it
        _, lines = vm.run("journalctl -k -b --no-pager -o cat 2>/dev/null | grep 'apparmor=\"DENIED\"' "
                          f"| grep -E '{profiles}' | sort | uniq -c | sort -rn | head -5", 60)
    record("F43", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + (f" denials={lines.strip()[-600:]!r}" if lines else ""))


# F42 (section 39): an app installs and is removed end to end. The app runs busybox httpd from k3s's own air-gap
# archive (the VM has no internet) and is written by the harness as a channel catalog release. "@IMAGE@" becomes the
# digest name of that image and "@SCANNED_AT@" the time of the test, in the guest.
F42_APP_ID = "battery-hello"
F42_MARKER = "onemind-battery-hello"
F42_RELEASE = "battery-f42"
F42_FILES = {
    "onemind.app.yaml": f"""# SPDX-License-Identifier: Apache-2.0
# The QEMU battery's test app (test/qemu/CRITERIA-FIRSTBOOT.md section 39, F42): busybox httpd, one page.
apiVersion: onemind.app/v1alpha1
kind: App
metadata:
  id: {F42_APP_ID}
  name: "Battery hello"
  version: "1.0.0"
  description: "The QEMU battery's test app: busybox httpd serving one page, from the image k3s ships for air-gapped boxes."
  category: developer
  age_rating: 0
  age_reason: "One fixed page of text written by the test."
  icon: icon.svg
  license: "GPL-2.0-only"
  licenceClass: L2
  source: https://busybox.net
  links:
    docs: "https://busybox.net/downloads/BusyBox.html"
    github: "https://github.com/mirror/busybox"
    website: "https://busybox.net"
    support: "https://bugs.busybox.net"
  upstream: {{release: "1.0.0", released_at: "2026-12-06T00:00:00Z", archived: false}}
  tier: community
spec:
  archs: [amd64, arm64]
  requires: {{gpu: false, minMemoryMb: 8}}
  web: {{port: 8080}}
  manifests: manifests/
  updates: {{channel: stable, automerge: none}}
""",
    "icon.svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16" rx="3" fill="#4a7"/></svg>\n',
    "manifests/kustomization.yaml": f"""apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
labels:
- pairs:
    app.kubernetes.io/name: {F42_APP_ID}
    app.kubernetes.io/part-of: onemind-apps
  includeSelectors: false
resources:
- deployment.yaml
- service.yaml
""",
    "manifests/deployment.yaml": f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {F42_APP_ID}
spec:
  replicas: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: {F42_APP_ID}
  template:
    metadata:
      labels:
        app.kubernetes.io/name: {F42_APP_ID}
    spec:
      automountServiceAccountToken: false
      enableServiceLinks: false
      securityContext:
        runAsNonRoot: true
        runAsUser: 65534
        runAsGroup: 65534
        seccompProfile:
          type: RuntimeDefault
      containers:
      - name: httpd
        image: "@IMAGE@"
        imagePullPolicy: IfNotPresent
        command: ["/bin/sh", "-c", "mkdir -p /tmp/www && echo {F42_MARKER} > /tmp/www/index.html && exec httpd -f -p 8080 -h /tmp/www"]
        ports:
        - name: http
          containerPort: 8080
          protocol: TCP
        readinessProbe:
          httpGet:
            path: /
            port: http
          periodSeconds: 2
        resources:
          requests:
            cpu: 5m
            memory: 8Mi
          limits:
            cpu: 100m
            memory: 32Mi
        securityContext:
          readOnlyRootFilesystem: true
          allowPrivilegeEscalation: false
          capabilities:
            drop:
            - ALL
        volumeMounts:
        - name: tmp
          mountPath: /tmp
      volumes:
      - name: tmp
        emptyDir:
          sizeLimit: 8Mi
""",
    "manifests/service.yaml": f"""apiVersion: v1
kind: Service
metadata:
  name: {F42_APP_ID}
spec:
  type: ClusterIP
  selector:
    app.kubernetes.io/name: {F42_APP_ID}
  ports:
  - name: http
    port: 8080
    targetPort: http
    protocol: TCP
""",
    "scan.json": json.dumps({"scanned_at": "@SCANNED_AT@", "result": "pass",
                             "images": [{"ref": "@IMAGE@", "archs": ["amd64", "arm64"],
                                         "trivy": {"version": "none", "critical_fixable": 0, "critical": 0, "high": 0},
                                         "clamav": {"signatures": "none", "infected": 0}, "secrets": 0, "cosign": "unsigned"}],
                             "licence": {"spdx": "GPL-2.0-only", "class": "L2"}, "smoke": "pass"}, indent=2) + "\n",
}

# The release's index.json, as catalogue-build writes it for an app the gate listed (appstore/channelindex.py refuses a
# channel app without one: the gateway checks it at request and at approval).
F42_INDEX = json.dumps({"apps": {F42_APP_ID: {"state": "listed"}}}) + "\n"
# Every file of the release, by its path inside releases/<F42_RELEASE>/.
F42_RELEASE_FILES = {**{f"apps/{F42_APP_ID}/{name}": text for name, text in F42_FILES.items()}, "index.json": F42_INDEX}

# F42 (f) (section 53, replacing section 39 (f)): the app through the gateway's HTTPS listener on the box's own network
# address, the way a person opens it. Plain HTTP on :8080 is loopback-only once HTTPS is on (H-05), so it is never asked.
# The probe trusts the box CA alone and checks the certificate for the app's name; any failure is (0, why). Inlined into
# F42_PY and run as is by test/unit/test_install_e2e.py against a local TLS server.
F42_CA = "/data/onemind/gateway/tls/ca.crt"
F42_HTTPS_PROBE = r"""
def https_get(addr, name, path, token, cafile, timeout=20):
    import http.client, socket, ssl
    try:
        ctx = ssl.create_default_context(cafile=cafile)  # with a cafile, only that CA: no system roots
        class Conn(http.client.HTTPSConnection):
            def connect(self):
                raw = socket.create_connection((addr, self.port), timeout)
                self.sock = ctx.wrap_socket(raw, server_hostname=name)  # SNI and the name the certificate must carry
        c = Conn(name, PROBE_PORT, timeout=timeout, context=ctx)
        c.request("GET", path, headers={"Authorization": "Bearer " + token})
        r = c.getresponse()
        return r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, "%s: %s" % (type(e).__name__, e)
PROBE_PORT = 443
"""

# Run in the guest as root with the gateway's Python: argv[1] the owner token, argv[2] F42_RELEASE_FILES as JSON.
F42_PY = F42_HTTPS_PROBE + r"""
import datetime, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request
GW = "http://127.0.0.1:8080"
TOKEN, FILES = sys.argv[1], json.loads(open(sys.argv[2]).read())
APP, MARKER, RELEASE = sys.argv[3], sys.argv[4], sys.argv[5]
NS = "app-" + APP
CAT = "/data/onemind/catalog"
CA = "/data/onemind/gateway/tls/ca.crt"
REPO = "docker.io/rancher/mirrored-library-busybox"
def out(k, v): print("F42 %s=%s" % (k, v), flush=True)
def sh(cmd, t=120):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t)
    return p.returncode, (p.stdout or "").strip()
def api(method, path, body=None, host=None, base=GW, raw=False, timeout=60):
    h = {"Content-Type": "application/json", "Authorization": "Bearer " + TOKEN}
    if host: h["Host"] = host
    req = urllib.request.Request(base + path, method=method, headers=h, data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            return r.status, (b.decode("utf-8", "replace") if raw else json.loads(b or b"null"))
    except urllib.error.HTTPError as e:
        b = e.read()
        try: return e.code, (b.decode("utf-8", "replace") if raw else json.loads(b or b"null"))
        except Exception: return e.code, None
    except Exception as e:
        return 0, str(e)
def denied():
    rc, o = sh("journalctl -k -b --no-pager -o cat 2>/dev/null | grep 'apparmor=\"DENIED\"' | grep -c 'profile=\"onemind-gateway\"'")
    return o if o.isdigit() else "?"
def settle(aid, t):
    end = time.time() + t
    while time.time() < end:
        c, d = api("GET", "/v1/actions/" + aid)
        if c == 200 and d.get("state") in ("succeeded", "failed", "outcome_unknown"): return d["state"], d
        time.sleep(2)
    return "timeout", None
def act(kind):
    # The body f42_action_body describes (the test in core/tests/test_battery_install_app.py sends it to the real routes).
    exp = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = {"type": kind, "params": {"app_id": APP}, "idempotency_key": "f42-" + kind + "-" + str(int(time.time())), "expires_at": exp}
    c, a = api("POST", "/v1/actions", body)
    out(kind + "_code", c); out(kind + "_state0", (a or {}).get("state") if isinstance(a, dict) else None)
    if c not in (200, 201) or not isinstance(a, dict):
        out(kind + "_detail", json.dumps(a)[:300]); return "not_filed"
    # The approval runs the action before it answers (the install waits for the pods), so it may take minutes.
    c, d = api("POST", "/v1/actions/%s/approve" % a["id"], {"plan_sha256": a.get("plan_sha256")}, timeout=420)
    out(kind + "_approve", c)
    if c != 200:
        out(kind + "_detail", json.dumps(d)[:400]); return "approve_%s" % c
    state, d = settle(a["id"], 300)
    if state != "succeeded": out(kind + "_detail", json.dumps((d or {}).get("result"))[:400])
    return state
def pods():
    # One bool per pod in the app's namespace: its Ready condition is True. None when kubectl gave no list.
    rc, o = sh("k3s kubectl get pods -n %s -o json" % NS)
    try: items = json.loads(o).get("items", [])
    except Exception: return None
    return [any(c.get("type") == "Ready" and c.get("status") == "True" for c in p.get("status", {}).get("conditions", []))
            for p in items]
def row():
    c, rows = api("GET", "/v1/apps")
    return next((r for r in rows if r.get("id") == APP), None) if c == 200 and isinstance(rows, list) else None
def wait(cond, t):
    end = time.time() + t
    while time.time() < end:
        if cond(): return True
        time.sleep(2)
    return cond()

created = {"catalog": False, "tag": None, "mode": None}
try:
    # Preconditions: no channel catalog of the box's own, and the busybox image from k3s's air-gap archive.
    out("pre_no_channel", not os.path.lexists(CAT + "/current"))
    rc, o = sh("k3s ctr -n k8s.io images ls")
    tagged = [l.split() for l in o.splitlines() if l.startswith(REPO + ":")]
    image = None
    if tagged and re.match(r"^sha256:[0-9a-f]{64}$", tagged[0][2]):
        image = REPO + "@" + tagged[0][2]
        if not any(l.startswith(image + " ") for l in o.splitlines()):
            rc, _ = sh("k3s ctr -n k8s.io images tag %s %s" % (tagged[0][0], image))
            if rc == 0: created["tag"] = image
            else: image = None
    out("pre_image", image)
    if not os.path.lexists(CAT + "/current") and image:
        if not os.path.isdir(CAT):
            os.makedirs(CAT, mode=0o755); created["catalog"] = True
        else:
            created["mode"] = os.stat(CAT).st_mode & 0o7777
        rel = os.path.join(CAT, "releases", RELEASE)
        now = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for name, text in FILES.items():
            p = os.path.join(rel, name)
            os.makedirs(os.path.dirname(p), mode=0o755, exist_ok=True)
            with open(p, "w") as f: f.write(text.replace("@IMAGE@", image).replace("@SCANNED_AT@", now))
        sh("chmod -R a+rX %s/releases" % CAT); os.chmod(CAT, 0o755)
        os.symlink("releases/" + RELEASE, CAT + "/current")
        out("listed", wait(lambda: row() is not None, 30))
        before = denied(); out("gw_denied_before", before)
        out("install", act("app.install"))
        out("pods_ready", wait(lambda: bool(pods()) and all(pods()), 180))
        r = row() or {}; out("status_installed", r.get("status"))
        c, d = api("GET", "/v1/apps/" + APP)
        out("health", ((d or {}).get("health") or {}).get("state") if isinstance(d, dict) else c)
        lan = sh("cat /data/onemind/etc/lan-addr 2>/dev/null")[1] or sh("ip -4 -o addr show scope global | awk '{print $4}' | cut -d/ -f1 | head -1")[1]
        out("lan", lan)
        got = {}
        def proxied():
            got["c"], got["b"] = https_get(lan, APP + ".onemind.local", "/", TOKEN, CA)
            return got["c"] == 200 and MARKER in (got["b"] or "")
        out("proxy_ok", bool(lan) and wait(proxied, 60))
        out("proxy_code", got.get("c")); out("proxy_body", json.dumps((got.get("b") or "")[:120]))
        out("remove", act("app.remove"))
        def gone():
            p = pods()
            rc, o = sh("k3s kubectl get deployments -n %s -o name" % NS)
            return p == [] and rc == 0 and o == ""
        out("gone", wait(gone, 120))
        r = row() or {}; out("status_after", r.get("status"))
        out("gw_denied_after", denied())
finally:
    # Leave the box as it was: the namespace (app.remove keeps it by design), the channel release, the digest name.
    sh("k3s kubectl delete namespace %s --ignore-not-found=true --wait=false" % NS)
    if os.path.islink(CAT + "/current") and os.readlink(CAT + "/current") == "releases/" + RELEASE:
        os.remove(CAT + "/current")
    shutil.rmtree(os.path.join(CAT, "releases", RELEASE), ignore_errors=True)
    if created["catalog"]: shutil.rmtree(CAT, ignore_errors=True)
    elif created["mode"] is not None: os.chmod(CAT, created["mode"])
    if created["tag"]: sh("k3s ctr -n k8s.io images rm %s" % created["tag"])
    out("cleaned", True)
"""


def f42_action_body(kind, app_id, now):
    """The body F42_PY posts to /v1/actions (the guest script inlines the same rule): a lifecycle action needs an
    idempotency key and an expiry."""
    import datetime as dt
    return {"type": kind, "params": {"app_id": app_id}, "idempotency_key": f"f42-{kind}-{int(now.timestamp())}",
            "expires_at": (now + dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")}


def f42_judge(out):
    """F42's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(r"^F42 " + re.escape(k) + r"=(.*?)\s*$", out, re.M) or [""])[-1]
    before, after = g("gw_denied_before"), g("gw_denied_after")
    return {"precondition": g("pre_no_channel") == "True" and g("pre_image").startswith("docker.io/rancher/mirrored-library-busybox@sha256:"),
            "listed": g("listed") == "True",
            "install_requested": g("app.install_code") == "201" and g("app.install_state0") == "awaiting_approval",
            "install_approved": g("app.install_approve") == "200" and g("install") == "succeeded",
            "pods_ready": g("pods_ready") == "True",
            "status_installed": g("status_installed") == "installed",
            "proxy_answers": g("proxy_ok") == "True",
            "remove_approved": g("app.remove_code") == "201" and g("app.remove_approve") == "200" and g("remove") == "succeeded",
            "gone": g("gone") == "True" and g("status_after") == "not_installed",
            "no_gateway_denials": before.isdigit() and after.isdigit() and before == after}


def f42(vm, token):
    """An owner-approved install of the battery's test app reaches a running pod that answers through the gateway's
    proxy, and an approved removal takes it away; the gateway is refused nothing meanwhile (section 39)."""
    send_file(vm, "/run/f42.py", F42_PY)
    send_file(vm, "/run/f42-files.json", json.dumps(F42_RELEASE_FILES))
    _, o = vm.run(f"{PY} -I /run/f42.py '{token}' /run/f42-files.json {F42_APP_ID} {F42_MARKER} {F42_RELEASE} 2>&1 | tail -60; "
                  "rm -f /run/f42.py /run/f42-files.json", 2400)
    c = f42_judge(o)
    seen = lambda k: (re.findall(r"^F42 " + re.escape(k) + r"=(.*?)\s*$", o, re.M) or ["-"])[-1][:200]
    info = " ".join(f"{k}={seen(k)}" for k in ("health", "pre_image", "lan", "proxy_code", "proxy_body", "app.install_detail",
                                               "app.remove_detail"))
    record("F42", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + " " + info + " (health is information)")

# F47 (section 44, alpha item 9): a starter app installs offline from the images the OS image ships.
F47_APP = "memos"
F47_PY = r"""
import datetime, hashlib, json, os, subprocess, sys, time, urllib.error, urllib.request
GW = "http://127.0.0.1:8080"
TOKEN, APP = sys.argv[1], sys.argv[2]
NS = "app-" + APP
DIR = "/usr/lib/onemind/starter-images"
IMAGES = "/data/k3s/agent/images"
def out(k, v): print("F47 %s=%s" % (k, v), flush=True)
def sh(cmd, t=120):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t)
    return p.returncode, (p.stdout or "").strip()
def api(method, path, body=None, timeout=60):
    h = {"Content-Type": "application/json", "Authorization": "Bearer " + TOKEN}
    req = urllib.request.Request(GW + path, method=method, headers=h, data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b"null")
        except Exception: return e.code, None
    except Exception as e:
        return 0, str(e)
def wait(cond, t):
    end = time.time() + t
    while time.time() < end:
        if cond(): return True
        time.sleep(3)
    return cond()
def settle(aid, t):
    end = time.time() + t
    while time.time() < end:
        c, d = api("GET", "/v1/actions/" + aid)
        if c == 200 and d.get("state") in ("succeeded", "failed", "outcome_unknown"): return d["state"], d
        time.sleep(2)
    return "timeout", None
def act(kind):
    exp = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = {"type": kind, "params": {"app_id": APP}, "idempotency_key": "f47-" + kind + "-" + str(int(time.time())), "expires_at": exp}
    c, a = api("POST", "/v1/actions", body)
    out(kind + "_code", c); out(kind + "_state0", (a or {}).get("state") if isinstance(a, dict) else None)
    if c not in (200, 201) or not isinstance(a, dict):
        out(kind + "_detail", json.dumps(a)[:300]); return "not_filed"
    approval = {"plan_sha256": a.get("plan_sha256")}
    c, d = api("POST", "/v1/actions/%s/approve" % a["id"], approval, timeout=420)
    if c == 409 and isinstance(d, dict) and d.get("reason") == "scan_unconfirmed":
        out(kind + "_scan_confirm", "asked")
        c, d = api("POST", "/v1/actions/%s/approve" % a["id"], dict(approval, accept_scan=APP), timeout=420)
    out(kind + "_approve", c)
    if c != 200:
        out(kind + "_detail", json.dumps(d)[:400]); return "approve_%s" % c
    state, d = settle(a["id"], 300)
    if state != "succeeded": out(kind + "_detail", json.dumps((d or {}).get("result"))[:400])
    return state
def pods():
    rc, o = sh("k3s kubectl get pods -n %s -o json" % NS)
    try: items = json.loads(o).get("items", [])
    except Exception: return None
    return [any(c.get("type") == "Ready" and c.get("status") == "True" for c in p.get("status", {}).get("conditions", []))
            for p in items]
def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

try:
    idx = json.load(open(DIR + "/index.json"))
except Exception as e:
    idx = {}; out("index_error", e.__class__.__name__)
arch = sh("dpkg --print-architecture")[1]
images = [i for i in idx.get("images") or [] if isinstance(i, dict)]
out("index_ok", idx.get("version") == 1 and idx.get("arch") == arch and bool(images))
out("lists_app", any(isinstance(x, dict) and x.get("id") == APP for x in idx.get("apps") or []))
files_ok = bool(images)
for i in images:
    p = os.path.join(DIR, str(i.get("file")))
    files_ok = files_ok and os.path.isfile(p) and os.path.getsize(p) == i.get("bytes") and sha(p) == i.get("sha256")
out("files_ok", files_ok)
api_up = wait(lambda: sh("k3s kubectl get --raw /readyz")[1] == "ok", 300)
def loaded():
    links = all(os.path.realpath(os.path.join(IMAGES, "onemind-starter-" + str(i.get("file")))) == os.path.join(DIR, str(i.get("file")))
                for i in images)
    names = set(sh("k3s ctr -n k8s.io images ls -q", 60)[1].split())
    return links and all(i.get("name") in names for i in images)
out("imported", bool(images) and api_up and wait(loaded, 300))
c, plan = api("GET", "/v1/apps/%s/plan?type=app.install" % APP)
p = (plan or {}).get("plan") or {} if isinstance(plan, dict) else {}
out("plan_code", c)
out("plan_offline", c == 200 and (p.get("offline") or {}).get("installs_offline") is True
    and any(isinstance(w, str) and w.startswith("Installs offline") for w in p.get("warnings") or []))
out("install", act("app.install"))
out("pods_ready", wait(lambda: bool(pods()) and all(pods()), 180))
rc, ev = sh("k3s kubectl get events -n %s -o json" % NS)
try: reasons = [e.get("reason") for e in json.loads(ev).get("items", [])]
except Exception: reasons = None
out("events_read", reasons is not None)
out("pulled_nothing", reasons is not None and "Pulling" not in reasons)
out("remove", act("app.remove"))
out("gone", wait(lambda: pods() == [], 120))
"""


def f47_judge(out):
    """F47's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(r"^F47 " + re.escape(k) + r"=(.*?)\s*$", out, re.M) or [""])[-1]
    return {"precondition": g("lists_app") == "True",
            "index_and_files": g("index_ok") == "True" and g("files_ok") == "True",
            "imported": g("imported") == "True",
            "plan_offline": g("plan_offline") == "True",
            "install_requested": g("app.install_code") == "201" and g("app.install_state0") == "awaiting_approval",
            "install_approved": g("app.install_approve") == "200" and g("install") == "succeeded",
            "pods_ready": g("pods_ready") == "True",
            "pulled_nothing": g("events_read") == "True" and g("pulled_nothing") == "True",
            "remove_approved": g("app.remove_code") == "201" and g("app.remove_approve") == "200" and g("remove") == "succeeded",
            "gone": g("gone") == "True"}


def f47(vm, token):
    """A starter app (memos) installs from the images in the OS image with nothing pulled, and an approved removal
    takes it away (section 44)."""
    send_file(vm, "/run/f47.py", F47_PY)
    _, o = vm.run(f"{PY} -I /run/f47.py '{token}' {F47_APP} 2>&1 | tail -60; rm -f /run/f47.py", 2400)
    c = f47_judge(o)
    seen = lambda k: (re.findall(r"^F47 " + re.escape(k) + r"=(.*?)\s*$", o, re.M) or ["-"])[-1][:200]
    info = " ".join(f"{k}={seen(k)}" for k in ("index_error", "plan_code", "app.install_scan_confirm",
                                               "app.install_detail", "app.remove_detail"))
    record("F47", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + " " + info)

# F48 (section 47, replaces section 46's F48): the rescue console's owner terminal (SEC-TERM-01) is off by default, the
# owner turns it on and off at the box, and the owner token alone never opens a shell.
F48_SWITCH = "/data/onemind/rescue/terminal.on"
F48_AUDIT = "/data/onemind/rescue/audit.jsonl"


def f48_script(token):
    curl = ("curl -s -o /dev/null -w '%{http_code}' --cacert /data/onemind/identity/ca.pem "
            "--resolve onemind.local:7443:127.0.0.1")
    url, auth = "https://onemind.local:7443", f"-H 'Authorization: Bearer {token}'"
    return "; ".join([
        f"for i in $(seq 1 30); do c=$({curl} {url}/); [ \"$c\" = 401 ] && break; sleep 2; done; echo UP=$c",
        "echo \"STATUS0=$(onemindd rescue terminal status 2>&1 | head -n 1)\"",
        f"echo OFF_TOKEN=$({curl} {auth} {url}/terminal)",
        "echo \"ENABLE_OUT=$(onemindd rescue terminal enable 2>&1 | tail -n 1)\"; echo ENABLE_RC=${PIPESTATUS[0]}",
        f"echo \"SWITCH=$(stat -c '%F %U %a' {F48_SWITCH} 2>/dev/null)\"",
        "echo \"STATUS1=$(onemindd rescue terminal status 2>&1 | head -n 1)\"",
        f"sleep 1; echo ON_NOTOKEN=$({curl} {url}/terminal)",
        f"echo ON_TOKEN=$({curl} {auth} {url}/terminal)",
        # section 52 (d): the start carries the console's CSRF token from the page, so the refusal is the step-up's
        f"csrf=$(curl -s --cacert /data/onemind/identity/ca.pem --resolve onemind.local:7443:127.0.0.1 {auth} {url}/terminal"
        " | sed -n \"s/.*'X-CSRF-Token':'\\([^']*\\)'.*/\\1/p\" | head -n 1); echo CSRF_LEN=${#csrf}",
        f"echo START=$({curl} {auth} -H \"X-CSRF-Token: $csrf\" -X POST -H 'Content-Type: application/json' -d '{{}}' "
        f"{url}/terminal/sessions)",
        # section 52 (d2): without the CSRF header, refused first
        f"echo START_NOCSRF=$({curl} {auth} -X POST -H 'Content-Type: application/json' -d '{{}}' {url}/terminal/sessions)",
        # (e): a line with both, in any order (canonical JSON sorts keys: "data" comes before "event")
        f"echo AUDIT_SWITCH=$(grep 'terminal.switch' {F48_AUDIT} 2>/dev/null | grep -c '\"enabled\"')",
        f"echo AUDIT_START=$(grep -c 'terminal.start' {F48_AUDIT} 2>/dev/null)",
        f"echo AUDIT_FILE=$(test -f {F48_AUDIT} && echo yes || echo no)",
        "onemindd rescue terminal disable >/dev/null 2>&1; echo DISABLE_RC=$?",
        f"echo SWITCH_GONE=$(test -e {F48_SWITCH} && echo no || echo yes)",
        f"echo OFF_AGAIN=$({curl} {auth} {url}/terminal)",
        "echo ACTIVE=$(systemctl is-active onemind-rescue)",
    ])


def f48_judge(out):
    """F48's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    n = lambda k: int(g(k)) if g(k).isdigit() else -1
    return {"off_by_default": g("STATUS0") == "off" and g("OFF_TOKEN") == "404",
            "enables": g("ENABLE_RC") == "0" and g("ENABLE_OUT") == "terminal enabled"
                       and g("SWITCH") == "regular file root 600" and g("STATUS1").startswith("on"),
            "owner_only": g("ON_NOTOKEN") == "401" and g("ON_TOKEN") == "200",
            "no_shell_on_token": n("CSRF_LEN") > 0 and g("START") in ("401", "503") and g("START_NOCSRF") == "403",
            "audited": g("AUDIT_FILE") == "yes" and n("AUDIT_SWITCH") >= 1 and n("AUDIT_START") == 0,
            "disables": g("DISABLE_RC") == "0" and g("SWITCH_GONE") == "yes" and g("OFF_AGAIN") == "404",
            "console_active": g("ACTIVE") == "active"}


def f48(vm, token):
    """The rescue terminal: off by default, the owner's switch at the box, never a shell on the token alone (section 47)."""
    _, out = vm.run("bash -c " + shlex.quote(f48_script(token)), 240)
    c = f48_judge(out)
    record("F48", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" out={out.strip()[-300:]!r}")

# F49 (section 46, alpha fix-safety): first boot turns the box's voice on when the image ships espeak-ng.
F49_ENV = "/data/onemind/etc/gateway.env"


def f49_judge(out):
    """F49's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    try:
        voice = json.loads(g("VOICE") or "null")
    except ValueError:
        voice = None
    voice = voice if isinstance(voice, dict) else None
    size = g("SIZE")
    if g("BIN") == "yes":
        return {"env_once": g("ANY") == "1" and g("ENV") == "1",
                "voice_on": g("AICODE") == "200" and voice is not None and voice.get("available") is True
                and voice.get("engine") == "espeak-ng",
                "speaks": g("SPEAK") == "200" and g("HEAD") == "RIFF" and size.isdigit() and int(size) > 1000,
                "no_denials": g("DENIED") == "0"}
    return {"binary_known": g("BIN") == "no",
            "no_env_line": g("ANY") == "0",
            "says_no_voice": g("AICODE") == "200" and voice is not None and voice.get("available") is False}


def f49(vm, token):
    """With espeak-ng in the image, gateway.env names it once, GET /v1/ai says the voice is on and the gateway returns
    spoken audio; without it, no line and an honest "no voice" (section 45)."""
    auth = f"-H 'Authorization: Bearer {token}'"
    pyvoice = f"{PY} -I -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps(d.get(\"voice\")))'"
    cmd = [f"echo BIN=$(test -f /usr/bin/espeak-ng -a -x /usr/bin/espeak-ng && echo yes || echo no)",
           f"echo ANY=$(grep -c '^ONEMIND_LEGACY_SPEECH_ENGINE=' {F49_ENV})",
           f"echo ENV=$(grep -cx 'ONEMIND_LEGACY_SPEECH_ENGINE=espeak-ng' {F49_ENV})",
           f"echo AICODE=$(curl -s -o /run/f49-ai.json -w '%{{http_code}}' {auth} {GW}/v1/ai)",
           f"echo \"VOICE=$({pyvoice} < /run/f49-ai.json 2>/dev/null)\"",
           f"echo SPEAK=$(curl -s -o /run/f49.wav -w '%{{http_code}}' -X POST {auth} -H 'Content-Type: application/json' "
           f"-d '{{\"text\": \"OneMind voice check\"}}' {GW}/v1/legacy/speak)",
           "echo HEAD=$(head -c 4 /run/f49.wav 2>/dev/null | tr -cd 'A-Za-z')", "echo SIZE=$(stat -c %s /run/f49.wav 2>/dev/null)",
           "rm -f /run/f49.wav /run/f49-ai.json",
           "echo DENIED=$(journalctl -k -b --no-pager -o cat 2>/dev/null | grep 'apparmor=\"DENIED\"' "
           "| grep 'profile=\"onemind-gateway\"' | grep -c espeak)"]
    _, out = vm.run("; ".join(cmd), 120)
    c = f49_judge(out)
    v = (re.findall(r"^VOICE=(.*?)\s*$", out, re.M) or ["-"])[-1][:200]
    record("F49", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" voice={v}")

# F40 (section 37, #1719): every box has its own name from first boot, and its certificate and settings use it.
F40_NAME = re.compile(r"^onemind-[0-9a-hjkmnp-tv-z]{6}$")
F40_LAN_NETS = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")


def f40_judge(out):
    """F40's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    import ipaddress
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    name = g("HOST")
    sans = {s.strip() for s in g("SAN").split(",") if s.strip()}
    lan = g("LAN")
    try:
        private = any(ipaddress.ip_address(lan) in ipaddress.ip_network(n) for n in F40_LAN_NETS)
    except ValueError:
        private = False
    return {"own_name": bool(F40_NAME.match(name)),
            "saved_name": bool(name) and g("SAVED") == name,
            "gateway_env": bool(name) and g("BOX") == name and g("HUB") == f"https://{name}.local",
            "cert_names_box": bool(name) and f"DNS:{name}.local" in sans,
            "cert_names_lan": (f"IP Address:{lan}" in sans) if private else True}


def f40(vm):
    """The hub's host name is onemind-<6 chars>, saved on /data, in gateway.env, and in the HTTPS certificate."""
    cmd = ["echo HOST=$(hostname)", "echo SAVED=$(cat /data/onemind/etc/hostname 2>/dev/null)",
           "echo BOX=$(sed -n 's/^ONEMIND_NET_BOX_NAME=//p' /data/onemind/etc/gateway.env | tail -1)",
           "echo HUB=$(sed -n 's/^ONEMIND_FABRIC_HUB_URL=//p' /data/onemind/etc/gateway.env | tail -1)",
           "echo LAN=$(cat /data/onemind/etc/lan-addr 2>/dev/null)",
           # Quoted: the names include wildcards (*.onemind.local) the shell must not expand.
           "echo \"SAN=$(openssl x509 -in /data/onemind/gateway/tls/https.crt -noout -ext subjectAltName 2>/dev/null"
           " | tail -n +2 | tr -d ' ' | sed 's/IPAddress:/IP Address:/g')\""]
    _, out = vm.run("; ".join(cmd), 60)
    c = f40_judge(out)
    host = (re.findall(r"^HOST=(.*?)\s*$", out, re.M) or ["?"])[-1]
    record("F40", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" host={host!r}")

# F45 (section 42, Debian-native audit rank 10): the health gate is the unit boot-complete.target requires.
F45_CYCLE = re.compile(r"ordering cycle", re.I)


def f45_judge(out):
    """F45's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    cycles = [l for l in re.findall(r"^CYCLE=(.*)$", out, re.M)
              if F45_CYCLE.search(l) and ("boot-complete.target" in l or "onemind-health-gate.service" in l)]
    return {"required_by": "boot-complete.target" in g("REQBY").split(),
            "ordered_after_gate": "onemind-health-gate.service" in g("AFTER").split(),
            "gate_active": g("GATE") == "active",
            "target_reached": g("START") == "0" and g("TARGET") == "active",
            "no_cycle": g("JOURNAL") == "ok" and not cycles}


def f45(vm):
    """boot-complete.target requires the gate and is ordered after it; once the gate has decided, it starts."""
    cmd = ["echo REQBY=$(systemctl show -p RequiredBy --value onemind-health-gate.service)",
           "echo AFTER=$(systemctl show -p After --value boot-complete.target)",
           "echo GATE=$(systemctl is-active onemind-health-gate.service)",
           "timeout 60 systemctl start boot-complete.target; echo START=$?",
           "echo TARGET=$(systemctl is-active boot-complete.target)",
           # JOURNAL=ok only when journalctl itself worked, so an unreadable journal is never a pass; written o''k so
           # the echoed command line cannot match.
           "j=$(journalctl -b -o cat --no-pager 2>/dev/null) && echo JOURNAL=o''k",
           # 'cyc[l]e': the echoed command line itself never contains the words it looks for.
           "printf '%s\\n' \"$j\" | grep -i 'ordering cyc[l]e' | sed 's/^/CYCLE=/' | head -n 20"]
    _, out = vm.run("; ".join(cmd), 120)
    c = f45_judge(out)
    record("F45", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()))

# F60 and F61 (section 48, OneRadio): the headless ham radio core from Debian is in the image, runs, starts nothing by
# itself, and GET /v1/oneradio reports it with the versions dpkg has. Not applicable (pass) on the Ubuntu CI hedge.
F60_PACKAGES = ("libhamlib-utils", "direwolf", "rtl-sdr", "ax25-tools", "ax25-apps", "soapysdr-tools", "soapysdr-module-rtlsdr")
F60_EXEC = ("/usr/bin/rtl_test", "/usr/bin/rtl_fm", "/usr/sbin/kissattach", "/usr/bin/axlisten", "/usr/bin/rotctl")
F60_DAEMONS = ("direwolf", "rigctld", "rotctld", "rtl_tcp")


def f60_judge(out):
    """F60's verdict from the guest's output (pure, so test/unit can feed it canned text). None: not applicable."""
    g = lambda k: (re.findall(rf"^{re.escape(k)}=(.*?)\s*$", out, re.M) or [""])[-1]
    if g("OSID") == "ubuntu":
        return None
    block = lambda k: "\n".join(re.findall(rf"^{re.escape(k)}\|(.*)$", out, re.M))
    soapy = block("SOAPY")
    return {"installed": all(g(f"PKG_{p}") == "install ok installed" for p in F60_PACKAGES),
            "rigctl": g("RIGCTL_RC") == "0" and "Hamlib 4." in block("RIGCTL"),
            "direwolf": g("DW_RC") not in ("", "124") and "Dire Wolf" in block("DW"),
            "executables": all(g(f"X_{x}") == "yes" for x in F60_EXEC),
            "soapysdr": g("SOAPY_RC") == "0" and "Lib Version" in soapy
            and any("factories" in l.lower() and "rtlsdr" in l for l in soapy.splitlines()),
            "direwolf_masked": g("DW_ENABLED") == "masked",
            "nothing_running": g("PGREP") == "none"}


def f60(vm):
    """The OneRadio core tools are installed from Debian, run, and none of them starts by itself."""
    pre = lambda k: f"sed 's/^/{k}|/'"
    cmd = [". /etc/os-release; echo OSID=$ID",
           *[f"echo PKG_{p}=$(dpkg-query -W -f='${{Status}}' {p} 2>/dev/null)" for p in F60_PACKAGES],
           # o=$(...) keeps the program's own exit code in $? (POSIX), then the output is printed line by line, prefixed.
           f"o=$(rigctl --version 2>&1); echo RIGCTL_RC=$?; printf '%s\\n' \"$o\" | head -n 5 | {pre('RIGCTL')}",
           f"o=$(timeout 10 direwolf -h </dev/null 2>&1); echo DW_RC=$?; printf '%s\\n' \"$o\" | head -n 20 | {pre('DW')}",
           *[f"echo X_{x}=$(test -x {x} && echo yes || echo no)" for x in F60_EXEC],
           f"o=$(timeout 20 SoapySDRUtil --info </dev/null 2>&1); echo SOAPY_RC=$?; printf '%s\\n' \"$o\" | head -n 40 | {pre('SOAPY')}",
           "echo DW_ENABLED=$(systemctl is-enabled direwolf.service 2>/dev/null)",
           # 'none' only when pgrep itself ran and found nothing (exit 1); written no''ne so the echoed line cannot match.
           "found=''; for d in " + " ".join(F60_DAEMONS) + "; do pgrep -x $d >/dev/null; rc=$?; "
           "[ $rc -eq 0 ] && found=\"$found $d\"; [ $rc -gt 1 ] && found=\"$found pgrep-error\"; done; "
           "[ -z \"$found\" ] && echo PGREP=no''ne || echo PGREP=$found"]
    _, out = vm.run("; ".join(cmd), 120)
    c = f60_judge(out)
    if c is None:
        record("F60", True, "not applicable: the Ubuntu CI hedge carries no OneRadio core")
        return
    record("F60", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()))


F61_PY = r"""
import json, subprocess, sys, urllib.error, urllib.request
token, pkgs = sys.argv[1], sys.argv[2].split(",")
req = urllib.request.Request("http://127.0.0.1:8080/v1/oneradio", headers={"Authorization": "Bearer " + token})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        code, body = r.status, json.loads(r.read())
except urllib.error.HTTPError as e:
    code, body = e.code, None
except (OSError, ValueError):
    code, body = None, None
dpkg = {}
for p in pkgs:
    q = subprocess.run(["dpkg-query", "-W", "-f=${Version}", p], capture_output=True, text=True)
    dpkg[p] = q.stdout.strip() if q.returncode == 0 else None
print("F61 " + json.dumps({"code": code, "body": body, "dpkg": dpkg}))
"""


def f61_judge(out, packages=F60_PACKAGES):
    """F61's verdict from the guest's output (pure). None: not applicable (Ubuntu hedge)."""
    if (re.findall(r"^OSID=(.*?)\s*$", out, re.M) or [""])[-1] == "ubuntu":
        return None
    try:
        res = json.loads((re.findall(r"^F61 (\{.*\})\s*$", out, re.M) or ["{}"])[-1])
    except ValueError:
        res = {}
    body, dpkg = res.get("body") if isinstance(res.get("body"), dict) else {}, res.get("dpkg") or {}
    tools = {t.get("package"): t for t in body.get("tools") or [] if isinstance(t, dict)}
    kits = body.get("kits")
    return {"answers": res.get("code") == 200 and body.get("schema") == "onemind.oneradio/v1",
            "tools_match_dpkg": all(p in tools and tools[p].get("present") is True and bool(dpkg.get(p))
                                    and tools[p].get("version") == dpkg.get(p) for p in packages),
            "kits_listed": isinstance(kits, list) and bool(kits)
            and all(isinstance(k, dict) and isinstance(k.get("packages"), list) and k["packages"] for k in kits)}


def f61(vm, token):
    """GET /v1/oneradio reports the OneRadio core from the image's own package list."""
    send_file(vm, "/run/f61.py", F61_PY)
    _, out = vm.run(". /etc/os-release; echo OSID=$ID; "
                    f"{PY} -I /run/f61.py '{token}' {','.join(F60_PACKAGES)} 2>&1 | tail -n 5; rm -f /run/f61.py", 120)
    c = f61_judge(out)
    if c is None:
        record("F61", True, "not applicable: the Ubuntu CI hedge carries no OneRadio core")
        return
    record("F61", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()))

# F15's pseudo-terminal login, run in the guest (section 11): what a getty on tty2 does, with login(1) and PAM.
# The password arrives in the environment (F15_PW) and is never printed; only the parsed results are.
F15_PY = r"""
import os, pty, select, sys, termios, time
pw = os.environ["F15_PW"]
def login(password, shell):
    pid, fd = pty.fork()
    if pid == 0:
        os.execv("/bin/login", ["login", "admin"])
    buf = b""
    def read_until(marks, t):
        nonlocal buf
        end = time.time() + t
        while time.time() < end:
            if any(m in buf for m in marks):
                return True
            r, _, _ = select.select([fd], [], [], 0.5)
            if r:
                try:
                    d = os.read(fd, 4096)
                except OSError:
                    # login(1) calls vhangup() on its terminal when it starts, so the master reads EIO for a moment.
                    # Giving up there sent the password before the prompt (echoed, then lost, and login timed out
                    # after 60 s): F15's intermittent tty2_login or wrong-password failures. Keep waiting instead.
                    time.sleep(0.2)
                    continue
                if not d:
                    return any(m in buf for m in marks)
                buf += d
        return any(m in buf for m in marks)
    def echo_off(t):
        # The master reports the slave's termios (what pexpect's waitnoecho relies on).
        end = time.time() + t
        while time.time() < end:
            try:
                if not termios.tcgetattr(fd)[3] & termios.ECHO:
                    return True
            except termios.error:
                return False
            time.sleep(0.05)
        return False
    def type_password():
        # PAM's conversation (libpam_misc misc_conv read_string) prints "Password: " and only THEN turns echo off
        # with tcsetattr(TCSAFLUSH), which discards any input already typed. A password written the moment the
        # prompt shows can land in that gap and vanish: login then waits for its 60 s timeout and exits, and the
        # shell never comes (battery flake F15 tty2_login=False, runs 47268429206 and 47277397388: F15 took 71 s
        # instead of 11 s). So type only once echo is off, as a person would, and type again once if login has
        # said nothing at all for 15 s (the line was still lost).
        got["echo_off"] = echo_off(15)
        mark = len(buf)
        os.write(fd, password.encode() + b"\n")
        # With echo off nothing of the password comes back; PAM prints a newline once it has read the line, so any
        # output past `mark` means login took it.
        if not output_after(mark, 15):
            got["retyped"] = True
            echo_off(5)
            os.write(fd, password.encode() + b"\n")
    def output_after(mark, t):
        end = time.time() + t
        while len(buf) <= mark and time.time() < end:
            read_until([b"\x00"], 0.5)
            time.sleep(0.05)
        return len(buf) > mark
    got = {"prompt": read_until([b"assword:"], 60), "retyped": False}
    type_password()
    if shell:
        got["shell"] = read_until([b"$ ", b"# "], 60)
        # The shell prompt can show up before the session is ready to read input (login and PAM are still setting up
        # the tty), and a command typed that early can be lost (#1217). Ask again every 6 s until the answer comes;
        # the echoed command line itself says MARK$((1+1)), never MARK2, so only a real answer counts.
        got["who"] = False
        for _ in range(5):
            os.write(fd, b"echo WHO=$(id -un) MARK$((1+1))\n")
            if read_until([b"MARK2"], 6):
                got["who"] = True
                break
        os.write(fd, ("echo SUDOID=$(echo '%s' | sudo -S -p '' id -u) DONE$((2+3))\n" % password).encode())
        got["sudo"] = read_until([b"DONE5"], 60)
        os.write(fd, b"exit\n")
    else:
        got["denied"] = read_until([b"Login incorrect"], 60)
        got["shell"] = b"MARK2" in buf
    text = buf.decode("utf-8", "replace")
    import re
    who = re.search(r"WHO=(\S+) MARK2", text)
    sud = re.search(r"SUDOID=(\S+) DONE5", text)
    try:
        os.kill(pid, 9)
    except OSError:
        pass
    try:
        os.waitpid(pid, 0)
    except OSError:
        pass
    return {"who": who and who.group(1), "sudo": sud and sud.group(1), "denied": b"Login incorrect" in buf,
            "reached_shell": bool(who), "got": got}
good = login(pw, True)
bad = login(pw + "-wrong", False)
print("F15GOT good=%s bad=%s" % (good["got"], bad["got"]))  # which waits were met: where a failed login stopped (#1217)
print("F15LOGIN good_who=%s good_sudo=%s bad_denied=%s bad_shell=%s" % (good["who"], good["sudo"], bad["denied"], bad["reached_shell"]))
"""

F15_SSHO = "-o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=20 -o LogLevel=ERROR"


def f15_judge(out):
    """F15's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    cfg = {k: v for k, v in re.findall(r"^(passwordauthentication|kbdinteractiveauthentication|permitrootlogin|"
                                        r"authenticationmethods|allowusers) (.*?)\s*$", out, re.M)}
    login = re.findall(r"^F15LOGIN good_who=(\S+) good_sudo=(\S+) bad_denied=(\S+) bad_shell=(\S+)\s*$", out, re.M)
    lw, ls, bd, bs = login[-1] if login else ("", "", "", "")
    pkgs = set(g("PKG").split())
    c = {
        "packages": {"openssh-server", "sudo", "libpam-systemd"} <= pkgs,
        "admin_uid1000_bash": re.fullmatch(r"admin:x:1000:\d+:[^:]*:/home/admin:/bin/bash", g("ADMIN")) is not None,
        "no_baked_password": g("SHADOWLINE") == "0" and g("EXTRASH") == "0",
        "no_slot_hostkeys": g("SLOTKEYS0") == "0" and g("SLOTKEYS1") == "0",
        "no_key_sshd_inactive": g("SSH0") != "active" and g("SSH0") != "",
        "no_key_nothing_listens": g("LISTEN0") == "0" and g("NFT0") == "0",
        "key_added": g("ADDRC") == "0",
        "key_starts_sshd": g("SSH1") == "active" and g("LISTEN1") != "" and int(g("LISTEN1") or 0) >= 1,
        "firewall_opens_22": (g("NFT1") or "0").isdigit() and int(g("NFT1")) >= 1,
        "hostkeys_on_data": g("HK") == "/data/onemind/ssh/ssh_host_ed25519_key",
        "key_login": g("KEYLOGIN") == "admin",
        "password_set": g("PWRC") == "0",
        "password_refused": g("PWRC2") not in ("", "0") and "Permission denied (publickey)" in g("PWOUT"),
        "sshd_config": cfg.get("passwordauthentication") == "no" and cfg.get("kbdinteractiveauthentication") == "no"
        and cfg.get("permitrootlogin") == "no" and cfg.get("authenticationmethods") == "publickey"
        and cfg.get("allowusers") == "admin",
        "tty2_enabled": g("TTY2") == "enabled",
        "tty2_login": lw == "admin" and ls == "0",
        "tty2_wrong_password_refused": bd == "True" and bs == "False",
        "kiosk_starts": g("KIOSK") == "active" and g("SESS") != "" and int(g("SESS") or 0) >= 1,
    }
    return c


def f15(vm):
    """The owner shell (section 11): no key and sshd stays down; the first key starts it; key login works, password
    login is refused; a tty2 style login works with the console password; the kiosk still starts."""
    PYL = PY
    parts = []
    _, o = vm.run(
        "echo PKG=$(dpkg-query -W -f='${Package} ' openssh-server sudo libpam-systemd 2>&1); "
        "echo ADMIN=$(getent passwd admin); echo SHADOWLINE=$(grep -c '^admin:' /etc/shadow); "
        "echo EXTRASH=$(cat /var/lib/extrausers/shadow 2>/dev/null | grep -c '^admin:'); "
        "echo SLOTKEYS0=$(ls /etc/ssh/ssh_host_* 2>/dev/null | wc -l); "
        "echo SSH0=$(systemctl is-active ssh.service); "
        "echo LISTEN0=$(ss -ltn 'sport = :22' | grep -c LISTEN); "
        "echo NFT0=$(nft list chain inet onemind_host ssh | grep -c 'dport 22'); true", 120)
    parts.append(o)
    _, o = vm.run(
        "mkdir -p /run/f15 && rm -f /run/f15/k /run/f15/k.pub && ssh-keygen -q -t ed25519 -N '' -f /run/f15/k; "
        "/usr/lib/onemind/onemind-owner key-add /run/f15/k.pub; echo ADDRC=$?; "
        "t0=$SECONDS; while [ \"$(systemctl is-active ssh.service)\" != active ] && [ $((SECONDS - t0)) -lt 60 ]; do sleep 1; done; "
        "echo SSH1=$(systemctl is-active ssh.service); "
        "echo LISTEN1=$(ss -ltn 'sport = :22' | grep -c LISTEN); "
        "echo NFT1=$(nft list chain inet onemind_host ssh | grep -c 'tcp dport 22 accept'); "
        "echo HK=$(ls /data/onemind/ssh/ssh_host_ed25519_key); echo SLOTKEYS1=$(ls /etc/ssh/ssh_host_* 2>/dev/null | wc -l); "
        f"echo KEYLOGIN=$(ssh {F15_SSHO} -i /run/f15/k admin@127.0.0.1 'id -un' 2>&1 | tail -1); true", 240)
    parts.append(o)
    _, o = vm.run(
        "export F15_PW=$(head -c 18 /dev/urandom | base64 | tr -d '/+=\\n'); "
        "printf '%s\\n' \"$F15_PW\" | /usr/lib/onemind/onemind-owner password >/dev/null; echo PWRC=$?; "
        f"R=$(ssh {F15_SSHO} -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive "
        "admin@127.0.0.1 true 2>&1); echo PWRC2=$?; echo PWOUT=$(echo \"$R\" | tail -1); "
        "sshd -T 2>/dev/null | grep -E '^(passwordauthentication|kbdinteractiveauthentication|permitrootlogin|"
        "authenticationmethods|allowusers) '; "
        "echo TTY2=$(systemctl is-enabled getty@tty2.service 2>&1 | head -1); "
        "cat > /run/f15.py <<'PYEOF'\n" + F15_PY + "\nPYEOF\n"
        f"{PYL} -I /run/f15.py; unset F15_PW; rm -f /run/f15.py", 400)
    parts.append(o)
    _, o = vm.run(
        "mkdir -p /data/onemind/kiosk; touch /data/onemind/kiosk/enabled; systemctl start onemind-kiosk-apply.service; "
        "t0=$SECONDS; while [ \"$(systemctl is-active onemind-kiosk.service)\" != active ] && [ $((SECONDS - t0)) -lt 30 ]; do sleep 1; done; "
        "sleep 3; echo KIOSK=$(systemctl is-active onemind-kiosk.service); "
        "echo SESS=$(loginctl list-sessions --no-legend --no-pager | grep -c onemind-kiosk); "
        "journalctl -u onemind-kiosk.service -n 12 --no-pager -o cat | sed 's/^/KLOG /'; "
        "rm -f /data/onemind/kiosk/enabled; systemctl start onemind-kiosk-apply.service; rm -rf /run/f15; true", 180)
    parts.append(o)
    c = f15_judge("\n".join(parts))
    record("F15", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()))
# F16 (CRITERIA-FIRSTBOOT.md section 10): audio and Bluetooth on the boards with a screen.
SCREEN_BOARDS = {"x86_64-efi", "rpi5"}
F16_PKGS = ["pipewire", "pipewire-pulse", "wireplumber", "bluez", "libspa-0.2-bluetooth"]
F16_CONF = "/usr/lib/onemind/bluetooth/main.conf"
# The session user is the image's "onemind" account (uid 961): its user manager is started by hand, as the screen
# session's own user does not exist in every image. Commands run as that user with setpriv, no PAM, nothing written to /etc.
F16_UID = 961
F16_UNIT = f"user@{F16_UID}.service"      # the user manager of uid 961
F16_AS = ("setpriv --reuid=onemind --regid=onemind --clear-groups env XDG_RUNTIME_DIR=/run/user/961 "
          "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/961/bus ")


def f16_pairing_state(vm, token=None):
    """The pairing directory facts, as a dict of booleans plus the marker token read back. With a token, write it first."""
    write = (f"printf %s {token} > /var/lib/bluetooth/f16-marker; sync; " if token else "")
    _, out = vm.run(write +
        'echo MNT=$(findmnt -no FSROOT /var/lib/bluetooth 2>/dev/null | head -1); '
        'echo MNTFS=$(findmnt -no SOURCE /var/lib/bluetooth 2>/dev/null | head -1 | sed "s/\\[.*//"); '
        'echo DATAFS=$(findmnt -no SOURCE /data 2>/dev/null | head -1 | sed "s/\\[.*//"); '
        'echo DROOT=$(findmnt -no FSROOT /data 2>/dev/null | head -1); '
        'echo MARK=$(cat /var/lib/bluetooth/f16-marker 2>/dev/null); '
        'echo DMARK=$(cat /data/state/var-lib-bluetooth/f16-marker 2>/dev/null); '
        'echo BTACTIVE=$(systemctl is-active bluetooth.service 2>&1 | head -1)', 60)
    g = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or ["?"])[-1]
    # FSROOT of /data is "/" on ext4 and "/@" on the btrfs layout (#152, @ is the default subvolume), so the bind's
    # root is compared with where /data itself starts, not with a fixed path.
    droot = g("DROOT").rstrip("/") if g("DROOT") != "?" else None
    return {"bind_of_data_dir": droot is not None and g("MNT") == droot + "/state/var-lib-bluetooth" and g("MNTFS") == g("DATAFS") != "?",
            "marker": g("MARK"), "marker_on_data": g("DMARK") == g("MARK") != "",
            "bluetooth_active": g("BTACTIVE") == "active"}


def f16(vm, board):
    """Step 3: PipeWire and BlueZ run on a screen board; the pairing directory is on /data; a no-screen board has neither."""
    if board not in SCREEN_BOARDS:
        _, out = vm.run("dpkg-query -W -f='${Package} ${Status}\\n' pipewire wireplumber bluez 2>/dev/null | grep -c 'install ok installed'; "
                        "echo MOUNT_RC=$(mountpoint -q /var/lib/bluetooth; echo $?); "
                        "echo BTENABLED=$(systemctl is-enabled bluetooth.service 2>&1 | head -1)", 60)
        installed = (re.findall(r"^(\d+)\s*$", out, re.M) or ["?"])[0]
        g = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or ["?"])[-1]
        c = {"none_installed": installed == "0", "not_a_mount": g("MOUNT_RC") == "1", "bluetooth_not_enabled": g("BTENABLED") != "enabled"}
        record("F16", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" board={board}")
        return None
    token = os.urandom(16).hex()
    _, out = vm.run(
        "for p in " + " ".join(F16_PKGS) + "; do dpkg-query -W -f='PKG ${Package} ${Status}\\n' $p 2>&1; done; "
        "echo GLOBAL=$(systemctl --global is-enabled pipewire.socket pipewire-pulse.socket wireplumber.service 2>&1 | tr '\\n' ',' ); "
        "echo BTENABLED=$(systemctl is-enabled bluetooth.service 2>&1 | head -1); "
        "echo BTCMD=$(tr '\\0' ' ' < /proc/$(systemctl show -p MainPID --value bluetooth.service)/cmdline 2>/dev/null | grep -a bluetoothd); "
        "busctl --system status org.bluez >/dev/null 2>&1; echo BUS_RC=$?; "
        f"grep -qE '^AutoEnable *= *false' {F16_CONF}; echo AUTO_RC=$?; "
        f"grep -qE '^AlwaysPairable *= *false' {F16_CONF}; echo ALWAYS_RC=$?; "
        f"grep -qE '^DiscoverableTimeout *= *[1-9]' {F16_CONF}; echo DISC_RC=$?; "
        f"grep -qE '^PairableTimeout *= *[1-9]' {F16_CONF}; echo PAIR_RC=$?; "
        "grep -qE '^ *AutoEnable *= *true' /etc/bluetooth/main.conf; echo ETCAUTO_RC=$?; "
        "echo ADAPTERS=$(timeout 15 bluetoothctl list 2>/dev/null | grep -c '^Controller')", 90)
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or ["?"])[-1]
    pkgs = re.findall(r"^PKG (\S+) install ok installed", out, re.M)
    st = f16_pairing_state(vm, token)
    # The session user's manager, started by hand; the three daemons come up through the image's own user units.
    _, out2 = vm.run(
        f"systemctl start {F16_UNIT}; "
        f"{F16_AS}systemctl --user start pipewire.socket pipewire-pulse.socket; "
        f"{F16_AS}systemctl --user start wireplumber.service pipewire-pulse.service; "
        "t0=$SECONDS; while [ $((SECONDS - t0)) -lt 90 ]; do "
        f"a=$({F16_AS}systemctl --user is-active pipewire.service pipewire-pulse.service wireplumber.service 2>&1 | tr '\\n' ' '); "
        f"s=$({F16_AS}pactl list short sinks 2>&1); "
        "[ \"$a\" = 'active active active ' ] && echo \"$s\" | grep -q onemind-stream-sink && break; sleep 2; done; "
        "echo DAEMONS=$a; echo SINKS=$(echo \"$s\" | tr '\\n' ';'); "
        f"{F16_AS}pactl info 2>&1 | grep -E '^Server Name' ; "
        f"systemctl stop {F16_UNIT}; echo DONE=1", 200)
    g2 = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out2, re.M) or ["?"])[-1]
    c = {"packages": sorted(pkgs) == sorted(F16_PKGS),
         "user_units_enabled": g("GLOBAL") == "enabled,enabled,enabled,",
         "bluetooth_enabled": g("BTENABLED") == "enabled", "bluetooth_active": st["bluetooth_active"],
         "bluetoothd_config": f"-f {F16_CONF}" in g("BTCMD"), "dbus_org_bluez": g("BUS_RC") == "0",
         "no_adapter_in_vm": g("ADAPTERS") == "0",
         "adapter_off_by_default": g("AUTO_RC") == "0" and g("ETCAUTO_RC") == "1",
         "pairing_needs_agent": g("ALWAYS_RC") == "0", "timeouts": g("DISC_RC") == "0" and g("PAIR_RC") == "0",
         "pairing_dir_on_data": st["bind_of_data_dir"] and st["marker_on_data"] and st["marker"] == token,
         "audio_daemons_active": g2("DAEMONS") == "active active active",
         "virtual_sink": "onemind-stream-sink" in g2("SINKS")}
    if not all(c.values()):
        vm.run("systemctl status bluetooth.service var-lib-bluetooth.mount --no-pager 2>&1 | head -40; "
               "journalctl -u bluetooth.service -u var-lib-bluetooth.mount -b --no-pager 2>&1 | tail -25; "
               "findmnt /var/lib/bluetooth; ls -la /var/lib/bluetooth /data/state | head -30", 60)
    record("F16", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" adapters={g('ADAPTERS')}(none expected in QEMU) daemons={g2('DAEMONS')!r} sinks={g2('SINKS')[:120]!r} btcmd={g('BTCMD')[:100]!r}")
    return token


# F34 (CRITERIA-FIRSTBOOT.md section 27): the box's own monitor shows the OneMind desktop by default (kiosk on).
F34_NO_MONITOR = "kiosk: no monitor is connected; showing the text screen until one is"
F34_FACTS = (
    "echo PKGS=$(dpkg-query -W -f='${Package}:${Status} ' cage chromium 2>/dev/null | grep -o '[a-z]*:install ok installed' | cut -d: -f1 | sort | tr '\\n' ' '); "
    "echo BINS=$(test -x /usr/bin/cage && test -x /usr/bin/chromium && echo yes || echo no); "
    "echo FLAG=$(test -e /data/onemind/kiosk/enabled && echo yes || echo no); "
    "echo DIROWNER=$(stat -c %U /data/onemind/kiosk 2>/dev/null); "
    "echo MARKER=$(test -e /data/onemind/firstboot/kiosk-default && echo yes || echo no); "
    "echo KIOSK=$(systemctl is-active onemind-kiosk.service 2>&1 | head -1); "
    "echo SCREEN=$(systemctl is-active onemind-screen.service 2>&1 | head -1); "
    "echo TEXTPROC=$(pgrep -u onemind-kiosk -f onemind_screen.py </dev/null 2>/dev/null | wc -l); "  # section 28: it runs in the kiosk's login-session scope
    "echo CHROMIUM=$(pgrep -x chromium 2>/dev/null | wc -l); "
    "journalctl -b --no-pager -o cat _SYSTEMD_UNIT=onemind-kiosk.service + SYSLOG_IDENTIFIER=onemind-kiosk 2>/dev/null"
    " | sed 's/^/KLOG /'; true")  # section 29: by unit or by the kiosk's identifier (its session scope)


def f34_judge(out, board, after_reboot=False):
    """F34's or F34r's verdict from the guest's output (pure, so test/unit can feed it canned text)."""
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    klog = "\n".join(re.findall(r"^KLOG (.*)$", out, re.M))
    pkgs = set(g("PKGS").split())
    if after_reboot:
        return {"owner_off_kept": g("FLAG") == "no", "text_screen_active": g("SCREEN") == "active",
                "kiosk_not_active": g("KIOSK") != "active" and g("KIOSK") != ""}
    if board not in SCREEN_BOARDS:
        return {"no_kiosk_packages": not ({"cage", "chromium"} & pkgs),
                "no_flag": g("FLAG") == "no", "text_screen_active": g("SCREEN") == "active"}
    return {"image_packages": {"cage", "chromium"} <= pkgs and g("BINS") == "yes",
            "default_on": g("FLAG") == "yes" and g("DIROWNER") == "onemind" and g("MARKER") == "yes",
            "kiosk_active": g("KIOSK") == "active", "text_unit_skipped": g("SCREEN") not in ("active", ""),
            "no_monitor_fallback": F34_NO_MONITOR in klog and (g("TEXTPROC") or "0").isdigit() and int(g("TEXTPROC") or 0) >= 1
            and g("CHROMIUM") == "0",
            "nothing_secret": re.search(r"\b[0-9a-f]{64}\b", klog) is None and "ONEMIND OWNER TOKEN" not in klog}


def f34(vm, board, tid="F34", after_reboot=False):
    """Kiosk on by default on a screen board, the text screen inside it with no monitor; none on a no-screen board.
    F34r: after the reboot, the owner's "off" (F15 removed the flag) is kept."""
    # Give the kiosk unit a moment after boot: it starts after first boot and waits on nothing else here.
    _, out = vm.run("t0=$SECONDS; while [ $((SECONDS - t0)) -lt 60 ] && ! systemctl -q is-active onemind-kiosk.service "
                    "&& ! systemctl -q is-active onemind-screen.service; do sleep 2; done; sleep 5; " + F34_FACTS, 120)
    c = f34_judge(out, board, after_reboot)
    detail = " ".join(f"{k}={v}" for k, v in c.items()) + f" board={board}"
    if not all(c.values()):
        # Diagnostic only (no criterion changes): the raw facts, so a failure says which one is false.
        g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
        klog = re.findall(r"^KLOG (.*)$", out, re.M)
        detail += (f" | KIOSK={g('KIOSK')!r} SCREEN={g('SCREEN')!r} TEXTPROC={g('TEXTPROC')!r} CHROMIUM={g('CHROMIUM')!r}"
                   f" no_monitor_line={F34_NO_MONITOR in chr(10).join(klog)} klog_lines={len(klog)}" + (f" klog_tail={klog[-6:]!r}" if c.get("nothing_secret") else ""))
    record(tid, all(c.values()), detail)


def f16_after(vm, tid, token):
    """F16r / F16u: the same pairing directory and marker after a reboot or an A/B update."""
    st = f16_pairing_state(vm)
    c = {"bind_of_data_dir": st["bind_of_data_dir"], "marker_kept": st["marker"] == token and st["marker_on_data"],
         "bluetooth_active": st["bluetooth_active"]}
    record(tid, all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()))

def f14(vm):
    """CLI polish (#882): onemind completion and man pages are installed and work (CRITERIA-FIRSTBOOT.md section 10)."""
    _, out = vm.run(
        'B=/usr/share/bash-completion/completions/onemind; test -s $B; echo BASHFILE_RC=$?; '
        'test -s /usr/share/zsh/vendor-completions/_onemind; echo ZSH_RC=$?; '
        'test -s /usr/share/fish/vendor_completions.d/onemind.fish; echo FISH_RC=$?; '
        'bash -c ". /usr/share/bash-completion/bash_completion; . $B; complete -p onemind" 2>&1 | head -2; '
        'echo COMPLETE_FN=$(bash -c ". /usr/share/bash-completion/bash_completion; . $B; complete -p onemind" 2>/dev/null | grep -c "_onemind"); '
        'onemind __complete ap > /tmp/f14.c 2>&1; echo CAND_RC=$?; echo CAND_APPS=$(grep -c "^apps" /tmp/f14.c); '
        'echo MANW1=$(man -w onemind 2>&1 | head -1); echo MANW2=$(man -w onemind-apps 2>&1 | head -1); '
        'MANPAGER=cat MANWIDTH=80 man onemind > /tmp/f14.m 2>&1; echo MAN_RC=$?; '
        'echo MAN_NAME=$(grep -ci onemind /tmp/f14.m); echo MAN_SYN=$(grep -c "SYNOPSIS" /tmp/f14.m); rm -f /tmp/f14.c /tmp/f14.m', 120)
    get = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or ["?"])[-1]
    c = {"bash_file": get("BASHFILE_RC") == "0", "zsh_file": get("ZSH_RC") == "0", "fish_file": get("FISH_RC") == "0",
         "complete_registered": get("COMPLETE_FN") not in ("0", "?"),
         "cobra_candidates": get("CAND_RC") == "0" and get("CAND_APPS") not in ("0", "?"),
         "man_w_root": get("MANW1").startswith("/usr/share/man/man1/"),
         "man_w_sub": get("MANW2").startswith("/usr/share/man/man1/"),
         "man_renders": get("MAN_RC") == "0" and get("MAN_NAME") not in ("0", "?") and get("MAN_SYN") not in ("0", "?")}
    record("F14", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" manw={get('MANW1')!r}")

def f17(vm):
    """Verify the clock provider, locale, and Debian's local DNS and mail tools (sections 12 and 30)."""
    _, out = vm.run("if [ -x /usr/sbin/chronyd ]; then CLOCK=chrony.service; else CLOCK=systemd-timesyncd.service; fi; "
                    "echo CLOCK=$CLOCK; echo ENABLED=$(systemctl is-enabled $CLOCK 2>&1 | head -1); "
                    "echo ACTIVE=$(systemctl is-active $CLOCK 2>&1 | head -1); "
                    "echo ZONE=$(test -r /usr/share/zoneinfo/UTC && echo ok || echo missing); "
                    "echo LOCALE=$(grep -v '^#' /etc/locale.conf 2>/dev/null | head -1); "
                    "for i in $(seq 1 30); do [ \"$(timedatectl show -p NTPSynchronized --value 2>/dev/null)\" = yes ] && break; sleep 2; done; "
                    "echo SYNC=$(timedatectl show -p NTPSynchronized --value 2>&1 | head -1); "
                    "if [ \"$CLOCK\" = chrony.service ]; then "
                    "SOURCES=$(chronyc -n -c sources) && echo SOURCES_OK=yes; "
                    "echo REACH=$(printf '%s\\n' \"$SOURCES\" | awk -F, 'NF>=7 && $6+0 {print \"yes\"; exit}'); "
                    "echo DNS_ACTIVE=$(systemctl is-active unbound.service); "
                    "ss -Hlnu 'sport = :53' | grep -Fq '127.0.0.1:53' && echo DNS_LOOPBACK=yes; "
                    "resolvectl dns | grep -q '^Global: 127\\.0\\.0\\.1$' && echo DNS_SELECTED=yes; "
                    "command -v msmtp >/dev/null && echo MAIL=yes; "
                    "else echo SERVER=$(timedatectl timesync-status 2>/dev/null | sed -n 's/^ *Server: *//p' | head -1); fi", 200)
    get = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    sync = get("SYNC")
    c = {"clock_enabled": get("ENABLED") == "enabled", "clock_active": get("ACTIVE") == "active",
         "tzdata": get("ZONE") == "ok", "lang_c_utf8": get("LOCALE") == "LANG=C.UTF-8"}
    if get("CLOCK") == "chrony.service":
        c.update(sources_readable=get("SOURCES_OK") == "yes", dns_active=get("DNS_ACTIVE") == "active",
                 dns_loopback=get("DNS_LOOPBACK") == "yes", dns_selected=get("DNS_SELECTED") == "yes",
                 msmtp=get("MAIL") == "yes")
        reached = get("REACH") == "yes"
    else:
        server = get("SERVER")
        reached = bool(server and not server.startswith("n/a"))
    c["synchronised_if_reachable"] = sync == "yes" or not reached
    record("F17", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" provider={get('CLOCK')} NTPSynchronized={sync} ntp_source_reached={reached}")

HOSTSOCK = "curl -s --max-time 10 --unix-socket /run/onemind/host.sock"


def zone_probe(vm):
    """What the box says its zone is now: the symlink's target, the UTC offset, the host's own GET /v1/time, and the
    name in /etc/timezone (its lines joined with "|", so a second line shows; section 69)."""
    _, out = vm.run("echo LINK=$(readlink -f /etc/localtime); echo OFFSET=$(date +%z); "
                    "echo NAME=$(tr '\\n' '|' < /etc/timezone); "
                    f"echo TIME=$({HOSTSOCK} http://host/v1/time | tr -d '\\n')", 60)
    get = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    try:
        host_zone = json.loads(get("TIME")).get("zone")
    except ValueError:
        host_zone = None
    return get("LINK"), get("OFFSET"), host_zone, get("NAME")


def f18(vm):
    """The host applies a time zone now: the symlink on /data is swapped, the offset changes, an unknown zone is refused
    (section 13), and /etc/timezone names the zone (section 69)."""
    before = zone_probe(vm)
    # The host answers in milliseconds on a quiet box, but the R530 runner's guest stalls for many seconds at a time
    # (#2307: the zone was applied while curl's 10 s limit and a 30 s poll had already given up). 60 s for the POST,
    # then polls for up to 120 s (a deadline, so slow polls cannot outrun vm.run's limit); the checks are unchanged.
    _, out = vm.run(
        f"{HOSTSOCK.replace('--max-time 10', '--max-time 60')} -o /dev/null -w 'POST=%{{http_code}}\\n' -X POST http://host/v1/operations "
        "-d '{\"action_id\":\"f14-tz\",\"kind\":\"set-timezone\",\"zone\":\"Pacific/Auckland\"}'; "
        "end=$(($(date +%s) + 120)); while [ \"$(date +%s)\" -lt \"$end\" ]; do "
        f"S=$({HOSTSOCK} http://host/v1/operations/f14-tz | sed -n 's/.*\"state\":\"\\([a-z_]*\\)\".*/\\1/p'); "
        "[ \"$S\" = succeeded ] || [ \"$S\" = failed ] && break; sleep 1; done; echo STATE=$S; "
        f"{HOSTSOCK} -w '\\nBAD=%{{http_code}}\\n' -X POST http://host/v1/operations "
        "-d '{\"action_id\":\"f14-bad\",\"kind\":\"set-timezone\",\"zone\":\"Mars/Olympus\"}'", 420)
    get = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    after = zone_probe(vm)
    c = {"started_utc": before[0].startswith("/usr/share/zoneinfo/") and before[2] == "UTC",
         "accepted": get("POST") in ("200", "202"), "succeeded": get("STATE") == "succeeded",
         "link_auckland": after[0].endswith("zoneinfo/Pacific/Auckland"), "offset_plus_1300": after[1] == "+1300",
         "host_reports_zone": after[2] == "Pacific/Auckland",
         "unknown_refused": get("BAD") == "409" and "unknown_zone" in out,
         "name_started_utc": before[3] == "UTC|", "name_auckland": after[3] == "Pacific/Auckland|"}
    vm.run("rm -f /data/state/timezone")   # a box from before WO-86 has no name: F19's start must write it (section 69)
    record("F18", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" before={before} after={after} post={get('POST')!r} state={get('STATE')!r}")


def f19(vm):
    """The zone survives the reboot (section 13), and the start wrote its name from the link (section 69)."""
    link, offset, host_zone, name = zone_probe(vm)
    c = {"link_auckland": link.endswith("zoneinfo/Pacific/Auckland"), "offset_plus_1300": offset == "+1300",
         "host_reports_zone": host_zone == "Pacific/Auckland", "name_auckland": name == "Pacific/Auckland|"}
    record("F19", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" link={link} offset={offset} host_zone={host_zone} name={name!r}")

# F20's helper, run in the guest (section 14): file a restart, approve it, and read the ledger after the reboot.
F20_PY = r"""
import json, sys, time, urllib.error, urllib.request
phase, token = sys.argv[1], sys.argv[2]
def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("http://127.0.0.1:8080" + path, data=data, method=method,
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, None
    except (OSError, ValueError):
        return None, None
boot = lambda: open("/proc/sys/kernel/random/boot_id").read().strip()
if phase == "file":
    b0 = boot()
    code, a = call("POST", "/v1/system/actions", {"type": "system.restart", "reason": "F20", "idempotency_key": "f20"})
    time.sleep(10)
    json.dump({"id": (a or {}).get("id"), "boot": b0}, open("/data/onemind/f20-state", "w"))
    print("RESULT file " + json.dumps({"code": code, "state": (a or {}).get("state"), "id": (a or {}).get("id"),
                                       "same_boot": boot() == b0, "boot": b0}))
elif phase == "approve":
    st = json.load(open("/data/onemind/f20-state"))
    # An approval names the plan the owner read (G-03): read the filed action, send its plan_sha256.
    _, filed = call("GET", "/v1/actions/" + st["id"])
    code, _ = call("POST", "/v1/actions/" + st["id"] + "/approve", {"plan_sha256": (filed or {}).get("plan_sha256")})
    json.dump({**st, "approve": code}, open("/data/onemind/f20-state", "w"))
    time.sleep(600)
else:
    st = json.load(open("/data/onemind/f20-state"))
    t0, state = time.time(), None
    while time.time() - t0 < 120:
        code, a = call("GET", "/v1/actions/" + st["id"])
        state = (a or {}).get("state")
        if state in ("succeeded", "failed", "outcome_unknown"):
            break
        time.sleep(3)
    print("RESULT after " + json.dumps({"state": state, "approve": st.get("approve"), "was_boot": st["boot"], "boot": boot()}))
"""


def f20(vm, token):
    """An approved restart reboots the box, and the ledger action ends succeeded (section 14)."""
    _, out = vm.run("cat > /run/f20.py <<'PYEOF'\n" + F20_PY + "\nPYEOF\n" + f"{PY} -I /run/f20.py file '{token}'", 120)
    filed = json.loads((re.findall(r"^RESULT file (\{.*\})\s*$", out, re.M) or ["{}"])[-1])
    seg = vm.here()
    vm.send(f"{PY} -I /run/f20.py approve '{token}'")
    al = vm.expect(ALREADY, 900).group(0)
    g = vm.wait_gate(); vm.shell_ready()
    new_toks = TOKEN.findall(vm.since(seg))
    hz = http_code(vm, f"{GW}/healthz", timeout=900)
    if hz != "200":
        diagnose(vm, f"healthz={hz} after the approved restart")
    _, out = vm.run("cat > /run/f20.py <<'PYEOF'\n" + F20_PY + "\nPYEOF\n" + f"{PY} -I /run/f20.py after '{token}'; rm -f /run/f20.py /data/onemind/f20-state", 240)
    after = json.loads((re.findall(r"^RESULT after (\{.*\})\s*$", out, re.M) or ["{}"])[-1])
    c = {"filed": filed.get("code") == 202 and filed.get("state") == "awaiting_approval" and bool(filed.get("id")),
         "nothing_before_approval": filed.get("same_boot") is True,
         "approved_200": after.get("approve") == 200,
         "rebooted": bool(after.get("boot")) and after.get("boot") != after.get("was_boot") == filed.get("boot"),
         "no_new_token": not new_toks, "healthz": hz == "200", "succeeded": after.get("state") == "succeeded"}
    record("F20", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" '{al[:60]}' gate={g} ledger={after.get('state')}")

NEW_NAME = "omtest-new"


def f21(vm):
    """P-05: a set-hostname request to the host helper renames the running system and avahi answers <name>.local."""
    sock = "curl -s --unix-socket /run/onemind/host.sock -w ' CODE=%{http_code}'"
    post = lambda body: f"{sock} -X POST -H 'Content-Type: application/json' -d '{body}' http://host/v1/operations"
    good = json.dumps({"action_id": "f21-rename", "kind": "set-hostname", "hostname": NEW_NAME})
    bad = json.dumps({"action_id": "f21-bad", "kind": "set-hostname", "hostname": "Bad Name"})
    _, out = vm.run(f"echo POST=$({post(good)}); "
                    f"for i in $(seq 1 30); do s=$({sock} http://host/v1/operations/f21-rename | grep -o '\"state\":\"[a-z_]*\"'); "
                    "case \"$s\" in *succeeded*|*failed*) break;; esac; sleep 2; done; echo STATE=$s; "
                    "echo HOST=$(cat /proc/sys/kernel/hostname); echo FILE=$(cat /data/onemind/etc/hostname); "
                    "echo HOSTS=$(grep '^127.0.1.1' /etc/hosts | tr -s ' \\t' ' '); "
                    f"echo STATUS=$({sock} http://host/v1/status | grep -o '\"hostname\":\"[^\"]*\"'); "
                    f"for i in $(seq 1 30); do r=$(avahi-resolve -n {NEW_NAME}.local 2>/dev/null); [ -n \"$r\" ] && break; sleep 2; done; echo MDNS=$r; "
                    f"echo BAD=$({post(bad)}); echo AFTER=$(cat /proc/sys/kernel/hostname)", 400)
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    c = {"accepted": g("POST").endswith(("CODE=202", "CODE=200")), "succeeded": "succeeded" in g("STATE"),
         "running_name": g("HOST") == NEW_NAME, "saved_on_data": g("FILE") == NEW_NAME,
         "hosts_line": g("HOSTS") == f"127.0.1.1 {NEW_NAME}", "status_name": g("STATUS") == f'"hostname":"{NEW_NAME}"',
         "mdns_answers": g("MDNS").startswith(f"{NEW_NAME}.local"), "bad_name_400": g("BAD").endswith("CODE=400"),
         "name_kept": g("AFTER") == NEW_NAME}
    record("F21", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" out={out.strip()[-400:]!r}")


def f22(vm):
    """P-05: the new name is still the box's name after a reboot, and avahi still answers it."""
    _, out = vm.run(f"for i in $(seq 1 60); do r=$(avahi-resolve -n {NEW_NAME}.local 2>/dev/null); [ -n \"$r\" ] && break; sleep 2; done; "
                    "echo HOST=$(cat /proc/sys/kernel/hostname); echo FILE=$(cat /data/onemind/etc/hostname); echo MDNS=$r", 300)
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    c = {"running_name": g("HOST") == NEW_NAME, "saved_on_data": g("FILE") == NEW_NAME, "mdns_answers": g("MDNS").startswith(f"{NEW_NAME}.local")}
    record("F22", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" out={out.strip()[-300:]!r}")


# F23's script, run in the guest with the gateway's Python (section 16): the owner's SSH keys and switch through the
# real chain (gateway API, owner approval, host service, onemind-ssh-apply.service, sshd). Keys are made here for
# this test only. It prints "F23 NAME=value" lines; f23_judge reads them. No token or private key is printed.
F23_PY = r"""
import json, os, subprocess, sys, time, urllib.error, urllib.request
GW = "http://127.0.0.1:8080"
TOKEN = sys.argv[1]
SSHO = "-o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=20 -o LogLevel=ERROR"
def out(k, v): print("F23 %s=%s" % (k, v), flush=True)
def api(method, path, body=None, token=TOKEN):
    h = {"Content-Type": "application/json"}
    if token: h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(GW + path, method=method, headers=h, data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=150) as r: return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b"null")
        except Exception: return e.code, None
def sh(cmd, t=150):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=t)
    return p.returncode, (p.stdout + p.stderr).strip()
def login(key):
    rc, o = sh("ssh %s -i %s admin@127.0.0.1 'id -un' 2>&1" % (SSHO, key))
    return rc, (o.splitlines() or [""])[-1]
def active(): return sh("systemctl is-active ssh.service")[1]
def listening(): return int(sh("ss -ltn 'sport = :22' | grep -c LISTEN")[1] or 0)
def wait(cond, t=60):
    end = time.time() + t
    while time.time() < end:
        if cond(): return True
        time.sleep(1)
    return cond()
def settle(a):
    end = time.time() + 120
    while time.time() < end:
        c, d = api("GET", "/v1/actions/" + a["id"])
        if c == 200 and d["state"] in ("succeeded", "failed", "outcome_unknown"): return d["state"]
        time.sleep(1)
    return "timeout"
def approve(a):
    # An approval names the plan the owner read (G-03): send the fingerprint the filed action carries.
    c, d = api("POST", "/v1/actions/%s/approve" % a["id"], {"plan_sha256": (a or {}).get("plan_sha256")})
    return settle(a) if c == 200 else "approve_%s" % c
def fp(pub): return sh("ssh-keygen -l -f %s | cut -d' ' -f2" % pub)[1]

sh("rm -rf /run/f20 && mkdir -p /run/f20 && ssh-keygen -q -t ed25519 -N '' -f /run/f20/k1 && ssh-keygen -q -t ed25519 -N '' -C second -f /run/f20/k2")
K1, K2 = "/run/f20/k1", "/run/f20/k2"
out("noauth", api("GET", "/v1/ssh", token="")[0])
c, v = api("GET", "/v1/ssh"); s = (v or {}).get("service", {})
out("get", c); out("available", s.get("available")); out("password_login", s.get("password_login")); out("port", s.get("port")); out("user", s.get("user"))

c, a = api("POST", "/v1/ssh/keys", {"public_key": open(K1 + ".pub").read().strip()})
out("b_code", c); out("b_state", (a or {}).get("state")); out("b_type", (a or {}).get("type"))
out("b_pre_login", login(K1)[1])
out("c_state", approve(a))
wait(lambda: active() == "active" and listening() >= 1)
out("c_login", login(K1)[1])
c, ks = api("GET", "/v1/ssh/keys")
out("c_listed", fp(K1 + ".pub") in [k["fingerprint"] for k in (ks or {}).get("keys", [])])

c, a2 = api("POST", "/v1/ssh/keys", {"public_key": open(K2 + ".pub").read().strip()})
out("d_add_code", c); out("d_add_state", approve(a2)); out("d_k2_login", login(K2)[1])
c, ks = api("GET", "/v1/ssh/keys")
kid = [k["id"] for k in (ks or {}).get("keys", []) if k["fingerprint"] == fp(K2 + ".pub")]
c, d = api("DELETE", "/v1/ssh/keys/" + (kid[0] if kid else "missing"))
out("d_del_code", c); out("d_del_state0", (d or {}).get("state")); out("d_k2_before_approval", login(K2)[1])
out("d_del_state", approve(d) if c == 202 else "none")
rc, o = sh("ssh %s -i %s admin@127.0.0.1 'id -un' 2>&1" % (SSHO, K2))
out("d_k2_after_rc", rc); out("d_k2_after_denied", "Permission denied (publickey)" in o)
out("d_k1_still", login(K1)[1])
c, ks = api("GET", "/v1/ssh/keys")
fps = [k["fingerprint"] for k in (ks or {}).get("keys", [])]
out("d_k2_listed", fp(K2 + ".pub") in fps); out("d_k1_listed", fp(K1 + ".pub") in fps)

def limit_ok():
    # Both limit rules (IPv4 and IPv6) are in the chain and come before the accept rule.
    lines = sh("nft list chain inet onemind_host ssh")[1].splitlines()
    lim = [i for i, l in enumerate(lines) if "dport 22" in l and "limit rate over 6/minute" in l]
    acc = [i for i, l in enumerate(lines) if l.strip().startswith("tcp dport 22 accept")]
    return len(lim) == 2 and bool(acc) and max(lim) < acc[0]
out("e_limit_first", limit_ok())

c, a = api("PUT", "/v1/ssh", {"enabled": False})
out("f_code", c); out("f_state0", (a or {}).get("state")); out("f_listen_before", listening())
out("f_state", approve(a))
wait(lambda: listening() == 0 and active() != "active")
out("f_active", active()); out("f_listen", listening())
out("f_nft", sh("nft list chain inet onemind_host ssh | grep -c 'dport 22'")[1])
out("f_flag", os.path.exists("/data/onemind/ssh/disabled")); out("f_login_rc", login(K1)[0])
sh("systemctl start ssh.service; sleep 2"); out("f_restart_active", active())

c, a = api("PUT", "/v1/ssh", {"enabled": True})
out("g_state", approve(a))
wait(lambda: active() == "active" and listening() >= 1)
out("g_active", active()); out("g_listen", listening()); out("g_flag", os.path.exists("/data/onemind/ssh/disabled")); out("g_login", login(K1)[1])
# (e) again after SSH went off and on (the second start of ssh.service), and after a firewall restart (host.nft reloads,
# the ssh chain empties, sshd restarts with it). The limit must come back each time (section 17 amendment).
out("e_limit_after_on", limit_ok())
sh("systemctl restart onemind-firewall.service")
wait(lambda: active() == "active" and listening() >= 1 and limit_ok())
out("e_limit_after_fw", limit_ok()); out("e_fw_login", login(K1)[1])

before = len(api("GET", "/v1/actions")[1] or [])
c, _ = api("POST", "/v1/ssh/keys", {"public_key": 'command="id" ' + open(K1 + ".pub").read().strip()})
out("i_code", c); out("i_filed", len(api("GET", "/v1/actions")[1] or []) - before)
sh("rm -rf /run/f20")
"""


def f23_judge(out):
    """F23's verdict from the guest's output (pure, so test/unit can feed it canned text). (h), an agent's request,
    is skipped: the first boot mints no agent token."""
    g = lambda k: (re.findall(rf"^F23 {k}=(.*?)\s*$", out, re.M) or [""])[-1]
    t, isint = "True", lambda k: g(k).isdigit()
    c = {
        "reads": g("get") == "200" and g("available") == t and g("password_login") == "False" and g("port") == "22"
        and g("user") == "admin" and g("noauth") == "401",
        "request_waits": g("b_code") == "202" and g("b_state") == "awaiting_approval" and g("b_type") == "ssh.key.add"
        and g("b_pre_login") != "admin",
        "approval_adds": g("c_state") == "succeeded" and g("c_login") == "admin" and g("c_listed") == t,
        "second_key": g("d_add_code") == "202" and g("d_add_state") == "succeeded" and g("d_k2_login") == "admin",
        "removal_waits": g("d_del_code") == "202" and g("d_del_state0") == "awaiting_approval" and g("d_k2_before_approval") == "admin",
        "removal_refuses": g("d_del_state") == "succeeded" and isint("d_k2_after_rc") and g("d_k2_after_rc") != "0"
        and g("d_k2_after_denied") == t and g("d_k1_still") == "admin" and g("d_k2_listed") == "False" and g("d_k1_listed") == t,
        "rate_limit_rule": g("e_limit_first") == t and g("e_limit_after_on") == t and g("e_limit_after_fw") == t and g("e_fw_login") == "admin",
        "off_waits": g("f_code") == "202" and g("f_state0") == "awaiting_approval" and isint("f_listen_before") and int(g("f_listen_before")) >= 1,
        "off_closes_port": g("f_state") == "succeeded" and g("f_active") != "active" and g("f_active") != "" and g("f_listen") == "0"
        and g("f_nft") == "0" and g("f_flag") == t and isint("f_login_rc") and g("f_login_rc") != "0",
        "off_holds": g("f_restart_active") != "active" and g("f_restart_active") != "",
        "on_opens_it": g("g_state") == "succeeded" and g("g_active") == "active" and isint("g_listen") and int(g("g_listen")) >= 1
        and g("g_flag") == "False" and g("g_login") == "admin",
        "bad_key_refused": g("i_code") == "422" and g("i_filed") == "0",
    }
    return c


def f23(vm, token):
    """SSH keys and the SSH switch through the approval queue (section 16)."""
    _, o = vm.run("cat > /run/f23.py <<'PYEOF'\n" + F23_PY + f"\nPYEOF\n{PY} -I /run/f23.py '{token}'; rm -f /run/f23.py", 900)
    c = f23_judge(o)
    record("F23", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + " agent_request=skipped(no agent token at first boot)")


BOX_BINDS = {"/var/lib/fwupd": "var-lib-fwupd", "/var/cache/fwupd": "var-cache-fwupd",
             "/var/lib/rasdaemon": "var-lib-rasdaemon", "/var/lib/udisks2": "var-lib-udisks2"}

# fwupd 2.0.20's client connects on the system bus before either action. Never emit
# its raw output: device listings and even failures can include hardware identifiers.
F24_FWUPD_PY = r'''
import json, os, subprocess, sys, tempfile, time

def classify(rc, output):
    if rc == 0:
        return "ok"
    if rc == 124:
        return "command-timeout"
    if rc == 127:
        return "command-not-found"
    if rc == 126:
        return "command-not-executable"
    if rc == 2 and output.rstrip().endswith((
        b"No detected devices", b"No hardware detected with firmware update capability",
    )):
        return "no-devices"
    if b"Failed to activate service 'org.freedesktop.fwupd': timed out" in output:
        return "activation-timeout"
    for name, category in (
        (b".ServiceUnknown", "unknown-bus-service"),
        (b".AccessDenied", "bus-access-denied"),
        (b".Spawn.", "bus-spawn-error"),
        (b".NoReply", "bus-no-reply"),
        (b".TimedOut", "bus-timeout"),
    ):
        if b"org.freedesktop.DBus.Error" + name in output:
            return category
    if b"Failed to connect to daemon:" in output:
        return "daemon-connect-error"
    return "other-error"

def state():
    try:
        text = subprocess.check_output(
            ["systemctl", "show", "-p", "ActiveState", "-p", "Result",
             "-p", "ActiveEnterTimestampMonotonic", "fwupd.service"],
            stderr=subprocess.DEVNULL, timeout=3, text=True)
    except (OSError, subprocess.SubprocessError):
        return {}
    fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    evidence = {k: fields[k] for k, values in (
        ("ActiveState", ("active", "reloading", "inactive", "failed", "activating", "deactivating")),
        ("Result", ("success", "resources", "timeout", "exit-code", "signal", "core-dump", "watchdog",
                    "start-limit-hit", "oom-kill", "protocol")),
    ) if fields.get(k) in values}
    stamp = fields.get("ActiveEnterTimestampMonotonic", "")
    if stamp.isdigit():
        evidence["active_us"] = int(stamp)
    return evidence

def main(action):
    argv = (["fwupdmgr", "--version"] if action == "version" else
            ["timeout", "90", "fwupdmgr", "get-devices", "--no-unreported-check"])
    before = state()
    started = time.monotonic_ns() // 1000
    with tempfile.TemporaryFile(dir="/run") as output:
        try:
            rc = subprocess.call(argv, stdout=output, stderr=subprocess.STDOUT, env={**os.environ, "LC_ALL": "C"})
        except FileNotFoundError:
            rc = 127
        except OSError:
            rc = 126
        elapsed_ms = (time.monotonic_ns() // 1000 - started) // 1000
        output.seek(0)
        category = classify(rc, output.read(16384))
    print("F24_FWUPD_" + action + "=" + json.dumps({
        "rc": rc, "error": category, "start_us": started, "elapsed_ms": elapsed_ms,
        "before": before, "after": state(),
    }))

if __name__ == "__main__":
    main(sys.argv[1])
'''


def f24_fwupd_evidence(out):
    return {action: json.loads(value) for action, value in re.findall(
        r"^F24_FWUPD_(version|discovery)=(\{[^\r\n]*\})\r?$", out, re.M)}


def f24_fwupd_checks(evidence):
    discovery = evidence.get("discovery", {})
    return {"fwupdmgr": evidence.get("version", {}).get("rc") == 0,
            "fwupd_get_devices_runs": (discovery.get("rc") == 0
                                      or (discovery.get("rc") == 2 and discovery.get("error") == "no-devices"))}


def f24(vm, board):
    """Step 2b: box care for a 24/7 machine (CRITERIA-FIRSTBOOT.md section 18). Returns the marker content."""
    marker = "f24-" + os.urandom(8).hex()
    probe = f"{PY} -I /run/f24-fwupd.py"
    cmds = [
        "cat > /run/f24-fwupd.py <<'PYEOF'\n" + F24_FWUPD_PY + f"\nPYEOF\n{probe} version",
        "sensors -v >/dev/null 2>&1; echo SENSORS_RC=$?",
        "ras-mc-ctl --help >/dev/null 2>&1; echo RASCTL_RC=$?",
        "udisksctl help >/dev/null 2>&1; echo UDISKSCTL_RC=$?",
        f"{probe} discovery",
        "rm -f /run/f24-fwupd.py",
        "timeout 60 udisksctl status >/dev/null 2>&1; echo UDSTATUS_RC=$?",
        "for u in fwupd-refresh.timer fwupd-refresh.service; do echo STATE $u $(systemctl is-enabled $u 2>&1 | head -1); done",
        "echo STATE fwupd.service $(systemctl is-enabled fwupd.service 2>&1 | head -1)",
        "echo STATE fstrim.timer $(systemctl is-enabled fstrim.timer 2>&1 | head -1)",
        "echo STATE rasdaemon.service $(systemctl is-enabled rasdaemon.service 2>&1 | head -1)",
        "echo STATE thermald.service $(systemctl is-enabled thermald.service 2>&1 | head -1); echo ACTIVE=$(systemctl is-active thermald.service 2>&1 | head -1)",
        "echo THERMALD_PKG=$(dpkg -s thermald >/dev/null 2>&1 && echo yes || echo no)",
        "echo FSTRIM_LAST=$(systemctl cat fstrim.service | grep '^ExecStart=' | tail -1 | tr ' ' '_')",
        "systemctl start fstrim.service; echo FSTRIM_RC=$?",
        "echo WATCHDOG=$(systemctl show -p RuntimeWatchdogUSec --value)",
        "for p in gvfs-udisks2-volume-monitor udiskie polkitd; do dpkg -s $p >/dev/null 2>&1; echo ABSENT $p $?; done",
        "echo DROOT=$(findmnt -no FSROOT /data | head -1)",
    ]
    for path, src in BOX_BINDS.items():
        cmds.append(f"echo BIND {path} $(findmnt -no SOURCE {path} | head -1 | tr -d ' ') "
                    f"MARK=$(echo {marker} > {path}/onemind-f24 && sync && cat /data/state/{src}/onemind-f24)")
    _, out = vm.run("; ".join(cmds), 240)
    get = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or ["?"])[-1]
    state = {u: st for u, st in re.findall(r"^STATE (\S+) (\S+)", out, re.M)}
    amd = ARCH.get(board) == "amd64"
    binds = {p: (m.group(1), m.group(2)) for p, m in
             ((p, re.search(rf"^BIND {re.escape(p)} (\S*) MARK=(\S*)\s*$", out, re.M)) for p in BOX_BINDS) if m}
    absent = dict(re.findall(r"^ABSENT (\S+) (\d+)\s*$", out, re.M))
    droot = get("DROOT").rstrip("/") if get("DROOT") != "?" else None
    fwupd_evidence = f24_fwupd_evidence(out)
    c = {**f24_fwupd_checks(fwupd_evidence), "sensors": get("SENSORS_RC") == "0",
         "ras_mc_ctl": get("RASCTL_RC") == "0", "udisksctl": get("UDISKSCTL_RC") == "0",
         "udisks_status_runs": get("UDSTATUS_RC") == "0",
         "refresh_masked": state.get("fwupd-refresh.timer") == "masked" and state.get("fwupd-refresh.service") == "masked",
         "fwupd_not_enabled": state.get("fwupd.service") != "enabled",
         "fstrim_enabled": state.get("fstrim.timer") == "enabled",
         "fstrim_data_only": get("FSTRIM_LAST").endswith("fstrim_--verbose_--quiet-unsupported_/data"),
         "fstrim_runs": get("FSTRIM_RC") == "0",
         "rasdaemon_enabled": state.get("rasdaemon.service") == "enabled",
         "thermald": (state.get("thermald.service") == "enabled" and get("ACTIVE") != "active") if amd
                     else get("THERMALD_PKG") == "no",
         # /data starts at "/" on ext4 and at "/@" on the btrfs layout (#152): the bind's root is "<that>/state/<dir>"
         "binds_on_data": droot is not None and len(binds) == 4 and all(f"[{droot}/state/{BOX_BINDS[p]}]" in v[0] for p, v in binds.items())
                          and all(v[1] == marker for v in binds.values()),
         "watchdog_30s": get("WATCHDOG") == "30s" if amd else True,
         "no_automount_helpers": len(absent) == 3 and all(v != "0" for v in absent.values())}
    # The loop device: detected, never mounted by itself, mounted read-only only when asked.
    _, out2 = vm.run(
        "truncate -s 64M /run/f24.img && mkfs.ext4 -q -F /run/f24.img && L=$(losetup --find --show /run/f24.img) && echo LOOP=$L; "
        "udevadm trigger --name-match=$L; udevadm settle --timeout=30; sleep 3; "
        "echo AUTO=$(udevadm info -q property -n $L | grep -c '^UDISKS_AUTO=0$'); "
        "echo MOUNTED_BEFORE=$(findmnt -S $L -n | wc -l)$(lsblk -no MOUNTPOINT $L | grep -c .); "
        "udisksctl info -b $L >/dev/null 2>&1; echo INFO_RC=$?; "
        "udisksctl mount -b $L -o ro >/tmp/f24.mnt 2>&1; echo MOUNT_RC=$?; cat /tmp/f24.mnt; "
        "echo RO=$(findmnt -S $L -no OPTIONS | tr ',' '\\n' | grep -c '^ro$'); "
        "udisksctl unmount -b $L >/dev/null 2>&1; echo UNMOUNT_RC=$?; losetup -d $L; rm -f /run/f24.img", 240)
    g2 = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out2, re.M) or ["?"])[-1]
    c.update({"loop_has_auto0": g2("AUTO") == "1", "loop_not_automounted": g2("MOUNTED_BEFORE") == "00",
              "udisks_info": g2("INFO_RC") == "0", "owner_mount_ro": g2("MOUNT_RC") == "0" and g2("RO") == "1",
              "owner_unmount": g2("UNMOUNT_RC") == "0"})
    record("F24", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" states={state} fwupd={fwupd_evidence} binds={binds}"
           + ("" if all(c.values()) else f" mount_out={out2[-700:]!r}"))
    return marker


def f24_again(vm, tid, marker):
    """F24b (after the reboot) and F24c (after the A/B update): the box-care state is still there."""
    cmds = []
    for path, src in BOX_BINDS.items():
        cmds.append(f"echo BIND {path} $(findmnt -no SOURCE {path} | head -1 | tr -d ' ') MARK=$(cat {path}/onemind-f24 2>&1)")
    cmds += ["echo STATE fstrim.timer $(systemctl is-enabled fstrim.timer 2>&1 | head -1)",
             "echo STATE rasdaemon.service $(systemctl is-enabled rasdaemon.service 2>&1 | head -1)",
             "echo DROOT=$(findmnt -no FSROOT /data | head -1)"]
    _, out = vm.run("; ".join(cmds), 120)
    droot = (re.findall(r"^DROOT=(\S*)\s*$", out, re.M) or [None])[-1]
    droot = droot.rstrip("/") if droot is not None else None
    state = {u: st for u, st in re.findall(r"^STATE (\S+) (\S+)", out, re.M)}
    marks = {p: m.group(1) for p, m in
             ((p, re.search(rf"^BIND {re.escape(p)} \S* MARK=(\S*)\s*$", out, re.M)) for p in BOX_BINDS) if m}
    mounted = droot is not None and all(re.search(rf"^BIND {re.escape(p)} \S*\[{re.escape(droot)}/state/{BOX_BINDS[p]}\] ", out, re.M) for p in BOX_BINDS)
    c = {"markers_kept": len(marks) == 4 and all(v == marker for v in marks.values()), "binds_mounted": mounted,
         "fstrim_enabled": state.get("fstrim.timer") == "enabled", "rasdaemon_enabled": state.get("rasdaemon.service") == "enabled"}
    record(tid, all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()))


# Runs in the guest as root: reads the host service the way the gateway does (CRITERIA-FIRSTBOOT.md section 19).
F25_PY = r"""
import http.client, json, socket, sys, time

class U(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("host", timeout=20)
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(20)
        self.sock.connect("/run/onemind/host.sock")

def call(method, path, body=None):
    c = U()
    try:
        c.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"})
        r = c.getresponse()
        raw = r.read()
        try:
            return r.status, json.loads(raw or b"null")
        except ValueError:
            return r.status, None
    finally:
        c.close()

res = {}
for _ in range(30):  # the socket starts the service on the first request
    try:
        res["hk_code"], res["hk"] = call("GET", "/v1/storage/housekeeping")
        break
    except OSError:
        time.sleep(2)
res["st_code"], st = call("GET", "/v1/status")
res["kinds"] = [o.get("kind") for o in (st or {}).get("operations", [])]
if sys.argv[1] == "full":
    res["eject_code"], res["eject"] = call("POST", "/v1/operations", {"action_id": "f25-root-disk", "kind": "eject", "device": sys.argv[2]})
    res["ops_code"], ops = call("GET", "/v1/operations/f25-root-disk")
print("RESULT " + json.dumps(res))
"""


def f25(vm):
    """P-10: storage housekeeping is on the image and the host service reports it (CRITERIA-FIRSTBOOT.md section 19)."""
    marker = "f25-" + os.urandom(6).hex()
    feed = "/var/lib/smartmontools/onemind-alerts.jsonl"
    env = f"SMARTD_DEVICE=/dev/vda SMARTD_FAILTYPE=FailedHealthCheck SMARTD_MESSAGE={marker} SMARTD_TFIRSTEPOCH=1700000000"
    _, out = vm.run(
        "cat > /run/f25.py <<'PYEOF'\n" + F25_PY + "\nPYEOF\n"
        f"rm -f {feed}; "
        "echo STATE smartmontools.service $(systemctl is-enabled smartmontools.service 2>&1 | head -1); "
        "echo STATE smartd.service $(systemctl is-enabled smartd.service 2>&1 | head -1); "
        "echo CONF_NOMAILER=$(grep -E '^DEVICESCAN' /etc/smartd.conf | grep -c -- '-m <nomailer>'); "
        "echo CONF_EXEC=$(grep -E '^DEVICESCAN' /etc/smartd.conf | grep -c -- '-M exec /usr/lib/onemind/smartd-notify'); "
        "smartd -q onecheck -c /etc/smartd.conf >/run/f25.smartd 2>&1; echo SMARTD_RC=$?; "
        "echo SMARTD_CONF_ERRORS=$(grep -ciE 'fatal syntax|Directive:|unknown directive' /run/f25.smartd); "
        "echo NOTIFY_X=$(test -x /usr/lib/onemind/smartd-notify && echo yes || echo no); "
        f"env {env} /usr/lib/onemind/smartd-notify; env {env} /usr/lib/onemind/smartd-notify; "
        f"echo LINES_AFTER_TWO=$(wc -l < {feed}); echo HAS_MARKER=$(grep -c {marker} {feed}); "
        "SMARTD_DEVICE=/dev/disk/by-id/x SMARTD_FAILTYPE=Health SMARTD_MESSAGE=bad /usr/lib/onemind/smartd-notify; "
        f"echo LINES_AFTER_BAD=$(wc -l < {feed}); "
        "echo BIND=$(findmnt -no SOURCE /var/lib/smartmontools | head -1 | tr -d ' '); echo DROOT=$(findmnt -no FSROOT /data | head -1); "
        "systemctl start fstrim.service; echo FSTRIM_RC=$?; "
        "ROOT=/dev/$(lsblk -no PKNAME \"$(findmnt -no SOURCE /)\" 2>/dev/null | head -1); echo ROOTDISK=$ROOT; "
        f"{PY} -I /run/f25.py full $ROOT; rm -f /run/f25.py", 300)
    get = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or ["?"])[-1]
    state = {u: st for u, st in re.findall(r"^STATE (\S+) (\S+)", out, re.M)}
    m = re.findall(r"^RESULT (\{.*\})\s*$", out, re.M)
    res = json.loads(m[-1]) if m else {}
    hk = res.get("hk") or {}
    trim, smart = hk.get("trim") or {}, hk.get("smart") or {}
    eject = res.get("eject") or {}
    c = {"smartd_enabled_not_masked": state.get("smartmontools.service") == "enabled" and state.get("smartd.service") != "masked",
         "conf_nomailer": get("CONF_NOMAILER") == "1", "conf_exec": get("CONF_EXEC") == "1",
         "conf_parses": get("SMARTD_CONF_ERRORS") == "0", "notify_executable": get("NOTIFY_X") == "yes",
         "one_line_for_a_reminder": get("LINES_AFTER_TWO") == "1" and get("HAS_MARKER") == "1",
         "plain_nodes_only": get("LINES_AFTER_BAD") == "1",
         # /data starts at "/" on ext4 and "/@" on the btrfs layout (#152): the bind's root is "<that>/state/..."
         "bind_on_data": get("DROOT") not in ("", "?") and f"[{get('DROOT').rstrip('/')}/state/var-lib-smartmontools]" in get("BIND"),
         "fstrim_ran": get("FSTRIM_RC") == "0",
         "housekeeping_200": res.get("hk_code") == 200 and trim.get("enabled") is True
         and bool(trim.get("last_run_at")) and bool(trim.get("next_run_at")),
         "alert_listed": any(a.get("id") == "1700000000-vda-FailedHealthCheck" and marker in a.get("message", "")
                             for a in smart.get("alerts") or []),
         "removable_is_a_list": isinstance(hk.get("removable"), list),
         "eject_kind_listed": "eject" in (res.get("kinds") or []),
         "root_disk_refused": res.get("eject_code") == 409 and eject.get("reason") == "not_removable" and res.get("ops_code") == 404}
    record("F25", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" rootdisk={get('ROOTDISK')} trim={trim} eject={eject} smartd_rc={get('SMARTD_RC')}")
    return marker


def f25_again(vm, tid, marker):
    """F25b (after the reboot) and F25c (after the A/B update): the warning and its state are still there."""
    feed = "/var/lib/smartmontools/onemind-alerts.jsonl"
    _, out = vm.run(
        "cat > /run/f25.py <<'PYEOF'\n" + F25_PY + "\nPYEOF\n"
        "echo BIND=$(findmnt -no SOURCE /var/lib/smartmontools | head -1 | tr -d ' '); echo DROOT=$(findmnt -no FSROOT /data | head -1); "
        f"echo HAS_MARKER=$(grep -c {marker} {feed} 2>&1); "
        "echo STATE smartmontools.service $(systemctl is-enabled smartmontools.service 2>&1 | head -1); "
        f"{PY} -I /run/f25.py read; rm -f /run/f25.py", 200)
    get = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or ["?"])[-1]
    state = {u: st for u, st in re.findall(r"^STATE (\S+) (\S+)", out, re.M)}
    m = re.findall(r"^RESULT (\{.*\})\s*$", out, re.M)
    res = json.loads(m[-1]) if m else {}
    alerts = ((res.get("hk") or {}).get("smart") or {}).get("alerts") or []
    c = {"bind_mounted": get("DROOT") not in ("", "?") and f"[{get('DROOT').rstrip('/')}/state/var-lib-smartmontools]" in get("BIND"),
         "feed_kept": get("HAS_MARKER") == "1", "host_lists_it": any(marker in a.get("message", "") for a in alerts),
         "smartd_enabled": state.get("smartmontools.service") == "enabled"}
    record(tid, all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()))

def printing(vm, tid, mode):
    """Printing (CRITERIA-FIRSTBOOT.md section 20): FP1 on the first boot, FP2 after the reboot, FP3 after the update.
    test/qemu/print-proof.sh runs in the guest as root (the owner) and prints KEY=value lines; judged here."""
    send_file(vm, "/run/print-proof.sh", open(os.path.join(HERE, "print-proof.sh")).read())
    for source, target in (("../printing/approve.py", "print-approve.py"),
                           ("../../core/tests/soft_authenticator.py", "print-authenticator.py")):
        with open(os.path.join(HERE, source)) as f:
            send_file(vm, f"/run/{target}", f.read())
        vm.run(f"chmod 644 /run/{target}")
    _, out = vm.run(f"sh /run/print-proof.sh {mode}; rm -f /run/print-proof.sh /run/onemind-print-test.ppd "
                    "/run/print-approve.py /run/print-authenticator.py", 420)
    g = lambda k: (re.findall(rf"^{k}=(.*?)\s*$", out, re.M) or [""])[-1]
    mnt = {m: g("MNT_" + m) for m in ("etc_cups", "var_spool_cups", "var_cache_cups", "var_lib_ipp_usb")}
    ctl = g("CTL")
    c = {"packages": g("PKGS") == "ok", "no_browsed": g("BROWSED") == "absent", "tools": g("BINS") == "ok",
         "active": g("ACTIVE") == "active",
         "listening": bool(re.search(r"(^|,)(\*|0\.0\.0\.0|\[::\]|::):631(,|$)", g("LISTEN"))),
         "on_data": g("DROOT") != "" and all(re.search(r"\[" + re.escape(g("DROOT").rstrip("/")) + r"/state/" + n.replace("_", "-") + r"\]$", v)
                                              for n, v in mnt.items()),
         "defaults_off": all(f"_{k}=0" in ctl for k in ("remote_admin", "remote_any", "share_printers", "user_cancel_any")),
         "web_200": g("HTTP_ROOT") == "200", "admin_401": g("HTTP_ADMIN") == "401",
         "direct_denied": g("DIRECT_SUBMIT_RC") not in ("", "0") and g("DIRECT_RELEASE_RC") not in ("", "0"),
         "queued_owner_release": g("QUEUED_OWNER_RELEASE") == "ok",
         "filedevice_off_before": g("FILEDEV_BEFORE") == "0", "printed": g("LP_RC") == "0" and g("OUT_HEAD") == "%PDF"
         and g("OUT_SIZE").isdigit() and int(g("OUT_SIZE")) >= 1000,
         "filedevice_off_after": g("FILEDEV_AFTER") == "0", "finished": "PRINT-PROOF-DONE" in out}
    if mode == "baseline":
        c["non_owner_refused"] = g("NONOWNER_RC") not in ("", "0") and g("NONOWNER_QUEUE") == "absent"
        c["queue_added"] = g("ADD_RC") == "0"
    else:
        c["queue_kept"] = g("QUEUE").startswith("printer OneMindTest ") and g("DESC") == "OneMind QEMU proof queue"
    record(tid, all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" listen={g('LISTEN')!r} mounts={mnt} ctl={ctl!r} out={g('OUT_HEAD')!r}/{g('OUT_SIZE')} queue={g('QUEUE')!r}")


# Boards that ship VA-API (os/boards/<board>/packages-*.txt); F29 runs only on these (CRITERIA-FIRSTBOOT.md section 23: "the x86 box").
VAAPI_BOARDS = ("x86_64-efi", "x86_64-efi-nvidia")

def f29(vm):
    """Step 3: VA-API packages and drivers are on the x86 box and vainfo starts (CRITERIA-FIRSTBOOT.md section 23).
    QEMU has no GPU with VA-API, so no decode profile is listed here; that is proven on real hardware only."""
    d = "/usr/lib/x86_64-linux-gnu/dri"
    _, out = vm.run(
        'for p in vainfo intel-media-va-driver mesa-va-drivers; do echo PKG $p $(dpkg-query -W -f=\'${Status}\' $p 2>&1 | grep -c "install ok installed"); '
        'echo LISTED $p $(grep -c "^$p " /usr/lib/onemind/packages.txt); done; '
        f'for f in iHD radeonsi; do test -f {d}/${{f}}_drv_video.so; echo DRV $f $?; echo MISSING $f $(ldd {d}/${{f}}_drv_video.so 2>&1 | grep -c "not found"); done; '
        'command -v vainfo >/dev/null; echo HAVE=$?; vainfo >/tmp/f29.out 2>&1; echo VAINFO_RC=$?; '
        'echo BANNER=$(grep -c -E "^(vainfo|error):" /tmp/f29.out); head -3 /tmp/f29.out', 120)
    get = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or ["?"])[-1]
    pk = dict(re.findall(r"^PKG (\S+) (\d+)\s*$", out, re.M))
    ls = dict(re.findall(r"^LISTED (\S+) (\d+)\s*$", out, re.M))
    drv = dict(re.findall(r"^DRV (\S+) (\d+)\s*$", out, re.M))
    miss = dict(re.findall(r"^MISSING (\S+) (\d+)\s*$", out, re.M))
    names = ("vainfo", "intel-media-va-driver", "mesa-va-drivers")
    c = {"packages": all(pk.get(n) == "1" for n in names), "listed": all(ls.get(n) == "1" for n in names),
         "driver_files": drv == {"iHD": "0", "radeonsi": "0"}, "no_missing_libs": miss == {"iHD": "0", "radeonsi": "0"},
         "vainfo_found": get("HAVE") == "0", "vainfo_exit_0_or_1": get("VAINFO_RC") in ("0", "1"),
         "vainfo_banner": get("BANNER") not in ("0", "?")}
    record("F29", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" vainfo_rc={get('VAINFO_RC')} (no GPU in QEMU) out={out.strip()[-160:]!r}")


# What the kernel maps keycode 21 to (the Y key on a US keyboard, Z on a German one): the full table (no -1) has one "keycode  21 = +y +Y ..." line.
CONSOLE_STATE = (r"""echo LAYOUT=$(sed -n 's/^XKBLAYOUT="\(.*\)"$/\1/p' /data/onemind/console/keyboard); """
                 r"""echo UNIT=$(systemctl is-active onemind-console-keyboard.service); """
                 r"""echo KEY21=$(dumpkeys -C /dev/tty0 2>&1 | grep -m1 -E '^keycode +21 *=' | sed -n 's/^keycode *21 *= *+*\([A-Za-z]\).*/\1/p'); echo RAW=$(dumpkeys -C /dev/tty0 2>&1 | grep -m1 -E 'keycode +21 *=|rror' | cut -c1-60 | tr ' ' '_')""")


def console_state(vm):
    _, out = vm.run(CONSOLE_STATE, 60)
    get = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or ["?"])[-1]
    st = (get("LAYOUT"), get("UNIT"), get("KEY21"))
    if st[2] in ("", "?"):
        print(f"  console_state: no key for keycode 21, dumpkeys said {get('RAW')!r}")
    return st


def f30_before(vm):
    """The seed is US and loaded; the owner's file is then changed to de and the unit re-run (judged after the F3 reboot)."""
    _, out = vm.run("echo MASK=$(systemctl is-enabled console-setup.service 2>&1 | head -1)/$(systemctl is-enabled keyboard-setup.service 2>&1 | head -1)", 60)
    mask = (re.findall(r"^MASK=(\S+)", out, re.M) or ["?"])[-1]
    us = console_state(vm)
    vm.run("sed -i 's/^XKBLAYOUT=.*/XKBLAYOUT=\"de\"/' /data/onemind/console/keyboard; sync; "
           "systemctl restart onemind-console-keyboard.service", 60)
    de = console_state(vm)
    return {"masked": mask == "masked/masked", "seed_us": us == ("us", "active", "y"), "applied_de": de == ("de", "active", "z")}, f"mask={mask} us={us} de={de}"


def f30_after(vm, pre):
    c, note = pre
    _, out = vm.run("echo FAILED=$(systemctl --failed --no-legend 2>/dev/null | grep -c -E 'console-setup|keyboard-setup')", 60)
    failed = (re.findall(r"^FAILED=(\d+)", out, re.M) or ["?"])[-1]
    st = console_state(vm)
    c = dict(c, kept_de_after_reboot=st == ("de", "active", "z"), no_failed_setup_units=failed == "0")
    record("F30", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" {note} after_reboot={st} failed_setup_units={failed}")


def f31(vm):
    st = console_state(vm)
    record("F31", st == ("de", "active", "z"), f"after_ab_update layout/unit/keycode21={st}")


HOST_SOCK = "curl -s --unix-socket /run/onemind/host.sock -H 'Content-Type: application/json'"


def host_post(vm, aid, body):
    """POST /v1/operations on the host socket as root (the peer check admits root). Returns (http_code, json)."""
    _, out = vm.run(f"{HOST_SOCK} -o /tmp/f32.out -w 'CODE=%{{http_code}}\\n' -d '{json.dumps(dict(body, action_id=aid))}' http://h/v1/operations; "
                    "echo BODY=$(tr -d '\\n' < /tmp/f32.out); rm -f /tmp/f32.out", 60)
    code = (re.findall(r"^CODE=(\d+)", out, re.M) or ["?"])[-1]
    raw = (re.findall(r"^BODY=(.*)$", out, re.M) or ["{}"])[-1]
    try:
        return code, json.loads(raw)
    except ValueError:
        return code, {}


def host_wait(vm, aid, secs=120):
    """Poll GET /v1/operations/{id} until it is succeeded or failed; the last Op."""
    end, op = time.time() + secs, {}
    while time.time() < end:
        _, out = vm.run(f"echo OP=$({HOST_SOCK} http://h/v1/operations/{aid} | tr -d '\\n')", 30)
        try:
            op = json.loads((re.findall(r"^OP=(.*)$", out, re.M) or ["{}"])[-1])
        except ValueError:
            op = {}
        if op.get("state") in ("succeeded", "failed"):
            break
        time.sleep(2)
    return op


def keyboard_view(vm):
    """GET /v1/keyboard on the host socket: (schema, current layout, variant, seeded, de offers nodeadkeys)."""
    _, out = vm.run(f"echo KB=$({HOST_SOCK} http://h/v1/keyboard | tr -d '\\n')", 60)
    try:
        v = json.loads((re.findall(r"^KB=(.*)$", out, re.M) or ["{}"])[-1])
    except ValueError:
        v = {}
    cur = v.get("current") or {}
    de = next((l for l in v.get("layouts") or [] if l.get("id") == "de"), {})
    return (v.get("schema"), cur.get("layout"), cur.get("variant"), v.get("seeded"),
            any(x.get("id") == "nodeadkeys" for x in de.get("variants") or []))


def key13(vm):
    """The key left of Backspace on a German keyboard: a dead key (dead_acute) on plain de, a plain acute on nodeadkeys."""
    _, out = vm.run(r"""echo KEY13=$(dumpkeys -C /dev/tty0 2>&1 | grep -m1 -E '^keycode +13 *=' | tr -s ' ' '_')""", 60)
    return (re.findall(r"^KEY13=(\S*)\s*$", out, re.M) or ["?"])[-1]


def f32_before(vm):
    """P-11: set-keymap through the host socket (what the gateway does after an owner approves): the layout is written
    to /data and loaded into the console. Run right after f30_before, which left the console on de."""
    c = {}
    _, out = vm.run(f"echo KINDS=$({HOST_SOCK} http://h/v1/status | tr -d '\\n' | grep -o '\"kind\":\"set-keymap\",\"available\":true' | wc -l)", 60)
    c["kind_available"] = (re.findall(r"^KINDS=(\d+)", out, re.M) or ["0"])[-1] == "1"
    c["view_before"] = keyboard_view(vm) == ("onemind.keyboard/v1", "de", "", False, True)
    plain = key13(vm)
    code, op = host_post(vm, "f32-set", {"kind": "set-keymap", "layout": "de", "variant": "nodeadkeys"})
    c["accepted"] = code == "202"
    done = host_wait(vm, "f32-set")
    c["succeeded"] = done.get("state") == "succeeded"
    if not c["succeeded"]:  # evidence for the failure detail only; it changes no verdict
        _, dbg = vm.run("echo DBG-START; systemctl list-jobs --no-pager 2>&1 | head -8; ps -eo pid,args | grep -E 'systemctl|ckbcomp|loadkeys' | grep -v grep | head -5; "
                        "journalctl -u onemind-host.service -u onemind-console-keyboard.service -n 25 --no-pager 2>&1 | cut -c1-200; echo DBG-END", 60)
        print("F32-DEBUG " + dbg.replace("\n", " | ")[-2500:], flush=True)
    st = console_state(vm)
    c["applied"] = st == ("de", "active", "z")
    c["variant_in_file"] = keyboard_view(vm)[1:3] == ("de", "nodeadkeys")
    nodead = key13(vm)
    c["variant_loaded"] = "dead_" in plain and nodead != plain and "dead_" not in nodead
    bad_code, bad = host_post(vm, "f32-bad", {"kind": "set-keymap", "layout": "zz"})
    c["unknown_refused"] = bad_code == "409" and bad.get("reason") == "unknown_layout"
    shape_code, _ = host_post(vm, "f32-shape", {"kind": "set-keymap", "layout": "de;reboot"})
    c["bad_shape_400"] = shape_code == "400"
    c["refusal_changed_nothing"] = keyboard_view(vm)[1:3] == ("de", "nodeadkeys") and console_state(vm) == ("de", "active", "z")
    return c, f"plain13={plain} nodeadkeys13={nodead} op={done.get('state')}/{done.get('message')!r}"


def f32_state(vm):
    return keyboard_view(vm)[1:4], console_state(vm), key13(vm)


def f32_record(pre, mid, final):
    """One verdict: the checks before the reboot, then (when the run got that far) after the F3 reboot and after the F4 update."""
    c, note = pre
    ok = ("de", "nodeadkeys", False)
    if mid is not None:
        c = dict(c, kept_after_reboot=mid[0] == ok and mid[1] == ("de", "active", "z") and mid[2] == pre_key(note))
    if final is not None:
        c = dict(c, kept_after_ab_update=final[0] == ok and final[1] == ("de", "active", "z") and final[2] == mid[2])
    record("F32", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items()) + f" {note}" + (f" after_reboot={mid}" if mid else "") + (f" after_ab_update={final}" if final else ""))


def pre_key(note):
    return (re.findall(r"nodeadkeys13=(\S+)", note) or ["?"])[0]


def qmp_screenshot(socket_path, image):
    """Use QEMU's local control socket. No VNC or network display is opened."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(10)
        conn.connect(socket_path)
        with conn.makefile("rwb") as wire:
            greeting = json.loads(wire.readline())
            if "QMP" not in greeting:
                raise RuntimeError("missing QMP greeting")
            for command in ({"execute": "qmp_capabilities"},
                            {"execute": "screendump", "arguments": {"filename": image}}):
                wire.write(json.dumps(command).encode() + b"\n")
                wire.flush()
                while True:
                    answer = wire.readline()
                    if not answer:
                        raise RuntimeError("QMP closed before replying")
                    reply = json.loads(answer)
                    if "return" in reply:
                        break
                    if "error" in reply:
                        raise RuntimeError(f"screenshot command failed: {reply['error']}")


def screenshot_size(image):
    with open(image, "rb") as f:
        if f.readline() != b"P6\n":
            raise ValueError("screenshot is not a binary PPM")
        width, height = map(int, f.readline().split())
        if width < 320 or height < 200 or f.readline() != b"255\n":
            raise ValueError("screenshot has invalid dimensions or depth")
        pixels = f.read()
    if len(pixels) != width * height * 3 or pixels == pixels[:3] * (width * height):
        raise ValueError("screenshot is incomplete or flat")
    return width, height


# Section 61: QEMU's standard VGA (the guest's bochs DRM driver). QEMU reads its framebuffer from guest memory, so the
# QMP screenshot is what is scanned out; virtio-vga's host-side copy kept frames the guest had replaced.
DISPLAY_DEVICE = "VGA,edid=on,xres=1280,yres=800"
# Section 72 (WO-72), a lock process: the sign-in screen or its fallback (a pgrep -x pattern).
LOCK_PROCESSES = "onemind-sign-in|swaylock"


def desktop_display(vm, socket_path):
    """Give the VM its screen and the QMP socket the screenshots use, once (F85 boots before F36 on the same VM)."""
    qmp = f"unix:{socket_path},server=on,wait=off"
    if qmp not in vm.extra_args:
        vm.extra_args.extend(("-device", DISPLAY_DEVICE, "-qmp", qmp))


def screen_browser_run(vm, args, timeout):
    """Section 74: screen_browser.py in the guest, as root. Its answer, or {} (which no verdict takes for a yes)."""
    with open(os.path.join(HERE, "screen_browser.py"), encoding="utf-8") as f:
        send_file(vm, "/run/f8x-screen-browser.py", f.read())
    _, out = vm.run(f"{PY} -I /run/f8x-screen-browser.py {args}; rm -f /run/f8x-screen-browser.py", timeout)
    found = re.findall(r"^SCREENBROWSER=(\{.*\})\s*$", out, re.M)
    try:
        return json.loads(found[-1]) if found else {}
    except ValueError:
        return {}


def f36_judge(checks, look):
    """F36's session checks (a pure function: test/unit tests it). `look` counts only when no browser was started with
    the dashboard's address (section 74)."""
    started = int(checks.get("CHROMIUM", "0")) > 0
    return (checks.get("GREETD") == "active" and checks.get("LABWC") == "1" and checks.get("CHOICES") == "2"
            and (started or screen_browser.reached(look)))


def f36(vm, work):
    socket_path = os.path.abspath(os.path.join(work, "f36.qmp"))
    image = os.path.abspath(os.path.join(work, "f36-desktop.ppm"))
    for path in (socket_path, image):
        if os.path.lexists(path):
            os.unlink(path)
    desktop_display(vm, socket_path)
    vm.mark("F36 PC display: greetd launches the OneMind Desktop")
    vm.start()
    vm.expect(CONFIGURED, 900)
    vm.shell_ready()
    command = ("s=$SECONDS; until pgrep -u onemind-kiosk -f "
               "'[/]usr/lib/chromium/chromium.*--app=http://(localhost|127[.]0[.]0[.]1):8080/'; do "
               "[ $((SECONDS - s)) -lt 90 ] || break; sleep 1; done; "
               "echo GREETD=$(systemctl is-active greetd.service); "
               "echo LABWC=$(pgrep -u onemind-kiosk -x labwc | wc -l); "
               "echo CHROMIUM=$(pgrep -u onemind-kiosk -f "
               "'[/]usr/lib/chromium/chromium.*--app=http://(localhost|127[.]0[.]0[.]1):8080/' | wc -l); "
               "echo CHOICES=$(grep -E '^Name=OneMind (Desktop|Kiosk)$' "
               "/usr/share/wayland-sessions/onemind-{desktop,kiosk}.desktop | wc -l)")
    _, out = vm.run(command, 115)
    # Section 58: a box with a role and no owner starts under the start-up lock until boot-open hears the gateway.
    _, lifted = vm.run(f"s=$SECONDS; while pgrep -u onemind-kiosk -x '{LOCK_PROCESSES}' >/dev/null && "
                       "[ $((SECONDS - s)) -lt 240 ]; do sleep 2; done; "
                       f"echo STARTLOCK=$(pgrep -u onemind-kiosk -x '{LOCK_PROCESSES}' | wc -l)", 260)
    checks = dict(re.findall(r"^(GREETD|LABWC|CHROMIUM|CHOICES)=(\S+)\s*$", out, re.M))
    look = {}
    if checks.get("CHROMIUM") == "0":   # section 74: after a slow start it was started with the starting page
        look = screen_browser_run(vm, "look 60", 180)
    ok = f36_judge(checks, look)
    if not ok:
        _, journal = vm.run("journalctl -b -u greetd.service -n 30 --no-pager -o cat", 30)
        print("F36 greetd journal: " + journal[-2200:], flush=True)
    try:
        if ok:
            time.sleep(5)  # Allow Chromium to paint after it has started.
        qmp_screenshot(socket_path, image)
        width, height = screenshot_size(image)
        screenshot = f"{width}x{height} {os.path.basename(image)}"
    except (OSError, ValueError, RuntimeError) as exc:
        ok, screenshot = False, f"unavailable: {exc}"
    startlock = (re.findall(r"^STARTLOCK=(\d+)\s*$", lifted, re.M) or ["?"])[-1]
    record("F36", ok, f"session={checks} screenshot={screenshot} start_lock_processes_before_shot={startlock}"
           + (f" after_a_slow_start={look}" if look else ""))


# F44 (CRITERIA-FIRSTBOOT.md section 41): the desktop's everyday tools, a lasting home, and the kiosk lockdown
# scoped to the dashboard's units. Runs right after F36 on the same boot; reads only.
F44_POLICY_PROBE = r"""
[ -n "$d" ] && cmp -s "$browser_policy" "$kiosk_policy" && in=locked || in=open
/usr/bin/python3 -I -c 'import json, sys
with open(sys.argv[1], encoding="utf-8") as policy:
    sys.exit(json.load(policy) != {"URLBlocklist": ["file:///run/onemind-session/handoff/start.html"]})
' "$ordinary_policy" 2>/dev/null && out=open || out=locked
ok G "$in/$out"
"""


F44_PROBE = r"""
ok() { echo "$1=$2"; }
for b in /usr/bin/thunar /usr/bin/foot /usr/libexec/xdg-desktop-portal-gtk; do [ -x "$b" ] || miss="$miss $b"; done
ok A "${miss:-ok}"
c=/etc/xdg/xdg-desktop-portal/labwc-portals.conf
grep -qx 'org.freedesktop.impl.portal.FileChooser=gtk' $c && grep -qx 'default=none' $c && ok B ok || ok B bad
grep -qx 'inode/directory=thunar.desktop' /etc/xdg/mimeapps.list && ok C ok || ok C bad
h=/home/onemind-kiosk
ok D "$([ -d $h ] && [ ! -L $h ] && stat -c '%U:%a' $h)"
ok DSRC "$(findmnt -n -o SOURCE --target $h | head -n1 | tr -d ' ')"
ok DPART "$(readlink -f /dev/disk/by-partlabel/onemind-data 2>/dev/null)"
p=$(pgrep -u onemind-kiosk -x labwc | head -n1)
ok E "$(tr '\0' '\n' < /proc/$p/environ 2>/dev/null | grep -x 'HOME=.*' | head -n1)"
s=$SECONDS; until [ -f $h/.config/gtk-3.0/bookmarks ] || [ $((SECONDS - s)) -ge 30 ]; do sleep 1; done
grep -qxF "davs://$(hostname).local/dav/Home OneMind Files" $h/.config/gtk-3.0/bookmarks 2>/dev/null && ok F ok || ok F bad
d=$(pgrep -u onemind-kiosk -f '[/]usr/lib/chromium/chromium.*--app=http://(localhost|127[.]0[.]0[.]1):8080/' | head -n1)
# Section 74: none after a slow start of the hub; then the one that was started with the starting page is asked.
[ -n "$d" ] && ok GB dashboard || { ok GB starting; d=$(pgrep -u onemind-kiosk -f '[/]usr/lib/chromium/chromium.*--app=file:///usr/share/onemind/screen/starting[.]html' | head -n1); }
ordinary_policy=/etc/chromium/policies/managed/onemind-kiosk.json
browser_policy=/proc/$d/root$ordinary_policy
kiosk_policy=/usr/lib/onemind/chromium-kiosk/onemind-kiosk.json
""" + F44_POLICY_PROBE


def f44_judge(got, look):
    """F44's checks (a pure function: test/unit tests it). `look` counts only when no browser was started with the
    dashboard's address (section 74)."""
    src, part = got.get("DSRC", ""), got.get("DPART", "")
    on_data = bool(src) and (src.startswith("/data") or "/state/home" in src or (bool(part) and src.startswith(part)))
    return {"a": got.get("A") == "ok", "b": got.get("B") == "ok", "c": got.get("C") == "ok",
            "d": got.get("D") == "onemind-kiosk:700" and on_data, "e": got.get("E") == "HOME=/home/onemind-kiosk",
            "f": got.get("F") == "ok",
            "g": got.get("G") == "locked/open" and (got.get("GB") == "dashboard" or screen_browser.reached(look))}


def f44(vm):
    vm.mark("F44 PC desktop: file manager, terminal, file chooser, lasting home, scoped kiosk lockdown")
    # One line on the serial console: the probe goes over base64, so no line of it is echoed as a result.
    script = base64.b64encode(F44_PROBE.strip().encode()).decode()
    _, out = vm.run(f"echo {script} | base64 -d | bash", 90)
    got = dict(re.findall(r"^(A|B|C|D|DSRC|DPART|E|F|G|GB)=(.*?)\s*$", out, re.M))
    look = screen_browser_run(vm, "look 0", 120) if got.get("GB") == "starting" else {}
    checks = f44_judge(got, look)
    record("F44", all(checks.values()), f"checks={checks} facts={got}" + (f" after_a_slow_start={look}" if look else ""))


# F68 (CRITERIA-FIRSTBOOT.md sections 49 and 75): the desktop bar is decluttered, its icons are on the image and its launchers
# run packaged tools. Runs right after F44 on the same boot; reads only.
F68_PROBE = r"""
python3 - <<'PY'
import json, os, re
from pathlib import Path
conf = Path("/etc/xdg/waybar/onemind.conf").read_text()
bar = json.loads("\n".join(l for l in conf.splitlines() if not l.lstrip().startswith("//")))
mods = []
for key in ("modules-left", "modules-center", "modules-right"):
    for m in bar[key]:
        mods += bar[m]["modules"] if m.startswith("group/") else [m]
want = ["image#dashboard", "wlr/taskbar", "image#apps", "image#files", "image#terminal", "image#browser", "network", "image#alerts", "custom/controls", "custom/stop", "custom/lock", "clock", "image#session"]
print("A=" + ("ok" if mods == want and bar.get("layer") == "top" and bar.get("exclusive") is True
             and not {"battery", "wireplumber", "custom/local"} & set(mods) else "bad"))
images = [bar[m] for m in mods if m.startswith("image#")]
icons = Path("/usr/share/onemind/icons")
good = True
for m in images:
    f = Path(m["path"])
    try:
        svg = f.read_text()
    except OSError:
        good = False
        continue
    if f.parent != icons or not svg.startswith("<svg") or "<script" in svg or re.search(r"http(?!://www\.w3\.org/2000/svg)", svg):
        good = False
lic = (icons / "LICENSE").read_text() if (icons / "LICENSE").exists() else ""
print("B=" + ("ok" if good and "MIT License" in lic and "Phosphor" in lic else "bad"))
cmds = [m["on-click"].split()[0] for m in images]
launcher = "/usr/lib/onemind/onemind-desktop"
panels = all(bar[f"custom/{target}"]["on-click"].split() == [launcher, "panel", target]
             for target in ("controls", "stop"))
seat = (bar["custom/lock"]["on-click"].split() == [launcher, "lock"]
        and bar["image#session"]["on-click"].split() == [launcher, "open", "sign-out"])
entry = re.search(r"(?m)^Exec=(\S+)", Path("/usr/local/share/applications/onemind-dashboard.desktop").read_text())
print("C=" + ("ok" if panels and seat and all(os.access(c, os.X_OK) for c in [*cmds, launcher]) and entry and os.access(entry.group(1), os.X_OK) else "bad"))
PY
s=$SECONDS; until pgrep -u onemind-kiosk -f '/usr/bin/waybar -c /etc/xdg/waybar/onemind.conf' >/dev/null || [ $((SECONDS - s)) -ge 30 ]; do sleep 1; done
pgrep -u onemind-kiosk -f '/usr/bin/waybar -c /etc/xdg/waybar/onemind.conf' >/dev/null && echo D=ok || echo D=bad
for b in makoctl fuzzel foot thunar chromium; do [ -x /usr/bin/$b ] || miss="$miss $b"; done
echo "E=${miss:-ok}"
"""


def f68(vm):
    vm.mark("F68 PC desktop: decluttered bar, vendored icons, launchers run packaged tools")
    script = base64.b64encode(F68_PROBE.strip().encode()).decode()
    _, out = vm.run(f"echo {script} | base64 -d | bash", 90)
    got = dict(re.findall(r"^([A-E])=(.*?)\s*$", out, re.M))
    checks = {k.lower(): got.get(k) == "ok" for k in "ABCDE"}
    record("F68", all(checks.values()), f"checks={checks} facts={got}")


# F81-F83 (CRITERIA-FIRSTBOOT.md section 55, issues #2384 and #2385): on the desktop first-boot run, after F68 on the
# same boot. F81: an owner's remote lock covers an open window; F82: the idle lock fires (the image's default, then
# the owner's one-minute timer); F83: a sign-out is worded as one on greetd's safe screen. F83 ends the session.
LOCKED_RGB = (0x0B, 0x0F, 0x14)   # swaylock -c 0b0f14 (onemind_display.py SWAYLOCK), the fallback's colour
LOCKED_SHARE = 0.98
# Section 72: the sign-in picture. The colours are onemind_sign_in.py's COLORS (test/unit compares them) and the mark's two.
SIGN_IN_BACKGROUND, SIGN_IN_ACCENT, MARK_RED = (0x0D, 0x0E, 0x10), (0x5F, 0xC4, 0xCB), (0xFF, 0x33, 0x3A)
SIGN_IN_COLOURS = (SIGN_IN_BACKGROUND, (0x17, 0x18, 0x1B), (0x23, 0x24, 0x28), (0x2E, 0x2F, 0x34), (0x7C, 0x7D, 0x83),
                   (0xF3, 0xF2, 0xEF), (0xCD, 0xCD, 0xD0), SIGN_IN_ACCENT, (0x77, 0xDB, 0xE2), (0xFF, 0x6A, 0x6F),
                   (0xF2, 0xB4, 0x5A), MARK_RED, (0xFF, 0xFF, 0xFF))
SIGN_IN_AROUND, SIGN_IN_MOSTLY, SIGN_IN_FOREIGN, SIGN_IN_RED, SIGN_IN_BUTTON = 0.995, 0.80, 0.03, 100, 1000
SCREEN_ENV = r"""
u=onemind-kiosk; uid=$(id -u $u); rt=/run/user/$uid
w=$(ls "$rt" 2>/dev/null | grep -E '^wayland-[0-9]+$' | head -n1)
as_screen() { setpriv --reuid=$u --regid=$u --clear-groups "$@"; }
in_session() { as_screen env XDG_RUNTIME_DIR="$rt" WAYLAND_DISPLAY="$w" HOME=/home/$u "$@"; }
ok() { echo "$1=$2"; }
wait_for() { s=$SECONDS; until eval "$1" >/dev/null 2>&1 || [ $((SECONDS - s)) -ge "$2" ]; do sleep 1; done; }
sign_in() { pgrep -u $u -x onemind-sign-in; }
any_lock() { pgrep -u $u -x '""" + LOCK_PROCESSES + r"""'; }
none_left() { s=$SECONDS; while any_lock >/dev/null && [ $((SECONDS - s)) -lt "$1" ]; do sleep 1; done; }
# Section 72: 2 = the compositor refuses a second lock. A lock it gets is lifted again after 8 s (SIGUSR1) and is a 124.
second_lock() { in_session timeout -k 5 -s USR1 8 /usr/bin/swaylock -c 0b0f14 >/dev/null 2>&1 </dev/null; echo $?; }
"""

# Put before a guest script that needs the owner's password (made by the harness for this one VM). The password comes in on
# standard input with the terminal's echo off, so it is in no command line, file, environment or log of the guest.
F8X_ASK = r"""
import sys, termios
def typed_secret():
    fd = sys.stdin.fileno()
    before, quiet = termios.tcgetattr(fd), termios.tcgetattr(fd)
    quiet[3] &= ~(termios.ECHO | termios.ECHONL)
    termios.tcsetattr(fd, termios.TCSAFLUSH, quiet)
    try:
        print("SECRET-READY", flush=True)
        return sys.stdin.readline().rstrip("\r\n")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, before)
"""


def run_with_secret(vm, cmd, secret, timeout):
    """vm.run for a guest script that asks for `secret` with typed_secret(): it is sent only once the script says that the
    echo is off, and an echo of it all the same is an error. Raises when the script ends without asking."""
    start = vm.here()
    vm.send(f"{cmd}; echo __R''C=$?__")
    if vm.expect(r"SECRET-READY|__RC=\d+__", 60).group(0) != "SECRET-READY":
        raise RuntimeError("the guest script ended before it asked for the password")
    vm.send(secret)
    code = int(vm.expect(r"__RC=(\d+)__", timeout).group(1))
    out = battery.strip_escapes(vm.since(start))
    if secret in out:
        raise RuntimeError("the serial console showed the password")
    return code, out

# F87 (CRITERIA-FIRSTBOOT.md section 70, WO-119): each kind of file has the right program on the desktop, and a double-click
# never runs a text. Runs right after F68 on the same boot; writes only its own folder in the screen account's home.
F87_TYPES = {
    "org.xfce.ristretto.desktop": ("image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp", "image/tiff",
                                   "image/heif", "image/avif", "image/svg+xml"),
    "chromium.desktop": ("application/pdf", "text/html"),
    "mpv.desktop": ("audio/mpeg", "audio/mp4", "audio/ogg", "audio/x-vorbis+ogg", "audio/x-opus+ogg", "audio/flac",
                    "audio/vnd.wave", "video/mp4", "video/quicktime", "video/x-matroska", "video/webm", "video/vnd.avi"),
    "org.xfce.mousepad.desktop": ("text/plain", "text/csv", "text/markdown", "text/x-log", "application/json",
                                  "application/xml", "application/yaml", "application/x-shellscript", "text/x-python"),
    "onemind-no-office.desktop": (
        "application/msword", "application/vnd.ms-excel", "application/vnd.ms-powerpoint",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.oasis.opendocument.text", "application/vnd.oasis.opendocument.spreadsheet",
        "application/vnd.oasis.opendocument.presentation"),
    "xarchiver.desktop": ("application/zip",),
}
F87_SCRIPTS = ("mark.sh", "mark.py", "mark")
F87_MESSAGE = "This box has no program for Word files yet."
F87_PROBE = SCREEN_ENV + r"""
src=$(pgrep -u $u -x waybar | head -n1)
mapfile -d '' senv < /proc/$src/environ
person() { (cd / && setpriv --reuid=$u --regid=$u --clear-groups env -i "${senv[@]}" "$@" </dev/null); }
d=/home/$u/f87
rm -rf "$d"; person mkdir "$d"
for t in @TYPES@; do
  echo "TYPE $t $(person env LC_ALL=C.UTF-8 gio mime "$t" 2>&1 | sed -n '1s/^Default application for .*: //p')"
done
printf '#!/bin/sh\n: > %s/ran-mark.sh\n' "$d" > "$d/mark.sh"
printf '#!/usr/bin/python3\nopen("%s/ran-mark.py", "w").close()\n' "$d" > "$d/mark.py"
printf '#!/bin/sh\n: > %s/ran-mark\n' "$d" > "$d/mark"
for n in @SCRIPTS@; do
  chown $u:$u "$d/$n"; chmod 0755 "$d/$n"
  person "$d/$n"; [ -f "$d/ran-$n" ] && echo "CONTROL $n ran" || echo "CONTROL $n nothing"
  rm -f "$d/ran-$n"
done
editor() { for p in $(pgrep -u $u -x mousepad); do tr '\0' '\n' < /proc/$p/cmdline | grep -q "$d/$1\$" && return 0; done; return 1; }
close_editor() { for p in $(pgrep -u $u -x mousepad); do kill "$p"; done; wait_for "! pgrep -u $u -x mousepad" 10; }
for n in @SCRIPTS@; do   # a second Mousepad hands its file to the first and ends, so each one starts alone
  close_editor
  person gdbus call --session --timeout 30 --dest org.xfce.FileManager --object-path /org/xfce/FileManager \
    --method org.xfce.FileManager.LaunchFiles "$d" "['$d/$n']" "" "" 2>&1 | sed 's/^/LAUNCH /'
  wait_for "editor $n" 30
  editor $n && echo "EDITOR $n open" || echo "EDITOR $n missing"
  sleep 5
  [ -e "$d/ran-$n" ] && echo "MARK $n ran" || echo "MARK $n none"
done
person /usr/lib/onemind/onemind-no-office "$d/letter.docx"; echo "OFFICE $?"
wait_for "person makoctl list | grep -qF '@MESSAGE@'" 5
person makoctl list | grep -qF '@MESSAGE@' && echo "MESSAGE shown" || echo "MESSAGE missing"
person makoctl dismiss --all
close_editor
rm -rf "$d"
"""


def f87_script():
    return (F87_PROBE.replace("@TYPES@", " ".join(t for types in F87_TYPES.values() for t in types))
            .replace("@SCRIPTS@", " ".join(F87_SCRIPTS)).replace("@MESSAGE@", F87_MESSAGE)).strip() + "\n"


def f87_judge(out):
    """F87's checks (a pure function: test/unit tests it). Anything missing or unreadable fails its check."""
    lines = {line.strip() for line in out.splitlines()}
    named = dict(re.findall(r"^TYPE (\S+) (\S*)\s*$", out, re.M))
    wrong = [f"{t}: {named.get(t, '?') or 'nothing'}" for entry, types in F87_TYPES.items() for t in types
             if named.get(t) != entry]
    checks = {"a": not wrong,
              "b": all(f"CONTROL {n} ran" in lines for n in F87_SCRIPTS),
              "c": all(f"EDITOR {n} open" in lines and f"MARK {n} none" in lines for n in F87_SCRIPTS),
              "d": {"OFFICE 0", "MESSAGE shown"} <= lines}
    return checks, wrong


def f87(vm):
    vm.mark("F87 PC desktop: a double-click opens each kind of file in its program and never runs a text")
    send_file(vm, "/run/f87-probe.sh", f87_script())
    _, out = vm.run("bash /run/f87-probe.sh; rm -f /run/f87-probe.sh", 300)
    checks, wrong = f87_judge(out)
    facts = re.findall(r"^((?:CONTROL|LAUNCH|EDITOR|MARK|OFFICE|MESSAGE) .*?)\s*$", out, re.M)
    record("F87", all(checks.values()), f"checks={checks} wrong_types={wrong} facts={facts}")


# The precondition: the first owner, made the way the box's own screen makes one (section 55).
F81_OWNER = F8X_ASK + r"""
import json, os, re, subprocess
GW, PASSWORD = "http://127.0.0.1:8080", typed_secret()
AS_SCREEN = ["setpriv", "--reuid=onemind-kiosk", "--regid=onemind-kiosk", "--clear-groups"]
def curl(method, path, body=None, token=None):
    # The body and the token go to curl on its standard input (--config -), never on its command line.
    cmd = AS_SCREEN + ["curl", "-s", "-o", "-", "-w", "\n%{http_code}", "-X", method,
                       "-H", "Content-Type: application/json", "--config", "-", GW + path]
    private = [("data", json.dumps(body))] if method == "POST" else []
    private += [("header", "Authorization: Bearer " + token)] if token else []
    told = "".join(f"{k} = {json.dumps(v)}\n" for k, v in private).encode()
    out = subprocess.run(cmd, input=told, capture_output=True, timeout=30).stdout.decode("utf-8", "replace")
    body_text, _, code = out.rpartition("\n")
    try:
        return int(code), json.loads(body_text or "{}")
    except ValueError:
        return int(code) if code.isdigit() else 0, {}
st_opts, opts = curl("POST", "/v1/auth/setup/options", {})
st_scr, scr = curl("GET", "/v1/instance/kiosk/screen")
code = (scr.get("box_code") or {}).get("code") or ""
st_setup, made = curl("POST", "/v1/auth/setup", {"username": "f81owner", "password": PASSWORD,
                                                  "challenge_id": opts.get("challenge_id"), "box_code": code, "client": "cli"})
# Section 58: the first-boot owner token is retired once this owner exists, so F81 and F82 use the owner's own bearer
# session from this answer. Kept root-only on the guest, never printed.
access = made.get("access_token") if isinstance(made, dict) else None
if isinstance(access, str) and access:
    fd = os.open("/run/f81-owner-token", os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(access)
else:
    access = None
# Section 59: finish setup with the recovery kit, as the box's own screen does (a pending owner gets 403 elsewhere).
# The kit stays in this process's memory only.
st_kit, st_finish = 0, 0
if access:
    st_kit, kit = curl("POST", "/v1/auth/setup/kit", {}, access)
    recovery = kit.get("recovery_code") if isinstance(kit, dict) else None
    if st_kit == 200 and recovery:
        done = {"saved": True, "method": "download", "recovery_code": recovery}
        if kit.get("disk_recovery_key"):
            done["disk_recovery_key"] = kit["disk_recovery_key"]
        st_finish, _ = curl("POST", "/v1/auth/setup/finish", done, access)
print("F81PRE " + json.dumps({"options": st_opts, "challenge": bool(opts.get("challenge_id")), "screen": st_scr,
                              "six_digits": bool(re.fullmatch(r"\d{6}", code)), "setup": st_setup,
                              "token": bool(access), "kit": st_kit, "finish": st_finish}), flush=True)
"""

# Section 60: a new hub's mesh setup (onemind-mesh-setup.service) try-restarts the gateway once at its end; F81 starts
# after it, and after the gateway answers again. Out of time: F81 runs and is judged as before.
MESH_SETTLED = r"""
s=$SECONDS
st() { systemctl show -p ActiveState --value onemind-mesh-setup.service; }
while [ "$(st)" = activating ] && [ $((SECONDS - s)) -lt 600 ]; do sleep 2; done
echo "MESH=$(st):$(systemctl show -p Result --value onemind-mesh-setup.service)"
g=$SECONDS
until [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/healthz)" = 200 ] || [ $((SECONDS - g)) -ge 60 ]; do
  sleep 1
done
echo "GW=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/healthz)"
echo "WAITED=$((SECONDS - s))"
"""
# Section 60, evidence only: the compositor's own copy of the output (grim, in the session), next to a QMP screenshot.
COMPOSITOR_SHOT = SCREEN_ENV + r"""
f="$rt/f8x-compositor.ppm"
rm -f "$f"
if in_session /usr/bin/grim -t ppm "$f" 2>/dev/null && [ -s "$f" ]; then
  echo "CSHARE=$(PY_PPM="$f" /usr/lib/onemind/gateway/venv/bin/python3 -I -c '
import os
with open(os.environ["PY_PPM"], "rb") as f:
    assert f.readline() == b"P6\n"
    w, h = map(int, f.readline().split())
    assert f.readline() == b"255\n"
    d = f.read(w * h * 3)
n = sum(1 for i in range(0, len(d), 3) if abs(d[i] - 11) <= 3 and abs(d[i + 1] - 15) <= 3 and abs(d[i + 2] - 20) <= 3)
print(round(n / (w * h), 4))
' 2>/dev/null || echo none)"
else
  echo "CSHARE=none"
fi
rm -f "$f"
# Section 61: the picture itself (evidence only), between lines the serial log leaves out, and the DRM driver.
echo "CDRV=$(for d in /sys/class/drm/card[0-9]*/device/driver; do basename "$(readlink "$d")"; done 2>/dev/null | sort -u | tr '\n' ' ')"
g="$rt/f8x-compositor.png"
rm -f "$g"
if in_session /usr/bin/grim -t png -l 1 "$g" 2>/dev/null && [ -s "$g" ]; then
  echo "== QUIET BEGIN"; base64 -w 76 "$g"; echo "== QUIET END"
fi
rm -f "$g"
"""

F81_NATIVE_LOCK = SCREEN_ENV + r"""
wait_for sign_in 30
ok SIGNIN "$(sign_in | wc -l)"
"""

F81_NATIVE_SEAT = SCREEN_ENV + r"""
live_owner() {
  as_screen curl -fsS --max-time 2 http://127.0.0.1:8080/v1/auth/screen/handoff/state | \
    """ + PY + r""" -I -c 'import json, sys; s = json.load(sys.stdin); sys.exit(not (
        s.get("state") == "live" and s.get("owner") is True and s.get("launch_generation")))' 2>/dev/null
}
wait_for live_owner 30
if live_owner; then ok LIVE yes; else ok LIVE no; fi
"""

F81_OPEN = SCREEN_ENV + r"""
ok A "$(pgrep -u $u -f 'onemind_display.py session' | wc -l)"
# Section 63: as the bar's terminal button does: onemind-desktop terminal with the bar's own environment (it starts
# foot from the session's systemd user manager). Section 62: the same foot must still run 3 s later.
src=$(pgrep -u $u -x waybar | head -n1)
[ -n "$src" ] || src=$(pgrep -u $u -x labwc | head -n1)
mapfile -d '' senv < /proc/$src/environ
ok LANGSESSION "$(printf '%s\n' "${senv[@]}" | sed -n 's/^LANG=//p' | head -n1)"
(cd / && setpriv --reuid=$u --regid=$u --clear-groups env -i "${senv[@]}" /usr/lib/onemind/onemind-desktop terminal \
  </dev/null >/dev/null 2>&1; echo "LAUNCH=$?")
wait_for "pgrep -u $u -x foot" 20
first=$(pgrep -u $u -x foot | head -n1)
ok FOOTCG "$(tr '\n' ' ' < /proc/$first/cgroup 2>/dev/null)"
sleep 3
ok FOOT "$first"
later=$(pgrep -u $u -x foot | grep -x "$first")
ok FOOTLATER "$later"
if [ -z "$later" ]; then   # evidence only: why the terminal closed
  echo "== F81 terminal evidence"
  journalctl -b _UID=$uid --no-pager -o short-monotonic 2>/dev/null \
    | grep -E 'foot|onemind-shell|bash|OneMind Desktop' | tail -n 40
  e=$(mktemp)
  (cd / && timeout 5 setpriv --reuid=$u --regid=$u --clear-groups env -i "${senv[@]}" \
    /usr/bin/foot --config=/etc/xdg/onemind-foot/foot.ini </dev/null >/dev/null 2>"$e"; echo "== direct foot exit $? (124: still running after 5 s)")
  head -c 3000 "$e"; rm -f "$e"
  echo "== F81 terminal evidence end"
fi
ok LOCKS "$(any_lock | wc -l)"
# Section 60, evidence only: the session's compositor and the gateway's start, to tell a restart apart.
ok LW "$(pgrep -u $u -x labwc | head -n1)"
ok GWSINCE "$(systemctl show -p ActiveEnterTimestampMonotonic --value onemind-gateway.service)"
"""

F81_LOCK = SCREEN_ENV + r"""
# Section 59: as the box's own screen (home), with the owner's own bearer token.
answer=$(as_screen curl -s -o - -w '\n%{http_code}' -X POST -H "Authorization: Bearer $(cat /run/f81-owner-token)" \
  -H 'Content-Type: application/json' --data '{}' http://127.0.0.1:8080/v1/auth/screen/lock)
code=$(printf '%s\n' "$answer" | tail -n1)
ok D "$code:$(printf '%s\n' "$answer" | head -n -1 | tr -d ' \n' | grep -o '"lock_screen":[a-z]*' | cut -d: -f2)"
wait_for sign_in 15
ok E "$(sign_in | wc -l)"
ok FOOT "$(pgrep -u $u -x foot | head -n1)"
ok LW "$(pgrep -u $u -x labwc | head -n1)"
ok GWSINCE "$(systemctl show -p ActiveEnterTimestampMonotonic --value onemind-gateway.service)"
"""

F82_IDLE = SCREEN_ENV + r"""
# Section 72: to the sign-in program. Section 71's rule stays: never to a process whose parent is a swaylock (a helper).
for p in $(sign_in); do
  [ "$(cat /proc/$(ps -o ppid= -p $p | tr -d ' ')/comm 2>/dev/null)" = swaylock ] || kill -USR1 $p
done
none_left 10
ok PRE "$(any_lock | wc -l)"
ok A "$(grep -v '^#' /usr/share/onemind/display/swayidle.conf | grep -v '^[[:space:]]*$' | base64 -w0)"
test -e /data/onemind/display/swayidle.conf && ok BSAVED yes || ok BSAVED no
ok B "$(pgrep -u $u -a -x swayidle | grep -c -- '-C /usr/share/onemind/display/swayidle.conf')"
code=$(as_screen curl -s -o /dev/null -w '%{http_code}' -X PUT -H "Authorization: Bearer $(cat /run/f81-owner-token)" -H 'Content-Type: application/json' \
  --data '{"blank_after_minutes": 0, "lock_after_minutes": 1, "outputs": []}' http://127.0.0.1:8080/v1/system/display)
ok C "$code"
grep -qx "timeout 60 '/usr/lib/onemind/onemind-display lock'" /data/onemind/display/swayidle.conf && \
  grep -qx "before-sleep '/usr/lib/onemind/onemind-display lock'" /data/onemind/display/swayidle.conf && ok CCONF ok || ok CCONF bad
wait_for "pgrep -u $u -a -x swayidle | grep -q -- '-C /data/onemind/display/swayidle.conf'" 15
ok CRUN "$(pgrep -u $u -a -x swayidle | grep -c -- '-C /data/onemind/display/swayidle.conf')"
wait_for sign_in 150
ok D "$(sign_in | wc -l)"
"""

F83_SIGNOUT = SCREEN_ENV + r"""
p=$(pgrep -u $u -x labwc | head -n1)
in_session env LABWC_PID="$p" /usr/bin/labwc --exit
s=$SECONDS; while pgrep -u $u -x labwc >/dev/null && [ $((SECONDS - s)) -lt 20 ]; do sleep 1; done
ok A "$(pgrep -u $u -x labwc | wc -l)"
ok B "$(stat -c %a /run/onemind-session/ended 2>/dev/null):$(head -n1 /run/onemind-session/ended 2>/dev/null)"
wait_for "pgrep -f 'onemind_screen.py --safe --sign-in'" 30
ok CSAFE "$(pgrep -f 'onemind_screen.py --safe --sign-in' | wc -l)"
wait_for "grep -aq \"SIGNED OUT OF THE BOX'S SCREEN\" /dev/vcs7" 30
ok CSIGNED "$(grep -ac "SIGNED OUT OF THE BOX'S SCREEN" /dev/vcs7)"
ok CFAILED "$(grep -ac 'COULD NOT START' /dev/vcs7)"
"""


def read_ppm(image):
    """(width, height, pixels) of a binary PPM."""
    with open(image, "rb") as f:
        if f.readline() != b"P6\n":
            raise ValueError("screenshot is not a binary PPM")
        width, height = map(int, f.readline().split())
        if f.readline() != b"255\n":
            raise ValueError("screenshot has an odd depth")
        pixels = f.read()
    if width <= 0 or height <= 0 or len(pixels) != width * height * 3:
        raise ValueError("screenshot is incomplete")
    return width, height, pixels


def locked_share(image, rgb=LOCKED_RGB, tol=3):
    """The share of a binary PPM's pixels within `tol` per channel of `rgb` (a pure function: test/unit tests it)."""
    width, height, pixels = read_ppm(image)
    near = [bytes(range(max(0, c - tol), min(255, c + tol) + 1)) for c in rgb]
    hits = sum(1 for i in range(0, len(pixels), 3)
               if pixels[i] in near[0] and pixels[i + 1] in near[1] and pixels[i + 2] in near[2])
    return hits / (width * height)


def colours(pixels):
    """How often each colour is there: {(r, g, b): pixels}."""
    counted = collections.Counter(pixels[i:i + 3] for i in range(0, len(pixels), 3))
    return {tuple(c): n for c, n in counted.items()}


def of_colours(counted, wanted, tol=3):
    """The pixels within `tol` per channel of one of the colours `wanted`."""
    return sum(n for c, n in counted.items() if any(max(abs(a - b) for a, b in zip(c, w)) <= tol for w in wanted))


def sign_in_measures(image):
    """What section 72 measures in a screenshot (a pure function: test/unit tests it)."""
    width, height, pixels = read_ppm(image)
    row, side, edge = 3 * width, 3 * (width // 5), height // 20
    around = b"".join(line if y < edge or y >= height - edge else line[:side] + line[row - side:]
                      for y, line in ((y, pixels[y * row:(y + 1) * row]) for y in range(height)))
    every, outside, total = colours(pixels), colours(around), width * height
    return {"around": round(of_colours(outside, [SIGN_IN_BACKGROUND]) / (len(around) // 3), 4),
            "background": round(of_colours(every, [SIGN_IN_BACKGROUND]) / total, 4),
            "foreign": round(1 - of_colours(every, SIGN_IN_COLOURS) / total, 4),
            "red": of_colours(every, [MARK_RED]), "accent": of_colours(every, [SIGN_IN_ACCENT]),
            "single": round(max(every.values()) / total, 4)}


def sign_in_shown(m):
    """True when the measures are those of the sign-in picture (section 72)."""
    return (m["around"] >= SIGN_IN_AROUND and m["background"] >= SIGN_IN_MOSTLY and m["foreign"] <= SIGN_IN_FOREIGN
            and m["red"] >= SIGN_IN_RED and m["accent"] >= SIGN_IN_BUTTON)


LOCKED_PROBE = SCREEN_ENV + r"""
ok SIGNIN "$(sign_in | sort -n | tr '\n' ' ')"
ok SECOND "$(second_lock)"
"""


def locked_state(vm, work, name):
    """The three facts of section 72's "locked": the picture first, so that the second lock cannot change it."""
    measures = sign_in_measures(f8x_image(work, name))
    got = probe_facts(run_probe(vm, LOCKED_PROBE, timeout=60), ("SIGNIN", "SECOND"))
    return {"program": got.get("SIGNIN", "").split(), "second": got.get("SECOND"), "picture": measures}


def is_locked(state):
    """Section 72: all three hold (a pure function: test/unit tests it)."""
    return bool(state and state["program"] and state["second"] == "2" and sign_in_shown(state["picture"]))


def shows_no_lock(shot):
    """A screenshot that is neither the fallback's colour nor the sign-in picture. shot: f8x_shot's answer."""
    return shot is not None and shot[0] < LOCKED_SHARE and not shot[2]


def probe_facts(out, keys):
    return dict(re.findall(rf"^({'|'.join(keys)})=(.*?)\s*$", out, re.M))


def run_probe(vm, script, args="", timeout=120):
    encoded = base64.b64encode(script.strip().encode()).decode()
    _, out = vm.run(f"echo {encoded} | base64 -d > /run/f8x-probe.sh; bash /run/f8x-probe.sh {args}; "
                    "rm -f /run/f8x-probe.sh", timeout)
    return out


def f8x_shot(work, name):
    """(share of the fallback's colour, flat, the sign-in picture) of a QMP screenshot of the guest's display, or raises."""
    image = os.path.abspath(os.path.join(work, f"{name}.ppm"))
    if os.path.lexists(image):
        os.unlink(image)
    qmp_screenshot(os.path.abspath(os.path.join(work, "f36.qmp")), image)
    try:
        screenshot_size(image)
        flat = False
    except ValueError:
        flat = True
    return locked_share(image), flat, sign_in_shown(sign_in_measures(image))


def f8x_image(work, name):
    """The same screenshot: its path, or raises."""
    f8x_shot(work, name)
    return os.path.abspath(os.path.join(work, f"{name}.ppm"))


def f81_terminal_evidence(out, limit=4000):
    """Section 63: the probe's evidence of why the terminal closed, from its own marker lines, or '' (a pure function)."""
    m = re.search(r"^== F81 terminal evidence\s*$(.*?)^== F81 terminal evidence end\s*$", out, re.M | re.S)
    if not m:
        return ""
    return " | ".join(l.strip() for l in m.group(1).splitlines() if l.strip())[:limit]


def compositor_picture(out):
    """The PNG bytes between the probe's QUIET markers, or None (a pure function: test/unit tests it)."""
    m = re.search(r"^== QUIET BEGIN\s*$(.*?)^== QUIET END\s*$", out, re.M | re.S)
    if not m:
        return None
    # Section 63: a console message printed in the middle of the block is not base64; only base64 lines are the picture.
    lines = [l.strip() for l in m.group(1).splitlines() if re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", l.strip())]
    try:
        data = base64.b64decode("".join(lines), validate=True)
    except ValueError:
        return None
    whole = data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB`\x82")
    return data if whole else None


def compositor_share(vm, work=None, name=None):
    """Sections 60-61, evidence only: the share of the locked colour in the compositor's own picture (grim), or
    'none'; with work and name, the picture is kept as <name>-compositor.png."""
    try:
        out = run_probe(vm, COMPOSITOR_SHOT, timeout=120)
        got = probe_facts(out, ("CSHARE", "CDRV"))
        picture = compositor_picture(out)
        if picture and work and name:
            with open(os.path.join(work, f"{name}-compositor.png"), "wb") as f:
                f.write(picture)
        return f"{got.get('CSHARE', 'none')} driver={got.get('CDRV', '').strip() or 'unknown'}"
    except Exception:  # noqa: BLE001  (evidence never fails a test)
        return "none"


def f81_owner_ready(pre):
    return (pre.get("options") == 200 and pre.get("challenge") is True and pre.get("screen") == 200
            and pre.get("six_digits") is True and pre.get("setup") == 201 and pre.get("token") is True
            and pre.get("kit") == 200 and pre.get("finish") == 204)


def f81_judge(pre, opened, locked, before, after):
    """F81's checks (a pure function: test/unit tests it). before: f8x_shot's answer; after: locked_state's."""
    foot = opened.get("FOOT", "")
    return f81_owner_ready(pre), {
        "a_session_loop": opened.get("A") == "1",
        "b_window_open_unlocked": foot.isdigit() and opened.get("FOOTLATER") == foot and opened.get("LOCKS") == "0",
        "c_screen_shows_it": shows_no_lock(before) and not before[1],
        "d_owner_lock": locked.get("D") == "200:true",
        "e_lock_over_the_window": locked.get("E") not in (None, "", "0") and locked.get("FOOT") == foot,
        "f_locked": is_locked(after),
    }


def f82_judge(got, state):
    """F82's checks (a pure function: test/unit tests it)."""
    try:
        default = base64.b64decode(got.get("A", "")).decode().splitlines()
    except ValueError:
        default = []
    return got.get("PRE") == "0", {
        "a_image_default": default == ["timeout 600 '/usr/lib/onemind/onemind-display lock'",
                                       "before-sleep '/usr/lib/onemind/onemind-display lock'"],
        "b_default_runs": got.get("BSAVED") == "no" and got.get("B") == "1",
        "c_owner_timer": got.get("C") == "200" and got.get("CCONF") == "ok" and got.get("CRUN") == "1",
        "d_idle_lock": got.get("D") not in (None, "", "0"),
        "e_locked": is_locked(state),
    }


def f83_judge(got):
    """F83's checks (a pure function: test/unit tests it)."""
    return {"a_session_ended": got.get("A") == "0",
            "b_sign_out_mark": got.get("B") == "644:signed-out",
            "c_worded_as_sign_out": got.get("CSAFE") not in (None, "", "0") and got.get("CSIGNED") not in (None, "", "0")
            and got.get("CFAILED") == "0"}


def f81_to_f83(vm, work, token):
    """Section 55. Each test is recorded once; a harness failure is a FAIL with its reason. Returns True when F81's
    precondition was met (an owner with a password exists on this disk), which F84 needs."""
    shots, owner = {}, False
    try:
        vm.mark("F81 an owner's lock from anywhere covers an open window on the desktop (#2384)")
        if not token:
            raise RuntimeError("harness precondition not met: no owner token on the console")
        settled = probe_facts(run_probe(vm, MESH_SETTLED, timeout=720), ("MESH", "GW", "WAITED"))
        password = base64.b32encode(os.urandom(15)).decode().lower()[:24]
        vm.secret(password)   # the log masks it too, should it ever be echoed
        vm.owner_password = password   # section 72: F92 and F93 type it at the lock
        send_file(vm, "/run/f81-owner.py", F81_OWNER.strip() + "\n")
        _, out = run_with_secret(vm, f"{PY} -I /run/f81-owner.py; rm -f /run/f81-owner.py", password, 90)
        found = re.findall(r"^F81PRE (\{.*\})\s*$", out, re.M)
        pre = json.loads(found[-1]) if found else {}
        owner = f81_owner_ready(pre)
        if not owner:
            raise RuntimeError(f"first owner was not enrolled: {pre}")
        run_probe(vm, F81_NATIVE_LOCK, timeout=45)
        time.sleep(3)  # allow the compositor's screenshot to catch up with the lock event
        if not is_locked(locked_state(vm, work, "f81-after-enrollment")):
            raise RuntimeError("the compositor did not lock after recovery kit confirmation")
        send_file(vm, "/run/f8x-type.py", F8X_TYPE.strip() + "\n")
        f8x_type(vm, "+secret", "+enter")
        native = probe_facts(run_probe(vm, F81_NATIVE_SEAT, timeout=45), ("LIVE",))
        if native.get("LIVE") != "yes":
            raise RuntimeError("sign-in at the native lock did not establish an owner seat")
        out_open = run_probe(vm, F81_OPEN, timeout=120)
        opened = probe_facts(out_open, ("A", "FOOT", "FOOTLATER", "LOCKS", "LW", "GWSINCE", "LAUNCH", "LANGSESSION",
                                        "FOOTCG"))
        terminal = f81_terminal_evidence(out_open)   # section 63: evidence only
        time.sleep(3)   # let the window paint
        shots["before"] = f8x_shot(work, "f81-before")
        compositor = {"before": compositor_share(vm, work, "f81-before")}
        locked = probe_facts(run_probe(vm, F81_LOCK, timeout=60), ("D", "E", "FOOT", "LW", "GWSINCE"))
        time.sleep(3)
        shots["after"] = locked_state(vm, work, "f81-locked")
        compositor["after"] = compositor_share(vm, work, "f81-locked")
        ok_pre, checks = f81_judge(pre, opened, locked, shots.get("before"), shots.get("after"))
        detail = (f"checks={checks} precondition={pre} facts={opened} {locked} shots={shots} settled={settled} "
                  f"compositor={compositor}" + (f" terminal_evidence={terminal}" if terminal else ""))
        record("F81", ok_pre and all(checks.values()),
               detail if ok_pre else "harness precondition not met (first owner not made): " + detail)
    except Exception as exc:  # noqa: BLE001
        record("F81", False, f"{exc} shots={shots}")
    try:
        vm.mark("F82 the idle lock fires: the image's default, then the owner's one-minute timer (#2384)")
        got = probe_facts(run_probe(vm, F82_IDLE, timeout=240),
                          ("PRE", "A", "BSAVED", "B", "C", "CCONF", "CRUN", "D"))
        time.sleep(3)
        state = locked_state(vm, work, "f82-idle-locked")
        ok_pre, checks = f82_judge(got, state)
        detail = f"checks={checks} facts={got} lock={state} compositor={compositor_share(vm, work, 'f82-idle-locked')}"
        record("F82", ok_pre and all(checks.values()),
               detail if ok_pre else "harness precondition not met (F81's lock not lifted): " + detail)
    except Exception as exc:  # noqa: BLE001
        record("F82", False, str(exc))
    try:
        vm.mark("F83 a sign-out on the box's screen is worded as one (#2385)")
        got = probe_facts(run_probe(vm, F83_SIGNOUT, timeout=120), ("A", "B", "CSAFE", "CSIGNED", "CFAILED"))
        checks = f83_judge(got)
        record("F83", all(checks.values()), f"checks={checks} facts={got}")
    except Exception as exc:  # noqa: BLE001
        record("F83", False, str(exc))
    return owner


# F84's recorder (section 73, lock_recorder.py). Its unit reaches the guest as systemd credentials in SMBIOS, as in
# cloudboot.py, so the image is untouched. The unit's condition is the recorder's own file, which f84() puts on the box:
# every other boot of this run skips it.
F84_RECORDER, F84_RECORD = "/data/onemind-f84-recorder.py", "/run/onemind-f84.json"
F84_UNIT = "onemind-f84-recorder.service"
F84_FILE_WITHIN, F84_AFTER_FILE = 5.0, 0.010
F84_READ = rf"""
s=$SECONDS; until [ -s {F84_RECORD} ] || [ $((SECONDS - s)) -ge 40 ]; do sleep 1; done
if [ -s {F84_RECORD} ]; then echo "== F84 RECORD BEGIN"; base64 -w 100 {F84_RECORD}; echo "== F84 RECORD END"
else echo "== F84 RECORD MISSING"; journalctl -b -u {F84_UNIT} --no-pager -o cat 2>&1 | tail -n 8; fi
rm -f {F84_RECORDER}
"""


def f84_recorder_args():
    """QEMU arguments that hand systemd the recorder's unit, ordered before the sign-in service (base64: no commas)."""
    unit = (f"[Unit]\nDescription=OneMind test only: F84's recorder\nConditionPathExists={F84_RECORDER}\n"
            "RequiresMountsFor=/data\nBefore=greetd.service\n"
            f"[Service]\nType=exec\nNice=-10\nExecStart={PY} -I {F84_RECORDER} {F84_RECORD}\n")
    return [arg for name, text in ((f"systemd.extra-unit.{F84_UNIT}", unit),
                                   ("systemd.unit-dropin.multi-user.target", f"[Unit]\nWants={F84_UNIT}\n"))
            for arg in ("-smbios", f"type=11,value=io.systemd.credential.binary:{name}="
                                   + base64.b64encode(text.encode()).decode())]


def f84_recording(out):
    """The recorder's facts from the probe's output, or None (a pure function: test/unit tests it)."""
    m = re.search(r"^== F84 RECORD BEGIN\s*$(.*?)^== F84 RECORD END\s*$", out, re.M | re.S)
    lines = [l.strip() for l in m.group(1).splitlines()] if m else []
    try:   # a console message in the middle of the block is not base64
        facts = json.loads(base64.b64decode("".join(l for l in lines if re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", l))))
    except ValueError:
        return None
    return facts if isinstance(facts, dict) else None


def f84_file_in_time(rec):
    """Section 73 (c): the file says "locked" within 5 s after the first swaylock started."""
    return (bool(rec) and rec["address"] and rec["lock"] is not None and rec["locked"] is not None
            and 0 <= round(rec["locked"] - rec["lock"], 3) <= F84_FILE_WITHIN)


def f84_opened_before(rec):
    """Section 73 (f): the programs with a window, or without a name, that count as started before the file said "locked".
    Only a program first seen in the same look as "locked" can count as after it, by the kernel's own times."""
    return [p for p in rec["programs"] if not (p["same_look"] and p["started"] is not None and rec["written"] is not None
                                               and round(p["started"] - rec["written"], 3) >= F84_AFTER_FILE)]


# F84 (section 56): after a reboot, with an owner who has a password, the desktop starts locked (#2330; the landing
# rule of #2389). The start-up lock and its swaylock are `onemind-display boot-lock`, then `boot-open` keeps it.
# Section 73: (c) and (f) come from lock_recorder.py, which runs on the box from before greetd until after the lock. C
# below, one early look at the same file, is evidence only.
F84_BOOT = SCREEN_ENV + r"""
wait_for "pgrep -u $u -x labwc" 300
p=$(pgrep -u $u -x labwc | head -n1)
ok A "$p"
wait_for sign_in 60
ok B "$(sign_in | wc -l)"
r=$(tr '\0' '\n' < /proc/$p/environ 2>/dev/null | sed -n 's/^ONEMIND_SCREEN_READY=//p' | head -n1)
ok C "$(head -n1 "$r" 2>/dev/null)"
"""
F84_LATER = SCREEN_ENV + r"""
sleep 90
ok D "$(sign_in | wc -l)"
"""
# Section 58: reported only when F84 fails, never judged.
F84_EVIDENCE = SCREEN_ENV + r"""
echo "== F84 evidence"
echo "== versions"; dpkg-query -W -f '${Package} ${Version}\n' swaylock labwc 2>&1
echo "== outputs"; in_session /usr/bin/wlr-randr 2>&1 | head -n 30
echo "== processes"; ps -o pid,ppid,sid,pgid,lstart,args -u $u | grep -E '[s]waylock|[s]wayidle|[o]nemind_display|[o]nemind_sign_in'
# A Wayland client's socket has labwc's end as its peer: count those per swaylock (the password helper has none).
lw=$(pgrep -u $u -x labwc | head -n1)
lin=$(ss -xpn 2>/dev/null | awk -v l="pid=$lw," 'index($0, l) {print $6}' | sort -u)
for p in $(any_lock); do
  peers=$(ss -xpn 2>/dev/null | awk -v q="pid=$p," 'index($0, q) {print $8}' | sort -u)
  conns=$(comm -12 <(printf '%s\n' "$lin") <(printf '%s\n' "$peers") | grep -c .)
  echo "$(cat /proc/$p/comm) $p parent=$(ps -o ppid= -p $p | tr -d ' ') wayland_connections=$conns"
done
echo "== power"; in_session /usr/bin/wlopm 2>&1 | head -n 10
echo "== stderr"
for p in $lw $(any_lock); do
  e=$(readlink /proc/$p/fd/2 2>/dev/null)
  echo "$(cat /proc/$p/comm 2>/dev/null) $p stderr=${e:-none}"
  case "$e" in /dev/tty[0-9]*) [ -n "$(printf '%s\n' "$seen" | grep -x "$e")" ] || {
    seen="$seen
$e"; echo "-- ${e} (last 40 lines)"; fold -w 160 "/dev/vcs${e#/dev/tty}" 2>/dev/null | grep -v '^[[:space:]]*$' | tail -n 40; } ;;
  esac
done
echo "== screen account journal"; journalctl -b _UID=$uid --no-pager -o short-monotonic 2>/dev/null | tail -n 40
echo "== journal"; journalctl -b -u greetd.service --no-pager -o short-monotonic 2>/dev/null | grep -iE 'swaylock|labwc|lock|output|display:' | tail -n 60
echo "== end"
"""


def f84_judge(owner, got, state):
    """F84's checks (a pure function: test/unit tests it)."""
    return owner, {"a_desktop_up": got.get("A", "").isdigit(),
                   "b_locked_at_start": got.get("B") not in (None, "", "0"),
                   "c_ready_says_locked": f84_file_in_time(got.get("RECORD")),
                   "f_nothing_opens_before_it": (bool(got.get("RECORD")) and got["RECORD"]["session"] is not None
                                                 and not got["RECORD"]["late"] and not f84_opened_before(got["RECORD"])),
                   "d_still_locked_after_boot_open": got.get("D") not in (None, "", "0"),
                   "e_locked": is_locked(state)}


def f84_evidence(out, limit=8000):
    """The probe's own output, from its first marker on (the serial echo of the command comes before it)."""
    lines = out.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == "== F84 evidence"), None)
    if start is None:
        return "no evidence marker in the probe output"
    return " | ".join(line.strip() for line in lines[start:] if line.strip())[:limit]


def f84(vm, work, owner):
    try:
        vm.mark("F84 after a reboot, with an owner who has a password, the desktop starts locked (#2330)")
        if not owner:
            record("F84", False, "harness precondition not met: F81 made no owner with a password on this disk")
            return
        with open(os.path.join(HERE, "lock_recorder.py"), encoding="utf-8") as f:
            send_file(vm, F84_RECORDER, f.read())
        reboot_and_wait(vm)
        vm.shell_ready()
        got = probe_facts(run_probe(vm, F84_BOOT, timeout=420), ("A", "B", "C"))
        try:
            early = f8x_shot(work, "f84-boot-early")   # section 58: evidence only
        except (OSError, ValueError, RuntimeError) as exc:
            early = f"unavailable: {exc}"
        compositor = {"early": compositor_share(vm, work, "f84-boot-early")}   # sections 60-61: evidence only
        recorded = run_probe(vm, F84_READ, timeout=90)
        got["RECORD"] = f84_recording(recorded)
        if got["RECORD"] is None:
            got["RECORDER"] = recorded[-600:]
        got.update(probe_facts(run_probe(vm, F84_LATER, timeout=150), ("D",)))
        state = locked_state(vm, work, "f84-boot-locked")
        compositor["later"] = compositor_share(vm, work, "f84-boot-locked")
        ok_pre, checks = f84_judge(owner, got, state)
        ok = ok_pre and all(checks.values())
        detail = f"checks={checks} facts={got} lock={state} early_shot={early} compositor={compositor}"
        if not ok:
            evidence = run_probe(vm, F84_EVIDENCE, timeout=90)
            print("F84 evidence:\n" + evidence[-8000:], flush=True)
            detail += " evidence=" + f84_evidence(evidence)
        record("F84", ok, detail)
    except Exception as exc:  # noqa: BLE001
        record("F84", False, str(exc))


# F86 (section 67, WO-71): at the lock the two brightness keys run their fixed command and no other shortcut works. QEMU
# has no code for these keys, so the guest makes a keyboard with uinput; a press then goes through libinput and labwc.
F86_KEYS = r"""
import fcntl, os, struct, sys, time
UID = int(sys.argv[1])
PY, PROGRAM = "/usr/lib/onemind/gateway/venv/bin/python3", "/usr/lib/onemind/onemind_display.py"
EV_SYN, EV_KEY = 0, 1
UI_DEV_CREATE, UI_DEV_DESTROY, UI_DEV_SETUP, UI_SET_EVBIT, UI_SET_KEYBIT = 0x5501, 0x5502, 0x405C5503, 0x40045564, 0x40045565

def commands():
    # The argument lists of every process of the screen's user.
    out = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.stat("/proc/" + pid).st_uid == UID:
                with open("/proc/" + pid + "/cmdline", "rb") as f:
                    out.append(f.read().decode("utf-8", "replace").split("\0")[:-1])
        except OSError:
            pass                                     # it ended meanwhile
    return out

def step(argv, word):
    return argv == [PY, "-I", PROGRAM, word]

def opened(argv):
    return argv[-2:] == ["/usr/lib/onemind/onemind-desktop", "files"] or any(
        os.path.basename(a).lower() == "thunar" for a in argv)

def seen(match, seconds):
    n, end = 0, time.monotonic() + seconds
    while time.monotonic() < end:
        n += any(match(argv) for argv in commands())
        time.sleep(0.01)
    return n

def key(code, down):
    for kind, c, value in ((EV_KEY, code, down), (EV_SYN, 0, 0)):
        os.write(board, struct.pack("llHHi", 0, 0, kind, c, value))

def hold(code, word):
    key(code, 1)
    n = seen(lambda argv: step(argv, word), 4)
    key(code, 0)
    time.sleep(1)
    return n

board = os.open("/dev/uinput", os.O_WRONLY)
fcntl.ioctl(board, UI_SET_EVBIT, EV_KEY)
for code in [*range(1, 128), 224, 225]:
    fcntl.ioctl(board, UI_SET_KEYBIT, code)
fcntl.ioctl(board, UI_DEV_SETUP, struct.pack("HHHH80sI", 6, 1, 1, 1, b"OneMind F86 keyboard", 0))
fcntl.ioctl(board, UI_DEV_CREATE)
try:
    time.sleep(5)                                    # udev, libinput and labwc take the new keyboard in
    print("BEFORE=%d" % sum(step(a, w) for a in commands() for w in ("brightness-up", "brightness-down")), flush=True)
    print("UP=%d" % hold(225, "brightness-up"), flush=True)
    print("DOWN=%d" % hold(224, "brightness-down"), flush=True)
    for code, down in ((125, 1), (18, 1), (18, 0), (125, 0)):
        key(code, down)
    print("OTHER=%d" % seen(opened, 8), flush=True)
finally:
    fcntl.ioctl(board, UI_DEV_DESTROY)
"""
F86_PROBE = SCREEN_ENV + r"""
modprobe uinput
locks() { sign_in | sort -n | tr '\n' ' '; }
ok LOCKA "$(locks)"
""" + PY + r""" -I /run/f86-keys.py $uid
rm -f /run/f86-keys.py
ok LOCKB "$(locks)"
ok LOG "$(journalctl -b --no-pager -o cat 2>/dev/null | grep -c 'brightness not set')"
ok PANELS "$(ls /sys/class/backlight 2>/dev/null | wc -l)"
"""


def f86_judge(owner, got, state):
    """F86's checks (a pure function: test/unit tests it)."""
    def ran(key):
        return got.get(key, "").isdigit() and int(got[key]) > 0
    return owner and bool(got.get("LOCKA")), {
        "a_quiet_before": got.get("BEFORE") == "0", "b_up_runs_its_command": ran("UP"),
        "c_down_runs_its_command": ran("DOWN"), "d_files_shortcut_opens_nothing": got.get("OTHER") == "0",
        "e_same_lock": bool(got.get("LOCKB")) and got.get("LOCKB") == got.get("LOCKA"),
        "f_locked": is_locked(state), "g_no_error_logged": got.get("LOG") == "0"}


def f86(vm, work, owner):
    try:
        vm.mark("F86 at the lock the brightness keys work and no other shortcut does (WO-71)")
        if not owner:
            record("F86", False, "harness precondition not met: F81 made no owner with a password on this disk")
            return
        send_file(vm, "/run/f86-keys.py", F86_KEYS.strip() + "\n")
        out = run_probe(vm, F86_PROBE, timeout=120)
        got = probe_facts(out, ("LOCKA", "BEFORE", "UP", "DOWN", "OTHER", "LOCKB", "LOG", "PANELS"))
        state = locked_state(vm, work, "f86-keys-locked")
        ok_pre, checks = f86_judge(owner, got, state)
        ok = ok_pre and all(checks.values())
        record("F86", ok, f"checks={checks} facts={got} lock={state}" + ("" if ok else f" output={out[-1500:]}"))
    except Exception as exc:  # noqa: BLE001
        record("F86", False, str(exc))


# F92 and F93 (section 72, WO-72). Keys go through a uinput keyboard, as in F86. Each argument is text to type, or a key
# with a leading "+" ("+enter", "+shift+tab"); "+secret" is the password, asked for with typed_secret().
F8X_TYPE = F8X_ASK + r"""
import fcntl, os, struct, time
SECRET = typed_secret() if "+secret" in sys.argv[1:] else ""
EV_SYN, EV_KEY = 0, 1
UI_DEV_CREATE, UI_DEV_DESTROY, UI_DEV_SETUP, UI_SET_EVBIT, UI_SET_KEYBIT = 0x5501, 0x5502, 0x405C5503, 0x40045564, 0x40045565
CODES = {c: k for row, first in (("1234567890", 2), ("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44))
         for k, c in enumerate(row, first)}
CODES.update({"enter": 28, "tab": 15, "shift": 42, "left": 105, "right": 106})
def key(code, down):
    for kind, c, value in ((EV_KEY, code, down), (EV_SYN, 0, 0)):
        os.write(board, struct.pack("llHHi", 0, 0, kind, c, value))
    time.sleep(0.03)
board = os.open("/dev/uinput", os.O_WRONLY)
fcntl.ioctl(board, UI_SET_EVBIT, EV_KEY)
for code in range(1, 128):
    fcntl.ioctl(board, UI_SET_KEYBIT, code)
fcntl.ioctl(board, UI_DEV_SETUP, struct.pack("HHHH80sI", 6, 1, 1, 1, b"OneMind F8x keyboard", 0))
fcntl.ioctl(board, UI_DEV_CREATE)
try:
    time.sleep(3)                                    # udev, libinput and labwc take the new keyboard in
    for word in sys.argv[1:]:
        word = SECRET if word == "+secret" else word
        for chord in [word[1:].split("+")] if word.startswith("+") else [[c] for c in word]:
            for k in chord:
                key(CODES[k], 1)
            for k in reversed(chord):
                key(CODES[k], 0)
        if word == "+enter":
            time.sleep(1.5)                          # the hub's answer
finally:
    fcntl.ioctl(board, UI_DEV_DESTROY)
"""
F92_KILL = SCREEN_ENV + r"""
read -r g p < <(""" + PY + r""" -I -c 'import json, sys
note = json.load(open(sys.argv[1]))
print(note["keeper"][0], note["window"][0])' "$rt/onemind-lock.json")
ok KEEPER "$g"; ok OLD "$p"; ok SAME "$([ -n "$p" ] && [ "$p" = "$(sign_in)" ] && echo yes)"
ok LW "$(pgrep -u $u -x labwc | head -n1)"
kill -STOP "$g" && kill -KILL "$p"
sleep 3
ok GONE "$(sign_in | xargs -r ps -o stat= -p | grep -vc '^Z')"
"""
F92_BACK = SCREEN_ENV + r"""
kill -CONT "$1"
wait_for "sign_in | grep -vx '$2'" 20
ok NEW "$(sign_in | grep -vx "$2" | head -n1)"
sleep 3
"""
F92_TWICE = SCREEN_ENV + r"""
p=$(sign_in | head -n1); kill -KILL "$p"
wait_for "sign_in | grep -vx '$p'" 20
ok SECONDNEW "$(sign_in | grep -vx "$p" | head -n1)"
sleep 3
kill -KILL "$(sign_in | head -n1)"
wait_for "pgrep -u $u -x swaylock" 40
sleep 3
ok SWAYLOCK "$(pgrep -u $u -x swaylock | wc -l)"
ok SIGNIN "$(sign_in | wc -l)"
"""
F8X_SECOND = SCREEN_ENV + r"""
ok SECOND "$(second_lock)"
"""
F8X_OPEN = SCREEN_ENV + r"""
none_left 15
ok LEFT "$(any_lock | wc -l)"
ok LW "$(pgrep -u $u -x labwc | head -n1)"
"""
F93_LOCK = SCREEN_ENV + r"""
in_session /usr/lib/onemind/onemind-display lock </dev/null >/dev/null 2>&1
ok RC "$?"
sleep 3
"""


F8X_LOG = r"""
import subprocess, sys
# A line of our own in the journal: found again later, it shows that the journal was written and read (F93).
def ran(*argv):
    return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=60).returncode
print("MARKED=%d" % (ran("logger", "-t", "onemind-f8x", sys.argv[1]) or ran("journalctl", "--sync")), flush=True)
"""
F93_JOURNAL = F8X_ASK + r"""
import subprocess
# Every field of every entry of this boot. A count is given only for a journal that was read whole and holds our lines.
secret, marks = typed_secret(), sys.argv[1:]
r = subprocess.run(["journalctl", "-b", "--no-pager", "-o", "export"], stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
found = sum(b"MESSAGE=" + m.encode() + b"\n" in r.stdout for m in marks)
print("JREAD=%d" % r.returncode)
print("JENTRIES=%d" % r.stdout.count(b"__CURSOR="))
print("JMARKS=%d/%d" % (found, len(marks)))
if r.returncode == 0 and marks and found == len(marks) and len(secret) >= 8:
    print("LOGGED=%d" % r.stdout.count(secret.encode()), flush=True)
"""
JOURNAL_FACTS = ("JREAD", "JENTRIES", "JMARKS", "LOGGED")


def journal_mark(vm):
    """Write a line of our own to the guest's journal and remember it. Raises when the journal does not take it."""
    mark = "onemind-f8x-" + os.urandom(8).hex()
    send_file(vm, "/run/f8x-log.py", F8X_LOG.strip() + "\n")
    _, out = vm.run(f"{PY} -I /run/f8x-log.py {mark}", 150)
    if probe_facts(out, ("MARKED",)).get("MARKED") != "0":
        raise RuntimeError("the guest's journal did not take the harness's line")
    vm.journal_marks = [*getattr(vm, "journal_marks", ()), mark]


def journal_clean(j):
    """True only for a journal that was read, holds entries and every line of ours, and not the password (a pure function)."""
    found, _, of = j.get("JMARKS", "").partition("/")
    return (j.get("JREAD") == "0" and j.get("JENTRIES", "").isdigit() and int(j["JENTRIES"]) > 0
            and of.isdigit() and int(of) >= 2 and found == of and j.get("LOGGED") == "0")


# Evidence of a failed displayed case (CRITERIA-TWO-SCREENS.md section 6), never judged: this boot's journal, with the
# secrets taken out in the guest, packed so that no line of it can look like an answer or a fatal sign on the console.
JOURNAL_LIMIT = 4_000_000
JOURNAL_SAVE = F8X_ASK + rf"""
import base64, gzip, re, subprocess
known = [s for s in typed_secret().split() if len(s) >= 8]
r = subprocess.run(["journalctl", "-b", "--no-pager", "-o", "short-monotonic"], stdin=subprocess.DEVNULL, capture_output=True, timeout=90)
text = r.stdout.decode("utf-8", "replace")
for s in known:
    text = text.replace(s, "[secret]")
""" + r"""
for form, instead in ((r"\bom_[A-Za-z0-9]+_[^\s\"']+", "[token]"), (r"(?i)\b(bearer|basic)\s+[^\s\"']+", r"\1 [token]"),
                      (r"(?i)((?:password|passwd|passphrase|secret|token|cookie|code|key)[\"']?\s*[:=]\s*)[^\s,;]+", r"\1[hidden]"),
                      (r"\b[0-9a-fA-F]{64}\b", "[64 hex]"), (r"\b[A-Z0-9]{4,8}(?:-[A-Z0-9]{4,8})+\b", "[code]"),
                      (r"(?<![\w-])(?=[\w-]*[0-9])(?=[\w-]*[A-Z])(?=[\w-]*[a-z])[\w-]{32,}", "[token]")):
    text = re.sub(form, instead, text)
""" + f"text = text[-{JOURNAL_LIMIT}:]\n" + r"""
print("JOURNAL-BEGIN", r.returncode)
print(base64.encodebytes(gzip.compress(text.encode())).decode(), end="")
print("JOURNAL-END", flush=True)
"""


def failed_journal(vm, work, also=None):
    """When a case failed since the last call: save this boot's journal, and what `also` names, in the work folder. Returns
    the file's name or None. Best effort: whatever goes wrong here is printed and changes no verdict."""
    seen, vm.journals_to = getattr(vm, "journals_to", 0), len(RESULTS)
    failed = [r["test"] for r in RESULTS[seen:] if r["verdict"] != "PASS"]
    if not failed:
        return None
    name, watching = f"journal-{'-'.join(failed)}.txt", vm.failfast
    secrets = [s for s in (getattr(vm, "owner_password", ""), *TOKEN.findall(vm.since(0))) if s]
    text = "".join(f"== the {what}\n{said}\n" for what, said in (also or {}).items())
    try:
        vm.failfast = False   # the failure itself may be a fatal sign that is still on the console
        if not vm.proc or vm.proc.poll() is not None:
            raise RuntimeError("the guest is off")
        send_file(vm, "/run/f8x-journal.py", JOURNAL_SAVE.strip() + "\n")
        _, out = run_with_secret(vm, f"{PY} -I /run/f8x-journal.py", " ".join(secrets) or "none", 150)
        found = re.search(r"JOURNAL-BEGIN (\d+)\s+(.*?)JOURNAL-END", out, re.S)
        if not found:
            raise RuntimeError("the guest gave no journal")
        journal = gzip.decompress(base64.b64decode(re.sub(r"\s", "", found[2]), validate=True)).decode("utf-8", "replace")
        text += f"== the journal of this boot (journalctl ended with {found[1]})\n{journal}"
    except Exception as exc:  # noqa: BLE001
        text += f"== no journal: {type(exc).__name__}: {exc}\n"
    finally:
        vm.failfast = watching
    if any(s in text for s in secrets):
        print(f"evidence of {', '.join(failed)}: not saved, a secret was still in it", flush=True)
        return None
    with open(os.path.join(work, name), "w", encoding="utf-8") as f:
        f.write(text)
    print(f"evidence of {', '.join(failed)}: {name}, {len(text)} characters", flush=True)
    return name


def f8x_type(vm, *words):
    """Type at the screen; "+secret" stands for the owner's password, which reaches the guest on standard input."""
    cmd = f"modprobe uinput; {PY} -I /run/f8x-type.py " + " ".join(shlex.quote(w) for w in words)
    code, _ = run_with_secret(vm, cmd, vm.owner_password, 90) if "+secret" in words else vm.run(cmd, 90)
    if code != 0:
        raise RuntimeError(f"the keyboard helper ended with {code}")


def f92_judge(owner, start, killed, blank, back, state, twice, second, shot, opened):
    """F92's checks (a pure function: test/unit tests it)."""
    pre = owner and is_locked(start) and killed.get("KEEPER", "").isdigit() and killed.get("SAME") == "yes"
    return pre, {
        "a_blank_while_nothing_can_lock": killed.get("GONE") == "0" and blank is not None and blank >= LOCKED_SHARE,
        "b_a_new_sign_in_screen_locks": bool(back.get("NEW")) and is_locked(state),
        "c_then_swaylock": (bool(twice.get("SECONDNEW")) and twice.get("SWAYLOCK") not in (None, "", "0")
                            and twice.get("SIGNIN") == "0" and second == "2" and shot is not None and shot[0] >= LOCKED_SHARE),
        "d_the_password_opens_swaylock": (opened.get("LEFT") == "0" and bool(killed.get("LW"))
                                          and opened.get("LW") == killed.get("LW"))}


def f92(vm, work, owner):
    try:
        vm.mark("F92 the sign-in program dies: the screen stays locked, then swaylock (WO-72)")
        if not owner:
            record("F92", False, "harness precondition not met: F81 made no owner with a password on this disk")
            return
        send_file(vm, "/run/f8x-type.py", F8X_TYPE.strip() + "\n")
        journal_mark(vm)   # before the password is first typed in this boot
        start = locked_state(vm, work, "f92-start")
        killed = probe_facts(run_probe(vm, F92_KILL, timeout=60), ("KEEPER", "OLD", "SAME", "LW", "GONE"))
        if killed.get("SAME") != "yes" or not killed.get("KEEPER", "").isdigit():
            record("F92", False, f"harness precondition not met: the keeper's note does not name the sign-in program: {killed}")
            return
        blank = sign_in_measures(f8x_image(work, "f92-killed"))["single"]
        back = probe_facts(run_probe(vm, F92_BACK, f"{killed['KEEPER']} {killed['OLD']}", timeout=60), ("NEW",))
        state = locked_state(vm, work, "f92-again")
        twice = probe_facts(run_probe(vm, F92_TWICE, timeout=120), ("SECONDNEW", "SWAYLOCK", "SIGNIN"))
        shot = f8x_shot(work, "f92-swaylock")
        second = probe_facts(run_probe(vm, F8X_SECOND, timeout=60), ("SECOND",)).get("SECOND")
        f8x_type(vm, "+secret", "+enter")
        opened = probe_facts(run_probe(vm, F8X_OPEN, timeout=60), ("LEFT", "LW"))
        ok_pre, checks = f92_judge(owner, start, killed, blank, back, state, twice, second, shot, opened)
        record("F92", ok_pre and all(checks.values()),
               f"precondition={ok_pre} checks={checks} start={start} killed={killed} single_colour={blank} back={back} lock={state} "
               f"twice={twice} second_lock={second} shot={shot} opened={opened}")
    except Exception as exc:  # noqa: BLE001
        record("F92", False, str(exc))


def f93_judge(owner, rc, rest, wrong, left, shot, journal):
    """F93's checks (a pure function: test/unit tests it)."""
    return owner, {"a_locks": rc == "0" and is_locked(rest),
                   "b_a_wrong_password_opens_nothing": is_locked(wrong) and is_locked(rest) and wrong["program"] == rest["program"],
                   "c_the_owners_password_opens": left == "0" and shows_no_lock(shot),
                   "d_the_password_is_not_in_the_journal": journal_clean(journal)}


def f93(vm, work, owner):
    try:
        vm.mark("F93 a name and a password open the screen, a wrong password does not (WO-72)")
        if not owner:
            record("F93", False, "harness precondition not met: F81 made no owner with a password on this disk")
            return
        send_file(vm, "/run/f8x-type.py", F8X_TYPE.strip() + "\n")
        rc = probe_facts(run_probe(vm, F93_LOCK, timeout=90), ("RC",)).get("RC")
        rest = locked_state(vm, work, "f93-at-rest")
        answers = hub_answers(vm)
        f8x_type(vm, "notthepassword", "+enter")
        time.sleep(5)
        wrong = locked_state(vm, work, "f93-wrong-password")
        vm.wrong_answers = (answers, hub_answers(vm))   # evidence only: for the pictures
        f8x_type(vm, "+secret", "+enter")
        left = probe_facts(run_probe(vm, F8X_OPEN, timeout=60), ("LEFT",)).get("LEFT")
        time.sleep(3)
        shot = f8x_shot(work, "f93-open")
        journal_mark(vm)   # after it was last typed
        send_file(vm, "/run/f93-journal.py", F93_JOURNAL.strip() + "\n")
        _, out = run_with_secret(vm, f"{PY} -I /run/f93-journal.py " + " ".join(vm.journal_marks), vm.owner_password, 180)
        journal = probe_facts(out, JOURNAL_FACTS)
        ok_pre, checks = f93_judge(owner, rc, rest, wrong, left, shot, journal)
        record("F93", ok_pre and all(checks.values()), f"checks={checks} exit={rc} rest={rest} wrong={wrong} left={left} "
               f"shot={shot} journal={journal}")
    except Exception as exc:  # noqa: BLE001
        record("F93", False, str(exc))


# Section 72, evidence only: does each picture show what its name says? The parts are read from the pixels, and the hub's
# own answers (its access log) say what the screen was told. A picture that cannot be proven is kept and says so.
def form_measures(width, height, pixels):
    """What the sign-in screen's form shows (a pure function: test/unit tests it): how many text fields, how many separate
    bright marks (letters, dots or the cursor) in each, and the pixels of the "bad" and the "wait" colour."""
    field, least = (0x17, 0x18, 0x1B), 150
    rows = [pixels[3 * width * y:3 * width * (y + 1)] for y in range(height)]

    def field_columns(row):
        return [x for x in range(width) if all(abs(row[3 * x + k] - field[k]) <= 3 for k in range(3))]
    bands, open_band = [], None
    for y, row in enumerate(rows):
        there = field_columns(row)
        if len(there) >= least:
            open_band = [open_band[0], y, min(open_band[2], there[0]), max(open_band[3], there[-1])] if open_band else \
                [y, y, there[0], there[-1]]
        elif open_band:
            bands.append(open_band)
            open_band = None
    marks = []
    for top, bottom, left, right in (b for b in bands if b[1] - b[0] >= 20):
        lit = [any(min(rows[y][3 * x:3 * x + 3]) >= 0xC0 for y in range(top, bottom + 1)) for x in range(left, right + 1)]
        marks.append(sum(1 for k, on in enumerate(lit) if on and not (k and lit[k - 1])))
    every = colours(pixels)
    return {"fields": marks, "bad": of_colours(every, [(0xFF, 0x6A, 0x6F)]), "wait": of_colours(every, [(0xF2, 0xB4, 0x5A)])}


# name: (what the form must show, what the hub must have answered meanwhile). Marks: at rest at most the cursor.
PICTURES = {
    "at rest": (lambda f: len(f["fields"]) == 1 and f["fields"][0] <= 1 and f["bad"] < 20 and f["wait"] < 20, None),
    "someone else": (lambda f: len(f["fields"]) == 2 and f["fields"][0] >= 3 and f["fields"][1] <= 1 and f["bad"] < 20
                     and f["wait"] < 20, None),
    "typing": (lambda f: len(f["fields"]) == 2 and f["fields"][0] >= 3 and f["fields"][1] >= 8 and f["bad"] < 20
               and f["wait"] < 20, None),
    "wrong password": (lambda f: len(f["fields"]) == 1 and f["fields"][0] <= 1 and f["bad"] >= 100 and f["wait"] < 20, "401"),
    "waiting": (lambda f: f["wait"] >= 100 and f["bad"] < 20, "429"),
    "1366 by 768": (lambda f: bool(f["fields"]), None),
}


def picture_problems(name, size, shown, form, before, after, mode=None):
    """Why the picture is not proven to show `name`, [] when it is (a pure function: test/unit tests it). before and after:
    the hub's answers so far, {"401": n, "429": n}; mode: the output's mode, for the picture taken at another size."""
    looks, answer = PICTURES[name]
    problems = [] if shown else ["not the sign-in picture"]
    if not looks(form):
        problems.append("the form does not show it")
    if answer and not (before and after and after.get(answer, 0) > before.get(answer, 0)):
        problems.append(f"the hub gave no new {answer}")
    if name == "1366 by 768" and not (tuple(size) == (1366, 768) and mode == "1366x768"):
        problems.append(f"the picture is {size[0]}x{size[1]} and the output's mode {mode}")
    return problems


def png_pixels(data):
    """(width, height, RGB pixels) of an 8-bit RGB or RGBA PNG that is not interlaced, as grim writes it."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    at, head, packed = 8, None, b""
    while at < len(data):
        size, kind = int.from_bytes(data[at:at + 4], "big"), data[at + 4:at + 8]
        body = data[at + 8:at + 8 + size]
        head = body if kind == b"IHDR" else head
        packed += body if kind == b"IDAT" else b""
        at += 12 + size
    width, height = int.from_bytes(head[:4], "big"), int.from_bytes(head[4:8], "big")
    step = {2: 3, 6: 4}.get(head[9])
    if head[8] != 8 or step is None or head[12]:
        raise ValueError("a kind of PNG this does not read")
    raw, line, out = zlib.decompress(packed), width * step, bytearray()
    if len(raw) != height * (line + 1):
        raise ValueError("the PNG is incomplete")
    above = bytearray(line)
    for y in range(height):
        kind, row = raw[y * (line + 1)], bytearray(raw[y * (line + 1) + 1:(y + 1) * (line + 1)])
        for k in range(line):
            a, b, c = row[k - step] if k >= step else 0, above[k], above[k - step] if k >= step else 0
            if kind == 1:
                add = a
            elif kind == 2:
                add = b
            elif kind == 3:
                add = (a + b) // 2
            elif kind == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                add = a if pa <= pb and pa <= pc else b if pb <= pc else c
            else:
                break
            row[k] = (row[k] + add) & 255
        above = row
        out += row if step == 3 else b"".join(row[k:k + 3] for k in range(0, line, 4))
    return width, height, bytes(out)


F8X_ANSWERS = SCREEN_ENV + r"""
log=$(journalctl -b -u onemind-gateway.service --no-pager -o cat) && for code in 401 429; do
  ok "A$code" "$(printf '%s\n' "$log" | grep -cE "POST /v1/auth/screen/unlock HTTP/[0-9.]+\" $code")"
done
"""
F8X_1366 = SCREEN_ENV + r"""
mode() { in_session /usr/bin/wlr-randr --json | """ + PY + r""" -I -c '
import json, sys
o = [o for o in json.load(sys.stdin) if o.get("enabled")][0]
m = [m for m in o["modes"] if m.get("current")]
print(o["name"], "%dx%d" % (m[0]["width"], m[0]["height"]) if m else "none")'; }
in_session /usr/bin/wlr-randr --output "$(mode | cut -d' ' -f1)" --custom-mode 1366x768
sleep 5
ok MODE "$(mode | cut -d' ' -f2)"
"""


def hub_answers(vm):
    """How often the hub answered 401 and 429 to the sign-in screen in this boot, or None (evidence only)."""
    try:
        got = probe_facts(run_probe(vm, F8X_ANSWERS, timeout=60), ("A401", "A429"))
        return {k[1:]: int(v) for k, v in got.items()} if len(got) == 2 else None
    except Exception:  # noqa: BLE001  (evidence never fails a test)
        return None


def sign_in_pictures(vm, work, owner):
    """Section 72, evidence only: the sign-in screen for people to look at, and whether each picture is proven to show what
    its name says (sign-in-pictures.json). Never a test result."""
    listed = []

    def keep(name, file, before=None, after=None, mode=None, picture=None):
        try:
            width, height, pixels = picture or read_ppm(os.path.join(work, file))
            path = os.path.join(work, file)
            if picture:
                with open(path, "wb") as f:
                    f.write(b"P6\n%d %d\n255\n" % (width, height) + pixels)
            form, measures = form_measures(width, height, pixels), sign_in_measures(path)
            problems = picture_problems(name, (width, height), sign_in_shown(measures), form, before, after, mode)
            listed.append({"picture": name, "file": file, "size": f"{width}x{height}", "proven": not problems,
                           "problems": problems, "form": form, "measures": measures})
        except (OSError, ValueError, TypeError) as exc:
            listed.append({"picture": name, "file": file, "proven": False, "problems": [f"no picture: {exc}"]})
    try:
        if owner:
            keep("at rest", "f93-at-rest.ppm")
            keep("wrong password", "f93-wrong-password.ppm", *getattr(vm, "wrong_answers", (None, None)))
            run_probe(vm, F93_LOCK, timeout=90)
            f8x_type(vm, "+shift+tab", "+enter", "maria")   # back onto the last tile, "Someone else"; Enter chooses it
            f8x_image(work, "sign-in-someone-else")
            keep("someone else", "sign-in-someone-else.ppm")
            f8x_type(vm, "+tab", "abcdefgh")
            f8x_image(work, "sign-in-typing")
            keep("typing", "sign-in-typing.ppm")
            before = hub_answers(vm)
            f8x_type(vm, *["wrong", "+enter"] * 11)
            f8x_image(work, "sign-in-waiting")
            keep("waiting", "sign-in-waiting.ppm", before, hub_answers(vm))
            # The compositor's own picture, not QEMU's: QEMU's standard VGA shows a width rounded down to a multiple of 8
            # (hw/display/vga.c, vbe_fixup_regs), so its screenshot of this mode would be 1360 wide.
            mode = probe_facts(run_probe(vm, F8X_1366, timeout=60), ("MODE",)).get("MODE")
            compositor_share(vm, work, "sign-in-1366x768")
            with open(os.path.join(work, "sign-in-1366x768-compositor.png"), "rb") as f:
                picture = png_pixels(f.read())
            keep("1366 by 768", "sign-in-1366x768.ppm", mode=mode, picture=picture)
    except Exception as exc:  # noqa: BLE001  (evidence never fails a test)
        print(f"sign-in pictures (section 72, evidence only) stopped: {exc}", flush=True)
    seen = {p["picture"] for p in listed}
    listed += [{"picture": n, "proven": False, "problems": ["not taken"]} for n in PICTURES if n not in seen]
    with open(os.path.join(work, "sign-in-pictures.json"), "w") as f:
        json.dump(listed, f, indent=2)
    for p in listed:
        print(f"sign-in picture (section 72, evidence only) {p['picture']}: "
              + ("proven" if p["proven"] else "NOT PROVEN, " + "; ".join(p["problems"])), flush=True)
    return listed


# Section 64, evidence only (never judged, never recorded as a test): does the screen's "OneMind is starting" page reach
# the dashboard in the image's own Chromium, with the session's own managed policies? Run once after F36. The marker is
# in the path (section 66): the gateway's log holds no query.
STARTING_PROBE = SCREEN_ENV + r"""
lw=$(pgrep -u $u -x labwc | head -n1)
n=$(date +%s%N | tail -c 10)
page="file:///usr/share/onemind/screen/starting.html?next=%2Ff8xprobe-$n%3Fkiosk%3D1"
as_session() { nsenter --target "$lw" --mount setpriv --reuid=$u --regid=$u --clear-groups \
  env -i HOME=/home/$u XDG_RUNTIME_DIR="$rt" "$@"; }
flags="--headless --no-first-run --no-default-browser-check --disable-gpu --password-store=basic"
echo "== starting probe"
echo "VERSION=$(as_session /usr/bin/chromium --version 2>&1 | head -n1)"
since=$(date '+%Y-%m-%d %H:%M:%S')
# 1. The page runs for 20 s; the gateway's access log shows its /healthz fetches and whether it navigated (marker).
err=$(mktemp)
as_session timeout 20 /usr/bin/chromium $flags --user-data-dir="$rt/f8x-probe-a" "$page" >/dev/null 2>"$err"
echo "RUN_EXIT=$?"
sleep 2
log=$(journalctl -u onemind-gateway.service --since "$since" --no-pager -o cat 2>/dev/null)
echo "HEALTHZ=$(printf '%s\n' "$log" | grep -c 'GET /healthz')"
echo "NAVIGATED=$(printf '%s\n' "$log" | grep -c "GET /f8xprobe-$n ")"
printf '%s\n' "$log" | grep -E 'GET /healthz|f8xprobe' | tail -n 8
echo "-- chromium stderr (last 25 lines)"; tail -n 25 "$err"
# 2. The DOM title at the end (Chromium dumps at load or after --timeout, whichever its headless mode does).
dom=$(as_session timeout 40 /usr/bin/chromium $flags --user-data-dir="$rt/f8x-probe-b" --timeout=20000 --dump-dom "$page" 2>/dev/null)
echo "DUMP_EXIT=$?"
echo "TITLE=$(printf '%s' "$dom" | grep -o '<title>[^<]*</title>' | head -n1 | sed 's/<[^>]*>//g')"
rm -rf "$err" "$rt/f8x-probe-a" "$rt/f8x-probe-b"
echo "== starting probe end"
"""


def starting_probe_text(out, limit=6000):
    """Section 64: the probe's output between its markers, or '' (a pure function: test/unit tests it)."""
    m = re.search(r"^== starting probe\s*$(.*?)^== starting probe end\s*$", out, re.M | re.S)
    return m.group(1).strip()[:limit] if m else ""


def starting_probe(vm, work):
    """Section 64: evidence only, never a test result; any failure is kept as text."""
    try:
        text = starting_probe_text(run_probe(vm, STARTING_PROBE, timeout=150)) or "no probe output"
    except Exception as exc:  # noqa: BLE001  (evidence never fails a test)
        text = f"probe did not run: {exc}"
    with open(os.path.join(work, "starting-probe.txt"), "w") as f:
        f.write(text + "\n")
    print("Starting-page probe (section 64, evidence only):\n" + text, flush=True)
    return text


# F85 (section 57): a fresh box, no seed so no role and no owner, shows the setup page and never locks. The precondition
# is the console line first boot prints when it waits for the wizard.
FRESH = r"ONEMIND-FIRSTBOOT: not configured; waiting for the setup wizard"
F85_FRESH = SCREEN_ENV + r"""
s=$SECONDS; p=; r=
while [ $((SECONDS - s)) -lt 300 ]; do
  p=$(pgrep -u $u -x labwc | head -n1)
  [ -n "$p" ] && r=$(tr '\0' '\n' < /proc/$p/environ 2>/dev/null | sed -n 's/^ONEMIND_SCREEN_READY=//p' | head -n1)
  [ -n "$r" ] && [ -f "$r" ] && break
  sleep 1
done
ok A "$p:$([ -n "$r" ] && [ -f "$r" ] && echo ready)"
ok B "$(head -n1 "$r" 2>/dev/null)"
ok CMODE "$(stat -c %a /data/onemind/firstboot 2>/dev/null || echo absent)"
ok CSTAT "$(as_screen stat /data/onemind/firstboot/state.json 2>&1 >/dev/null | grep -o 'No such file or directory\|Permission denied' | head -n1)"
sleep 60
ok D "$(any_lock | wc -l)"
c=$(cat /run/onemind/setup-code 2>/dev/null)
ok ECODE "$([ -n "$c" ] && echo yes || echo no)"
ok E "$([ -n "$c" ] && as_screen curl -s http://127.0.0.1:8080/ | grep -cF "$c")"
"""


def f85_judge(fresh, got, shot):
    """F85's checks (a pure function: test/unit tests it)."""
    hits = got.get("E", "")
    return fresh, {"a_desktop_up": bool(re.fullmatch(r"\d+:ready", got.get("A", ""))),
                   "b_ready_says_open": got.get("B", "").startswith("open"),
                   "c_screen_sees_no_state": (got.get("CMODE") in ("711", "absent")
                                              and got.get("CSTAT") == "No such file or directory"),
                   "d_no_lock": got.get("D") == "0",
                   "e_setup_code_on_the_page": got.get("ECODE") == "yes" and hits.isdigit() and int(hits) > 0,
                   "f_no_lock_on_the_screen": shot is not None and shot[0] < 0.5 and not any(shot[2:])}


def f85(vm, work):
    """Boot the disk once without the seed (a fresh box), then put the seed back for F36-F84 (section 57)."""
    seed = os.path.join(work, "seed.img")
    aside = seed + ".f85"
    try:
        vm.mark("F85 a fresh box with no role and no owner shows the setup page and never locks (#2330)")
        os.replace(seed, aside)
        desktop_display(vm, os.path.abspath(os.path.join(work, "f36.qmp")))
        vm.start()
        vm.expect(FRESH, 900)
        vm.shell_ready()
        got = probe_facts(run_probe(vm, F85_FRESH, timeout=600), ("A", "B", "CMODE", "CSTAT", "D", "ECODE", "E"))
        shot = f8x_shot(work, "f85-fresh-setup")
        ok_pre, checks = f85_judge(True, got, shot)
        record("F85", ok_pre and all(checks.values()), f"checks={checks} facts={got} shot={shot}")
    except Exception as exc:  # noqa: BLE001
        record("F85", False, str(exc))
    finally:
        failed_journal(vm, work)
        if vm.proc and vm.proc.poll() is None:
            vm.poweroff()
        if os.path.exists(aside):
            os.replace(aside, seed)


# F90 and F91 (section 71, WO-101): a box with a role and no owner never stays black or locked. After F68 and before
# F81 makes the first owner. The hub's slow start is a runtime drop-in, gone again before F91.
F90_SLOW, F90_LOOK = 240, 200
F90_SLOW_HUB = SCREEN_ENV + r"""
slow=$1 look=$2
health() { curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:8080/healthz; }
drop=/run/systemd/system/onemind-gateway.service.d
mkdir -p $drop
printf '[Service]\nTimeoutStartSec=900\nExecStartPre=+/usr/bin/sleep %s\n' "$slow" > $drop/90-f90.conf
systemctl daemon-reload
systemctl restart --no-block onemind-gateway.service
t=$SECONDS
until [ "$(health)" != 200 ] || [ $((SECONDS - t)) -ge 30 ]; do sleep 1; done
lw=$(pgrep -u $u -x labwc | head -n1)
ready=$rt/f90-screen-ready
in_session env LABWC_PID="$lw" ONEMIND_SCREEN_READY="$ready" /usr/lib/onemind/onemind-display boot-lock
ok A "$?:$(cat "$ready" 2>/dev/null)"
in_session env LABWC_PID="$lw" ONEMIND_SCREEN_READY="$ready" /usr/lib/onemind/onemind-display boot-open >/dev/null 2>&1 &
left=$((look - (SECONDS - t))); [ "$left" -le 0 ] || sleep "$left"
ok B "$(sign_in | wc -l):$(health):$((SECONDS - t))"
until [ "$(health)" = 200 ] || [ $((SECONDS - t)) -ge 420 ]; do sleep 1; done
ok C "$(health):$((SECONDS - t))"
l=$SECONDS
none_left 60
ok D "$(any_lock | wc -l):$((SECONDS - l))"
rm -f $drop/90-f90.conf "$ready"
systemctl daemon-reload
"""


def f90_judge(got, shot):
    """F90's checks (a pure function: test/unit tests it)."""
    def numbers(key, count):
        parts = got.get(key, "").split(":")
        return [int(p) for p in parts] if len(parts) == count and all(p.isdigit() for p in parts) else [-1] * count
    locks, health, looked = numbers("B", 3)
    answered, after = numbers("C", 2)
    left, _ = numbers("D", 2)
    return {"a_locked_at_the_start": got.get("A") == "0:locked",
            "b_still_locked_while_the_hub_starts": locks > 0 and health != 200 and F90_LOOK <= looked < F90_SLOW,
            "c_the_hub_took_four_minutes": answered == 200 and F90_SLOW <= after <= 420,
            "d_then_the_lock_opened": left == 0,
            "e_the_desktop_shows": shot is not None and not shot[1] and shot[0] < 0.5 and not any(shot[2:])}


def f90(vm, work):
    vm.mark("F90 the start-up lock waits for a hub that needs four minutes for its first answer (WO-101)")
    try:
        got = probe_facts(run_probe(vm, F90_SLOW_HUB, args=f"{F90_SLOW} {F90_LOOK}", timeout=660), ("A", "B", "C", "D"))
        time.sleep(5)
        shot = f8x_shot(work, "f90-after-a-slow-hub")
        checks = f90_judge(got, shot)
        record("F90", all(checks.values()), f"checks={checks} facts={got} shot={shot}")
    except Exception as exc:  # noqa: BLE001
        record("F90", False, str(exc))


def f91_result(out):   # and F94's
    """lock_rounds.py's last line, or {} (a pure function: test/unit tests it)."""
    found = re.findall(r"^LOCK_ROUNDS=(\{.*\})\s*$", out, re.M)
    try:
        return json.loads(found[-1]) if found else {}
    except ValueError:
        return {}


def lock_rounds(vm, options=""):
    """Run lock_rounds.py in the guest as the screen account: (its result, the output)."""
    with open(os.path.join(HERE, "lock_rounds.py"), encoding="utf-8") as f:
        send_file(vm, "/run/f91-lock-rounds.py", f.read())
    out = run_probe(vm, SCREEN_ENV + "cd /; as_screen env -i PATH=/usr/bin:/bin /usr/bin/python3 -I "
                    f"/run/f91-lock-rounds.py {options} 2>/run/f91.err; tail -n 20 /run/f91.err; "
                    "rm -f /run/f91-lock-rounds.py /run/f91.err", timeout=2400)
    return f91_result(out), out


def f91(vm):
    vm.mark("F91 100 lifts of the lock on a busy machine, with the image's labwc and swaylock (WO-101)")
    try:
        got, out = lock_rounds(vm)
        checks = got.get("checks") or {}
        record("F91", len(checks) == 3 and all(v is True for v in checks.values()) and got.get("rounds") == 100,
               f"{got or out[-600:]}")
    except Exception as exc:  # noqa: BLE001
        record("F91", False, str(exc))


def f94(vm):
    vm.mark("F94 30 rounds with the sign-in screen on a busy machine: nothing that was open shows (WO-72)")
    try:
        got, out = lock_rounds(vm, "--sign-in --rounds 30")
        checks = got.get("checks") or {}
        record("F94", len(checks) == 4 and all(v is True for v in checks.values()) and got.get("rounds") == 30,
               f"{got or out[-600:]}")
    except Exception as exc:  # noqa: BLE001
        record("F94", False, str(exc))


# F95 (section 72): the sign-in screen's own clock() in one process, before and after the box's time zone changes.
F95_ZONES = ("America/New_York", "Pacific/Auckland")
F95_CLOCK = r"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("sign_in", "/usr/lib/onemind/onemind_sign_in.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
for line in sys.stdin:                                   # each line is a moment, in seconds
    print(json.dumps(mod.clock(int(line))), flush=True)
"""
F95_DRIVE = r"""
import importlib.util, json, os, subprocess, sys
LINK, ZONES = "/data/state/localtime", sys.argv[1:]
spec = importlib.util.spec_from_file_location("onemind_display", "/usr/lib/onemind/onemind_display.py")
disp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disp)
def zone(target):
    if os.path.lexists(LINK + ".f95"):
        os.unlink(LINK + ".f95")
    os.symlink(target, LINK + ".f95")
    os.replace(LINK + ".f95", LINK)
def date(at, name):
    form = "+%H:%M|%A, %B %-d"
    out = subprocess.run(["date", "-d", "@%d" % at, form], env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TZ": name},
                         capture_output=True, text=True, timeout=30).stdout
    return out.strip().split("|")
was = os.readlink(LINK)
got = {"etc": os.readlink("/etc/localtime"), "was": was, "said": [], "date": []}
try:
    zone("/usr/share/zoneinfo/" + ZONES[0])
    env = disp.sign_in_env({})
    p = subprocess.Popen(["setpriv", "--reuid=onemind-kiosk", "--regid=onemind-kiosk", "--clear-groups", "/usr/bin/python3",
                          "-I", "-B", "/run/f95-clock.py"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for name in ZONES:
        zone("/usr/share/zoneinfo/" + name)
        at = int(__import__("time").time())
        p.stdin.write("%d\n" % at)
        p.stdin.flush()
        got["said"].append(json.loads(p.stdout.readline()))
        got["date"].append(date(at, name))
    p.stdin.close()
    got["exit"] = p.wait(30)
finally:
    zone(was)
got["back"] = os.readlink(LINK) == was
print("F95=" + json.dumps(got), flush=True)
"""


def f95_judge(got):
    """F95's checks (a pure function: test/unit tests it)."""
    said, date = got.get("said") or [], got.get("date") or []
    whole = (len(said) == len(date) == 2 and all(len(x) == 2 and all(x) for x in [*said, *date])
             and got.get("etc") == "/data/state/localtime" and "zoneinfo/" in (got.get("was") or "") and got.get("exit") == 0
             and got.get("back") is True)
    return {"a_the_zone_at_the_start": whole and said[0] == date[0], "b_the_zone_after_a_change": whole and said[1] == date[1],
            "c_the_two_differ": whole and said[0] != said[1]}


def f95(vm):
    vm.mark("F95 the sign-in screen's clock follows the box's time zone while it runs (WO-72)")
    try:
        send_file(vm, "/run/f95-clock.py", F95_CLOCK.strip() + "\n")
        send_file(vm, "/run/f95-drive.py", F95_DRIVE.strip() + "\n")
        _, out = vm.run(f"chmod 644 /run/f95-clock.py; /usr/bin/python3 -I -B /run/f95-drive.py {' '.join(F95_ZONES)}; "
                        "rm -f /run/f95-clock.py /run/f95-drive.py", 120)
        found = re.findall(r"^F95=(\{.*\})\s*$", out, re.M)
        got = json.loads(found[-1]) if found else {}
        checks = f95_judge(got)
        record("F95", all(checks.values()), f"checks={checks} facts={got or out[-600:]}")
    except Exception as exc:  # noqa: BLE001
        record("F95", False, str(exc))


# F96 (section 74, WO-135): the hub is held back, the image starts its screen again, and the starting page that the
# session's own browser then shows opens the dashboard once the hub answers. The last check: it ends F84's session.
# --no-block: the apply unit also restarts onemind-kiosk.service, which is ordered after the hub, so its end waits for
# the hub that is held here. APPLY therefore only says that the start was queued; screen_browser.py waits for the browser.
F96_HOLD = SCREEN_ENV + r"""
drop=/run/systemd/system/onemind-gateway.service.d
mkdir -p $drop; rm -f /run/f96-go
printf '[Service]\nTimeoutStartSec=1200\nExecStartPre=+/bin/sh -c "until [ -e /run/f96-go ]; do sleep 0.2; done"\n' > $drop/96-f96.conf
systemctl daemon-reload
systemctl restart --no-block onemind-gateway.service
wait_for '[ "$(systemctl show -p ActiveState --value onemind-gateway.service)" = activating ]' 60
ok HELD "$(cut -d' ' -f1 /proc/uptime)"
systemctl start --no-block onemind-kiosk-apply.service
ok APPLY "$?"
"""
F96_LIFT = SCREEN_ENV + r"""
locks() { pgrep -u $u -x 'onemind-sign-in|swaylock'; }
for p in $(locks); do
  [ "$(cat /proc/$(ps -o ppid= -p $p | tr -d ' ')/comm 2>/dev/null)" = swaylock ] || kill -USR1 $p
done
wait_for "! locks" 10
sleep 2
ok LOCKS "$(locks | wc -l)"
ok HEALTH "$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:8080/healthz)"
"""
F96_EVIDENCE = SCREEN_ENV + r"""
echo "== F96 evidence"
ps -o pid,ppid,etimes,comm -u $u | grep -E '[c]hromium|[l]abwc|[s]waylock|[s]ign-in'
journalctl -b -u onemind-gateway.service --no-pager -o short-monotonic 2>/dev/null | grep -a 'GET /' | tail -n 15
e=$(readlink /proc/$(pgrep -u $u -x labwc | head -n1)/fd/2)
echo "stderr=$e"
case "$e" in /dev/tty[0-9]*) fold -w 160 "/dev/vcs${e#/dev/tty}" 2>/dev/null | grep -v '^[[:space:]]*$' | tail -n 30 ;; esac
echo "== F96 evidence end"
"""
STARTING_RING = (0x24, 0x37, 0x3B)
BAR_HEIGHT = 34   # the box's own bar ("height" in etc/xdg/waybar/onemind.conf; test/unit holds the two equal)


def shows_starting_page(image):
    """Section 74: the ring of starting.html is on the screenshot (a pure function: test/unit tests it)."""
    with open(image, "rb") as f:
        if f.readline() != b"P6\n":
            raise ValueError("screenshot is not a binary PPM")
        width, _ = map(int, f.readline().split())
        f.readline()
        pixels = f.read()[3 * width * BAR_HEIGHT:]   # the bar lies over the page: the edges of its text have the ring's colour
    ring = [i // 3 for i in range(0, len(pixels) - 2, 3)
            if all(abs(pixels[i + k] - STARTING_RING[k]) <= 3 for k in range(3))]
    if not 150 <= len(ring) <= 700:
        return False
    xs, ys = [i % width for i in ring], [i // width for i in ring]
    return all(70 <= max(v) - min(v) + 1 <= 100 for v in (xs, ys))


def f96_picture(vm, work, name):
    """Lift the lock, take the screenshot, and say what is on it: {starting, flat, locked, locks, health}."""
    got = probe_facts(run_probe(vm, F96_LIFT, timeout=60), ("LOCKS", "HEALTH"))
    share, flat = f8x_shot(work, name)[:2]
    return {"starting": shows_starting_page(os.path.join(work, f"{name}.ppm")), "flat": flat,
            "locked": round(share, 4), "locks": got.get("LOCKS"), "health": got.get("HEALTH")}


def f96_judge(held, before, picture, after, last):
    """F96's checks (a pure function: test/unit tests it). before: screen_browser.py's answer to `younger`, while the hub
    is held; after: its answer to `watch`; picture and last: f96_picture's before and after the hub was let go."""
    ours = before.get("browsers") or []
    ours = ours[0] if len(ours) == 1 else {}
    first, asked = after.get("first"), after.get("asked") or []
    moved = screen_browser.opened(asked, first, after.get("ports") or []) if first is not None else None
    ends = [(b["pid"], b["start"]) for b in after.get("browsers") or []]
    return {
        "a_started_with_the_starting_page": (held is not None and before.get("in_time") is True
                                             and ours.get("start", 0) > (held or 0)
                                             and screen_browser.STARTING_ARG in ours.get("argv", [])),
        "b_the_starting_page_shows": (picture.get("starting") is True
                                      and picture.get("health") not in (None, "", "200")),
        "c_it_asked_for_the_dashboard": moved is not None and moved - first <= 60,
        "d_the_same_browser": bool(ours) and ends == [(ours.get("pid"), ours.get("start"))],
        "e_the_starting_page_is_gone": (last.get("starting") is False and last.get("flat") is False
                                        and last.get("locked", 1) < LOCKED_SHARE and last.get("locks") == "0")}


def f96(vm, work):
    try:
        vm.mark("F96 the hub is slow: the starting page opens the dashboard once it answers (WO-135)")
        got = probe_facts(run_probe(vm, F96_HOLD, timeout=120), ("HELD", "APPLY"))
        held = float(got["HELD"]) if re.fullmatch(r"\d+\.\d+", got.get("HELD", "")) else None
        before = screen_browser_run(vm, f"younger {held or 0} 180", 300)
        end = time.time() + 60
        picture = f96_picture(vm, work, "f96-hub-held")
        while not picture["starting"] and time.time() < end:
            time.sleep(3)
            picture = f96_picture(vm, work, "f96-hub-held")
        after = screen_browser_run(vm, "watch 300 60 /run/f96-go", 480)   # makes the file: the hub may start
        time.sleep(10)
        last = f96_picture(vm, work, "f96-hub-answered")
        vm.run("rm -f /run/systemd/system/onemind-gateway.service.d/96-f96.conf /run/f96-go; systemctl daemon-reload", 60)
        checks = f96_judge(held, before, picture, after, last)
        ok = all(checks.values())
        detail = f"checks={checks} hold={got} before={before} picture={picture} after={after} last_picture={last}"
        if not checks["a_started_with_the_starting_page"]:   # section 78: never another address than the starting page's
            print(f"F96 (a) saw {[b.get('address') for b in before.get('browsers') or []]}, expected "
                  f"{screen_browser.STARTING_ARG.removeprefix('--app=')}", flush=True)
        if not ok:
            evidence = run_probe(vm, F96_EVIDENCE, timeout=60)
            print("F96 evidence:\n" + evidence[-6000:], flush=True)
        record("F96", ok, detail)
    except Exception as exc:  # noqa: BLE001
        record("F96", False, str(exc))


def desktop_firstboot(vm, args, env):
    vm.extra_args.extend(f84_recorder_args())   # section 73: idle until f84() puts the recorder on the box
    f85(vm, args.work)   # section 57: first, on a boot without the seed; F36 then configures the box from it
    try:
        f36(vm, args.work)
    except (TimeoutError, RuntimeError) as exc:
        record("F36", False, str(exc))
    failed_journal(vm, args.work)
    starting_probe(vm, args.work)   # section 64: evidence only, never judged
    try:
        f44(vm)
    except (TimeoutError, RuntimeError) as exc:
        record("F44", False, str(exc))
    failed_journal(vm, args.work)
    try:
        f67(vm)
    except (TimeoutError, RuntimeError) as exc:
        record("F67", False, str(exc))
    failed_journal(vm, args.work)
    try:
        f68(vm)
    except (TimeoutError, RuntimeError) as exc:
        record("F68", False, str(exc))
    failed_journal(vm, args.work)
    for case in (lambda: f90(vm, args.work),   # section 71: nobody has a password yet; F81 makes the first owner
                 lambda: f91(vm), lambda: f94(vm), lambda: f95(vm)):   # section 72: the same with the sign-in screen
        case()
        failed_journal(vm, args.work)
    try:
        f87(vm)   # section 70: before F81, on the unlocked screen
    except (TimeoutError, RuntimeError) as exc:
        record("F87", False, str(exc))
    failed_journal(vm, args.work)
    try:
        # Section 55: F81-F83 last, on the same boot (F83 ends the desktop session). The owner token is the one
        # line first boot printed on the console (the battery VM opts its serial port in, CRITERIA-BOOTLOCK.md 4).
        tokens = TOKEN.findall(vm.since(0))
        owner = f81_to_f83(vm, args.work, tokens[0] if len(tokens) == 1 else "")
        failed_journal(vm, args.work)   # before F84 ends this boot
        f84(vm, args.work, owner)   # section 56: reboots; the desktop must start locked
        failed_journal(vm, args.work)
        f86(vm, args.work, owner)   # section 67: the brightness keys at that lock
        failed_journal(vm, args.work)
        f92(vm, args.work, owner)   # section 72: the sign-in program dies at that lock
        failed_journal(vm, args.work)
        f93(vm, args.work, owner)   # section 72: a wrong password, then the owner's
        failed_journal(vm, args.work)
        sign_in_pictures(vm, args.work, owner)   # section 72: evidence only
        f96(vm, args.work)   # section 74: last, it starts the screen again
        failed_journal(vm, args.work)
        vm.poweroff()
        twoscreens.run(vm, args.work, owner, record, env, globals())   # one more boot of this disk, with two screens
    except (TimeoutError, RuntimeError) as exc:
        record("F83", False, str(exc))
    finally:
        if vm.proc and vm.proc.poll() is None:
            vm.kill()
        vm.logf.close()
        if args.results:
            with open(args.results, "w") as results:
                json.dump({"env": env, "criteria": "test/qemu/CRITERIA-FIRSTBOOT.md", "results": RESULTS},
                          results, indent=2)
    return 0 if RESULTS and all(result["verdict"] == "PASS" for result in RESULTS) else 1


def fb1(vm):
    """Exercise the installed gateway's crypto backend (CRITERIA-BOXBUNDLE.md, FB1)."""
    probe = """\
from datetime import UTC, datetime
from hashlib import sha256

import cryptography
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from onemind_core.backups.kit import new_owner_key
from onemind_core.boxbundle.envelope import (
    CHUNK_SIZE, certify_export_key, kit_recipient_public_key, open_bundle, seal_bundle,
)
from onemind_core.boxbundle.manifest import BundleRefused

assert cryptography.__version__ == "50.0.2", cryptography.__version__
root = Ed25519PrivateKey.generate()
export = Ed25519PrivateKey.generate()
pin = sha256(root.public_key().public_bytes_raw()).hexdigest()
kit = new_owner_key()
phrase = "ephemeral QEMU probe"
payload = b"a" * CHUNK_SIZE + b"b"
bundle = seal_bundle(
    payload, kit_public_key=kit_recipient_public_key(kit),
    export_key=export, certificate=certify_export_key(root, export.public_key(), source_instance_id="qemu"),
    box_name="QEMU", created_at=datetime.now(UTC), passphrase=phrase,
)
assert open_bundle(bundle, root_fingerprint=pin, owner_key=kit).payload == payload
assert open_bundle(bundle, root_fingerprint=pin, passphrase=phrase).payload == payload
changed = bundle[:-1] + bytes([bundle[-1] ^ 1])
try:
    open_bundle(changed, root_fingerprint=pin, owner_key=kit)
except BundleRefused:
    print("FB1_RECOVERY_CRYPTO_OK")
else:
    raise AssertionError("changed bundle accepted")
"""
    path = "/run/fb1-recovery-crypto.py"
    send_file(vm, path, probe)
    rc, out = vm.run(f'{PY} -I {path}; code=$?; rm -f {path}; (exit "$code")')
    ok = rc == 0 and bool(re.search(r"^FB1_RECOVERY_CRYPTO_OK\s*$", out, re.M))
    record("FB1", ok, "kit and passphrase opened, changed ciphertext refused" if ok else out.strip())



# F58 (CRITERIA-FIRSTBOOT.md section 45): the box's own screen: security keys and the box code while the kiosk is on.
# A probe run as root in the hub's shell; requests "as the screen account" go through setpriv, as F16 does for its user.
F58_PROBE = r"""
import json, os, re, subprocess, time
GW = "http://127.0.0.1:8080"
AS_SCREEN = ["setpriv", "--reuid=onemind-kiosk", "--regid=onemind-kiosk", "--clear-groups"]
def fact(k, v):
    print(f"F58 {k}={json.dumps(v)}", flush=True)
def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None
def curl(method, path, as_screen):
    cmd = (AS_SCREEN if as_screen else []) + ["curl", "-s", "-D", "-", "-X", method, "-H", "Content-Type: application/json",
           *(["--data", "{}"] if method == "POST" else []), GW + path]
    # Bytes, not text=True: text mode turns every CRLF into LF, so the header/body split below never matched and
    # every body read as empty (F58's first run: state, reason, challenge and code all unreadable).
    out = subprocess.run(cmd, capture_output=True, timeout=30).stdout.decode("utf-8", "replace")
    head, _, body = out.partition("\r\n\r\n")
    m = re.match(r"HTTP/\S+ (\d+)", head)
    return (int(m.group(1)) if m else 0), head.lower(), body
fido = read("/usr/lib/udev/rules.d/60-fido-id.rules") or ""
pkg = subprocess.run(["dpkg", "-S", "/usr/lib/udev/rules.d/60-fido-id.rules"], capture_output=True, text=True).stdout
fact("a", {"rules": bool(fido), "pkg_udev": pkg.split(":", 1)[0].strip() == "udev",
           "imports_fido_id": 'IMPORT{program}="fido_id"' in fido, "token_env": "ID_SECURITY_TOKEN" in fido,
           "helper": os.access("/usr/lib/udev/fido_id", os.X_OK)})
uacc = read("/usr/lib/udev/rules.d/70-uaccess.rules") or ""
rule = any("ID_SECURITY_TOKEN" in l and 'TAG+="uaccess"' in l for l in uacc.splitlines() if not l.lstrip().startswith("#"))
seat = None
if os.path.exists("/data/onemind/kiosk/enabled"):
    seat = False
    for _ in range(30):
        out = subprocess.run(["loginctl", "list-sessions", "--no-legend"], capture_output=True, text=True).stdout
        for line in out.splitlines():
            f = line.split()
            if len(f) >= 3 and f[2] == "onemind-kiosk":
                show = subprocess.run(["loginctl", "show-session", f[0], "-p", "Seat", "-p", "Active"],
                                      capture_output=True, text=True).stdout.split()
                if "Seat=seat0" in show and "Active=yes" in show:
                    seat = True
        if seat:
            break
        time.sleep(2)
fact("b", {"uaccess_rule": rule, "kiosk_flag": seat is not None, "seat_session_active": seat})
pol = None
try:
    pol = json.loads(read("/usr/lib/onemind/chromium-kiosk/onemind-kiosk.json") or "")
except ValueError:
    pass
url = subprocess.run(["/usr/lib/onemind/gateway/venv/bin/python3", "-I", "-c",
                      "import sys; sys.path.insert(0, '/usr/lib/onemind'); import onemind_kiosk as k; print(k.KIOSK_URL)"],
                     capture_output=True, text=True).stdout.strip()
fact("c", {"allow_localhost": isinstance(pol, dict) and "http://localhost:8080/*" in pol.get("URLAllowlist", []),
           "kiosk_url": url})
st, _, body = curl("GET", "/v1/auth/setup/status", False)
try:
    state = json.loads(body).get("state")
except ValueError:
    state = None
fact("d", {"status": st, "state": state})
st_opts, _, body = curl("POST", "/v1/auth/setup/options", False)
try:
    reason = json.loads(body).get("reason")
except ValueError:
    reason = None
st_scr, _, _ = curl("GET", "/v1/instance/kiosk/screen", False)
fact("e", {"root_options": st_opts, "root_reason": reason, "root_screen": st_scr})
st_opts, _, body = curl("POST", "/v1/auth/setup/options", True)
try:
    challenge = bool(json.loads(body).get("challenge_id"))
except ValueError:
    challenge = False
st_scr, head, body = curl("GET", "/v1/instance/kiosk/screen", True)
try:
    shown = (json.loads(body).get("box_code") or {}).get("code")
except ValueError:
    shown = None
try:
    on_file = json.loads(read("/data/onemind/gateway/box-code.json") or "{}").get("code")
except ValueError:
    on_file = None
fact("f", {"screen_options": st_opts, "challenge": challenge, "screen_status": st_scr,
           "no_store": "cache-control: no-store" in head, "six_digits": bool(shown and re.fullmatch(r"\d{6}", shown)),
           "matches_file": bool(shown) and shown == on_file})
st_scr, _, body = curl("GET", "/v1/instance/kiosk/screen", False)
fact("g", {"root_screen": st_scr, "no_digits": re.search(r"(?<!\d)\d{6}(?!\d)", body) is None})
print("F58_DONE", flush=True)
"""


def f58_judge(facts):
    """(checks, precondition_ok) from the probe's F58 facts (a pure function: test/unit tests it)."""
    a, b, c, d = facts.get("a", {}), facts.get("b", {}), facts.get("c", {}), facts.get("d", {})
    e, f, g = facts.get("e", {}), facts.get("f", {}), facts.get("g", {})
    checks = {
        "a_fido_rules": all(a.get(k) is True for k in ("rules", "pkg_udev", "imports_fido_id", "token_env", "helper")),
        "b_uaccess": b.get("uaccess_rule") is True and (b.get("seat_session_active") is True or b.get("kiosk_flag") is False),
        "c_localhost": c.get("allow_localhost") is True and str(c.get("kiosk_url", "")).startswith("http://localhost:8080/"),
        "e_root_outside": e.get("root_options") == 403 and e.get("root_reason") == "home_network_required"
                          and e.get("root_screen") == 404,
        "f_screen_sees_code": f.get("screen_options") == 200 and f.get("challenge") is True and f.get("screen_status") == 200
                              and f.get("no_store") is True and f.get("six_digits") is True and f.get("matches_file") is True,
        "g_root_still_404": g.get("root_screen") == 404 and g.get("no_digits") is True,
    }
    return checks, d.get("status") == 200 and d.get("state") == "unclaimed"


def f58(vm):
    vm.mark("F58 the box's own screen: security keys and the box code while the kiosk is on")
    path = "/run/f58-probe.py"
    try:
        send_file(vm, path, F58_PROBE.strip() + "\n")
        _, out = vm.run(f"{PY} -I {path}; rm -f {path}", 180)
        facts = {}
        for k, v in re.findall(r"^F58 (\w)=(.*?)\s*$", out, re.M):
            try:
                facts[k] = json.loads(v)
            except ValueError:
                facts[k] = {}
        checks, pre = f58_judge(facts)
        detail = f"checks={checks} precondition_unclaimed={pre} facts={facts}"
        record("F58", pre and all(checks.values()) and "F58_DONE" in out,
               detail if pre else "harness precondition not met (setup is not unclaimed): " + detail)
    except Exception as exc:  # noqa: BLE001 - a harness failure is a FAIL with its reason, never a crash
        record("F58", False, str(exc))


# F66 (CRITERIA-FIRSTBOOT.md section 50): Flatpak is Debian's package, its one system installation is on /data, and
# no remote exists until an owner approves the trusted source. Runs after F47 with the owner token; downloads nothing.
F66_PROBE = r"""
import datetime, glob, json, os, re, subprocess, sys, time, urllib.error, urllib.request
GW, TOKEN, SOCK = "http://127.0.0.1:8080", sys.argv[1], "/run/onemind/host.sock"
APP = "org.gnome.Calculator"
def fact(k, v):
    print(f"F66 {k}={json.dumps(v)}", flush=True)
def sh(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return p.returncode, p.stdout
def remotes():
    rc, out = sh(["flatpak", "--installation=onemind", "remotes", "--columns=name"])
    return rc == 0, [l.strip() for l in out.splitlines() if l.strip()]
def no_remote():
    ok, names = remotes()
    repos = glob.glob("/etc/flatpak/remotes.d/*.flatpakrepo")
    return {"listed": ok, "names": names, "remotes_d": repos, "none": ok and not names and not repos}
def api(method, path, body=None):
    h = {"Content-Type": "application/json", "Authorization": "Bearer " + TOKEN}
    req = urllib.request.Request(GW + path, method=method, headers=h, data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try: return e.code, json.loads(e.read() or b"null")
        except Exception: return e.code, None
    except Exception as e:
        return 0, str(e)
def action(kind, params):
    exp = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return api("POST", "/v1/actions", {"type": kind, "params": params, "idempotency_key": f"f66-{kind}-{time.time_ns()}", "expires_at": exp})
rc, owner = sh(["dpkg", "-S", "/usr/bin/flatpak"])
fact("a", {"exec": os.access("/usr/bin/flatpak", os.X_OK), "pkg": owner.split(":", 1)[0].strip() if rc == 0 else None})
try:
    conf = open("/etc/flatpak/installations.d/onemind.conf").read()
except OSError:
    conf = ""
_, inst = sh(["flatpak", "--installations"])
_, target = sh(["findmnt", "-n", "-o", "TARGET", "--target", "/data/onemind/flatpak"])
fact("b", {"conf": "Path=/data/onemind/flatpak" in conf.splitlines(), "installations": "/data/onemind/flatpak" in inst,
           "mount": target.strip()})
fact("c", no_remote())
out = subprocess.run(["curl", "-s", "-w", "\n%{http_code}", "--unix-socket", SOCK, "-X", "POST",
                      f"http://host/v1/flatpak/apps/{APP}/install"], capture_output=True, text=True, timeout=120).stdout
body, _, code = out.rpartition("\n")
try:
    reason = json.loads(body).get("reason")
except ValueError:
    reason = None
fact("d", {"status": int(code) if code.isdigit() else 0, "reason": reason, "after": no_remote()})
st, view = api("GET", "/v1/desktop-apps")
svc = (view or {}).get("service") or {} if isinstance(view, dict) else {}
st_i, inst_doc = action("desktop.app.install", {"app_id": APP})
fact("e", {"view": st, "available": svc.get("available"), "trusted": svc.get("trusted_sources"),
           "install": st_i, "install_reason": (inst_doc or {}).get("reason") if isinstance(inst_doc, dict) else None})
st_t, trust = action("desktop.source.trust", {"source": "flathub"})
trust = trust if isinstance(trust, dict) else {}
time.sleep(10)
after = no_remote()
deny = api("POST", f"/v1/actions/{trust.get('id')}/deny")[0] if trust.get("id") else 0
fact("f", {"status": st_t, "state": trust.get("state"), "after": after, "deny": deny})
print("F66_DONE", flush=True)
"""


def f66_judge(facts):
    """Checks from the probe's F66 facts (a pure function: test/unit tests it)."""
    a, b, c, d, e, f = (facts.get(k, {}) for k in "abcdef")
    return {
        "a_debian_flatpak": a.get("exec") is True and a.get("pkg") == "flatpak",
        "b_installation_on_data": b.get("conf") is True and b.get("installations") is True and b.get("mount") == "/data",
        "c_no_remote": (c.get("none") is True),
        "d_host_refuses": d.get("status") == 409 and d.get("reason") == "source_not_trusted" and (d.get("after") or {}).get("none") is True,
        "e_gateway_refuses": e.get("view") == 200 and e.get("available") is True and isinstance(e.get("trusted"), list)
                             and "flathub" not in e.get("trusted") and e.get("install") == 409 and e.get("install_reason") == "source_not_trusted",
        "f_filing_adds_nothing": f.get("status") == 201 and f.get("state") == "awaiting_approval"
                                 and (f.get("after") or {}).get("none") is True and f.get("deny") == 200,
    }


def f66(vm, token):
    vm.mark("F66 Flatpak on /data, and no remote until an owner approves the trusted source")
    path = "/run/f66-probe.py"
    try:
        send_file(vm, path, F66_PROBE.strip() + "\n")
        _, out = vm.run(f"{PY} -I {path} '{token}'; rm -f {path}", 300)
        facts = {}
        for k, v in re.findall(r"^F66 (\w)=(.*?)\s*$", out, re.M):
            try:
                facts[k] = json.loads(v)
            except ValueError:
                facts[k] = {}
        checks = f66_judge(facts)
        record("F66", all(checks.values()) and "F66_DONE" in out, f"checks={checks} facts={facts}")
    except Exception as exc:  # noqa: BLE001 - a harness failure is a FAIL with its reason, never a crash
        record("F66", False, str(exc))


# F72 and F73 (CRITERIA-FIRSTBOOT.md section 51): the Calls relay. Debian's coturn runs as onemind-turn.service with a
# per-box secret, refuses every request without a valid credential, allows only the box's own relay address as a peer,
# and two gateway credentials can pass data to each other through it (the path relay-only call media takes). The probe
# speaks STUN/TURN (RFC 8489, RFC 8656) over plain sockets and runs as root with the gateway venv's Python.
F72_PROBE = r"""
import base64, hashlib, hmac, ipaddress, json, os, re, secrets, socket, struct, subprocess, sys, time, uuid
from datetime import datetime, timedelta, timezone
MAGIC, PORT, CONF, SECRET = 0x2112A442, 3479, "/run/onemind-turn/turnserver.conf", "/data/onemind/etc/turn.secret"
def fact(k, v):
    print(f"F72 {k}={json.dumps(v)}", flush=True)
def sh(*cmd, timeout=60, env=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, p.stdout
    except Exception as e:
        return -1, str(e)
def leak_search(secret):
    # Every file under /etc and /usr/lib/onemind is read (the starter images, sysext images and maps too), so on a slow
    # disk this takes minutes: it hit a 60 s limit on the R530 runner (#2306). 300 s, the C locale (a plain byte
    # search), and a search that did not finish is a leak entry of its own: never read as "no file holds the secret".
    if not secret:
        return ["no-secret"]
    rc, out = sh("grep", "-rlsF", "--", secret, "/etc", "/usr/lib/onemind", timeout=300, env=dict(os.environ, LC_ALL="C"))
    return out.split() if rc != -1 else ["search-did-not-finish: " + out]
for _ in range(120):
    if sh("systemctl", "is-active", "onemind-turn.service")[1].strip() == "active":
        break
    time.sleep(1)
rc, owner = sh("dpkg", "-S", "/usr/bin/turnserver")
_, masked = sh("systemctl", "is-enabled", "coturn.service")
_, active = sh("systemctl", "is-active", "onemind-turn.service")
_, pid = sh("systemctl", "show", "-P", "MainPID", "onemind-turn.service")
try:
    exe = os.readlink(f"/proc/{pid.strip()}/exe")
    uid = os.stat(f"/proc/{pid.strip()}").st_uid
except OSError:
    exe, uid = None, None
fact("a", {"pkg": owner.split(":", 1)[0].strip() if rc == 0 else None, "coturn": masked.strip(), "active": active.strip(),
           "exe": exe, "uid": uid})
def listening(flags):
    _, out = sh("ss", "-H", flags)
    return sorted({int(m.group(1)) for line in out.splitlines() if "turnserver" in line
                   for m in [re.search(r"\S+:(\d+)\s+\S+:\S+", line)] if m})
fact("b", {"udp": listening("-lnup"), "tcp": listening("-lntp")})
try:
    secret = open(SECRET, encoding="ascii").read().strip()
    st = os.stat(SECRET)
    sec = {"hex64": bool(re.fullmatch(r"[0-9a-f]{64}", secret)), "mode": oct(st.st_mode & 0o7777),
           "owner": __import__("pwd").getpwuid(st.st_uid).pw_name}
except OSError as e:
    secret, sec = "", {"error": str(e)}
leak = leak_search(secret)
env = {}
try:
    for line in open("/data/onemind/etc/gateway.env", encoding="utf-8"):
        k, _, v = line.strip().partition("=")
        env[k] = v
except OSError:
    pass
sec.update({"leaks": leak, "env": env.get("ONEMIND_CALLS_TURN_SECRET_FILE")})
fact("c", sec)
try:
    conf = open(CONF, encoding="ascii").read().splitlines()
except OSError:
    conf = []
val = lambda k: [l.partition("=")[2] for l in conf if l.startswith(k + "=")]
relay = (val("relay-ip") or [""])[0]
realm = (val("realm") or [""])[0]
fact("d", {"auth": "use-auth-secret" in conf, "realm": realm, "port": val("listening-port"), "min": val("min-port"),
           "max": val("max-port"), "cli": "no-cli" in conf, "tcprelay": "no-tcp-relay" in conf,
           "denied4": "denied-peer-ip=0.0.0.0-255.255.255.255" in conf, "allowed": val("allowed-peer-ip"), "relay": relay})

def attr(t, v):
    return struct.pack("!HH", t, len(v)) + v + b"\0" * (-len(v) % 4)
def xaddr(ip, port):
    return struct.pack("!BBH", 0, 1, port ^ (MAGIC >> 16)) + struct.pack("!I", int(ipaddress.IPv4Address(ip)) ^ MAGIC)
def unxaddr(v):
    return str(ipaddress.IPv4Address(struct.unpack("!I", v[4:8])[0] ^ MAGIC)), struct.unpack("!H", v[2:4])[0] ^ (MAGIC >> 16)
def build(mtype, attrs, key=None):
    tid = secrets.token_bytes(12)
    body = b"".join(attrs)
    if key is not None:
        head = struct.pack("!HHI", mtype, len(body) + 24, MAGIC) + tid
        body += attr(0x0008, hmac.new(key, head + body, hashlib.sha1).digest())
    return struct.pack("!HHI", mtype, len(body), MAGIC) + tid + body, tid
def parse(data):
    mtype, length = struct.unpack("!HH", data[:4])
    attrs, i = {}, 20
    while i + 4 <= 20 + length:
        t, n = struct.unpack("!HH", data[i:i + 4])
        attrs.setdefault(t, data[i + 4:i + 4 + n])
        i += 4 + n + (-n % 4)
    return mtype, data[8:20], attrs
def err(attrs):
    v = attrs.get(0x0009)
    return v[2] * 100 + v[3] if v else None
class Client:
    def __init__(self, tcp=False):
        self.tcp = tcp
        self.s = socket.socket(socket.AF_INET, socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM)
        self.s.settimeout(5)
        self.s.connect((relay, PORT))
        self.key = self.user = self.realm = self.nonce = None
    def recv(self):
        if not self.tcp:
            return self.s.recv(65535)
        head = b""
        while len(head) < 20:
            head += self.s.recv(20 - len(head))
        n, body = struct.unpack("!H", head[2:4])[0], b""
        while len(body) < n:
            body += self.s.recv(n - len(body))
        return head + body
    def ask(self, mtype, attrs, signed=True):
        extra = [attr(0x0006, self.user.encode()), attr(0x0014, self.realm.encode()), attr(0x0015, self.nonce)] if signed and self.key else []
        msg, tid = build(mtype, attrs + extra, self.key if signed else None)
        self.s.send(msg)
        end = time.time() + 5
        while time.time() < end:
            t, rtid, a = parse(self.recv())
            if rtid == tid:
                return t, a
        raise TimeoutError("no answer")
    def login(self, user, password):
        t, a = self.ask(0x0003, [attr(0x0019, b"\x11\0\0\0")], signed=False)
        self.realm, self.nonce = a.get(0x0014, b"").decode(), a.get(0x0015, b"")
        first = {"code": err(a) if t == 0x0113 else t, "realm": self.realm, "nonce": bool(self.nonce)}
        if user is None:
            return first, None
        self.user = user
        self.key = hashlib.md5(f"{user}:{self.realm}:{password}".encode()).digest()
        t, a = self.ask(0x0003, [attr(0x0019, b"\x11\0\0\0")])
        if t == 0x0103 and 0x0016 in a:
            ip, port = unxaddr(a[0x0016])
            return first, {"code": "ok", "ip": ip, "port": port}
        return first, {"code": err(a) if t == 0x0113 else t}
    def permit(self, ip):
        t, a = self.ask(0x0008, [attr(0x0012, xaddr(ip, 0))])
        return "ok" if t == 0x0108 else err(a)
    def send_to(self, ip, port, data):
        self.s.send(build(0x0016, [attr(0x0012, xaddr(ip, port)), attr(0x0013, data)])[0])
    def data(self):
        end = time.time() + 5
        while time.time() < end:
            t, _, a = parse(self.recv())
            if t == 0x0017:
                return unxaddr(a.get(0x0012, b"\0" * 8)), a.get(0x0013)
        raise TimeoutError("no data")
    def close(self):
        try:
            if self.key:
                self.ask(0x0004, [attr(0x000D, b"\0\0\0\0")])   # Refresh with lifetime 0 frees the allocation
        except Exception:
            pass
        self.s.close()

# The installed gateway's own credential code and the secret file its gateway.env names.
from onemind_core.builtin_apps.calls import turn_credential, turn_username
gw_secret = open(env.get("ONEMIND_CALLS_TURN_SECRET_FILE") or SECRET, encoding="ascii").read().strip()
def cred(side, call=None, minutes=10, key=None):
    user = turn_username(datetime.now(timezone.utc) + timedelta(minutes=minutes), call or uuid.uuid4(), side)
    return user, turn_credential(key or gw_secret, user)
e, opened = {}, []
try:
    c = Client(); opened.append(c); e["none"] = c.login(None, None)[0]
    c = Client(); opened.append(c); e["wrong"] = c.login(*cred("dialer", key=secrets.token_hex(32)))[1]
    c = Client(); opened.append(c); e["expired"] = c.login(*cred("dialer", minutes=-1))[1]
except Exception as x:
    e["error"] = repr(x)
fact("e", e)
f, g = {}, {}
try:
    u = Client(); opened.append(u); f["udp"] = u.login(*cred("dialer"))[1]
    t = Client(tcp=True); opened.append(t); f["tcp"] = t.login(*cred("answerer"))[1]
    g = {ip: u.permit(ip) for ip in ("127.0.0.1", "10.0.2.2", "192.0.2.1", relay)}
except Exception as x:
    f["error"] = repr(x)
fact("f", f)
fact("g", g)
h = {}
try:
    call = uuid.uuid4()
    a, b = Client(), Client(); opened += [a, b]
    ra, rb = a.login(*cred("dialer", call))[1], b.login(*cred("answerer", call))[1]
    h["alloc"] = [ra, rb]
    h["permit"] = [a.permit(rb["ip"]), b.permit(ra["ip"])]
    one, two = secrets.token_bytes(32), secrets.token_bytes(32)
    a.send_to(rb["ip"], rb["port"], one)
    (pip, pport), got = b.data()
    h["a_to_b"] = {"same": got == one, "from": [pip, pport], "want": [ra["ip"], ra["port"]]}
    b.send_to(ra["ip"], ra["port"], two)
    (pip, pport), got = a.data()
    h["b_to_a"] = {"same": got == two, "from": [pip, pport], "want": [rb["ip"], rb["port"]]}
except Exception as x:
    h["error"] = repr(x)
fact("h", h)
for c in opened:
    c.close()
print("F72_DONE", flush=True)
"""


def f72_judge(facts):
    """F72's and F73's checks from the probe's facts (a pure function: test/unit tests it)."""
    a, b, c, d, e, f, g, h = (facts.get(k) if isinstance(facts.get(k), dict) else {} for k in "abcdefgh")
    relay = d.get("relay") or ""
    in_range = lambda r: isinstance(r, dict) and r.get("code") == "ok" and r.get("ip") == relay \
        and isinstance(r.get("port"), int) and 49160 <= r["port"] <= 49259
    none = e.get("none") or {}
    f72 = {
        "a_debian_coturn_sandboxed": a.get("pkg") == "coturn" and a.get("coturn") == "masked" and a.get("active") == "active"
                                     and a.get("exe") == "/usr/bin/turnserver" and isinstance(a.get("uid"), int) and a["uid"] != 0,
        "b_listens_3479_only": all(3479 in (b.get(p) or []) and not {3478, 5349, 5766} & set(b.get(p) or []) for p in ("udp", "tcp")),
        "c_per_box_secret": c.get("hex64") is True and c.get("mode") == "0o600" and c.get("owner") == "onemind"
                            and c.get("leaks") == [] and c.get("env") == "/data/onemind/etc/turn.secret",
        "d_config": d.get("auth") is True and bool(d.get("realm")) and d.get("port") == ["3479"] and d.get("min") == ["49160"]
                    and d.get("max") == ["49259"] and d.get("cli") is True and d.get("tcprelay") is True
                    and d.get("denied4") is True and bool(relay) and d.get("allowed") == [relay],
        "e_refuses_without_valid_credential": none.get("code") == 401 and none.get("realm") == d.get("realm") and none.get("nonce") is True
                                              and (e.get("wrong") or {}).get("code") == 401 and (e.get("expired") or {}).get("code") == 401,
        "f_gateway_credential_allocates": in_range(f.get("udp")) and in_range(f.get("tcp")),
        "g_no_open_relay": bool(relay) and all(g.get(ip) == 403 for ip in ("127.0.0.1", "10.0.2.2", "192.0.2.1")) and g.get(relay) == "ok",
    }
    alloc = h.get("alloc") or [None, None]
    f73 = {
        "two_allocations": len(alloc) == 2 and all(in_range(r) for r in alloc),
        "permissions": h.get("permit") == ["ok", "ok"],
        "a_to_b": (h.get("a_to_b") or {}).get("same") is True and (h.get("a_to_b") or {}).get("from") == (h.get("a_to_b") or {}).get("want"),
        "b_to_a": (h.get("b_to_a") or {}).get("same") is True and (h.get("b_to_a") or {}).get("from") == (h.get("b_to_a") or {}).get("want"),
    }
    return f72, f73


def f72(vm):
    vm.mark("F72-F73 the Calls relay: Debian's coturn, box-only peers, gateway credentials, two clients through the relay")
    path = "/run/f72-probe.py"
    try:
        send_file(vm, path, F72_PROBE.strip() + "\n")
        _, out = vm.run(f"{PY} -I {path}; rm -f {path}", 600)  # the leak search alone may take 300 s (#2306)
        facts = {}
        for k, v in re.findall(r"^F72 (\w)=(.*?)\s*$", out, re.M):
            try:
                facts[k] = json.loads(v)
            except ValueError:
                facts[k] = {}
        c72, c73 = f72_judge(facts)
        done = "F72_DONE" in out
        record("F72", all(c72.values()) and done, f"checks={c72} facts={ {k: facts.get(k) for k in 'abcdefg'} }")
        record("F73", all(c73.values()) and done, f"checks={c73} facts={facts.get('h')}")
    except Exception as exc:  # noqa: BLE001 - a harness failure is a FAIL with its reason, never a crash
        record("F72", False, str(exc))
        record("F73", False, str(exc))


# F74 (CRITERIA-FIRSTBOOT.md section 54, PR #2383): F4's `rauc install` was not made by the update service. Restarted, the
# service reads RAUC's Operation over D-Bus from its own sandbox and leaves the reboot to the owner; the owner's
# break-glass apply then starts F4's reboot. The fallback reboot only keeps F4 judgeable when the apply does not.
F74_STATUS = "/data/onemind/update/status.json"
F74_WAIT = ("systemctl restart onemind-update.service; S=" + F74_STATUS + "; s=$SECONDS; "
            "until grep -q 'outside the update service' $S 2>/dev/null || [ $((SECONDS - s)) -ge 120 ]; do sleep 2; done; sleep 3; "
            "echo \"F74 STATE=$(grep -o '\"state\": *\"[^\"]*\"' $S | head -n1)\"; "
            "echo \"F74 RESULT=$(grep -o '\"last_result\": *\"[^\"]*\"' $S | head -n1)\"; "
            "echo \"F74 UNIT=$(systemctl is-active onemind-update.service)\"")
# Typed as FALL''BACK so the console's echo of the command line never matches the marker itself.
F74_APPLY = "onemind update apply --local; sleep 30; echo F74-FALL''BACK; systemctl reboot"


def f74_judge(before, console, gate):
    """F74's checks from the guest's output before the reboot, the console since the apply and F4's gate verdict."""
    g = lambda k: (re.findall(r"^F74 " + k + r"=(.*?)\s*$", before, re.M) or [""])[-1]
    return {
        "pending_reboot": '"pending_reboot"' in g("STATE"),
        "left_to_owner": "outside the update service" in g("RESULT"),
        "rauc_readable": bool(g("RESULT")) and "cannot ask RAUC" not in g("RESULT"),
        "apply_rebooted": "F74-FALLBACK" not in console,
        "gate_mark_good_b": tuple(gate or ()) == ("mark-good", "B", "2"),
    }


def f74_install(vm):
    """F4's install, F74 (a), then the reboot through the owner's apply. -> (install rc, console segment, F74 output)"""
    rc, _ = battery.install(vm, "good.raucb")
    vm.mark("F74 the update service leaves this foreign install to the owner; apply --local reboots into it")
    _, before = vm.run(F74_WAIT, 240)
    seg = vm.here()
    vm.send(F74_APPLY)
    return rc, seg, before


# F67 (CRITERIA-FIRSTBOOT.md section 50): the box screen's launcher lists Flatpak apps and an approved launch can
# reach the screen session. Runs right after F44 on the same boot (--desktop); reads only.
F67_PROBE = r"""
ok() { echo "$1=$2"; }
p=$(pgrep -u onemind-kiosk -x labwc | head -n1)
ok A "$(tr '\0' '\n' < /proc/$p/environ 2>/dev/null | grep '^XDG_DATA_DIRS=' | head -n1 | cut -d= -f2-)"
grep -qx 'launch-prefix=/usr/lib/onemind/onemind-desktop run' /etc/xdg/fuzzel/fuzzel.ini && ok B ok || ok B bad
s=$SECONDS; st=
until [ "$st" = active ] || [ $((SECONDS - s)) -ge 30 ]; do
  st=$(systemctl --user -M onemind-kiosk@ is-active onemind-desktop-launch.path 2>/dev/null); [ "$st" = active ] || sleep 1
done
ok C "$st"
grep -qx 'PathChanged=/data/onemind/desktop-session/screen-launch' /usr/lib/systemd/user/onemind-desktop-launch.path && ok CW ok || ok CW bad
ok D "$(stat -c '%U:%a' /data/onemind/desktop-session 2>/dev/null)"
setpriv --reuid=onemind-kiosk --regid=onemind-kiosk --clear-groups test -w /data/onemind/desktop-session && ok DW writable || ok DW no
"""


def f67_judge(got):
    """Checks from the F67 probe's lines (a pure function: test/unit tests it)."""
    dirs = got.get("A", "").split(":")
    return {"a_exports_first": dirs[0] == "/data/onemind/flatpak/exports/share" and "/usr/share" in dirs,
            "b_launch_prefix": got.get("B") == "ok",
            "c_path_unit": got.get("C") == "active" and got.get("CW") == "ok",
            "d_read_only_for_screen": got.get("D") == "root:755" and got.get("DW") == "no"}


def f67(vm):
    vm.mark("F67 the box screen's launcher lists Flatpak apps; approved launches reach the screen")
    script = base64.b64encode(F67_PROBE.strip().encode()).decode()
    _, out = vm.run(f"echo {script} | base64 -d | bash", 90)
    got = dict(re.findall(r"^(A|B|C|CW|D|DW)=(.*?)\s*$", out, re.M))
    checks = f67_judge(got)
    record("F67", all(checks.values()), f"checks={checks} facts={got}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True, choices=sorted(ARCH))
    ap.add_argument("--fixtures", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--upto", default="F4", choices=["F2", "F3", "F4"])
    ap.add_argument("--results")
    ap.add_argument("--desktop", action="store_true", help="run the graphical PC first-boot checks (F85, F36, F44, F67, F68, F90, F91, F94, F95, F81-F84, F86, F87, F92, F93, F96)")
    a = ap.parse_args()
    if a.desktop and a.board != "x86_64-efi":
        ap.error("--desktop requires the x86_64-efi PC image")
    make_work(a.fixtures, a.work)
    logf = open(a.log, "w")
    t0 = time.time()
    vm = battery.VM(a.board, a.work, logf, a.work)
    env = {"board": a.board, "accel": vm.accel, "cpu": vm.cpu, "host_cpus": os.cpu_count(),
           "host_machine": platform.machine(), "upto": a.upto}
    print(f"ENV {json.dumps(env)}", flush=True)
    rc = 1
    vm.failfast = True          # stop at the first fatal console sign instead of waiting out the timeouts
    if a.desktop:
        return desktop_firstboot(vm, a, dict(env, desktop=True))
    try:
        vm.mark("F1 first boot as hub (NoCloud seed)"); vm.start()
        cfg = vm.expect(CONFIGURED, 900).group(0)
        time.sleep(3)
        toks = TOKEN.findall(vm.since(0))
        vm.pos = 0              # on a fast host the gate line comes before CONFIGURED; this boot's buffer only
        g = vm.wait_gate()
        vm.shell_ready()
        f0(vm, a.board)
        token = toks[0] if toks else ""
        ids = ident(vm)
        hz = http_code(vm, f"{GW}/healthz", timeout=900)
        if hz != "200":
            diagnose(vm, f"healthz={hz}")
        listed = nodes(vm, token, ids["node_id"]) if token and hz == "200" else []
        _, out = vm.run(f"curl -s -o /dev/null -w 'NOAUTH=%{{http_code}}\\n' {GW}/v1/nodes")
        noauth = "NOAUTH=401" in out
        me = [n for n in listed if n[0] == ids["node_id"]]
        record("F1", len(toks) == 1 and hz == "200" and bool(me) and me[0][1] == "hub" and noauth
               and g == ("committed-boot", "A", "1"),
               f"config='{cfg[:90]}' tokens_printed={len(toks)} healthz={hz} node_id={ids['node_id']} "
               f"listed={listed} unauth_401={noauth} gate={g} t={time.time() - t0:.0f}s")

        _, out = vm.run(f"echo BODY=$(curl -s {GW}/ | sha256sum | cut -c1-64) CODE=$(curl -s -o /dev/null -w '%{{http_code}}' {GW}/); "
                        "echo FILE=$(sha256sum /usr/lib/onemind/dashboard/index.html | cut -c1-64)")
        body = (re.findall(r"BODY=(\w+) CODE=(\d+)", out) or [("", "")])[-1]
        fil = (re.findall(r"^FILE=(\w+)", out, re.M) or [""])[-1]
        record("F2", body[1] == "200" and body[0] == fil and len(fil) == 64,
               f"code={body[1]} body_sha={body[0][:16]} index_sha={fil[:16]}")
        f58(vm)   # right after F2, before any check that could create an account (section 45)

        vm.mark("FB1 recovery bundle crypto in the installed gateway venv"); fb1(vm)
        vm.mark("F5 PSA admission (H-01)"); f5(vm)
        vm.mark("F6 secrets encrypted at rest (H-12)"); f6(vm)
        vm.mark("F7 the hub on its own mesh, HTTPS with the box CA (IMG-MESH-01)"); ip = f7(vm)
        vm.mark("F8 hub NATS: own keys only, leaf port needs the box CA"); f8(vm, ip)
        vm.mark("F9 one box CA"); f9(vm)
        vm.mark("F10 rescue console with k3s stopped (CORE-UPDATE-9)"); f10(vm, token)
        vm.mark("F11 starting page, then the gateway, never a refused connection"); f11(vm, (os.path.dirname(a.results) or ".") if a.results else None)
        vm.mark("F12 the gateway reaches the host helper, and says missing without it (#875)"); f12(vm, token)
        vm.mark("F13 disk and admin tools run (Step 2; smartd is no longer masked, F25)"); f13(vm)
        vm.mark("F37 the OneMind AppArmor profiles are loaded and enforced (I28)"); f37(vm)
        vm.mark("F41 the gateway's kubectl runs under its own AppArmor profile (alpha)"); f41(vm)
        vm.mark("F43 the node agent and the host helper are refused nothing (alpha E3)"); f43(vm)
        vm.mark("F40 the box has its own name, in its settings and certificate (#1719)"); f40(vm)
        vm.mark("F45 the health gate is the check boot-complete.target requires (Debian-native audit rank 10)"); f45(vm)
        vm.mark("F60 the OneRadio core tools are in the image, run and start nothing by themselves"); f60(vm)
        vm.mark("F61 GET /v1/oneradio reports the OneRadio core from the image's package list"); f61(vm, token)
        vm.mark("F42 an app installs, answers through the gateway and is removed (alpha)"); f42(vm, token)
        vm.mark("F47 a starter app installs offline from the images the OS image ships (alpha item 9)"); f47(vm, token)
        vm.mark("F48 the rescue console's owner terminal: off by default, the owner's switch, never a shell on the token (section 47)"); f48(vm, token)
        vm.mark("F49 first boot turns the box's voice on when espeak-ng ships (alpha fix-safety)"); f49(vm, token)
        f66(vm, token)   # section 50: Flatpak on /data and the trusted-source rule (downloads nothing)
        f72(vm)          # section 51: the Calls relay (F72) and two clients through it (F73)
        vm.mark("NW1-NW4 NetworkManager: wired DHCP, k3s order, unmanaged k3s links, saved profile")
        netcheck.nw1(vm, record); netcheck.nw2(vm, record); netcheck.nw3(vm, record)
        nw4 = netcheck.nw4_before(vm)
        vm.mark("F34 the box's own monitor shows the desktop by default (kiosk on)"); f34(vm, a.board)
        vm.mark("F15 the owner shell: key-only SSH, tty2 login, no baked password"); f15(vm)
        vm.mark("RC1 the owner recovery menu on tty3, the admin login on tty2 (design 25c)"); recoveryconsole.rc1(vm, record)
        vm.mark("F16 audio and Bluetooth on the screen boards (Step 3)"); btmark = f16(vm, a.board)
        vm.mark("F14 onemind completion and man pages (#882)"); f14(vm)
        # round-2 integration: the checks of the skipped OS PRs, in ID order (F20 reboots the box, so it is last)
        vm.mark("F17 network time, DNS, mail and locale"); f17(vm)
        vm.mark("F18 the host applies a time zone (P-04)"); f18(vm)
        vm.mark("F21 renaming the box: hostnamed, the data partition and avahi (P-05)"); f21(vm)
        # the host restarts the gateway a few seconds after a rename (P-05): the next checks need it answering again
        time.sleep(10); http_code(vm, f"{GW}/healthz", timeout=300)
        vm.mark("F23 SSH keys and the SSH switch through the approval queue (P-06)"); f23(vm, token)
        vm.mark("F24 box care: fwupd, fstrim, sensors, rasdaemon, udisks2 without automount (Step 2b)"); box_marker = f24(vm, a.board)
        vm.mark("F25 storage housekeeping: TRIM status, smartd warnings, eject refusal (P-10)"); smart_marker = f25(vm)
        vm.mark("FP1 printing: CUPS, locked down, on /data, prints a test page (Step 3)"); printing(vm, "FP1", "baseline")
        if a.board in VAAPI_BOARDS:
            vm.mark("F29 VA-API packages and vainfo (Step 3; no GPU in QEMU)"); f29(vm)
        vm.mark("F30 console layout from /data, changed to de before the reboot"); pre30 = f30_before(vm)
        vm.mark("F32 set-keymap through the host socket: de nodeadkeys, then a refused layout (P-11)"); pre32 = f32_before(vm)
        mid32 = final32 = None
        vm.mark("NS1-NS3 a wired address change rolls back by itself, a confirmed one sticks (P-08)")
        netset.ns3(vm, record); netset.ns1(vm, record)
        ns2 = netset.ns2_before(vm, record)
        # F20 reboots the box: it stays the last check before F3
        vm.mark("F20 an approved restart reboots the box and the ledger says succeeded (W1)"); f20(vm, token)

        if a.upto in ("F3", "F4"):
            vm.mark("F3 reboot keeps state")
            seg, al, g3 = reboot_and_wait(vm); vm.shell_ready()
            new_toks = TOKEN.findall(vm.since(seg))
            ids3 = ident(vm)
            hz3 = http_code(vm, f"{GW}/healthz", timeout=900)
            if hz3 != "200":
                diagnose(vm, f"healthz={hz3} after reboot")
            listed3 = nodes(vm, token, ids["node_id"])
            same = [n for n in listed3 if n[0] == ids["node_id"]]
            vm.mark("F24b box-care state after the reboot"); f24_again(vm, "F24b", box_marker)
            vm.mark("F25b storage-housekeeping state after the reboot"); f25_again(vm, "F25b", smart_marker)
            vm.mark("F19 the zone survives the reboot (P-04)"); f19(vm)
            record("F3", not new_toks and ids3 == ids and hz3 == "200" and bool(same) and bool(token),
                   f"'{al[:70]}' new_tokens={len(new_toks)} same_ids={ids3 == ids} healthz={hz3} listed={listed3} gate={g3}")
            vm.mark("F30 the layout is still de after the reboot"); f30_after(vm, pre30)
            mid32 = f32_state(vm)
            vm.mark("FP2 the printer and CUPS settings survive the reboot"); printing(vm, "FP2", "again")
            vm.mark("F22 the new name survives the reboot (P-05)"); f22(vm)
            netcheck.nw4_after(vm, record, nw4)
            if a.board in SCREEN_BOARDS:
                f34(vm, a.board, "F34r", after_reboot=True)
            if btmark:
                f16_after(vm, "F16r", btmark)
            netset.ns2_after(vm, record, ns2)
        else:
            netcheck.nw4_after(vm, record, nw4, rebooted=False)
            netset.ns2_after(vm, record, ns2, rebooted=False)

        if a.upto == "F4":
            vm.mark("F4 A/B update keeps /data")
            _, out = vm.run("head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \\n' > /data/onemind/f4-marker; sync; "
                            "echo MARK=$(sha256sum /data/onemind/f4-marker | cut -c1-64)")
            mark = (re.findall(r"^MARK=(\w+)", out, re.M) or [""])[-1]
            rc_i, seg, before74 = f74_install(vm)
            g4 = vm.wait_gate(); s = vm.since(seg)
            c74 = f74_judge(before74, s, g4)
            record("F74", rc_i == 0 and all(c74.values()), f"checks={c74} " + " ".join(
                (re.findall(r"^F74 (\w+=.*?)\s*$", before74, re.M) or ["no output"]))[:600])
            vm.shell_ready()
            _, out = vm.run("echo MARK=$(sha256sum /data/onemind/f4-marker | cut -c1-64); grep ONEMIND_VERSION /usr/lib/os-release")
            mark2 = (re.findall(r"^MARK=(\w+)", out, re.M) or [""])[-1]
            ver2 = re.search(r'^ONEMIND_VERSION="?2"?\s*$', out, re.M) is not None
            ids4 = ident(vm)
            hz4 = http_code(vm, f"{GW}/healthz", timeout=900)
            if hz4 != "200":
                diagnose(vm, f"healthz={hz4} after update")
            listed4 = nodes(vm, token, ids["node_id"])
            same = [n for n in listed4 if n[0] == ids["node_id"]]
            already = re.search(ALREADY, s) is not None
            vm.mark("F24c box-care state after the A/B update"); f24_again(vm, "F24c", box_marker)
            vm.mark("F25c storage-housekeeping state after the A/B update"); f25_again(vm, "F25c", smart_marker)
            record("F4", rc_i == 0 and g4 == ("mark-good", "B", "2") and mark == mark2 and len(mark) == 64 and ver2
                   and already and not TOKEN.search(s) and ids4 == ids and hz4 == "200" and bool(same),
                   f"install_rc={rc_i} gate={g4} marker_kept={mark == mark2} version2={ver2} already_configured={already} "
                   f"new_token={bool(TOKEN.search(s))} same_ids={ids4 == ids} healthz={hz4} listed={listed4}")
            vm.mark("F31 the layout is still de after the A/B update"); f31(vm)
            final32 = f32_state(vm)
            vm.mark("FP3 the printer and CUPS settings survive the A/B update"); printing(vm, "FP3", "again")
            if btmark:
                f16_after(vm, "F16u", btmark)
        f32_record(pre32, mid32, final32)
        rc = 0
    except (TimeoutError, RuntimeError) as e:
        record("HARNESS", False, f"aborted: {e}")
        if "fatal sign" in str(e) and "Kernel panic" not in str(e) and vm.proc and vm.proc.poll() is None:
            diagnose(vm, f"fatal console sign: {e}")
    if rc == 0:
        vm.poweroff()
    elif vm.proc and vm.proc.poll() is None:
        vm.kill()
    total = (time.time() - t0) / 60
    print("\nSUMMARY (total %.0f min, accel=%s)" % (total, env["accel"]))
    for r in RESULTS:
        print(" | ".join((r["test"], r["verdict"], r["detail"])))
    logf.close()
    if a.results:
        json.dump({"env": env, "minutes": round(total, 1),
                   "criteria": "test/qemu/CRITERIA-FIRSTBOOT.md, test/qemu/CRITERIA-BOXBUNDLE.md",
                   "results": RESULTS}, open(a.results, "w"), indent=2)
    shutil.rmtree(os.path.join(a.work, "seed"), ignore_errors=True)
    return 0 if RESULTS and all(r["verdict"] == "PASS" for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
