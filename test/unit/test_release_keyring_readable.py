# SPDX-License-Identifier: Apache-2.0
"""The public keyring that build-release.sh writes next to its outputs must be world-readable. With the release keys
CI writes KEYDIR under umask 077 and the script runs as root in a container; a plain `cp` kept mode 0600 and the
artifact upload (the runner's own user) failed with EACCES in every build of the first real release run."""
import os, re, stat, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "os", "update", "build-release.sh")


class KeyringReadable(unittest.TestCase):
    def setUp(self):
        with open(SCRIPT, encoding="utf-8") as f:
            self.lines = f.read().splitlines()

    def keyring_writes(self):
        return [l.strip() for l in self.lines if re.search(r'"\$OUTDIR/[^"]*keyring\.pem"\s*(#.*)?$', l)
                and not l.lstrip().startswith("#")]

    def test_every_output_keyring_is_installed_0644(self):
        writes = self.keyring_writes()
        self.assertEqual(len(writes), 2, writes)          # prepare (stage) and the bundle record
        for w in writes:
            self.assertTrue(w.startswith('install -m 0644 "$K/ca.pem" '), w)

    def test_install_from_a_private_mode_source_gives_a_readable_file(self):
        d = tempfile.mkdtemp()
        src, out = os.path.join(d, "ca.pem"), os.path.join(d, "out")
        os.mkdir(out)
        with open(src, "w") as f:
            f.write("-----BEGIN CERTIFICATE-----\n")
        os.chmod(src, 0o600)                              # what umask 077 gives the key directory's files
        line = [l for l in self.keyring_writes() if l.endswith('"$OUTDIR/keyring.pem"')][0]
        subprocess.run(["sh", "-eu", "-c", line], env={**os.environ, "K": d, "OUTDIR": out}, check=True)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(out, "keyring.pem")).st_mode), 0o644)


if __name__ == "__main__":
    unittest.main()
