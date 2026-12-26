# SPDX-License-Identifier: Apache-2.0
"""The smoke legs run exactly the serial smoke's cases (founder, 2026-12-03; fast pipeline approved 2026-12-02 on
the condition that coverage equality is proven).

test/qemu/smoke_legs.py holds the one list of smoke cases (SUITES) and the leg assignment (LEGS). These tests prove:
the list and the assignment agree (no case missing, repeated or added, dependent cases never split or reordered);
image.yml's `smoke` matrix runs exactly that assignment with the serial job's commands; and the aggregate `smoke`
check fails on evidence where a case is missing, repeated, unknown or red, or a leg ran nothing. Each mutation test
breaks one thing on purpose and expects the check to say so.
"""
import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "image.yml"
spec = importlib.util.spec_from_file_location("smoke_legs", ROOT / "test" / "qemu" / "smoke_legs.py")
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)

# The serial smoke job on main before the split (run 47159585455 attempt 2): its suites and case ids, written out
# here a second time on purpose, so an edit to SUITES that drops or adds a case cannot also pass this test.
SERIAL_SMOKE = {
    "print": ["PRINT"],
    "firstboot": ["F0", "F1", "F2", "FB1", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "F13", "F37", "F41", "F43", "F40", "F45", "F60", "F61", "F42", "F47", "F48", "F49", "F66", "F72", "F73", "F58", "NW1", "NW2",
                  "NW3", "F34", "F15", "RC1", "F16", "F14", "F17", "F18", "F21", "F23", "F24", "F25", "FP1", "F29", "NS3",
                  "NS1", "F20", "F24b", "F25b", "F19", "F3", "F30", "FP2", "F22", "NW4", "F34r", "F16r", "NS2",
                  "F24c", "F25c", "F74", "F4", "F31", "FP3", "F16u", "F32"],
    "rollback": ["RB0", "RB1", "RB4", "RB2", "RB3"],
    # F39 (CRITERIA-FIRSTBOOT.md section 36, damaged image store) joined powercut.py on train/core-2 (#1658).
    "powercut": ["F26", "F35", "F27", "F33", "F28h", "F28", "F39"],
    "bootlock": ["B1", "B2", "B3", "B4", "B5", "B6"],
}


class TheList(unittest.TestCase):
    def test_the_list_is_the_serial_smoke(self):
        self.assertEqual(list(sl.SUITES), list(SERIAL_SMOKE))
        self.assertEqual({k: v["cases"] for k, v in sl.SUITES.items()}, SERIAL_SMOKE)
        self.assertEqual(len(sl.all_cases()), 85)   # 67 + F39 (section 36) + FB1 (recovery bundle crypto, #1680) + F40 (section 37, #1719) + F41 (section 38) + F42 (section 39) + F43 (section 40) + F45 (section 42) + F47 (section 44, alpha item 9) + F48-F49 (sections 46-47, fix-safety-os) + F58 (section 45, dell-screen) + F60-F61 (section 48, OneRadio) + F66 (section 50, native apps) + F72-F73 (section 51, Calls relay) + RC1 (CRITERIA-RECOVERY.md, design 25c, #1767) + F74 (section 54, #2383)

    def test_the_model_is_consistent(self):
        self.assertEqual(sl.check_model(), [])

    def test_suites_are_never_split(self):
        # Each suite is one harness run on one VM; its cases build on each other's state.
        for leg, suites in sl.LEGS.items():
            for s in suites:
                self.assertIn(s, sl.SUITES, leg)

    def _mutated(self, legs=None, dependent=None, suites=None):
        saved = (sl.LEGS, sl.DEPENDENT, sl.SUITES, sl.ORDER)
        try:
            if legs is not None:
                sl.LEGS = legs
            if dependent is not None:
                sl.DEPENDENT = dependent
            if suites is not None:
                sl.SUITES = suites
                sl.ORDER = list(suites)
            return sl.check_model()
        finally:
            sl.LEGS, sl.DEPENDENT, sl.SUITES, sl.ORDER = saved

    def test_a_missing_suite_fails(self):
        legs = dict(sl.LEGS, powercut=[])
        errs = self._mutated(legs=legs)
        self.assertTrue(any("in no leg" in e for e in errs), errs)
        self.assertTrue(any("runs nothing" in e for e in errs), errs)

    def test_a_repeated_suite_fails(self):
        legs = dict(sl.LEGS, firstboot=["firstboot", "powercut"])
        self.assertTrue(any("more than one leg" in e for e in self._mutated(legs=legs)))

    def test_an_added_suite_fails(self):
        legs = dict(sl.LEGS, bootlock=["bootlock", "wizard"])
        self.assertTrue(any("not in SUITES" in e for e in self._mutated(legs=legs)))

    def test_a_reordered_leg_fails(self):
        legs = dict(sl.LEGS, rollback=["rollback", "print"])
        self.assertTrue(any("reorders" in e for e in self._mutated(legs=legs)))

    def test_a_repeated_case_fails(self):
        suites = copy.deepcopy(sl.SUITES)
        suites["bootlock"]["cases"].append("F26")
        self.assertTrue(any("listed twice" in e for e in self._mutated(suites=suites)))

    def test_a_split_dependent_pair_fails(self):
        # Moving F27 into another suite (as if powercut.py were split in two steps) separates it from F26's box.
        suites = copy.deepcopy(sl.SUITES)
        suites["powercut"]["cases"].remove("F27")
        suites["bootlock"]["cases"].append("F27")
        self.assertTrue(any("F35->F27" in e and "split" in e for e in self._mutated(suites=suites)))

    def test_a_reordered_dependent_pair_fails(self):
        suites = copy.deepcopy(sl.SUITES)
        c = suites["powercut"]["cases"]
        c[0], c[2] = c[2], c[0]   # F27 before F26
        self.assertTrue(any("wrong order" in e for e in self._mutated(suites=suites)))


