# SPDX-License-Identifier: Apache-2.0
"""I3 (MAP-2): the image build fetches the map glyphs and sprites with a sha256 check.

A tarball whose hash differs from the pin must fail the build and leave nothing behind; the pin in
fetch-onemind.sh must equal os/versions.lock.yaml; and the layout it extracts (fonts/, sprites/) is what the
Containerfile copies into the dashboard. A fake `curl` serves local files, so no network is needed."""
import hashlib, os, re, shutil, stat, subprocess, tarfile, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "os/rootfs/fetch-onemind.sh")
COMMIT = "028c18f713baecad011301ff7a69acc39bcc2ae7"


def read(path):
    with open(os.path.join(ROOT, path)) as f:
        return f.read()


class MapAssetsFetch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="mapassets")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.bin = os.path.join(self.dir, "bin")
        os.mkdir(self.bin)
        self.served = os.path.join(self.dir, "served.tgz")
        curl = os.path.join(self.bin, "curl")
        with open(curl, "w") as f:  # the script calls: curl ... -o <file> <url>
            f.write('#!/bin/sh\nwhile [ $# -gt 1 ]; do [ "$1" = -o ] && out=$2; shift; done\ncp "%s" "$out"\n' % self.served)
        os.chmod(curl, os.stat(curl).st_mode | stat.S_IEXEC)

    def tarball(self, extra=""):
        src = os.path.join(self.dir, "src", f"basemaps-assets-{COMMIT}")
        for rel in ("fonts/Noto Sans Regular/0-255.pbf", "sprites/v3/light.json", "scripts/not-shipped.js"):
            os.makedirs(os.path.dirname(os.path.join(src, rel)), exist_ok=True)
            with open(os.path.join(src, rel), "w") as f:
                f.write(rel + extra)
        with tarfile.open(self.served, "w:gz") as t:
            t.add(src, arcname=f"basemaps-assets-{COMMIT}")
        with open(self.served, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def run_script(self, script):
        dest = os.path.join(self.dir, "dest")
        env = {**os.environ, "PATH": self.bin + os.pathsep + os.environ["PATH"]}
        r = subprocess.run(["sh", script, "map-assets", "amd64", dest], env=env, capture_output=True, text=True)
        return r, dest

    def test_a_hash_mismatch_fails_the_build_and_extracts_nothing(self):
        self.tarball()
        r, dest = self.run_script(SCRIPT)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertFalse(os.path.exists(dest), "nothing may be extracted from a tarball that fails its hash")

    def test_the_pinned_hash_extracts_only_fonts_and_sprites(self):
        sha = self.tarball()
        patched = os.path.join(self.dir, "fetch.sh")
        with open(patched, "w") as f:  # same script, with the pin set to the fixture's hash
            f.write(re.sub(r"^MAP_ASSETS_SHA=.*$", f"MAP_ASSETS_SHA={sha}", read("os/rootfs/fetch-onemind.sh"), flags=re.M))
        r, dest = self.run_script(patched)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(os.listdir(dest)), ["fonts", "sprites"])
        self.assertTrue(os.path.isfile(os.path.join(dest, "fonts/Noto Sans Regular/0-255.pbf")))

    def test_the_pin_matches_the_lock_file_and_the_containerfile_serves_it(self):
        script, lock = read("os/rootfs/fetch-onemind.sh"), read("os/versions.lock.yaml")
        sha = re.search(r"^MAP_ASSETS_SHA=([0-9a-f]{64})$", script, re.M).group(1)
        self.assertEqual(re.search(r"^MAP_ASSETS_COMMIT=(\w+)$", script, re.M).group(1), COMMIT)
        block = lock[lock.index("  map_assets:"):]
        self.assertIn(f"commit: {COMMIT}", block)
        self.assertIn(f"sha256: {sha}", block)
        self.assertIn('fetch-onemind map-assets "$BUILDARCH"', read("os/rootfs/Containerfile"))
        self.assertIn("/dashboard/public/map-assets/", read(".gitignore"))


if __name__ == "__main__":
    unittest.main()
