# SPDX-License-Identifier: Apache-2.0
"""image.yml runs its heavy jobs beside the smoke, and the x86_64-efi battery as parallel legs (founder, 2026-12-02).

The split must not drop or repeat a test: the legs `boot` (first boot F0-F4, firewall FW1-FW4), `secureboot`
(Lane S: SB1-SB9, the UKI-route flows U1-U5, the rescue system RS1-RS5) and `tests` (the T tests up to T5) together
run every step the single battery job ran, each once, and
battery.yml's default part `all` keeps the nightly and security-nightly callers exactly as they were.
"""
import importlib.util
import json
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
LEGS = {"boot", "secureboot", "tests", "datafail"}
_spec = importlib.util.spec_from_file_location("battery_legs", ROOT / "test" / "qemu" / "battery_legs.py")
bl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bl)


def load(name):
    return yaml.safe_load((WF / name).read_text())


def matrix_lists(job):
    """Every row list the matrix can get (one per case: ordinary run, full dispatch). Since 2026-12-04 the rows come
    from test/qemu/battery_legs.py through the scope job's `battery` output, so they are read from there."""
    expr = job["strategy"]["matrix"]["include"]
    assert expr == "${{ fromJSON(needs.scope.outputs.battery) }}", expr
    lists = [bl.matrices(full, "all")["battery"] for full in (False, True)]
    assert lists, expr
    return lists


def step(steps, prefix):
    found = [s for s in steps if s.get("name", "").startswith(prefix)]
    assert len(found) == 1, (prefix, [s.get("name") for s in steps])
    return found[0]


