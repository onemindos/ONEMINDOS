# SPDX-License-Identifier: Apache-2.0
"""The x86_64-efi battery's Secure Boot part runs as parallel legs with exactly the single job's cases (founder,
2026-12-04: make the long VM batteries fast for the trains; fast pipeline approved 2026-12-02 on proven coverage
equality). Same pattern as test_smoke_legs.py.

test/qemu/battery_legs.py holds the one list of Secure Boot cases and the leg assignment. These tests prove: the list
is the single job's list (written out a second time here); every case is in exactly one leg and a UKI-route chain is
never split; the legs run with the single job's flags (part secureboot, Secure Boot on, x86_64-efi to T5) on the same
runners; the boot and tests rows are the rows image.yml had; the dispatch input `only` picks one leg and leaves push
and pull-request runs as they were; the aggregate `battery-secureboot` check and the merge gate fail on a red leg.
"""
import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bl = _load("battery_legs", "test/qemu/battery_legs.py")
sl = _load("smoke_legs", "test/qemu/smoke_legs.py")
gate = _load("ci_gate", "scripts/ci-gate.py")
crr = _load("check_release_runs", "scripts/release/check-release-runs.py")

# The single Secure Boot job on main before the split (run 47237421807, job 144721104805): every case id it wrote.
SINGLE_JOB = {"secureboot": ["SB1", "SB2", "SB3", "SB4", "SB5", "SB6", "SB7", "SB8", "SB9"],
              "ukiflows": ["U1", "U2", "U3", "U4", "U5"],
              "rescue": ["RS1", "RS2", "RS3", "RS4", "RS5"]}
# The rows image.yml's `battery` matrix had before the rows moved to battery_legs.py (main at ccd7595df).
OLD_ROWS = [{"board": "x86_64-efi", "upto": "T5", "runner": "ubuntu-24.04", "part": "boot", "firstboot": True, "firewall": True},
            {"board": "x86_64-efi", "upto": "T5", "runner": "ubuntu-24.04", "part": "tests", "firstboot": False, "firewall": False}]
# The vm-do row ({"board": "vm-do", "upto": "T5", "runner": "ubuntu-24.04", "part": "all", "firstboot": False,
# "firewall": False}) left on 2026-12-08: the founder stopped every cloud image build (CRITERIA.md section 8). The
# arm64-efi row is the old one, unchanged.
OLD_TIER3 = [{"board": "arm64-efi", "upto": "T1", "runner": "ubuntu-24.04-arm", "part": "all", "firstboot": True, "firewall": False}]


CLOUD_BOARDS = ("vm-do", "cloud", "cloud-aws", "cloud-azure", "cloud-gcp", "cloud-hetzner", "cloud-proxmox")


def load(name):
    return yaml.safe_load((WF / name).read_text())


def without_label(rows):
    return [{k: v for k, v in r.items() if k != "label"} for r in rows]


