#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Lab dev layer (docs/learning/lab-live-loop.md): run this checkout's gateway (core/), node daemon / CLI (Go) and
# dashboard on a LAB box in seconds, without building an image. Nothing here is ever installed on a box image.
#
#   scripts/lab-dev.sh status <host>                       what runs there now (read only)
#   scripts/lab-dev.sh sync   <host> [--core] [--go] [--dashboard] [--dry-run] [--yes]
#                                                          no part named = --core and --go
#   scripts/lab-dev.sh undo   <host> [--dry-run] [--yes]   back to the image's own code
#   scripts/lab-dev.sh unlock <host> [--dry-run] [--yes]   8 hours of pushes without the password (typed now, once)
#   scripts/lab-dev.sh lock   <host> [--yes]               end the unlock at once
#   scripts/lab-dev.sh app    <host> apps/<id> [--image FILE.tar]... [--dry-run] [--yes]
#                                                          run that app as a throwaway side copy (see below)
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
#   dashboard: a fresh `npm run build` of dashboard/ (or the dist folder in ONEMIND_LAB_DASHBOARD_DIST) ->
#            /data/onemind/dev/dashboard (root-owned, 0644 files, 0755 folders, no links), bind-mounted read-only over
#            /usr/lib/onemind/dashboard inside onemind-gateway only (same drop-in as the gateway part), so the gateway
#            serves it at the image's own path. The box screen shows it at its next page load.
#   Drop-ins live in /run, so a reboot always returns to the image's code; `undo` does it without a reboot.
#
# Settings (environment; nothing about a real box is kept in the repo):
#   ONEMIND_LAB_USER      SSH user (default admin; it needs sudo on the box)
#   ONEMIND_LAB_SSH_KEY   SSH private key file (default: your ssh config)
#   ONEMIND_LAB_HOSTS_FILE  the allow-list file (default above)
#   ONEMIND_LAB_GO_UNITS  units that run onemindd from the dev binary (default "onemindd")
#   ONEMIND_LAB_DASHBOARD_DIST  push this already built dashboard dist folder instead of building one
#
# sudo on the box: the image gives admin password sudo (os/rootfs/layers/onemind/etc/sudoers.d/admin). Run from a
# terminal, this script asks once for that password, with echo off, and keeps it only in this process's memory. It
# never stores, logs, echoes or puts it on a command line: it travels as the first line of the SSH session's stdin
# (encrypted by SSH) and the box hands it to `sudo -S` through a pipe from the shell's own printf. Press Enter
# without typing for a box whose admin has passwordless sudo. Without a terminal (an AI agent) nothing is asked and
# only passwordless sudo works, so an agent can never type the password for the person.
#
# Lab unlock (founder, 2026-12-12: so an AI can run this loop on a lab box). `unlock`, run by the person at a terminal
# who types the admin password, lets the box's admin account use sudo without a password for 8 hours, so later runs
# (for example by an agent, with no terminal) push without asking. Only on a box with the lab-ring marker. It is Debian's
# own sudo: the image includes /run/onemind-lab-unlock (etc/sudoers.d/zz-onemind-lab-unlock); `unlock` writes one rule
# there, NOTAFTER=<now + 8 h>, so sudo itself stops honouring it after 8 hours; /run is memory, so a reboot ends it;
# `lock` deletes it at once. The password is used once for that sudo call and never stored. Every change any run makes
# on the box is appended to $LOG there (time, account, how sudo was granted, what was pushed). The DEV banner on the
# box's screens shows "unlocked until" from /run/onemind/lab-unlock.json.
#
# App side copy (founder, 2026-12-12, option 1). `app` pushes one app folder from this checkout (and the images given
# with --image, from `docker save`) and runs it in a namespace of its own, labdev-<id>, with EMPTY data: never the
# app's real install (app-<id>) or its data. It skips the owner's approval and the image scan, and only for that copy.
# The install sandbox still applies: the box renders and checks it with the gateway's own rules (onemind_core/
# labdev_app.py, run as the gateway's user), so what a real install refuses, the copy refuses too; only digest pinning
# is relaxed, for images this push imported. Each push starts the copy fresh (its namespace and volumes deleted first).
# `undo` deletes the copies, their volumes and the images the pushes imported; so does every boot
# (onemind-labdev-clean.service), from the record in $APPS_RECORD. Reach the copy through SSH: the end of `app` says how.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MARKER=/data/onemind/lab-ring
DEV=/data/onemind/dev
DROPIN=90-onemind-lab-dev.conf
RUNDIR=/run/systemd/system
GATEWAY=onemind-gateway
UNLOCK_DIR=/run/onemind-lab-unlock
UNLOCK_RULE=$UNLOCK_DIR/lab-dev
UNLOCK_STATE=/run/onemind/lab-unlock.json
UNLOCK_SECONDS=28800   # 8 hours (founder, 2026-12-12)
LOG=/data/onemind/lab-dev.log
APPS_RECORD=/data/onemind/lab-dev-apps
K3S=/usr/local/bin/k3s
LAB_USER=${ONEMIND_LAB_USER:-admin}
HOSTS_FILE=${ONEMIND_LAB_HOSTS_FILE:-${XDG_CONFIG_HOME:-$HOME/.config}/onemind/lab-hosts}
GO_UNITS=${ONEMIND_LAB_GO_UNITS:-onemindd}

