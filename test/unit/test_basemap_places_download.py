# SPDX-License-Identifier: Apache-2.0
"""Exercise the GeoNames download and checksum stage without network access."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "os/rootfs/fetch-basemap.sh"

# Model curl's retry policy for exit 7. Each transfer records an attempt, then
# returns the connection error or writes the fixture to curl's output file.
FAKE_CURL = """#!/bin/sh
set -eu
retries=0
retry_connection=0
while [ "$#" -gt 1 ]; do
    case "$1" in
        --retry) retries=$2; shift ;;
        --retry-all-errors|--retry-connrefused) retry_connection=1 ;;
        --retry-delay|--retry-max-time|--max-time|--proto) shift ;;
        -o) output=$2; shift ;;
        -fsSL) ;;
        *) echo "unexpected curl option: $1" >&2; exit 2 ;;
    esac
    shift
done
fixture=${1##*/}
transfer() {
    attempts=$((attempts + 1))
    echo "$attempts" > "$T/$fixture.attempts"
    if [ "$attempts" -le "$FAILURES" ]; then
        echo 'curl: (7) Connection refused' >&2
        return 7
    fi
    cp "$T/$fixture.fixture" "$output"
}
attempts=0
while :; do
    if transfer; then exit 0; fi
    [ "$retry_connection" -eq 1 ] && [ "$attempts" -le "$retries" ] || exit 7
done
"""


@unittest.skipUnless(shutil.which("sha256sum"), "needs sha256sum")
class PlacesDownload(unittest.TestCase):
    def run_downloads(self, failures=0, corrupt=None):
        # Cut out just the place downloads and real checksum check, as the
        # world-map test does for its extract loop.
        script = SCRIPT.read_text(encoding="utf-8")
        _, world_check, place_stage = script.partition('"$WORLD_BYTES" ]\n')
        downloads, unzip, _ = place_stage.partition("\nunzip ")
        self.assertTrue(world_check and unzip, "could not locate the place download stage")

        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            curl = work / "curl"
            curl.write_text(FAKE_CURL, encoding="utf-8")
            curl.chmod(0o755)
            env = {**os.environ, "PATH": f"{work}{os.pathsep}{os.environ['PATH']}",
                   "T": directory, "FAILURES": str(failures), "LC_ALL": "C"}
            for key, filename in (("CITIES", "cities1000.zip"), ("ADMIN1", "admin1.txt")):
                payload = key.encode()
                env[f"{key}_URL"] = f"https://example.invalid/{filename}"
                env[f"{key}_SHA"] = hashlib.sha256(payload).hexdigest()
                (work / f"{filename}.fixture").write_bytes(b"wrong bytes" if key == corrupt else payload)
            result = subprocess.run(["sh", "-eu", "-c", downloads], env=env,
                                    capture_output=True, text=True, timeout=10)
            attempts = {path.stem: int(path.read_text()) for path in work.glob("*.attempts")}
        return result, attempts

    def test_both_downloads_succeed_after_two_connection_failures(self):
        result, attempts = self.run_downloads(failures=2)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(attempts, {"cities1000.zip": 3, "admin1.txt": 3})

    def test_stops_after_five_failed_attempts(self):
        result, attempts = self.run_downloads(failures=5)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(attempts, {"cities1000.zip": 5})

    def test_wrong_checksum_is_rejected(self):
        for key, filename in (("CITIES", "cities1000.zip"), ("ADMIN1", "admin1.txt")):
            with self.subTest(file=filename):
                result, attempts = self.run_downloads(corrupt=key)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(f"/{filename}: FAILED", result.stdout)
                self.assertEqual(attempts, {"cities1000.zip": 1, "admin1.txt": 1})
