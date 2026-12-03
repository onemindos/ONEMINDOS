#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Release-time check: the image and battery really ran, and passed, for the exact commit being signed (rv9 T2).

  gh api repos/OWNER/NAME/actions/runs/ID > run.json
  gh api repos/OWNER/NAME/actions/runs/ID/jobs --paginate --jq '{jobs: [.jobs[]]}' ... > jobs.json
  check-release-runs.py --sha SHA --run-json run.json --jobs-json jobs.json

The merge gate (scripts/ci-gate.py) counts a skipped job as a pass, which is right for a PR. A release is
different: a skipped battery, or a Secure Boot step that never ran, must stop the signing. Refuses (exit 2) unless:
  - the image run's head_sha is exactly SHA (a full SHA) and the run completed with success;
  - at least one job whose name starts with "image" and one whose name starts with "battery" exist;
  - every such job concluded "success" (not skipped, cancelled or missing);
  - a battery job has the step "Secure Boot and signed UKI (SB1-SB7)" with conclusion "success" (a skipped step
    means the signed-boot path was not tested for this commit).
The jobs file is either the API object {"jobs": [...]} or a list of job objects. Reads metadata only.
"""
import argparse, json, re, sys

SHA = re.compile(r"^[0-9a-f]{40}$")
SB_STEP = "Secure Boot and signed UKI (SB1-SB7)"


def refuse(msg):
    print(f"check-release-runs: REFUSED: {msg}", file=sys.stderr)
    return 2


def check(sha, run, jobs):
    """Returns None when the run is good to sign, else the reason."""
    if not SHA.match(sha or ""):
        return f"{sha!r} is not a full commit SHA"
    if not isinstance(run, dict) or run.get("head_sha") != sha:
        return f"the image run is for {(run or {}).get('head_sha')!r}, not the commit being signed ({sha})"
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        return f"the image run is {run.get('status')}/{run.get('conclusion')}, not completed/success"
    if isinstance(jobs, dict):
        jobs = jobs.get("jobs")
    if not isinstance(jobs, list):
        return "the jobs list is missing"
    for kind in ("image", "battery"):
        mine = [j for j in jobs if str(j.get("name", "")).lower().startswith(kind)]
        if not mine:
            return f"no {kind} job ran for {sha}"
        bad = [f"{j.get('name')}={j.get('conclusion')}" for j in mine if j.get("conclusion") != "success"]
        if bad:
            return f"{kind} job(s) did not succeed (a skipped job is not a pass here): {', '.join(bad)}"
    for j in jobs:
        if not str(j.get("name", "")).lower().startswith("battery"):
            continue
        for s in j.get("steps") or []:
            if s.get("name") == SB_STEP and s.get("conclusion") == "success":
                return None
    return f"no battery job has a successful step {SB_STEP!r}: the signed-boot path was not tested for {sha}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sha", required=True)
    ap.add_argument("--run-json", required=True)
    ap.add_argument("--jobs-json", required=True)
    a = ap.parse_args(argv)
    try:
        with open(a.run_json, encoding="utf-8") as f:
            run = json.load(f)
        with open(a.jobs_json, encoding="utf-8") as f:
            jobs = json.load(f)
    except (OSError, ValueError) as e:
        return refuse(f"cannot read the run details: {e}")
    why = check(a.sha, run, jobs)
    if why:
        return refuse(why)
    print(f"ok: image and battery (with Secure Boot) passed for {a.sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
