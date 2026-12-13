#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""F74 guest-side check. Print only authorization decisions and Care verdicts."""

import json
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.request


NAMESPACE = "care-f74"
NAME = "probe-image-inventory"
IDENTITY = "system:serviceaccount:onemind-system:onemind-gateway"
KUBECTL = ["k3s", "kubectl", "--kubeconfig=/run/k3s/k3s.yaml", "--request-timeout=12s"]
CHECKS = ("probe", "ownership", "image")


def kube(*args):
    return subprocess.run([*KUBECTL, *args], capture_output=True, text=True, timeout=15)


def can_i(verb, resource, *args):
    result = kube("auth", "can-i", verb, resource, *args, f"--as={IDENTITY}", "--all-namespaces")
    return {(0, "yes"): "yes", (1, "no"): "no"}.get((result.returncode, result.stdout.strip()), "error")


def report():
    facts = {"auth": {}, "checks": {}}
    auth = facts["auth"]
    created = False
    try:
        created = kube("create", "namespace", NAMESPACE).returncode == 0
        facts["fixture"] = created and kube("create", "deployment", NAME, "-n", NAMESPACE,
                                            "--replicas=0", "--image=busybox:latest").returncode == 0
        resources = ("pods", "persistentvolumeclaims", "deployments.apps", "statefulsets.apps",
                     "daemonsets.apps", "replicasets.apps", "jobs.batch", "cronjobs.batch")
        for resource in resources:
            auth[f"list {resource}"] = can_i("list", resource)
        auth["list secrets"] = can_i("list", "secrets")
        auth["get pods/log"] = can_i("get", "pods", "--subresource=log")
        auth["patch deployments.apps"] = can_i("patch", "deployments.apps")
        since = f"@{int(time.time())}"
        credential = Path("/run/onemind/owner-token").read_text().strip()
        req = urllib.request.Request("http://127.0.0.1:8080/v1/care/checkup",
                                     headers={"Authorization": "Bearer " + credential})
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                facts["http"] = response.status
                facts["checks"] = {
                    row["id"]: [row["state"], f"{NAMESPACE}/{NAME}" in row["detail"]]
                    for row in json.load(response) if row["id"] in CHECKS
                }
        except urllib.error.HTTPError as exc:
            facts["http"] = exc.code
        journal = subprocess.run(
            ["journalctl", "-b", "-u", "onemind-gateway", "--since", since, "--no-pager", "-o", "cat"],
            capture_output=True, text=True, timeout=15,
        )
        if journal.returncode == 0:
            facts["inventory_warnings"] = journal.stdout.count("Care source workload inventory unavailable")
        auth_ok = all(auth[f"list {resource}"] == "yes" for resource in resources) and all(
            auth[key] == "no" for key in ("list secrets", "get pods/log", "patch deployments.apps")
        )
        facts["passed"] = (facts["fixture"] and auth_ok and facts["http"] == 200
                           and facts["checks"] == dict.fromkeys(CHECKS, ["finding", True])
                           and facts.get("inventory_warnings") == 0)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        facts["error"] = type(exc).__name__
    finally:
        if created:
            facts["cleaned"] = kube("delete", "namespace", NAMESPACE, "--wait=false").returncode == 0
    return facts


if __name__ == "__main__":
    print("F74_JSON=" + json.dumps(report()), flush=True)
