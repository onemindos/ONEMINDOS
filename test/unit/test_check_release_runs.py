# SPDX-License-Identifier: Apache-2.0
"""scripts/release/check-release-runs.py (rv9 T2) and the battery.yml Secure Boot step (rv9 T1)."""
import importlib.util, os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("crr", os.path.join(ROOT, "scripts", "release", "check-release-runs.py"))
crr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crr)
SHA = "a" * 40
SB = "Secure Boot and signed UKI (SB1-SB7)"


def run(**o):
    r = {"head_sha": SHA, "status": "completed", "conclusion": "success"}
    r.update(o)
    return r


def jobs(battery="success", image="success", sb="success"):
    return {"jobs": [
        {"name": "image (x86_64-efi)", "conclusion": image, "steps": []},
        {"name": "battery (x86_64-efi) / battery", "conclusion": battery,
         "steps": [{"name": "Checkout", "conclusion": "success"}, {"name": SB, "conclusion": sb}]},
    ]}


class CheckReleaseRuns(unittest.TestCase):
    def test_all_green(self):
        self.assertIsNone(crr.check(SHA, run(), jobs()))

    def test_list_form(self):
        self.assertIsNone(crr.check(SHA, run(), jobs()["jobs"]))

    def test_other_commit(self):
        self.assertIn("not the commit", crr.check(SHA, run(head_sha="b" * 40), jobs()))

    def test_short_sha(self):
        self.assertIn("full commit", crr.check("abc", run(head_sha="abc"), jobs()))

    def test_run_not_success(self):
        self.assertIn("not completed/success", crr.check(SHA, run(conclusion="failure"), jobs()))
        self.assertIn("not completed/success", crr.check(SHA, run(status="in_progress", conclusion=None), jobs()))

    def test_skipped_battery_is_refused(self):
        self.assertIn("battery", crr.check(SHA, run(), jobs(battery="skipped")))

    def test_skipped_image_is_refused(self):
        self.assertIn("image", crr.check(SHA, run(), jobs(image="skipped")))

    def test_no_battery_job(self):
        j = jobs()
        j["jobs"] = j["jobs"][:1]
        self.assertIn("no battery job", crr.check(SHA, run(), j))

    def test_secure_boot_step_skipped_or_failed(self):
        self.assertIn("signed-boot", crr.check(SHA, run(), jobs(sb="skipped")))
        self.assertIn("signed-boot", crr.check(SHA, run(), jobs(sb="failure")))

    def test_no_jobs_list(self):
        self.assertIn("jobs list", crr.check(SHA, run(), None))


class BatterySecureBootBlocks(unittest.TestCase):
    def test_step_has_no_continue_on_error(self):
        text = open(os.path.join(ROOT, ".github", "workflows", "battery.yml"), encoding="utf-8").read()
        m = re.search(r"- name: Secure Boot and signed UKI \(SB1-SB7\)\n(.*?)(?=\n      - name:)", text, re.S)
        self.assertIsNotNone(m, "the Secure Boot step moved; update this test")
        self.assertNotIn("continue-on-error", m.group(1))


if __name__ == "__main__":
    unittest.main()
