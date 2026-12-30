# SPDX-License-Identifier: Apache-2.0
"""Staged rollout in the security nightly (founder 2026-12-06; os/update/CHANNEL.md §5.1).

New builds get a signed rollout percent (dispatch input, else the repository variable ONEMIND_ROLLOUT_PERCENT, else
100: every box at once, so nothing changes until the founder picks percentages). A dispatch with rollout_version
builds nothing; the timestamp job (already the only 6-hourly TUF signer) re-signs that release's rollout over the same
files, verifies it as a client would, and uploads only on a non-dry run, targets first and timestamp last.

Run: python3 -I -m unittest discover -s test/unit -p 'test_staged_rollout_workflow.py' (needs PyYAML).
"""
import os
import re
import subprocess
import tempfile
import textwrap
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NIGHTLY = os.path.join(ROOT, ".github", "workflows", "security-nightly.yml")


def load():
    with open(NIGHTLY, encoding="utf-8") as f:
        text = f.read()
    return text, yaml.safe_load(text)


def step(job, name_part):
    return next(s for s in job["steps"] if name_part in s.get("name", ""))


class StagedRolloutWorkflow(unittest.TestCase):
    def setUp(self):
        self.text, self.wf = load()
        self.jobs = self.wf["jobs"]
        self.on = self.wf.get("on", self.wf.get(True))

    def test_dispatch_inputs_and_a_safe_default(self):
        inputs = self.on["workflow_dispatch"]["inputs"]
        self.assertEqual(inputs["rollout_percent"]["default"], "")
        self.assertIs(inputs["rollout_paused"]["default"], False)
        self.assertEqual(inputs["rollout_version"]["default"], "")
        self.assertEqual(inputs["rollout_channel"]["options"], ["security", "stable"])
        self.assertIs(inputs["dry_run"]["default"], True)            # a dispatch still publishes nothing by default

    def test_new_bundles_carry_the_rollout_default_100(self):
        tuf = step(self.jobs["tuf"], "TUF metadata")
        self.assertEqual(tuf["env"]["ROLLOUT_PERCENT"], "${{ inputs.rollout_percent || vars.ONEMIND_ROLLOUT_PERCENT || '100' }}")
        builds = re.findall(r"\$T build [^\n]*", tuf["run"])
        self.assertEqual(len(builds), 2)                              # the publishing build and the dry run
        for b in builds:
            self.assertIn(" $ro ", b)
        self.assertIn('ro="--rollout-percent $ROLLOUT_PERCENT"', tuf["run"])
        decide = step(self.jobs["decide"], "Staged rollout")
        self.assertEqual(decide["env"]["ROLLOUT_PERCENT"], tuf["env"]["ROLLOUT_PERCENT"])
        self.assertNotIn("secrets.", yaml.dump(decide))

    def test_a_rebuild_allocates_a_version_from_immutable_security_tags(self):
        pick = step(self.jobs["decide"], "Pick the snapshot")["run"]
        order = [pick.index(text) for text in (
            'apply --snapshot "$snap"', 'rebuild=false', 'if [ "$rebuild" = true ]',
            'git ls-remote --refs --tags origin "refs/tags/os-$CHANNEL-*"',
            'version "${ver_args[@]}"', 'echo "version=$ver"',
        )]
        self.assertEqual(order, sorted(order))
        self.assertIn("ver_args=(--security-tags decide/security-tags.txt)", pick)
        self.assertEqual(self.jobs["decide"]["outputs"]["version"], "${{ steps.pick.outputs.version }}")

    def test_a_rollout_change_builds_nothing(self):
        self.assertIn("!inputs.rollout_version", self.jobs["rauc-keys"]["if"])   # rauc-keys gates decide and build
        self.assertIn("rauc-keys", self.jobs["decide"]["needs"])
        self.assertIn("!inputs.rollout_version", step(self.jobs["first-checks"], "check: package list")["if"])
        self.assertIn("inputs.rollout_version != ''", self.jobs["timestamp"]["if"])
        self.assertIn("github.event.schedule == '41 */6 * * *'", self.jobs["timestamp"]["if"])

    def test_the_change_step_verifies_then_uploads_targets_first_only_when_not_dry(self):
        ts = self.jobs["timestamp"]
        change = step(ts, "Change the staged rollout")
        self.assertEqual(change["if"], "github.event_name == 'workflow_dispatch'")
        self.assertEqual(step(ts, "Re-sign timestamp")["if"], "github.event_name != 'workflow_dispatch'")
        run = change["run"]
        order = [run.index(s) for s in ("$T rollout --repo repo", "$T verify --repo repo", 'if [ "$DRY" = true ]',
                                        "--clobber repo/targets.json", "--clobber repo/snapshot.json",
                                        "--clobber repo/timestamp.json")]
        self.assertEqual(order, sorted(order))
        self.assertIn("--targets-key env:TK --snapshot-key env:SK --timestamp-key env:XK", run)
        self.assertNotIn(".raucb", run)                                 # metadata only: no bundle moves
        self.assertEqual(change["env"]["DRY"], "${{ inputs.dry_run && 'true' || 'false' }}")
        self.assertIn('[ "$SW" != true ]', run)                         # the publish switch still governs it
        self.assertIn('root="os/rootfs/layers/base/usr/lib/onemind/tuf/$ROLLOUT_CHANNEL/root.json"', run)

    def test_the_percent_check_runs_before_any_build(self):
        script = textwrap.dedent(step(self.jobs["decide"], "Staged rollout")["run"])
        for pct, ok in (("100", True), ("0", True), ("10", True), ("101", False), ("-5", False), ("ten", False),
                        ("12.5", False), ("", False)):
            with self.subTest(pct=pct), tempfile.TemporaryDirectory() as d:
                env = dict(os.environ, ROLLOUT_PERCENT=pct, ROLLOUT_PAUSED="false",
                           GITHUB_STEP_SUMMARY=os.path.join(d, "summary"))
                r = subprocess.run(["bash", "-e", "-c", script], env=env, capture_output=True, text=True)
                self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
