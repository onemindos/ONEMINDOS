# SPDX-License-Identifier: Apache-2.0
"""CRITERIA-DATAFAIL.md section 5 (founder decision 2026-12-19, epic #2454): only image.yml's pull_request and
merge_group runs split TD1-TD3 into their own datafail leg. The nightly, pushes and dispatches keep the section 1 full
order: T0-T5, then TD1-TD3 on the same disk and VM. The release run (security-nightly.yml) has legs of its own since
section 6 (WO-142): test_release_legs.py."""
import hashlib
import importlib.util
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
QEMU = ROOT / "test" / "qemu"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bl = load_module("battery_legs_df", QEMU / "battery_legs.py")
rt = load_module("run_tests_df", QEMU / "run-tests.py")

FULL_TESTS = {"label": "tests", "board": "x86_64-efi", "upto": "T5", "runner": "ubuntu-24.04", "part": "tests",
              "firstboot": False, "firewall": False}


def wf(name):
    return yaml.safe_load((WF / name).read_text())


class Matrix(unittest.TestCase):
    def test_nightly_pushes_and_dispatches_keep_the_full_order(self):
        for event in ("schedule", "push", "workflow_dispatch", ""):
            for full in (False, True):
                with self.subTest(event=event, full=full):
                    rows = bl.matrices(full, "all", event)["battery"]
                    tests = [r for r in rows if r["part"] in ("tests", "datafail")]
                    self.assertEqual(tests, [FULL_TESTS])   # one leg, no datafail key: image.yml passes 'after'
        self.assertEqual(bl.matrices(False, "battery-tests", "workflow_dispatch")["battery"], [FULL_TESTS])

    def test_pull_requests_and_the_merge_queue_split(self):
        for event in ("pull_request", "merge_group"):
            with self.subTest(event=event):
                rows = bl.matrices(False, "all", event)["battery"]
                self.assertEqual([r["label"] for r in rows], ["boot", "tests", "datafail"])
                tests, datafail = rows[1], rows[2]
                self.assertEqual(tests, {**FULL_TESTS, "datafail": "skip"})
                self.assertEqual(datafail, {**FULL_TESTS, "label": "datafail", "part": "datafail"})
                # Same fixtures as the tests leg: same board, upto, runner, no first boot or firewall of its own.
                self.assertEqual(bl.matrices(False, "all", event)["secureboot"], bl.matrices(False, "all")["secureboot"])

    def test_image_yml_passes_the_event_and_the_mode(self):
        jobs = wf("image.yml")["jobs"]
        legs = next(s for s in jobs["scope"]["steps"] if s.get("id") == "legs")
        self.assertIn('--event "$GITHUB_EVENT_NAME"', legs["run"])
        self.assertEqual(jobs["battery"]["with"]["datafail"], "${{ matrix.datafail || 'after' }}")
        # The hosted cap fits boot, tests and datafail (or boot, tests and arm64-efi on a full dispatch).
        self.assertEqual(jobs["battery"]["strategy"]["max-parallel"],
                         "${{ needs.scope.outputs.r530 == 'true' && 1 || 3 }}")
        for full in (False, True):
            for event in ("pull_request", "schedule"):
                if full and event == "pull_request":
                    continue   # a full run is a dispatch: never split
                self.assertLessEqual(len(bl.matrices(full, "all", event)["battery"]), 3)


