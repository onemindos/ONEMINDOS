#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Peak disk use of one CI job, from real runs (image move to GitHub-hosted runners, 2026-12-19). A single `df` at the
# start of a job says nothing about the moment the fixtures, the packed archive and the VM disks all sit on the disk at
# once, so this samples the free space of / and of the checkout's filesystem every 10 seconds for the whole job and
# reports the lowest free space seen (the headroom left at the peak) in the log and the job summary.
#   sh scripts/ci-disk-peak.sh start          # right after the checkout
#   sh scripts/ci-disk-peak.sh report         # last step of the job, if: always(); also stops the sampler
# Measuring only: it never fails a job (a broken sampler prints a note and exits 0) and deletes nothing.
set -u
dir="${RUNNER_TEMP:-${TMPDIR:-/tmp}}"
log="$dir/disk-peak.log"
pidfile="$dir/disk-peak.pid"
interval="${DISK_PEAK_INTERVAL:-10}"
ws="${GITHUB_WORKSPACE:-$PWD}"

sample() {
  # mount point, size and free space in KiB; POSIX output so long device names never wrap
  df -Pk / "$ws" 2>/dev/null | awk 'NR > 1 { print $6, $2, $4 }' >> "$log"
}

case "${1:-}" in
  start)
    : > "$log"
    sample
    ( while :; do sleep "$interval"; sample; done ) > /dev/null 2>&1 &
    echo $! > "$pidfile"
    echo "disk-peak: sampling / and $ws every ${interval} s (sampler pid $!)"
    ;;
  report)
    [ -s "$pidfile" ] && kill "$(cat "$pidfile")" 2> /dev/null
    if [ ! -s "$log" ]; then
      echo "disk-peak: no samples (the start step did not run)"
      exit 0
    fi
    sample
    lines=$(awk '{ size[$1] = $2; if (!($1 in low) || $3 < low[$1]) low[$1] = $3; n[$1]++ }
      END { for (m in low) printf "%s: size %.1f GiB, lowest free %.1f GiB, peak used %.1f GiB (%d samples)\n",
            m, size[m] / 1048576, low[m] / 1048576, (size[m] - low[m]) / 1048576, n[m] }' "$log" | sort)
    printf 'disk-peak (%s, %s):\n%s\n' "${GITHUB_JOB:-job}" "${RUNNER_NAME:-runner}" "$lines"
    if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
      { echo "### Peak disk use (${GITHUB_JOB:-job}, ${RUNNER_NAME:-runner})"; echo '```'; echo "$lines"; echo '```'; } \
        >> "$GITHUB_STEP_SUMMARY"
    fi
    ;;
  *)
    echo "usage: $0 start|report" >&2
    exit 2
    ;;
esac
exit 0
