# SPDX-License-Identifier: Apache-2.0
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from resolve import load_index, resolve
from validate import INTERNET, PARKED, ROOT, SCHEMA, load, licence_review, validate

FIXTURES = Path(__file__).parent / "fixtures"


class KitTests(unittest.TestCase):
    def setUp(self):
        self.kit = load(ROOT / "kits/examples/terminal-comfort.yaml")

    def test_schema(self):
        Draft202012Validator.check_schema(json.loads(SCHEMA.read_text()))
        for field, value, message in (
            ("delivery", "shell", "delivery"),
            ("tier", "trusted", "tier"),
            ("licences", [], "licences"),
            ("typo", True, "Additional properties"),
        ):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, message):
                validate({**self.kit, field: value})

    def test_snapshot_job_resolves_submitted_manifests_on_ready_prs(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/kits.yml").read_text())
        self.assertIn("pull_request", workflow[True])
        job = workflow["jobs"]["kit-snapshot"]
        self.assertEqual(job["needs"], "kit-manifests")
        self.assertEqual(job["if"], "${{ !github.event.pull_request.draft }}")
        self.assertNotIn("continue-on-error", job)
        live, = [step for step in job["steps"] if "scripts/kits/resolve.py" in step.get("run", "")]
        self.assertNotIn("if", live)
        self.assertNotIn("continue-on-error", live)
        self.assertIn("find kits -name '*.yaml' -type f", live["run"])

    def test_strict_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kit.yaml"
            for raw, message in (
                ("schema: one\nschema: two\n", "unique"),
                ("id: &alias [*alias]\n", "aliases"),
                (" " * (64 * 1024 + 1), "exceeds"),
            ):
                with self.subTest(message=message):
                    path.write_text(raw)
                    with self.assertRaisesRegex(ValueError, message):
                        load(path)

    def test_catalogue_corrections(self):
        for kit_id in PARKED:
            with self.subTest(kit_id=kit_id):
                with self.assertRaisesRegex(ValueError, "parked"):
                    validate({**self.kit, "id": kit_id})
                validate({**self.kit, "id": kit_id, "status": "parked"})
        with self.assertRaisesRegex(ValueError, "dropped"):
            validate({**self.kit, "id": "power-desktop"})
        entry, = self.kit["packages"]
        for name in INTERNET | {"gnome-weather", "xinput-calibrator"}:
            with self.subTest(name=name):
                kit = {**self.kit, "packages": [{**entry, "name": name}]}
                with self.assertRaisesRegex(ValueError, name):
                    validate(kit)
                if name in INTERNET:
                    kit["packages"][0]["needs_internet"] = True
                    validate(kit)

    def test_already_in_image_reports_conflict(self):
        with self.assertRaisesRegex(ValueError, "fzf is already in the image"):
            validate({**self.kit, "already_in_image": ["fzf"]})
        with self.assertRaisesRegex(ValueError, "move packages present in every target image"):
            validate(self.kit, image_packages={"fzf"})

    def test_installed_package_claims_match_every_target_image(self):
        command = [sys.executable, str(ROOT / "scripts/kits/validate.py")]
        for arch in ("amd64", "arm64"):
            command.extend(["--image-packages", str(FIXTURES / f"image-{arch}.txt")])
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "terminal-comfort.yaml"
            for name, expected in (("gnupg", 0), ("libcodec2-1.2", 1), ("libmodbus5", 1)):
                with self.subTest(package=name):
                    manifest.write_text(json.dumps({**self.kit, "already_in_image": [name]}))
                    result = subprocess.run([*command, str(manifest)], capture_output=True, text=True)
                    self.assertEqual(result.returncode, expected, result.stderr)
                    if expected:
                        self.assertIn(f"missing from a target image inventory: {name}", result.stderr)

    def test_licence_notice(self):
        kit = validate({**self.kit, "licences": ["AGPL-3.0-or-later"]})
        self.assertEqual(licence_review(kit["licences"]), ["AGPL-3.0-or-later"])
        with self.assertRaisesRegex(ValueError, "denied licence"):
            validate({**self.kit, "licences": ["BUSL-1.1"]})

    def set_package(self, **changes):
        kit = copy.deepcopy(self.kit)
        kit["packages"][0].update(changes)
        return validate(kit)

    def test_resolver_uses_package_identity(self):
        fixture = FIXTURES / "Packages.txt"
        index = {}
        load_index(index, fixture, "amd64", "trixie", "main", {"fzf"})
        self.assertEqual(resolve(self.kit, index, "amd64")[0]["version"], "0.60.3-1+b2")
        for changes, error in (
            ({"name": "onemind-made-up-package"}, "no binary"),
            ({"description_contains": "window compositor"}, "description mismatch"),
            ({"min": "1:0.1"}, "below minimum"),
            ({"suite": "trixie-backports"}, "no binary in trixie-backports"),
        ):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, error):
                resolve(self.set_package(**changes), index, "amd64")
        with self.assertRaisesRegex(ValueError, "no binary"):
            resolve(self.kit, index, "arm64")
        with self.assertRaisesRegex(ValueError, "packages"):
            self.set_package(name="fzf (trixie-backports)")
        load_index(index, fixture, "amd64", "trixie-backports", "main", {"fzf"})
        backport = resolve(self.set_package(suite="trixie-backports"), index, "amd64")[0]
        self.assertEqual(backport["suite"], "trixie-backports")
        security = ("amd64", "trixie-security", "main", "fzf")
        index[security] = {**backport, "suite": "trixie-security", "version": "0.60.3-1+deb13u1"}
        self.assertEqual(resolve(self.kit, index, "amd64")[0]["suite"], "trixie-security")

    def test_contrib_needs_board_flag_and_correct_component(self):
        index = {}
        load_index(index, FIXTURES / "Packages.txt",
                   "amd64", "trixie", "contrib", {"nvidia-modprobe"})
        changes = {"name": "nvidia-modprobe", "description_contains": "load NVIDIA kernel modules"}
        with self.assertRaisesRegex(ValueError, "explicit board component"):
            resolve(self.set_package(section="contrib", **changes), index, "amd64")
        with self.assertRaisesRegex(ValueError, "no binary"):
            resolve(self.set_package(section="main", **changes), index, "amd64", ("main", "contrib"))
        contrib = resolve(self.set_package(section="contrib", **changes), index, "amd64", ("main", "contrib"))
        self.assertEqual(contrib[0]["section"], "contrib")
