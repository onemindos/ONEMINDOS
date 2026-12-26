# SPDX-License-Identifier: Apache-2.0
"""The release run's x86_64-efi battery is three parallel legs (WO-142; test/qemu/CRITERIA.md section 13): every case of
the old single job is owned by exactly one leg, every leg tests the rootfs the signed image is made from, and nothing is
signed into the channel unless every leg is green. Offline: no VM, no workflow run."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import tempfile
import types
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
QEMU = ROOT / "test" / "qemu"
WF = ROOT / ".github" / "workflows"
SHA = "a" * 64


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bl = load_module("battery_legs_rl", QEMU / "battery_legs.py")
rt = load_module("run_tests_rl", QEMU / "run-tests.py")
promote = load_module("promote_rl", ROOT / "scripts" / "release" / "promote.py")
NIGHTLY = yaml.safe_load((WF / "security-nightly.yml").read_text())["jobs"]
STEPS = yaml.safe_load((WF / "battery.yml").read_text())["jobs"]["battery"]["steps"]

# The cases the single job recorded in the signed release run 51748228403, copied from its log, not from the code.
RUN_51748228403 = ["T0", "T1", "TN0", "TN1", "TN2", "T2", "T11", "T3", "T4d", "T4", "T4v", "T5", "T5v", "TD1", "TD2", "TD3"]


def needs(job):
    n = NIGHTLY[job].get("needs", [])
    return [n] if isinstance(n, str) else n


class Cases(unittest.TestCase):
    def test_every_case_of_the_old_job_is_owned_by_exactly_one_leg(self):
        self.assertEqual(bl.FULL_ORDER, RUN_51748228403)
        owned = [c for leg in bl.RELEASE_LEGS.values() for c in leg["own"]]
        self.assertEqual(sorted(owned), sorted(RUN_51748228403))
        self.assertEqual(len(owned), len(set(owned)))

    def test_a_leg_first_reaches_the_state_its_cases_start_from(self):
        for name, leg in bl.RELEASE_LEGS.items():
            cases = bl.release_cases(name)
            self.assertEqual(len(cases), len(set(cases)), name)
            self.assertEqual(cases, [c for c in bl.FULL_ORDER if c in cases], name)     # the order of the full battery
            self.assertLessEqual({"T0", "T1", "T3"}, set(cases), name)                  # version 2 committed on slot B

    def test_the_harness_runs_exactly_the_cases_of_its_leg(self):
        for name in bl.RELEASE_LEGS:
            want, nas, td = rt.release_plan(name, "T5", "after")
            ran = {"T0"} | {t for t in rt.ORDER if t != "TC1" and want(t)}      # TC1 is for cloud boards only
            if want("T4"):
                ran |= {"T4d", "T4v"}
            if want("T5"):
                ran |= {"T5v"}
            if nas:
                ran |= {"TN0", "TN1", "TN2"}
            if td:
                ran |= {"TD1", "TD2", "TD3"}
            self.assertEqual(ran, set(bl.release_cases(name)), name)
        for bad in (("updates", "T3", "after"), ("updates", "T5", "skip"), ("tests", "T5", "after")):
            with self.assertRaises(ValueError):
                rt.release_plan(*bad)

    def finish(self, leg, rows):
        """run-tests.py finish() on these verdicts: (exit status, the results it wrote)."""
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            rt.RESULTS[:] = [{"test": t, "verdict": v, "detail": ""} for t, v in rows]
            self.addCleanup(rt.RESULTS.clear)
            args = types.SimpleNamespace(datafail="after", release_leg=leg, results=os.path.join(d, "r.json"))
            vm = types.SimpleNamespace(proc=None)
            status = rt.finish(vm, args, {"accel": "kvm"}, 0, io.StringIO(), alive=False)
            return status, json.loads(Path(args.results).read_text())["results"]

    def test_a_leg_fails_on_any_red_missing_repeated_or_foreign_case(self):
        for leg in bl.RELEASE_LEGS:
            good = [(c, "PASS") for c in bl.release_cases(leg)]
            self.assertEqual(self.finish(leg, good)[0], 0, leg)
            for i, (case, _) in enumerate(good):
                for verdict in ("FAIL", "BLOCKED"):
                    self.assertEqual(self.finish(leg, good[:i] + [(case, verdict)] + good[i + 1:])[0], 1, (leg, case))
                status, rows = self.finish(leg, good[:i] + good[i + 1:])
                self.assertEqual((status, rows[-1]["test"], rows[-1]["verdict"]), (1, "LEG", "FAIL"), (leg, case))
                self.assertIn(f"{case} not recorded", rows[-1]["detail"])
            self.assertEqual(self.finish(leg, good + good[-1:])[0], 1, leg)
            self.assertEqual(self.finish(leg, good + [("T6", "PASS")])[0], 1, leg)
            self.assertEqual(self.finish(leg, [])[0], 1, leg)

    def test_make_passes_the_leg_and_nothing_when_there_is_none(self):
        make = (ROOT / "Makefile").read_text()
        self.assertRegex(make, r"(?m)^RELEASE_LEG \?=$")
        self.assertIn("$(if $(RELEASE_LEG),--release-leg $(RELEASE_LEG) )", make)


class SameBytes(unittest.TestCase):
    ENV = {"BATTERY_RUNNER": "ubuntu-24.04", "PART": "release", "DATAFAIL": "after", "BOARD": "x86_64-efi", "LEG": "debian",
           "UPTO": "T5", "ROUTE": "", "SNAPSHOT": "20261225T023000Z", "SECUREBOOT": "false", "SHARD": "updates",
           "BUILT_ONCE": SHA, "ARTIFACT_ID": "123"}

    def check(self, **change):
        run = next(s for s in STEPS if s.get("name") == "Check the part input")["run"]
        return subprocess.run(["bash", "-e", "-c", run], env={**self.ENV, **change}, capture_output=True, text=True).returncode

    def test_the_leg_refuses_anything_but_the_release_rootfs(self):
        for leg in bl.RELEASE_LEGS:
            self.assertEqual(self.check(SHARD=leg), 0, leg)
        for bad in ({"BUILT_ONCE": "", "ARTIFACT_ID": ""}, {"BUILT_ONCE": ""}, {"ARTIFACT_ID": ""}, {"BUILT_ONCE": "abc"},
                    {"SHARD": ""}, {"SHARD": "tests"}, {"SNAPSHOT": ""}, {"SNAPSHOT": "20261225T0230/00Z"}, {"UPTO": "T1"},
                    {"BOARD": "arm64-efi"}, {"ROUTE": "grub"}, {"DATAFAIL": "skip"}, {"SECUREBOOT": "true"},
                    {"BATTERY_RUNNER": "ubuntu-24.04-arm"}):
            self.assertNotEqual(self.check(**bad), 0, bad)

    def test_other_bytes_are_never_installed(self):
        name = "rootfs-debian-x86_64-efi.tar"
        for content, status in ((b"the release rootfs", 0), (b"another rootfs", 1)):
            with tempfile.TemporaryDirectory() as d:
                got = Path(d, "download")
                got.mkdir()
                (got / name).write_bytes(content)
                r = subprocess.run(["sh", str(QEMU / "built-once.sh"), "install", "rootfs-x86_64-efi", str(got),
                                    hashlib.sha256(b"the release rootfs").hexdigest()], cwd=d, capture_output=True, text=True)
                self.assertEqual(r.returncode, status, r.stderr)
                self.assertEqual(Path(d, "out", name).exists(), status == 0)

    def test_the_signed_image_and_every_leg_take_one_artifact_by_one_checksum(self):
        sha, art = "${{ needs.build-rootfs.outputs.sha256 }}", "${{ needs.build-rootfs.outputs.artifact_id }}"
        fetch = [s["with"] for s in NIGHTLY["build"]["steps"] if s.get("uses") == "./test/qemu/fetch-build"]
        self.assertEqual(fetch, [{"kind": "rootfs-x86_64-efi", "artifact-id": art, "sha256": sha}])
        legs = NIGHTLY["battery-x86_64-efi"]["with"]
        self.assertEqual((legs["built_once"], legs["built_once_id"]), (sha, art))
        # The build makes no rootfs of its own, and checks the file again after it staged the image from it.
        text = json.dumps(NIGHTLY["build"])
        self.assertNotIn("--target rootfs", text)
        self.assertEqual(NIGHTLY["build"]["env"]["ROOTFS_SHA256"], sha)
        run = next(s["run"] for s in NIGHTLY["build"]["steps"] if s.get("name", "").startswith("Assemble and sign"))
        self.assertLess(run.rindex("ROOTFS=/out/rootfs.tar"), run.index('echo "$ROOTFS_SHA256  out/rootfs.tar" | sha256sum -c -'))
        self.assertLess(run.index("sha256sum -c -"), run.index("sudo rm -rf out"))
        # That second check stands on a line of its own, so nothing after it (`|| true`) can make a mismatch pass, and
        # the step stops at the first failing line (GitHub runs it with bash -e).
        self.assertIn('echo "$ROOTFS_SHA256  out/rootfs.tar" | sha256sum -c -', [line.strip() for line in run.splitlines()])
        self.assertNotRegex(run, r"set \+e|set \+o errexit")
        for s in NIGHTLY["build"]["steps"]:
            self.assertNotIn("continue-on-error", s, s.get("name"))
        # In a leg the rootfs comes first, then the fixtures made from it, then the cases; no step builds a rootfs.
        names = [s.get("name", "") for s in STEPS]
        order = [next(i for i, n in enumerate(names) if n.startswith(p))
                 for p in ("Check the part input", "The release build's rootfs", "Fixtures (T0", "Battery up to")]
        self.assertEqual(order, sorted(order))
        self.assertEqual(next(s for s in STEPS if s.get("name", "").startswith("Build rootfs"))["if"], "inputs.built_once == ''")

    def test_the_rootfs_is_built_from_the_security_snapshot(self):
        # This file is what gets signed: without the snapshot step the release would carry the old packages.
        steps = NIGHTLY["build-rootfs"]["steps"]
        names = [s.get("name", "") for s in steps]
        i = names.index("Apply the security snapshot (generated change)")
        self.assertEqual(steps[i], {"name": names[i], "run":
                         'python3 -I os/update/pick-snapshot.py apply --snapshot "$SNAPSHOT" && git diff --stat'})
        self.assertLess(i, names.index("Build rootfs"))
        self.assertEqual(NIGHTLY["build-rootfs"]["env"]["SNAPSHOT"], "${{ needs.decide.outputs.snapshot }}")
        self.assertIn(steps[i], NIGHTLY["build"]["steps"])                      # the same change as the build job applies
        self.assertEqual([s["name"] for s in steps if "if" in s or "continue-on-error" in s], [])

    def test_the_rootfs_job_holds_no_key(self):
        job = NIGHTLY["build-rootfs"]
        self.assertNotIn("environment", job)
        self.assertEqual(job["permissions"], {"contents": "read"})
        self.assertNotRegex(json.dumps(job), r"secrets\b|github\.token|KEYDIR|PUBLISH")
        self.assertEqual(job["outputs"], {"artifact_id": "${{ steps.upload.outputs.artifact-id }}",
                                          "sha256": "${{ steps.sum.outputs.sha256 }}"})


class NothingIsSignedWithoutEveryLeg(unittest.TestCase):
    # Everything that signs the channel or puts a file on a release. installer-sign is not here: it only signs the
    # stick's checksums into a workflow artifact, beside the battery, and installer-attach waits for publish.
    AFTER = ("tuf", "publish", "installer-attach")

    def ran(self, results):
        """GitHub's rule for a job whose `if` calls no status function: it runs only when every job it needs
        succeeded. Walk the graph with `results` forced; every other job that runs succeeds."""
        state = {}

        def result(job):
            if job not in state:
                before = [result(n) for n in needs(job)]
                state[job] = "skipped" if any(r != "success" for r in before) else results.get(job, "success")
            return state[job]
        return {job for job in self.AFTER if result(job) == "success"}

    def test_the_legs_are_the_harness_legs_and_at_most_six(self):
        job = NIGHTLY["battery-x86_64-efi"]
        self.assertEqual(job["strategy"], {"fail-fast": False, "matrix": {"leg": list(bl.RELEASE_LEGS)}})
        self.assertLessEqual(len(bl.RELEASE_LEGS), 6)
        self.assertEqual((job["with"]["part"], job["with"]["shard"]), ("release", "${{ matrix.leg }}"))
        self.assertEqual(job["if"], "needs.decide.outputs.rebuild == 'true'")

    def test_a_leg_that_is_not_green_stops_the_release(self):
        self.assertIn("battery-x86_64-efi", needs("tuf"))
        self.assertEqual(self.ran({}), set(self.AFTER))
        # A matrix job's result is success only when every leg's is. A leg that timed out counts as failed, one that
        # never got a machine as cancelled or failed.
        for result in ("failure", "cancelled", "skipped"):
            for job in ("battery-x86_64-efi", "build-rootfs", "build"):
                self.assertEqual(self.ran({job: result}), set(), (job, result))

    def test_nothing_on_the_way_can_turn_a_red_leg_into_a_pass(self):
        # The walk above holds only while no job on the way runs in spite of a red need.
        for job in ("build-rootfs", "build", "bundle-x86_64-efi", "battery-x86_64-efi") + self.AFTER:
            self.assertNotRegex(str(NIGHTLY[job].get("if", "")), r"always|failure|cancelled|success", job)
            self.assertNotIn("continue-on-error", NIGHTLY[job], job)
        self.assertEqual([s["name"] for s in STEPS if s.get("continue-on-error")],
                         ["Rescue system in the recovery partition (RS1-RS5)"])     # not a step of a release leg

    def test_promotion_needs_every_leg_too(self):
        rid, parent, repo = 7, "b" * 40, "o/r"
        run = {"id": rid, "path": promote.NIGHTLY_WF, "repository": {"full_name": repo}, "head_repository": {"full_name": repo},
               "event": "schedule", "head_branch": "main", "head_sha": parent, "status": "completed", "conclusion": "success"}
        names = ["build (x86_64-efi, ubuntu-24.04)", "installer", "tuf", "publish", "installer-sign", "installer-attach"]
        names += [f"battery-x86_64-efi ({leg}) / battery" for leg in bl.RELEASE_LEGS]
        jobs = [{"name": n, "conclusion": "success"} for n in names]
        promote.check_run(run, jobs, rid, repo, parent)
        for i, job in enumerate(jobs):
            if job["name"].startswith("battery-"):
                with self.assertRaises(promote.Refused):
                    promote.check_run(run, jobs[:i] + [{**job, "conclusion": "skipped"}] + jobs[i + 1:], rid, repo, parent)


class Criteria(unittest.TestCase):
    def test_section_13_is_registered_and_changes_nothing_before_it(self):
        text = (QEMU / "CRITERIA.md").read_text()
        reg = (QEMU / "PREREGISTRATION.sha256").read_text()
        before, sep, section = text.partition("\n## 13. Amendment 2026-12-26")
        self.assertTrue(sep)
        for part in (text, before):
            self.assertIn(hashlib.sha256(part.encode()).hexdigest() + "  CRITERIA.md", reg)
        rows = dict((m[1], (m[2], m[3])) for m in re.finditer(r"(?m)^\| `([a-z-]+)` \| ([^|]+) \| ([^|]+) \|$", section))
        self.assertEqual(list(rows), list(bl.RELEASE_LEGS))
        for name, leg in bl.RELEASE_LEGS.items():
            start, own = (re.findall(r"\bT[A-Z]?\d+[a-z]?\b", cell) for cell in rows[name])
            self.assertEqual((start, own), (leg["start"], leg["own"]), name)


if __name__ == "__main__":
    unittest.main()