class TheList(unittest.TestCase):
    def test_the_list_is_the_single_job(self):
        self.assertEqual(bl.SB_CASES, SINGLE_JOB["secureboot"])
        self.assertEqual([c for ch in bl.UKI_CHAINS for c in ch], SINGLE_JOB["ukiflows"])
        self.assertEqual(bl.RESCUE_CASES, SINGLE_JOB["rescue"])
        self.assertEqual(sorted(bl.all_cases()), sorted(c for v in SINGLE_JOB.values() for c in v))
        self.assertEqual(len(bl.all_cases()), 19)

    def test_the_harness_chains_are_the_units(self):
        # ukiflows.py runs three chains; a chain is one VM and one disk, so the legs may only take whole chains.
        text = (ROOT / "test/qemu/ukiflows.py").read_text()
        self.assertIn('run_chain("chain1", ("U1", "U2")', text)
        self.assertIn('run_chain("chain2", ("U3", "U4")', text)
        self.assertIn('run_chain("chain3", ("U5",)', text)
        # secureboot.py boots every SB case from its own fresh disk copy, so SB cases are independent units.
        sb = (ROOT / "test/qemu/secureboot.py").read_text()
        self.assertIn('ap.add_argument("--only"', sb)
        for c in bl.SB_CASES:
            self.assertTrue(f'"{c}" in want' in sb or f'tid in want' in sb, c)

    def test_every_case_in_exactly_one_leg(self):
        self.assertEqual(bl.check_model(), [])
        seen = [c for units in bl.SECUREBOOT_LEGS.values() for u in units for c in bl.unit_cases(u)]
        self.assertEqual(sorted(seen), sorted(bl.all_cases()))
        self.assertEqual(len(seen), len(set(seen)))

    def _mutated(self, legs):
        saved = bl.SECUREBOOT_LEGS
        try:
            bl.SECUREBOOT_LEGS = legs
            return bl.check_model()
        finally:
            bl.SECUREBOOT_LEGS = saved

    def test_a_missing_unit_fails(self):
        legs = copy.deepcopy(bl.SECUREBOOT_LEGS)
        legs["2"].remove("SB7")
        self.assertTrue(any("SB7 is in no" in e for e in self._mutated(legs)))

    def test_a_repeated_unit_fails(self):
        legs = copy.deepcopy(bl.SECUREBOOT_LEGS)
        legs["1"].append("SB7")
        self.assertTrue(any("SB7 is in 2" in e for e in self._mutated(legs)))

    def test_a_split_chain_fails(self):
        legs = copy.deepcopy(bl.SECUREBOOT_LEGS)
        legs["3"] = ["U1", "U2", "U3+U4"]
        errs = self._mutated(legs)
        self.assertTrue(any("U1+U2 is in no" in e for e in errs), errs)
        self.assertTrue(any("not a unit" in e for e in errs), errs)

    def test_legs_fit_beside_the_tests_leg(self):
        # Measured: the single Secure Boot job 133 min, the tests leg 100 min (the floor of the run now). Every Secure
        # Boot leg must stay well under the tests leg, so it never becomes the slowest job again.
        for leg in bl.SECUREBOOT_LEGS:
            self.assertLessEqual(bl.leg_minutes(leg), 75, leg)
        self.assertAlmostEqual(sum(bl.MINUTES.values()) + bl.LEG_BASE_MINUTES, 133.4, delta=1.5)


class Select(unittest.TestCase):
    def test_empty_cases_run_everything_as_before(self):
        self.assertEqual(bl.select(""), {"sb": "true", "sb_args": "", "uki": "true", "uki_args": "", "rescue": "true"})

    def test_the_legs_together_pass_every_case_once(self):
        sb, uki, rescue = [], [], 0
        for row in bl.matrices(False, "all")["secureboot"]:
            s = bl.select(row["cases"])
            sb += s["sb_args"].removeprefix("--only ").split(",") if s["sb"] == "true" else []
            uki += s["uki_args"].removeprefix("--only ").split(",") if s["uki"] == "true" else []
            rescue += s["rescue"] == "true"
            self.assertEqual(s["sb"] == "true", bool(s["sb_args"]))   # never an SB step without --only in a leg
            self.assertEqual(s["uki"] == "true", bool(s["uki_args"]))
        self.assertEqual(sorted(sb), sorted(bl.SB_CASES))
        self.assertEqual(sorted(uki), sorted(c for ch in bl.UKI_CHAINS for c in ch))
        self.assertEqual(rescue, 1)

    def test_bad_cases_fail_before_any_build(self):
        for bad in ("SB10", "U1", "U3,U4,U3", "RS1", "sb1"):
            with self.assertRaises(ValueError, msg=bad):
                bl.select(bad)