class HeavyJobsStartWithTheSmoke(unittest.TestCase):
    def test_heavy_jobs_need_only_the_scope(self):
        jobs = load("image.yml")["jobs"]
        # Besides the scope, a heavy job may wait only for the build-once job whose build it boots (BUILD ONCE,
        # test/qemu/CRITERIA.md section 11): that build replaced the same build inside the job, it is not the smoke.
        for name, build in (("battery", "build-fixtures"), ("battery-secureboot", "build-secureboot-image"),
                            ("installer", "build-rootfs")):
            needs = jobs[name]["needs"]
            needs = [needs] if isinstance(needs, str) else needs
            self.assertEqual(needs, ["scope", build] + (["build-rootfs-arm64"] if name == "battery" else []), name)
        for name in ("build-fixtures", "build-fixtures-grub", "build-secureboot-image"):
            needs = jobs[name]["needs"]
            needs = [needs] if isinstance(needs, str) else needs
            self.assertEqual(sorted(needs), ["build-rootfs", "scope"], name)
        # The rootfs builders need the same verified input pair before they can build.
        self.assertEqual(jobs["build-rootfs"]["needs"], ["scope", "basemap-inputs"])
        # Nothing may wait for the smoke: it would put the 95-minute serial step back. The one exception is the
        # smoke's own aggregate check (smoke-gate, check name `smoke`, test/unit/test_smoke_legs.py): it waits for
        # the smoke legs by design and nothing waits for it.
        for name, job in jobs.items():
            needs = job.get("needs", [])
            needs = [needs] if isinstance(needs, str) else needs
            if name == "smoke-gate":
                self.assertEqual(needs, ["scope", "smoke"])
                continue
            self.assertNotIn("smoke", needs, name)
            self.assertNotIn("smoke-gate", needs, name)

    def test_only_jobs_building_a_rootfs_consume_the_shared_basemap_inputs(self):
        jobs = load("image.yml")["jobs"]
        self.assertEqual(jobs["basemap-inputs"]["needs"], "scope")
        self.assertEqual(jobs["build-rootfs-arm64"]["needs"], ["scope", "basemap-inputs"])
        self.assertEqual(jobs["image"]["needs"],
                         ["scope", "build-rootfs", "build-rootfs-arm64", "installer", "basemap-inputs"])
        consumers = {name for name, job in jobs.items() if "basemap-inputs" in job.get("needs", [])}
        self.assertEqual(consumers, {"build-rootfs", "build-rootfs-arm64", "image"})

        for name in sorted(consumers):
            with self.subTest(job=name):
                steps = jobs[name]["steps"]
                handoffs = [s for s in steps if s.get("uses") == "./.github/actions/fetch-basemap-inputs"]
                self.assertEqual(len(handoffs), 1)
                handoff = handoffs[0]
                self.assertEqual(handoff["with"]["artifact-id"], "${{ needs.basemap-inputs.outputs.artifact_id }}")
                self.assertFalse(handoff.get("continue-on-error", False))
                build = step(steps, "Build rootfs")
                self.assertLess(steps.index(handoff), steps.index(build))
                self.assertEqual(handoff.get("if"), "matrix.board == 'rpi5'" if name == "image" else None)
                self.assertEqual(build.get("if"), handoff.get("if"))
                self.assertIn("--build-arg REQUIRE_BASEMAP_INPUTS=1", build["run"])

    def test_basemap_dispatch_retains_only_the_verified_pair(self):
        workflow = load("image.yml")
        dispatch = (workflow.get(True) or workflow["on"])["workflow_dispatch"]
        self.assertIn("basemap-inputs", dispatch["inputs"]["only"]["options"])
        jobs = workflow["jobs"]
        self.assertIn("inputs.only != 'basemap-inputs'", jobs["scope"]["if"])
        producer = jobs["basemap-inputs"]
        self.assertEqual(producer["runs-on"], "ubuntu-24.04")
        self.assertEqual(producer["permissions"], {"contents": "read", "actions": "read"})
        self.assertIn("github.event_name == 'workflow_dispatch' && inputs.only == 'basemap-inputs' "
                      "&& github.repository == 'onemindos/ONEMINDOS'", producer["if"])
        restore = next(s for s in producer["steps"] if s.get("id") == "restore")
        self.assertEqual(restore["if"], "inputs.only != 'basemap-inputs'")
        recover = step(producer["steps"], "Recover the verified basemap artifact")
        self.assertEqual(recover["if"], "steps.restore.outputs.cache-matched-key == ''")
        unpack = step(producer["steps"], "Unpack the recovered place inputs")
        self.assertEqual(unpack["if"], recover["if"])
        self.assertNotIn("--prepare-places", json.dumps(producer["steps"]))
        upload = next(s for s in producer["steps"] if s.get("id") == "upload")
        self.assertEqual(upload["with"]["path"].splitlines(),
                         [".basemap-inputs/cities1000.zip", ".basemap-inputs/admin1.txt"])
        self.assertEqual(upload["with"]["retention-days"], "${{ inputs.only == 'basemap-inputs' && 90 || 3 }}")
        verify = step(producer["steps"], "Prepare and verify pinned place inputs")
        self.assertIn('--verify-places "$PWD/.basemap-inputs"', verify["run"])
        self.assertLess(producer["steps"].index(recover), producer["steps"].index(unpack))
        self.assertLess(producer["steps"].index(unpack), producer["steps"].index(verify))
        self.assertLess(producer["steps"].index(verify), producer["steps"].index(upload))


