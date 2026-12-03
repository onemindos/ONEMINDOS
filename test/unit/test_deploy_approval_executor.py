# SPDX-License-Identifier: Apache-2.0

from pathlib import Path
import os
import subprocess
import tempfile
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

    def test_container_starts_gateway_only_after_the_kubernetes_permission_check(self):
        with tempfile.TemporaryDirectory() as path:
            bin_dir = Path(path)
            kubectl = bin_dir / "kubectl"
            launcher = bin_dir / "python"
            kubectl.write_text('#!/bin/sh\n[ "$*" = "--request-timeout=5s auth can-i create namespaces --quiet" ] && exit "$CHECK_RESULT"\n')
            launcher.write_text('#!/bin/sh\n[ "$*" = "-m onemind_core" ] && echo started\n')
            for executable in (kubectl, launcher):
                executable.chmod(0o700)
            for code, expected in (("0", "started"), ("1", "")):
                result = subprocess.run(
                    self.appliance_gateway()["entrypoint"],
                    env={**os.environ, "PATH": str(bin_dir), "CHECK_RESULT": code},
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, int(code))
                self.assertEqual(result.stdout.strip(), expected)

    def test_installer_checks_the_same_scope_under_the_gateway_service_account(self):
        unit = SERVICE.read_text()
        self.assertIn("User=onemind", unit)
        self.assertIn("EnvironmentFile=/etc/onemind/gateway.env", unit)
        self.assertIn("ExecStartPre=/opt/onemind/bin/kubectl --request-timeout=5s auth can-i create namespaces --quiet", unit)


if __name__ == "__main__":
    unittest.main()
