# SPDX-License-Identifier: Apache-2.0
import copy
import hashlib
import json
import lzma
import os
from pathlib import Path
import tempfile
import unittest

import stage


class Staging(unittest.TestCase):
    def test_exact_producer_attempt_job_and_artifact(self):
        pins = json.loads(Path(stage.__file__).with_name("assembled-images.json").read_text())
        for board, expected in pins["boards"].items():
            with self.subTest(board=board):
                repo = pins["repository_id"]
                source = {"head_branch": stage.BRANCH, "head_sha": pins["revision"]}
                run = {**source, "id": pins["run_id"], "path": pins["workflow_path"], "workflow_id": pins["workflow_id"],
                       "run_attempt": 1, "event": "workflow_dispatch", "status": "completed", "conclusion": "success",
                       "repository": {"id": repo}, "head_repository": {"id": repo}}
                job = {"id": expected["job"], "name": f"image ({board}, {stage.BOARD[board][1]})",
                       "run_id": pins["run_id"], "run_attempt": 1, "head_sha": pins["revision"],
                       "status": "completed", "conclusion": "success"}
                artifact = {"id": expected["artifact"], "name": expected["name"], "expired": False,
                            "digest": "sha256:" + expected["archive_sha256"],
                            "size_in_bytes": expected["archive_bytes"],
                            "workflow_run": {**source, "id": pins["run_id"], "repository_id": repo,
                                             "head_repository_id": repo}}
                stage.verify(pins, board, run, job, artifact)
                for index, key, wrong in ((0, "conclusion", "failure"), (0, "run_attempt", 2),
                                          (1, "name", "unrelated"), (1, "id", 10),
                                          (2, "digest", "sha256:" + "0" * 64),
                                          (2, "expired", True), (2, "size_in_bytes", 1)):
                    responses = copy.deepcopy((run, job, artifact))
                    responses[index][key] = wrong
                    with self.subTest(key=key), self.assertRaises(ValueError):
                        stage.verify(pins, board, *responses)

    def test_storage_redirect_has_no_auth_and_refuses_other_origins(self):
        host = "fixture.blob.core.windows.net"
        request = stage.blob_request(f"https://{host}/example?sig=fixture")
        self.assertIsNone(request.get_header("Authorization"))
        for url in ("http://fixture.blob.core.windows.net/a", "https://fixture.blob.core.windows.net.example.org/a",
                    f"https://{host}@invalid.example/a", f"https://fixture@{host}/a",
                    "https://fixture.blob.core.windows.net:444/a"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                stage.blob_request(url)

    def test_bounded_xz_and_read_only_output(self):
        data = b"public synthetic disk" * 47
        digest = hashlib.sha256(data).hexdigest()
        xz = lzma.compress(data)
        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as directory:
            directory = Path(directory)
            member = directory / "member.xz"
            member.write_bytes(xz)
            raw = directory / "raw"
            stage.raw_image(member, raw, len(data), digest)
            self.assertEqual(raw.read_bytes(), data)
            self.assertEqual(raw.stat().st_mode & 0o777, 0o400)
            for index, (archive, size, sha) in enumerate(
                ((xz, len(data) - 1, digest), (xz, len(data) + 1, digest),
                 (xz, len(data), "0" * 64), (xz[:-4], len(data), digest), (xz + xz, len(data), digest))
            ):
                member.write_bytes(archive)
                with self.subTest(index=index), self.assertRaises(ValueError):
                    stage.raw_image(member, directory / f"bad-{index}", size, sha)
