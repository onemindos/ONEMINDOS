#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# End-to-end test of deploy/install.sh on two "stock Debian 13 machines": privileged containers with
# systemd as PID 1 (Dockerfile.debian13). Ported from PR #27 and adapted to main (systemd gateway,
# offline bundle, agent token, node-check). Every OneMind part is the real one, built by
# deploy/bundle.sh from this checkout; the machines get only the bundle, never the checkout.
#
#   1. deploy/bundle.sh for the Docker host's architecture (or E2E_BUNDLE=DIR to reuse one)
#   2. hub: BUNDLE/src/deploy/install.sh --role hub --with-agent-token (k3s, NATS, onemindd, gateway)
#   3. owner and agent tokens printed once; no raw token anywhere on the hub's disk
#   4. hub again: exit 0, tokens kept, no new token printed (idempotent)
#   5. node: --join with a one-time code from `onemind fabric ticket`; the owner approves on the hub
#   6. 2 k3s nodes Ready; 2 onemindd heartbeats on NATS; the gateway lists 2 online machines
#   7. node-check.sh passes on the hub and on the node
#   8. verify.sh on the hub (owner + agent token files, audit file, kubernetes executor); then the
#      owner installs the app (E2E_APP, default ntfy) through an approved action and k3s runs it
#   9. --dry-run on the installed hub changes no file; --uninstall --purge on the node removes it all
#  OS. the on-box scan of an image older than 7 days (CRITERIA-ONBOX-SCAN.md, OS1-OS7): before the owner's
#      install, the hub's copy of the app's scan record is aged to 8 days and the gateway gets a ClamAV mirror,
#      so the install must resolve, copy and scan the image on the box, with freshclam filling the real
#      signature folder from the mirror. The mirror serves main/daily/bytecode.cvd obtained ONCE per run
#      (E2E_CLAMAV_CACHE when it holds them, else the ClamAV CDN), each verified with sigtool (the ClamAV
#      signing key) before use; freshclam on the box checks that key again on every file.
#
#   deploy/verify/tests/e2e-systemd/run.sh            # KEEP=1 leaves the containers running
#   E2E_APP=uptime-kuma E2E_BUNDLE=out/onemind-bundle-arm64 deploy/verify/tests/e2e-systemd/run.sh
#
# Needs Docker that can run privileged containers (Linux, Docker Desktop, a Lima VM), python3, ~4 GB RAM.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../../.." && pwd)
PFX=onemind-e2e
NET=$PFX-net HUB=$PFX-hub NODE=$PFX-node CVDM=$PFX-cvd-mirror
APP=${E2E_APP:-ntfy}
WORK=$(mktemp -d "${TMPDIR:-/tmp}/onemind-e2e.XXXXXX")
RESULTS="" FAILED=0

case "$(docker info --format '{{.Architecture}}')" in
  aarch64|arm64) ARCH=arm64 ;;
  x86_64|amd64) ARCH=amd64 ;;
  *) echo "unsupported Docker architecture" >&2; exit 2 ;;
esac

# shellcheck disable=SC2317,SC2329  # invoked via trap (SC2317 in shellcheck <0.10, SC2329 after)
cleanup() {
  if [ "${KEEP:-0}" != 1 ]; then
    docker rm -f "$HUB" "$NODE" "$CVDM" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
  fi
  rm -rf "$WORK"
}
trap cleanup EXIT

res() { # PASS|FAIL name
  RESULTS="$RESULTS$1  $2
"
  [ "$1" = PASS ] || FAILED=1
  printf '%s  %s\n' "$1" "$2"
}
check() { # check NAME CMD...: PASS when CMD exits 0
  local name=$1; shift
  if "$@"; then res PASS "$name"; else res FAIL "$name"; fi
}
on() { local m=$1; shift; docker exec "$m" "$@"; }

if [ -n "${E2E_BUNDLE:-}" ]; then
  BUNDLE=$(cd "$E2E_BUNDLE" && pwd)
  echo "== using the bundle $BUNDLE"
