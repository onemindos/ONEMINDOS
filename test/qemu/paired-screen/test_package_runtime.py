# SPDX-License-Identifier: Apache-2.0
"""Inert shape and refusal checks. No package commands, network, or guest."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

import admit
import noble_inputs as packages
import runtime
from setup_fault import PREFLIGHT_FAILURES, SetupFault

CANARY = "synthetic boundary text"


def archive(*members):
    stream = BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as data:
        for name, kind, target in members:
            item = tarfile.TarInfo(name)
            item.type = kind
            item.linkname = target
            if kind == tarfile.REGTYPE:
                item.mode, item.size = 0o755, 1
                data.addfile(item, BytesIO(b"x"))
            else:
                data.addfile(item)
    stream.seek(0)
    reader = Mock(stdout=stream)
    reader.__enter__ = Mock(return_value=reader)
    reader.__exit__ = Mock(return_value=False)
    reader.wait.return_value = 0
    reader.poll.return_value = 0
    return reader


class PackageRuntime(unittest.TestCase):
    def test_stock_firmware_alias_stays_inside_own_archive(self):
        required = packages.required_paths("arm64")["qemu-efi-aarch64"]
        code, variables = sorted(required)
        target = code.removesuffix(".fd") + ".no-secboot.fd"
        for link, include, expected in (
            (Path(target).name, True, None),
            ("/" + target, True, None),
            (Path(target).name, False, "member-link"),
            (Path(code).name, True, "member-link"),
            (Path(variables).name, True, "member-link"),
            ("../outside/" + Path(target).name, True, "member-link"),
        ):
            with self.subTest(link=link, include=include):
                members = [(code, tarfile.SYMTYPE, link), (variables, tarfile.REGTYPE, "")]
                if include:
                    members.append((target, tarfile.REGTYPE, ""))
                with patch("noble_inputs.subprocess.Popen", return_value=archive(*members)):
                    if expected is None:
                        packages.inventory(Path("qemu-efi-aarch64.deb"), required)
                    else:
                        with self.assertRaises(SetupFault) as refusal:
                            packages.inventory(Path("qemu-efi-aarch64.deb"), required)
                        self.assertEqual((refusal.exception.reason, refusal.exception.category),
                                         (expected, "firmware"))

    def test_runtime_accepts_only_same_archive_selected_regular_hardlink_targets(self):
        prefix_path = "usr/lib/x86_64-linux-gnu/"
        original, alias = prefix_path + "original.so", prefix_path + "alias.so"
        for target, expected in ((original, None), ("usr/share/doc/other", "runtime-link"),
                                 (alias, "runtime-link"), ("../host", "runtime-path")):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as directory:
                prefix = Path(directory)
                with patch("runtime.subprocess.Popen", return_value=archive(
                        (alias, tarfile.LNKTYPE, target), (original, tarfile.REGTYPE, ""))):
                    if expected is None:
                        runtime.unpack(prefix, [Path("qemu-system-x86.deb")])
                        self.assertTrue((prefix / alias).samefile(prefix / original))
                        self.assertEqual((prefix / alias).read_bytes(), b"x")
                    else:
                        with self.assertRaises(SetupFault) as refusal:
                            runtime.unpack(prefix, [Path("qemu-system-x86.deb")])
                        self.assertEqual(refusal.exception.reason, expected)
                        self.assertFalse((prefix / alias).exists())

    def test_native_plan_and_all_require_signed_filename_size_and_arch(self):
        for board, (arch, _, roots) in packages.BOARD.items():
            with self.subTest(board=board):
                rows, records = [], {}
                for name in roots:
                    member_arch = "all" if name in ("ovmf", "qemu-efi-aarch64") else arch
                    filename = f"{name}_8.2+ds_{member_arch}.deb"
                    pool = "pool/main/q/qemu/" + filename
                    origin = packages.suites(arch)[0][0]
                    uri = origin + "/" + pool.replace("+", "%2b")
                    rows.append(f"'{uri}' {filename} 1 SHA256:unused")
                    records[name] = (f"Package: {name}\nVersion: 1:8.2+ds\nArchitecture: {member_arch}\n"
                                     f"Filename: {pool}\nSize: 1\nSHA256: {sha256(b'x').hexdigest()}\n")
                plan = "\n".join(rows)
                accepted = packages.resolve(plan, arch, roots, records.__getitem__)
                self.assertEqual([item.arch for item in accepted], [arch, arch, "all"])
                records["qemu-utils"] = records["qemu-utils"].replace(f"Architecture: {arch}", "Architecture: i386")
                with self.assertRaises(SetupFault) as refusal:
                    packages.resolve(plan, arch, roots, records.__getitem__)
                self.assertEqual((refusal.exception.reason, refusal.exception.category), ("signed-record", "disk-tool"))

    def test_payload_refusal_never_calls_later_package_or_member_reader(self):
        record = packages.Receipt("qemu-utils", "1", "arm64", "https://ports.ubuntu.com/example", 1,
                                  sha256(b"x").hexdigest())
        source = Mock(status=200, headers={"Content-Length": "1"})
        source.read.side_effect = [b"y", b""]
        connection = Mock()
        connection.__enter__ = Mock(return_value=source)
        connection.__exit__ = Mock(return_value=False)
        opener = Mock()
        opener.open.return_value = connection
        with (tempfile.TemporaryDirectory() as directory,
              patch("noble_inputs.build_opener", return_value=opener),
              patch("noble_inputs.inventory") as inspect):
            with self.assertRaises(SetupFault) as refusal:
                packages.acquire(Path(directory), [record, record], packages.required_paths("arm64"))
            opener.open.assert_called_once()
            inspect.assert_not_called()
        self.assertEqual((refusal.exception.reason, refusal.exception.category), ("payload-mismatch", "disk-tool"))

    def test_linkage_rejects_empty_virtual_only_and_outside_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            prefix = Path(directory).resolve()
            library = prefix / "lib.so"
            library.touch()
            for output, expected in ((f"lib.so => {library} (0x1)", True), ("", False),
                                     ("linux-vdso.so.1 (0x1)", False),
                                     ("lib.so => /outside/lib.so (0x1)", False)):
                with self.subTest(output=output), patch("runtime.subprocess.check_output", return_value=output):
                    if expected:
                        runtime.verify_linkage(prefix, ["loader", "qemu-img"])
                    else:
                        with self.assertRaises(SetupFault) as refusal:
                            runtime.verify_linkage(prefix, ["loader", "qemu-img"])
                        self.assertEqual((refusal.exception.reason, refusal.exception.category),
                                         ("library-resolution", "disk-tool"))

    def test_both_boards_block_once_without_ticket_and_never_emit_raw_details(self):
        cases = (
            ("package-integrity", SetupFault("member-link", "firmware"), None, "member-link", "firmware"),
            ("runtime-layout", SetupFault("runtime-link", "emulator"), None, "runtime-link", "emulator"),
            ("isolated-preflight", None, 71, "library-resolution", "display-module"),
            ("isolated-preflight", None, 99, "subprocess-failed", None),
            ("runtime-layout", SetupFault(CANARY, CANARY), None, "evaluation-error", None),
        )
        self.assertEqual(PREFLIGHT_FAILURES[71], ("library-resolution", "display-module"))
        for board in packages.BOARD:
            for phase, fault, exit_status, reason, subject in cases:
                with self.subTest(board=board, reason=reason), tempfile.TemporaryDirectory() as directory:
                    state = Path(directory).resolve()
                    out, err = StringIO(), StringIO()

                    def packages_fake(_board, source, _mode, *, mark, **_):
                        mark("package-integrity")
                        if phase == "package-integrity":
                            raise fault from ValueError(CANARY)
                        (source / "verified-archives.json").write_text("[]")

                    def provision_fake(*_):
                        if phase == "runtime-layout":
                            raise fault from ValueError(CANARY)

                    task = subprocess.CompletedProcess([CANARY], exit_status, stderr=CANARY)
                    with (patch("sys.argv", ["admit.py", board, str(state)]),
                          patch.dict(os.environ, {key: CANARY for key in
                                                  ("PROBE_NODE", "PROBE_FIREFOX", "PROBE_DRIVER")}),
                          patch("admit.admit"), patch("noble_inputs.run", side_effect=packages_fake),
                          patch("admit.provision", side_effect=provision_fake) as provision,
                          patch("admit.firmware", return_value=()),
                          patch("admit.subprocess.run", return_value=task) as child,
                          redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as ended):
                        admit.main()
                    self.assertEqual(ended.exception.code, 1)
                    self.assertEqual(child.call_count, int(exit_status is not None))
                    self.assertEqual(provision.call_count, int(phase != "package-integrity"))
                    self.assertFalse((state / "admitted").exists())
                    self.assertEqual(err.getvalue(), "")
                    self.assertNotIn(CANARY, out.getvalue())
                    self.assertEqual(len(out.getvalue().splitlines()), 1)
                    receipt = json.loads(out.getvalue())
                    self.assertEqual(receipt["board"], board)
                    self.assertEqual(receipt["revision"], admit.REVISION)
                    self.assertEqual(receipt["status"], "blocked")
                    self.assertEqual((receipt["check"], receipt["reason"], receipt.get("category")),
                                     (phase, reason, subject))
