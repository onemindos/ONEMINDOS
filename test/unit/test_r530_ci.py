# SPDX-License-Identifier: Apache-2.0
"""The public repo must never route PR code or production signing to the lab runner."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
CI = ROOT / "deploy" / "ci"


class R530Runner(unittest.TestCase):
    def test_x86_main_routes_to_opt_in_label_and_arm_stays_hosted(self):
        image = yaml.safe_load((WORKFLOWS / "image.yml").read_text())["jobs"]
        battery = yaml.safe_load((WORKFLOWS / "battery.yml").read_text())["jobs"]["battery"]
        self.assertEqual(image["scope"]["runs-on"], "ubuntu-24.04")
        for job in [image[name] for name in ("image", "smoke", "dataenc", "cloud", "installer")] + [battery]:
            on = job["runs-on"]
            self.assertIn('"self-hosted","r530-kvm"', on)
            self.assertIn("vars.KVM_RUNNER == 'r530'", on)
            self.assertIn("github.ref == 'refs/heads/main'", on)
            self.assertIn("github.repository == 'onemindos/ONEMINDOS'", on)
            self.assertIn('"push","schedule","workflow_dispatch"', on)
            self.assertNotIn("pull_request", on)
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
