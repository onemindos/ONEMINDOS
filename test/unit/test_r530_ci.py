# SPDX-License-Identifier: Apache-2.0
"""Image and battery routing keeps forks and production signing on hosted runners."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

from test_ci_hosted_to_droplets import EVERY_VAR_ON, HOSTED, R530, evaluate

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
CI = ROOT / "deploy" / "ci"


class R530Runner(unittest.TestCase):
    def test_lint_and_unit_extend_timeout_only_on_the_r530_route(self):
        ci = yaml.safe_load((WORKFLOWS / "ci.yml").read_text())["jobs"]
        cases = [
            ("push", {"variables": EVERY_VAR_ON}, R530),
            ("merge_group", {"variables": EVERY_VAR_ON, "ref": "refs/heads/gh-readonly-queue/main/train"}, R530),
            ("pull_request", {"variables": EVERY_VAR_ON}, R530),
            ("pull_request", {"variables": EVERY_VAR_ON, "docs_only": "false"}, R530),
            ("pull_request", {"variables": EVERY_VAR_ON, "docs_only": "true"}, HOSTED),
            ("pull_request", {"variables": EVERY_VAR_ON, "fork": True}, HOSTED),
            ("pull_request", {"variables": EVERY_VAR_ON, "sha": "b" * 40}, HOSTED),
            ("push", {"variables": {**EVERY_VAR_ON, "R530_RUNNER": "off"}}, HOSTED),
        ]
        for name in ("lint", "unit"):
            job = ci[name]
            for event, context, runner in cases:
                with self.subTest(job=name, event=event, context=context):
                    self.assertEqual(evaluate(job["runs-on"], event, **context), runner)
                    self.assertEqual(evaluate(job["timeout-minutes"], event, **context), 30 if runner == R530 else 15)

    def test_full_ci_provisioning_checks_guest_sudo_before_starting_the_runner_service(self):
        setup = (CI / "setup-r530-runner.sh").read_text()
        self.assertIn("--full-ci) full_ci=true", setup)
        self.assertIn('if "$full_ci"; then\n    packages+=(sudo)', setup)
        check = ('if "$full_ci"; then\n'
                 '    if ! sudo_uid=$(runuser -u "$runner_user" -- sudo -k -n -- /usr/bin/id -u)'
                 ' || [[ "$sudo_uid" != 0 ]]; then')
        self.assertIn(check, setup)
        check_body = setup.split(check, 1)[1].split("\nfi", 1)[0]
        self.assertIn("exit 1", check_body)
        subprocess.run(["bash", "-n", str(CI / "setup-r530-runner.sh")], check=True)
        for action in ('./svc.sh install', 'systemctl try-restart "$service"', 'systemctl enable --now "$service"'):
            self.assertLess(setup.index(check), setup.index(action), action)

    def test_x86_routes_to_the_r530_pool_and_arm_stays_hosted(self):
        image = yaml.safe_load((WORKFLOWS / "image.yml").read_text())["jobs"]
        battery = yaml.safe_load((WORKFLOWS / "battery.yml").read_text())["jobs"]["battery"]
        # R530 CAP (image.yml): smoke and dataenc ask for the tank-pool runners; battery.yml for the legs image.yml
        # hands a build-once input; the rest keep the plain R530 label.
        tank = {"smoke", "dataenc"}
        for name, job in [(name, image[name]) for name in ("scope", "image", "smoke", "dataenc", "installer")] + [
                ("battery", battery)]:
            on = job["runs-on"]
            self.assertIn('"self-hosted","onemind-r530' + ('-tank"' if name in tank else '"'), on)   # the R530 pool
            if name == "battery":
                self.assertIn('"self-hosted","onemind-r530-tank"', on)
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
