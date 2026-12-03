# SPDX-License-Identifier: Apache-2.0
"""Is a GitHub Environment restricted to deployments from `main` only? (second review V-1611-4)

The RAUC signing secrets live in the Environment `rauc-signing` (rv8 F3), and "main only" is a repository
setting, not code: the first workflow run that names an Environment creates it with NO branch policy, so any
branch could read its secrets. security-nightly.yml runs this before any step that reads a signing secret; a
non-zero exit means those steps are skipped and publishing is refused.

  python3 -I os/update/check-env-policy.py <environment> [--branch main]

Reads GITHUB_REPOSITORY, GITHUB_API_URL (default https://api.github.com) and GH_TOKEN or GITHUB_TOKEN (the
job's token; the job needs `actions: read`). Exit 0: only <branch> may deploy. Exit 1: anything else (no
Environment, no policy, protected branches instead of a named branch, another branch or a pattern listed,
or a tag rule). Exit 2: the API could not be read, which counts as not restricted.

The fix is in the repository settings (os/update/CEREMONY.md, online handoff step 2): Settings > Environments >
<environment> > Deployment branches and tags > Selected branches and tags > the branch rule `main`, nothing else.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def verdict(env: dict | None, policies: dict | None, branch: str = "main") -> tuple[bool, str]:
    """(ok, why) for GET /repos/{repo}/environments/{name} and its /deployment-branch-policies answer."""
    if env is None:
        return False, "the environment does not exist yet (the first run that names it creates it with no branch policy)"
    pol = env.get("deployment_branch_policy")
    if not pol:
        return False, "the environment has no deployment branch policy: every branch can deploy to it"
    if pol.get("protected_branches"):
        return False, "the environment allows every protected branch; it must name the one branch '%s'" % branch
    if not pol.get("custom_branch_policies"):
        return False, "the environment's branch policy is neither protected branches nor named branches"
    rules = (policies or {}).get("branch_policies")
    if not isinstance(rules, list):
        return False, "the environment's named branch rules could not be read"
    seen = sorted((str(r.get("type", "branch")), str(r.get("name", ""))) for r in rules if isinstance(r, dict))
    if seen != [("branch", branch)] or len(rules) != 1:
        return False, "the environment's deployment rules are %s; they must be exactly the branch '%s'" % (
            ", ".join(f"{t} '{n}'" for t, n in seen) or "empty", branch)
    return True, "only the branch '%s' may deploy" % branch


def _get(url: str, token: str):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "Authorization": f"Bearer {token}",
                                               "X-GitHub-Api-Version": "2022-11-28",
                                               "User-Agent": "onemind-check-env-policy"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("environment")
    ap.add_argument("--branch", default="main")
    a = ap.parse_args(argv)
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    if not repo or not token:
        print(f"::error::{a.environment}: cannot check its branch policy (GITHUB_REPOSITORY and a token are needed)")
        return 2
    base = f"{api}/repos/{repo}/environments/{urllib.parse.quote(a.environment, safe='')}"
    try:
        env = _get(base, token)
        pols = _get(base + "/deployment-branch-policies?per_page=100", token) if env else None
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f"::error::{a.environment}: cannot read its branch policy ({e.__class__.__name__}); counted as not restricted")
        return 2
    ok, why = verdict(env, pols, a.branch)
    if ok:
        print(f"{a.environment}: {why}")
        return 0
    print(f"::error::{a.environment}: {why}. Signing secrets are not read and nothing is published until it is fixed: "
          f"Settings > Environments > {a.environment} > Deployment branches and tags > Selected branches and tags > "
          f"the branch rule '{a.branch}' only (os/update/CEREMONY.md, online handoff step 2)")
    return 1


if __name__ == "__main__":
    sys.exit(main())