die() { echo "lab-dev: $*" >&2; exit 1; }
refuse() { echo "lab-dev: REFUSED: $*" >&2; exit 3; }
usage() { sed -n '6,13p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

# ---- arguments -------------------------------------------------------------------------------------------------
[ $# -ge 2 ] || usage
CMD=$1 HOST=$2
shift 2
DO_CORE=0 DO_GO=0 DO_DASH=0 DRY=0 YES=0
APP_DIR='' IMAGES=()
if [ "$CMD" = app ]; then
  [ $# -ge 1 ] || usage
  APP_DIR=$1
  shift
fi
while [ $# -gt 0 ]; do
  case "$1" in
    --core) DO_CORE=1 ;;
    --go) DO_GO=1 ;;
    --dashboard) DO_DASH=1 ;;
    --image) if [ "$CMD" != app ] || [ $# -lt 2 ]; then usage; fi; IMAGES+=("$2"); shift ;;
    --dry-run) DRY=1 ;;
    --yes) YES=1 ;;
    *) usage ;;
  esac
  shift
done
case "$CMD" in sync|status|undo|unlock|lock|app) ;; *) usage ;; esac
[ "$CMD" = sync ] && [ $DO_CORE -eq 0 ] && [ $DO_GO -eq 0 ] && [ $DO_DASH -eq 0 ] && DO_CORE=1 DO_GO=1

# A host name or address only: no option, user, path or shell characters reach ssh.
[[ "$HOST" =~ ^[A-Za-z0-9][A-Za-z0-9.:-]*$ ]] || refuse "'$HOST' is not a plain host name or address"
for u in $GO_UNITS; do
  [[ "$u" =~ ^onemind[a-z0-9-]*$ ]] || refuse "ONEMIND_LAB_GO_UNITS: '$u' is not a OneMind unit name"
done
APP_NAME=''
if [ "$CMD" = app ]; then
  if [ ! -d "$APP_DIR" ] || [ -L "$APP_DIR" ]; then die "$APP_DIR is not an app folder"; fi
  APP_DIR=$(cd "$APP_DIR" && pwd)
  APP_NAME=$(basename "$APP_DIR")
  [[ "$APP_NAME" =~ ^[a-z0-9]([a-z0-9-]{0,57}[a-z0-9])?$ ]] || die "$APP_NAME is not an app id (apps/<id>)"
  [ -f "$APP_DIR/onemind.app.yaml" ] || die "$APP_DIR has no onemind.app.yaml"
  [ -z "$(find "$APP_DIR" ! -type f ! -type d -print -quit)" ] || die "$APP_DIR holds a link or special file; push plain files only"
  for img in ${IMAGES[@]+"${IMAGES[@]}"}; do
    if [ ! -f "$img" ] || [ -L "$img" ]; then die "--image $img is not a plain file (make one with: docker save -o FILE.tar IMAGE)"; fi
  done
