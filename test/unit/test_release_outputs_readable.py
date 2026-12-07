# SPDX-License-Identifier: Apache-2.0
"""Public files copied from a release key folder into an output folder must be world-readable (release preflight,
2026-12-07). CI writes the key folders ($RUNNER_TEMP/keys, sbkeys) under umask 077 and the release scripts run as root
in a container, so a plain `cp` leaves a root-only 0600 file. The runner's own user then fails to read it: the artifact
upload in the build jobs (run 47870537694), and the installer job's `openssl x509 -in out/image-x86_64-efi/db.crt` in
release mode. Every copy from KEYDIR, SBDIR, the key working folder $K or SBCERT (SBDIR/db.crt on a one-go release)
into $OUTDIR must be `install -m 0644`.

Run: python3 -I -m unittest discover -s test/unit -p 'test_release_outputs_readable.py'
"""
import os
import re
import stat
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = [os.path.join(ROOT, "os", "update", "build-release.sh"), os.path.join(ROOT, "os", "assemble", "release-image.sh")]
FROM_KEYS = re.compile(r'("\$(KEYDIR|SBDIR|K)/[^"]*"|"\$SBCERT")\s+"\$OUTDIR/')


def key_to_out_lines(path):
    with open(path, encoding="utf-8") as f:
        return [l.strip() for l in f if FROM_KEYS.search(l) and re.match(r"(cp|install|mv|cat)\b", l.strip())]


class OutputsReadable(unittest.TestCase):
    def test_every_copy_from_a_key_folder_into_outdir_sets_mode_0644(self):
        found = {}
        for p in SCRIPTS:
            for line in key_to_out_lines(p):
                found.setdefault(os.path.basename(p), []).append(line)
                self.assertTrue(line.startswith("install -m 0644 "), f"{os.path.basename(p)}: {line}")
        # build-release.sh: the staged keyring, the bundle's keyring and its db.crt; release-image.sh: the image's db.crt
        self.assertEqual(len(found.get("build-release.sh", [])), 3, found)
        self.assertEqual(len(found.get("release-image.sh", [])), 1, found)

    def test_the_image_db_crt_line_gives_a_readable_file_from_a_0600_source(self):
        line = key_to_out_lines(SCRIPTS[1])[0]
        d = tempfile.mkdtemp()
        sb, out = os.path.join(d, "sb"), os.path.join(d, "out")
        os.mkdir(sb)
        os.mkdir(out)
        with open(os.path.join(sb, "db.crt"), "w") as f:
            f.write("-----BEGIN CERTIFICATE-----\n")
        os.chmod(os.path.join(sb, "db.crt"), 0o600)       # what umask 077 gives the sbkeys folder's files
        subprocess.run(["sh", "-eu", "-c", line], env={**os.environ, "SBDIR": sb, "OUTDIR": out}, check=True)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(out, "db.crt")).st_mode), 0o644)


if __name__ == "__main__":
    unittest.main()
