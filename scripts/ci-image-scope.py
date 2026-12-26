#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""WO-145: classify a complete PR diff and verify its image and golden-path jobs."""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

FULL, ROOTFS, NONE = "full", "rootfs", "none"
FORCE = "image:full"
IMAGE = ".github/workflows/image.yml"
E2E = ".github/workflows/e2e.yml"
SIGNAL = ".github/workflows/gate-signal.yml"
IRRELEVANT_LABEL = "image: unrelated label"
FORCE_RUN = "image: force full"
READY_PREFIX = "gate-signal: ready | "
# The dashboard build consumes this lazy, signed-in, read-only usage page. Its router and
# everything shared with startup (including ui/src) stay outside this exact allowlist.
ROOTFS_ONLY = frozenset({"dashboard/src/pages/Usage.tsx"})
FRAGMENT = re.compile(r"changes/(?!README\.md$)[a-z0-9][a-z0-9-]*\.md")
# Exempt only diffs that fit on one complete API page. Large changes get full coverage.
MAX_EXEMPT_FILES = 100
FULL_JOBS = {
    "build-once (rootfs)", "Fixtures", "GRUB-route fixtures for the boot menu lock",
    "Secure Boot test image", "installer", "image (x86_64-efi, ubuntu-24.04)", "smoke",
    "battery-secureboot",
    *(f"smoke-leg ({leg})" for leg in ("firstboot", "rollback", "powercut", "bootlock")),
    *(f"battery-leg ({leg}) / battery" for leg in ("boot", "tests", "datafail")),
    *(f"battery-leg (secureboot, {shard}/3) / battery" for shard in (1, 2, 3)),
}
ROOTFS_JOB = "build-once (rootfs)"


def classify(files: list[dict], count: int, labels: list[str]) -> str:
    if not 0 < count <= MAX_EXEMPT_FILES or len(files) != count or FORCE in labels:
        return FULL
    seen = set()
    mode = NONE
    for entry in files:
        name = entry["filename"]
        # Changes of file kind, deletion and both sides of every rename stay on the full path.
        if (name in seen or entry["status"] not in {"added", "modified"}
                or entry.get("previous_filename") is not None):
            return FULL
        seen.add(name)
        if name in ROOTFS_ONLY and entry["status"] == "modified":
            mode = ROOTFS
        elif not FRAGMENT.fullmatch(name):
            return FULL
    return mode


def read_api(repo, token, path):
    request = urllib.request.Request(f"https://api.github.com/repos/{repo}/{path}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "onemind-ci-image-scope",
    })
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def scope(api, number, sha, repo, base_sha=None):
    """Bind the file list to the current open, ready, same-repository PR."""
    path = f"pulls/{int(number)}"
    pr = api(path)
    if (pr["state"] != "open" or pr["draft"] is not False or pr["head"]["sha"] != sha
            or pr["head"]["repo"]["full_name"] != repo or pr["base"]["ref"] != "main"
            or pr["base"]["repo"]["full_name"] != repo
            or (base_sha and pr["base"]["sha"] != base_sha)):
        return FULL
    labels = [label["name"] for label in pr["labels"]]
    count = pr["changed_files"]
    if not 0 < count <= MAX_EXEMPT_FILES or FORCE in labels:
        return FULL
    files = api(f"{path}/files?per_page=100&page=1")
    if len(files) != count:
        return FULL
    # The API does not accept a head SHA on the files endpoint. Refuse a moving PR.
    current = api(path)
    for key in ("head", "base", "state", "draft", "updated_at", "changed_files", "labels"):
        if current[key] != pr[key]:
            return FULL
    return classify(files, count, labels)


def belongs(run: dict, number: int, sha: str, repo: str) -> bool:
    head_repo = run.get("head_repository") or {}
    return (run.get("event") == "pull_request" and run.get("head_sha") == sha
            and head_repo.get("full_name") == repo and any(
                pr.get("number") == number and pr.get("head", {}).get("sha") == sha
                and pr.get("base", {}).get("ref") == "main" for pr in run.get("pull_requests", [])))


def timestamp(run: dict) -> float:
    return datetime.fromisoformat(run["created_at"].replace("Z", "+00:00")).timestamp()


def newest(runs: list[dict], path: str) -> dict | None:
    return max((r for r in runs if r.get("path") == path), key=lambda r: r["id"], default=None)


def completed_jobs(api, run, sha):
    if run.get("conclusion") != "success":
        return {}
    data = api(f"actions/runs/{run['id']}/jobs?filter=latest&per_page=100")
    jobs = data["jobs"]
    if not 0 < data["total_count"] == len(jobs) < 100:
        return {}
    if any(j.get("head_sha") != sha or j.get("run_id") != run["id"] for j in jobs):
        return {}
    by_name = {j["name"]: j for j in jobs}
    return by_name if len(by_name) == len(jobs) else {}


