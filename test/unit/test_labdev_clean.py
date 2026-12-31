# SPDX-License-Identifier: Apache-2.0
"""onemind_labdev_clean.py: at boot, the lab side copies of apps (scripts/lab-dev.sh app) go, and nothing else."""
import importlib.util, shutil, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "onemind_labdev_clean", ROOT / "os/rootfs/layers/onemind/usr/lib/onemind/onemind_labdev_clean.py")
clean_mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(clean_mod)


class FakeCluster:
    def __init__(self, ready_after=0, delete_rc=0):
        self.calls, self.ready_after, self.delete_rc = [], ready_after, delete_rc

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        if "/readyz" in argv:
            self.ready_after -= 1
            return SimpleNamespace(returncode=0 if self.ready_after < 0 else 1)
        if "delete" in argv:
            return SimpleNamespace(returncode=self.delete_rc)
        return SimpleNamespace(returncode=0)


class LabDevClean(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.record = self.tmp / "lab-dev-apps"
        self.record.mkdir()
        (self.record / "demo").write_text("docker.io/library/demo:dev\n\n$(reboot)\n")
        (self.record / "Not-An-Id").write_text("docker.io/library/other:dev\n")

    def test_waits_for_k3s_then_deletes_the_labelled_namespaces_and_the_imported_images(self):
        k = FakeCluster(ready_after=2)
        sleeps = []
        self.assertEqual(clean_mod.clean(self.record, run=k, sleep=sleeps.append), 0)
        self.assertEqual(sleeps, [10, 10])
        delete = next(c for c in k.calls if "delete" in c)
        self.assertIn("-l", delete)
        self.assertEqual(delete[delete.index("-l") + 1], "onemind.io/lab-dev=true")
        self.assertFalse(any(a.startswith("app-") for c in k.calls for a in c), "never an app's real namespace")
        removed = [c[-1] for c in k.calls if c[1:5] == ["ctr", "-n", "k8s.io", "images"]]
        self.assertEqual(removed, ["docker.io/library/demo:dev"])  # not the line that is no image ref, not a bad name
        self.assertFalse(self.record.exists())

    def test_the_record_stays_when_k3s_never_answers_or_the_delete_fails(self):
        self.assertEqual(clean_mod.clean(self.record, run=FakeCluster(ready_after=99), sleep=lambda s: None,
                                         wait_s=30), 1)
        self.assertTrue(self.record.exists())
        self.assertEqual(clean_mod.clean(self.record, run=FakeCluster(delete_rc=1), sleep=lambda s: None), 1)
        self.assertTrue((self.record / "demo").exists(), "the next boot tries again")

    def test_a_linked_record_is_not_read(self):
        link = self.tmp / "link"
        link.symlink_to(self.record)
        self.assertEqual(clean_mod.recorded(link), ([], []))


if __name__ == "__main__":
    unittest.main()
