#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Is a GitHub Environment main-only? Run in CI before any of its secrets is read (Lane S part S-CD, D-019).

  check-env-policy.py --env secureboot-signing --branch main --repo OWNER/REPO --ref "$GITHUB_REF"
                      [--env-json F --policies-json F]     (saved API answers instead of `gh api`, for tests)

Why: GitHub creates an environment the first time a workflow names it, with NO deployment rules. If someone later puts
the Secure Boot db key into such an environment, every branch (and every PR branch pushed to this repo) could read it
and sign kernels that every OneMind box trusts. So a job that reads the key first proves, from GitHub's own answer:
  1. the run is on refs/heads/<branch>;
  2. the environment has a deployment branch policy (not "any branch"), of the "selected branches" kind (not
     "protected branches", which takes in every protected branch);
  3. that policy lists exactly one rule: the branch <branch>, by name (no pattern, no tag rule).
Anything else, including an API error, is refused (exit 1). Needs a token that may read the environment
(GH_TOKEN = github.token with `actions: read`; UNVERIFIED that this permission alone is enough).
"""
import argparse
import json
import subprocess
import sys


def refuse(msg):
    sys.exit(f"REFUSED: {msg}")


def api(path):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode:
        refuse(f"could not read {path} from GitHub ({r.stderr.strip()[:200]}); not reading any secret")
    return json.loads(r.stdout)


def load(path):
    with open(path) as f:
        return json.load(f)


def check(env_name, branch, ref, env, policies):
    if ref != f"refs/heads/{branch}":
        refuse(f"this run is on {ref!r}; {env_name} secrets are read on refs/heads/{branch} only")
    if env.get("name") != env_name:
        refuse(f"GitHub answered for environment {env.get('name')!r}, not {env_name!r}")
    pol = env.get("deployment_branch_policy")
    if not pol:
        refuse(f"environment {env_name} has no deployment branch policy: every branch may deploy to it")
    if pol.get("protected_branches") is not False or pol.get("custom_branch_policies") is not True:
        refuse(f"environment {env_name} must use 'selected branches and tags' with only {branch}, not {pol}")
    rules = policies.get("branch_policies")
    if not isinstance(rules, list):
        refuse(f"no branch policy list for {env_name}")
    found = [(r.get("name"), r.get("type", "branch")) for r in rules]
    if found != [(branch, "branch")]:
        refuse(f"environment {env_name} must allow exactly the branch {branch}, it allows {found}")
    return f"ok: environment {env_name} deploys from {branch} only, and this run is on {branch}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", required=True)
    ap.add_argument("--branch", default="main")
    ap.add_argument("--ref", required=True)
    ap.add_argument("--repo")
    ap.add_argument("--env-json")
    ap.add_argument("--policies-json")
    a = ap.parse_args(argv)
    if a.env_json and a.policies_json:
        env, policies = load(a.env_json), load(a.policies_json)
    elif a.repo:
        base = f"repos/{a.repo}/environments/{a.env}"
        env, policies = api(base), api(f"{base}/deployment-branch-policies")
    else:
        refuse("give --repo (ask GitHub) or both --env-json and --policies-json")
    print(check(a.env, a.branch, a.ref, env, policies))


if __name__ == "__main__":
    main()