class BatteryWorkflow(unittest.TestCase):
    def test_the_default_is_the_full_order_and_only_a_tests_leg_may_skip(self):
        d = wf("battery.yml")
        on = d.get(True) or d["on"]
        self.assertEqual(on["workflow_call"]["inputs"]["datafail"]["default"], "after")
        self.assertNotIn("datafail", on["workflow_dispatch"]["inputs"])   # a dispatch of battery.yml is always full
        steps = d["jobs"]["battery"]["steps"]
        check = next(s for s in steps if s.get("name") == "Check the part input")["run"]
        self.assertIn("after/*|skip/tests)", check)
        battery = next(s for s in steps if str(s.get("name", "")).startswith("Battery up to"))
        self.assertEqual(battery["env"]["DATAFAIL"],
                         "${{ inputs.part == 'datafail' && 'only' || inputs.datafail || 'after' }}")
        self.assertIn('DATAFAIL="$DATAFAIL"', battery["run"])

    def test_a_dispatch_without_the_input_runs_the_full_order_and_bad_values_fail_closed(self):
        """A direct workflow_dispatch of battery.yml has no datafail input, and GitHub gives an absent input as ''. That
        must mean the full order (section 1) in both the check step and the make call; any other value still fails."""
        import subprocess
        from test_ci_hosted_to_droplets import evaluate
        steps = wf("battery.yml")["jobs"]["battery"]["steps"]
        check = next(s for s in steps if s.get("name") == "Check the part input")
        battery = next(s for s in steps if str(s.get("name", "")).startswith("Battery up to"))
        block = check["run"][check["run"].index('case "$DATAFAIL/$PART"'):]
        block = block[:block.index("esac") + 4]
        modes = load_module("rt_modes", ROOT / "test" / "qemu" / "run-tests.py").DATAFAIL_MODES

        def resolved(event, inputs):
            return (evaluate(check["env"]["DATAFAIL"], event, inputs=inputs),
                    evaluate(battery["env"]["DATAFAIL"], event, inputs=inputs))

        def accepted(value, part):
            r = subprocess.run(["bash", "-c", block], env={"DATAFAIL": value, "PART": part},
                               capture_output=True, text=True, timeout=10)
            return r.returncode == 0

        # Omitted (a direct dispatch: there is no datafail input at all), for every part a dispatch may name.
        for part in ("all", "tests", "boot", "secureboot", "datafail"):
            with self.subTest(dispatch_part=part):
                checked, made = resolved("workflow_dispatch", {"part": part})
                self.assertEqual(checked, "after")
                self.assertTrue(accepted(checked, part))
                self.assertEqual(made, "only" if part == "datafail" else "after")
                self.assertIn(made, modes)   # never an empty --datafail for make and run-tests.py
        # workflow_call from image.yml: the split values pass, and the caller's value is what reaches make.
        for value, part, made in (("after", "tests", "after"), ("skip", "tests", "skip"), ("after", "datafail", "only")):
            with self.subTest(call=(value, part)):
                checked, got = resolved("pull_request", {"part": part, "datafail": value})
                self.assertEqual(checked, value)
                self.assertTrue(accepted(checked, part))
                self.assertEqual(got, made)
        # Fail closed: a misspelt value, or skip on any leg but tests.
        for value, part in (("bogus", "tests"), ("only", "tests"), ("skip", "all"), ("skip", "boot"), ("skip", "datafail")):
            with self.subTest(bad=(value, part)):
                checked, _ = resolved("pull_request", {"part": part, "datafail": value})
                self.assertFalse(accepted(checked, part))

    def test_nightly_and_release_callers_never_use_this_split(self):
        for name in ("nightly.yml", "security-nightly.yml"):
            for job_name, job in wf(name)["jobs"].items():
                if str(job.get("uses", "")).endswith("workflows/battery.yml"):
                    with self.subTest(wf=name, job=job_name):
                        w = job.get("with", {})
                        self.assertNotIn("datafail", w)
                        self.assertNotEqual(w.get("part"), "datafail")


    def test_the_nightly_keeps_its_full_order_battery(self):
        # The founder's decision of 2026-12-26 is for releases only: nightly.yml still runs T0-T10, then TD1-TD3, as one job.
        self.assertEqual(wf("nightly.yml")["jobs"]["debian-full"], {
            "needs": "place-inputs", "uses": "./.github/workflows/battery.yml",
            "with": {"board": "x86_64-efi", "upto": "T10", "leg": "debian",
                     "places_id": "${{ needs.place-inputs.outputs.artifact_id }}"}})