else
  echo "== deploy/bundle.sh --arch $ARCH (onemindd, gateway runtime, dashboard, k3s + airgap images, NATS)"
  BUNDLE=$WORK/bundle
  "$REPO/deploy/bundle.sh" --arch "$ARCH" --go docker --out "$BUNDLE" > "$WORK/bundle.log" 2>&1 \
    || { tail -40 "$WORK/bundle.log"; exit 1; }
fi

echo "== ClamAV signatures for the on-box scan (OS1: once per run, each verified with the ClamAV signing key)"
# The same pinned image the box's scan Job runs (core/onemind_core/appstore/imagescan.py CLAMAV_IMAGE).
CLAMAV_IMAGE=$(sed -n 's/^CLAMAV_IMAGE = "\(.*\)"$/\1/p' "$REPO/core/onemind_core/appstore/imagescan.py")
CVD=${E2E_CLAMAV_CACHE:-$WORK/clamav}
mkdir -p "$CVD"
cvd_verify() { # every file has sigtool's "Verification OK" (the ClamAV signing key) in the scanner's image
  local db
  for db in main daily bytecode; do
    [ -s "$CVD/$db.cvd" ] || return 1
    docker run --rm --network none -v "$CVD:/db:ro" --entrypoint sigtool "$CLAMAV_IMAGE" --info "/db/$db.cvd" \
      > "$WORK/sigtool-$db.txt" 2>&1 && grep -q '^Verification OK' "$WORK/sigtool-$db.txt" || return 1
  done
}
if ! cvd_verify; then
  rm -f "$CVD"/*.cvd "$CVD"/*.cld "$CVD/freshclam.dat"
  for try in 1 2 3; do
    docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$CVD:/db" --entrypoint sh "$CLAMAV_IMAGE" -c \
      'printf "DatabaseDirectory /db\nDatabaseMirror database.clamav.net\n" > /tmp/f.conf && freshclam --stdout --config-file=/tmp/f.conf' \
      > "$WORK/freshclam-warm.log" 2>&1 && cvd_verify && break
    tail -5 "$WORK/freshclam-warm.log"; [ "$try" = 3 ] || sleep $((try * 30))
  done
fi
if cvd_verify; then
  (cd "$CVD" && python3 -I -c 'import hashlib, sys
for f in sys.argv[1:]: print("%s  %s" % (hashlib.sha256(open(f, "rb").read()).hexdigest(), f))' main.cvd daily.cvd bytecode.cvd) > "$WORK/cvd.sha256"
  res PASS "OS1 main/daily/bytecode.cvd verified with the ClamAV signing key ($(sed -n 's/^Version: */daily /p' "$WORK/sigtool-daily.txt"))"
else
  res FAIL "OS1 main/daily/bytecode.cvd verified with the ClamAV signing key"; tail -20 "$WORK/freshclam-warm.log" 2>/dev/null || true
fi

echo "== the Debian 13 machine image"
docker build -q -t onemind/e2e-debian13:test -f "$HERE/Dockerfile.debian13" "$HERE" >/dev/null
docker rm -f "$HUB" "$NODE" >/dev/null 2>&1 || true
docker network rm "$NET" >/dev/null 2>&1 || true
docker network create "$NET" >/dev/null
docker rm -f "$CVDM" >/dev/null 2>&1 || true
# The mirror: a read-only folder of the three verified files over plain HTTP, the way a LAN mirror serves them.
docker run -d --name "$CVDM" --network "$NET" --read-only --user "$(id -u):$(id -g)" -v "$CVD:/srv:ro" \
  --entrypoint python3 onemind/e2e-debian13:test -u -m http.server 8080 --bind 0.0.0.0 --directory /srv >/dev/null
CVDM_IP=$(docker inspect -f "{{(index .NetworkSettings.Networks \"$NET\").IPAddress}}" "$CVDM")

