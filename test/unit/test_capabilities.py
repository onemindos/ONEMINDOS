# SPDX-License-Identifier: Apache-2.0
"""Exercise the catalogue CLI against a real Git base and working tree."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/capabilities.py"
ENTRY = "docs/capabilities/test-capability.yaml"
OPENAPI = "sdk/openapi/onemind-v1.json"
PACKAGES = "os/rootfs/packages/debian-common.txt"
MANIFEST = "core/onemind_core/example/onemind.app.yaml"
PLUGIN = "apps/example/onemind.app.yaml"


class CapabilitiesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "--quiet")
        self.git("config", "user.name", "Test Author")
        self.git("config", "user.email", "builder.invalid")
        self.git("config", "commit.gpgsign", "false")
        (self.root / "scripts").mkdir()
        shutil.copyfile(SCRIPT, self.root / "scripts/capabilities.py")
        self.write(PACKAGES, "old-package # existing\n")
        self.write_api({"get": {"operationId": "old_read"}})
        self.write_manifest({"routes": {"calls": ["GET /v1/example"]}})
        self.write_plugin(["status"])
        self.entry()
        self.assertEqual(self.cli("render").returncode, 0)
        self.git("add", ".")
        self.git("commit", "-qs", "-m", "base fixture")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True)

    def write(self, path, content):
        destination = self.root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")

    def write_api(self, methods):
        self.write(OPENAPI, json.dumps({"paths": {"/v1/example": methods}}))

    def write_manifest(self, spec):
        self.write(MANIFEST, yaml.safe_dump({"apiVersion": "onemind.app/v1", "spec": spec}))

    def write_plugin(self, names):
        self.write(PLUGIN, yaml.safe_dump({
            "apiVersion": "onemind.app/v1alpha1",
            "kind": "App",
            "spec": {"extensions": {"tools": [{"name": name, "effect": "read"} for name in names]}},
        }))

    def entry(self, **covers):
        self.write(ENTRY, yaml.safe_dump({
            "id": "test-capability",
            "summary": "Report fixture status.",
            "lives": "scripts/",
            "licence": "Apache-2.0",
            "reach": {"cli": "example status"},
            "added_by_pr": 1,
            "covers": covers,
        }))

    def cli(self, *args):
        return subprocess.run([sys.executable, "-I", str(self.root / "scripts/capabilities.py"), *args],
                              cwd=self.root, capture_output=True, text=True)

    def assert_requires(self, kind, key):
        result = self.cli("check", "--base", self.base)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f"(covers.{kind}): {key}", result.stderr)
        self.entry(**{kind: [key]})
        self.assertEqual(self.cli("render").returncode, 0)
        result = self.cli("check", "--base", self.base)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_package_token_added_to_existing_line(self):
        self.write(PACKAGES, "old-package new-package # same line\n")
        self.assert_requires("packages", f"{PACKAGES}: new-package")

    def test_rt_board_package_list(self):
        path = "os/boards/x86_64-efi-rt/debian-amd64.txt"
        self.write(path, "new-kernel\n")
        self.assert_requires("packages", f"{path}: new-kernel")

    def test_firmware_package_list(self):
        path = "os/rootfs/firmware/debian-amd64.txt"
        self.write(path, "firmware-example\n")
        self.assert_requires("packages", f"{path}: firmware-example")

    def test_new_kit_even_if_empty(self):
        path = "kits/new-kit.yaml"
        self.write(path, "")
        self.assert_requires("kits", path)

    def test_openapi_new_method_on_existing_path(self):
        self.write_api({"get": {"operationId": "old_read"}, "post": {"operationId": "new_write"}})
        self.assert_requires("openapi", "POST /v1/example")

    def test_app_manifest_operation(self):
        self.write_manifest({
            "routes": {"calls": ["GET /v1/example"]},
            "operations": [{"id": "example.write", "http": "POST /v1/example"}],
        })
        self.assert_requires("manifest", f"{MANIFEST}: example.write")

    def test_builtin_descriptor_call(self):
        self.write_manifest({"routes": {"calls": ["GET /v1/example", "GET /v1/new"]}})
        self.assert_requires("manifest", f"{MANIFEST}: GET /v1/new")

    def test_market_plugin_tool_without_an_openapi_change(self):
        self.write_plugin(["status", "summary"])
        self.assert_requires("manifest", f"{PLUGIN}: tool summary")

    def test_comments_and_existing_operations_need_no_backfill(self):
        self.write(PACKAGES, "\n# rearranged\n  old-package  # changed comment\n")
        self.write_api({"get": {"operationId": "old_read", "description": "Edited"}, "parameters": []})
        self.write("apps/example/manifests/svc.yaml", "kind: Service\n")
        result = self.cli("check", "--base", self.base)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_combined_check_reads_committed_additions(self):
        self.write(PACKAGES, "old-package\nnew-package\n")
        self.git("add", PACKAGES)
        self.git("commit", "-qs", "-m", "add package")
        self.assert_requires("packages", f"{PACKAGES}: new-package")

    def test_stale_catalogue_fails(self):
        self.write("docs/CAPABILITIES.md", "# stale\n")
        result = self.cli("check", "--base", self.base)
        self.assertEqual(result.returncode, 1)
        self.assertIn("docs/CAPABILITIES.md is stale", result.stderr)
