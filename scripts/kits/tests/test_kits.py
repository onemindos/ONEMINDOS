# SPDX-License-Identifier: Apache-2.0
import copy
import json
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

from resolve import load_index, resolve
from validate import IN_IMAGE, INTERNET, PARKED, ROOT, SCHEMA, load, licence_review, validate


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
        for name in INTERNET | IN_IMAGE | {"gnome-weather", "xinput-calibrator"}:
            with self.subTest(name=name):
                kit = {**self.kit, "packages": [{**entry, "name": name}]}
                with self.assertRaisesRegex(ValueError, name):
                    validate(kit)
                if name in INTERNET:
                    kit["packages"][0]["needs_internet"] = True
                    validate(kit)
                if name in IN_IMAGE:
                    validate({**self.kit, "already_in_image": [name]})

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
        fixture = Path(__file__).parent / "fixtures/Packages.txt"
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
        load_index(index, Path(__file__).parent / "fixtures/Packages.txt",
                   "amd64", "trixie", "contrib", {"nvidia-modprobe"})
        changes = {"name": "nvidia-modprobe", "description_contains": "load NVIDIA kernel modules"}
        with self.assertRaisesRegex(ValueError, "explicit board component"):
            resolve(self.set_package(section="contrib", **changes), index, "amd64")
        with self.assertRaisesRegex(ValueError, "no binary"):
            resolve(self.set_package(section="main", **changes), index, "amd64", ("main", "contrib"))
        contrib = resolve(self.set_package(section="contrib", **changes), index, "amd64", ("main", "contrib"))
        self.assertEqual(contrib[0]["section"], "contrib")
