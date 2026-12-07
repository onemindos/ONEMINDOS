#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Lab dev layer (docs/learning/lab-live-loop.md): run this checkout's gateway (core/) and node daemon / CLI (Go) on a
# LAB box in seconds, without building an image. Nothing here is ever installed on a box image.
#
#   scripts/lab-dev.sh status <host>                       what runs there now (read only)
#   scripts/lab-dev.sh sync   <host> [--core] [--go] [--dry-run] [--yes]
#                                                          no part named = both parts
#   scripts/lab-dev.sh undo   <host> [--dry-run] [--yes]   back to the image's own code
#
# HARD SAFETY. This script changes a box only when BOTH are true, and it never creates either one itself:
#   1. <host> is listed, exactly, in the allow-list file on THIS computer that the founder keeps:
#      ${ONEMIND_LAB_HOSTS_FILE:-${XDG_CONFIG_HOME:-$HOME/.config}/onemind/lab-hosts} (one host per line, # comments).
#      It must be a plain file owned by you and writable by nobody else.
#   2. The box carries the lab-ring marker, a plain root-owned file /data/onemind/lab-ring, made once by a person:
#      ssh <user>@<host> sudo install -o root -g root -m 0644 /dev/null /data/onemind/lab-ring
#      Every command that changes the box checks the marker again on the box itself before it writes.
# Without both it refuses before touching anything. `status` reads the box only.
#
# What `sync` changes (and `undo` or any reboot takes back):
#   gateway: core/onemind_core -> /data/onemind/dev/core (root-owned, read only to the gateway) and a drop-in
#            /run/systemd/system/onemind-gateway.service.d/90-onemind-lab-dev.conf setting PYTHONPATH to it. Same
#            unit, user, environment file, sandbox and AppArmor profile; only where Python finds onemind_core changes.
#   Go:      onemindd and onemind, cross-compiled for the box -> /data/onemind/dev/bin, and per unit in
#            ONEMIND_LAB_GO_UNITS (default onemindd) a drop-in bind-mounting that binary over /usr/bin/onemindd inside
#            that unit only (the ExecStart path, and so the AppArmor rules for it, stay the image's).
#            The CLI is run from /data/onemind/dev/bin/onemind; the image's /usr/bin/onemind is untouched.
#   Drop-ins live in /run, so a reboot always returns to the image's code; `undo` does it without a reboot.
#
# Settings (environment; nothing about a real box is kept in the repo):
#   ONEMIND_LAB_USER      SSH user (default admin; it needs sudo without a password)
#   ONEMIND_LAB_SSH_KEY   SSH private key file (default: your ssh config)
#   ONEMIND_LAB_HOSTS_FILE  the allow-list file (default above)
#   ONEMIND_LAB_GO_UNITS  units that run onemindd from the dev binary (default "onemindd")
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MARKER=/data/onemind/lab-ring
DEV=/data/onemind/dev
DROPIN=90-onemind-lab-dev.conf
RUNDIR=/run/systemd/system
GATEWAY=onemind-gateway
LAB_USER=${ONEMIND_LAB_USER:-admin}
HOSTS_FILE=${ONEMIND_LAB_HOSTS_FILE:-${XDG_CONFIG_HOME:-$HOME/.config}/onemind/lab-hosts}
GO_UNITS=${ONEMIND_LAB_GO_UNITS:-onemindd}

die() { echo "lab-dev: $*" >&2; exit 1; }
refuse() { echo "lab-dev: REFUSED: $*" >&2; exit 3; }
usage() { sed -n '6,9p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

# ---- arguments -------------------------------------------------------------------------------------------------
[ $# -ge 2 ] || usage
CMD=$1 HOST=$2
shift 2
DO_CORE=0 DO_GO=0 DRY=0 YES=0
for a in "$@"; do
  case "$a" in
    --core) DO_CORE=1 ;;
    --go) DO_GO=1 ;;
    --dry-run) DRY=1 ;;
    --yes) YES=1 ;;
    *) usage ;;
  esac
done
case "$CMD" in sync|status|undo) ;; *) usage ;; esac
[ "$CMD" = sync ] && [ $DO_CORE -eq 0 ] && [ $DO_GO -eq 0 ] && DO_CORE=1 DO_GO=1

# A host name or address only: no option, user, path or shell characters reach ssh.
[[ "$HOST" =~ ^[A-Za-z0-9][A-Za-z0-9.:-]*$ ]] || refuse "'$HOST' is not a plain host name or address"
for u in $GO_UNITS; do
  [[ "$u" =~ ^onemind[a-z0-9-]*$ ]] || refuse "ONEMIND_LAB_GO_UNITS: '$u' is not a OneMind unit name"