class BatteryLegs(unittest.TestCase):
    def setUp(self):
        self.jobs = load("image.yml")["jobs"]

    def test_x86_battery_runs_each_leg_exactly_once(self):
        sb = self.jobs["battery-secureboot"]
        self.assertEqual(sb["uses"], "./.github/workflows/battery.yml")
        self.assertEqual(sb["with"]["part"], "secureboot")
        self.assertIs(sb["with"]["secureboot"], True)
        self.assertEqual(sb["with"]["board"], "x86_64-efi")
        # Same condition the old `secureboot:` input had on this branch: Lane S (D-019) runs the Secure Boot steps in
        # every x86_64-efi battery, so the leg runs whenever the battery does (scope has no `sb` output here). Since
        # the legs come from the scope job (2026-12-04) each job also skips when the dispatch input `only` leaves its
        # matrix empty; the shared part of the condition is still the same.
        # !cancelled() (BUILD ONCE): a failed build job makes the legs fail at their checksum step, not skip.
        base = "${{ !cancelled() && !github.event.pull_request.draft && needs.scope.outputs.os == 'true'"
        self.assertEqual(sb["if"], base + " && needs.scope.outputs.secureboot != '[]' }}")
        self.assertEqual(self.jobs["battery"]["if"], base + " && needs.scope.outputs.battery != '[]' }}")
        self.assertIn("needs.scope.outputs.os == 'true'", sb["if"])
        self.assertNotIn("outputs.sb", json.dumps(self.jobs))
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
            # With built_once empty (nightly, security-nightly, dispatch) exactly the old condition holds.
            "Fixtures": "inputs.part != 'secureboot' && (inputs.built_once == '' || inputs.board == 'arm64-efi' "
                        "|| inputs.part == 'release')",
            "Build rootfs": "inputs.built_once == ''",
            "Built-once fixtures": "inputs.board == 'x86_64-efi' && inputs.part != 'secureboot' "
                                   "&& inputs.part != 'release' && inputs.built_once != ''",
            # CRITERIA.md section 13 (WO-142): a leg of the release run makes its fixtures from the release's rootfs.
            "The release build's rootfs": "inputs.part == 'release'",
            "Secure Boot test image as built once": "inputs.secureboot && inputs.part == 'secureboot' && inputs.built_once != ''",
            "First boot into OneMind": "inputs.firstboot && (inputs.part == 'all' || inputs.part == 'boot')",
            # Since the Secure Boot legs (2026-12-04): only when this leg owns SB cases; empty `cases` = always, as before.
            "Secure Boot and signed UKI": "inputs.secureboot && (inputs.part == 'all' || inputs.part == 'secureboot') "
                                          "&& steps.cases.outputs.sb == 'true'",
            # Whenever the Secure Boot step ran (it carries the inputs condition), also after it failed: one run
            # reports every failure of the leg instead of skipping U1-U5 and RS1-RS5. In a leg without SB cases they
            # run when every earlier step passed, and only when the leg owns them.
            "Boot lock, rollback, recovery and reset on the UKI route":
                "${{ !cancelled() && steps.cases.outputs.uki == 'true' && (steps.sbtest.outcome == 'success' || "
                "steps.sbtest.outcome == 'failure' || (success() && inputs.secureboot && (inputs.part == 'all' || "
                "inputs.part == 'secureboot') && steps.cases.outputs.sb != 'true')) }}",
            "Rescue system in the recovery partition":
                "${{ !cancelled() && steps.cases.outputs.rescue == 'true' && (steps.sbtest.outcome == 'success' || "
                "steps.sbtest.outcome == 'failure' || (success() && inputs.secureboot && (inputs.part == 'all' || "
                "inputs.part == 'secureboot') && steps.cases.outputs.sb != 'true')) }}",
            "Host firewall scan": "inputs.firewall && (inputs.part == 'all' || inputs.part == 'boot')",
            # CRITERIA-DATAFAIL.md section 5 (2026-12-19): the datafail leg runs the same step with DATAFAIL=only.
            "Battery up to": "inputs.part == 'all' || inputs.part == 'tests' || inputs.part == 'datafail' "
                             "|| inputs.part == 'release'",
        }
        for prefix, cond in want.items():
            self.assertEqual(step(steps, prefix)["if"], cond, prefix)
        # BUILD ONCE (test/qemu/CRITERIA.md section 11): off by default, refused outside the recipe it was built with,
        # and used only after the checksum the caller passed matched.
        self.assertEqual(on["workflow_call"]["inputs"]["built_once"]["default"], "")
        self.assertNotIn("built_once", on["workflow_dispatch"]["inputs"])
        self.assertEqual(on["workflow_call"]["inputs"]["built_once_id"]["default"], "")
        self.assertNotIn("built_once_id", on["workflow_dispatch"]["inputs"])
        self.assertIn("x86_64-efi/debian/T5///secureboot/true/ubuntu-24.04", check)
        self.assertIn("arm64-efi/debian/T1///all/false/ubuntu-24.04-arm", check)
        downloads = [s for s in steps if s.get("uses") == "./test/qemu/fetch-build"]
        self.assertEqual([s["with"] for s in downloads], [
            {"kind": kind, "artifact-id": "${{ inputs.built_once_id }}", "sha256": "${{ inputs.built_once }}"}
            for kind in ("fixtures-uki", "rootfs-arm64-efi", "rootfs-x86_64-efi", "secureboot-image")])
        self.assertEqual(downloads[1]["if"], "inputs.board == 'arm64-efi' && inputs.built_once != ''")
        # Same commands and the same pass/fail rules as before the split, Lane S's on this branch: SB1-SB9 and U1-U5
        # block (PR #1607, rv9 T1; test_check_release_runs pins it too), the rescue system (RS1-RS5) is non-blocking
        # until its first green run.
        sb = step(steps, "Secure Boot and signed UKI")
        self.assertNotIn("continue-on-error", sb)
        self.assertEqual(sb["timeout-minutes"], 90)  # the real step took 56 min (lanes-all) and 41 min (main nightly); 20 killed it every run
        # The battery step keeps the rootfs tar for a Secure Boot step in the same job (part all).
        self.assertEqual(step(steps, "Battery up to")["env"]["SECUREBOOT"], "${{ inputs.secureboot }}")
        self.assertNotIn("continue-on-error", step(steps, "Boot lock, rollback, recovery and reset on the UKI route"))
        self.assertIs(step(steps, "Rescue system in the recovery partition")["continue-on-error"], True)
        self.assertIn("make ukiflows-test", step(steps, "Boot lock, rollback, recovery and reset on the UKI route")["run"])
        self.assertIn("make rescue-test", step(steps, "Rescue system in the recovery partition")["run"])
        # The Lane S boot route still reaches the fixtures (nightly's GRUB-route Ubuntu leg passes route: grub).
        self.assertIn("inputs.route == 'grub' && 'SECUREBOOT=0'", step(steps, "Fixtures")["run"])
        self.assertIn("make battery BOARD=${{ inputs.board }} UPTO=${{ inputs.upto }}", step(steps, "Battery up to")["run"])
        self.assertIn("make firstboot BOARD=${{ inputs.board }}", step(steps, "First boot into OneMind")["run"])
        self.assertIn("make firewall BOARD=${{ inputs.board }}", step(steps, "Host firewall scan")["run"])
        self.assertIn("make secureboot-test", step(steps, "Secure Boot and signed UKI")["run"])
        self.assertEqual(step(steps, "Secure Boot and signed UKI")["id"], "sbtest")

    def test_legs_never_cancel_each_other_or_clash_on_artifacts(self):
        d = load("battery.yml")
        self.assertIn("inputs.part", d["concurrency"]["group"])
        self.assertIn("inputs.shard", d["concurrency"]["group"])   # the Secure Boot legs share one part
        self.assertIn("inputs.route", d["concurrency"]["group"])
        upload = [s for s in d["jobs"]["battery"]["steps"] if "upload-artifact" in str(s.get("uses", ""))]
        self.assertEqual(len(upload), 1)
        self.assertIn("inputs.part", upload[0]["with"]["name"])
        self.assertIn("inputs.shard", upload[0]["with"]["name"])

    def test_other_callers_keep_the_whole_battery(self):
        for wf in ("nightly.yml", "security-nightly.yml"):
            for name, job in load(wf)["jobs"].items():
                if (wf, name) == ("security-nightly.yml", "battery-x86_64-efi"):
                    continue    # three legs that together run the whole battery: test_release_legs.py (WO-142)
                if str(job.get("uses", "")).endswith("workflows/battery.yml"):
                    self.assertNotIn("part", job.get("with", {}), f"{wf}:{name}")
                    self.assertNotIn("cases", job.get("with", {}), f"{wf}:{name}")


if __name__ == "__main__":
    unittest.main()