boot() { # boot NAME: start the machine and copy the bundle (and nothing else) onto it
  # Each machine gets its own machine-id, so hub and node get different node ids (a VM cloned from
  # a snapshot keeps its twin's id: deploy/README.md). /lib/modules: k3s loads br_netfilter & co.
  python3 -I -c 'import uuid; print(uuid.uuid4().hex)' > "$WORK/$1.machine-id"
  docker run -d --name "$1" --hostname "$1" --network "$NET" --privileged --cgroupns=private \
    -v "$WORK/$1.machine-id:/etc/machine-id:ro" -v /lib/modules:/lib/modules:ro \
    --tmpfs /run --tmpfs /run/lock onemind/e2e-debian13:test >/dev/null
  on "$1" mkdir -p /root/bundle
  COPYFILE_DISABLE=1 tar -C "$BUNDLE" -cf - . | docker exec -i "$1" tar -C /root/bundle -xf -
  local st=""
  for _ in $(seq 1 60); do
    st=$(on "$1" systemctl is-system-running 2>/dev/null || true)
    case "$st" in running|degraded) return 0 ;; esac
    sleep 1
  done
  echo "systemd did not come up in $1 ($st)" >&2
  return 1
}
INSTALL=/root/bundle/src/deploy/install.sh
VERIFY_DIR=/root/bundle/src/deploy/verify

echo "== hub"
boot "$HUB"
if on "$HUB" "$INSTALL" --role hub --with-agent-token > "$WORK/hub.log" 2>&1; then res PASS "hub install from the bundle exits 0"
else
  res FAIL "hub install from the bundle exits 0"; tail -40 "$WORK/hub.log"
  # What the failing units said (the install only prints which one did not start).
  for u in onemind-headscale tailscaled onemind-nats k3s; do
    echo "--- journalctl -u $u"; on "$HUB" journalctl -u "$u" --no-pager -n 25 2>&1 || true
  done
fi
check "banner: unsupported developer install, no OS rollback" grep -q 'unsupported developer install, no OS rollback' "$WORK/hub.log"
check "bundle checked against SHA256SUMS, k3s images from the bundle" \
  sh -c "grep -q 'bundle: ok' '$WORK/hub.log' && grep -q 'from the bundle: k3s-airgap-images' '$WORK/hub.log'"
OWNER=$(sed -n '/^OWNER TOKEN/{n;n;p;}' "$WORK/hub.log" | tr -d ' ')
AGENT=$(sed -n '/^AGENT TOKEN/{n;n;p;}' "$WORK/hub.log" | tr -d ' ')
if printf '%s' "$OWNER" | grep -Eqx '[0-9a-f]{64}' && printf '%s' "$AGENT" | grep -Eqx '[0-9a-f]{64}'; then
  res PASS "owner and agent tokens printed once"
else
  res FAIL "owner and agent tokens printed once"
fi
# Only hashes may be on disk. k3s's own data (images, etcd) is left out of the search.
check "no raw API token on the hub's disk (only sha256 in tokens.yaml)" \
  sh -c "! docker exec $HUB grep -rlsF -e '$OWNER' -e '$AGENT' /etc /opt /root /tmp /var --exclude-dir=rancher --exclude-dir=containerd --exclude-dir=kubelet"
on "$HUB" sh -c "umask 077; printf '%s' '$OWNER' > /root/owner.token; printf '%s' '$AGENT' > /root/agent.token"

echo "== hub again (idempotency)"
if on "$HUB" "$INSTALL" --role hub --with-agent-token > "$WORK/hub2.log" 2>&1; then res PASS "second hub install exits 0"
else res FAIL "second hub install exits 0"; tail -30 "$WORK/hub2.log"; fi
check "second run keeps both tokens and prints none" \
  sh -c "grep -q 'owner token kept' '$WORK/hub2.log' && grep -q 'agent principal exists, kept' '$WORK/hub2.log' && ! grep -q 'TOKEN (shown once' '$WORK/hub2.log'"

