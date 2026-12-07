# SPDX-License-Identifier: Apache-2.0
"""T4d applies only where the product keeps local snapshots (test/qemu/CRITERIA.md section 7).

On a board whose shipped layout formats the data partition as ext4 (vm-do, the cloud boards), a T4d BLOCKED with
internal/datasnap's ext4 reason is reported only; on every btrfs board, and for any other outcome, a BLOCKED still
fails the battery's exit status."""
import importlib.util, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXT4_REASON = ("the data disk is ext4, not btrfs: local snapshots need the btrfs layout "
               "(boxes installed before #152 keep ext4)")


def load():
    spec = importlib.util.spec_from_file_location("rt_t4d", os.path.join(ROOT, "test", "qemu", "run-tests.py"))
    rt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rt)
    return rt


class T4dApplies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = load()

    def setUp(self):
        self.rt.RESULTS.clear()

    def test_reason_matches_internal_datasnap(self):
        # The harness keys on the product's own skip text; if datasnap rewords it, this fails instead of the battery
        # quietly treating the new text as "another reason".
        go = open(os.path.join(ROOT, "internal", "datasnap", "datasnap.go")).read()
        self.assertIn('"the data disk is " + t + ", not btrfs:', go)
        self.assertTrue(EXT4_REASON.startswith(self.rt.T4D_EXT4_SKIP))

    def test_board_layouts(self):
        fs = self.rt.board_data_fs
        for b in ("x86_64-efi", "x86_64-efi-rt", "x86_64-efi-nvidia", "cloud-proxmox"):
            self.assertEqual(fs(b), "luks2", b)
        for b in ("vm-do", "vm", "arm64-efi", "rpi5", "cloud"):
            self.assertEqual(fs(b), "ext4", b)
        self.assertIsNone(fs("no-such-board"))

    def test_every_battery_board_has_a_known_layout(self):
        for b in self.rt.BOARDS:
            self.assertIn(self.rt.board_data_fs(b), ("ext4", "luks2"), b)

    def test_reported_only_needs_every_condition(self):
        ok = {"rc": "0", "snap": "", "skip": EXT4_REASON}
        why = self.rt.t4d_reported_only
        self.assertTrue(why("ext4", ok))
        self.assertIsNone(why("luks2", ok), "a btrfs board must PASS T4d: BLOCKED fails there")
        self.assertIsNone(why(None, ok), "an unreadable layout counts as a board where T4d applies")
        self.assertIsNone(why("ext4", dict(ok, rc="1")))
        self.assertIsNone(why("ext4", dict(ok, snap="2026-12-07_pre-update_2_to_3")))
        self.assertIsNone(why("ext4", dict(ok, skip="the data disk is encrypted and still locked: there is no data to snapshot")))
        self.assertIsNone(why("ext4", dict(ok, skip="")))

    def test_exit_status(self):
        rt = self.rt
        rt.record("T4", True, "x")
        rt.record("T4d", "BLOCKED", "no local snapshot", reported_only="ext4 board")
        self.assertTrue(rt.exit_ok(rt.RESULTS))
        self.assertEqual(rt.RESULTS[-1]["reported_only"], "ext4 board")
        rt.record("FW6", "BLOCKED", "no answer")
        self.assertFalse(rt.exit_ok(rt.RESULTS), "a plain BLOCKED still fails")
        rt.RESULTS[:] = [{"test": "T4d", "verdict": "BLOCKED", "detail": "x"}]
        self.assertFalse(rt.exit_ok(rt.RESULTS))
        self.assertFalse(rt.exit_ok([]))
        with self.assertRaises(AssertionError):
            rt.record("T4d", False, "x", reported_only="never on a FAIL")

    def test_criteria_section_7_is_preregistered(self):
        crit = open(os.path.join(ROOT, "test", "qemu", "CRITERIA.md")).read()
        self.assertIn("## 7. Amendment 2026-12-07: when T4d applies", crit)
        import hashlib
        h = hashlib.sha256(crit.encode()).hexdigest()
        reg = open(os.path.join(ROOT, "test", "qemu", "PREREGISTRATION.sha256")).read()
        self.assertTrue(re.search(rf"^{h}  CRITERIA\.md  ", reg, re.M), "CRITERIA.md's current hash is registered")

    def test_summary_shows_reported_only(self):
        spec = importlib.util.spec_from_file_location("summary_t4d", os.path.join(ROOT, "test", "qemu", "summary.py"))
        s = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(s)
        md = s.render({"env": {"board": "vm-do"}, "results": [
            {"test": "T4d", "verdict": "BLOCKED", "detail": "d", "reported_only": "ext4 board"}]})
        self.assertIn("**BLOCKED** (reported only: ext4 board)", md)


if __name__ == "__main__":
    unittest.main()
