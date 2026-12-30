# SPDX-License-Identifier: Apache-2.0
"""Exercise the GeoNames download and checksum stage without network access."""
from email.utils import formatdate
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "os/rootfs/fetch-basemap.sh"

helper = SCRIPT.with_name("download-basemap-input.py")
spec = importlib.util.spec_from_file_location("download_basemap_input", helper)
downloader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(downloader)

# The shell integration uses real checksums and a curl stand-in that can only
# read fixtures. Retry timing is tested below with synthetic curl responses.
FAKE_CURL = """#!/bin/sh
set -eu
while [ "$#" -gt 0 ]; do
    case "$1" in
        --disable|-fsS) ;;
        --proto) [ "$2" = =https ]; shift ;;
        --max-time|--write-out|--noproxy) shift ;;
        --output) output=$2; shift ;;
        --url) filename=${2##*/}; shift ;;
        *) echo "unexpected curl option: $1" >&2; exit 2 ;;
    esac
    shift
done
echo request >> "$T/$filename.attempts"
[ "$filename" != "${FAIL_FILE:-}" ] || exit 60
cp "$T/$filename.fixture" "$output"
printf '200\\n{}\\n'
"""


class RetryPolicy(unittest.TestCase):
    def run_responses(self, responses, filename="cities1000.zip"):
        elapsed = 0
        waits = []
        timeouts = []

        def transfer(command, *, timeout, **kwargs):
            nonlocal elapsed
            self.assertEqual(command[:7], ["curl", "--disable", "-fsS", "--proto", "=https", "--noproxy", "*"])
            self.assertEqual(command[command.index("--max-time") + 1], "90")
            self.assertEqual(command[-1], f"https://example.invalid/{filename}")
            timeouts.append(timeout)
            rc, status, headers, duration = next(responses)
            if duration >= timeout:
                raise subprocess.TimeoutExpired(command, timeout)
            elapsed += duration
            return subprocess.CompletedProcess(command, rc, f"{status}\n{json.dumps(headers)}")

        def sleep(delay):
            nonlocal elapsed
            elapsed += delay
            waits.append(delay)

        responses = iter(responses)
        with (patch.object(downloader.subprocess, "run", side_effect=transfer),
              patch.object(downloader.time, "monotonic", side_effect=lambda: elapsed),
              patch.object(downloader.time, "time", side_effect=lambda: 1800000000 + elapsed),
              patch.object(downloader.time, "sleep", side_effect=sleep)):
            result = downloader.download(f"https://example.invalid/{filename}", filename)
        return result, waits, timeouts

    def test_eventual_success_after_rate_limiting(self):
        blocked = (22, "429", {}, 0)
        ok = (0, "200", {}, 0)
        result, waits, timeouts = self.run_responses([blocked] * 4 + [ok])
        self.assertEqual(result, 0)
        self.assertEqual(waits, [15, 30, 60, 120])
        self.assertEqual(timeouts, [360, 345, 315, 255, 135])

    def test_both_downloads_succeed_after_two_connection_failures(self):
        attempts = {}
        for filename in ("cities1000.zip", "admin1.txt"):
            with self.subTest(file=filename):
                responses = [(7, "000", {}, 0)] * 2 + [(0, "200", {}, 0)]
                result, waits, timeouts = self.run_responses(responses, filename)
                self.assertEqual(result, 0)
                self.assertEqual(waits, [15, 30])
                attempts[filename] = len(timeouts)
        self.assertEqual(attempts, {"cities1000.zip": 3, "admin1.txt": 3})

    def test_stops_after_five_failed_attempts(self):
        result, waits, timeouts = self.run_responses([(7, "000", {}, 0)] * 5)
        self.assertEqual(result, 7)
        self.assertEqual({"cities1000.zip": len(timeouts)}, {"cities1000.zip": 5})
        self.assertEqual(waits, [15, 30, 60, 120])

    def test_retry_after_numeric_and_date_forms(self):
        future = formatdate(1800000100, usegmt=True)
        responses = [(22, "429", {"retry-after": [" 00045 "]}, 0),
                     (22, "503", {"retry-after": ["2", future]}, 5),
                     (0, "200", {}, 0)]
        result, waits, timeouts = self.run_responses(responses)
        self.assertEqual(result, 0)
        self.assertEqual(waits, [45, 50])
        self.assertEqual(timeouts, [360, 315, 260])

    def test_redirect_cannot_change_the_approved_origin(self):
        self.assertEqual(self.run_responses([(0, "302", {}, 0)]), (22, [], [360]))

    def test_invalid_or_past_retry_after_uses_backoff(self):
        headers = {"retry-after": ["+200", "-1", "200.5", "bad", "١٠٠",
                                   formatdate(1799999990, usegmt=True)]}
        result, waits, _ = self.run_responses([(22, "429", headers, 0), (0, "200", {}, 0)])
        self.assertEqual(result, 0)
        self.assertEqual(waits, [15])

    def test_retry_after_outside_deadline_never_retries(self):
        for value in ("360", "9" * 5000, formatdate(1800001000, usegmt=True),
                      "Sunday, 05-Jan-70 00:00:00 GMT"):
            with self.subTest(value=value[:40]):
                result, waits, timeouts = self.run_responses([(22, "429", {"retry-after": [value]}, 0)])
                self.assertEqual((result, waits, timeouts), (22, [], [360]))

    def test_admin1_exhausts_all_five_attempts(self):
        result, waits, timeouts = self.run_responses([(22, "429", {}, 0)] * 5, "admin1.txt")
        self.assertEqual(result, 22)
        self.assertEqual(waits, [15, 30, 60, 120])
        self.assertEqual(len(timeouts), 5)

    def test_transfer_and_fallback_wait_share_deadline(self):
        blocked = (22, "429", {}, 88)
        result, waits, timeouts = self.run_responses([blocked] * 3)
        self.assertEqual((result, waits, timeouts), (22, [15, 30], [360, 257, 139]))
        result, waits, timeouts = self.run_responses(
            [(22, "429", {"retry-after": ["350"]}, 0), (0, "200", {}, 90)]
        )
        self.assertEqual((result, waits, timeouts), (28, [350], [360, 10]))

    def test_permanent_or_signaled_failure_is_not_retried(self):
        for rc, status, expected in ((22, "404", 22), (60, "000", 60), (-15, "000", 143)):
            with self.subTest(rc=rc, status=status):
                self.assertEqual(self.run_responses([(rc, status, {}, 0)]), (expected, [], [360]))


