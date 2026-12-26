#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""WO-145: classify a complete PR diff and verify its image and golden-path jobs."""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime

FULL, PAYLOAD_MODE, ROOTFS, NONE = "full", "payload", "rootfs", "none"
FORCE = "image:full"
IMAGE = ".github/workflows/image.yml"
E2E = ".github/workflows/e2e.yml"
SIGNAL = ".github/workflows/gate-signal.yml"
IRRELEVANT_LABEL = "image: unrelated label"
FORCE_RUN = "image: force full"
READY_PREFIX = "gate-signal: ready | "
# What the image carries but does not boot or update with: the gateway, dashboard, design system, app
# catalogue and the SDK sources the image copies (schemas and policy for the gateway, TypeScript for the
# dashboard, Go for onemindd; a Go compile break is caught by ci-onemindd on every PR anyway).
# The containerized printing test also runs in the smoke job.
PAYLOAD = ("core/", "dashboard/", "ui/src/", "apps/", "sdk/", "test/printing/")
# Inside the payload folders but part of how the image is built or what the cloud tests prove:
# - the gateway's Python dependencies are resolved per architecture in the image build (only the arm64
#   builds catch a dependency with no arm64 wheel);
# - serve.py, netconf.py and the onboarding router decide that the setup wizard answers only locally
#   (cloud test C5, a security check).
PAYLOAD_EXCEPTIONS = {
    "core/pyproject.toml", "core/uv.lock",
    "core/onemind_core/serve.py", "core/onemind_core/netconf.py", "core/onemind_core/routers/onboarding.py",
}
OS_PREFIXES = ("os/", "test/qemu/", "cmd/", "internal/", "brand/")
OS_FILES = {
    "go.mod", "go.sum", ".dockerignore", "Makefile",
    ".github/workflows/image.yml", ".github/workflows/battery.yml", "scripts/ci-image-scope.py",
}
# Under os/ but read by nothing in the image build, the smoke or the battery (founder, 2026-12-05): the update and
# ceremony guides at the top of os/update/, the ceremony records, the update tools' unit tests and the ceremony
# rehearsal stand-ins (scripts/ceremony-guide.py only). image.yml's pull_request `paths:` leaves out the same
# patterns with `!`, so a PR with only these files starts no image run; with other files they count as neither OS
# nor payload. GitHub glob rules: `*` stops at `/`, `**` does not.
NOT_IMAGE = ("os/update/*.md", "os/update/ceremony-records/**", "os/update/tests/**", "os/update/rehearsal-standins.py")
# The PR files API returns at most 3000 files; a list that long may be cut, so assume the OS changed.
API_CAP = 3000


