#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""OneMind QEMU battery, power cut in the first minute and during Files upload (F26-F28, F33, F35 and F39). Criteria: CRITERIA-FIRSTBOOT.md §21, §22, §25, §30 and §36
(pre-registered; never edited to make a result pass). VM 501 bug 1 (2026-11-25): a power cut about 45 s after the
first boot left k3s's keys, certificates, token and node password empty and k3s never came back. Refs #234.

A power cut is SIGKILL of QEMU (guest memory is lost, the disk image keeps what the guest flushed).
What this does NOT model: the disk is opened with cache=writeback, and the host itself does not crash, so writes
the guest had already sent to its virtual disk but not flushed still reach the image (the host keeps them). A real
disk can lose such writes from its own cache. The test therefore proves what is lost with the guest's page cache
(the VM 501 bug: files k3s never wrote back), not losses inside a drive's write cache; fsync and syncfs, which the
fix relies on, send a flush that a real drive honours.
  F26  first boot as a hub (NoCloud seed, as F1); 25 s after the "configured" console line, power cut; boot again:
       same box, no new owner token, committed boot, k3s healthy, no empty k3s file.
  F27  on that healthy box (the fixture's test app deleted, §22): write owner/app/gateway markers, stop k3s, empty
       every k3s file, power cut, boot again: the repair ran, k3s healthy, markers and token intact, damaged files kept.
  F33  with an app in the cluster (the fixture's app is back, §25): only the agent's certificates, keys and kubelet
       kubeconfig emptied, power cut: repaired by itself without the datastore, the app keeps its uid.
  F28  then the same app, every k3s file emptied: NOT repaired by itself; F28h: k3s is held (skipped by its
       ExecCondition, not restarted) and the datastore is unchanged for 60 s; the owner approves "Reset k3s state" in
       the rescue console, then k3s is healthy and the markers are intact.

  F35  during a 32 MiB Files upload: confirm bytes are still arriving, cut power, reboot and read back the control.
  F39  last (§36, #1649): with k3s stopped, delete one coredns layer blob and its top unpacked snapshot while containerd's
       records still list them, cut power: settle removes the damaged image, k3s imports it again, coredns is Ready.

Needs the battery's fixtures (`make fixtures`). Run: make powercut BOARD=x86_64-efi (Linux with KVM).
"""
import argparse, base64, hashlib, importlib.util, json, os, platform, re, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, fn):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fn))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fb = _load("firstboot_h", "firstboot.py")
battery = fb.battery

CUT_AFTER_S = 25                      # CRITERIA-FIRSTBOOT.md §21, F26
HEALTHY_S = 900
SETTLED = "/data/onemind/firstboot/k3s-settled"
SETTLE_UNIT = "onemind-k3s-settle.service"
SETTLE_WAIT_S = 900                   # F39's start: as long as settle itself waits for k3s (SETTLE_TIMEOUT_S)
RECOVERY = re.compile(r"ONEMIND-K3S-RECOVERY: [^\n]*")
NODE_ID = re.compile(r"node_id=(\w+)")
# The k3s files of CRITERIA-FIRSTBOOT.md §21. One shell list, used to check and to empty them.
K3S_FILES = ("/data/k3s/server/token /data/k3s/server/tls/*.crt /data/k3s/server/tls/*.key /data/k3s/agent/*.crt "
             "/data/k3s/agent/*.key /data/k3s/agent/kubelet.kubeconfig /etc/rancher/node/password "
             "/data/k3s/agent/etc/containerd/config.toml")
MARKERS = {"owner": "/data/onemind/f14-owner-marker", "volume": "/data/k3s/storage/f14-pv/marker",
           "gateway": "/data/onemind/gateway/f14-gateway-marker"}
RESULTS = []
record = fb.record
fb.RESULTS = RESULTS


HEALTHY_TIMEOUT = [HEALTHY_S]        # --healthy-timeout shortens it for debugging runs only; the criterion is HEALTHY_S


def k3s_healthy(vm, timeout=None):
    """The gate's own check (G1-G6) until it prints ok. Returns (ok, last line)."""
    timeout = timeout or HEALTHY_TIMEOUT[0]
    _, out = vm.run(f"t0=$SECONDS; while :; do r=$(/usr/lib/onemind/onemind-k3s-check 2>&1); "
                    f"case \"$r\" in ok*) echo K3S=ok; break;; esac; "
                    f"[ $((SECONDS - t0)) -ge {timeout} ] && {{ echo K3S=timeout; break; }}; sleep 5; done; echo LAST=\"$r\"",
                    timeout + 90)
    ok = re.search(r"^K3S=ok\s*$", out, re.M) is not None
    last = (re.findall(r"^LAST=(.*)$", out, re.M) or [""])[-1]
    return ok, last


def empty_k3s_files(vm):
    """Names of the k3s files that are empty or missing (the F26 'none empty' check), and how many were looked at."""
    _, out = vm.run(f"n=0; for f in {K3S_FILES}; do [ -e \"$f\" ] || {{ echo BAD $f missing; continue; }}; n=$((n+1)); "
                    "[ -s \"$f\" ] || echo BAD $f empty; done; echo CHECKED=$n")
    bad = re.findall(r"^BAD (\S+ \w+)\s*$", out, re.M)
    n = int((re.findall(r"^CHECKED=(\d+)", out, re.M) or ["0"])[-1])
    return bad, n


def diagnose(vm, why):
    vm.mark(f"DIAGNOSE ({why}): k3s journal and the repair's files")
    try:
        # The k3s journal first and the pods' own words last, so a cut tail keeps what explains a crash loop.
        _, out = vm.run("journalctl -u k3s --no-pager -n 25 -o cat | cut -c1-220; "
                        "journalctl -u k3s --no-pager -o cat | grep -iE 'x509|certificate|unauthorized|token' | tail -8 | cut -c1-220; "
                        "ls -la /data/k3s/server/tls /data/onemind/k3s-recovery 2>&1 | head -30; "
                        f"{fb.PY} -I -c 'import json; d=json.load(open(\"/data/onemind/k3s-recovery/last.json\")); d.pop(\"damaged\", None); print(d)' 2>&1 | cut -c1-1500; "
                        "ls -la /data/k3s/server/manifests 2>&1 | cut -c1-120; "
                        # F-48 (F39 flake): what containerd still lists, what holds it, and what the repair said.
                        "echo '== ctr snapshots ls'; k3s ctr -n k8s.io snapshots ls 2>&1 | cut -c1-200 | head -60; "
                        "echo '== ctr containers ls'; k3s ctr -n k8s.io containers ls 2>&1 | cut -c1-200 | head -30; "
                        "echo '== ctr leases ls'; k3s ctr -n k8s.io leases ls 2>&1 | cut -c1-200 | head -20; "
                        f"echo '== settle unit'; systemctl show {SETTLE_UNIT} -p ActiveState,SubState,Result,ConditionResult,ExecMainCode,ExecMainStatus; "
                        f"test -s {SETTLED} && echo k3s-settled=present || echo k3s-settled=absent; "
                        "echo '== settle image store'; journalctl -u onemind-k3s-settle --no-pager -o cat 2>&1 "
                        "| grep -E 'image store|ONEMIND-K3S-IMAGES' | tail -30 | cut -c1-300; "
                        "k3s crictl ps -a 2>&1 | cut -c1-160 | head -20; "
                        "k3s kubectl get pods -A 2>&1 | cut -c1-160; "
                        "k3s kubectl get pods -A --no-headers 2>/dev/null | awk '$4 ~ /CrashLoop|Error/ {print $1, $2}' | head -4 | "
                        "while read ns pod; do echo \"== logs --previous $ns/$pod\"; k3s kubectl -n $ns logs $pod --all-containers --previous --tail=15 2>&1 | cut -c1-240; "
                        "k3s kubectl -n $ns get pod $pod -o jsonpath='{range .status.containerStatuses[*]}{.name} {.lastState.terminated.reason} exit={.lastState.terminated.exitCode} {.lastState.terminated.message}{\"\\n\"}{end}' 2>&1 | cut -c1-300; done", 180)
        print(out[-24000:], flush=True)
    except (TimeoutError, RuntimeError, OSError) as e:
        vm.mark(f"DIAGNOSE failed: {e}")


def boot_again(vm, tag):
    """Start QEMU on the same disk after the power cut; returns once the box has the shell and the gate has decided."""
    vm.restart(tag)
    # expect_line, not expect: the serial reader hands over whatever the pipe holds, so a plain match can end inside
    # the line and F26 read node_id=1 for 1d52bb4f1879 (run 50470445761, 2026-12-19). Same fix as #324.
    al = vm.expect_line(fb.ALREADY, 900).group(0)
    vm.pos = 0                       # first boot's line and the gate's can come in either order
    g = vm.wait_gate()
    vm.shell_ready()
    return al, g


def write_markers(vm):
    """Three files of random content (owner data, an app's volume, the gateway's folder), synced. Returns sha256s."""
    script = ""
    for path in MARKERS.values():
        script += f"mkdir -p $(dirname {path}); head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \\n' > {path}; "
    script += "sync; "
    for name, path in MARKERS.items():
        script += f"echo MARK-{name}=$(sha256sum {path} | cut -c1-64); "
    _, out = vm.run(script.rstrip("; "), 120)
    return {n: (re.findall(rf"^MARK-{n}=(\w+)", out, re.M) or [""])[-1] for n in MARKERS}


def read_markers(vm):
    _, out = vm.run("; ".join(f"echo MARK2-{n}=$(sha256sum {p} | cut -c1-64)" for n, p in MARKERS.items()))
    return {n: (re.findall(rf"^MARK2-{n}=(\w+)", out, re.M) or [""])[-1] for n in MARKERS}


def empty_and_cut(vm):
    """Stop k3s, empty every k3s file, sync, power cut. Returns how many files were emptied."""
    _, out = vm.run(f"systemctl stop k3s; n=0; for f in {K3S_FILES}; do [ -e \"$f\" ] || continue; : > \"$f\"; n=$((n+1)); done; "
                    "sync; echo EMPTIED=$n")
    emptied = int((re.findall(r"^EMPTIED=(\d+)", out, re.M) or ["0"])[-1])
    vm.kill()
    return emptied


def quarantine_dirs(vm):
    _, out = vm.run("echo QDIRS=$(ls -d /data/onemind/k3s-recovery/*/ 2>/dev/null | wc -l); "
                    "echo QEMPTY=$(find /data/onemind/k3s-recovery -mindepth 2 -type f -size 0 2>/dev/null | wc -l); "
                    f"echo LASTACTION=$({fb.PY} -I -c 'import json; print(json.load(open(\"/data/onemind/k3s-recovery/last.json\"))[\"action\"])' 2>/dev/null || echo none)")
    get = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or [""])[-1]
    return int(get("QDIRS") or 0), int(get("QEMPTY") or 0), get("LASTACTION")


RESCUE = ("curl -s --cacert /data/onemind/identity/ca.pem --resolve onemind.local:7443:127.0.0.1 "
          "-w '\\nHTTP=%{http_code}\\n' ")


def rescue_post(vm, token, csrf, confirm="reset k3s", with_token=True):
    auth = f"-H 'Authorization: Bearer {token}' " if with_token else ""
    form = (f"--data-urlencode 'csrf={csrf}' " if csrf else "") + f"--data-urlencode 'confirm={confirm}' "
    _, out = vm.run(f"{RESCUE}{auth}{form}https://onemind.local:7443/reset-k3s")
    return (re.findall(r"^HTTP=(\d+)", out, re.M) or ["0"])[-1]


def rescue_status(vm, token):
    """The rescue console's status.json for the owner: (k3s_recovery action, csrf token)."""
    _, out = vm.run("curl -s --cacert /data/onemind/identity/ca.pem --resolve onemind.local:7443:127.0.0.1 "
                    f"-H 'Authorization: Bearer {token}' -o /run/pc-status.json https://onemind.local:7443/status.json; "
                    f"{fb.PY} -I -c 'import json; d=json.load(open(\"/run/pc-status.json\")); "
                    "print(\"ACTION=\" + str((d.get(\"k3s_recovery\") or {}).get(\"action\")), \"CSRF=\" + d.get(\"csrf\", \"\"))' 2>&1; "
                    "rm -f /run/pc-status.json")
    m = re.search(r"^ACTION=(\S+) CSRF=(\w*)\s*$", out, re.M)
    return (m.group(1), m.group(2)) if m else ("", "")


AGENT_FILES = "/data/k3s/agent/*.crt /data/k3s/agent/*.key /data/k3s/agent/kubelet.kubeconfig"   # F33: these only
DB_FILES = ("/data/k3s/server/db/state.db", "/data/k3s/server/db/state.db-wal")


def app_uid(vm, wait=300):
    """Waits until the fixture's apps/broken-app answers; returns its metadata.uid ("" if it never did).
    The uid comes from the same call that answered: a second kubectl call after the wait could fail on its own
    and read as a missing app (F28 in CI #1458, where the wait had just succeeded)."""
    _, out = vm.run(f"t0=$SECONDS; uid=; until uid=$(k3s kubectl -n apps get deployment broken-app "
                    "-o jsonpath='{.metadata.uid}' 2>/dev/null) && [ -n \"$uid\" ]; do "
                    f"uid=; [ $((SECONDS - t0)) -ge {wait} ] && break; sleep 5; done; echo UID=$uid", wait + 60)
    return (re.findall(r"^UID=(\S*)\s*$", out, re.M) or [""])[-1]


def owner_app_present(vm, wait=300):
    """F28: True once the fixture's apps/broken-app answers, False if it never did within `wait` seconds.
    The answer comes from the wait loop itself (APP=present or APP=absent): a second kubectl call after the
    wait failed on its own in CI #1458 and read as a missing app although the wait had just succeeded."""
    _, out = vm.run("t0=$SECONDS; app=absent; until k3s kubectl -n apps get deployment broken-app >/dev/null 2>&1 "
                    f"&& app=present; do [ $((SECONDS - t0)) -ge {wait} ] && break; sleep 5; done; echo APP=$app",
                    wait + 60)
    return (re.findall(r"^APP=(\S*)\s*$", out, re.M) or [""])[-1] == "present"


def delete_fixture_app(vm):
    """F27's starting state (CRITERIA-FIRSTBOOT.md §22): the healthy box with the fixture's apps/broken-app deleted,
    waited for. F35 reboots the box right before F27 and only waits for the gateway, so k3s may still be starting: then
    there is no kubeconfig yet, `k3s kubectl` falls back to localhost:8080 (the gateway, which answers HTML) and the
    delete fails while the app stays in the datastore. Wait for the gate's own k3s check and for the app, delete it,
    and confirm the API server says NotFound; a box that cannot reach this state aborts the run (HARNESS, a FAIL)."""
    healthy, last = k3s_healthy(vm)
    if not healthy:
        diagnose(vm, f"k3s not healthy before F27: {last}")
        raise RuntimeError(f"F27 starting state: k3s not healthy ({last})")
    if not app_uid(vm):
        raise RuntimeError("F27 starting state: the fixture's apps/broken-app never answered")
    _, out = vm.run("k3s kubectl -n apps delete deployment broken-app --wait=true --timeout=90s 2>&1 | tail -2; sleep 10; "
                    "echo GONE=$(k3s kubectl -n apps get deployment broken-app 2>&1 | grep -c NotFound)", 180)
    if (re.findall(r"^GONE=(\d+)", out, re.M) or ["0"])[-1] == "0":
        raise RuntimeError(f"F27 starting state: apps/broken-app not confirmed deleted: {out.strip()[-300:]}")


def recovery_listing(vm):
    """(folders under k3s-recovery, last.json's action, scope and moved list)."""
    _, out = vm.run("for d in /data/onemind/k3s-recovery/*/; do echo QDIR=$d; done; "
                    f"{fb.PY} -I -c 'import json; d=json.load(open(\"/data/onemind/k3s-recovery/last.json\")); "
                    "print(\"LAST=\" + json.dumps({k: d.get(k) for k in (\"action\", \"scope\", \"moved\")}))' 2>&1")
    dirs = sorted(d.rstrip("/") for d in re.findall(r"^QDIR=(/data/onemind/k3s-recovery/\S+)\s*$", out, re.M))
    m = re.search(r"^LAST=(\{.*\})\s*$", out, re.M)
    last = json.loads(m.group(1)) if m else {}
    return dirs, last


def empty_files_in(vm, folder):
    _, out = vm.run(f"echo QEMPTY=$(find {folder} -type f -size 0 2>/dev/null | wc -l)")
    return int((re.findall(r"^QEMPTY=(\d+)", out, re.M) or ["0"])[-1])


def file_sha(vm, path):
    _, out = vm.run(f"echo SHA=$( [ -s {path} ] && sha256sum {path} | cut -c1-64 || echo none)")
    return (re.findall(r"^SHA=(\S+)", out, re.M) or [""])[-1]


def hold_state(vm):
    """k3s's unit state and the datastore files (size:sha256 or absent): F28h."""
    script = ("echo ACTIVE=$(systemctl show -p ActiveState --value k3s.service); "
              "echo RESULT=$(systemctl show -p Result --value k3s.service); "
              "echo NRESTARTS=$(systemctl show -p NRestarts --value k3s.service); ")
    for i, f in enumerate(DB_FILES):
        script += f"echo DB{i}=$( [ -e {f} ] && echo $(stat -c %s {f}):$(sha256sum {f} | cut -c1-64) || echo absent); "
    _, out = vm.run(script.rstrip("; "))
    get = lambda k: (re.findall(rf"^{k}=(\S*)\s*$", out, re.M) or [""])[-1]
    return {"active": get("ACTIVE"), "result": get("RESULT"), "nrestarts": get("NRESTARTS"),
            "db": [get(f"DB{i}") for i in range(len(DB_FILES))]}


def gateway_journal(vm, why):
    """The gateway never answered (CI #1627: a crash loop after the cut, and no traceback in the log): put its
    journal in the log so the cause is visible. Keeps the run's fail-fast setting as it was."""
    ff = getattr(vm, "failfast", False)
    try:
        fb.diagnose(vm, why)
    finally:
        vm.failfast = ff


def owner_ok(vm, token):
    return fb.http_code(vm, f"{fb.GW}/v1/nodes", token, timeout=600) == "200"


def f35(vm, token):
    """Prove a live, uncommitted PATCH cannot expose its partial file after reboot."""
    vm.mark("F35: cut power while the gateway is receiving a Files upload")
    # F26's owner read happens before the final k3s settle check. Wait for the
    # actual Files route right before sending the first control upload.
    files = f"{fb.GW}/v1/files/list?root=home%3Aowner"
    ready = fb.http_code(vm, files, token, timeout=120) if token else "missing-owner-token"
    if ready != "200":
        record("F35", False, f"the Files gateway was unavailable before setup (status={ready})")
        gateway_journal(vm, f"F35: the Files gateway was unavailable (status={ready})")
        return
    control = "powercut-control.txt"
    filename = "powercut-upload.bin"
    payload = b"Files control before power cut\n"
    expected = hashlib.sha256(payload).hexdigest()
    encoded = base64.b64encode(payload).decode()
    length = 32 * 1024 * 1024
    # Upload-Length is the whole file. The gateway's default request guard
    # limits each PATCH to 256 KiB, so cut inside a supported 128 KiB chunk.
    chunk_size = 128 * 1024
    api = f"curl -sS --connect-timeout 5 -H 'Authorization: Bearer {token}'"
    tus = "-H 'Tus-Resumable: 1.0.0'"
    patch = f"{api} -f {tus} -X PATCH -H 'Upload-Offset: 0' -H 'Content-Type: application/offset+octet-stream'"
    root = "root aG9tZTpvd25lcg==,path Lw=="

    def create(name, size, options=""):
        metadata = f"{root},filename {base64.b64encode(name.encode()).decode()}"
        return (f"{api} -f {options} {tus} -X POST -H 'Upload-Length: {size}' "
                f"-H 'Upload-Metadata: {metadata}' {fb.GW}/v1/files/uploads | jq -er '.id'")

    def path(operation, name):
        return f"'{fb.GW}/v1/files/{operation}?root=home%3Aowner&path=%2F{name}'"

    rc, before = vm.run(
        f"printf %s {encoded} | base64 -d > /run/f35-control && "
        f"control=$({create(control, len(payload), '--retry 3 --retry-connrefused')}) && "
        f"{patch} --data-binary @/run/f35-control {fb.GW}/v1/files/uploads/\"$control\" && "
        f"echo F35_CONTROL=$({api} -f {path('download', control)} | sha256sum | cut -c1-64)",
        120,
    )
    if rc != 0 or f"F35_CONTROL={expected}" not in before:
        curl_errors = re.findall(r"^curl: \((\d+)\)", before, re.M)
        record("F35", False, f"control file could not be uploaded and read back (exit={rc}, curl={curl_errors})")
        # CI #1739: curl exit 7 (connection refused) right after the Files list answered 200, with no journal in the
        # log; show the gateway's journal so a restart or crash between the two calls is visible.
        gateway_journal(vm, f"F35: the control upload failed (exit={rc}, curl={curl_errors})")
        return

    rc, in_flight = vm.run(
        f"upload=$({create(filename, length)}) && truncate -s {chunk_size} /run/f35-upload && "
        f"test -f /data/onemind/files/.system/uploads/\"$upload.part\" && "
        f"{{ {patch} --limit-rate 8k --data-binary @/run/f35-upload "
        f"{fb.GW}/v1/files/uploads/\"$upload\" </dev/null >/run/f35-patch.log 2>&1 & sender=$!; "
        f"for i in $(seq 1 100); do "
        "if ! kill -0 \"$sender\" 2>/dev/null; then wait \"$sender\"; echo F35_PATCH_EXIT=$?; "
        "grep '^curl: ' /run/f35-patch.log; break; fi; "
        f"bytes=$(stat -c %s /data/onemind/files/.system/uploads/\"$upload.part\" 2>/dev/null) || break; "
        f"if [ \"$bytes\" -gt 0 ] && [ \"$bytes\" -lt {chunk_size} ] && kill -0 \"$sender\" 2>/dev/null; then "
        "echo F35_BYTES=\"$bytes\"; break; fi; sleep 0.1; done; }",
        120,
    )
    measured = re.search(r"^F35_BYTES=([1-9][0-9]*)\s*$", in_flight, re.M)
    if rc != 0 or measured is None or int(measured[1]) >= chunk_size:
        sender_exit = re.search(r"^F35_PATCH_EXIT=(\d+)\s*$", in_flight, re.M)
        curl_errors = re.findall(r"^curl: \((\d+)\)", in_flight, re.M)
        record("F35", False, f"no verified mid-PATCH window (exit={rc}, "
               f"sender={sender_exit[1] if sender_exit else 'unknown'}, curl={curl_errors})")
        return

    vm.kill()
    _, gate = boot_again(vm, "F35 reboot after interrupting Files PATCH")
    status = "-o /dev/null -w '%{http_code}'"
    healthy = fb.http_code(vm, f"{fb.GW}/healthz", timeout=600) == "200"
    rc, after = vm.run(
        f"if {api} -f '{fb.GW}/v1/files/list?root=home%3Aowner&path=%2F' "
        f"| jq -e 'type == \"array\" and all(.[]; .name != \"{filename}\")' >/dev/null; "
        "then echo F35_LIST=clean; fi; "
        f"echo F35_STAT=$({api} {status} {path('stat', filename)}); "
        f"echo F35_DOWNLOAD=$({api} {status} {path('download', filename)}); "
        f"echo F35_CONTROL=$({api} -f {path('download', control)} | sha256sum | cut -c1-64)",
        120,
    )
    checks = {
        "gateway_healthy": healthy,
        "listing_clean": "F35_LIST=clean" in after,
        "partial_stat_404": "F35_STAT=404" in after,
        "partial_download_404": "F35_DOWNLOAD=404" in after,
        "control_hash_unchanged": f"F35_CONTROL={expected}" in after,
    }
    record("F35", rc == 0 and all(checks.values()),
           f"partial_bytes={measured[1]} patch_bytes={chunk_size} announced_bytes={length} gate={gate} "
           + " ".join(f"{key}={value}" for key, value in checks.items()))


# F39 (§36): on the box, find what to delete for the coredns image. Run with the gateway's Python; prints KEY=value lines.
F38_PROBE = r"""
import hashlib, json, platform, re, subprocess, sys
K = ["k3s", "ctr", "-n", "k8s.io"]
def sh(*a):
    return subprocess.run(K + list(a), capture_output=True, text=True, check=True, timeout=60).stdout
def blob(d):
    return json.loads(sh("content", "get", d))
img = sys.argv[1]
first, _, rest = img.partition("/")
ref = img if rest and ("." in first or ":" in first or first == "localhost") else ("docker.io/" + img if rest else "docker.io/library/" + img)
rows = [l.split() for l in sh("images", "ls", "name==" + ref).splitlines()[1:] if l.strip()]
target = rows[0][2]
m = blob(target)
if "manifests" in m:
    arch = {"x86_64": "amd64", "aarch64": "arm64"}[platform.machine()]
    m = blob(next(x["digest"] for x in m["manifests"] if (x.get("platform") or {}).get("architecture") == arch
                  and (x.get("platform") or {}).get("os") == "linux"))
cfg = blob(m["config"]["digest"])
chain = cfg["rootfs"]["diff_ids"][0]
for d in cfg["rootfs"]["diff_ids"][1:]:
    chain = "sha256:" + hashlib.sha256((chain + " " + d).encode()).hexdigest()
out = subprocess.run(K + ["snapshots", "view", "--mounts", "f38-probe", chain], capture_output=True, text=True, timeout=60).stdout
subprocess.run(K + ["snapshots", "rm", "f38-probe"], capture_output=True, timeout=60)
snap = re.search(r"(/data/k3s/agent/containerd/io\.containerd\.snapshotter\.v1\.overlayfs/snapshots/\d+)/fs", out)
print("F38REF=" + ref)
print("F38LAYER=/data/k3s/agent/containerd/io.containerd.content.v1.content/blobs/sha256/" + m["layers"][-1]["digest"].split(":", 1)[1])
print("F38SNAP=" + (snap.group(1) if snap else ""))
"""


# F39: on the box, wait until settle has ended well. argv: unit, marker, seconds. Prints one KEY=value line of facts.
# systemd (257 in Debian 13) may forget an ended unit that no other unit names: `systemctl show` then reads ConditionResult=no
# and no exit code, as for a unit that was skipped. So success also needs systemd's own message about the unit's last run
# ("Deactivated successfully", MESSAGE_ID in systemd's sd-messages.h). A skipped or failed run does not have it.
SETTLE_PROBE = r"""
import json, os, subprocess, sys, time
UNIT, MARKER, WAIT = sys.argv[1], sys.argv[2], float(sys.argv[3])
STEP = float(sys.argv[4]) if len(sys.argv) > 4 else 2
RUNS = {"39f53479d3a045ac8e11786248231fbf": "started", "7ad2d189f7e94e70a38c781354912448": "succeeded",
        "d9b373ed55a64feb8242e02dbe79a49c": "failed"}
KEYS = ("LoadState", "ActiveState", "SubState", "Result", "ConditionResult", "ExecMainCode", "ExecMainStatus")
def out(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
def look():
    f = dict(l.split("=", 1) for l in out("systemctl", "show", UNIT, "-p", ",".join(KEYS)).splitlines() if "=" in l)
    f = {k: f.get(k, "") for k in KEYS}
    f["LastRun"] = "none"
    for l in out("journalctl", "-b", "-q", "--no-pager", "-o", "json", "--output-fields=MESSAGE_ID", "_PID=1", "UNIT=" + UNIT,
                 *("MESSAGE_ID=" + i for i in RUNS)).splitlines():
        f["LastRun"] = RUNS.get(json.loads(l).get("MESSAGE_ID"), f["LastRun"])
    f["Marker"] = "present" if os.path.exists(MARKER) and os.path.getsize(MARKER) else "absent"
    return f
def good(f):
    kept = f["ExecMainCode"] not in ("", "0")          # systemd still knows the last run: then its exit has to be a clean one
    return (f["LoadState"] == "loaded" and f["ActiveState"] == "inactive" and f["SubState"] == "dead" and f["Result"] == "success"
            and f["LastRun"] == "succeeded" and f["Marker"] == "present"
            and (not kept or (f["ExecMainCode"], f["ExecMainStatus"], f["ConditionResult"]) == ("1", "0", "yes")))
end, ended = time.monotonic() + WAIT, 0
while True:
    f = look()
    if good(f):
        verdict = "ok"; break
    # Ended, or not there, in three looks running: it will not finish by itself any more.
    ended = ended + 1 if f["ActiveState"] in ("inactive", "failed", "") else 0
    if ended >= 3:
        verdict = "ended-without-success"; break
    if time.monotonic() >= end:
        verdict = "timeout"; break
    time.sleep(STEP)
print("SETTLE=" + verdict + " " + " ".join(k + "=" + (v or "?") for k, v in f.items()), flush=True)
"""


def settle_finished(vm, wait=SETTLE_WAIT_S):
    """(settle ended successfully and its marker is there, the facts as one line). Bounded by `wait`."""
    fb.send_file(vm, "/run/f39-settle.py", SETTLE_PROBE.strip() + "\n")   # in pieces: too long for one serial line
    _, out = vm.run(f"{fb.PY} -I /run/f39-settle.py {SETTLE_UNIT} {SETTLED} {wait}; rm -f /run/f39-settle.py", wait + 120)
    facts = (re.findall(r"^SETTLE=([^\r\n]*)", out, re.M) or ["no answer"])[-1].strip()
    return facts.split(" ")[0] == "ok", facts


def coredns_ready(vm, timeout=HEALTHY_S):
    """F39: seconds until a kube-system coredns pod is Ready on THIS boot (None if not within timeout).
    Harness fix after image run 47237676914 (named under section 1's rule): right after a power cut the API serves
    the pods' statuses from before the cut, so coredns read Ready=True 6 s after the gate while its container was
    of the last boot. A pod counts only when Ready=True and every container ID it names has a RUNNING task in
    containerd now (tasks do not survive a reboot)."""
    _, out = vm.run(f"t0=$SECONDS; while :; do run=\" $(k3s ctr -n k8s.io tasks ls 2>/dev/null | awk '$3==\"RUNNING\"{{printf \"%s \", $1}}')\"; "
                    "r=$(k3s kubectl -n kube-system get pods -l k8s-app=kube-dns "
                    "-o jsonpath='{range .items[*]}{.status.conditions[?(@.type==\"Ready\")].status}{\" \"}{.status.containerStatuses[*].containerID}{\"\\n\"}{end}' 2>/dev/null "
                    "| while read -r st ids; do [ \"$st\" = True ] && [ -n \"$ids\" ] || continue; f=1; "
                    "for i in $ids; do case \"$run\" in (*\" ${i#*://} \"*) ;; (*) f=;; esac; done; [ -n \"$f\" ] && echo True; done); "
                    "case \"$r\" in *True*) echo CDNS=$((SECONDS - t0)); break;; esac; "
                    f"[ $((SECONDS - t0)) -ge {timeout} ] && {{ echo CDNS=timeout; break; }}; sleep 5; done", timeout + 90)
    v = (re.findall(r"^CDNS=(\S+)\s*$", out, re.M) or ["timeout"])[-1]
    return int(v) if v.isdigit() else None


def f38(vm, token):
    """§36: a damaged image store (coredns) after a power cut is repaired by settle (#1649)."""
    vm.mark("F39 damaged image store (coredns): delete a layer blob and its unpacked top layer, power cut, repair")
    healthy, last = k3s_healthy(vm)
    if not healthy:
        diagnose(vm, f"k3s not healthy before F39: {last}")
        record("F39", False, f"starting state: k3s not healthy ({last})")
        return
    # F28's approved reset started settle again. k3s is healthy before settle has written its marker, and a marker written
    # after the damage below makes the next boot skip settle, and with it the repair this case judges (run 52956036183).
    settled, facts = settle_finished(vm)
    print(f"F39 settle after F28's reset: {facts}", flush=True)
    if not settled:
        diagnose(vm, f"settle did not finish before F39: {facts}")
        record("F39", False, f"starting state: settle did not finish, nothing was damaged ({facts})")
        return
    probe = base64.b64encode(F38_PROBE.encode()).decode()
    _, out = vm.run("img=$(k3s kubectl -n kube-system get pods -l k8s-app=kube-dns -o jsonpath='{.items[0].spec.containers[0].image}'); "
                    f"echo {probe} | base64 -d > /run/f38-probe.py; {fb.PY} -I /run/f38-probe.py \"$img\" 2>&1 | tail -5; "
                    "rm -f /run/f38-probe.py", 180)
    get = lambda k, o=None: (re.findall(rf"^{k}=(\S*)\s*$", o if o is not None else out, re.M) or [""])[-1]
    ref, layer, snap = get("F38REF"), get("F38LAYER"), get("F38SNAP")
    dirs0, _ = recovery_listing(vm)
    marks = write_markers(vm)
    _, out = vm.run(f"echo HAD=$([ -s '{layer}' ] && [ -d '{snap}/fs' ] && echo yes || echo no); systemctl stop k3s; "
                    f"rm -f '{layer}'; rm -rf '{snap}'; rm -f {SETTLED}; sync; "
                    f"echo GONE=$([ ! -e '{layer}' ] && [ ! -e '{snap}' ] && echo yes || echo no); "
                    f"echo UNSETTLED=$([ ! -e {SETTLED} ] && echo yes || echo no)", 180)
    injected = (bool(ref and layer and snap) and get("HAD", out) == "yes" and get("GONE", out) == "yes"
                and get("UNSETTLED", out) == "yes")
    if not injected:
        record("F39", False, f"injection not confirmed (harness): ref={ref!r} layer={layer!r} snap={snap!r} {out.strip()[-300:]}")
        return
    vm.kill()
    al, g = boot_again(vm, "F39 boot after the damaged image store")
    secs = coredns_ready(vm)
    line = re.search(r"ONEMIND-K3S-IMAGES: repaired[^\n]*", vm.since(0))
    if secs is None:
        diagnose(vm, "F39: coredns not Ready after the damaged image store")
    _, out = vm.run(f"{fb.PY} -I -c 'import json; d=json.load(open(\"/data/onemind/k3s-recovery/last.json\")); "
                    "print(\"LAST=\" + json.dumps({k: d.get(k) for k in (\"action\", \"removed\", \"found_by\", \"stuck_pods\", \"reason\")}))' 2>&1; "
                    f"echo BLOB=$([ -s '{layer}' ] && echo back || echo missing)")
    m = re.search(r"^LAST=(\{.*\})\s*$", out, re.M)
    lastrec = json.loads(m.group(1)) if m else {}
    dirs1, _ = recovery_listing(vm)
    marks2 = read_markers(vm)
    tok_200 = bool(token) and owner_ok(vm, token)
    removed = lastrec.get("removed") or []
    stuck = [(s.get("reason"), (s.get("message") or "")[:140]) for s in (lastrec.get("stuck_pods") or [])[:1]]
    c = {"injected": injected, "coredns_ready": secs is not None, "record_image_repaired": lastrec.get("action") == "image-repaired",
         "record_names_coredns": any("coredns" in r for r in removed), "repaired_line": line is not None,
         "blob_back": "BLOB=back" in out, "no_new_quarantine_folder": dirs1 == dirs0,
         "markers_kept": all(len(v) == 64 for v in marks.values()) and marks == marks2, "token_200": tok_200}
    record("F39", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
           + f" ready_after={secs}s ref={ref} removed={removed} found_by={lastrec.get('found_by')} stuck={stuck} "
           f"reason={lastrec.get('reason')} gate={g}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True, choices=sorted(battery.BOARDS))
    ap.add_argument("--fixtures", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--results")
    limit = ap.add_mutually_exclusive_group()
    limit.add_argument("--only-f26", action="store_true", help="debugging: stop after F26")
    limit.add_argument("--through-f35", action="store_true", help="run F26 and the Files upload power cut")
    ap.add_argument("--healthy-timeout", type=int, default=HEALTHY_S, help="debugging only; the criterion is 900 s")
    a = ap.parse_args()
    HEALTHY_TIMEOUT[0] = a.healthy_timeout
    fb.make_work(a.fixtures, a.work)
    logf = open(a.log, "w")
    t0 = time.time()
    vm = battery.VM(a.board, a.work, logf, a.work)
    env = {"board": a.board, "accel": vm.accel, "cpu": vm.cpu, "host_cpus": os.cpu_count(), "host_machine": platform.machine()}
    print(f"ENV {json.dumps(env)}", flush=True)
    rc = 1
    try:
        # ---- F26: the cut, 25 s after first boot configured the box
        vm.mark("F26 first boot as hub, power cut 25 s after the configured line")
        vm.start()
        cfg = vm.expect(fb.CONFIGURED, 900).group(0)
        seen = time.time()
        node1 = (NODE_ID.findall(cfg) or [""])[0]
        time.sleep(3)
        toks = fb.TOKEN.findall(vm.since(0))
        time.sleep(max(0, CUT_AFTER_S - (time.time() - seen)))
        vm.kill()
        token = toks[0] if toks else ""
        al, g = boot_again(vm, "F26 second boot after the power cut")
        node2 = (NODE_ID.findall(al) or [""])[0]
        new_tok = len(fb.TOKEN.findall(vm.since(0)))
        healthy, last = k3s_healthy(vm)
        if not healthy:
            diagnose(vm, f"k3s not healthy: {last}")
        bad, checked = empty_k3s_files(vm)
        sha = hashlib.sha256(token.encode()).hexdigest()
        _, out = vm.run(f"echo TOKSHA=$(grep -c {sha} /data/onemind/gateway/tokens.yaml)")
        tok_in_file = "TOKSHA=1" in out
        tok_200 = bool(token) and owner_ok(vm, token)
        if token and not tok_200:
            gateway_journal(vm, "F26: the gateway did not answer the owner's token after the power cut")
        recovered = RECOVERY.search(vm.since(0))
        # Recorded, not judged: the filesystem and options of /data (nodelalloc on ext4, flushoncommit on btrfs, set by
        # data-durable) and whether onemind-k3s-settle wrote its marker on this boot (it waits for the OS's own pods).
        _, out = vm.run("for i in $(seq 1 30); do test -s /data/onemind/firstboot/k3s-settled && break; sleep 2; done; "
                        "echo DATAFS=$(findmnt -no FSTYPE --mountpoint /data); echo DATAOPTS=$(findmnt -no OPTIONS --mountpoint /data); "
                        "echo SETTLED=$(test -s /data/onemind/firstboot/k3s-settled && echo yes || echo no)", 120)
        data_fs = (re.findall(r"^DATAFS=(\S*)", out, re.M) or ["?"])[-1]
        data_opts = (re.findall(r"^DATAOPTS=(\S*)", out, re.M) or ["?"])[-1]
        settled = (re.findall(r"^SETTLED=(\S*)", out, re.M) or ["?"])[-1]
        record("F26", len(toks) == 1 and bool(node1) and node1 == node2 and new_tok == 0 and g == ("committed-boot", "A", "1")
               and healthy and not bad and checked >= 8 and tok_in_file and tok_200,
               f"tokens_first_boot={len(toks)} node_id={node1}/{node2} new_tokens={new_tok} gate={g} k3s_healthy={healthy} "
               f"empty_or_missing={bad} files_checked={checked} token_hash_in_file={tok_in_file} token_200={tok_200} "
               f"recovery_ran={recovered.group(0)[:90] if recovered else None} data_fs={data_fs} data_opts={data_opts} "
               f"k3s_settled={settled} t={time.time() - t0:.0f}s")

        if a.only_f26:
            raise SystemExit(0 if RESULTS and RESULTS[-1]["verdict"] == "PASS" else 1)
        f35(vm, token)
        if a.through_f35:
            return finish(vm, logf, t0, env, a, rc=0)
        # ---- F27: corrupt k3s state on a healthy box with no owner app (the fixture's test app deleted, §22)
        vm.mark("F27 corrupt k3s state, power cut, repair")
        ids = fb.ident(vm)
        delete_fixture_app(vm)
        marks = write_markers(vm)
        emptied = empty_and_cut(vm)
        al, g = boot_again(vm, "F27 boot after the corrupted k3s state")
        rec = RECOVERY.search(vm.since(0))
        healthy, last = k3s_healthy(vm)
        if not healthy:
            diagnose(vm, f"k3s not healthy after repair: {last}")
        bad, checked = empty_k3s_files(vm)
        marks2 = read_markers(vm)
        qd, qe, action = quarantine_dirs(vm)
        ids2 = fb.ident(vm)
        tok_200 = bool(token) and owner_ok(vm, token)
        hz = fb.http_code(vm, f"{fb.GW}/healthz", timeout=600)
        c = {"emptied_enough": emptied >= 8, "recovery_line": rec is not None, "k3s_healthy": healthy, "none_empty": not bad and checked >= 8,
             "markers_kept": all(len(v) == 64 for v in marks.values()) and marks == marks2,
             "token_200": tok_200, "healthz_200": hz == "200", "damaged_files_kept": qd >= 1 and qe >= 1,
             "last_json_repaired": action == "repaired", "ids_unchanged": ids2 == ids and bool(ids["node_id"])}
        record("F27", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
               + f" emptied={emptied} recovery={rec.group(0)[:110] if rec else None} gate={g} t={time.time() - t0:.0f}s")

        # ---- F33: only the agent's certificates damaged, an owner's app in the cluster: repaired, cluster kept (§25)
        vm.mark("F33 agent certificates damaged with an owner app: repaired alone, the cluster is kept")
        uid = app_uid(vm)
        ids = fb.ident(vm)
        stok = file_sha(vm, "/data/k3s/server/token")
        dirs0, _ = recovery_listing(vm)
        marks = write_markers(vm)
        _, out = vm.run(f"systemctl stop k3s; n=0; for f in {AGENT_FILES}; do [ -e \"$f\" ] || continue; : > \"$f\"; "
                        "n=$((n+1)); done; sync; echo EMPTIED=$n")
        emptied = int((re.findall(r"^EMPTIED=(\d+)", out, re.M) or ["0"])[-1])
        vm.kill()
        al, g = boot_again(vm, "F33 boot after the damaged agent certificates")
        rep_line = re.search(r"ONEMIND-K3S-RECOVERY: repaired[^\n]*", vm.since(0))
        asked = re.search(r"ONEMIND-K3S-RECOVERY: NOT repaired", vm.since(0))
        healthy, last = k3s_healthy(vm)
        if not healthy:
            diagnose(vm, f"k3s not healthy after the agent repair: {last}")
        bad, checked = empty_k3s_files(vm)
        dirs1, lastrec = recovery_listing(vm)
        new = [d for d in dirs1 if d not in dirs0]
        qe = empty_files_in(vm, new[0]) if len(new) == 1 else 0
        _, out = vm.run("echo DBOK=$( [ -s /data/k3s/server/db/state.db ] && echo yes || echo no)")
        uid2 = app_uid(vm, 120)
        marks2 = read_markers(vm)
        ids2 = fb.ident(vm)
        tok_200 = bool(token) and owner_ok(vm, token)
        moved = lastrec.get("moved") or []
        c = {"app_before": bool(uid), "emptied_enough": emptied >= 3, "repaired_line": rep_line is not None,
             "no_approval_asked": asked is None,
             "record_agent": lastrec.get("action") == "repaired" and lastrec.get("scope") == "agent",
             "moved_only_agent": bool(moved) and all(m.startswith("k3s/agent/") for m in moved),
             "one_new_folder_with_damaged": len(new) == 1 and qe >= 1,
             "datastore_kept": "DBOK=yes" in out, "server_token_unchanged": stok == file_sha(vm, "/data/k3s/server/token") != "none",
             "k3s_healthy": healthy, "none_empty": not bad and checked >= 8, "same_app_uid": bool(uid) and uid2 == uid,
             "markers_kept": all(len(v) == 64 for v in marks.values()) and marks == marks2, "token_200": tok_200,
             "ids_unchanged": ids2["node_id"] == ids["node_id"] and ids2["tokens_sha256"] == ids["tokens_sha256"] and bool(ids["node_id"])}
        record("F33", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
               + f" emptied={emptied} moved={moved} line={rep_line.group(0)[:120] if rep_line else None} gate={g} t={time.time() - t0:.0f}s")

        # ---- F28: an owner's app in the cluster: no automatic repair; the owner approves the reset (§22)
        vm.mark("F28 owner app in the cluster: needs approval, then Reset k3s state")
        app = owner_app_present(vm)
        ids = fb.ident(vm)
        qd0, _, _ = quarantine_dirs(vm)
        marks = write_markers(vm)
        emptied = empty_and_cut(vm)
        al, g = boot_again(vm, "F28 boot after the corrupted k3s state, owner app present")
        time.sleep(90)
        notrep = re.search(r"ONEMIND-K3S-RECOVERY: NOT repaired[^\n]*", vm.since(0))
        qd1, _, action = quarantine_dirs(vm)
        still_bad, _ = empty_k3s_files(vm)
        status_action, csrf = rescue_status(vm, token)
        # ---- F28h: while it waits for the owner, k3s is held and the datastore is untouched for 60 s (§25)
        h1 = hold_state(vm)
        time.sleep(60)
        h2 = hold_state(vm)
        ch = {"k3s_not_running": h1["active"] not in ("active", "activating") and h2["active"] not in ("active", "activating"),
              "skipped_by_condition": h1["result"] == h2["result"] == "exec-condition",
              "no_restarts": h1["nrestarts"] == h2["nrestarts"] != "",
              "datastore_unchanged": h1["db"] == h2["db"] and h1["db"][0] not in ("", "absent"),
              "says_held": notrep is not None and "k3s is held" in notrep.group(0)}
        record("F28h", all(ch.values()), " ".join(f"{k}={v}" for k, v in ch.items()) + f" before={h1} after={h2}")
        no_token = rescue_post(vm, token, csrf, with_token=False)
        no_csrf = rescue_post(vm, token, "")
        _, _, action_after_refused = quarantine_dirs(vm)
        approved = rescue_post(vm, token, csrf)
        healthy, last = k3s_healthy(vm)
        if not healthy:
            diagnose(vm, f"k3s not healthy after the approved reset: {last}")
        bad, checked = empty_k3s_files(vm)
        marks2 = read_markers(vm)
        qd2, qe2, action2 = quarantine_dirs(vm)
        _, out = vm.run("echo GWKUBE=$([ -s /data/onemind/gateway/kubeconfig ] && echo yes || echo no)")
        gwkube = "GWKUBE=yes" in out
        ids2 = fb.ident(vm)
        tok_200 = bool(token) and owner_ok(vm, token)
        hz = fb.http_code(vm, f"{fb.GW}/healthz", timeout=600)
        c = {"app_present": app, "emptied_enough": emptied >= 8, "not_repaired_line": notrep is not None,
             "needs_approval_record": action == "needs-approval" and action_after_refused == "needs-approval",
             "nothing_moved": qd1 == qd0 and len(still_bad) >= 8, "status_json_says_so": status_action == "needs-approval",
             "no_token_401": no_token == "401", "no_csrf_403": no_csrf == "403", "approved_200": approved == "200",
             "k3s_healthy": healthy, "none_empty": not bad and checked >= 8, "record_reset": action2 == "reset",
             "damaged_files_kept": qd2 == qd0 + 1 and qe2 >= 1,
             "markers_kept": all(len(v) == 64 for v in marks.values()) and marks == marks2,
             "token_200": tok_200, "healthz_200": hz == "200", "gateway_kubeconfig": gwkube,
             "ids_unchanged": ids2 == ids and bool(ids["node_id"])}
        record("F28", all(c.values()), " ".join(f"{k}={v}" for k, v in c.items())
               + f" notrepaired={notrep.group(0)[:100] if notrep else None} gate={g} t={time.time() - t0:.0f}s")

        # ---- F39: a damaged image store after a power cut is repaired (§36, #1649), last so F26-F28 are unchanged
        f38(vm, token)
        rc = 0
    except (TimeoutError, RuntimeError) as e:
        record("HARNESS", False, f"aborted: {e}")
    return finish(vm, logf, t0, env, a, rc)


def finish(vm, logf, t0, env, a, rc):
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
        json.dump({"env": env, "minutes": round(total, 1), "criteria": "test/qemu/CRITERIA-FIRSTBOOT.md sections 21, 22, 25, 30 and 36",
                   "results": RESULTS}, open(a.results, "w"), indent=2)
    shutil.rmtree(os.path.join(a.work, "seed"), ignore_errors=True)
    return 0 if RESULTS and all(r["verdict"] == "PASS" for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