fi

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
# lab_log VIA WHAT: one line per change in $LOG (root only). VIA is how sudo was granted, as the box's login shell
# passed it (password: typed for this run; nopasswd: none needed, which during an unlock means the unlock).
lab_log() {
  via=\$1
  if [ \"\$via\" = nopasswd ] && [ -f $UNLOCK_RULE ]; then via=unlock; fi
  (umask 077; printf '%s user=%s via=%s %s\\n' \"\$(date -u +%Y-%m-%dT%H:%M:%SZ)\" \"\${SUDO_USER:-root}\" \"\$via\" \"\$2\" >> $LOG)
}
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

# The gateway's one drop-in, from what is in $DEV now: the gateway code (PYTHONPATH) and the dashboard (bind mount).
# Sent only with the scripts that change the box (never with the read-only preflight).
GATEWAY_DROPIN_FN="write_gateway_dropin() {
  install -d -m 0755 $RUNDIR/$GATEWAY.service.d
  {
    echo '# Written by scripts/lab-dev.sh sync (lab ring only). Removed by lab-dev.sh undo and by any reboot.'
    echo '[Service]'
    if [ -d $DEV/core ]; then echo 'Environment=PYTHONPATH=$DEV/core'; fi
    if [ -d $DEV/dashboard ]; then echo 'BindReadOnlyPaths=$DEV/dashboard:/usr/lib/onemind/dashboard'; fi
  } > $RUNDIR/$GATEWAY.service.d/$DROPIN.tmp
  mv $RUNDIR/$GATEWAY.service.d/$DROPIN.tmp $RUNDIR/$GATEWAY.service.d/$DROPIN
}"

# The admin password for sudo on the box, asked once (see the header). Empty: passwordless sudo only.
SUDO_PW=''
if [ -t 0 ] && [ -r /dev/tty ] && [ -w /dev/tty ]; then
  printf 'sudo password for %s on %s (asked once, kept in memory only; Enter if it has passwordless sudo): ' \
    "$LAB_USER" "$HOST" >/dev/tty
  IFS= read -rs SUDO_PW </dev/tty || SUDO_PW=''
  printf '\n' >/dev/tty
fi

# What the box's login shell runs (read by test/unit/test_lab_dev.py). It reads the password line first, byte by
# byte, so the rest of stdin (a tarball) stays for the root script. Passwordless sudo: used as it is. Otherwise the
# password is checked once on its own pipe (so a wrong one never eats the tarball as retries), then handed to
# `sudo -k -S` (-k: always read it, never a cached ticket) ahead of the rest of stdin. The password appears only in
# the shell variable p and in printf's output, never in a process argument list.
# shellcheck disable=SC2016 # expanded on the box, not here
REMOTE_SUDO='IFS= read -r p || p=""
s=$(printf %s @B64@ | base64 -d)
if sudo -n true 2>/dev/null; then unset p; sudo -n bash -c "$s" lab-dev nopasswd; exit $?; fi
[ -n "$p" ] || { unset p; echo "lab-dev: sudo on this box needs the admin password: run scripts/lab-dev.sh from a terminal and type it when asked" >&2; exit 9; }
printf "%s\n" "$p" | sudo -S -p "" -v 2>/dev/null || { unset p; echo "lab-dev: sudo refused the password (nothing changed)" >&2; exit 9; }
{ printf "%s\n" "$p"; unset p; cat; } | sudo -k -S -p "" bash -c "$s" lab-dev password'

# remote SCRIPT: run SCRIPT as root on the box. The script travels base64-encoded inside the command; this script's
# stdin carries the sudo password line and then whatever the caller pipes in (a tarball, or nothing).
remote() {
  local b64
  b64=$(printf '%s\n%s\n' "$REMOTE_LIB" "$1" | base64 | tr -d '\n')
  # shellcheck disable=SC2029 # on purpose: $b64 is filled in here; the rest of the command runs on the box
  { printf '%s\n' "$SUDO_PW"; cat; } | ssh "${SSH_OPTS[@]}" "$LAB_USER@$HOST" "${REMOTE_SUDO//@B64@/$b64}"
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
if [ -d $DEV ]; then echo devdir=\$(du -sh $DEV | cut -f1); else echo devdir=none; fi
if [ -x $K3S ]; then echo k3s=yes; else echo k3s=no; fi
if [ -d $APPS_RECORD ]; then echo app_copies=\$(ls $APPS_RECORD | tr '\\n' ' '); fi
if [ -f $UNLOCK_RULE ]; then echo unlock_until=\$(sed -n 's/.*\"until\": *\"\([^\"]*\)\".*/\1/p' $UNLOCK_STATE 2>/dev/null); fi" \
    </dev/null || die "could not run the check on $HOST over SSH as $LAB_USER (key, network, or sudo: see above)"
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
  [ -z "$(field app_copies)" ] || echo "  lab app copies (labdev-<id>): $(field app_copies)"
  if [ -n "$(field unlock_until)" ]; then echo "  unlocked (sudo without a password) until $(field unlock_until), unless that is past"
  else echo "  locked (sudo needs the password)"; fi
  exit 0
fi

[ "$MARKED" = yes ] || [ "$CMD" = lock ] || refuse "$HOST has no lab-ring marker ($MARKER). Only a person marks a lab box: see docs/learning/lab-live-loop.md"

if [ "$CMD" = unlock ] && [ -z "$SUDO_PW" ]; then
  refuse "unlock needs the admin password typed at a terminal by the person at the keyboard (nothing was changed)"
fi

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
if [ "$CMD" = sync ] && { [ $DO_CORE -eq 1 ] || [ $DO_DASH -eq 1 ]; } && [ "$(field gateway_unit)" != yes ]; then
  die "$HOST has no $GATEWAY.service (not a hub?)"
fi
if [ "$CMD" = app ] && { [ "$(field gateway_unit)" != yes ] || [ "$(field k3s)" != yes ]; }; then
  die "$HOST has no gateway or no k3s (not a hub?)"
fi

echo "Lab box $HOST: allow-listed in $HOSTS_FILE, lab-ring marker $([ "$MARKED" = yes ] && echo present || echo MISSING)."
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
  if [ $DO_DASH -eq 1 ]; then
    if [ -n "${ONEMIND_LAB_DASHBOARD_DIST:-}" ]; then
      echo "  - replace $DEV/dashboard with the built dashboard in $ONEMIND_LAB_DASHBOARD_DIST"
    else
      echo "  - build dashboard/ (npm run build, $SHA) and replace $DEV/dashboard with it"
    fi
    echo "  - write $RUNDIR/$GATEWAY.service.d/$DROPIN: BindReadOnlyPaths=$DEV/dashboard:/usr/lib/onemind/dashboard"
    echo "  - restart $GATEWAY.service and wait for /healthz; the box screen shows the new build at its next page load"
  fi
elif [ "$CMD" = undo ]; then
  echo "  - remove every $RUNDIR/*.service.d/$DROPIN, restart those units on the image's own code"
  echo "  - remove $DEV"
  echo "  - delete the lab app copies (namespaces labelled onemind.io/lab-dev=true, with their test data) and the images"
  echo "    their pushes imported; remove $APPS_RECORD"
elif [ "$CMD" = unlock ]; then
  echo "  - write $UNLOCK_RULE: $LAB_USER may use sudo without a password until now + 8 hours (sudo's own NOTAFTER)"
  echo "  - write $UNLOCK_STATE (the DEV banner shows 'unlocked until'); log it in $LOG"
  echo "  - it ends by itself after 8 hours, at any reboot (/run is memory), or at once with: scripts/lab-dev.sh lock $HOST"
elif [ "$CMD" = app ]; then
  echo "  - copy $APP_DIR ($SHA) and its sandbox check (core/onemind_core) to $DEV/app.new; removed when done"
  for img in ${IMAGES[@]+"${IMAGES[@]}"}; do echo "  - import the image archive $img into k3s's image store"; done
  echo "  - render and check it with the gateway's install sandbox, as the gateway's user (refused = nothing runs)"
  echo "  - record it in $APPS_RECORD, delete namespace labdev-$APP_NAME if there (its test data too), apply the copy there"
  echo "  - no owner approval and no image scan, for this copy only; the app's real install (app-$APP_NAME) is untouched"
  echo "  - removed again by: scripts/lab-dev.sh undo $HOST, or any reboot (onemind-labdev-clean.service)"
else
  echo "  - remove $UNLOCK_RULE and $UNLOCK_STATE: sudo needs the password again; log it in $LOG"
fi
echo "Undo: scripts/lab-dev.sh undo $HOST (a reboot also drops the drop-ins: they live in /run)."
[ $DRY -eq 1 ] && { echo "Dry run: nothing changed."; exit 0; }
if [ $YES -eq 0 ]; then
  [ -t 0 ] || refuse "no terminal to confirm on; rerun with --yes after reading the plan above"
  printf 'Go ahead? [y/N] '
  read -r answer
  case "$answer" in y|Y|yes) ;; *) echo "Nothing changed."; exit 1 ;; esac
