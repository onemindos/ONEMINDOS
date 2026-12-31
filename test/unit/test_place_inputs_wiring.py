# SPDX-License-Identifier: Apache-2.0
"""Every rootfs build on GitHub gets the pinned place files, and none downloads them from GeoNames.

GeoNames replaces cities1000.zip every few days; a build that downloads it live then stops at the pin (since 2026-12-30).
A new workflow that builds a rootfs without the kept pair fails here. The rights and secrets of the new job are pinned too.
"""
import json, os, re, subprocess, tempfile, unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FLOWS = {p.name: yaml.safe_load(p.read_text()) for p in sorted((ROOT / ".github/workflows").glob("*.y*ml"))}
SAME_RUN, KEPT = "./.github/actions/fetch-basemap-inputs", "./.github/actions/verified-basemap-inputs"
PRODUCER = "./.github/workflows/place-inputs.yml"
CONTEXT = '--build-context "basemap-inputs=$BASEMAP_INPUTS" --build-arg REQUIRE_BASEMAP_INPUTS=1'


def commands(run):
    """The commands of a run: block, with continued lines joined and comment lines left out."""
    return [c for c in run.replace("\\\n", " ").splitlines() if not c.lstrip().startswith("#")]


def builds_rootfs(command):
    return "--target rootfs" in command or re.search(r"\bmake\b[^;&|]*\s(rootfs|repro-check)\b", command)


def steps():
    for name, flow in FLOWS.items():
        for job, spec in flow["jobs"].items():
            for i, step in enumerate(spec.get("steps", ())):
                yield name, job, spec, i, step


class EveryRootfsBuild(unittest.TestCase):
    def test_every_build_passes_the_pair_and_requires_it(self):
        seen = set()
        for name, job, spec, i, step in steps():
            for command in commands(step.get("run", "")):
                if not builds_rootfs(command):
                    continue
                with self.subTest(workflow=name, job=job, step=step.get("name")):
                    seen.add(name)
                    env = step.get("env", {})
                    if "--target rootfs" in command:
                        self.assertIn(CONTEXT, re.sub(r"\s+", " ", command))
                    else:                                    # make hands both on (class MakeRootfs, test_repro_check_places.py)
                        self.assertEqual(env.get("REQUIRE_BASEMAP_INPUTS"), "1")
                    before = spec["steps"][:i]
                    if name == "battery.yml":                # one of two sources, set for the whole job
                        self.assertTrue(any("BASEMAP_INPUTS=%s" in s.get("run", "") for s in before))
                        continue
                    source = re.fullmatch(r"\$\{\{ steps\.(\w+)\.outputs\.path \}\}", env.get("BASEMAP_INPUTS", ""))
                    self.assertIsNotNone(source, "BASEMAP_INPUTS does not come from a step")
                    self.assertIn([s["uses"] for s in before if s.get("id") == source[1]], ([SAME_RUN], [KEPT]))
        self.assertLessEqual({"battery.yml", "boards-weekly.yml", "dev-update.yml", "image.yml", "reproducible.yml",
                              "security-nightly.yml"}, seen)

    def test_the_scan_sees_a_build_that_forgets_the_pair(self):
        self.assertTrue(builds_rootfs(commands("docker buildx build -f x \\\n  --target rootfs .")[0]))
        self.assertTrue(builds_rootfs("make tools rootfs BOARD=x86_64-efi"))
        self.assertFalse(builds_rootfs("rm -f out/rootfs-*.tar"))

    def test_an_artifact_comes_from_a_job_this_one_waits_for(self):
        for name, job, spec, _, step in steps():
            if step.get("uses") != SAME_RUN or name == "battery.yml":
                continue
            with self.subTest(workflow=name, job=job):
                producer = re.fullmatch(r"\$\{\{ needs\.([\w-]+)\.outputs\.artifact_id \}\}", step["with"]["artifact-id"])[1]
                needs = spec["needs"]
                self.assertIn(producer, [needs] if isinstance(needs, str) else needs)

    def test_a_battery_that_builds_its_own_rootfs_is_handed_the_pair(self):
        for name, flow in FLOWS.items():
            for job, spec in flow["jobs"].items():
                if spec.get("uses") == "./.github/workflows/battery.yml" and "built_once" not in spec["with"]:
                    with self.subTest(workflow=name, job=job):
                        self.assertEqual(spec["with"].get("places_id"), "${{ needs.place-inputs.outputs.artifact_id }}")
                        self.assertIn("place-inputs", spec["needs"])


