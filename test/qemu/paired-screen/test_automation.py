# SPDX-License-Identifier: Apache-2.0
from pathlib import Path, PurePosixPath
import tempfile
import unittest
from unittest.mock import patch

import admit
from display import mapped_after
from probe import qemu_command
from runtime import link_to, member_path, selected


class Automation(unittest.TestCase):
    def test_prefix_link_boundaries(self):
        path = PurePosixPath("usr/lib/x86_64-linux-gnu/libx.so")
        self.assertTrue(selected(path))
        self.assertFalse(selected(PurePosixPath("usr/libexec/other")))
        self.assertEqual(link_to(path, "/usr/lib/x86_64-linux-gnu/libx.so.1"), "libx.so.1")
        for bad in ("../../../etc/passwd", "/etc/ld.so.preload", "../../../../usr/lib/libbad.so"):
            with self.assertRaises(ValueError):
                link_to(path, bad)
        with self.assertRaises(ValueError):
            member_path("../escape")

    def test_lifecycle_only_and_sdl(self):
        self.assertFalse(mapped_after([(19, 20), (18, 20), (12, 20)], set()))
        self.assertEqual(mapped_after([(19, 20), (19, 21), (17, 20)], set()), {21})
        with patch("probe.executable", return_value=["synthetic-qemu"]):
            cmd = qemu_command("arm64-efi", Path("/fake/image"))
        self.assertEqual(cmd[cmd.index("-display") + 1], "sdl")
        self.assertEqual(cmd[cmd.index("-serial") + 1], "none")
        self.assertNotIn("-vnc", cmd)

    def test_failed_provisioning_cannot_ticket_the_image(self):
        for mode in ("packages", "namespace"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as path:
                state = Path(path).resolve()

                def signed_packages(board, source, *_args, **_kwargs):
                    if mode == "packages":
                        raise ValueError
                    (source / "verified-archives.json").write_text("[]")

                with patch("admit.admit"), patch("admit.noble_inputs.run", side_effect=signed_packages), \
                     patch("admit.provision"), patch("admit.firmware", return_value=()), \
                     patch.dict("os.environ", {"PROBE_NODE": "fake", "PROBE_FIREFOX": "fake", "PROBE_DRIVER": "fake"}), \
                     patch("admit.subprocess.run", side_effect=ValueError) as child:
                    with self.assertRaises(ValueError):
                        admit.run("x86_64-efi", state)
                    self.assertEqual(child.called, mode == "namespace")
                self.assertFalse((state / "admitted").exists())