class TheWorkflow(unittest.TestCase):
    def setUp(self):
        self.doc = yaml.safe_load(WF.read_text(encoding="utf-8"))

    def check(self, doc):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "image.yml"
            p.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
            return sl.check_workflow(p)

    def step(self, doc, name):
        return next(s for s in doc["jobs"]["smoke"]["steps"] if s.get("name") == name)

    def test_image_yml_runs_exactly_the_legs(self):
        self.assertEqual(sl.check_workflow(), [])

    def test_the_check_name_stays_smoke(self):
        gate = self.doc["jobs"]["smoke-gate"]
        self.assertEqual(gate["name"], "smoke")
        self.assertEqual(gate["needs"], ["scope", "smoke"])
        self.assertIn("always()", gate["if"])
        self.assertIn("!github.event.pull_request.draft", gate["if"])
        # The leg job keeps the trusted KVM routing and the draft rule of the serial job.
        legs = self.doc["jobs"]["smoke"]
        # Plus the dispatch input `only` (2026-12-04): the job runs on `all` (every push and pull request) or when
        # `only` names one of its legs.
        # !cancelled() (BUILD ONCE): a failed build job makes the legs that need it fail at their checksum step
        # instead of being skipped; the rest of the condition is the same as before.
        self.assertEqual(legs["if"], "${{ !cancelled() && !github.event.pull_request.draft && needs.scope.outputs.smoke == 'true' && contains(fromJSON("
                                     "'[\"all\",\"firstboot\",\"rollback\",\"powercut\",\"bootlock\"]'), inputs.only || 'all') }}")
        # R530 CAP (image.yml): the legs also wait for the image job (lane 4) and run two at a time on the tank pool;
        # hosted (HOSTED, image.yml) all four at once, as scope reports the route.
        self.assertEqual(legs["needs"], ["scope", "build-rootfs", "build-fixtures", "build-fixtures-grub", "image"])
        self.assertEqual(legs["strategy"]["max-parallel"], "${{ needs.scope.outputs.r530 == 'true' && 2 || 4 }}")
        self.assertIn('"self-hosted","onemind-r530-tank"', legs["runs-on"])

    def test_the_gate_fails_on_a_failed_leg(self):
        run = self.doc["jobs"]["smoke-gate"]["steps"][-1]
        self.assertEqual(run["env"]["LEGS_RESULT"], "${{ needs.smoke.result }}")
        self.assertIn('if [ "$LEGS_RESULT" != success ]', run["run"])
        self.assertIn("python3 -I test/qemu/smoke_legs.py union smoke-evidence", run["run"])

    def test_every_leg_uploads_its_evidence(self):
        up = self.doc["jobs"]["smoke"]["steps"][-1]
        self.assertEqual(up["if"], "always()")
        self.assertEqual(up["with"]["name"], sl.ARTIFACT_PREFIX + "${{ matrix.leg }}")
        for s in sl.SUITES.values():
            self.assertIn(f"out/{s['results']}/results.json", up["with"]["path"])
        self.assertIn("out/smoke-leg.txt", up["with"]["path"])   # keeps out/ the artifact root in a one-suite leg

    def test_moving_a_suite_to_another_leg_fails(self):
        doc = copy.deepcopy(self.doc)
        self.step(doc, "Power cut in the first minute, k3s repair (F26-F28, F33)")["if"] = "matrix.leg == 'firstboot'"
        errs = self.check(doc)
        self.assertTrue(any("leg powercut" in e for e in errs), errs)
        self.assertTrue(any("leg firstboot" in e for e in errs), errs)

    def test_running_a_suite_in_two_legs_fails(self):
        doc = copy.deepcopy(self.doc)
        self.step(doc, "Boot menu lock (B1-B6)")["if"] = "matrix.leg == 'bootlock' || matrix.leg == 'rollback'"
        self.assertTrue(any("leg rollback" in e for e in self.check(doc)))

    def test_a_changed_command_fails(self):
        # The exact line, not a prefix: an extra argument (a debugging flag that stops after F26) is a coverage change.
        for name, change in (("Power cut in the first minute, k3s repair (F26-F28, F33)", lambda r: r + " POWERCUT_ARGS=--only-f26"),
                             ("First boot into OneMind (F0-F4)", lambda r: r.replace("FUPTO=F4", "FUPTO=F2"))):
            doc = copy.deepcopy(self.doc)
            st = self.step(doc, name)
            st["run"] = change(st["run"])
            errs = self.check(doc)
            self.assertTrue(any(name in e for e in errs), (name, errs))

    # ---- BUILD ONCE (test/qemu/CRITERIA.md section 11): a fetched prerequisite is accepted only when it is checked. ----
    def build_step(self, doc, job, name):
        return next(s for s in doc["jobs"][job]["steps"] if s.get("name") == name)

    def test_a_changed_build_command_fails(self):
        for job, name, old, new in (("build-fixtures", "Fixtures", "UPTO=T5", "UPTO=T1"),
                                    ("build-fixtures-grub", "GRUB-route fixtures for the boot menu lock", "SECUREBOOT=0", "SECUREBOOT=1")):
            doc = copy.deepcopy(self.doc)
            st = self.build_step(doc, job, name)
            st["run"] = st["run"].replace(old, new)
            errs = self.check(doc)
            self.assertTrue(any(job in e and "exactly once" in e for e in errs), (job, errs))

    def test_a_leg_that_skips_the_checksum_fails(self):
        doc = copy.deepcopy(self.doc)
        st = self.step(doc, "Fixtures")
        st["with"]["sha256"] = "${{ needs.build-fixtures-grub.outputs.sha256 }}"
        self.assertTrue(any("SHA-256 build-fixtures published" in e for e in self.check(doc)))

    def test_a_wrong_fixture_recipe_or_artifact_id_fails(self):
        for key, value in (("kind", "fixtures-grub"), ("artifact-id", "${{ needs.build-fixtures-grub.outputs.artifact_id }}")):
            doc = copy.deepcopy(self.doc)
            self.step(doc, "Fixtures")["with"][key] = value
            self.assertTrue(any("SHA-256 build-fixtures published" in e for e in self.check(doc)))

    def test_a_leg_without_the_download_fails(self):
        doc = copy.deepcopy(self.doc)
        steps = doc["jobs"]["smoke"]["steps"]
        doc["jobs"]["smoke"]["steps"] = [s for s in steps if (s.get("with") or {}).get("kind") != "fixtures-grub"]
        self.assertTrue(any("bootlock needs grub-fixtures" in e for e in self.check(doc)))

    def test_a_leg_that_does_not_need_its_build_job_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["jobs"]["smoke"]["needs"] = ["build-rootfs", "build-fixtures"]
        self.assertTrue(any("must need build-fixtures-grub" in e for e in self.check(doc)))

    def test_a_build_job_that_skips_the_rootfs_check_fails(self):
        doc = copy.deepcopy(self.doc)
        job = doc["jobs"]["build-fixtures"]
        job["steps"] = [s for s in job["steps"] if s.get("name") != "Rootfs as built once (checksum)"]
        self.assertTrue(any("build-fixtures: must check the rootfs" in e for e in self.check(doc)))

    def test_a_build_job_that_keeps_its_artifact_longer_or_uploads_another_fails(self):
        for key, value, want in (("retention-days", 3, "one day"), ("name", "built-once-other", "exactly one artifact")):
            doc = copy.deepcopy(self.doc)
            up = next(s for s in doc["jobs"]["build-fixtures"]["steps"] if "upload-artifact" in str(s.get("uses", "")))
            up["with"][key] = value
            errs = self.check(doc)
            self.assertTrue(any(want in e for e in errs), (key, errs))

    def test_a_build_job_whose_output_is_not_the_published_checksum_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["jobs"]["build-rootfs"]["outputs"]["sha256"] = "0" * 64
        self.assertTrue(any("build-rootfs: output sha256" in e for e in self.check(doc)))

    def test_fixtures_built_in_the_leg_still_need_the_rootfs_first(self):
        # The old in-leg form stays accepted only with the rootfs built before it.
        doc = copy.deepcopy(self.doc)
        st = self.step(doc, "Fixtures")
        st.pop("uses")
        st.pop("with")
        st["run"] = "make fixtures BOARD=x86_64-efi UPTO=T5 TOOLS=onemind-tools:ci"
        errs = self.check(doc)
        self.assertTrue(any("leg firstboot: firstboot runs before rootfs" in e for e in errs), errs)

    def test_a_dropped_leg_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["jobs"]["smoke"]["strategy"]["matrix"]["leg"] = ["firstboot", "rollback", "powercut"]
        self.assertTrue(any("matrix.leg" in e for e in self.check(doc)))

    def test_bootlock_without_grub_fixtures_fails(self):
        doc = copy.deepcopy(self.doc)
        self.step(doc, "GRUB-route fixtures for the boot menu lock")["if"] = "matrix.leg == 'powercut'"
        errs = self.check(doc)
        self.assertTrue(any("bootlock needs grub-fixtures" in e for e in errs), errs)

    def test_an_unreadable_condition_fails(self):
        doc = copy.deepcopy(self.doc)
        self.step(doc, "Go back to the previous version (RB0-RB4)")["if"] = "matrix.leg != 'bootlock'"
        self.assertTrue(any("unreadable leg condition" in e for e in self.check(doc)))

    def test_a_gate_without_always_fails(self):
        doc = copy.deepcopy(self.doc)
        doc["jobs"]["smoke-gate"]["if"] = "${{ !github.event.pull_request.draft }}"
        self.assertTrue(any("always()" in e for e in self.check(doc)))