done

# ---- safety 1: the founder's allow-list on this computer ---------------------------------------------------------
[ -e "$HOSTS_FILE" ] || refuse "no allow-list at $HOSTS_FILE. This script never creates it; the founder adds lab hosts there by hand."
if [ ! -f "$HOSTS_FILE" ] || [ -L "$HOSTS_FILE" ]; then refuse "$HOSTS_FILE must be a plain file, not a link"; fi
[ -O "$HOSTS_FILE" ] || refuse "$HOSTS_FILE must be owned by you"
# shellcheck disable=SC2012 # one known file name; ls -ln is the portable way to read its mode (BSD and GNU stat differ)
mode=$(ls -ln "$HOSTS_FILE" | cut -c1-10)
case "$mode" in ?????w????|????????w?) refuse "$HOSTS_FILE is writable by others ($mode); chmod go-w it" ;; esac
listed=0
while IFS= read -r line || [ -n "$line" ]; do
  line=${line%%#*}
  line=$(printf '%s' "$line" | tr -d '[:space:]')
  [ "$line" = "$HOST" ] && listed=1
done < "$HOSTS_FILE"
[ $listed -eq 1 ] || refuse "$HOST is not in the allow-list $HOSTS_FILE (the founder adds lab hosts there; this script never does)"

# ---- talking to the box ------------------------------------------------------------------------------------------
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=10)
[ -n "${ONEMIND_LAB_SSH_KEY:-}" ] && SSH_OPTS+=(-i "$ONEMIND_LAB_SSH_KEY")

# The marker check every changing script starts with, on the box itself.
REMOTE_LIB="set -eu
lab_marker() { [ -f $MARKER ] && [ ! -L $MARKER ] && [ \"\$(stat -c %u $MARKER)\" = 0 ]; }
need_marker() { lab_marker || { echo 'REFUSED on the box: $MARKER is missing (not a lab box)'; exit 3; }; }
wait_healthz() {
  port=\$(sed -n 's/^ONEMIND_PORT=//p' /data/onemind/etc/gateway.env 2>/dev/null | tail -n 1 | tr -d '\"')
  port=\${port:-8080}
  i=0
  while [ \$i -lt 90 ]; do
    if curl -fsS -m 2 \"http://127.0.0.1:\$port/healthz\" >/dev/null 2>&1; then echo \"gateway /healthz ok after \${i}s\"; return 0; fi
    i=\$((i + 1)); sleep 1
  done
  echo 'gateway did not answer /healthz within 90 s; last log lines:'
  journalctl -u $GATEWAY.service -n 40 --no-pager || true
  return 4
}
"

# remote SCRIPT: run SCRIPT as root on the box (sudo -n: fail instead of asking for a password). The script travels
# base64-encoded inside the command, so this script's stdin stays free for a tarball.
remote() {
  local b64
  b64=$(printf '%s\n%s\n' "$REMOTE_LIB" "$1" | base64 | tr -d '\n')
  # shellcheck disable=SC2029 # on purpose: $b64 is expanded here, the $(...) around it on the box
  ssh "${SSH_OPTS[@]}" "$LAB_USER@$HOST" "sudo -n bash -c \"\$(printf %s $b64 | base64 -d)\" lab-dev"
}

# ---- safety 2: the lab-ring marker, read from the box -------------------------------------------------------------
preflight() {
  remote "# lab-dev:preflight
if lab_marker; then echo marker=yes; else echo marker=no; fi
echo arch=\$(uname -m)
echo image_version=\$(/usr/bin/onemindd -version 2>/dev/null | awk '{print \$2}')
if systemctl cat $GATEWAY.service >/dev/null 2>&1; then echo gateway_unit=yes; else echo gateway_unit=no; fi
if [ -f /data/onemind/gateway/tls/ca.crt ] && command -v openssl >/dev/null; then
  echo ca_sha256=\$(openssl x509 -in /data/onemind/gateway/tls/ca.crt -outform DER | sha256sum | cut -d' ' -f1)
fi
for u in $GATEWAY $GO_UNITS; do
  if [ -f $RUNDIR/\$u.service.d/$DROPIN ]; then d=dev; else d=image; fi
  echo \"unit=\$u active=\$(systemctl is-active \$u.service 2>/dev/null || true) code=\$d\"
done
if [ -d $DEV ]; then echo devdir=\$(du -sh $DEV | cut -f1); else echo devdir=none; fi" \
    </dev/null || die "could not run the check on $HOST over SSH as $LAB_USER (key, network, or sudo needs a password)"
}

PRE=$(preflight) || exit $?
field() { printf '%s\n' "$PRE" | sed -n "s/^$1=//p" | head -n 1; }
MARKED=$(field marker)

if [ "$CMD" = status ]; then
  echo "Box $HOST (allow-listed in $HOSTS_FILE)"
  if [ "$MARKED" = yes ]; then echo "  lab-ring marker: present ($MARKER)"; else echo "  lab-ring marker: MISSING: this script will not change this box"; fi
  echo "  arch: $(field arch)   image onemindd: $(field image_version)"
  echo "  box CA sha256: $(field ca_sha256)   (compare with npm run dev:hub-pin)"
  printf '%s\n' "$PRE" | sed -n 's/^unit=/  unit /p'
  echo "  dev files ($DEV): $(field devdir)"
  exit 0
fi

[ "$MARKED" = yes ] || refuse "$HOST has no lab-ring marker ($MARKER). Only a person marks a lab box: see docs/learning/lab-live-loop.md"

# ---- the plan, then consent -----------------------------------------------------------------------------------------
SHA=$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo unknown)
git -C "$ROOT" diff --quiet HEAD -- 2>/dev/null || SHA="$SHA-dirty"
GOARCH=""
if [ "$CMD" = sync ] && [ $DO_GO -eq 1 ]; then
  case "$(field arch)" in
    x86_64|amd64) GOARCH=amd64 ;;
    aarch64|arm64) GOARCH=arm64 ;;
    *) die "unknown box architecture '$(field arch)'" ;;
  esac
