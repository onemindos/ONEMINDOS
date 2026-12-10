# SPDX-License-Identifier: Apache-2.0
"""Exercise storage publication without a bucket, credentials, or a network connection."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("bundle_store", ROOT / "os/update/bundle_store.py")
store = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(store)
CONFIG = dict(public_base="https://downloads.example.org", endpoint="https://storage.example.org",
              bucket="unit-test", region="test", bridge_version="0.1.10")
ENV = dict(GITHUB_REF="refs/heads/main", ONEMIND_STORE_PUBLISH="true",
           AWS_ACCESS_KEY_ID="fixture", AWS_SECRET_ACCESS_KEY="fixture")


class Storage(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.version = "0.1.11"
        self.name = "onemind-vm-0.1.11.raucb"
        self.payload = b"release bytes"
        self.sha = hashlib.sha256(self.payload).hexdigest()
        self.target = dict(length=len(self.payload), hashes={"sha256": self.sha},
                           custom=dict(version=self.version, bundle_store=dict(base=CONFIG["public_base"], mode="external",
                                                                               bridge_version="0.1.10")))
        self.metadata = self.directory / "targets.json"
        self.metadata.write_text(json.dumps({"signed": {"targets": {"vm/0.1.11/" + self.name: self.target}}}))
        (self.directory / self.name).write_bytes(self.payload)
        (self.directory / (self.name + ".sha256")).write_text(f"{self.sha}  {self.name}\n")

    def transfer(self):
        store.transfer(CONFIG, self.metadata, self.directory, self.version, upload=True)

    def test_disabled_and_bridge_image(self):
        config = self.directory / "update.conf"
        config.write_text("url=https://metadata.example.org/channel\n")
        store.configure(None, config)
        self.assertNotIn("targets_url", config.read_text())
        self.assertEqual(store.distribution(None, self.version), "github")
        self.assertEqual(store.distribution(CONFIG, "0.1.9"), "dual")
        self.assertEqual(store.distribution(CONFIG, "0.1.10"), "dual")
        self.assertEqual(store.distribution(CONFIG, self.version), "external")
        store.configure(CONFIG, config)
        self.assertIn("targets_url=https://downloads.example.org/objects/{sha256}/{name}\n", config.read_text())
        record = self.directory / "record.json"
        record.write_text(json.dumps(dict(version=self.version, min_from_version="0.1.0")))
        with patch.object(store.subprocess, "check_output", return_value=""):
            with self.assertRaisesRegex(ValueError, "filesystem"):
                store.stamp(CONFIG, record, "system.ext4")
        with patch.object(store.subprocess, "check_output", return_value=config.read_text()):
            store.stamp(CONFIG, record, "system.ext4")
        self.assertEqual(json.loads(record.read_text())["min_from_version"], "0.1.10")

    def test_recovery_image_uses_github_and_publishes_to_old_origin(self):
        recovery = {**CONFIG, "recover_to_github": True}
        config = self.directory / "image.conf"
        github = json.loads(store.CONFIG.read_text())["channels"]["security"]["url"]
        config.write_text(f"url={github}\n")
        store.configure(recovery, config)
        self.assertNotIn("targets_url", config.read_text())
        record = self.directory / "record.json"
        record.write_text(json.dumps(dict(version=self.version, min_from_version="0.1.0")))
        with patch.object(store.subprocess, "check_output", return_value=config.read_text()):
            store.stamp(recovery, record, "system.ext4")
        self.assertEqual(json.loads(record.read_text())["bundle_store"], {"base": CONFIG["public_base"], "mode": "recovery"})

    def test_writes_require_main_release_and_both_secrets(self):
        for key in ENV:
            with self.subTest(key=key), patch.dict(os.environ, {**ENV, key: ""}, clear=True), \
                    patch.object(store.subprocess, "check_output") as aws, patch.object(store, "read_object") as read:
                with self.assertRaisesRegex(ValueError, "credentials"):
                    self.transfer()
                aws.assert_not_called()
                read.assert_not_called()

    def test_create_once_and_always_verify_public_bytes(self):
        key = store.object_key(self.name, self.target)
        for existing in (False, True):
            listing = {"Contents": [{"Key": key}]} if existing else {}
            response = io.BytesIO(self.payload)
            response.geturl = lambda: CONFIG["public_base"] + "/" + key
            with patch.dict(os.environ, ENV, clear=True), patch.object(store, "urlopen", return_value=response) as get, \
                    patch.object(store.subprocess, "check_output", return_value=json.dumps(listing)), \
                    patch.object(store.subprocess, "run") as upload:
                self.transfer()
                self.assertEqual(upload.call_count, 0 if existing else 1)
                get.assert_called_once_with(CONFIG["public_base"] + "/" + key, timeout=60)

    def test_refuse_bad_local_receipt_and_public_bytes(self):
        with patch.dict(os.environ, ENV, clear=True), patch.object(store.subprocess, "check_output") as aws:
            (self.directory / (self.name + ".sha256")).write_text("wrong\n")
            with self.assertRaisesRegex(ValueError, "receipt"):
                self.transfer()
            aws.assert_not_called()
        for content in (self.payload[:-1], self.payload + b"x", self.payload.upper()):
            with self.subTest(content=content), self.assertRaises(ValueError):
                store.check_stream(io.BytesIO(content), self.target)


if __name__ == "__main__":
    unittest.main()
