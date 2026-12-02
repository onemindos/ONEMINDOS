# SPDX-License-Identifier: Apache-2.0
"""deploy/install.sh coredns_hub_name: pods resolve hub.onemind.internal (net-2vm N2-8, H-05).

The function runs with a stub k3s that records each kubectl call, so the test checks what the
installer asks of the cluster: apply the coredns-custom ConfigMap, then restart CoreDNS so a new pod
loads the block (its reload plugin did not pick a new *.server file up in a net-2vm run).
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
INSTALL = (ROOT / "deploy/install.sh").read_text()
FUNC = re.search(r"^coredns_hub_name\(\) \{\n.*?^\}\n", INSTALL, re.S | re.M).group(0)

STUB = """#!/bin/sh
# Stub k3s: log the call (the ConfigMap body for apply) and answer as told by STUB_* variables.
echo "$*" >> "$STUB_LOG"
case "$*" in
  "kubectl apply -f -") cat >> "$STUB_LOG"; echo "configmap/coredns-custom created" ;;
  *"get deployment coredns"*) [ "${STUB_NO_DEPLOY:-0}" = 1 ] && exit 1 ;;
  *"rollout status"*) [ "${STUB_STATUS_FAIL:-0}" = 1 ] && exit 1 ;;
esac
exit 0
"""


@unittest.skipUnless(shutil.which("bash"), "bash is needed to run the installer function")
class CorednsHubName(unittest.TestCase):
    def run_func(self, dry_run=0, **stub):
        with tempfile.TemporaryDirectory() as tmp:
            k3s = Path(tmp, "k3s")
            k3s.write_text(STUB)
            k3s.chmod(0o755)
            log = Path(tmp, "calls.log")
            log.touch()
            script = ("set -euo pipefail\n"
                      "warn() { printf 'WARNING: %s\\n' \"$*\" >&2; }\n"
                      "die() { printf 'ERROR: %s\\n' \"$*\" >&2; exit 1; }\n"
                      "step() { printf '[step] %s\\n' \"$*\"; }\n"
                      "plan() { printf '  + %s\\n' \"$*\"; }\n"
                      f"{FUNC}coredns_hub_name\n")
            env = dict(os.environ, BIN=tmp, DRY_RUN=str(dry_run), HUB_MESH_IP="100.64.0.1", STUB_LOG=str(log),
                       **{f"STUB_{k.upper()}": "1" for k, v in stub.items() if v})
            r = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=30)
            return r, log.read_text()

    def test_applies_the_block_then_restarts_coredns_and_waits(self):
        r, calls = self.run_func()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("100.64.0.1 hub.onemind.internal", calls)
        self.assertIn("hub.onemind.internal:53 {", calls)
        order = [line for line in calls.splitlines() if line.startswith("kubectl")]
        self.assertEqual(order, ["kubectl apply -f -",
                                 "kubectl -n kube-system get deployment coredns",
                                 "kubectl -n kube-system rollout restart deployment/coredns",
                                 "kubectl -n kube-system rollout status deployment/coredns --timeout=120s"])
        self.assertNotIn("WARNING", r.stderr)

    def test_no_coredns_deployment_yet_needs_no_restart(self):
        r, calls = self.run_func(no_deploy=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("kubectl apply -f -", calls)
        self.assertNotIn("rollout", calls)

    def test_a_restart_that_does_not_finish_warns_and_names_the_fix(self):
        r, calls = self.run_func(status_fail=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("rollout restart deployment/coredns", calls)
        self.assertIn("WARNING: CoreDNS did not restart", r.stderr)
        self.assertIn("rollout restart deployment/coredns", r.stderr)

    def test_no_mesh_address_refuses_before_touching_cluster_dns(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = ("die() { printf 'ERROR: %s\\n' \"$*\" >&2; exit 1; }\n"
                      f"{FUNC}coredns_hub_name\n")
            env = dict(os.environ, BIN=tmp, DRY_RUN="0")
            env.pop("HUB_MESH_IP", None)
            r = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no hub mesh address", r.stderr)

    def test_dry_run_plans_the_restart_and_calls_nothing(self):
        r, calls = self.run_func(dry_run=1)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("rollout restart deployment/coredns", r.stdout)
        self.assertEqual(calls, "")


if __name__ == "__main__":
    unittest.main()
