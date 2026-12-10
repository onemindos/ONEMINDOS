# SPDX-License-Identifier: Apache-2.0
"""Exercise the package layer selector used by the Debian image build."""
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "os/rootfs/packages"
SELECTOR = PACKAGES / "debian-layer-selection.sh"
BOARDS = ROOT / "os/boards"
LIGHT = "core diagnostics security firmware".split()
FULL = "core diagnostics security rescue knowledge media developer desktop firmware".split()


def run_selector(*args):
    return subprocess.run(["sh", SELECTOR, *args], capture_output=True, text=True)


class DebianPackageLayers(unittest.TestCase):
    def test_main_pc_and_light_node_profiles(self):
        for board, expected in (("x86_64-efi", FULL), ("arm64-efi", LIGHT),
                                ("cloud", LIGHT), ("rpi5", LIGHT[:-1] + ["desktop", "firmware"])):
            with self.subTest(board=board):
                result = run_selector("select", BOARDS / board)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), expected)
        for layer in set(FULL) - {"core", "desktop", "firmware"}:
            self.assertTrue((PACKAGES / f"debian-{layer}.txt").is_file(), layer)

    def test_desktop_list_is_opt_in_and_board_essentials_remain_available(self):
        with tempfile.TemporaryDirectory() as temp:
            layers = Path(temp) / "layers"
            layers.write_text("\n".join(LIGHT) + "\n")
            pc = BOARDS / "x86_64-efi"
            cloud = BOARDS / "cloud"
            self.assertEqual(run_selector("board-packages", pc, layers).stdout, "")
            self.assertEqual(run_selector("board-packages", cloud, layers).stdout.strip(),
                             str(cloud / "packages-debian.txt"))
            layers.write_text("\n".join(FULL) + "\n")
            self.assertEqual(run_selector("board-packages", pc, layers).stdout.strip(),
                             str(pc / "packages-debian.txt"))

    def test_invalid_board_layer_lists_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            profile = Path(temp) / "package-layers-debian"
            for layers, detail in (("core bogus", "Unknown"), ("core core", "Duplicate"),
                                   ("diagnostics firmware", "require the core layer")):
                with self.subTest(layers=layers):
                    profile.write_text(layers + "\n")
                    result = run_selector("select", temp)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(detail, result.stderr)


if __name__ == "__main__":
    unittest.main()