@unittest.skipUnless(shutil.which("sha256sum"), "needs sha256sum")
class PlacesDownload(unittest.TestCase):
    def run_downloads(self, corrupt=None, fail_file="", command=None, local=None):
        # Cut out just the place downloads and real checksum check, as the
        # world-map test does for its extract loop.
        script = SCRIPT.read_text(encoding="utf-8")
        _, world_check, place_stage = script.partition('"$WORLD_BYTES" ]\n')
        downloads, unzip, _ = place_stage.partition("\nunzip ")
        _, _, definitions = script.partition('HERE=$(dirname "$0")\n')
        functions, modes, _ = definitions.partition('case "$DEST" in')
        self.assertTrue(world_check and unzip and modes, "could not locate the place download stage")

        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory).resolve()
            curl = work / "curl"
            curl.write_text(FAKE_CURL, encoding="utf-8")
            curl.chmod(0o755)
            env = {**os.environ, "PATH": f"{work}{os.pathsep}{os.environ['PATH']}",
                   "T": str(work), "HERE": str(SCRIPT.parent), "LC_ALL": "C", "FAIL_FILE": fail_file}
            for key, filename in (("CITIES", "cities1000.zip"), ("ADMIN1", "admin1.txt")):
                payload = key.encode()
                env[f"{key}_URL"] = f"https://example.invalid/{filename}"
                env[f"{key}_SHA"] = hashlib.sha256(payload).hexdigest()
                (work / f"{filename}.fixture").write_bytes(b"wrong bytes" if key == corrupt else payload)
            source = work / "handoff"
            source.mkdir()
            if local:
                local(source)
            env["SOURCE"] = str(source)
            result = subprocess.run(["sh", "-eu", "-c", functions + (command or downloads)], env=env,
                                    capture_output=True, text=True, timeout=10)
            attempts = {path.stem: len(path.read_text().splitlines()) for path in work.glob("*.attempts")}
        return result, attempts

    def test_both_pinned_checksums_pass(self):
        result, attempts = self.run_downloads()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(attempts, {"cities1000.zip": 1, "admin1.txt": 1})

    def test_permanent_city_failure_stops_the_place_stage(self):
        result, attempts = self.run_downloads(fail_file="cities1000.zip")
        self.assertEqual(result.returncode, 60, result.stderr)
        self.assertEqual(attempts, {"cities1000.zip": 1})
        self.assertEqual(result.stdout, "")

    def test_wrong_checksum_is_rejected(self):
        for key, filename in (("CITIES", "cities1000.zip"), ("ADMIN1", "admin1.txt")):
            with self.subTest(file=filename):
                result, attempts = self.run_downloads(corrupt=key)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(f"/{filename}: FAILED", result.stdout)
                self.assertEqual(attempts, {"cities1000.zip": 1, "admin1.txt": 1})

    def test_cold_fetch_hands_one_pair_to_both_architectures(self):
        command = """
place_inputs "$SOURCE" "$SOURCE" fetch
for arch in x86 arm64; do
    mkdir "$T/$arch"
    place_inputs "$SOURCE" "$SOURCE" verify
    place_inputs "$T/$arch" "$SOURCE" fetch
    cmp "$SOURCE/cities1000.zip" "$T/$arch/cities1000.zip"
    cmp "$SOURCE/admin1.txt" "$T/$arch/admin1.txt"
done
"""
        result, attempts = self.run_downloads(command=command)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(attempts, {"cities1000.zip": 1, "admin1.txt": 1})

    def test_verified_cache_hit_uses_no_network(self):
        def local(source):
            (source / "cities1000.zip").write_bytes(b"CITIES")
            (source / "admin1.txt").write_bytes(b"ADMIN1")

        result, attempts = self.run_downloads(
            command='place_inputs "$SOURCE" "$SOURCE" verify\nplace_inputs "$T" "$SOURCE" fetch',
            local=local,
        )
        self.assertEqual((result.returncode, attempts), (0, {}), result.stderr)

    def test_missing_local_file_only_fetches_that_file(self):
        result, attempts = self.run_downloads(
            command='place_inputs "$T" "$SOURCE" fetch',
            local=lambda source: (source / "admin1.txt").write_bytes(b"ADMIN1"),
        )
        self.assertEqual((result.returncode, attempts), (0, {"cities1000.zip": 1}), result.stderr)

    def test_incomplete_handoff_never_falls_back_to_network(self):
        for name, payload in (("cities1000.zip", b"CITIES"), ("admin1.txt", b"ADMIN1")):
            with self.subTest(present=name):
                result, attempts = self.run_downloads(
                    command='place_inputs "$T" "$SOURCE" verify',
                    local=lambda source: (source / name).write_bytes(payload),
                )
                self.assertEqual((result.returncode, attempts), (1, {}), result.stderr)

    def test_invalid_cached_file_never_falls_back_to_network(self):
        for name in ("cities1000.zip", "admin1.txt"):
            for mode in ("verify", "fetch"):
                with self.subTest(file=name, mode=mode):
                    result, attempts = self.run_downloads(
                        command=f'place_inputs "$T" "$SOURCE" {mode}',
                        local=lambda source: (source / name).write_bytes(b"bad"),
                    )
                    self.assertEqual((result.returncode, attempts), (1, {}), result.stderr)

    def test_unsafe_source_never_falls_back_to_network(self):
        for entry in ("cities1000.zip", "admin1.txt", None):
            with self.subTest(entry=entry):
                def local(source):
                    if entry:
                        (source / entry).symlink_to(source.parent / "missing")
                    else:
                        (source.parent / "alias").symlink_to(source, target_is_directory=True)

                path = "$SOURCE" if entry else "$T/alias"
                result, attempts = self.run_downloads(
                    command=f'place_inputs "$T" "{path}" fetch', local=local,
                )
                self.assertEqual((result.returncode, attempts), (1, {}), result.stderr)
