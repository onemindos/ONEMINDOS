# SPDX-License-Identifier: Apache-2.0
"""T10r on the signed-UKI route goes through the owner's rollback (test/qemu/CRITERIA.md section 10).

The booted proof is the nightly battery (T10g, T10r, T10m). This runs the harness's own guest commands in a local
shell against a temporary state folder, and the gate's real anti-downgrade check (os/gate/onemind-uki-check) on what
they leave: the marker the battery writes must be the one internal/host/rollback.go writes, and the gate must accept
it once and lower the floor."""
import hashlib, importlib.machinery, importlib.util, os, re, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RT_PATH = os.path.join(ROOT, "test", "qemu", "run-tests.py")


def read(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


def load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ShellVM:
    """Stands in for the guest: runs each command in a local POSIX shell, like vm.run() over the serial console."""
    def run(self, cmd, timeout=60):
        r = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout + r.stderr


class OwnerRollbackMarker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = load("rt_t10", RT_PATH)
        cls.uki = load("uki_check_t10", os.path.join(ROOT, "os", "gate", "onemind-uki-check"))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = self.tmp.name
        self.saved = (self.rt.UKI_FLOOR, self.rt.ROLLBACK_REQUESTED)
        self.rt.UKI_FLOOR = os.path.join(self.state, "uki-floor")
        self.rt.ROLLBACK_REQUESTED = os.path.join(self.state, "rollback-requested")
        self.addCleanup(self.restore)
        self.vm = ShellVM()

    def restore(self):
        self.rt.UKI_FLOOR, self.rt.ROLLBACK_REQUESTED = self.saved

    def test_paths_are_the_gate_and_daemon_paths(self):
        self.assertEqual(self.saved[0], os.path.join(self.uki.STATE, "uki-floor"))
        self.assertEqual(self.saved[1], "/data/onemind/rollback-requested")
        go = read("internal", "host", "rollback.go")
        self.assertIn('const RollbackRequested = "rollback-requested"', go)
        self.assertIn('writeMarker(c, RollbackRequested, "version="+version)', go)
        self.assertIn('fmt.Fprintf(f, "%s %s\\n", time.Now().UTC().Format(time.RFC3339), fields)', go)

    def test_marker_has_the_daemon_format_and_no_tmp_left(self):
        self.rt.write_rollback_requested(self.vm, "2")
        with open(self.rt.ROLLBACK_REQUESTED) as f:
            body = f.read()
        self.assertRegex(body, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ version=2\n$")
        self.assertFalse(os.path.exists(self.rt.ROLLBACK_REQUESTED + ".tmp"))
        self.assertTrue(self.rt.rollback_marker_present(self.vm))

    def test_floor_reads(self):
        self.assertEqual(self.rt.uki_floor(self.vm), "")
        with open(self.rt.UKI_FLOOR, "w") as f:
            f.write("7\n")
        self.assertEqual(self.rt.uki_floor(self.vm), "7")
        self.assertFalse(self.rt.rollback_marker_present(self.vm))

    def test_gate_refuses_without_the_marker_then_accepts_it_once(self):
        # T10g: the floor is the naive version 7 and version 2 is refused with the text T10g looks for.
        mods = os.path.join(self.state, "modules")
        os.makedirs(os.path.join(mods, "6.12.0"))
        with open(self.rt.UKI_FLOOR, "w") as f:
            f.write("7\n")
        ok, why = self.uki.check("6.12.0", "2", modules=mods, state=self.state)
        self.assertFalse(ok)
        self.assertTrue(f"fail G9: {why}".startswith("fail G9: version 2 is older than the committed floor 7 "))
        # T10r: the owner's marker as the battery writes it lets version 2 commit.
        self.rt.write_rollback_requested(self.vm, "2")
        ok, why = self.uki.check("6.12.0", "2", modules=mods, state=self.state)
        self.assertTrue(ok, why)
        # T10m: the commit's record uses the marker up and the floor is 2.
        self.uki.record("2", state=self.state)
        self.assertFalse(self.rt.rollback_marker_present(self.vm))
        self.assertEqual(self.rt.uki_floor(self.vm), "2")
        self.assertFalse(self.uki.check("6.12.0", "1", modules=mods, state=self.state)[0])


class HarnessShape(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = read("test", "qemu", "run-tests.py")
        cls.t10 = src[src.index('if want("T10"):'):src.index("datafail(vm)", src.index('if want("T10"):'))]

    def test_t10r_assertion_is_unchanged(self):
        self.assertIn('record("T10r", rc2 == 0 and g2 == ("mark-good", tgt, "2"), f"recovery install rc={rc2} result={g2}")',
                      self.t10)

    def test_refusal_marker_and_check_only_on_the_uki_route_in_order(self):
        t = self.t10
        efi = [m.start() for m in re.finditer(r'if vm\.route\.name == "efi":', t)]
        self.assertEqual(len(efi), 2)
        g, w, r, m = (t.index('record("T10g"'), t.index("write_rollback_requested(vm, \"2\")"),
                      t.index('record("T10r"'), t.index('record("T10m"'))
        self.assertTrue(efi[0] < g < w < r < efi[1] < m)
        # T10g keeps the anti-downgrade assertion: mark-bad with the G9 text, back on the naive slot and version.
        self.assertIn('g0 == ("mark-bad", tgt, "2")', t)
        self.assertIn('f"fail G9: version 2 is older than the committed floor {g[2]} " in refused', t)
        self.assertIn('g0b == ("committed-boot", g[1], g[2])', t)
        self.assertIn('not marker_left and floor2 == "2"', t)

    def test_criteria_section_10_is_preregistered(self):
        crit = read("test", "qemu", "CRITERIA.md")
        self.assertIn("## 10. Amendment 2026-12-13: T10r on the signed-UKI route goes through the owner's rollback", crit)
        for tid in ("T10g", "T10r", "T10m"):
            self.assertRegex(crit, rf"\n\| {tid} \|")
        h = hashlib.sha256(crit.encode()).hexdigest()
        reg = read("test", "qemu", "PREREGISTRATION.sha256")
        self.assertTrue(re.search(rf"^{h}  CRITERIA\.md  ", reg, re.M), "CRITERIA.md's current hash is registered")


if __name__ == "__main__":
    unittest.main()
