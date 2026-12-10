# SPDX-License-Identifier: Apache-2.0
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[2]
QEMU = ROOT / "test/qemu"
sys.path.insert(0, str(QEMU))
try:
    import release_first_run as first_run
finally:
    sys.path.pop(0)


class ReleaseFirstRun(unittest.TestCase):
    def test_pre_registered_criteria(self):
        criteria = QEMU / "CRITERIA-RELEASE-FIRST-RUN.md"
        digest = hashlib.sha256(criteria.read_bytes()).hexdigest()
        self.assertIn(f"{digest}  {criteria.name}", (QEMU / "PREREGISTRATION.sha256").read_text())

    def test_ocr_joins_words_on_the_same_line_and_excludes_other_lines(self):
        tsv = """level\tpage_num\tblock_num\tpar_num\tline_num\tleft\ttop\twidth\theight\ttext
4\t1\t2\t1\t1\t0\t0\t0\t0\t
5\t1\t2\t1\t1\t10\t22\t15\t9\tFirst
5\t1\t2\t1\t1\t29\t20\t13\t11\trun
5\t1\t2\t1\t2\t5\t50\t15\t8\tNext
"""
        self.assertEqual(list(first_run.recognize(tsv)), [("First run", 10, 20, 32, 11), ("Next", 5, 50, 15, 8)])

    def test_only_the_box_challenge_line_returns_a_code(self):
        self.assertEqual(first_run.screen_code("Code:  001 234"), "001234")
        for text in ("Recovery code: 001 234", "Code: 1234567", "Code: 12 34", "001234"):
            self.assertIsNone(first_run.screen_code(text))

    def test_checksum_needs_the_exact_release_filename(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            sha = "a" * 64
            (directory / "SHA256SUMS").write_text(f"{sha}  release.img\n")
            self.assertEqual(first_run.checksum(directory, "release.img"), sha)
            with self.assertRaises(ValueError):
                first_run.checksum(directory, "another.img")

    def test_display_click_sends_absolute_position_and_a_held_button(self):
        screen = first_run.Screen("qmp", "unused")
        screen.size = (1600, 1200)
        with patch.object(first_run, "qmp_command") as qmp, patch.object(first_run.time, "sleep") as sleep:
            screen.click_at(1599, 0)
        down, up = (call.args[2]["events"] for call in qmp.call_args_list)
        self.assertEqual(down, [
            {"type": "abs", "data": {"axis": "x", "value": 32767}},
            {"type": "abs", "data": {"axis": "y", "value": 0}},
            {"type": "btn", "data": {"button": "left", "down": True}},
        ])
        self.assertEqual(up, [{"type": "btn", "data": {"button": "left", "down": False}}])
        sleep.assert_called_once_with(0.05)

    def test_dispatch_binds_one_lab_job_to_the_restricted_group(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/image.yml").read_text())
        jobs = workflow["jobs"]
        scope = jobs["release-first-run-scope"]
        lab = jobs["release-first-run"]
        self.assertIn("release-first-run", workflow[True]["workflow_dispatch"]["inputs"]["only"]["options"])
        self.assertIn("inputs.only != 'release-first-run'", jobs["scope"]["if"])
        self.assertIn("github.event_name == 'workflow_dispatch' && inputs.only == 'release-first-run'", scope["if"])
        self.assertEqual(scope["runs-on"], "ubuntu-24.04")
        self.assertIn("vars.R530_RUNNER == 'on'", scope["steps"][0]["env"]["APPROVED"])
        self.assertIn("R530_TRAIN_SHAS", scope["steps"][0]["env"]["APPROVED"])
        self.assertIn("exit 1", scope["steps"][0]["run"])
        self.assertEqual(lab["needs"], "release-first-run-scope")
        self.assertEqual(lab["runs-on"], {"group": "r530-main"})
        self.assertEqual(lab["concurrency"], {"group": "r530-release-first-run", "cancel-in-progress": False})
        self.assertNotIn("strategy", lab)
        self.assertNotIn("environment", lab)
        build = lab["steps"][-1]["run"]
        self.assertLess(build.index("make release-image"), build.index("make installer"))
        self.assertLess(build.index("make installer"), build.index("release_first_run.py"))
        self.assertIn("REHEARSAL=1", build)
        self.assertFalse(any("upload-artifact" in step.get("uses", "") for step in lab["steps"]))
