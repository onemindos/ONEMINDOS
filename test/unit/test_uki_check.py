# SPDX-License-Identifier: Apache-2.0
"""Lane S, part S-E: the light anti-downgrade check (os/gate/onemind-uki-check) and its place in the health gate."""
import importlib.machinery, importlib.util, os, re, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GATE_DIR = os.path.join(ROOT, "os", "gate")
_l = importlib.machinery.SourceFileLoader("uki_check", os.path.join(GATE_DIR, "onemind-uki-check"))
c = importlib.util.module_from_spec(importlib.util.spec_from_loader("uki_check", _l))
_l.exec_module(c)


class Box(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.mod, self.state = os.path.join(self.t.name, "modules"), os.path.join(self.t.name, "state")
        os.makedirs(os.path.join(self.mod, "6.12.5-amd64"))
        os.makedirs(self.state)

    def floor(self, v):
        open(os.path.join(self.state, "uki-floor"), "w").write(v + "\n")

    def rollback(self):
        open(os.path.join(self.state, "rollback-requested"), "w").close()

    def check(self, kernel, version):
        return c.check(kernel, version, self.mod, self.state)


class VersionOrder(unittest.TestCase):
    def test_numbers_compare_as_numbers(self):
        self.assertGreater(c.vkey("2.10"), c.vkey("2.9"))
        self.assertGreater(c.vkey("2026.12.1"), c.vkey("2026.11.30"))
        self.assertEqual(c.vkey("3"), c.vkey("3"))

    def test_empty_has_no_key(self):
        self.assertIsNone(c.vkey(""))
        self.assertIsNone(c.vkey("---"))

    def test_reads_the_version_from_os_release(self):
        with tempfile.NamedTemporaryFile("w", suffix=".osr") as f:
            f.write('ID=debian\nONEMIND_VERSION="2026.12.1"\n'), f.flush()
            self.assertEqual(c.read_version(f.name), "2026.12.1")
        self.assertEqual(c.read_version("/nonexistent/os-release"), "")


class Checks(Box):
    def test_same_snapshot_successor_clears_both_real_release_floors(self):
        successor = "0.1.20261213022944"
        for shipped in ("0.1.20261212155306", "0.1.20261213022943"):
            with self.subTest(shipped=shipped):
                self.floor(shipped)
                self.assertGreater(c.vkey(successor), c.vkey(shipped))
                self.assertTrue(self.check("6.12.5-amd64", successor)[0])
        self.floor(successor)
        self.assertFalse(self.check("6.12.5-amd64", "0.1.20261213022943")[0])

    def test_matching_kernel_and_no_floor_passes(self):
        self.assertTrue(self.check("6.12.5-amd64", "5")[0])

    def test_kernel_not_in_this_root_is_refused(self):
        ok, why = self.check("6.1.0-old", "5")
        self.assertFalse(ok)
        self.assertIn("not the kernel of this root", why)

    def test_empty_kernel_is_refused(self):
        self.assertFalse(self.check("", "5")[0])

    def test_older_version_than_the_floor_is_refused(self):
        self.floor("6")
        ok, why = self.check("6.12.5-amd64", "5")
        self.assertFalse(ok)
        self.assertIn("older than the committed floor 6", why)

    def test_same_or_newer_version_passes(self):
        self.floor("5")
        self.assertTrue(self.check("6.12.5-amd64", "5")[0])
        self.assertTrue(self.check("6.12.5-amd64", "10")[0])

    def test_owner_rollback_allows_the_older_version(self):
        self.floor("6")
        self.rollback()
        ok, why = self.check("6.12.5-amd64", "5")
        self.assertTrue(ok)
        self.assertIn("rollback", why)

    def test_rollback_does_not_excuse_a_wrong_kernel(self):
        self.floor("6")
        self.rollback()
        self.assertFalse(self.check("6.1.0-old", "5")[0])

    def test_unreadable_version_is_let_through(self):
        self.floor("6")
        self.assertTrue(self.check("6.12.5-amd64", "unknown")[0])
        self.assertTrue(self.check("6.12.5-amd64", "")[0])

    def test_check_changes_nothing(self):
        self.floor("6")
        self.rollback()
        self.check("6.12.5-amd64", "5")
        self.assertEqual(c.read_floor(self.state), "6")
        self.assertTrue(os.path.exists(os.path.join(self.state, "rollback-requested")))


class Record(Box):
    def test_first_commit_sets_the_floor(self):
        c.record("4", self.state)
        self.assertEqual(c.read_floor(self.state), "4")

    def test_floor_only_goes_up(self):
        self.floor("6")
        c.record("5", self.state)
        self.assertEqual(c.read_floor(self.state), "6")
        c.record("7", self.state)
        self.assertEqual(c.read_floor(self.state), "7")

    def test_rollback_lowers_the_floor_once_and_is_used_up(self):
        self.floor("6")
        self.rollback()
        c.record("5", self.state)
        self.assertEqual(c.read_floor(self.state), "5")
        self.assertFalse(os.path.exists(os.path.join(self.state, "rollback-requested")))
        self.assertFalse(self.check("6.12.5-amd64", "4")[0])   # the next downgrade is refused again

    def test_unknown_version_never_touches_the_floor(self):
        self.floor("6")
        c.record("unknown", self.state)
        self.assertEqual(c.read_floor(self.state), "6")


class GateWiring(unittest.TestCase):
    """The gate is bash and only a boot test runs it; here we prove it is wired and parses."""
    gate = open(os.path.join(GATE_DIR, "onemind-health-gate")).read()

    def test_gate_and_check_parse(self):
        subprocess.run(["bash", "-n", os.path.join(GATE_DIR, "onemind-health-gate")], check=True)
        subprocess.run(["python3", "-I", "-m", "py_compile", os.path.join(GATE_DIR, "onemind-uki-check")], check=True)

    def test_commit_runs_the_check_before_mark_good_and_records_after(self):
        body = re.search(r"^commit\(\) \{.*?^\}", self.gate, re.S | re.M).group(0)
        self.assertLess(body.index("uki_check"), body.index("rauc status mark-good booted"))
        self.assertLess(body.index("rauc status mark-good booted"), body.index("uki_record"))
        self.assertIn("return 1", body.split("rauc status mark-good booted")[0])      # a refusal never reaches mark-good

    def test_trial_fails_stage_g9_before_the_version_match(self):
        t = self.gate[self.gate.index("trial)"):]
        self.assertLess(t.index("G9"), t.index("G7"))

    def test_check_is_silent_off_the_uki_route(self):
        # No marker file: exit 0 without reading anything.
        env = dict(os.environ, ONEMIND_UKI_ROUTE_MARKER="/nonexistent/uki-route")
        r = subprocess.run(["python3", "-I", os.path.join(GATE_DIR, "onemind-uki-check"), "check"], env=env,
                           capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
