# SPDX-License-Identifier: Apache-2.0
"""Inert execution of the actual inner and outer Python entrypoints."""
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import admit
import runtime

PROBE = Path(__file__).with_name("probe.py").resolve()
CANARY = "synthetic failure detail"


class NestedPreflight(unittest.TestCase):
    def test_nested_status_and_admission_withhold_ticket_and_suppress_details(self):
        cases = (
            ("missing-xkb", 1, 1, "subprocess-failed", None),
            ("unexpected-error", 1, 1, "subprocess-failed", None),
            ("unmapped-status", 99, 1, "subprocess-failed", None),
            ("unmapped-signal", -9, 1, "subprocess-failed", None),
            ("namespace", 63, 63, "namespace", "isolation"),
            ("missing-sdl", 76, 76, "missing-runtime-file", "display-module"),
        )
        for board in ("x86_64-efi", "arm64-efi"):
            for case, inner_code, outer_code, reason, category in cases:
                with self.subTest(board=board, case=case), tempfile.TemporaryDirectory() as name:
                    self.verify_refusal(Path(name).resolve(), board, case, inner_code, outer_code, reason, category)

    def verify_refusal(self, state, board, case, inner_code, outer_code, reason, category):
        node, browser, driver = [state / name for name in ("node", "browser", "driver")]
        for tool in (node, browser, driver):
            tool.touch(mode=0o700)
        # Scratch admission requires an empty directory. Tool stand-ins sit beside it.
        work = state / "work"
        work.mkdir(mode=0o700)
        env = dict(zip(("PROBE_NODE", "PROBE_FIREFOX", "PROBE_DRIVER"), map(str, (node, browser, driver))))
        root_path = runtime.root_path
        path_open = Path.open
        readlink = os.readlink
        exits = {}
        browser_checks = []

        def entry(layer, args):
            out, err = StringIO(), StringIO()
            def namespace_link(path, *args, **kwargs):
                if path == "/proc/self/ns/net":
                    return layer
                return readlink(path, *args, **kwargs)

            with (patch.object(sys, "argv", [str(PROBE), *args]),
                  patch("os.readlink", side_effect=namespace_link), redirect_stdout(out), redirect_stderr(err),
                  self.assertRaises(SystemExit) as ended):
                runpy.run_path(str(PROBE), run_name="__main__")
            code = ended.exception.code
            if isinstance(code, str):
                # Python prints a string-valued SystemExit to stderr and exits 1.
                self.assertEqual(code, "isolated-wizard-probe-rejected")
                err.write(code + "\n")
                code = 1
            self.assertEqual(out.getvalue(), "")
            self.assertNotIn(CANARY, err.getvalue())
            self.assertIn(err.getvalue(), ("", "isolated-wizard-probe-rejected\n"))
            return code

        def launch(command, **kwargs):
            exe = command[0]
            if str(PROBE) in command:
                self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
                self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
                layer = "inner" if exe == "unshare" else "outer"
                if layer == "inner" and case.startswith("unmapped-"):
                    code = 99 if case == "unmapped-status" else -9
                else:
                    code = entry(layer, command[command.index(str(PROBE)) + 1:])
                exits[layer] = code
                return subprocess.CompletedProcess(command, code)
            if exe in ("mount", "ip"):
                answer = b"[]"
                if command == ["ip", "-j", "link", "show"]:
                    answer = b'[{"ifname":"eth0"}]' if case == "namespace" else b'[{"ifname":"lo"}]'
                return subprocess.CompletedProcess(command, 0, stdout=answer)
            self.assertEqual(exe, "setpriv")
            self.assertEqual(command[-1], "--version")
            major = "161" if board == "x86_64-efi" else "162"
            versions = {str(node): b"v22.0.0", str(browser): f"Mozilla Firefox {major}.0".encode(),
                        str(driver): b"geckodriver 0.37.1"}
            browser_checks.append(command[-2])
            return subprocess.CompletedProcess(command, 0, stdout=versions[command[-2]])

        def staged(prefix, name, subject="closure"):
            if Path(name).name == "ui-sdl.so" and case != "missing-sdl":
                return prefix / name
            return root_path(prefix, name, subject)

        def executable(_prefix, _board, _name):
            if case == "unexpected-error":
                raise RuntimeError(CANARY)
            return ["inert-loader", "inert-tool"]

        def open_path(path, *args, **kwargs):
            if str(path) == "/usr/bin/xkbcomp":
                return BytesIO(b"inert xkb")
            return path_open(path, *args, **kwargs)

        def fake_packages(_board, source, _mode, **_):
            (source / "verified-archives.json").write_text("[]")

        out, err = StringIO(), StringIO()
        with (patch.object(sys, "argv", ["admit.py", board, str(work)]), patch.dict(os.environ, env),
              patch("os.access", return_value=True), patch.object(Path, "open", open_path),
              patch("admit.admit"), patch("noble_inputs.run", side_effect=fake_packages),
              patch("admit.provision"), patch("admit.firmware", return_value=()),
              patch("runtime.root_path", side_effect=staged), patch("runtime.executable", side_effect=executable),
              patch("runtime.verify_linkage"), patch("subprocess.run", side_effect=launch),
              redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as ended):
            admit.main()
        self.assertEqual(exits, {"inner": inner_code, "outer": outer_code}, out.getvalue())
        self.assertEqual(len(browser_checks), 3 if case in ("missing-xkb", "missing-sdl", "unexpected-error") else 0)
        self.assertEqual(ended.exception.code, 1)
        self.assertFalse((work / "admitted").exists())
        self.assertEqual(err.getvalue(), "")
        self.assertNotIn(CANARY, out.getvalue())
        self.assertEqual(len(out.getvalue().splitlines()), 1)
        receipt = json.loads(out.getvalue())
        self.assertEqual((receipt["board"], receipt["status"], receipt["check"]), (board, "blocked", "isolated-preflight"))
        self.assertEqual((receipt["reason"], receipt.get("category")), (reason, category))