fi
[ "$CMD" = sync ] && [ $DO_CORE -eq 1 ] && [ "$(field gateway_unit)" != yes ] && die "$HOST has no $GATEWAY.service (not a hub?)"

echo "Lab box $HOST: allow-listed in $HOSTS_FILE, lab-ring marker present."
echo "This will change, as root on $HOST:"
if [ "$CMD" = sync ]; then
  if [ $DO_CORE -eq 1 ]; then
    echo "  - replace $DEV/core with core/onemind_core from this checkout ($SHA)"
    echo "  - write $RUNDIR/$GATEWAY.service.d/$DROPIN: Environment=PYTHONPATH=$DEV/core"
    echo "  - restart $GATEWAY.service and wait for /healthz"
  fi
  if [ $DO_GO -eq 1 ]; then
    echo "  - build onemindd and onemind for linux/$GOARCH ($SHA), replace $DEV/bin with them"
    for u in $GO_UNITS; do
      echo "  - write $RUNDIR/$u.service.d/$DROPIN: BindReadOnlyPaths=$DEV/bin/onemindd:/usr/bin/onemindd; restart $u.service"
    done
    echo "  - the dev CLI is $DEV/bin/onemind (the image's /usr/bin/onemind is untouched)"
  fi
else
  echo "  - remove every $RUNDIR/*.service.d/$DROPIN, restart those units on the image's own code"
  echo "  - remove $DEV"
fi
echo "Undo: scripts/lab-dev.sh undo $HOST (a reboot also drops the drop-ins: they live in /run)."
[ $DRY -eq 1 ] && { echo "Dry run: nothing changed."; exit 0; }
if [ $YES -eq 0 ]; then
  [ -t 0 ] || refuse "no terminal to confirm on; rerun with --yes after reading the plan above"
  printf 'Go ahead? [y/N] '
  read -r answer
  case "$answer" in y|Y|yes) ;; *) echo "Nothing changed."; exit 1 ;; esac
fi

# ---- undo ------------------------------------------------------------------------------------------------------------
if [ "$CMD" = undo ]; then
  remote "# lab-dev:undo
