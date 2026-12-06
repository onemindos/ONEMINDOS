# SPDX-License-Identifier: Apache-2.0
"""The box's own screen (founder "Not built" list): passkeys on the Dell's screen and the box code while the kiosk is
on. F58 (CRITERIA-FIRSTBOOT.md section 45) checks a booted image; this pins its judge and its wiring."""
import hashlib, importlib.util, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def rd(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GOOD = {
    "a": {"rules": True, "pkg_udev": True, "imports_fido_id": True, "token_env": True, "helper": True},
    "b": {"uaccess_rule": True, "kiosk_flag": True, "seat_session_active": True},
    "c": {"allow_localhost": True, "kiosk_url": "http://localhost:8080/?kiosk=1"},
    "d": {"status": 200, "state": "unclaimed"},
    "e": {"root_options": 403, "root_reason": "home_network_required", "root_screen": 404},
    "f": {"screen_options": 200, "challenge": True, "screen_status": 200, "no_store": True, "six_digits": True,
          "matches_file": True},
    "g": {"root_screen": 404, "no_digits": True},
}


def changed(part, **kv):
    return {**GOOD, part: {**GOOD[part], **kv}}


class F58(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()

    def test_preregistered_before_and_wired_after_f2(self):
        crit = rd("test", "qemu", "CRITERIA-FIRSTBOOT.md")
        self.assertIn("## 45. Amendment (2026-12-06): F58", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md",
                      rd("test", "qemu", "PREREGISTRATION.sha256"))
        src = rd("test", "qemu", "firstboot.py")
        main = src[src.index("def main():"):]
        self.assertLess(main.index('record("F2"'), main.index("f58(vm)"))
        # before every check that can create an account or touch the identity tables
        for later in ("f5(vm)", "f15(vm)", "f47(vm, token)"):
            self.assertLess(main.index("f58(vm)"), main.index(later), later)

    def test_all_facts_true_passes(self):
        checks, pre = self.fb.f58_judge(GOOD)
        self.assertTrue(pre)
        self.assertTrue(all(checks.values()), checks)

    def test_each_fact_can_fail_it(self):
        cases = [
            changed("a", pkg_udev=False), changed("a", helper=False), changed("a", imports_fido_id=False),
            changed("b", uaccess_rule=False), changed("b", seat_session_active=False),
            changed("c", allow_localhost=False), changed("c", kiosk_url="http://127.0.0.1:8080/?kiosk=1"),
            changed("e", root_options=200), changed("e", root_reason=None), changed("e", root_screen=200),
            changed("f", screen_status=404), changed("f", no_store=False), changed("f", six_digits=False),
            changed("f", matches_file=False), changed("f", screen_options=403),
            changed("g", root_screen=200), changed("g", no_digits=False),
        ]
        for facts in cases:
            checks, _ = self.fb.f58_judge(facts)
            self.assertFalse(all(checks.values()), facts)

    def test_no_kiosk_flag_checks_the_rule_only_and_a_claimed_box_is_a_precondition_failure(self):
        checks, _ = self.fb.f58_judge(changed("b", kiosk_flag=False, seat_session_active=None))
        self.assertTrue(all(checks.values()), checks)
        _, pre = self.fb.f58_judge(changed("d", state="ready"))
        self.assertFalse(pre)
        checks, pre = self.fb.f58_judge({})
        self.assertFalse(pre or all(checks.values()))

    def test_the_probe_runs_as_the_screen_account_without_pam(self):
        probe = self.fb.F58_PROBE
        self.assertIn('"setpriv", "--reuid=onemind-kiosk", "--regid=onemind-kiosk", "--clear-groups"', probe)
        self.assertIsNone(re.search(r"\bsu\b|runuser|sudo", probe))


if __name__ == "__main__":
    unittest.main()