class Harness(unittest.TestCase):
    def test_after_is_the_default_and_the_section_1_order(self):
        self.assertEqual(rt.DATAFAIL_MODES[0], "after")
        src = (QEMU / "run-tests.py").read_text()
        self.assertIn('ap.add_argument("--datafail", default="after", choices=DATAFAIL_MODES)', src)
        want, nas, td = rt.plan("T5", "after")
        self.assertTrue(all(want(t) for t in rt.ORDER[:rt.ORDER.index("T5") + 1]))
        self.assertTrue(nas and td)
        want, nas, td = rt.plan("T10", "after")
        self.assertTrue(all(want(t) for t in rt.ORDER) and td)
        want, nas, td = rt.plan("T1", "after")   # arm64-efi: no TD, as before
        self.assertFalse(td or nas)

    def test_skip_drops_only_the_data_failure_tests(self):
        want, nas, td = rt.plan("T5", "skip")
        self.assertTrue(all(want(t) for t in rt.ORDER[:rt.ORDER.index("T5") + 1]))
        self.assertTrue(nas)
        self.assertFalse(td)

    def test_only_runs_t1_then_the_data_failure_tests(self):
        want, nas, td = rt.plan("T5", "only")
        self.assertEqual([t for t in rt.ORDER if want(t)], ["T1"])
        self.assertFalse(nas)
        self.assertTrue(td)
        with self.assertRaises(ValueError):
            rt.plan("T1", "only")
        with self.assertRaises(ValueError):
            rt.plan("T5", "sometimes")

    def test_a_datafail_leg_without_all_three_cases_fails(self):
        row = lambda t: {"test": t, "verdict": "PASS", "detail": ""}
        self.assertTrue(rt.datafail_complete([row("T0"), row("T1"), row("TD1"), row("TD2"), row("TD3")]))
        self.assertFalse(rt.datafail_complete([row("T0"), row("T1"), row("TD1"), row("TD2")]))
        self.assertFalse(rt.datafail_complete([row("TD1"), row("TD2"), row("TD3"), row("TD3")]))
        src = (QEMU / "run-tests.py").read_text()
        finish = src[src.index("def finish("):src.index("if __name__")]
        self.assertIn('if a.datafail == "only" and not datafail_complete(RESULTS):', finish)
        self.assertLess(finish.index("datafail_complete"), finish.index("exit_ok(RESULTS)"))

    def test_make_passes_the_mode_with_the_full_order_by_default(self):
        mk = (ROOT / "Makefile").read_text()
        self.assertRegex(mk, r"(?m)^DATAFAIL \?= after$")
        self.assertIn("--datafail $(DATAFAIL)", mk)


class Criteria(unittest.TestCase):
    def test_the_amendment_is_registered_and_sections_1_to_4_are_unchanged(self):
        text = (QEMU / "CRITERIA-DATAFAIL.md").read_text()
        reg = (QEMU / "PREREGISTRATION.sha256").read_text()
        self.assertIn(hashlib.sha256(text.encode()).hexdigest() + "  CRITERIA-DATAFAIL.md", reg)
        head, sep, amendment = text.partition("\n## 5. Amendment 2026-12-19")
        self.assertTrue(sep)
        # Sections 1-4 are exactly the text registered on 2026-12-03 (the section 4 amendment).
        self.assertIn(hashlib.sha256(head.encode()).hexdigest() + "  CRITERIA-DATAFAIL.md", reg)
        self.assertIn("pull_request", amendment)
        self.assertIn("merge_group", amendment)
        self.assertIn("A release needs a green full-order run", amendment)
        # Section 5 is exactly the text registered on 2026-12-19; section 6 (WO-142) only adds to it.
        before, sep, release = text.partition("\n## 6. Amendment 2026-12-26")
        self.assertTrue(sep)
        self.assertIn(hashlib.sha256(before.encode()).hexdigest() + "  CRITERIA-DATAFAIL.md", reg)
        self.assertIn("battery-x86_64-efi", release)
        words = " ".join(release.split())
        self.assertIn('Zeus answered on December 26, 2026: "yes run it in three parts"', words)
        self.assertIn("**A release needs all three parts green, together covering every case of the full order", words)
        self.assertIn("**Every other run keeps the full order as §5 says:**", words)
        self.assertIsNone(re.search(r"\n## [7-9]\.", text))


if __name__ == "__main__":
    unittest.main()
