# SPDX-License-Identifier: Apache-2.0
"""The signing job only follows a verified, full main image run."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml


REPO = Path(__file__).resolve().parents[2]
WORKFLOW = yaml.safe_load((REPO / ".github/workflows/dev-update.yml").read_text())
SHA = "a" * 40
FULL = "image-debian-rpi5\nimage-debian-arm64-efi\ninstaller-debian-x86_64"
GREEN = {
    "workflow_id": 42, "path": ".github/workflows/image.yml",
    "head_repository": {"full_name": "onemindos/ONEMINDOS"}, "head_branch": "main",
    "event": "workflow_dispatch", "status": "completed", "conclusion": "success", "head_sha": SHA,
}


class DevUpdateWorkflow(unittest.TestCase):
    def verify(self, run=GREEN, artifacts=FULL, comparison="identical"):
        steps = WORKFLOW["jobs"]["verify"]["steps"]
        script = next(step["run"] for step in steps if step.get("id") == "image")
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp, "gh")
            stub.write_text(
                '#!/bin/sh\ncase "$2" in\n'
                '  */workflows/image.yml) echo 42;;\n'
                '  */runs/123/artifacts) echo "$ARTIFACTS";;\n'
                '  */runs/123) echo "$RUN";;\n'
                '  */compare/*...main) echo "$COMPARISON";;\n'
                '  *) exit 1;;\nesac\n'
            )
            stub.chmod(0o700)
            output = Path(tmp, "output")
            result = subprocess.run(["bash", "-c", script], capture_output=True, env={
                **os.environ, "PATH": tmp + os.pathsep + os.environ["PATH"],
                "GITHUB_REPOSITORY": "onemindos/ONEMINDOS", "GITHUB_SERVER_URL": "https://github.com",
                "GITHUB_OUTPUT": str(output), "GITHUB_STEP_SUMMARY": tmp + "/summary",
                "IMAGE_RUN_ID": "123", "SOURCE_SHA": SHA, "RUN": json.dumps(run), "ARTIFACTS": artifacts,
                "COMPARISON": comparison,
            })
            return result.returncode, output.read_text() if output.exists() else ""

    def test_green_full_main_run_supplies_checkout_sha(self):
        self.assertEqual(self.verify(), (0, f"sha={SHA}\n"))
        self.assertEqual(self.verify(comparison="ahead"), (0, f"sha={SHA}\n"))
        publish = WORKFLOW["jobs"]["publish"]
        self.assertEqual(publish["needs"], "verify")
        self.assertEqual(publish["steps"][0]["with"]["ref"], "${{ needs.verify.outputs.sha }}")

    def test_wrong_or_incomplete_run_cannot_release(self):
        for field, value in {
            "workflow_id": 43, "path": ".github/workflows/dev-build.yml", "head_branch": "other",
            "head_repository": {"full_name": "fork/ONEMINDOS"}, "event": "push",
            "status": "in_progress", "conclusion": "failure", "head_sha": "b" * 40,
        }.items():
            with self.subTest(field=field):
                code, output = self.verify({**GREEN, field: value})
                self.assertNotEqual(code, 0)
                self.assertEqual(output, "")
        code, output = self.verify(artifacts="image-debian-arm64-efi\ninstaller-debian-x86_64")
        self.assertNotEqual(code, 0)
        self.assertEqual(output, "")
        self.assertEqual(self.verify(comparison="diverged"), (1, ""))