class TheJobThatFetchesThem(unittest.TestCase):
    def test_it_has_no_environment_no_secret_and_only_reads(self):
        flow = FLOWS["place-inputs.yml"]
        self.assertEqual(flow["permissions"], {"contents": "read", "actions": "read"})
        self.assertEqual(list(flow[True]), ["workflow_call"])                # YAML reads the key `on` as true
        self.assertNotIn("secrets", flow[True]["workflow_call"])
        (job,) = flow["jobs"].values()
        self.assertNotIn("environment", job)
        self.assertNotIn("permissions", job)
        self.assertEqual(job["runs-on"], "ubuntu-24.04")
        self.assertNotRegex(json.dumps(job), r"secrets\b|github\.token|GH_TOKEN")
        self.assertIs(job["steps"][0]["with"]["persist-credentials"], False)

    def test_a_caller_hands_it_nothing_but_the_right_to_read(self):
        callers = [(n, j, s) for n, f in FLOWS.items() for j, s in f["jobs"].items() if s.get("uses") == PRODUCER]
        self.assertEqual(sorted(n for n, _, _ in callers),
                         ["boards-weekly.yml", "dev-update.yml", "nightly.yml", "security-nightly.yml"])
        for name, job, spec in callers:
            with self.subTest(workflow=name):
                self.assertEqual(job, "place-inputs")
                self.assertEqual(spec["permissions"], {"contents": "read", "actions": "read"})
                self.assertLessEqual(set(spec), {"if", "permissions", "uses"})

    def test_a_job_with_an_environment_only_reads_the_artifact_of_its_own_run(self):
        for name, job, spec, _, step in steps():
            if "environment" in spec:
                self.assertNotEqual(step.get("uses"), KEPT, f"{name}:{job}")
        rights = {j: s.get("permissions") for j, s in FLOWS["security-nightly.yml"]["jobs"].items() if "environment" in s}
        read = {"contents": "read", "actions": "read"}
        self.assertEqual(rights, {                                       # as they were before this job existed
            "rauc-keys": read, "decide": None, "build": read, "secureboot-sign": read, "bundle-x86_64-efi": {"contents": "read"},
            "installer": read, "tuf": None, "installer-sign": None, "timestamp": {"contents": "write"}})
        self.assertEqual(FLOWS["dev-update.yml"]["jobs"]["publish"]["permissions"], {"contents": "write"})

    def test_the_installer_takes_the_pair_before_its_key_is_on_the_disk(self):
        job = FLOWS["security-nightly.yml"]["jobs"]["installer"]["steps"]
        places = next(i for i, s in enumerate(job) if s.get("uses") == SAME_RUN)
        key = next(i for i, s in enumerate(job) if "secrets." in json.dumps(s))
        self.assertLess(places, key)


class MakeRootfs(unittest.TestCase):
    def make(self, *args, dry=False):
        with tempfile.TemporaryDirectory() as tmp:
            docker = Path(tmp) / "docker"
            docker.write_text(f'#!/bin/sh\ntouch "{tmp}/built"\n')
            docker.chmod(0o755)
            env = {k: v for k, v in os.environ.items() if "BASEMAP_INPUTS" not in k and not k.startswith("MAKE")}
            env["PATH"] = f"{tmp}:{env['PATH']}"
            r = subprocess.run(["make", *(["-n"] if dry else []), "rootfs", "BOARD=x86_64-efi", f"OUT={tmp}/out", *args],
                               cwd=ROOT, env=env, capture_output=True, text=True)
            return r, (Path(tmp) / "built").exists()

    def test_the_pair_is_passed_on(self):
        r, _ = self.make("BASEMAP_INPUTS=/kept/pair", dry=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('--build-context "basemap-inputs=/kept/pair" --build-arg REQUIRE_BASEMAP_INPUTS=1', r.stdout)
        self.assertNotIn("--build-context", self.make(dry=True)[0].stdout, "without a pair the build is as before")

    def test_a_missing_or_wrong_pair_stops_before_the_build(self):
        with tempfile.TemporaryDirectory() as wrong:
            for args in (["REQUIRE_BASEMAP_INPUTS=1"], [f"BASEMAP_INPUTS={Path(wrong).resolve()}"]):
                with self.subTest(args=args):
                    r, built = self.make(*args)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertFalse(built, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
