# SPDX-License-Identifier: Apache-2.0
"""Focused inert checks for the pre-staging link audit."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path, PurePosixPath
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import admit
import link_audit as audit
from test_package_runtime import archive


LIB = "usr/lib/"
SECRET = "inert-member-canary"


def entries(*rows):
    return {PurePosixPath(path): audit.Entry(kind, link) for path, kind, link in rows}


class LinkAudit(unittest.TestCase):
    def test_all_rejected_links_and_valid_aliases_in_one_index_pass(self):
        original = LIB + "file"
        first = entries(
            (original, "regular", ""),
            (LIB + "other-type", "directory", ""),
            (LIB + "ok-hard", "hard", original),
            (LIB + "ok-abs", "symbolic", "/" + original),
            (LIB + "ok-chain", "symbolic", "ok-abs"),
            (LIB + "directory", "symbolic", "sub"),
            (LIB + "sub/leaf", "regular", ""),
            (LIB + "leaf", "symbolic", "directory/leaf"),
            (LIB + "empty", "symbolic", ""),
            (LIB + "outside", "symbolic", "/usr/bin/" + SECRET),
            (LIB + "unselected", "symbolic", "/usr/share/doc/staged-no"),
            (LIB + "self", "symbolic", "self"),
            (LIB + "cycle-a", "symbolic", "cycle-b"),
            (LIB + "cycle-b", "symbolic", "cycle-a"),
            (LIB + "unsafe", "symbolic", "../../../" + SECRET),
            (LIB + "missing", "symbolic", SECRET),
            (LIB + "r-type", "hard", LIB + "other-type"),
            (LIB + "r-chain", "hard", LIB + "ok-hard"),
            (LIB + "r-cycle-a", "hard", LIB + "r-cycle-b"),
            (LIB + "r-cycle-b", "hard", LIB + "r-cycle-a"),
            (LIB + "r-other", "hard", LIB + "second"),
            (LIB + "r-empty", "hard", ""),
            (LIB + "r-absolute", "hard", "/" + original),
            (LIB + "r-missing", "hard", LIB + SECRET),
        )
        second = entries(
            (LIB + "second", "regular", ""),
            ("usr/share/doc/staged-no", "regular", ""),
            (LIB + "second-bad", "symbolic", "absent"),
            (LIB + "second-ok", "symbolic", "ok-hard"),
        )
        count, accepted, rejected = audit.audit_indexes([first, second], [{"package": "a"}, {"package": "b"}])
        self.assertEqual(accepted, {"hard": 1, "symbolic": 5})
        self.assertEqual(count, len(rejected) + sum(accepted.values()))
        expected = {
            "empty": "empty", "outside": "outside-selection", "unselected": "unselected", "self": "self",
            "cycle-a": "cycle", "cycle-b": "cycle", "unsafe": "unsafe-path", "missing": "missing",
            "r-type": "target-type", "r-chain": "chain", "r-cycle-a": "cycle", "r-cycle-b": "cycle",
            "r-other": "other-package-only", "r-empty": "empty", "r-absolute": "unsafe-path", "r-missing": "missing",
            "second-bad": "missing",
        }
        keyed = {sha256(b"paired-runtime-link-v1\0" + (LIB + k).encode()).hexdigest(): v
                 for k, v in expected.items()}
        self.assertEqual({row["member_id"]: row["relation"] for row in rejected}, keyed)
        self.assertEqual({row["package"] for row in rejected}, {"a", "b"})
        self.assertNotIn(SECRET, json.dumps(rejected))

    def test_metadata_reader_rejects_duplicate_malformed_unsafe_and_truncated(self):
        valid = (LIB + "target", tarfile.REGTYPE, "")
        for members, truncate, mode, ok in (
            ([valid, (LIB + "alias", tarfile.SYMTYPE, "target")], False, None, True),
            ([valid, valid], False, None, False),
            ([("../escape", tarfile.REGTYPE, "")], False, None, False),
            ([valid], False, 0o4777, False),
            ([valid], True, None, False),
        ):
            with self.subTest(truncate=truncate, mode=mode, ok=ok):
                proc = archive(*members)
                if truncate:
                    proc.stdout.truncate(1024)
                if mode is not None:
                    item = tarfile.TarInfo(valid[0])
                    item.mode = mode
                    proc.stdout.write(item.tobuf())
                    proc.stdout.seek(0)
                with patch("link_audit.subprocess.Popen", return_value=proc):
                    if ok:
                        self.assertEqual(len(audit.archive_members(Path("fake.deb"), audit.Budget())), 2)
                    else:
                        with self.assertRaises((audit.InvalidAudit, audit.SetupFault, tarfile.TarError)):
                            audit.archive_members(Path("fake.deb"), audit.Budget())

    def test_admission_refusal_and_pass_respect_staging_gate(self):
        for board in ("x86_64-efi", "arm64-efi"):
            for outcome in ("refused", "passed", "overflow", "line-overflow", "read-error",
                            "bad-signed-field", "wrong-arch", "recheck"):
                with self.subTest(board=board, outcome=outcome), tempfile.TemporaryDirectory() as directory:
                    self.exercise_admission(Path(directory).resolve(), board, outcome)

    def exercise_admission(self, state, board, outcome):
        arch = "amd64" if board == "x86_64-efi" else "arm64"
        out, err = StringIO(), StringIO()

        def input_packages(_board, source, *_args, **_kwargs):
            archives = source / "packages"
            archives.mkdir()
            records = []
            for name, member_arch in (("fake-native", arch), ("fake-all", "all")):
                (archives / f"{name}.deb").write_bytes(b"x")
                records.append({"package": name, "version": "1:2.3+test", "arch": member_arch, "size": 1,
                                "sha256": sha256(b"x").hexdigest()})
            if outcome == "bad-signed-field":
                records[0]["version"] = SECRET + "/"
            if outcome == "wrong-arch":
                records[0]["arch"] = "i386"
            if outcome == "recheck":
                (archives / "fake-all.deb").write_bytes(b"y")
            (source / "verified-archives.json").write_text(json.dumps(records))

        def scan(path, _budget):
            if outcome == "read-error":
                raise OSError(SECRET)
            name = LIB + path.stem
            rows = [(name, "symbolic", SECRET)] if outcome != "passed" else [
                (name, "regular", ""), (name + "-alias", "hard", name)]
            return entries(*rows)

        with (patch("sys.argv", ["admit.py", board, str(state)]),
              patch.dict(os.environ, {key: SECRET for key in ("PROBE_NODE", "PROBE_FIREFOX", "PROBE_DRIVER")}),
              patch("admit.admit"), patch("noble_inputs.run", side_effect=input_packages),
              patch("link_audit.archive_members", side_effect=scan) as reader,
              patch("link_audit.MAX_REJECTED", 1 if outcome == "overflow" else 256),
              patch("link_audit.MAX_LINE", 10 if outcome == "line-overflow" else 65536),
              patch("runtime.unpack") as unpack, patch("admit.firmware", return_value=()),
              patch("admit.subprocess.run") as preflight, redirect_stdout(out), redirect_stderr(err)):
            preflight.return_value.returncode = 0
            if outcome == "passed":
                admit.main()
            else:
                with self.assertRaises(SystemExit):
                    admit.main()
        self.assertNotIn(SECRET, out.getvalue())
        self.assertEqual(err.getvalue(), "")
        rows = list(map(json.loads, out.getvalue().splitlines()))
        expected_calls = (0 if outcome in ("bad-signed-field", "wrong-arch", "recheck")
                          else 1 if outcome == "read-error" else 2)
        self.assertEqual(reader.call_count, expected_calls)
        passed = outcome == "passed"
        self.assertEqual(unpack.called, passed)
        self.assertEqual(preflight.called, passed)
        self.assertEqual((state / "runtime").exists(), passed)
        self.assertEqual((state / "admitted").exists(), passed)
        if outcome == "recheck":
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["reason"], "archive-recheck")
        else:
            self.assertEqual(len(rows), 2)
            summary, receipt = rows
            if outcome == "refused":
                self.assertEqual(summary["status"], "refused")
                self.assertEqual({row["arch"] for row in summary["rejected"]}, {arch, "all"})
                self.assertEqual(receipt["reason"], "runtime-link")
            elif passed:
                self.assertEqual(summary["accepted"], {"hard": 2, "symbolic": 0})
                self.assertEqual(receipt["status"], "admitted")
            else:
                reason = {"overflow": "limit", "line-overflow": "limit", "read-error": "reader",
                          "bad-signed-field": "identity", "wrong-arch": "identity"}[outcome]
                self.assertEqual(summary, {"schema": audit.SCHEMA, "status": "incomplete", "reason": reason})
                self.assertEqual(receipt["reason"], "runtime-operation")