class TheGate(unittest.TestCase):
    def evidence(self, root, drop=(), extra=None, fail=None, twice=None, skip_leg=None):
        for leg, suites in sl.LEGS.items():
            if leg == skip_leg:
                continue
            (root / f"{sl.ARTIFACT_PREFIX}{leg}").mkdir(parents=True)
            (root / f"{sl.ARTIFACT_PREFIX}{leg}" / "smoke-leg.txt").write_text(leg + "\n")
            for s in suites:
                d = root / f"{sl.ARTIFACT_PREFIX}{leg}" / sl.SUITES[s]["results"]
                d.mkdir(parents=True)
                rows = [{"test": c, "verdict": "FAIL" if c == fail else "PASS", "detail": ""}
                        for c in sl.SUITES[s]["cases"] if c not in drop]
                if extra and s == extra[0]:
                    rows.append({"test": extra[1], "verdict": "PASS", "detail": ""})
                if twice and s == twice[0]:
                    rows.append({"test": twice[1], "verdict": "PASS", "detail": ""})
                (d / "results.json").write_text(json.dumps({"results": rows}))

    def run_gate(self, **kw):
        with tempfile.TemporaryDirectory() as t:
            self.evidence(Path(t), **kw)
            return sl.union(Path(t))

    def test_full_evidence_passes(self):
        self.assertEqual(self.run_gate(), [])

    def test_a_missing_case_fails(self):
        self.assertTrue(any("did not run ['F27']" in e for e in self.run_gate(drop=("F27",))))

    def test_an_unknown_case_fails(self):
        self.assertTrue(any("not in SUITES ['F99']" in e for e in self.run_gate(extra=("firstboot", "F99"))))

    def test_a_harness_abort_fails(self):
        self.assertTrue(any("HARNESS" in e for e in self.run_gate(extra=("powercut", "HARNESS"))))

    def test_a_case_run_twice_fails(self):
        self.assertTrue(any("ran twice" in e for e in self.run_gate(twice=("bootlock", "F26"))))

    def test_a_red_case_fails(self):
        self.assertTrue(any("did not pass ['B4']" in e for e in self.run_gate(fail="B4")))

    def test_a_leg_with_no_evidence_fails(self):
        self.assertTrue(any("no evidence artifact" in e for e in self.run_gate(skip_leg="powercut")))

    def test_a_suite_that_ran_nothing_fails(self):
        errs = self.run_gate(drop=tuple(sl.SUITES["rollback"]["cases"]))
        self.assertTrue(any("rollback ran no case" in e for e in errs), errs)

    def test_a_wrong_leg_marker_fails(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            self.evidence(root)
            (root / f"{sl.ARTIFACT_PREFIX}powercut" / "smoke-leg.txt").write_text("firstboot\n")
            self.assertTrue(any("names another leg" in e for e in sl.union(root)))

    def test_results_in_the_wrong_leg_fail(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            self.evidence(root)
            stray = root / f"{sl.ARTIFACT_PREFIX}bootlock" / "powercut-x86_64-efi"
            stray.mkdir()
            (stray / "results.json").write_text(json.dumps({"results": []}))
            self.assertTrue(any("not one of its suites" in e for e in sl.union(root)))


if __name__ == "__main__":
    unittest.main()