echo "== node (owner-approved join over the mesh)"
boot "$NODE"
# The hub mints a one-time join code; the node installer shows a match code and waits; the owner
# approves on the hub (the same flow test/net/two_vm.py checks on real VMs).
TICKET=$(on "$HUB" sh -c "ONEMIND_TOKEN=\$(cat /root/owner.token) onemind fabric ticket --json")
PAYLOAD=$(printf '%s' "$TICKET" | python3 -I -c 'import json,sys; t=sys.stdin.read(); print(json.loads(t[t.index("{"):])["qr_payload"])')
HUB_IP=$(docker inspect -f "{{(index .NetworkSettings.Networks \"$NET\").IPAddress}}" "$HUB")
docker exec -d "$NODE" sh -c "$INSTALL --role node --join '$PAYLOAD' --hub-addr $HUB_IP > /tmp/node-install.log 2>&1; echo exit=\$? >> /tmp/node-install.log"
APPROVED=0
for _ in $(seq 1 120); do
  if on "$NODE" grep -q 'Waiting for the owner' /tmp/node-install.log 2>/dev/null; then
    ACTION=$(on "$HUB" python3 -I -c '
import json, urllib.request
tok = open("/root/owner.token").read().strip()
rq = urllib.request.Request("http://127.0.0.1:8080/v1/fabric", headers={"Authorization": "Bearer " + tok})
j = json.load(urllib.request.urlopen(rq, timeout=10))
print((j.get("joining") or [{}])[0].get("action_id", ""))' 2>/dev/null || true)
    if [ -n "$ACTION" ]; then
      on "$HUB" sh -c "ONEMIND_TOKEN=\$(cat /root/owner.token) onemind fabric approve $ACTION" >/dev/null 2>&1 && APPROVED=1
      break
    fi
  fi
  sleep 3
done
NODE_EXIT=""
for _ in $(seq 1 300); do
  NODE_EXIT=$(on "$NODE" sed -n 's/^exit=//p' /tmp/node-install.log 2>/dev/null || true)
  [ -n "$NODE_EXIT" ] && break
  sleep 3
done
if [ "$APPROVED" = 1 ] && [ "$NODE_EXIT" = 0 ]; then res PASS "node install from the bundle (join code, owner approval) exits 0"
else res FAIL "node install from the bundle (join code, owner approval) exits 0 (approved=$APPROVED exit=$NODE_EXIT)"; on "$NODE" tail -40 /tmp/node-install.log || true; fi

echo "== checks"
READY=0
for _ in $(seq 1 60); do
  READY=$(on "$HUB" k3s kubectl get nodes --no-headers 2>/dev/null | awk '$2 == "Ready"' | wc -l | tr -d ' ')
  [ "$READY" -ge 2 ] && break
  sleep 3
done
check "2 k3s nodes Ready (got $READY)" [ "$READY" -ge 2 ]
check "2 onemindd heartbeats on the hub's NATS" \
  on "$HUB" /opt/onemind/venv/bin/python -I "$VERIFY_DIR/natscheck.py" watch --env-file /etc/onemind/onemindd.env --count 2 --timeout 40
ONLINE=0
for _ in $(seq 1 15); do
  ONLINE=$(on "$HUB" python3 -I -c '
import json, urllib.request
tok = open("/root/owner.token").read().strip()
rq = urllib.request.Request("http://127.0.0.1:8080/v1/nodes", headers={"Authorization": "Bearer " + tok})
print(sum(1 for n in json.load(urllib.request.urlopen(rq, timeout=10)) if n.get("status") == "online"))' 2>/dev/null || echo 0)
  [ "$ONLINE" -ge 2 ] && break
  sleep 2
done
check "the gateway lists 2 online machines (got $ONLINE)" [ "$ONLINE" -ge 2 ]
if on "$HUB" "$VERIFY_DIR/node-check.sh" > "$WORK/nc-hub.log" 2>&1; then res PASS "node-check.sh on the hub"
else res FAIL "node-check.sh on the hub"; cat "$WORK/nc-hub.log"; fi
check "node signs NKey challenges with system Python, without a gateway venv" \
  on "$NODE" sh -c 'test ! -x /opt/onemind/venv/bin/python && python3 -I -c "from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey"'
if on "$NODE" "$VERIFY_DIR/node-check.sh" > "$WORK/nc-node.log" 2>&1; then res PASS "node-check.sh on the node"
else res FAIL "node-check.sh on the node"; cat "$WORK/nc-node.log"; fi
check "node-check authenticates with the installed credentials" \
  grep -Eq "^PASS .*NATS answers with this machine's credentials" "$WORK/nc-node.log"
check "node-check sees its own heartbeat" grep -Eq '^PASS .*own heartbeat on ' "$WORK/nc-node.log"

if on "$HUB" "$VERIFY_DIR/verify.sh" http://127.0.0.1:8080 --token-file /root/owner.token \
     --agent-token-file /root/agent.token --audit-file /var/lib/onemind/audit.jsonl --app "$APP" \
     > "$WORK/verify.log" 2>&1; then
  res PASS "verify.sh on the hub ($(grep '^Summary' "$WORK/verify.log"))"
else
  res FAIL "verify.sh on the hub"; grep -E '^(FAIL|Summary)' "$WORK/verify.log" || tail -20 "$WORK/verify.log"
fi
echo "== on-box scan of an image older than 7 days (CRITERIA-ONBOX-SCAN.md)"
# OS2: the hub's copy of the record (never the repository's) is aged to 8 days, every other field kept, and the
# gateway reads its signatures from the run's mirror. The install below must then scan on the box.
on "$HUB" python3 -I -c '
import datetime, json, sys
p = "/opt/onemind/apps/%s/scan.json" % sys.argv[1]
j = json.load(open(p))
j["scanned_at"] = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
json.dump(j, open(p, "w"), indent=2)' "$APP"
# Section 3: the step starts from nothing. verify.sh installed the app above and may already have scanned it on the
# box, so with the gateway stopped: its rows for the app's digests go, and so does the signature folder.
on "$HUB" systemctl stop onemind-gateway
# As the gateway's own user, so a journal or WAL file sqlite makes stays the gateway's.
on "$HUB" runuser -u onemind -- python3 -I -c '
import pathlib, re, sqlite3, sys
text = "".join(p.read_text() for p in pathlib.Path("/opt/onemind/apps/%s/manifests" % sys.argv[1]).rglob("*.yaml"))
pins = sorted({r.rsplit("@", 1)[1] for r in re.findall(r"[\w./:-]+@sha256:[0-9a-f]{64}", text)})
db = sqlite3.connect("/var/lib/onemind/onemind.db")
try:
    n = db.execute("delete from appstore_image_scans where digest in (%s)" % ",".join("?" * len(pins)), pins).rowcount
except sqlite3.OperationalError:
    n = 0  # no table yet: nothing was ever scanned on this box
db.commit()
print("%d pinned image(s); %d earlier box scan row(s) removed" % (len(pins), n))' "$APP"
# The scan volume is a k3s local-path volume: a folder on whichever machine (hub or node) its first scan pod ran on.
# scanvol prints "<machine> <folder>" from the PersistentVolume, or nothing before the first scan made it.
scanvol() {
  # shellcheck disable=SC2016  # expanded by the hub's shell
  on "$HUB" sh -c 'pv=$(k3s kubectl -n onemind-scan get pvc trivy-cache -o "jsonpath={.spec.volumeName}" 2>/dev/null) && [ -n "$pv" ] &&
    k3s kubectl get pv "$pv" -o "jsonpath={.spec.nodeAffinity.required.nodeSelectorTerms[0].matchExpressions[0].values[0]} {.spec.hostPath.path}{.spec.local.path}"' 2>/dev/null || true
}
read -r VOL_ON VOL_DIR <<EOF_VOL || true
$(scanvol)
EOF_VOL
if [ -n "${VOL_ON:-}" ] && [ -n "${VOL_DIR:-}" ]; then
  echo "scan volume from verify.sh: $VOL_ON:$VOL_DIR (its clamav folder is removed)"
  on "$VOL_ON" rm -rf "$VOL_DIR/clamav"
fi
on "$HUB" sh -c "sed -i '/^ONEMIND_APPSTORE_CLAMAV_MIRROR=/d' /etc/onemind/gateway.env && echo 'ONEMIND_APPSTORE_CLAMAV_MIRROR=http://$CVDM_IP:8080' >> /etc/onemind/gateway.env && systemctl start onemind-gateway"
OS_T0=$(on "$HUB" date -u +%Y-%m-%dT%H:%M:%SZ)
HEALTHY=0
for _ in $(seq 1 60); do
  on "$HUB" python3 -I -c 'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8080/healthz", timeout=5)' >/dev/null 2>&1 && { HEALTHY=1; break; }
  sleep 2
done
check "OS2 the hub's $APP record is a pass older than 7 days and the gateway is back with the mirror" \
  sh -c "[ $HEALTHY = 1 ] && docker exec $HUB python3 -I -c '
import datetime, json, sys
j = json.load(open(\"/opt/onemind/apps/%s/scan.json\" % sys.argv[1]))
age = datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(j[\"scanned_at\"].replace(\"Z\", \"+00:00\"))
sys.exit(0 if j[\"result\"] == \"pass\" and age > datetime.timedelta(days=7) else 1)' $APP"

# verify.sh removes its app at the end (its --keep clashes with the agent MCP check), so install it
# once more the way the owner does: request app.install, approve it, then wait for k3s.
# The plan an approval names includes the placement, which follows live node state; if that moved between the request
# and the approval the gateway answers 409 plan_changed (G-03: the owner must approve what will run). Do what the owner
# does then: file the request again and approve the new plan, at most 3 times. Any other refusal fails at once, and
# every refusal's body is printed so a failure says why (e2e-systemd on #1692 failed twice with a bare 409).
check "owner requests and approves app.install of $APP -> succeeded" on "$HUB" python3 -I -c '
import datetime, json, sys, urllib.error, urllib.request, uuid
app, tok = sys.argv[1], open("/root/owner.token").read().strip()
def call(path, body=None):
    rq = urllib.request.Request("http://127.0.0.1:8080" + path, method="POST", data=json.dumps(body or {}).encode(),
                                headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    try:
        return 200, json.load(urllib.request.urlopen(rq, timeout=1500))  # the on-box scan runs inside the request
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        print("%s %s -> HTTP %s: %s" % ("POST", path, e.code, text[:600]), file=sys.stderr)
        try:
            return e.code, json.loads(text)
        except ValueError:
            return e.code, {"raw": text}
for attempt in range(1, 4):
    exp = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    code, a = call("/v1/actions", {"type": "app.install", "params": {"app_id": app}, "idempotency_key": "e2e-" + uuid.uuid4().hex, "expires_at": exp})
    if code != 200:
        sys.exit("the request was refused (HTTP %s): %s" % (code, json.dumps(a)[:300]))
    # An approval names the plan the owner read (G-03): send the fingerprint the action carries.
    plan = a.get("plan_sha256")
    if not plan:
        sys.exit("the action carries no plan_sha256: " + json.dumps(a)[:300])
    code, r = call("/v1/actions/%s/approve" % a["id"], {"plan_sha256": plan})
    if code == 200:
        sys.exit(0 if r.get("state") == "succeeded" else "approved but state=%s: %s" % (r.get("state"), json.dumps(r)[:300]))
    blob = json.dumps(r)
    if code == 409 and "plan_changed" in blob and attempt < 3:
        print("attempt %d: plan_changed between request and approval; filing again" % attempt, file=sys.stderr)
        continue
    sys.exit("approval refused (HTTP %s) on attempt %d: %s" % (code, attempt, blob[:300]))' "$APP"
# Nothing unscanned runs (§10.3): every approved install of $APP must rest on scan evidence the hub recorded. Print it, so
# a quick approval can be told apart from a skipped scan (2026-12-13: ntfy's shipped scan.json expired and two hosted runs
# approved it in about a second; the on-box scan had run minutes earlier, when verify.sh filed its own request).
# Evidence is one of: an on-box scan that passed (app.scanned), the shipped release scan of a preloaded app
# (app.scan.release or app.scan_date_accepted), or the app's own scan.json at most 7 days old at the approval.
check "every approval of $APP rests on a scan (on-box, release, or scan.json < 7 days)" on "$HUB" python3 -I -c '
import datetime, glob, json, sys
app = sys.argv[1]
ts = lambda s: datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
week = datetime.timedelta(days=7)
rows = []
for path in sorted(glob.glob("/var/lib/onemind/audit*.jsonl")):
    with open(path, encoding="utf-8") as fh:
        rows += [json.loads(line) for line in fh if line.strip()]
rows.sort(key=lambda r: r.get("seq", 0))
evidence, approvals = [], []
for r in rows:
    d, ev = r.get("data") or {}, r.get("event")
    if ev in ("app.scanned", "app.scan.unavailable", "app.scan.release", "app.scan_date_accepted") and d.get("app_id") == app:
        print("audit %s %s %s" % (r["ts"], ev, json.dumps(d, sort_keys=True)[:300]))
        if ev != "app.scan.unavailable" and (ev != "app.scanned" or d.get("result") == "pass"):
            evidence.append(ts(r["ts"]))
    elif ev == "action.approved" and d.get("type") in ("app.install", "app.update") and (d.get("params") or {}).get("app_id") == app:
        print("audit %s %s %s" % (r["ts"], ev, r.get("action_id")))
        approvals.append(ts(r["ts"]))
shipped = None
for path in glob.glob("/opt/onemind/**/apps/%s/scan.json" % app, recursive=True) + glob.glob("/var/lib/onemind/**/apps/%s/scan.json" % app, recursive=True):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    print("scan.json %s scanned_at=%s result=%s" % (path, doc.get("scanned_at"), doc.get("result")))
    if doc.get("result") == "pass" and doc.get("scanned_at"):
        shipped = max(shipped or ts(doc["scanned_at"]), ts(doc["scanned_at"]))
if not approvals:
    sys.exit("no action.approved for %s in the audit log" % app)
bare = [a for a in approvals if not any(e <= a and a - e <= week for e in evidence)
        and not (shipped is not None and shipped <= a and a - shipped <= week)]
sys.exit("approved with no scan evidence at %s" % ", ".join(a.isoformat() for a in bare) if bare else 0)' "$APP"
check "$APP becomes Available in k3s" \
  on "$HUB" k3s kubectl -n "app-$APP" wait --for=condition=Available "deploy/$APP" --timeout=300s
check "OS3 the hub's audit log has app.scanned for $APP with result pass after OS2" on "$HUB" python3 -I -c '
import json, sys
app, t0 = sys.argv[1], sys.argv[2]
hits = [r for r in map(json.loads, open("/var/lib/onemind/audit.jsonl")) if r.get("event") == "app.scanned"
        and (r.get("data") or {}).get("app_id") == app and (r.get("data") or {}).get("result") == "pass"
        and str(r.get("ts", "")) >= t0]
sys.exit(0 if hits else "no app.scanned pass line for %s since %s" % (app, t0))' "$APP" "$OS_T0"
read -r VOL_ON VOL_DIR <<EOF_VOL || true
$(scanvol)
EOF_VOL
echo "scan volume: ${VOL_ON:-?}:${VOL_DIR:-?}"
if [ -n "${VOL_ON:-}" ] && [ -n "${VOL_DIR:-}" ]; then
  # shellcheck disable=SC2016  # $1 is the folder, expanded by the machine's shell
  on "$VOL_ON" sh -c 'cd "$1/clamav" && sha256sum main.cvd daily.cvd bytecode.cvd && ls -l' sh "$VOL_DIR" > "$WORK/cvd.box" 2>&1 || true
else
  echo "no PersistentVolume for onemind-scan/trivy-cache" > "$WORK/cvd.box"
fi
check "OS4 freshclam filled the scan volume's clamav folder with exactly the verified files" \
  sh -c "[ -s '$WORK/cvd.sha256' ] && grep -F -f '$WORK/cvd.sha256' '$WORK/cvd.box' | wc -l | grep -qx 3 && grep -q ' freshclam.dat\$' '$WORK/cvd.box'"
docker logs "$CVDM" > "$WORK/mirror.log" 2>&1 || true
check "OS5 the mirror answered 200 to GET /main.cvd, /daily.cvd and /bytecode.cvd" \
  sh -c "for f in main daily bytecode; do grep -q \"\\\"GET /\$f.cvd HTTP/1.1\\\" 200\" '$WORK/mirror.log' || exit 1; done"
check "OS6 a stored pass for every image $APP pins, with ClamAV signatures loaded and 0 infected" on "$HUB" runuser -u onemind -- python3 -I -c '
import datetime, json, pathlib, re, sqlite3, sys
app, t0 = sys.argv[1], datetime.datetime.fromisoformat(sys.argv[2].replace("Z", "+00:00"))
text = "".join(p.read_text() for p in pathlib.Path("/opt/onemind/apps/%s/manifests" % app).rglob("*.yaml"))
pins = {r.rsplit("@", 1)[1] for r in re.findall(r"[\w./:-]+@sha256:[0-9a-f]{64}", text)}
db = sqlite3.connect("/var/lib/onemind/onemind.db")
rows = {d: (res, json.loads(e), at) for d, res, e, at in db.execute("select digest, result, entry, scanned_at from appstore_image_scans")}
bad = []
for d in sorted(pins):
    res, e, at = rows.get(d, (None, {}, "1970-01-01T00:00:00+00:00"))
    at = datetime.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    at = at if at.tzinfo else at.replace(tzinfo=datetime.timezone.utc)
    sig = str((e.get("clamav") or {}).get("signatures") or "")
    m = re.fullmatch(r"clamav-\S+-(\d+)", sig)
    if res != "pass" or at < t0 or not m or int(m.group(1)) == 0 or (e.get("clamav") or {}).get("infected") != 0:
        bad.append("%s: %s %s %s" % (d[:19], res, at.isoformat(), sig or "no signatures"))
sys.exit(0 if pins and not bad else "pins=%d %s" % (len(pins), "; ".join(bad)[:400]))' "$APP" "$OS_T0"
if [ "$FAILED" != 0 ]; then
  echo "--- on-box scan: gateway journal (scan lines), the scan volume, the mirror log"
  on "$HUB" journalctl -u onemind-gateway --no-pager -o cat 2>/dev/null | grep -iE 'scan|clam|fresh' | tail -30 || true
  tail -12 "$WORK/cvd.box" 2>/dev/null || true
  tail -12 "$WORK/mirror.log" 2>/dev/null || true
fi

echo "== dry run and uninstall"
# The hub itself rewrites one checked file on its own: onemind-gateway-token.timer renews
# /etc/onemind/gateway.kubeconfig (a new 24-hour token) once 1-6 minutes after boot, then every 6 hours.
# Every other OneMind service runs with ProtectSystem=strict and cannot write these folders. Hold the
# timer (and wait out a renewal already running) while the dry run is measured, so a renewal that lands
# in that window is not blamed on --dry-run; then start the timer again.
HASHES='find /etc/onemind /etc/systemd/system /opt/onemind -type f -print0 | sort -z | xargs -0 sha256sum'
on "$HUB" sh -c 'systemctl stop onemind-gateway-token.timer; while systemctl -q is-active onemind-gateway-token.service; do sleep 1; done'
on "$HUB" sh -c "$HASHES" > "$WORK/dry.before"
check "--dry-run on the installed hub exits 0" sh -c "docker exec $HUB $INSTALL --role hub --dry-run > '$WORK/dry.log' 2>&1"
on "$HUB" sh -c "$HASHES" > "$WORK/dry.after"
on "$HUB" systemctl start onemind-gateway-token.timer
check "--dry-run changed no file" cmp -s "$WORK/dry.before" "$WORK/dry.after"
cmp -s "$WORK/dry.before" "$WORK/dry.after" || diff "$WORK/dry.before" "$WORK/dry.after" | sed 's/^/  dry-run changed: /'
check "node --uninstall --purge exits 0" sh -c "docker exec $NODE $INSTALL --uninstall --purge > '$WORK/uninstall.log' 2>&1"
check "nothing of OneMind or k3s left on the node" \
  on "$NODE" sh -c '! systemctl list-unit-files --no-legend "k3s*" "onemind*" | grep -q . && [ ! -e /usr/local/bin/k3s ] && [ ! -e /etc/onemind ] && [ ! -e /var/lib/onemind ]'

echo
echo "== summary"
printf '%s' "$RESULTS"
if [ "$FAILED" = 0 ]; then echo "E2E PASSED"; else echo "E2E FAILED (KEEP=1 keeps $HUB and $NODE for docker exec)"; fi
exit "$FAILED"
