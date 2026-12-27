# SPDX-License-Identifier: Apache-2.0
"""Keep scheduled timestamp renewals in the channel queue and out of the build path."""
import unittest
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
NIGHTLY = yaml.safe_load((WORKFLOWS / "security-nightly.yml").read_text())


class ChannelQueue(unittest.TestCase):
    def test_all_channel_writers_queue_pending_runs(self):
        writers = set()
        for path in WORKFLOWS.iterdir():
            if path.suffix not in {".yml", ".yaml"}:
                continue
            concurrency = yaml.safe_load(path.read_text()).get("concurrency", {})
            # GitHub also accepts a group string without a settings block.
            if isinstance(concurrency, str):
                concurrency = {"group": concurrency}
            if "security-channel" in concurrency.get("group", "").lower():
                writers.add(path.name)
                with self.subTest(workflow=path.name):
                    self.assertEqual(concurrency.get("queue"), "max")
                    self.assertIs(concurrency.get("cancel-in-progress"), False)
        self.assertGreaterEqual(len(writers), 2)

    def test_renewals_only_run_timestamp(self):
        triggers = NIGHTLY.get("on", NIGHTLY.get(True))  # PyYAML treats bare on as True.
        schedules = [entry["cron"] for entry in triggers["schedule"]]
        schedules.remove("23 2 * * *")  # The one daily security build.
        self.assertCountEqual(schedules, ["41 */6 * * *", "11 3,9,15,21 * * *"])

        # Match the operators too. Joining exclusions with OR would start a build every time.
        include = " || ".join(f"github.event.schedule == '{cron}'" for cron in schedules)
        exclude = " && ".join(f"github.event.schedule != '{cron}'" for cron in schedules)
        jobs = NIGHTLY["jobs"]
        self.assertEqual(jobs["timestamp"]["if"],
                         include + " || (github.event_name == 'workflow_dispatch' && inputs.rollout_version != '')")
        self.assertEqual(jobs["first-checks"]["if"],
                         "${{ !github.event.pull_request.draft && " + exclude + " }}")
        self.assertEqual(jobs["root-expiry"]["if"], "github.event_name != 'pull_request' && " + exclude)

    def test_skipping_update_unit_still_blocks_the_build(self):
        # The unit tests and the package list are steps of one job (WO-143); every build goes through decide, which
        # needs that job. test_release_first_checks.py walks the whole graph for each kind of run.
        self.assertIn("first-checks", NIGHTLY["jobs"]["decide"]["needs"])
        self.assertNotIn("if", NIGHTLY["jobs"]["decide"])