def glob_re(pattern: str) -> re.Pattern[str]:
    """A GitHub Actions path filter glob as a regex: `**` crosses folders, `*` and `?` do not."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


_NOT_IMAGE_RES = tuple(glob_re(p) for p in NOT_IMAGE)


def not_image(path: str) -> bool:
    """A file under os/ that nothing in the image build, smoke or battery reads."""
    return any(r.match(path) for r in _NOT_IMAGE_RES)


def needs_full_image(files: list[str]) -> bool:
    """True unless every file is payload or outside what the image is built from."""
    files = [f.strip() for f in files if f.strip()]
    if not files or len(files) >= API_CAP:
        return True
    return any(is_os(f) for f in files)


def is_os(path: str) -> bool:
    """A path that changes how the image is built, boots or updates (or what the cloud tests prove)."""
    if path in PAYLOAD_EXCEPTIONS or path in OS_FILES:
        return True
    if not_image(path):
        return False
    if path.startswith(PAYLOAD):
        return False
    return path.startswith(OS_PREFIXES)


# These groups did not start image.yml under the previous path filter.
NO_IMAGE = ("docs/", "changes/", "site/", "mobile/", "sync-core/", "desktop/", "desktop-mac/",
            ".github/", "scripts/", "test/", "tests/", "research/", "research-output/", "context/", "ui/",
            "deploy/", "lab-kits/", "tips/", "tools/")
NO_IMAGE_FILES = {"AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", "README.md", "CHANGELOG.md",
                  ".gitleaksignore", ".gitleaks.toml", ".gitattributes", ".gitignore", "BUILD-EFFORT-LEDGER.md",
                  "DESIGN.md", "LICENSE", "RESEARCH-MISSION.md", "RESEARCH-MISSION-02-ONE-MIND-FABRIC.md",
                  "SECURITY.md", "mkdocs.yml", "renovate.json", "requirements-dev.txt"}
IMAGE_TRIGGER = ("os/", "test/qemu/", "test/printing/", "cmd/", "internal/", "core/", "dashboard/", "ui/src/", "apps/")
IMAGE_TRIGGER_FILES = {"go.mod", "go.sum", ".dockerignore", "Makefile", IMAGE, ".github/workflows/battery.yml"}
# Keep startup, global styles and components shared with the own-screen sign-in
# and shell at the former smoke level. Only leaf dashboard and UI changes can skip.
PROTECTED_PREFIXES = (
    "dashboard/src/shell/", "dashboard/src/api/", "dashboard/src/data/", "dashboard/src/lib/",
    "dashboard/src/i18n/", "dashboard/src/screens/", "dashboard/src/components/",
    "dashboard/src/assets/", "dashboard/src/files/", "dashboard/src/pages/map/",
    "dashboard/src/pages/Account", "dashboard/src/pages/SignIn", "dashboard/src/pages/FirstRun",
    "dashboard/src/pages/Identity", "dashboard/src/pages/Recover", "dashboard/src/pages/Password",
    "dashboard/src/pages/Verification", "dashboard/src/pages/TrustThisBox",
    "dashboard/src/pages/Settings", "dashboard/src/pages/Home", "dashboard/src/pages/SimpleHome",
    "dashboard/src/pages/AgentStop", "dashboard/src/pages/Stop", "dashboard/src/pages/AppRoute",
    "dashboard/src/pages/AccessGrants", "dashboard/src/pages/Login", "dashboard/src/pages/Onboarding",
    "ui/src/shell/", "ui/src/components/", "ui/src/cards/", "ui/src/styles/", "ui/src/tokens/", "ui/src/icons/",
    "ui/src/lib/", "ui/src/customize/", "ui/src/home/", "ui/src/motion/", "ui/src/store/",
    "ui/src/settings/", "ui/src/secrets/", "ui/src/network/", "ui/src/backups/",
)
PROTECTED_FILES = {"dashboard/src/main.tsx", "dashboard/src/App.tsx", "dashboard/src/session.tsx",
                   "dashboard/src/pwa.ts", "dashboard/src/brand.generated.ts", "dashboard/src/pages/parts.tsx",
                   "dashboard/src/apps/registry.ts", "dashboard/src/apps/weather/MenuBarWeather.tsx",
                   "dashboard/src/pages/records.ts", "dashboard/src/pages/KioskCard.tsx",
                   "dashboard/src/pages/DisplayCard.tsx", "dashboard/src/apps/weather/MenuBarWeather.test.tsx",
                   "dashboard/src/pages/KioskCard.test.tsx", "dashboard/src/pages/DisplayCard.test.tsx", "ui/src/index.ts"}


def starts_image(path):
    return not not_image(path) and (path.startswith(IMAGE_TRIGGER) or path in IMAGE_TRIGGER_FILES)


def known_path(path):
    return (starts_image(path) or not_image(path) or path.startswith(NO_IMAGE + PAYLOAD + OS_PREFIXES)
            or path in NO_IMAGE_FILES | OS_FILES)


def rootfs_only(path):
    return (path.startswith(("dashboard/src/", "ui/src/"))
            and not path.startswith(PROTECTED_PREFIXES) and path not in PROTECTED_FILES
            and not path.endswith((".css", ".json")))


FULL_JOBS = {
    "build-once (rootfs)", "Fixtures", "GRUB-route fixtures for the boot menu lock",
    "Secure Boot test image", "installer", "image (x86_64-efi, ubuntu-24.04)", "smoke",
    "battery-secureboot",
    *(f"smoke-leg ({leg})" for leg in ("firstboot", "rollback", "powercut", "bootlock")),
    *(f"battery-leg ({leg}) / battery" for leg in ("boot", "tests", "datafail")),
    *(f"battery-leg (secureboot, {shard}/3) / battery" for shard in (1, 2, 3)),
}
ROOTFS_JOB = "build-once (rootfs)"


PAYLOAD_JOBS = {"scope", ROOTFS_JOB, "Fixtures", "GRUB-route fixtures for the boot menu lock", "smoke",
                *(f"smoke-leg ({leg})" for leg in ("firstboot", "rollback", "powercut", "bootlock"))}


def classify(files: list[dict], count: int, labels: list[str]) -> str:
    if not 0 < count < API_CAP or len(files) != count or FORCE in labels:
        return FULL
    paths = []
    seen = set()
    allow_new_skip = True
    for entry in files:
        name = entry["filename"]
        status = entry["status"]
        previous = entry.get("previous_filename")
        if (not name or name in seen or status not in {"added", "modified", "removed", "renamed"}
                or (status == "renamed") != bool(previous)):
            return FULL
        seen.add(name)
        paths.append(name)
        if previous:
            paths.append(previous)
        if status in {"renamed", "removed"}:
            allow_new_skip = False
    if any(not known_path(path) for path in paths):
        return FULL
    if not any(map(starts_image, paths)):
        return NONE
    if needs_full_image(paths):
        return FULL
    # Only documentation and the December 5 exclusions may accompany new skips.
    payload = [path for path in paths if path.startswith(PAYLOAD)]
    if allow_new_skip and payload and all(
            rootfs_only(path) or not_image(path) or path.startswith(("docs/", "changes/", "tests/", "ui/test/", "ui/demo/")) for path in paths):
        return ROOTFS
    return PAYLOAD_MODE


# Scratch trial only: the files of the change under trial do not count.
TRIAL_IGNORES = {
    ".github/workflows/e2e.yml",
    ".github/workflows/gate-judge.yml",
    ".github/workflows/gate-signal.yml",
    ".github/workflows/gate.yml",
    ".github/workflows/image.yml",
    "changes/wo-145-image-tests-for-system-changes.md",
    "scripts/ci-gate.py",
    "scripts/ci-image-scope.py",
    "scripts/gate-judge.py",
    "test/qemu/smoke_legs.py",
    "test/unit/test_ci_battery_legs.py",
    "test/unit/test_ci_gate.py",
    "test/unit/test_ci_image_scope.py",
    "test/unit/test_gate_judge.py",
    "test/unit/test_image_one_run_on_main.py",
    "test/unit/test_image_trigger_paths.py",
    "test/unit/test_smoke_legs.py",
}


def read_api(repo, token, path):
    request = urllib.request.Request(f"https://api.github.com/repos/{repo}/{path}", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "onemind-ci-image-scope",
    })
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def identity(pr):
    """What decides the scope. The repository's own fields in head and base change with every push to any branch."""
    return (pr["state"], pr["draft"], pr["head"]["sha"], pr["head"]["repo"]["full_name"], pr["base"]["ref"],
            pr["base"]["sha"], pr["changed_files"], FORCE in [label["name"] for label in pr["labels"]])


