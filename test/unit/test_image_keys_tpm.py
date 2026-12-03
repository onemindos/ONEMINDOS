# SPDX-License-Identifier: Apache-2.0
"""I27: the three tools the Security screen's host reads need are in the Debian image list, swtpm is not."""
import os, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class KeysTpmPackages(unittest.TestCase):
    def test_tools_are_listed_and_swtpm_is_ci_only(self):
        with open(os.path.join(ROOT, "os/rootfs/packages/debian-common.txt")) as f:
            names = {w for line in f if not line.lstrip().startswith("#") for w in line.split()}
        self.assertTrue({"tpm2-tools", "fido2-tools", "nvme-cli"} <= names)
        self.assertFalse({"swtpm", "swtpm-tools"} & names)


if __name__ == "__main__":
    unittest.main()
