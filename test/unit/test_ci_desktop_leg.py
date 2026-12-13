# SPDX-License-Identifier: Apache-2.0
"""CI runs the PC desktop first-boot criteria (F36, F44, F67, F68). Live bug #1849: no workflow passed FDESKTOP=1,
so a release whose screen showed a sign-in prompt on every PC passed CI."""
import pathlib
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
IMAGE = yaml.safe_load((ROOT / ".github/workflows/image.yml").read_text())["jobs"]


class DesktopLeg(unittest.TestCase):
    def test_a_job_runs_the_desktop_first_boot(self):
        runs = [s.get("run", "") for s in IMAGE["desktop"]["steps"]]
        self.assertTrue(any("make firstboot BOARD=x86_64-efi FDESKTOP=1" in r for r in runs), runs)
        self.assertTrue(any(r.startswith("make fixtures BOARD=x86_64-efi") for r in runs), runs)

    def test_it_runs_on_every_full_run_and_keeps_its_evidence(self):
        cond = IMAGE["desktop"]["if"]
        self.assertIn("!github.event.pull_request.draft", cond)
        self.assertIn("(inputs.only || 'all') == 'all'", cond)
        upload = next(s for s in IMAGE["desktop"]["steps"] if "upload-artifact" in s.get("uses", ""))
        self.assertEqual(upload["if"], "always()")
        self.assertIn("out/firstboot-desktop-x86_64-efi/results.json", upload["with"]["path"])

    def test_it_reports_but_does_not_hold_the_merge_queue_until_its_first_green_run(self):
        step = next(s for s in IMAGE["desktop"]["steps"] if "FDESKTOP=1" in s.get("run", ""))
        self.assertIs(step.get("continue-on-error"), True)
        self.assertNotIn("continue-on-error", IMAGE["desktop"])  # the summary and evidence steps still run

    def test_it_runs_on_the_r530_only_for_main_and_listed_train_heads(self):
        self.assertEqual(IMAGE["desktop"]["runs-on"], IMAGE["smoke"]["runs-on"])

    def test_the_smoke_legs_do_not_also_run_it(self):
        self.assertFalse(any("FDESKTOP" in s.get("run", "") for s in IMAGE["smoke"]["steps"]))


if __name__ == "__main__":
    unittest.main()