class Matrices(unittest.TestCase):
    def test_push_and_pr_rows_are_the_old_rows(self):
        self.assertEqual(without_label(bl.matrices(False, "all")["battery"]), OLD_ROWS)
        self.assertEqual(without_label(bl.matrices(True, "all")["battery"]), OLD_ROWS + OLD_TIER3)
        labels = [r["label"] for r in bl.matrices(True, "all")["battery"]]
        self.assertEqual(len(labels), len(set(labels)))

    def test_no_cloud_board_gets_a_battery_row(self):
        # Founder, 2026-12-08: no cloud image is built or tested. A row for one would build it again.
        for full in (False, True):
            for rows in bl.matrices(full, "all").values():
                for r in rows:
                    self.assertNotIn(r.get("board"), CLOUD_BOARDS, r)

    def test_secureboot_rows_are_the_legs(self):
        rows = bl.matrices(False, "all")["secureboot"]
        self.assertEqual([r["shard"] for r in rows], list(bl.SECUREBOOT_LEGS))
        for r in rows:
            self.assertEqual(r["of"], len(bl.SECUREBOOT_LEGS))
            self.assertEqual(r["cases"], bl.cases_arg(bl.SECUREBOOT_LEGS[r["shard"]]))
        self.assertEqual(bl.matrices(True, "all")["secureboot"], rows)   # tier 3 never changes the Secure Boot legs

    def test_only_picks_exactly_one_leg(self):
        for only in bl.ONLY_CHOICES[1:]:
            m = bl.matrices(True, only)
            n = len(m["battery"]) + len(m["secureboot"])
            self.assertEqual(n, 0 if only in bl.SMOKE_LEGS else 1, only)
        self.assertEqual(bl.matrices(False, "battery-tests")["battery"][0]["part"], "tests")
        self.assertEqual(bl.matrices(False, "battery-secureboot-3")["secureboot"][0]["shard"], "3")
        with self.assertRaises(ValueError):
            bl.matrices(False, "battery-secureboot-9")

    def test_cli_prints_github_outputs(self):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(bl.main(["matrix", "--full", "false", "--only", "all"]), 0)
        lines = dict(line.split("=", 1) for line in out.getvalue().splitlines())
        self.assertEqual(json.loads(lines["secureboot"]), bl.matrices(False, "all")["secureboot"])
        self.assertEqual(json.loads(lines["battery"]), bl.matrices(False, "all")["battery"])


