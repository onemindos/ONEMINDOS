#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Merge-queue key and liveness check (epic #2454, 2026-12-19). A merge-queue run's ref is
# refs/heads/gh-readonly-queue/<base>/pr-<N>-<sha>. GitHub workflow expressions cannot take the PR number out of it,
# so this prints `pr=<N>` for $GITHUB_OUTPUT. The heavy jobs use it as their job-level concurrency group, so a newer
# group for the same PR cancels the older group's jobs. It also cancels this run at once when its queue branch is
# already gone (GitHub deletes it when the group is dropped or rebuilt): such a run tests a group that can never land,
# and on 2026-12-19 six of them held R530 runners for up to 2 hours.
# Only a clear "not found" counts as gone; any other API error keeps the run going (it never stops a live group).
#   env: REF (github.ref), REPO (github.repository), RUN_ID (github.run_id), GH_TOKEN (actions: write), GITHUB_OUTPUT
#   MQ_CANCEL=0 (merge-gate, which keeps actions: read): a gone group fails this step at once instead of cancelling.
set -eu
ref="${REF#refs/heads/}"
case "$ref" in
  gh-readonly-queue/*/pr-*) ;;
  *) echo "::error::not a merge-queue ref: $REF"; exit 1 ;;
esac
n="${ref##*/pr-}"
n="${n%%-*}"
case "$n" in
  '' | *[!0-9]*) echo "::error::no PR number in $REF"; exit 1 ;;
esac
echo "pr=$n" >> "$GITHUB_OUTPUT"
err="${RUNNER_TEMP:-/tmp}/mq-key.err"
if gh api "repos/$REPO/git/ref/heads/$ref" > /dev/null 2> "$err"; then
  echo "merge-queue group for PR #$n is live ($ref)"
  exit 0
fi
if grep -q "HTTP 404" "$err"; then
  if [ "${MQ_CANCEL:-1}" = 0 ]; then
    echo "::error::merge-queue group $ref is gone (dropped or rebuilt): it can never land"
    exit 1
  fi
  echo "merge-queue group $ref is gone (dropped or rebuilt): cancelling run $RUN_ID"
  gh run cancel "$RUN_ID" -R "$REPO"
  # The cancel stops this job too; until it lands, hold so nothing after this job starts.
  sleep 120
  exit 1
fi
echo "::warning::could not check $ref ($(head -c 300 "$err")); running on"
exit 0
