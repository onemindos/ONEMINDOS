#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Job-started hook on a standing runner (ACTIONS_RUNNER_HOOK_JOB_STARTED). Fails CLOSED: the job runs only if
# the event file is readable, the repository is the one this runner serves (ONEMIND_CI_REPO, set in the
# runner's .env by register.sh), the event is on the allow-list and, for a pull request, its head repository
# is that same repository (not a fork, not gone). Same policy as scripts/ci-runner-kvm/job-started.sh, plus the
# fixed repository. Then it clears what an earlier job left behind (job-clean.sh), because a standing runner,
# unlike a one-job clone, keeps its disk between jobs.
set -eu
python3 -I - "${GITHUB_EVENT_PATH:-}" "${GITHUB_REPOSITORY:-}" "${GITHUB_EVENT_NAME:-}" "${ONEMIND_CI_REPO:-}" <<'PY'
import json, sys
path, repo, name, want = sys.argv[1:5]
def refuse(why):
    print(f"onemind standing guard: REFUSED ({why})", file=sys.stderr)
    sys.exit(1)
if not want:
    refuse("ONEMIND_CI_REPO is not set in the runner's .env")
if not path or not repo:
    refuse("GITHUB_EVENT_PATH or GITHUB_REPOSITORY not set")
if repo != want:
    refuse(f"repository {repo!r} is not {want!r}")
try:
    with open(path) as f:
        ev = json.load(f)
except (OSError, ValueError) as e:
    refuse(f"cannot read the event file: {e}")
ALLOWED = {"push", "schedule", "workflow_dispatch", "merge_group", "pull_request"}
if name not in ALLOWED:
    refuse(f"event {name!r} is not on the allow-list {sorted(ALLOWED)}")
pr = ev.get("pull_request")
if name == "pull_request" and pr is None:
    refuse("pull_request event without a pull_request payload")
if pr is not None:
    head = ((pr.get("head") or {}).get("repo") or {}).get("full_name")
    if head != repo:
        refuse(f"pull request from a fork or a deleted repository: head {head!r}, repository {repo!r}")
print(f"onemind standing guard: ok (event {name}, repository {repo}, allow-list and fork check passed)")
PY
[ "${ONEMIND_CI_SKIP_CLEAN:-0}" = 1 ] || /usr/bin/sudo /usr/local/bin/onemind-ci-job-clean.sh
