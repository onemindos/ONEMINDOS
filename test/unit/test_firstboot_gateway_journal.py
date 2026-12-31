# SPDX-License-Identifier: Apache-2.0
"""F2 and F58 put the gateway's journal in the log when 127.0.0.1:8080 does not answer (image schedule runs 50321279744
and 49712404840 had none), and the run's fail-fast setting is the same afterwards. Verdicts are unchanged. Stdlib only."""
import importlib.util, json, os, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot_gwj", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeVM:
    def __init__(self, out=""):
        self.failfast, self.out, self.marks = True, out, []

    def mark(self, m):
        self.marks.append(m)

    def run(self, cmd, timeout):
        return 0, self.out


class GatewayJournal(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()
        self.calls = []
        def fake_diagnose(vm, why):
            self.calls.append(why)
            vm.failfast = False          # what the real diagnose() does
        self.fb.diagnose = fake_diagnose

    def test_diagnose_and_go_on_keeps_fail_fast(self):
        for ff in (True, False):
            vm = FakeVM(); vm.failfast = ff
            self.fb.diagnose_and_go_on(vm, "F2 code=000")
            self.assertEqual(vm.failfast, ff)
        self.assertEqual(self.calls, ["F2 code=000", "F2 code=000"])

    def test_f58_without_an_answer_dumps_the_journal_and_still_fails(self):
        self.fb.send_file = lambda vm, path, text: None
        self.fb.RESULTS.clear()
        out = "F58 d=" + json.dumps({"status": 0, "state": None}) + "\nF58_DONE\n"
        self.fb.f58(FakeVM(out))
        self.assertEqual(self.calls, ["F58 setup status=0"])
        self.assertEqual(self.fb.RESULTS[-1]["verdict"], "FAIL")

    def test_f58_unclaimed_does_not_diagnose(self):
        self.fb.send_file = lambda vm, path, text: None
        self.fb.RESULTS.clear()
        out = "F58 d=" + json.dumps({"status": 200, "state": "unclaimed"}) + "\nF58_DONE\n"
        self.fb.f58(FakeVM(out))
        self.assertEqual(self.calls, [])

    def test_f2_wiring_dumps_only_when_the_code_is_not_200(self):
        src = open(os.path.join(ROOT, "test", "qemu", "firstboot.py"), encoding="utf-8").read()
        main = src[src.index("def main():"):]
        f2 = main.index('record("F2"')
        self.assertIn('if body[1] != "200":\n            diagnose_and_go_on(vm, ', main[f2:main.index("f58(vm)")])


if __name__ == "__main__":
    unittest.main()
