# SPDX-License-Identifier: Apache-2.0
"""image.yml runs its heavy jobs beside the smoke, and the x86_64-efi battery as parallel legs (founder, 2026-12-02).

The split must not drop or repeat a test: the legs `boot` (first boot F0-F4, firewall FW1-FW4), `secureboot`
(SB1-SB7) and `tests` (the T tests up to T5) together run every step the single battery job ran, each once, and
battery.yml's default part `all` keeps the nightly and security-nightly callers exactly as they were.
"""
import json
import re
import unittest
from pathlib import Path

import yaml

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows"
LEGS = {"boot", "secureboot", "tests"}


def load(name):
    return yaml.safe_load((WF / name).read_text())


def matrix_lists(job):
    """Every JSON row list in a fromJSON(...) matrix expression (one per case: ordinary run, full dispatch)."""
    expr = job["strategy"]["matrix"]["include"]
    lists = [json.loads(m) for m in re.findall(r"\[\{.*?\}\]", expr)]
    assert lists, expr
    return lists


def step(steps, prefix):
    found = [s for s in steps if s.get("name", "").startswith(prefix)]
    assert len(found) == 1, (prefix, [s.get("name") for s in steps])
    return found[0]


class HeavyJobsStartWithTheSmoke(unittest.TestCase):
    def test_heavy_jobs_need_only_the_scope(self):
        jobs = load("image.yml")["jobs"]
        for name in ("battery", "battery-secureboot", "cloud", "installer"):
            needs = jobs[name]["needs"]
            needs = [needs] if isinstance(needs, str) else needs
            self.assertEqual(needs, ["scope"], name)
        # Nothing may wait for the smoke: it would put the 95-minute serial step back.
        for name, job in jobs.items():
            needs = job.get("needs", [])
            needs = [needs] if isinstance(needs, str) else needs
            self.assertNotIn("smoke", needs, name)


class BatteryLegs(unittest.TestCase):
    def setUp(self):
        self.jobs = load("image.yml")["jobs"]

    def test_x86_battery_runs_each_leg_exactly_once(self):
        sb = self.jobs["battery-secureboot"]
        self.assertEqual(sb["uses"], "./.github/workflows/battery.yml")
        self.assertEqual(sb["with"]["part"], "secureboot")
        self.assertIs(sb["with"]["secureboot"], True)
        self.assertEqual(sb["with"]["board"], "x86_64-efi")
        # Same condition the old `secureboot:` input had: only when scope's sb says so.
        self.assertIn("needs.scope.outputs.sb == 'true'", sb["if"])
        self.assertIn("needs.scope.outputs.os == 'true'", sb["if"])
        bat = self.jobs["battery"]
        self.assertIs(bat["with"]["secureboot"], False)   # the Secure Boot leg is battery-secureboot only
        self.assertEqual(bat["with"]["part"], "${{ matrix.part }}")
        for rows in matrix_lists(bat):
            x86 = [r for r in rows if r["board"] == "x86_64-efi"]
            self.assertEqual(sorted(r["part"] for r in x86), ["boot", "tests"], rows)
            boot = next(r for r in x86 if r["part"] == "boot")
            tests = next(r for r in x86 if r["part"] == "tests")
            self.assertTrue(boot["firstboot"] and boot["firewall"], boot)   # F0-F4 and FW1-FW4 still run
            self.assertEqual(tests["upto"], "T5")                         # the T tests still reach T5
            for r in rows:
                if r["board"] != "x86_64-efi":
                    self.assertEqual(r["part"], "all", r)   # tier 3 boards: one job each, as before

    def test_battery_steps_follow_the_part(self):
        d = load("battery.yml")
        on = d.get(True) or d["on"]
        self.assertEqual(on["workflow_call"]["inputs"]["part"]["default"], "all")
        self.assertEqual(on["workflow_dispatch"]["inputs"]["part"]["default"], "all")
        steps = d["jobs"]["battery"]["steps"]
        check = step(steps, "Check the part input")["run"]
        for part in LEGS | {"all"}:
            self.assertIn(part, check)
        self.assertIn("exit 1", check)
        want = {
            "Fixtures": "inputs.part != 'secureboot'",
            "First boot into OneMind": "inputs.firstboot && (inputs.part == 'all' || inputs.part == 'boot')",
            "Secure Boot and signed UKI": "inputs.secureboot && (inputs.part == 'all' || inputs.part == 'secureboot')",
            "Host firewall scan": "inputs.firewall && (inputs.part == 'all' || inputs.part == 'boot')",
            "Battery up to": "inputs.part == 'all' || inputs.part == 'tests'",
        }
        for prefix, cond in want.items():
            self.assertEqual(step(steps, prefix)["if"], cond, prefix)
        # Same commands and the same pass/fail rule as before the split. On this branch the Secure Boot step blocks
        # (PR #1607, rv9 T1; test_check_release_runs pins it too): the leg fails when an SB verdict is not PASS.
        sb = step(steps, "Secure Boot and signed UKI")
        self.assertNotIn("continue-on-error", sb)
        self.assertEqual(sb["timeout-minutes"], 90)  # the real step took 56 min (lanes-all) and 41 min (main nightly); 20 killed it every run
        # The battery step keeps the rootfs tar for a Secure Boot step in the same job (part all).
        self.assertEqual(step(steps, "Battery up to")["env"]["SECUREBOOT"], "${{ inputs.secureboot }}")
        self.assertIn("make battery BOARD=${{ inputs.board }} UPTO=${{ inputs.upto }}", step(steps, "Battery up to")["run"])
        self.assertIn("make firstboot BOARD=${{ inputs.board }}", step(steps, "First boot into OneMind")["run"])
        self.assertIn("make firewall BOARD=${{ inputs.board }}", step(steps, "Host firewall scan")["run"])
        self.assertIn("make secureboot-test", step(steps, "Secure Boot and signed UKI")["run"])

    def test_legs_never_cancel_each_other_or_clash_on_artifacts(self):
        d = load("battery.yml")
        self.assertIn("inputs.part", d["concurrency"]["group"])
        upload = [s for s in d["jobs"]["battery"]["steps"] if "upload-artifact" in str(s.get("uses", ""))]
        self.assertEqual(len(upload), 1)
        self.assertIn("inputs.part", upload[0]["with"]["name"])

    def test_other_callers_keep_the_whole_battery(self):
        for wf in ("nightly.yml", "security-nightly.yml"):
            for name, job in load(wf)["jobs"].items():
                if str(job.get("uses", "")).endswith("workflows/battery.yml"):
                    self.assertNotIn("part", job.get("with", {}), f"{wf}:{name}")


if __name__ == "__main__":
    unittest.main()