def scope(api, number, sha, repo, base_sha=None):
    """Bind the file list to the current open, ready, same-repository PR."""
    path = f"pulls/{int(number)}"
    pr = api(path)
    if (pr["state"] != "open" or pr["draft"] is not False or pr["head"]["sha"] != sha
            or pr["base"]["ref"] != "main"
            or pr["base"]["repo"]["full_name"] != repo
            or (base_sha and pr["base"]["sha"] != base_sha)):
        return FULL
    labels = [label["name"] for label in pr["labels"]]
    count = pr["changed_files"]
    if not 0 < count < API_CAP or FORCE in labels:
        return FULL
    files = []
    for offset in range(0, count, 100):
        files.extend(api(f"{path}/files?per_page=100&page={offset // 100 + 1}"))
    if len(files) != count:
        return FULL
    # The API does not accept a head SHA on the files endpoint. Refuse a moving PR.
    current = api(path)
    if identity(current) != identity(pr):
        return FULL
    files = [entry for entry in files if entry["filename"] not in TRIAL_IGNORES]  # scratch trial only
    count = len(files)
    mode = classify(files, count, labels)
    if mode == ROOTFS and pr["head"]["repo"]["full_name"] != repo:
        return PAYLOAD_MODE
    return mode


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
    if title == "gate-signal: ready" and not any(
            r.get("display_title", "").startswith(("image | ", "e2e | "))
            or r.get("display_title") == FORCE_RUN for r in runs):
        # The caller still applies the former workflow verdict and readiness window.
        return "passing", "legacy ready signal uses the previous checks"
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

    mode = scope(api, number, sha, repo)
    image = current(IMAGE, "image", override=True)
    if mode == NONE and image is None:
        return "passing", "no image work required"
    if not image or image["status"] != "completed":
        return "pending", "missing current image result"
    jobs = completed_jobs(api, image, sha)

    def succeeded(names):
        return all(jobs.get(name, {}).get("conclusion") == "success" for name in names)

    if succeeded(FULL_JOBS | {"scope"}):
        return "passing", "full image passed"
    if image["display_title"] == FORCE_RUN or not succeeded({"scope"}):
        return "failed", "missing successful required image jobs"
    if mode in {NONE, PAYLOAD_MODE, ROOTFS} and succeeded(PAYLOAD_JOBS):
        return "passing", "existing payload smoke passed"
    if mode == NONE:
        if all(jobs.get(name, {}).get("conclusion") == "skipped" for name in (ROOTFS_JOB, "smoke")):
            return "passing", "no image work required"
        return "failed", "missing explicit image skip"
    if mode != ROOTFS or not belongs(image, number, sha, repo):
        return "failed", "missing successful required image jobs"
    if not succeeded({ROOTFS_JOB}):
        return "failed", "missing successful rootfs build"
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
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("::warning::Could not verify image exemption evidence. Running the full image tests.")
        mode = FULL
    print(f"mode={mode}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
