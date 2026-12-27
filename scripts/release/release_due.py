#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Is a release of `main` due? Used by .github/workflows/release-on-merge.yml (WO-21;
docs/learning/founder/18-release-channels.md section 11).

  release_due.py --git DIR --main SHA --targets targets.json --runs FILE [--runs FILE ...]

Prints `due=true|false` and `reason=<one sentence>`. It decides only from what it is handed and starts nothing:
  --targets  the security channel's live targets.json (public)
  --runs     GitHub's "list workflow runs" answers for security-nightly.yml and release.yml: every run that is not
             completed, and the runs started by hand for SHA
  --git      a full clone of the repo with its tags
Exit 2 = the last release cannot be established. That is an error, never "due": a guess could publish.
"""
import argparse
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHANNEL = "security"
BOARD = "x86_64-efi"
VERSION = re.compile(r"\d+\.\d+\.\d{14}")       # pick-snapshot.py version
SHA = re.compile(r"[0-9a-f]{40}")
STARTED_BY = "github-actions[bot]"              # the actor of a run started with a job's own token
# What the image is built from. test_release_due.py compares this with the COPY lines of os/rootfs/Containerfile.
IMAGE_DIRS = ("apps/", "brand/", "cmd/", "core/", "dashboard/", "internal/", "os/", "sdk/", "ui/src/")
IMAGE_FILES = ("go.mod", "go.sum", "Makefile", ".dockerignore")

_spec = importlib.util.spec_from_file_location("ci_image_scope", ROOT / "scripts" / "ci-image-scope.py")
_scope = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_scope)


class Unknown(Exception):
    """The state of the last release cannot be read."""


def reaches_image(path):
    return (path in IMAGE_FILES or path.startswith(IMAGE_DIRS)) and not _scope.not_image(path)


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Unknown(f"cannot read {path}: {e}") from e


def newest_version(targets):
    """The highest x86_64-efi version whose bundle the channel lists."""
    try:
        found = [t["custom"]["version"] for name, t in targets["signed"]["targets"].items()
                 if name.endswith(".raucb") and t["custom"]["board"] == BOARD]
        bad = [v for v in found if not VERSION.fullmatch(v)]
    except (KeyError, TypeError, AttributeError) as e:
        raise Unknown(f"the channel's targets.json has an unexpected shape: {e!r}") from e
    if bad:
        raise Unknown(f"the channel lists a malformed version: {bad[0]!r}")
    if not found:
        raise Unknown(f"the channel lists no {BOARD} bundle")
    return max(found, key=lambda v: tuple(map(int, v.split("."))))


def git(repo, *args, ok=(0,)):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode not in ok:
        raise Unknown(f"git {args[0]} failed: {r.stderr.strip()}")
    return r


def released_commit(repo, version, main):
    """The commit of main a release was built from: the parent of its tag's generated commit."""
    prefix = load(ROOT / "os" / "update" / "channel.json")["channels"][CHANNEL]["build_release_tag_prefix"]
    tag = prefix + version
    commits = git(repo, "rev-list", "--parents", "-n", "1", f"refs/tags/{tag}", "--").stdout.split()
    if len(commits) != 2:
        raise Unknown(f"tag {tag} does not have exactly one parent")
    if git(repo, "merge-base", "--is-ancestor", commits[1], main, ok=(0, 1)).returncode:
        raise Unknown(f"{tag} was built from {commits[1]}, which is not in main's history")
    return commits[1]


def changed_files(repo, old, new):
    # Without rename detection a moved file shows under both names, so a move out of the image counts.
    out = git(repo, "diff", "--name-only", "--no-renames", "-z", old, new, "--").stdout
    return [f for f in out.split("\0") if f]


def read_runs(paths):
    """Workflow runs from GitHub's answers, one page or a list of pages per file. Pull request runs do not count."""
    runs = []
    for path in paths:
        data = load(path)
        try:
            for page in data if isinstance(data, list) else [data]:
                runs += [{k: r[k] for k in ("id", "name", "event", "status", "head_sha")}
                         | {"actor": (r["actor"] or {}).get("login")} for r in page["workflow_runs"]]
        except (KeyError, TypeError, AttributeError) as e:
            raise Unknown(f"{path} is not a list of workflow runs: {e!r}") from e
    return [r for r in runs if r["event"] != "pull_request"]


def decide(repo, main, targets, runs):
    """(due, reason). The order of the rules matters: a run in flight is reported before an earlier try."""
    if not SHA.fullmatch(main):
        raise Unknown(f"not a full commit id: {main!r}")
    version = newest_version(targets)
    released = released_commit(repo, version, main)
    if released == main:
        return False, f"main is the commit release {version} was built from."
    count = sum(map(reaches_image, changed_files(repo, released, main)))
    if not count:
        return False, f"nothing that changed since release {version} reaches the image."
    for r in runs:
        if r["status"] != "completed":
            return False, f"{r['name']} run {r['id']} is {r['status']}; look again when it is finished."
    for r in runs:
        if r["event"] == "workflow_dispatch" and r["actor"] == STARTED_BY and r["head_sha"] == main:
            return False, (f"run {r['id']} was already started for commit {main[:9]}. If it failed, a person "
                           "looks at it; a new commit on main is tried again.")
    return True, f"{count} changed file(s) reach the image since release {version}."


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--git", required=True)
    ap.add_argument("--main", required=True)
    ap.add_argument("--targets", required=True)
    ap.add_argument("--runs", required=True, action="append")
    a = ap.parse_args(argv)
    try:
        due, reason = decide(a.git, a.main, load(a.targets), read_runs(a.runs))
    except Unknown as e:
        print(f"::error::cannot tell whether a release is due: {' '.join(str(e).split())}", file=sys.stderr)
        return 2
    print(f"due={'true' if due else 'false'}")
    print(f"reason={reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
