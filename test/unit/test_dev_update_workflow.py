# SPDX-License-Identifier: Apache-2.0
"""The signing job only follows a verified, full main image run."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import yaml


REPO = Path(__file__).resolve().parents[2]
WORKFLOW = yaml.load((REPO / ".github/workflows/dev-update.yml").read_text(), Loader=yaml.BaseLoader)
SHA = "a" * 40
PREVIOUS = "b" * 40
FULL = "image-debian-rpi5\nimage-debian-arm64-efi\ninstaller-debian-x86_64"
GREEN = {
    "workflow_id": 42, "path": ".github/workflows/image.yml",
    "head_repository": {"full_name": "onemindos/ONEMINDOS"}, "head_branch": "main",
    "event": "workflow_dispatch", "status": "completed", "conclusion": "success", "head_sha": SHA,
}


class DevUpdateWorkflow(unittest.TestCase):
    def verify(self, run=GREEN, artifacts=FULL, comparison="identical", run_id="123",
               source_sha=SHA, recent=f"123:{SHA}", newer_artifacts=FULL):
        steps = WORKFLOW["jobs"]["verify"]["steps"]
        script = next(step["run"] for step in steps if step.get("id") == "image")
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp, "gh")
            stub.write_text(
                '#!/bin/sh\ncase "$2" in\n'
                '  */workflows/image.yml) echo 42;;\n'
                '  */workflows/image.yml/runs[?]*) echo "$RECENT";;\n'
                '  */runs/123/artifacts) echo "$ARTIFACTS";;\n'
                '  */runs/124/artifacts) echo "$NEWER_ARTIFACTS";;\n'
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
                "IMAGE_RUN_ID": run_id, "SOURCE_SHA": source_sha, "RUN": json.dumps(run), "ARTIFACTS": artifacts,
                "COMPARISON": comparison, "RECENT": recent, "NEWER_ARTIFACTS": newer_artifacts,
            })
            return result.returncode, output.read_text() if output.exists() else ""

    def test_green_full_main_run_supplies_checkout_sha(self):
        self.assertEqual(self.verify(), (0, f"sha={SHA}\n"))
        self.assertEqual(self.verify(comparison="ahead"), (0, f"sha={SHA}\n"))
        publish = WORKFLOW["jobs"]["publish"]
        self.assertEqual(publish["needs"], "verify")
        self.assertEqual(publish["defaults"]["run"]["working-directory"], "publisher")
        checkouts = [step["with"] for step in publish["steps"] if step.get("uses", "").startswith("actions/checkout@")]
        self.assertEqual([(step["path"], step["ref"]) for step in checkouts], [
            ("publisher", "${{ github.sha }}"), ("source", "${{ needs.verify.outputs.sha }}"),
        ])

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

    def test_dispatch_and_signing_boundaries(self):
        self.assertEqual(set(WORKFLOW["on"]), {"workflow_dispatch"})
        self.assertEqual(WORKFLOW["concurrency"], {"group": "os-channel-dev", "queue": "max"})
        verify, publish = (WORKFLOW["jobs"][key] for key in ("verify", "publish"))
        self.assertEqual(verify["if"].split(" && "), [
            "github.repository == 'onemindos/ONEMINDOS'", "github.ref == 'refs/heads/main'",
            "vars.ONEMIND_DEV_PUBLISH == 'true'",
        ])
        self.assertNotIn("if", publish)
        self.assertNotIn("environment", verify)
        self.assertEqual(set(WORKFLOW["jobs"]), {"verify", "publish"})
        self.assertNotIn("secrets.", yaml.safe_dump({**WORKFLOW, "jobs": {"verify": verify}}))
        self.assertEqual(publish["environment"], "os-dev-signing")
        self.assertEqual(verify["steps"][1]["run"], "python3 -I os/update/check-env-policy.py os-dev-signing")
        self.assertEqual(verify["steps"][2]["id"], "image")
        steps = publish["steps"]
        order = next(i for i, step in enumerate(steps) if step.get("id") == "order")
        self.assertTrue(all("secrets." not in yaml.safe_dump(step) for step in steps[:order + 1]))
        self.assertEqual(set(re.findall(r"secrets\.([A-Z0-9_]+)", yaml.safe_dump(publish))), {
            "ONEMIND_DEV_RAUC_SIGNER_PEM", "ONEMIND_DEV_RAUC_SIGNER_KEY", "ONEMIND_DEV_TUF_TARGETS_KEY",
            "ONEMIND_DEV_TUF_SNAPSHOT_KEY", "ONEMIND_DEV_TUF_TIMESTAMP_KEY",
        })

    def test_input_must_be_a_numeric_run_id_and_full_lowercase_sha(self):
        for arguments in ({"run_id": "abc"}, {"source_sha": SHA[:7]}, {"source_sha": SHA.upper()}):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.verify(**arguments), (1, ""))

    def test_only_the_newest_green_full_source_is_eligible(self):
        recent = f"124:{PREVIOUS}\n123:{SHA}"
        self.assertEqual(self.verify(recent=recent), (1, ""))
        self.assertEqual(self.verify(recent=recent, newer_artifacts=""), (0, f"sha={SHA}\n"))
        self.assertEqual(self.verify(recent=f"124:{SHA}\n123:{SHA}"), (0, f"sha={SHA}\n"))
        self.assertEqual(self.verify(recent=""), (1, ""))

    def test_publication_requires_a_strict_descendant_of_prior_signed_source(self):
        script = next(step["run"] for step in WORKFLOW["jobs"]["publish"]["steps"] if step.get("id") == "order")
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp, "gh")
            stub.write_text('#!/bin/sh\n[ "$2" = "repos/onemindos/ONEMINDOS/compare/$PREVIOUS...$SOURCE_SHA" ] || exit 2\n'
                            'echo "$HISTORY"\n')
            stub.chmod(0o700)
            python = Path(tmp, "tuf/bin/python")
            python.parent.mkdir(parents=True)
            python.write_text('#!/bin/sh\n[ "$2" = os/update/tuf-repo.py ] && [ "$3" = dev-source ] || exit 2\n'
                              '[ "$PROVENANCE" = valid ] || exit 1\necho "$PREVIOUS"\n')
            python.chmod(0o700)
            env = {**os.environ, "PATH": tmp + os.pathsep + os.environ["PATH"], "RUNNER_TEMP": tmp,
                   "GITHUB_REPOSITORY": "onemindos/ONEMINDOS", "DEV_TRUST_DIR": tmp, "SOURCE_SHA": SHA}
            for history, previous, provenance, status in [
                ("ahead", PREVIOUS, "valid", 0), ("behind", PREVIOUS, "valid", 1),
                ("identical", SHA, "valid", 1), ("diverged", PREVIOUS, "valid", 1),
                ("ahead", PREVIOUS, "invalid", 1),
            ]:
                with self.subTest(history=history, provenance=provenance):
                    result = subprocess.run(["bash", "-c", script], cwd=tmp, capture_output=True,
                                            env={**env, "HISTORY": history, "PREVIOUS": previous,
                                                 "PROVENANCE": provenance})
                    self.assertEqual(result.returncode, status, result.stderr)

    def test_first_publication_requires_both_release_and_tag_to_be_absent(self):
        script = next(step["run"] for step in WORKFLOW["jobs"]["publish"]["steps"]
                      if step.get("name") == "Read prior dev metadata")
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp, "gh")
            stub.write_text(
                '#!/bin/sh\ncase "$3" in\n'
                '  */releases/tags/os-channel-dev) status="$RELEASE_STATUS";;\n'
                '  */git/ref/tags/os-channel-dev) status="$TAG_STATUS";;\n'
                '  *) exit 1;;\nesac\n'
                'printf "HTTP/2.0 %s\\n" "$status"\n'
                '[ "$status" = 200 ]\n'
            )
            stub.chmod(0o700)
            for release, tag, initial in [(404, 404, True), (503, 404, False), (404, 200, False), (404, 503, False)]:
                with self.subTest(release=release, tag=tag):
                    with tempfile.TemporaryDirectory(dir=tmp) as run_dir:
                        result = subprocess.run(["bash", "-c", script], cwd=run_dir, capture_output=True, env={
                            **os.environ, "PATH": tmp + os.pathsep + os.environ["PATH"], "RUNNER_TEMP": tmp,
                            "GITHUB_REPOSITORY": "onemindos/ONEMINDOS", "CHANNEL_TAG": "os-channel-dev",
                            "RELEASE_STATUS": str(release), "TAG_STATUS": str(tag),
                        })
                        self.assertEqual(result.returncode == 0, initial, result.stderr)
                        self.assertEqual(Path(run_dir, "out/dev-prev/initial").exists(), initial)