def golden_state(api, run, number, sha, repo, base_sha):
    if not run or run["status"] != "completed":
        return "pending", "missing current golden path"
    if not belongs(run, number, sha, repo):
        return "failed", "golden path belongs to a different PR"
    bases = {p["base"]["sha"] for p in run["pull_requests"] if p["number"] == number}
    if bases != {base_sha}:
        return "failed", "golden path and image used different base revisions"
    jobs = completed_jobs(api, run, sha)
    if not all(jobs.get(name, {}).get("conclusion") == "success" for name in ("e2e-unit", "golden-path")):
        return "failed", "golden path did not pass on this ready PR head"
    return "passing", "current golden path passed"


def wait_for_golden(api, number, sha, repo, base_sha, epoch):
    """Wait only on candidate exemptions. A timeout or non-success restores the full image."""
    query = urllib.parse.urlencode({"event": "pull_request", "head_sha": sha, "per_page": 100})
    deadline = time.monotonic() + 60 * 60
    while True:
        data = api(f"actions/workflows/e2e.yml/runs?{query}")
        runs = data["workflow_runs"]
        if data["total_count"] != len(runs) or len(runs) >= 100:
            return False
        run = newest([r for r in runs if belongs(r, number, sha, repo)
                      and r.get("display_title", "").startswith(f"e2e | {epoch} | ")], E2E)
        state, _ = golden_state(api, run, number, sha, repo, base_sha)
        if state != "pending":
            return state == "passing"
        if time.monotonic() >= deadline:
            return False
        time.sleep(30)


def proof(api, runs, number, sha, repo, head_repo, head_branch):
    """Return (passing/pending/failed, reason) independently of workflow output claims."""
    # GitHub omits PR associations for forks. A fork can use the full jobs for
    # its own commit and branch, while an exemption also needs explicit PR association.
    runs = [r for r in runs if r.get("event") == "pull_request" and r.get("head_sha") == sha
            and (r.get("head_repository") or {}).get("full_name") == head_repo
            and r.get("head_branch") == head_branch and r.get("display_title") != IRRELEVANT_LABEL
            and (not r.get("pull_requests") or belongs(r, number, sha, head_repo))]
    signal = newest(runs, SIGNAL)
    title = signal.get("display_title", "") if signal else ""
    if not title.startswith(READY_PREFIX):
        return "pending", "missing ready PR signal"
    epoch = title.removeprefix(READY_PREFIX)
    since = timestamp(signal) - 5

    def current(path, name, override=False):
        # The same PR event supplies the action and updated time to all three
        # workflows. Re-running an older workflow does not update this marker.
        prefix = f"{name} | {epoch} | "
        candidates = [r for r in runs if timestamp(r) >= since and (
            r.get("display_title", "").startswith(prefix)
            or (override and r.get("display_title") == FORCE_RUN
                and r["id"] > signal["id"] and timestamp(r) >= timestamp(signal)))]
        return newest(candidates, path)

    image = current(IMAGE, "image", override=True)
    if not image or image["status"] != "completed":
        return "pending", "missing current image result"
    jobs = completed_jobs(api, image, sha)

    def succeeded(names):
        return all(jobs.get(name, {}).get("conclusion") == "success" for name in names)

    if succeeded(FULL_JOBS | {"scope"}):
        return "passing", "full image passed"
    mode = scope(api, number, sha, repo)
    if (mode == FULL or image["display_title"] == FORCE_RUN
            or not belongs(image, number, sha, repo) or not succeeded({"scope"})):
        return "failed", "missing successful required image jobs"
    if mode == ROOTFS and not succeeded({ROOTFS_JOB}):
        return "failed", "missing successful rootfs build"
    if mode == NONE and jobs.get(ROOTFS_JOB, {}).get("conclusion") != "skipped":
        return "failed", "missing explicit image skip"
    if not all(jobs.get(name, {}).get("conclusion") == "skipped"
               for name in ("smoke", "battery-secureboot")):
        return "failed", "missing explicit boot-leg skip"
    bases = {p["base"]["sha"] for p in image["pull_requests"] if p["number"] == number}
    if len(bases) != 1:
        return "failed", "image run has an ambiguous base revision"
    return golden_state(api, current(E2E, "e2e"), number, sha, repo, bases.pop())


def main():
    env = os.environ
    mode = FULL
    try:
        repo, sha, base = env["GITHUB_REPOSITORY"], env["HEAD_SHA"], env["BASE_SHA"]
        number = int(env["PR"])

        def api(path):
            return read_api(repo, env["GH_TOKEN"], path)

        mode = scope(api, number, sha, repo, base)
        if mode != FULL:
            if wait_for_golden(api, number, sha, repo, base, env["READY_EPOCH"]):
                # A label, new head or path change during the wait defeats the exemption.
                mode = scope(api, number, sha, repo, base)
            else:
                mode = FULL
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("::warning::Could not verify image exemption evidence. Running the full image tests.")
        mode = FULL
    print(f"mode={mode}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
