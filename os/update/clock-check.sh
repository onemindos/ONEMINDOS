#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Is this offline machine's clock plausible before it stamps an expiry (rv8 F19)? A root's expiry and the RAUC
# certificates' dates come from the local clock, and `check` shows "days left" against the same clock, so a clock a
# year behind would print 365 days for a root that is already expired in real time.
#   os/update/clock-check.sh [<repo dir>]
# Prints the clock in UTC (compare it with a phone: CEREMONY.md step 3) and refuses (exit 1) when it is earlier than
# the reviewed commit's own date (git log -1 %ct of <repo dir>, default this checkout), which is certainly wrong.
# Without git or a commit it only warns: the phone comparison is then the whole check.
set -u
R=${1:-$(cd "$(dirname "$0")/../.." && pwd)}
now=$(date -u +%s)
echo "clock (UTC): $(date -u '+%Y-%m-%d %H:%M:%S'): compare it with a phone before going on" >&2
floor=$(git -C "$R" log -1 --format=%ct 2>/dev/null) || floor=
case "$floor" in
  ''|*[!0-9]*) echo "WARNING: cannot read the reviewed commit's date; the phone comparison is the only clock check" >&2; exit 0 ;;
esac
if [ "$now" -lt "$floor" ]; then
  echo "refusing: this clock is earlier than the reviewed commit ($(git -C "$R" log -1 --format=%cI)); set it with date -u -s, then run again" >&2
  exit 1
fi
