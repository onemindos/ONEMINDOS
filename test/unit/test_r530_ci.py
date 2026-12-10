# SPDX-License-Identifier: Apache-2.0
"""The public repo must never route PR code or production signing to the lab runner."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
CI = ROOT / "deploy" / "ci"
STANDING = CI / "r530-runner"


class R530Runner(unittest.TestCase):
    def test_standing_guest_plan_matches_runner_labels_without_disclosing_token(self):
        marker = "test-only-token-value"
        env = {**os.environ, "RUNNER_REG_TOKEN": marker}
        plan = subprocess.run(
            ["bash", "-x", STANDING / "setup.sh", "--plan", "om-r530-proof", "onemind-local"],
            env=env, capture_output=True, text=True, check=True,
        )
        self.assertIn("onemind-r530-om-r530-proof-standing", plan.stdout)
        self.assertIn("Labels onemind-r530,onemind-kvm,onemind-mq\n", plan.stdout)
        for package in ("qemu-guest-agent", "docker.io", "docker-buildx"):
            self.assertIn(package, plan.stdout)
        self.assertNotIn(marker, plan.stdout + plan.stderr)

    def test_standing_guest_plan_rejects_bad_hostname_or_unrestricted_group(self):
        for name, group in (("r530", "onemind-local"), ("om-r530-proof", "DEFAULT")):
            with self.subTest(name=name, group=group):
                result = subprocess.run(
                    ["bash", STANDING / "setup.sh", "--plan", name, group],
                    capture_output=True, text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_standing_service_retains_both_hooks_without_registration_credentials(self):
        unit = (STANDING / "onemind-runner.service").read_text()
        setup = (STANDING / "setup.sh").read_text()
        self.assertIn("User=runner\n", unit)
        self.assertIn("ExecStart=/home/runner/actions-runner/run.sh\n", unit)
        self.assertIn("ACTIONS_RUNNER_HOOK_JOB_STARTED=", unit)
        self.assertIn("ACTIONS_RUNNER_HOOK_JOB_COMPLETED=", unit)
        self.assertIn("ACTIONS_RUNNER_INPUT_TOKEN=$registration_token runuser", setup)
        self.assertNotIn("--token", setup)
        self.assertNotIn("TOKEN", unit)

    def test_x86_routes_to_the_kvm_pool_and_arm_stays_hosted(self):
        image = yaml.safe_load((WORKFLOWS / "image.yml").read_text())["jobs"]
        battery = yaml.safe_load((WORKFLOWS / "battery.yml").read_text())["jobs"]["battery"]
        for job in [image[name] for name in ("scope", "image", "smoke", "dataenc", "cloud", "installer")] + [battery]:
            on = job["runs-on"]
            self.assertIn('"self-hosted","onemind-kvm"', on)   # the pool (R530 VMs and droplets), never one machine
            self.assertNotIn("r530-kvm", on)
            self.assertIn("vars.KVM_RUNNER == 'on'", on)
            self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", on)  # no fork PRs
            for step in job["steps"]:
                if step.get("name") == "Free disk space":
                    self.assertEqual(step["if"], "runner.environment == 'github-hosted'")
        self.assertIn("matrix.runner == 'ubuntu-24.04'", image["image"]["runs-on"])
        self.assertIn("github.workflow != 'security-nightly'", battery["runs-on"])
        self.assertIn("|| inputs.runner", battery["runs-on"])

    def test_cleanup_is_limited_to_its_own_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            workspace = root / "_work" / "ONEMINDOS" / "ONEMINDOS"
            out = workspace / "out"
            other = root / "other" / "out"
            out.mkdir(parents=True)
            other.mkdir(parents=True)
            (out / "result").touch()
            (other / "keep").touch()
            script = str(CI / "r530-job-completed.sh")
            args = ["bash", script]
            # The hook needs only a normal user shell and standard file commands.
            env = {"ONEMIND_RUNNER_ROOT": str(root), "GITHUB_WORKSPACE": str(other.parent), "PATH": "/usr/bin:/bin"}
            subprocess.run(args, env=env, check=True)
            self.assertTrue((other / "keep").exists())
            env["GITHUB_WORKSPACE"] = str(workspace)
            subprocess.run(args, env=env, check=True)
            self.assertFalse(out.exists())
            self.assertTrue((other / "keep").exists())