fi

# ---- unlock and lock --------------------------------------------------------------------------------------------------
if [ "$CMD" = unlock ]; then
  remote "# lab-dev:unlock
need_marker
lab_log \"\${1:-password}\" 'unlock 8h'
user=\${SUDO_USER:-}
printf '%s\n' \"\$user\" | grep -Eqx '[a-z_][a-z0-9_-]{0,31}' || { echo 'unlock: no plain sudo user name'; exit 5; }
end=\$(( \$(date +%s) + $UNLOCK_SECONDS ))
stamp=\$(date -u -d \"@\$end\" +%Y%m%d%H%M%SZ)
until=\$(date -u -d \"@\$end\" +%Y-%m-%dT%H:%M:%SZ)
install -d -m 0700 -o root -g root $UNLOCK_DIR
tmp=$UNLOCK_RULE.new
(umask 0337; printf '%s ALL=(root) NOTAFTER=%s NOPASSWD: ALL\n' \"\$user\" \"\$stamp\" > \"\$tmp\")
chmod 0440 \"\$tmp\"
visudo -cqf \"\$tmp\" || { rm -f \"\$tmp\"; echo 'unlock: the rule did not parse; nothing changed'; exit 5; }
mv \"\$tmp\" $UNLOCK_RULE
mkdir -p /run/onemind && chmod go+x /run/onemind
printf '{\"until\": \"%s\", \"user\": \"%s\"}\n' \"\$until\" \"\$user\" > $UNLOCK_STATE.new
chmod 0644 $UNLOCK_STATE.new
mv $UNLOCK_STATE.new $UNLOCK_STATE
echo \"unlocked: \$user may use sudo without a password until \$until (UTC)\"" </dev/null \
    || die "unlock failed on $HOST (see above)"
  echo "Pushes need no password until then. End it now: scripts/lab-dev.sh lock $HOST"
  exit 0
fi
if [ "$CMD" = lock ]; then
  remote "# lab-dev:lock
lab_log \"\${1:-password}\" 'lock'
rm -f $UNLOCK_RULE $UNLOCK_RULE.new $UNLOCK_STATE $UNLOCK_STATE.new
echo 'locked: sudo needs the password again'" </dev/null || die "lock failed on $HOST (see above); a reboot also ends the unlock"
  exit 0
fi

# ---- undo ------------------------------------------------------------------------------------------------------------
if [ "$CMD" = undo ]; then
  remote "# lab-dev:undo
need_marker
lab_log \"\${1:-password}\" 'undo'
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
if [ -d $APPS_RECORD ]; then
  $K3S kubectl --kubeconfig /run/k3s/k3s.yaml delete namespace -l onemind.io/lab-dev=true --ignore-not-found=true \\
    --wait=true --timeout=300s || { echo 'deleting the lab app copies failed; the record stays and the next boot retries'; exit 4; }
  for f in $APPS_RECORD/*; do
    [ -f \"\$f\" ] || continue
    while IFS= read -r ref; do [ -n \"\$ref\" ] && $K3S ctr -n k8s.io images rm \"\$ref\" >/dev/null 2>&1 || true; done < \"\$f\"
  done
  rm -rf $APPS_RECORD
  echo 'removed the lab app copies, their test data and the images they imported'
fi
case \" \$units \" in *' $GATEWAY.service '*) wait_healthz ;; esac
[ -n \"\$units\" ] || echo 'no dev drop-ins were active'" </dev/null || die "undo failed on $HOST (see above); a reboot also returns it to the image's code"
  exit 0
fi

# ---- app: a throwaway side copy ------------------------------------------------------------------------------------
if [ "$CMD" = app ]; then
  stage=$(mktemp -d)
  trap 'rm -rf "$stage"' EXIT
  mkdir -p "$stage/tool" "$stage/images"
  ln -s "$APP_DIR" "$stage/app"
  ln -s "$ROOT/core/onemind_core" "$stage/tool/onemind_core"
  ln -s "$ROOT/sdk/policy/app-objects.yaml" "$stage/tool/app-objects.yaml"
  i=0
  for img in ${IMAGES[@]+"${IMAGES[@]}"}; do ln -s "$(cd "$(dirname "$img")" && pwd)/$(basename "$img")" "$stage/images/$i.tar"; i=$((i + 1)); done
  echo "== app: copying $APP_NAME$([ $i -gt 0 ] && echo " and $i image archive(s)")"
  # -h: the staging links are followed (the app folder itself was checked to hold plain files only)
  COPYFILE_DISABLE=1 tar -h -C "$stage" -czf - --exclude '__pycache__' --exclude '*.pyc' . | remote "# lab-dev:install-app
need_marker
lab_log \"\${1:-password}\" 'app $APP_NAME $SHA'
work=$DEV/app.new
kc='$K3S kubectl --kubeconfig /run/k3s/k3s.yaml'
rm -rf \"\$work\"
install -d -m 0755 $DEV \"\$work\"
trap 'rm -rf \"\$work\"' EXIT
tar -xzf - -C \"\$work\" --no-same-owner --no-same-permissions --warning=no-unknown-keyword
find \"\$work\" -name '._*' -delete
[ -z \"\$(find \"\$work\" ! -type f ! -type d -print -quit)\" ] || { echo 'the copy holds a link or special file'; exit 5; }
chown -R root:root \"\$work\"
find \"\$work\" -type d -exec chmod 0755 {} +
find \"\$work\" -type f -exec chmod 0644 {} +
$K3S ctr -n k8s.io images ls -q | sort > \"\$work/before\"
for f in \"\$work\"/images/*.tar; do
  [ -f \"\$f\" ] || continue
  $K3S ctr -n k8s.io images import \"\$f\" >/dev/null || { echo \"importing an image archive failed\"; exit 5; }
done
$K3S ctr -n k8s.io images ls -q | sort > \"\$work/after\"
comm -13 \"\$work/before\" \"\$work/after\" > \"\$work/imported\"
chmod 0644 \"\$work/imported\"
rules=/usr/lib/onemind/sdk/policy/app-objects.yaml
[ -f \"\$rules\" ] || rules=\$work/tool/app-objects.yaml
install -d -m 0755 -o onemind -g onemind \"\$work/out\"
# The gateway's own install sandbox, as the gateway's user with its HOME, as the gateway renders (no root, no
# cluster credential: it only renders and checks).
if ! runuser -u onemind -- env -i PATH=/usr/bin:/bin HOME=/data/onemind/gateway /usr/lib/onemind/gateway/venv/bin/python3 -I -c \\
    'import sys; sys.path.insert(0, sys.argv[1]); from onemind_core.labdev_app import main; sys.exit(main(sys.argv[2:]))' \\
    \"\$work/tool\" \"\$work/app\" --rules \"\$rules\" --kubectl /usr/lib/onemind/bin/kubectl --imported \"\$work/imported\" \\
    --out \"\$work/out\"; then
  while IFS= read -r ref; do $K3S ctr -n k8s.io images rm \"\$ref\" >/dev/null 2>&1 || true; done < \"\$work/imported\"
  echo 'nothing runs: the install sandbox refused the copy (above); images this push imported were removed again'
  exit 5
fi
id=\$(head -n 1 \"\$work/out/app-id\")
printf '%s\n' \"\$id\" | grep -Eqx '[a-z0-9]([a-z0-9-]{0,57}[a-z0-9])?' || { echo 'no plain app id'; exit 5; }
ns=labdev-\$id
install -d -m 0755 -o root -g root $APPS_RECORD
(umask 022; cat \"\$work/imported\" >> $APPS_RECORD/\$id)
\$kc delete namespace \"\$ns\" --ignore-not-found=true --wait=true --timeout=300s
\$kc apply -f \"\$work/out/namespace.json\"
\$kc apply -n \"\$ns\" -f \"\$work/out/objects.yaml\"
echo \"applied the side copy of \$id in namespace \$ns (empty data)\"
rc=0
if \$kc -n \"\$ns\" get deployments -o name | grep -q .; then
  \$kc -n \"\$ns\" wait --for=condition=Available deployment --all --timeout=180s || rc=4
fi
\$kc -n \"\$ns\" get pods,services -o wide || true
exit \$rc" || die "app push failed on $HOST (see above). Remove the copies: scripts/lab-dev.sh undo $HOST --yes"
  echo "Reach it from this computer through SSH (nothing is exposed on the network):"
  echo "  ssh -t -L 18080:127.0.0.1:18080 $LAB_USER@$HOST sudo $K3S kubectl --kubeconfig /run/k3s/k3s.yaml \\"
  echo "    -n labdev-$APP_NAME port-forward service/<name> 18080:<service port>"
  echo "then open http://127.0.0.1:18080. Remove it: scripts/lab-dev.sh undo $HOST (a reboot also removes it)."
  exit 0
fi

# ---- sync: gateway ------------------------------------------------------------------------------------------------------
if [ $DO_CORE -eq 1 ]; then
  echo "== gateway: copying core/onemind_core"
  COPYFILE_DISABLE=1 tar -C "$ROOT/core" -czf - --exclude '__pycache__' --exclude '*.pyc' onemind_core | remote "# lab-dev:install-core
need_marker
lab_log \"\${1:-password}\" 'sync gateway $SHA'
$GATEWAY_DROPIN_FN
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
write_gateway_dropin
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
lab_log \"\${1:-password}\" 'sync daemon $SHA'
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
# ---- sync: dashboard ---------------------------------------------------------------------------------------------------
if [ $DO_DASH -eq 1 ]; then
  dist=${ONEMIND_LAB_DASHBOARD_DIST:-}
  if [ -z "$dist" ]; then
    echo "== dashboard: building dashboard/ (npm run build)"
    command -v npm >/dev/null || die "npm is not installed (brew install node@22)"
    (cd "$ROOT/dashboard" && npm run build) \
      || die "npm run build failed in dashboard/ (a fresh clone first needs: cd dashboard && npm ci, and make -C sdk gen-code)"
    dist=$ROOT/dashboard/dist
  fi
  if [ ! -d "$dist" ] || [ -L "$dist" ]; then die "$dist is not a dashboard build folder"; fi
  [ -f "$dist/index.html" ] || die "$dist has no index.html (not a dashboard build)"
  [ -z "$(find "$dist" ! -type f ! -type d -print -quit)" ] || die "$dist holds a link or special file; push plain files only"
  echo "== dashboard: copying $dist"
  COPYFILE_DISABLE=1 tar -C "$dist" -czf - . | remote "# lab-dev:install-dashboard
need_marker
lab_log \"\${1:-password}\" 'sync dashboard $SHA'
$GATEWAY_DROPIN_FN
new=$DEV/dashboard.new
rm -rf \"\$new\"
install -d -m 0755 $DEV \"\$new\"
tar -xzf - -C \"\$new\" --no-same-owner --no-same-permissions --warning=no-unknown-keyword
find \"\$new\" -name '._*' -delete
[ -f \"\$new/index.html\" ] || { echo 'the copy has no index.html'; exit 5; }
[ -z \"\$(find \"\$new\" ! -type f ! -type d -print -quit)\" ] || { echo 'the copy holds a link or special file'; exit 5; }
chown -R root:root \"\$new\"
find \"\$new\" -type d -exec chmod 0755 {} +
find \"\$new\" -type f -exec chmod 0644 {} +
rm -rf $DEV/dashboard.old
if [ -d $DEV/dashboard ]; then mv $DEV/dashboard $DEV/dashboard.old; fi
mv \"\$new\" $DEV/dashboard
rm -rf $DEV/dashboard.old
write_gateway_dropin
systemctl daemon-reload
systemctl restart $GATEWAY.service
echo 'gateway restarted serving the dashboard from $DEV/dashboard ($SHA)'
wait_healthz" || die "dashboard sync failed on $HOST (see above). Back to the image's code: scripts/lab-dev.sh undo $HOST --yes"
  echo "The box screen loads the new dashboard at its next page load (sign out and in, or reload the page)."
fi
echo "Done. Status: scripts/lab-dev.sh status $HOST"
