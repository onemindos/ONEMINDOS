# SPDX-License-Identifier: Apache-2.0
"""Image and battery routing keeps forks and production signing on hosted runners."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

from test_ci_hosted_to_droplets import EVERY_VAR_ON, HOSTED, evaluate

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
CI = ROOT / "deploy" / "ci"


class R530Runner(unittest.TestCase):
    def test_x86_routes_to_the_r530_pool_and_arm_stays_hosted(self):
        image = yaml.safe_load((WORKFLOWS / "image.yml").read_text())["jobs"]
        battery = yaml.safe_load((WORKFLOWS / "battery.yml").read_text())["jobs"]["battery"]
        for job in [image[name] for name in ("scope", "image", "smoke", "dataenc", "cloud", "installer")] + [battery]:
            on = job["runs-on"]
            self.assertIn('"self-hosted","onemind-r530"', on)   # the dedicated R530 pool
            self.assertNotIn("r530-kvm", on)
            self.assertIn("vars.R530_RUNNER == 'on'", on)
            self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", on)  # no fork PRs
            for step in job["steps"]:
                if step.get("name") == "Free disk space":
                    self.assertEqual(step["if"], "runner.environment == 'github-hosted'")
        self.assertIn("matrix.runner == 'ubuntu-24.04'", image["image"]["runs-on"])
        self.assertIn("github.workflow != 'security-nightly'", battery["runs-on"])
        self.assertEqual(evaluate(battery["runs-on"], "schedule", variables=EVERY_VAR_ON,
                                  inputs={"runner": "ubuntu-24.04-arm"}), "ubuntu-24.04-arm")

    def test_reusable_battery_caller_can_only_choose_a_hosted_fallback(self):
        battery = yaml.safe_load((WORKFLOWS / "battery.yml").read_text())["jobs"]["battery"]
        for label in ("self-hosted", "onemind-r530", "ubuntu-24.04"):
            self.assertEqual(evaluate(battery["runs-on"], "pull_request", fork=True, variables=EVERY_VAR_ON,
                                      inputs={"runner": label}), HOSTED)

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
