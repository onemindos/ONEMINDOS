# SPDX-License-Identifier: Apache-2.0
"""tools/maps/build-packs.sh with stub pmtiles/ogr2ogr: packs, pack.json, catalogue and its Ed25519 signature.

The real tools (gdal-bin, go-pmtiles) run on the R530 or a droplet; see docs/learning/offline-maps-toolchain.md.
"""
import base64
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import tempfile
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "tools", "maps", "build-packs.sh")
PACK_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

STUB_PMTILES = """#!/bin/sh
echo "$@" >> "$STUB_LOG"
case "$1" in
  verify) [ -s "$2" ] || { echo empty archive >&2; exit 1; } ;;
  extract) cp "$2" "$3" ;;
  convert) shift; for last; do :; done; cp "$2" "$last" ;;
esac
"""
STUB_OGR2OGR = """#!/bin/sh
echo "ogr2ogr $@" >> "$STUB_LOG"
head -c 4096 /dev/urandom > "$3"
"""


def openssl_ed25519():
    """An openssl that can sign and verify Ed25519 with -rawin (OpenSSL 3, not macOS LibreSSL)."""
    for candidate in ("openssl", "/opt/homebrew/bin/openssl", "/usr/local/bin/openssl"):
        try:
            out = subprocess.run([candidate, "version"], capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            continue
        if out.startswith("OpenSSL 3") or out.startswith("OpenSSL 4"):
            return candidate
    return None


OPENSSL = openssl_ed25519()


@unittest.skipUnless(OPENSSL, "needs OpenSSL 3+ for Ed25519")
class BuildPacks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        self.log = os.path.join(t, "calls.log")
        for name, body in (("pmtiles", STUB_PMTILES), ("ogr2ogr", STUB_OGR2OGR)):
            path = os.path.join(t, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        self.source = os.path.join(t, "world.mbtiles")
        db = sqlite3.connect(self.source)
        db.execute("create table metadata (name text, value text)")
        db.executemany("insert into metadata values (?, ?)", [("name", "OpenMapTiles"), ("format", "pbf")])
        db.commit()
        db.close()
        self.key = os.path.join(t, "key.pem")
        self.pub = os.path.join(t, "pub.pem")
        subprocess.run([OPENSSL, "genpkey", "-algorithm", "ed25519", "-out", self.key], check=True)
        subprocess.run([OPENSSL, "pkey", "-in", self.key, "-pubout", "-out", self.pub], check=True)
        self.out = os.path.join(t, "out")

    def run_script(self, *extra, tools=True, check=True):
        env = {**os.environ, "STUB_LOG": self.log, "OPENSSL": OPENSSL, "PMTILES": os.path.join(self.tmp.name, "pmtiles"),
               "OGR2OGR": os.path.join(self.tmp.name, "ogr2ogr" if tools else "missing-ogr2ogr")}
        args = ["bash", SCRIPT, "--source", self.source, "--out", self.out, "--base-url", "https://maps.example/packs",
                "--sign-key", self.key, *extra]
        return subprocess.run(args, env=env, capture_output=True, text=True, check=check)

    def calls(self):
        with open(self.log) as f:
            return f.read().splitlines()

    def test_builds_packs_catalogue_and_signature(self):
        self.run_script("--overview", "--region", "monaco:Monaco:7.40,43.72,7.45,43.76")
        catalogue_path = os.path.join(self.out, "regions.json")
        data = open(catalogue_path, "rb").read()
        doc = json.loads(data)
        self.assertEqual(doc["schema"], "onemind.map.regions/v1")
        self.assertEqual([r["id"] for r in doc["regions"]], ["monaco", "world-overview-z8"])
        for region in doc["regions"]:
            self.assertRegex(region["id"], PACK_ID)
            archive = os.path.join(self.out, "packs", region["id"], "archive.pmtiles")
            blob = open(archive, "rb").read()
            self.assertEqual(region["bytes"], len(blob))
            self.assertEqual(region["sha256"], hashlib.sha256(blob).hexdigest())
            self.assertEqual(region["url"], f"https://maps.example/packs/{region['id']}.pmtiles")
            record = json.load(open(os.path.join(self.out, "packs", region["id"], "pack.json")))
            self.assertEqual(set(record), {"id", "region", "bytes", "sha256", "installed_at"})
            self.assertEqual(record["sha256"], region["sha256"])
        # The signature is base64 of a raw Ed25519 signature over the exact catalogue bytes, as geo/map_packs.py reads it.
        sig = base64.b64decode(open(catalogue_path + ".sig", "rb").read(), validate=True)
        rawsig = os.path.join(self.tmp.name, "sig.bin")
        with open(rawsig, "wb") as f:
            f.write(sig)
        verify = ["pkeyutl", "-verify", "-pubin", "-inkey", self.pub, "-rawin", "-in", catalogue_path, "-sigfile", rawsig]
        self.assertEqual(subprocess.run([OPENSSL, *verify], capture_output=True).returncode, 0)
        with open(catalogue_path, "ab") as f:
            f.write(b" ")
        self.assertNotEqual(subprocess.run([OPENSSL, *verify], capture_output=True).returncode, 0, "tampered catalogue must fail")

    def test_converts_then_verifies_every_archive(self):
        self.run_script("--overview", "--region", "monaco:Monaco:7.40,43.72,7.45,43.76")
        calls = self.calls()
        self.assertTrue(calls[0].startswith("ogr2ogr -f PMTiles "))
        verified = [c for c in calls if c.startswith("verify ")]
        self.assertEqual(len(verified), 3)  # the converted file and both packs
        extract = [c for c in calls if c.startswith("extract ")]
        self.assertTrue(any("--maxzoom=8" in c for c in extract))
        self.assertTrue(any("--bbox=7.40,43.72,7.45,43.76" in c and "--maxzoom=14" in c for c in extract))

    def test_falls_back_to_pmtiles_convert_without_ogr2ogr(self):
        self.run_script("--region", "monaco:Monaco:7.40,43.72,7.45,43.76", tools=False)
        self.assertTrue(any(c.startswith("convert ") for c in self.calls()))

    def test_records_source_metadata(self):
        self.run_script("--overview")
        text = open(os.path.join(self.out, "source-metadata.txt")).read()
        self.assertIn("name=OpenMapTiles", text)

    def test_rejects_bad_input_before_doing_work(self):
        for extra in (("--region", "Bad_ID:Name:1,2,3,4"), ("--region", "ok:Name:1,2,3"), ("--region", "ok::1,2,3,4"), ("--max-zoom", "x", "--overview"), ()):
            result = self.run_script(*extra, check=False)
            self.assertNotEqual(result.returncode, 0, extra)
        self.assertFalse(os.path.exists(self.log), "no tool may run for rejected input")

    def test_a_failing_verify_stops_the_build(self):
        with open(self.source, "wb"):
            pass  # empty source: the stub ogr2ogr still writes bytes, so break verify with an empty extract instead
        open(os.path.join(self.tmp.name, "pmtiles"), "w").write("#!/bin/sh\nexit 1\n")
        result = self.run_script("--overview", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.out, "regions.json")))

    def test_catalogue_url_must_be_https(self):
        env = {**os.environ, "STUB_LOG": self.log, "OPENSSL": OPENSSL, "PMTILES": os.path.join(self.tmp.name, "pmtiles"),
               "OGR2OGR": os.path.join(self.tmp.name, "ogr2ogr")}
        args = ["bash", SCRIPT, "--source", self.source, "--out", self.out, "--base-url", "http://maps.example/packs",
                "--sign-key", self.key, "--overview"]
        self.assertNotEqual(subprocess.run(args, env=env, capture_output=True).returncode, 0)


class Pins(unittest.TestCase):
    def test_go_pmtiles_pin_matches_the_build_script(self):
        lock = yaml.safe_load(open(os.path.join(ROOT, "os", "versions.lock.yaml")))["map_builder"]["go_pmtiles"]
        script = open(os.path.join(ROOT, "tools", "maps", "build-pmtiles.sh")).read()
        self.assertIn(f"COMMIT={lock['commit']}", script)
        self.assertIn(f"GO_TOOLCHAIN={lock['toolchain']}", script)
        self.assertIn(f"SHA256_AMD64={lock['sha256']['linux_amd64']}", script)
        self.assertIn(f"SHA256_ARM64={lock['sha256']['linux_arm64']}", script)
        self.assertIn(f"VERSION={lock['version'].lstrip('v')}", script)

    def test_planetiler_pin_is_recorded_with_a_hash(self):
        planetiler = yaml.safe_load(open(os.path.join(ROOT, "os", "versions.lock.yaml")))["map_builder"]["planetiler"]
        self.assertRegex(planetiler["sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
