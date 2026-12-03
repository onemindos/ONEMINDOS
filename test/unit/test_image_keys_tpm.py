# SPDX-License-Identifier: Apache-2.0
"""I27: the three tools the Security screen's host reads need are in the Debian image list, swtpm is not.

nvme-cli's postinst writes a random NVMe host identity (/etc/nvme/hostnqn, /etc/nvme/hostid) on every install. Left in
the image, two builds of one commit differ (the repro check failed on train/core with equal sizes, different bytes) and
every box from one image shares one NVMe host NQN. The rootfs stage must remove both after the packages are installed."""
import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NVME_IDS = ("/etc/nvme/hostnqn", "/etc/nvme/hostid")


def rootfs_stage() -> str:
    with open(os.path.join(ROOT, "os/rootfs/Containerfile")) as f:
        text = f.read()
    start = text.index("FROM base AS rootfs")
    nxt = re.compile(r"(?m)^FROM ").search(text, start + 1)
    return text[start:nxt.start() if nxt else len(text)]


def removed_paths(stage: str) -> set[str]:
    """Every path an `rm -f` / `rm -rf` in a RUN line of the stage removes (comments skipped)."""
    out: set[str] = set()
    for line in stage.splitlines():
        code = line.split("#", 1)[0] if line.lstrip().startswith("#") else line
        for m in re.finditer(r"\brm -r?f ([^;&|\\]+)", code):
            out.update(m.group(1).split())
    return out


class KeysTpmPackages(unittest.TestCase):
    def test_tools_are_listed_and_swtpm_is_ci_only(self):
        with open(os.path.join(ROOT, "os/rootfs/packages/debian-common.txt")) as f:
            names = {w for line in f if not line.lstrip().startswith("#") for w in line.split()}
        self.assertTrue({"tpm2-tools", "fido2-tools", "nvme-cli"} <= names)
        self.assertFalse({"swtpm", "swtpm-tools"} & names)

    def test_nvme_host_identity_is_not_shipped(self):
        stage = rootfs_stage()
        self.assertTrue(set(NVME_IDS) <= removed_paths(stage),
                        "the rootfs stage must rm -f " + " ".join(NVME_IDS) + " (random per build, shared per image)")

    def test_nvme_ids_are_removed_after_the_packages_are_installed(self):
        stage = rootfs_stage()
        install = stage.index("apt-get install -y $(cat /tmp/onemind/pkgs)")
        removal = stage.index("rm -f /etc/nvme/hostnqn")
        self.assertLess(install, removal)

    def test_the_parser_sees_a_missing_removal(self):
        self.assertFalse(set(NVME_IDS) <= removed_paths("RUN rm -f /etc/machine-id; \\\n    # rm -f /etc/nvme/hostnqn /etc/nvme/hostid\n"))


if __name__ == "__main__":
    unittest.main()
