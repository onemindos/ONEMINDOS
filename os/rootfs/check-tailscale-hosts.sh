#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Fails if a Tailscale client binary still has code compiled in that contacts Tailscale company servers
# (D-044 point 1, issue #1648 step 5).
#   check-tailscale-hosts.sh <binary>...
# Run by os/rootfs/build-tailscale.sh on every build, and in CI (.github/workflows/tailscale-build.yml), which
# also runs it on Tailscale's own release binaries and requires it to FAIL there (proof the check can fail).
#
# Why not just look for "tailscale.com": every binary built from upstream carries it hundreds of times, all
# harmless: the Go module path in function names (tailscale.com/ipn/...), capability names
# (https://tailscale.com/cap/...), help links (https://tailscale.com/kb/...), and a few company hostnames the
# client only COMPARES against what it is given: IsLoginServerSynonym ("https://login.tailscale.com",
# "https://controlplane.tailscale.com"), the integration-test panic guard ("controlplane.tailscale.com"), the
# NATLab test hook in net/tlsdial ("log.tailscale.com") and the suffix list in net/dnsfallback/fallbacknames
# (".tailscale.io"). Matching those would fail every build, so they are not matched.
#
# Instead each FORBIDDEN pattern is a string that is only in the binary when the code that dials it is
# compiled in (checked against Tailscale's 1.106.3 release binaries, which contain each of them, and against
# our build, which contains none). REQUIRED is the reverse: the marker of our patched default control URL.
# Matching is on raw bytes, which sees Go's string data the same way `strings` does.
set -eu
[ "$#" -gt 0 ] || { echo "usage: check-tailscale-hosts.sh <binary>..." >&2; exit 2; }

# pattern (ERE) | the code that dials it upstream | what removes it in our build
FORBIDDEN='derp[0-9]+[a-z]?\.tailscale\.com|net/dnsfallback: the embedded DERP list it asks for bootstrap DNS|onemind-hardening.patch
/bootstrap-dns\?q=|net/dnsfallback: the bootstrap DNS request itself|onemind-hardening.patch
log\.tailscale\.io|logtail and netlog: log collection names (tailnode.log.tailscale.io, ...)|ts_omit_logtail ts_omit_netlog
https://pkgs\.tailscale\.com|clientupdate: update checks and downloads|ts_omit_clientupdate ts_omit_flashappliance
tailscale\.com/generate_204|captive-portal probes of controlplane/login.tailscale.com|ts_omit_captiveportal
api\.tailscale\.com|auth-key minting through the Tailscale API|ts_omit_oauthkey ts_omit_identityfederation'
REQUIRED='https://controlplane\.invalid|ipn.DefaultControlURL patched away from controlplane.tailscale.com|onemind-hardening.patch'

out=$(mktemp)
trap 'rm -f "$out"' EXIT
fail=0
for bin in "$@"; do
  [ -s "$bin" ] || { echo "check-tailscale-hosts: $bin missing or empty" >&2; exit 2; }
  : > "$out"
  printf '%s\n' "$FORBIDDEN" | while IFS='|' read -r pat what fix; do
    hits=$(LC_ALL=C command grep -a -o -E "$pat" "$bin" | sort -u | tr '\n' ' ' || true)
    [ -z "$hits" ] || echo "FAIL $bin: has ${hits}($what; removed by $fix)"
  done >> "$out"
  printf '%s\n' "$REQUIRED" | while IFS='|' read -r pat what fix; do
    LC_ALL=C command grep -a -q -E "$pat" "$bin" || echo "FAIL $bin: lacks $pat ($what; added by $fix)"
  done >> "$out"
  if [ -s "$out" ]; then cat "$out"; fail=1; else echo "ok   $bin: no Tailscale company endpoint compiled in"; fi
done
exit "$fail"
