# SPDX-License-Identifier: Apache-2.0
"""The reproducible-build check builds from the pinned place files, never from whatever GeoNames serves that day.

GeoNames replaced cities1000.zip on 2026-12-30 and every build that downloaded it stopped at the pin. repro-check.sh runs
here with a stand-in for docker that records each build; the pins in its copy of fetch-basemap.sh are those of two tiny files.
"""
import hashlib, os, re, shutil, subprocess, tempfile, unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CITIES, ADMIN1 = b"cities", b"admin1"

DOCKER = r"""#!/bin/sh
[ "$1" != run ] || { for a in "$@"; do case "$a" in N=*) echo same > "$REPRO_OUT/rootfs-${a#N=}.ext4" ;; esac; done; exit 0; }
printf '%s\n' "$*" >> "$BUILD_LOG"
for a in "$@"; do case "$a" in type=tar,dest=*) d=${a#type=tar,dest=}; echo same > "${d%%,*}" ;; esac; done
[ -z "${SPOIL:-}" ] || echo changed > "$SPOIL"
"""


class ReproCheckPlaces(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.places = self.dir / "places"
        self.places.mkdir()
        (self.places / "cities1000.zip").write_bytes(CITIES)
        (self.places / "admin1.txt").write_bytes(ADMIN1)
        rootfs = self.dir / "src/os/rootfs"
        rootfs.mkdir(parents=True)
        for name in ("repro-check.sh", "source-date-epoch.py", "debian.args"):
            shutil.copy(ROOT / "os/rootfs" / name, rootfs / name)
        fetch = (ROOT / "os/rootfs/fetch-basemap.sh").read_text()
        for key, data in (("CITIES_SHA", CITIES), ("ADMIN1_SHA", ADMIN1)):
            fetch, n = re.subn(rf"(?m)^{key}=\w+$", f"{key}={hashlib.sha256(data).hexdigest()}", fetch)
            self.assertEqual(n, 1, key)
        (rootfs / "fetch-basemap.sh").write_text(fetch)
        stubs = self.dir / "bin"
        stubs.mkdir()
        for name, text in (("docker", DOCKER), ("sleep", "#!/bin/sh\n")):
            (stubs / name).write_text(text)
            (stubs / name).chmod(0o755)

    def check(self, **extra):
        env = {k: v for k, v in os.environ.items() if k not in ("BASEMAP_INPUTS", "REQUIRE_BASEMAP_INPUTS", "BOARD", "LEG", "OUT", "TOOLS")}
        log = self.dir / "builds"
        env.update(PATH=f"{self.dir / 'bin'}:{env['PATH']}", BUILD_LOG=str(log), REPRO_OUT="out/repro-x86_64-efi", **extra)
        r = subprocess.run(["sh", "os/rootfs/repro-check.sh"], cwd=self.dir / "src", env=env, capture_output=True, text=True)
        return r, log.read_text().splitlines() if log.exists() else []

    def test_both_builds_get_the_pinned_pair_and_must_use_it(self):
        r, builds = self.check(BASEMAP_INPUTS=str(self.places), REQUIRE_BASEMAP_INPUTS="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(builds), 2)
        for build in builds:
            self.assertIn("buildx build --no-cache ", build)
            self.assertIn(f"--build-context basemap-inputs={self.places} --build-arg REQUIRE_BASEMAP_INPUTS=1", build)

    def test_a_required_pair_that_is_missing_stops_before_any_build(self):
        r, builds = self.check(REQUIRE_BASEMAP_INPUTS="1")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("BASEMAP_INPUTS names no folder", r.stderr)
        self.assertEqual(builds, [])

    def test_a_wrong_or_incomplete_pair_stops_before_any_build(self):
        (self.places / "cities1000.zip").write_bytes(b"today's file")
        self.assertEqual(self.check(BASEMAP_INPUTS=str(self.places))[1], [])
        (self.places / "cities1000.zip").unlink()
        r, builds = self.check(BASEMAP_INPUTS=str(self.places))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(builds, [])

    def test_the_pins_are_checked_again_before_the_second_build(self):
        r, builds = self.check(BASEMAP_INPUTS=str(self.places), SPOIL=str(self.places / "admin1.txt"))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(len(builds), 1)

    def test_a_developer_without_the_pair_is_told_and_builds_as_before(self):
        r, builds = self.check()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("come live from GeoNames", r.stderr)
        self.assertEqual(len(builds), 2)
        self.assertNotIn("basemap-inputs", "".join(builds))


class ReproWorkflow(unittest.TestCase):
    def setUp(self):
        self.flow = yaml.safe_load((ROOT / ".github/workflows/reproducible.yml").read_text())
        self.job = self.flow["jobs"]["repro"]
        self.steps = self.job["steps"]

    def test_the_check_requires_the_verified_pair(self):
        build = next(s for s in self.steps if "make repro-check" in s.get("run", ""))
        places = next((s for s in self.steps if s.get("uses") == "./.github/actions/verified-basemap-inputs"), None)
        self.assertIsNotNone(places, "the job does not fetch the kept place inputs")
        self.assertLess(self.steps.index(places), self.steps.index(build))
        self.assertEqual(build["env"], {"BASEMAP_INPUTS": "${{ steps.%s.outputs.path }}" % places["id"], "REQUIRE_BASEMAP_INPUTS": "1"})

    def test_the_job_gains_only_the_right_to_read_artifacts(self):
        self.assertEqual(self.flow["permissions"], {"contents": "read"})
        self.assertEqual(self.job.get("permissions"), {"contents": "read", "actions": "read"})
        self.assertNotIn("pull_request_target", self.flow[True])   # YAML reads the key `on` as true
        self.assertIs(self.steps[0].get("with", {}).get("persist-credentials"), False)

    def test_the_action_looks_where_image_yml_saves_and_never_downloads_live(self):
        path = ROOT / ".github/actions/verified-basemap-inputs/action.yml"
        self.assertTrue(path.is_file())
        steps = yaml.safe_load(path.read_text())["runs"]["steps"]
        image = yaml.safe_load((ROOT / ".github/workflows/image.yml").read_text())["jobs"]["basemap-inputs"]["steps"]
        restore = next(s for s in steps if s.get("uses", "").startswith("actions/cache/restore@"))
        original = next(s for s in image if s.get("uses", "").startswith("actions/cache/restore@"))
        self.assertEqual((restore["uses"], restore["with"]["path"]), (original["uses"], original["with"]["path"]))
        text = path.read_text()
        self.assertIn("--verify-places", text)
        self.assertNotIn("--prepare-places", text)
        self.assertNotIn("restore-keys", text)


if __name__ == "__main__":
    unittest.main()
