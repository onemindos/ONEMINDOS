# SPDX-License-Identifier: Apache-2.0

from pathlib import Path
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "deploy" / "compose"
SERVICE = ROOT / "deploy" / "systemd" / "onemind-gateway.service"


class DeploymentApprovalExecutor(unittest.TestCase):
    def appliance_gateway(self):
        return yaml.safe_load((COMPOSE / "compose.appliance.yaml").read_text())["services"]["gateway"]

    def test_appliance_mounts_and_requires_a_scoped_cluster_configuration(self):
        dev = yaml.safe_load((COMPOSE / "compose.yaml").read_text())
        appliance = yaml.safe_load((COMPOSE / "compose.appliance.yaml").read_text())
        self.assertNotEqual(dev["name"], appliance["name"])
        overlay = self.appliance_gateway()
        self.assertEqual(overlay["environment"]["ONEMIND_EXECUTOR"], "kubernetes")
        self.assertEqual(overlay["environment"]["ONEMIND_ALLOW_UNSCANNED"], "0")
        kubeconfig = overlay["volumes"][0]
        self.assertEqual(kubeconfig["target"], overlay["environment"]["KUBECONFIG"])
        self.assertTrue(kubeconfig["read_only"])
        self.assertFalse(kubeconfig["bind"]["create_host_path"])
        self.assertTrue(kubeconfig["source"].startswith("${ONEMIND_COMPOSE_KUBECONFIG:?"))

    def test_container_gateway_starts_without_a_cluster_gate(self):
        # Gate review #1458: the permission check lives in the Kubernetes executor, so the gateway
        # (Stop, sign-in, the dashboard) starts when k3s is down. The overlay keeps the image's
        # own entrypoint and does not wrap it in a kubectl check.
        overlay = self.appliance_gateway()
        self.assertNotIn("entrypoint", overlay)
        self.assertNotIn("command", overlay)
        self.assertNotIn("kubectl", yaml.safe_dump(overlay))

    def test_gateway_unit_starts_without_the_cluster_and_keeps_the_service_account(self):
        unit = SERVICE.read_text()
        self.assertIn("User=onemind", unit)
        self.assertIn("EnvironmentFile=/etc/onemind/gateway.env", unit)
        directives = [line for line in unit.splitlines() if not line.lstrip().startswith("#")]
        self.assertFalse([d for d in directives if d.startswith("ExecStartPre=")],
                         "an ExecStartPre gate stops Stop, sign-in and the dashboard when k3s is down")
        self.assertFalse([d for d in directives if "kubectl" in d])
        self.assertIn("ExecStart=/opt/onemind/venv/bin/python -m onemind_core", unit)

    def test_the_executor_runs_the_same_scoped_check_before_actions(self):
        source = (ROOT / "core" / "onemind_core" / "executors.py").read_text()
        self.assertIn('ACCESS_CHECK = ("--request-timeout=5s", "auth", "can-i", "create", "namespaces", "--quiet")', source)
        self.assertIn("check_access=True", source)

if __name__ == "__main__":
    unittest.main()
