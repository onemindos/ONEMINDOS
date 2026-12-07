# SPDX-License-Identifier: Apache-2.0
"""os/rootfs/fetch-basemap.sh retries the world-map extract: a reset connection to the tile CDN failed three image
builds on 2026-12-06/07 and stopped the first signed release. The loop under test is cut out of the real script
and run with a stand-in go-pmtiles that fails a set number of times."""
import os, re, stat, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "os", "rootfs", "fetch-basemap.sh")


def retry_loop():
    with open(SCRIPT, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"^n=0\nuntil .*?^done\n", text, re.S | re.M)
    assert m, "the retry loop is gone from fetch-basemap.sh"
    return m.group(0)


class Retry(unittest.TestCase):
    def run_loop(self, fail_times):
        d = tempfile.mkdtemp()
        os.mkdir(os.path.join(d, "bin"))
        fake = os.path.join(d, "bin", "go-pmtiles")
        with open(fake, "w") as f:
            f.write('#!/bin/sh\nc=$(cat "$COUNT" 2>/dev/null || echo 0); c=$((c + 1)); echo "$c" > "$COUNT"\n'
                    '[ "$c" -gt "$FAIL" ] || exit 1\necho map > "$3"\n')
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IXUSR)
        sh = ('sleep() { echo "slept $1" >> "$T/sleeps"; }\n' + retry_loop() + 'echo LOOP-OK\n')
        env = {**os.environ, "T": d, "BUILD_URL": "https://example.invalid/x.pmtiles", "MAXZOOM": "6",
               "COUNT": os.path.join(d, "count"), "FAIL": str(fail_times)}
        r = subprocess.run(["sh", "-eu", "-c", sh], env=env, capture_output=True, text=True)
        tries = int(open(os.path.join(d, "count")).read())
        return r, tries, d

    def test_first_try_works_without_sleeping(self):
        r, tries, d = self.run_loop(0)
        self.assertEqual((r.returncode, tries), (0, 1), r.stderr)
        self.assertFalse(os.path.exists(os.path.join(d, "sleeps")))

    def test_two_failures_then_success(self):
        r, tries, d = self.run_loop(2)
        self.assertEqual((r.returncode, tries), (0, 3), r.stderr)
        self.assertIn("LOOP-OK", r.stdout)
        self.assertEqual(open(os.path.join(d, "sleeps")).read().split(), ["slept", "15", "slept", "30"])
        self.assertTrue(os.path.exists(os.path.join(d, "world.pmtiles")))

    def test_gives_up_after_five_tries_with_an_error(self):
        r, tries, _ = self.run_loop(99)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(tries, 5)
        self.assertIn("failed 5 times", r.stderr)
        self.assertNotIn("LOOP-OK", r.stdout)

    def test_the_checksum_still_decides(self):
        with open(SCRIPT, encoding="utf-8") as f:
            text = f.read()
        self.assertLess(text.index("until "), text.index('echo "$WORLD_SHA  $T/world.pmtiles" | sha256sum -c -'))


if __name__ == "__main__":
    unittest.main()
