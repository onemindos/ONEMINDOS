# SPDX-License-Identifier: Apache-2.0
# shellcheck shell=sh
# Sourced by scripts/rauc-ca.sh and scripts/tuf-bootstrap-root.sh (second review V-1611-3): ONE offline rule for
# every command that makes or uses a real private key at the ceremony (os/update/CEREMONY.md).
#
#   online              true when this machine may be online; "cannot tell" counts as online
#   require_offline W   W is about to make or use a real key: refuse (exit 2) on a machine with a network route,
#                       unless ONEMIND_CEREMONY_ALLOW_NETWORK=yes, which only warns. That override is for throwaway
#                       keys (the unit tests, a rehearsal's inner steps) or a route the check misreads; never for
#                       the real keys of the ceremony. Rehearsal commands do not call this.
online() {
  if [ "$(uname -s)" = Darwin ]; then
    route -n get default >/dev/null 2>&1 || route -n get -inet6 default >/dev/null 2>&1; return
  fi
  command -v ip >/dev/null 2>&1 || return 0
  r4=$(ip -4 route show default 2>/dev/null) || return 0
  r6=$(ip -6 route show default 2>/dev/null || true)
  [ -n "$r4$r6" ]
}
require_offline() {
  online || return 0
  if [ "${ONEMIND_CEREMONY_ALLOW_NETWORK:-}" = yes ]; then
    echo "WARNING: $1 on a machine with a network route (ONEMIND_CEREMONY_ALLOW_NETWORK=yes): throwaway keys only" >&2
    return 0
  fi
  echo "refusing: this machine has a network route; $1 happens only on the offline ceremony machine" \
       "(unplug the network; ONEMIND_CEREMONY_ALLOW_NETWORK=yes is for throwaway keys only)" >&2
  exit 2
}