class Workflows(unittest.TestCase):
    def setUp(self):
        self.doc = load("image.yml")
        self.jobs = self.doc["jobs"]
        self.battery = load("battery.yml")

    def test_secureboot_legs_keep_the_single_jobs_flags(self):
        sb = self.jobs["battery-secureboot"]
        self.assertEqual(sb["uses"], "./.github/workflows/battery.yml")
        self.assertEqual(sb["with"], {"board": "x86_64-efi", "upto": "T5", "runner": "ubuntu-24.04", "part": "secureboot",
                                      "secureboot": True, "cases": "${{ matrix.cases }}", "shard": "${{ matrix.shard }}",
                                      # BUILD ONCE (test/qemu/CRITERIA.md section 11): the image its build job made,
                                      # never an empty value (that would mean "build your own").
                                      "built_once": "${{ needs.build-secureboot-image.outputs.sha256 || 'missing' }}",
                                      # The same-run artifact battery.yml downloads and verifies against built_once.
                                      "built_once_id": "${{ needs.build-secureboot-image.outputs.artifact_id }}"})
        self.assertIs(sb["strategy"]["fail-fast"], False)
        self.assertEqual(sb["strategy"]["matrix"], {"include": "${{ fromJSON(needs.scope.outputs.secureboot) }}"})
        self.assertEqual(sb["name"], "battery-leg (secureboot, ${{ matrix.shard }}/${{ matrix.of }})")
        self.assertEqual(sb["needs"], ["scope", "build-secureboot-image"])
        self.assertNotIn("secrets", sb)

    def test_legs_use_the_same_kvm_runner_selection(self):
        # The legs are battery.yml jobs with runner ubuntu-24.04, so battery.yml's reviewed KVM expression routes them
        # exactly as it routed the single job (test_kvm_runner_policy.py pins that expression).
        for name in ("battery", "battery-secureboot"):
            self.assertEqual(self.jobs[name]["uses"], "./.github/workflows/battery.yml", name)
        for r in bl.matrices(False, "all")["battery"]:
            self.assertEqual(r["runner"], "ubuntu-24.04")
        self.assertEqual(self.jobs["battery-secureboot"]["with"]["runner"], "ubuntu-24.04")
        self.assertIn("onemind-r530", self.battery["jobs"]["battery"]["runs-on"])

    def test_check_names_are_stable_and_readable(self):
        self.assertEqual(self.jobs["battery"]["name"], "battery-leg (${{ matrix.label }})")
        self.assertEqual(self.jobs["battery-secureboot-gate"]["name"], "battery-secureboot")

    def test_scope_computes_the_matrices(self):
        scope = self.jobs["scope"]
        self.assertEqual(scope["outputs"]["battery"], "${{ steps.legs.outputs.battery }}")
        self.assertEqual(scope["outputs"]["secureboot"], "${{ steps.legs.outputs.secureboot }}")
        legs = next(s for s in scope["steps"] if s.get("id") == "legs")
        self.assertIn('python3 -I test/qemu/battery_legs.py matrix --full "$FULL" --only "${ONLY:-all}"', legs["run"])
        self.assertEqual(legs["env"]["FULL"], "${{ steps.full.outputs.full }}")

    def test_the_gate_fails_on_a_red_leg_and_checks_the_evidence(self):
        g = self.jobs["battery-secureboot-gate"]
        self.assertEqual(g["needs"], ["scope", "battery-secureboot"])
        self.assertIn("always()", g["if"])
        self.assertIn("!github.event.pull_request.draft", g["if"])
        self.assertIn("needs.scope.outputs.os == 'true'", g["if"])
        dl = next(s for s in g["steps"] if "download-artifact" in str(s.get("uses", "")))
        self.assertEqual(dl["with"]["pattern"], bl.ARTIFACT_PREFIX + "*")
        run = g["steps"][-1]
        self.assertEqual(run["env"]["LEGS_RESULT"], "${{ needs.battery-secureboot.result }}")
        self.assertIn('if [ "$LEGS_RESULT" != success ]', run["run"])
        self.assertIn("python3 -I test/qemu/battery_legs.py union", run["run"])

    def test_battery_artifact_name_matches_the_gate(self):
        up = next(s for s in self.battery["jobs"]["battery"]["steps"] if "upload-artifact" in str(s.get("uses", "")))
        name = up["with"]["name"]
        # part secureboot, shard N, no snapshot -> battery-debian-x86_64-efi-T5-secureboot-N
        self.assertTrue(name.startswith("battery-${{ inputs.leg }}-${{ inputs.board }}-${{ inputs.upto }}"), name)
        self.assertIn("format('-{0}', inputs.part)", name)
        self.assertIn("format('-{0}', inputs.shard)", name)
        self.assertEqual(bl.ARTIFACT_PREFIX, "battery-debian-x86_64-efi-T5-secureboot-")
        self.assertIn("out/battery-leg.txt", up["with"]["path"])
        for d in ("secureboot", "ukiflows", "rescue"):
            self.assertIn(f"out/{d}-${{{{ inputs.board }}}}/results.json", up["with"]["path"])
        trim = next(s for s in self.battery["jobs"]["battery"]["steps"] if s.get("name") == "Trim and mask the serial log")
        self.assertIn('"$PART${SHARD:+-$SHARD}" > out/battery-leg.txt', trim["run"])

    def test_battery_yml_passes_the_cases_to_the_harnesses(self):
        steps = self.battery["jobs"]["battery"]["steps"]
        names = [s.get("name", s.get("uses", "")) for s in steps]
        pick = next(s for s in steps if s.get("id") == "cases")
        self.assertIn('python3 -I test/qemu/battery_legs.py select --cases "$CASES"', pick["run"])
        self.assertEqual(pick["env"]["CASES"], "${{ inputs.cases }}")
        self.assertLess(names.index(pick["name"]), names.index("Secure Boot and signed UKI (SB1-SB9)"))
        self.assertTrue(any("checkout" in n for n in names[:names.index(pick["name"])]))
        sb = next(s for s in steps if s.get("id") == "sbtest")
        self.assertIn('make secureboot-test TOOLS=onemind-tools:ci SECUREBOOT_ARGS="$SB_ARGS"', sb["run"])
        self.assertEqual(sb["env"]["SB_ARGS"], "${{ steps.cases.outputs.sb_args }}")
        uki = next(s for s in steps if s.get("name", "").startswith("Boot lock, rollback, recovery"))
        self.assertIn('make ukiflows-test TOOLS=onemind-tools:ci UKIFLOWS_ARGS="$UKI_ARGS"', uki["run"])
        self.assertEqual(uki["env"]["UKI_ARGS"], "${{ steps.cases.outputs.uki_args }}")
        mk = (ROOT / "Makefile").read_text()
        self.assertIn("--results /out/secureboot-x86_64-efi/results.json $(SECUREBOOT_ARGS);", mk)
        self.assertIn("--results /out/ukiflows-x86_64-efi/results.json $(UKIFLOWS_ARGS);", mk)
        on = self.battery.get(True) or self.battery["on"]
        self.assertEqual(on["workflow_call"]["inputs"]["cases"]["default"], "")
        self.assertEqual(on["workflow_call"]["inputs"]["shard"]["default"], "")

    def test_only_input_defaults_to_everything(self):
        on = self.doc.get(True) or self.doc["on"]
        only = on["workflow_dispatch"]["inputs"]["only"]
        self.assertEqual(only["type"], "choice")
        self.assertEqual(only["default"], "all")
        # Producer-only dispatch skips scope, so it is not a battery matrix input.
        self.assertEqual(only["options"], ["all", "basemap-inputs", *bl.ONLY_CHOICES[1:]])
        self.assertEqual(bl.SMOKE_LEGS, list(sl.LEGS))
        # On push and pull_request `inputs.only` is empty, so `inputs.only || 'all'` is all: everything runs.
        for name in ("image", "installer", "dataenc", "smoke-gate", "battery-secureboot-gate"):
            self.assertIn("(inputs.only || 'all') == 'all'", self.jobs[name]["if"], name)
        self.assertIn("inputs.only || 'all'", self.jobs["smoke"]["if"])
        self.assertEqual(sl.check_workflow(), [])

    def test_ci_gate_blocks_on_the_image_workflow(self):
        # ci-gate judges whole workflow runs: a red leg (or a red battery-secureboot check) makes the image run fail,
        # and image is blocking, exactly as the single job was. No job names are listed there to keep in step.
        self.assertNotIn("image", gate.INFORMATIONAL)
        runs = [{"id": 1, "workflow_id": 9, "name": "merge-gate", "status": "in_progress", "created_at": "2026-12-04T00:00:00Z"},
                {"id": 2, "workflow_id": 7, "name": "image", "status": "completed", "conclusion": "failure",
                 "created_at": "2026-12-04T00:00:01Z"}]
        self.assertTrue(gate.verdict(runs, 1)["failed"])

    def test_release_check_accepts_the_legs_and_refuses_a_red_one(self):
        def step(name, c="success"):
            return {"name": name, "conclusion": c}
        jobs = {"jobs": [
            {"name": "image (x86_64-efi, ubuntu-24.04)", "conclusion": "success", "steps": []},
            {"name": "battery-leg (boot) / battery", "conclusion": "success",
             "steps": [step("First boot into OneMind (F0-F4, test/qemu/CRITERIA-FIRSTBOOT.md)"),
                       step("Host firewall scan from a second VM (FW1-FW4, test/qemu/CRITERIA-FIREWALL.md)")]},
            {"name": "battery-leg (tests) / battery", "conclusion": "success", "steps": [step("Battery up to T5")]},
            {"name": "battery-leg (secureboot, 1/3) / battery", "conclusion": "success", "steps": [step(crr.SB_STEP)]},
            {"name": "battery-leg (secureboot, 2/3) / battery", "conclusion": "success", "steps": [step(crr.SB_STEP)]},
            {"name": "battery-leg (secureboot, 3/3) / battery", "conclusion": "success",
             "steps": [step(crr.SB_STEP, "skipped")]},
            {"name": "battery-secureboot", "conclusion": "success", "steps": []},
        ]}
        sha = "a" * 40
        run = {"head_sha": sha, "status": "completed", "conclusion": "success"}
        self.assertIsNone(crr.check(sha, run, jobs))
        jobs["jobs"][5]["conclusion"] = "failure"
        self.assertIn("did not succeed", crr.check(sha, run, jobs))


