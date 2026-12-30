# SPDX-License-Identifier: Apache-2.0
"""Synthetic contract checks. No GitHub, Docker, disk artifacts or shipped index."""
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import stat
import tarfile
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "test/qemu" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stage = load("offline-places-input")
probe = load("offline-places-probe")


class OfflinePlacesRootfs(unittest.TestCase):
    def test_manifest_requires_independent_board_inputs(self):
        manifest = {"attempt": 1}
        for n, board in enumerate(stage.JOBS, start=1):
            manifest[board] = {"job": n, "artifact": n + 2,
                               "archive_sha256": str(n) * 64, "rootfs_sha256": str(n + 2) * 64}
        self.assertEqual(stage.parse_inputs(json.dumps(manifest), "arm64-efi")[1], manifest["arm64-efi"])
        manifest["arm64-efi"]["artifact"] = manifest["x86_64-efi"]["artifact"]
        with self.assertRaises(ValueError):
            stage.parse_inputs(json.dumps(manifest), "arm64-efi")

    def test_provenance_fails_closed(self):
        repo = {"id": stage.REPO_ID}
        run = dict(id=stage.RUN, run_attempt=1, workflow_id=stage.WORKFLOW_ID, path=stage.WORKFLOW_PATH,
                   event="workflow_dispatch", repository=repo, head_repository=repo, head_sha=stage.REVISION,
                   head_branch=stage.BRANCH, status="completed")
        job = dict(id=11, name=stage.JOBS["arm64-efi"], run_id=stage.RUN, run_attempt=1, head_sha=stage.REVISION,
                   status="completed", conclusion="success")
        association = dict(id=stage.RUN, repository_id=stage.REPO_ID, head_repository_id=stage.REPO_ID,
                           head_branch=stage.BRANCH, head_sha=stage.REVISION)
        artifact = dict(id=12, name="built-once-rootfs-arm64-efi-1", expired=False, digest="sha256:" + "a" * 64,
                        size_in_bytes=100, workflow_run=association)
        expected = {"job": 11, "artifact": 12, "archive_sha256": "a" * 64}
        args = [run, job, artifact, "arm64-efi", 1, expected]
        self.assertEqual(stage.verify_metadata(*args), 100)
        for idx, key, value in ((0, "workflow_id", 1), (0, "event", "push"), (0, "run_attempt", 2),
                                (0, "head_sha", "b" * 40), (1, "conclusion", "failure"),
                                (1, "name", stage.JOBS["x86_64-efi"]), (2, "id", 13),
                                (2, "digest", "sha256:" + "c" * 64), (2, "expired", True)):
            changed = deepcopy(args)
            changed[idx][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                stage.verify_metadata(*changed)

    def test_unpack_only_exact_regular_member_and_digest(self):
        digest = hashlib.sha256(b"rootfs").hexdigest()
        name = "rootfs-debian-x86_64-efi.tar"
        symlink = ZipInfo(name)
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        for member, content, expected_ok in ((name, b"rootfs", True), (name, b"wrong!", False),
                                               ("../" + name, b"rootfs", False), (symlink, b"rootfs", False)):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with ZipFile(root / "artifact", "w") as archive:
                    archive.writestr(member, content)
                if expected_ok:
                    stage.unpack(root / "artifact", root / "out", name, digest)
                    self.assertEqual((root / "out").read_bytes(), b"rootfs")
                else:
                    with self.assertRaises(ValueError):
                        stage.unpack(root / "artifact", root / "out", name, digest)

    def test_outer_archive_size_hash_and_inner_tar_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            with self.assertRaises(ValueError):
                stage.copy_verified(io.BytesIO(b"oversize"), p / "partial", 1, "a" * 64)
            with tarfile.open(p / "malicious", "w") as archive:
                archive.addfile(tarfile.TarInfo("../outside"))
            with self.assertRaises(ValueError):
                stage.check_tar(p / "malicious")

    def test_requires_ready_city_precision_and_empty_negative_control(self):
        hit = SimpleNamespace(name="Paris", country="FR")
        def outcome(ready="ready", negative=None):
            def search(q, limit):
                self.assertEqual(limit, 1)
                places = [hit] if q == "Paris, FR" else negative or []
                return SimpleNamespace(state=ready, precision="city", street_level=False,
                                       attribution=probe.ATTRIBUTION, places=places)
            return SimpleNamespace(search=search)
        self.assertEqual(probe.lookup(outcome())["negative_matches"], 0)
        with self.assertRaises(ValueError):
            probe.lookup(outcome(ready="not_installed"))
        with self.assertRaises(ValueError):
            probe.lookup(outcome(negative=[hit]))

    def test_workflow_is_explicit_and_removes_provider_network(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/image.yml").read_text())
        jobs = workflow["jobs"]
        proof = jobs["rootfs-offline-proof"]
        self.assertIn("github.event_name == 'workflow_dispatch'", proof["if"])
        self.assertIn("refs/heads/test/offline-place-rootfs", proof["if"])
        self.assertIn("inputs.only == 'rootfs-offline-proof'", proof["if"])
        self.assertIn("inputs.only != 'rootfs-offline-proof'", jobs["scope"]["if"])
        self.assertEqual(proof["permissions"], {"actions": "read", "contents": "read"})
        run = proof["steps"][-1]
        self.assertNotIn("GH_TOKEN", run["env"])
        for option in ("--pull=never", "--network none", "--read-only", "--cap-drop ALL", "no-new-privileges"):
            self.assertIn(option, run["run"])