need_marker
units=''
for f in $RUNDIR/*.service.d/$DROPIN; do
  [ -e \"\$f\" ] || continue
  dir=\$(dirname \"\$f\")
  units=\"\$units \$(basename \"\$dir\" .d)\"
  rm -f \"\$f\"
  rmdir --ignore-fail-on-non-empty \"\$dir\"
done
systemctl daemon-reload
for u in \$units; do systemctl restart \"\$u\"; echo \"restarted \$u on the image's code\"; done
rm -rf $DEV
echo \"removed $DEV\"
case \" \$units \" in *' $GATEWAY.service '*) wait_healthz ;; esac
[ -n \"\$units\" ] || echo 'no dev drop-ins were active'" </dev/null || die "undo failed on $HOST (see above); a reboot also returns it to the image's code"
  exit 0
fi

# ---- sync: gateway ------------------------------------------------------------------------------------------------------
if [ $DO_CORE -eq 1 ]; then
  echo "== gateway: copying core/onemind_core"
  COPYFILE_DISABLE=1 tar -C "$ROOT/core" -czf - --exclude '__pycache__' --exclude '*.pyc' onemind_core | remote "# lab-dev:install-core
need_marker
new=$DEV/core.new
rm -rf \"\$new\"
install -d -m 0755 $DEV \"\$new\"
tar -xzf - -C \"\$new\" --no-same-owner --no-same-permissions --warning=no-unknown-keyword
[ -f \"\$new/onemind_core/__init__.py\" ] || { echo 'the copy has no onemind_core/__init__.py'; exit 5; }
find \"\$new\" -name '._*' -delete
chown -R root:root \"\$new\"
find \"\$new\" -type d -exec chmod 0755 {} +
find \"\$new\" -type f -exec chmod 0644 {} +
rm -rf $DEV/core.old
if [ -d $DEV/core ]; then mv $DEV/core $DEV/core.old; fi
mv \"\$new\" $DEV/core
rm -rf $DEV/core.old
install -d -m 0755 $RUNDIR/$GATEWAY.service.d
printf '%s\n' '# Written by scripts/lab-dev.sh sync (lab ring only). Removed by lab-dev.sh undo and by any reboot.' \\
  '[Service]' 'Environment=PYTHONPATH=$DEV/core' > $RUNDIR/$GATEWAY.service.d/$DROPIN.tmp
mv $RUNDIR/$GATEWAY.service.d/$DROPIN.tmp $RUNDIR/$GATEWAY.service.d/$DROPIN
systemctl daemon-reload
systemctl restart $GATEWAY.service
echo 'gateway restarted from $DEV/core ($SHA)'
wait_healthz" || die "gateway sync failed on $HOST (see above). Back to the image's code: scripts/lab-dev.sh undo $HOST --yes"
fi

# ---- sync: Go ----------------------------------------------------------------------------------------------------------
if [ $DO_GO -eq 1 ]; then
  echo "== Go: building onemindd and onemind for linux/$GOARCH"
  command -v go >/dev/null || die "go is not installed (brew install go)"
  out=$(mktemp -d)
  trap 'rm -rf "$out"' EXIT
  ver="$(field image_version)"
  ver="${ver:-0.0.0}+labdev.${SHA}"
  for b in onemindd onemind; do
    (cd "$ROOT" && CGO_ENABLED=0 GOOS=linux GOARCH="$GOARCH" go build -trimpath -buildvcs=false \
      -ldflags "-s -w -X github.com/onemindos/onemindos/internal/version.Version=$ver" -o "$out/$b" "./cmd/$b") \
      || die "go build ./cmd/$b failed (a fresh clone first needs: make -C sdk gen-code)"
  done
  COPYFILE_DISABLE=1 tar -C "$out" -czf - onemindd onemind | remote "# lab-dev:install-go
need_marker
new=$DEV/bin.new
rm -rf \"\$new\"
install -d -m 0755 $DEV \"\$new\"
tar -xzf - -C \"\$new\" --no-same-owner --warning=no-unknown-keyword
[ -f \"\$new/onemindd\" ] && [ -f \"\$new/onemind\" ] || { echo 'the copy is missing a binary'; exit 5; }
chown -R root:root \"\$new\"
chmod 0755 \"\$new\" \"\$new/onemindd\" \"\$new/onemind\"
rm -rf $DEV/bin.old
if [ -d $DEV/bin ]; then mv $DEV/bin $DEV/bin.old; fi
mv \"\$new\" $DEV/bin
rm -rf $DEV/bin.old
for u in $GO_UNITS; do
  install -d -m 0755 $RUNDIR/\$u.service.d
  printf '%s\n' '# Written by scripts/lab-dev.sh sync (lab ring only). Removed by lab-dev.sh undo and by any reboot.' \\
    '[Service]' 'BindReadOnlyPaths=$DEV/bin/onemindd:/usr/bin/onemindd' > $RUNDIR/\$u.service.d/$DROPIN.tmp
  mv $RUNDIR/\$u.service.d/$DROPIN.tmp $RUNDIR/\$u.service.d/$DROPIN
done
systemctl daemon-reload
rc=0
for u in $GO_UNITS; do
  systemctl restart \$u.service || rc=4
  sleep 3
  if systemctl is-active --quiet \$u.service; then echo \"\$u running $ver\"; else rc=4; journalctl -u \$u.service -n 30 --no-pager || true; fi
done
echo 'dev CLI: $DEV/bin/onemind'
exit \$rc" || die "Go sync failed on $HOST (see above). Back to the image's code: scripts/lab-dev.sh undo $HOST --yes"
fi
echo "Done. Status: scripts/lab-dev.sh status $HOST"