class Evidence(unittest.TestCase):
    def evidence(self, root, drop=(), fail=None, twice=None, skip_leg=None, marker=None, rescue_fail=False):
        dirs = {"SB": "secureboot-x86_64-efi", "U": "ukiflows-x86_64-efi", "RS": "rescue-x86_64-efi"}
        for leg, units in bl.SECUREBOOT_LEGS.items():
            if leg == skip_leg:
                continue
            art = root / f"{bl.ARTIFACT_PREFIX}{leg}"
            art.mkdir(parents=True)
            (art / "battery-leg.txt").write_text((marker or f"secureboot-{leg}") + "\n")
            rows = {}
            for u in units:
                for c in bl.unit_cases(u):
                    if c in drop:
                        continue
                    kind = "RS" if c.startswith("RS") else ("SB" if c.startswith("SB") else "U")
                    v = "FAIL" if c == fail or (kind == "RS" and rescue_fail) else "PASS"
                    rows.setdefault(dirs[kind], []).append({"test": c, "verdict": v, "detail": ""})
                    if c == twice and leg == "1":
                        rows.setdefault(dirs[kind], []).append({"test": c, "verdict": "PASS", "detail": ""})
            if twice and leg == "2":
                rows.setdefault(dirs["SB"], []).append({"test": twice, "verdict": "PASS", "detail": ""})
            for d, r in rows.items():
                (art / d).mkdir()
                (art / d / "results.json").write_text(json.dumps({"results": r}))

    def run_union(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            self.evidence(Path(tmp), **kw)
            return bl.union(Path(tmp))

    def test_full_evidence_passes(self):
        self.assertEqual(self.run_union(), ([], []))

    def test_a_missing_case_fails(self):
        errs, _ = self.run_union(drop=("SB7",))
        self.assertTrue(any("did not run ['SB7']" in e for e in errs), errs)

    def test_a_case_run_twice_fails(self):
        errs, _ = self.run_union(twice="SB1")
        self.assertTrue(any("SB1 ran twice" in e for e in errs), errs)

    def test_a_red_sb_or_u_case_fails(self):
        for c in ("SB6", "U3"):
            errs, _ = self.run_union(fail=c)
            self.assertTrue(any(f"did not pass ['{c}']" in e for e in errs), (c, errs))

    def test_a_red_rescue_only_warns(self):
        errs, warns = self.run_union(rescue_fail=True)
        self.assertEqual(errs, [])
        self.assertTrue(any("rescue" in w for w in warns), warns)

    def test_a_missing_leg_fails(self):
        errs, _ = self.run_union(skip_leg="3")
        self.assertTrue(any("leg 3: no evidence artifact" in e for e in errs), errs)

    def test_a_wrong_marker_fails(self):
        errs, _ = self.run_union(marker="secureboot-9")
        self.assertTrue(any("battery-leg.txt" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
