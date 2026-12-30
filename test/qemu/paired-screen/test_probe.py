# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from probe import namespace_command, qemu_command, verify_isolation


class Probe(TestCase):
    def test_fresh_loopback_only_namespace(self):
        with patch("probe.namespace", return_value="new"):
            verify_isolation("host", {"lo"}, [{"dev": "lo", "type": "local", "dst": "127.0.0.1"}])
            for parent, links, routes in (("new", {"lo"}, []), ("host", {"lo", "eth0"}, []),
                                          ("host", {"lo"}, [{"dev": "lo", "dst": "default"}]),
                                          ("host", {"lo"}, [{"dev": "lo", "type": "local", "dst": "127.evil"}])):
                with self.subTest(links=links, routes=routes):
                    with self.assertRaises(ValueError):
                        verify_isolation(parent, links, routes)

    def test_board_display_and_single_guest_lan_forward(self):
        for board, video, accel in (("x86_64-efi", "VGA", "kvm"), ("arm64-efi", "virtio-gpu-pci", "tcg,thread=multi")):
            with patch("probe.executable", return_value=["synthetic-qemu"]):
                cmd = qemu_command(board, Path("/synthetic"))
            self.assertIn(video, cmd)
            self.assertEqual(cmd[cmd.index("-accel") + 1], accel)
            self.assertEqual(cmd[cmd.index("-serial") + 1], "none")
            self.assertEqual(cmd[cmd.index("-monitor") + 1], "none")
            self.assertEqual(cmd.count("-nic"), 1)
            self.assertTrue(cmd[cmd.index("-nic") + 1].endswith("restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:18080-:8080"))
            self.assertNotIn("-smbios", cmd)

    def test_probe_gets_fresh_proc_and_has_no_namespace_fallback(self):
        args = namespace_command("boot", "x86_64-efi", "/synthetic", "net:[123]")
        self.assertEqual(args[0], "unshare")
        self.assertTrue({"--user", "--net", "--mount", "--pid", "--fork", "--mount-proc",
                         "--kill-child=SIGKILL"}.issubset(args))
        self.assertEqual(args[-1], "net:[123]")

    def test_shared_browser_requires_reviewed_runner_versions(self):
        import os
        import tempfile

        from probe import browser_tools, TOOL_KEYS

        with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as scratch:
            tools = [Path(scratch) / name for name in ("node", "firefox", "geckodriver")]
            for tool in tools:
                tool.touch(mode=0o700)
            env = dict(zip(TOOL_KEYS, map(str, tools)))
            for board, version in (("x86_64-efi", b"Mozilla Firefox 161.0\n"), ("arm64-efi", b"Mozilla Firefox 162.0\n")):
                with patch("probe.ENV", env), patch("probe.run", side_effect=[b"v22.23.3\n", version, b"geckodriver 0.37.1\n"]):
                    self.assertEqual(browser_tools(board), tuple(str(tool.resolve()) for tool in tools))
            with patch("probe.ENV", env), patch("probe.run", side_effect=[b"v22.23.3\n", b"Mozilla Firefox 162.0\n", b"geckodriver 0.37.0\n"]):
                with self.assertRaises(ValueError):
                    browser_tools("arm64-efi")
