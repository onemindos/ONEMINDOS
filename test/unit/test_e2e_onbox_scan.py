# SPDX-License-Identifier: Apache-2.0
"""The e2e-systemd on-box scan check (deploy/verify/tests/e2e-systemd/CRITERIA-ONBOX-SCAN.md, OS1-OS7; #2399).

Static guards only (the check itself runs in ci-deploy's e2e-systemd job): the criteria are pre-registered, run.sh
judges every one of them, the record it ages is the hub's copy and never the repository's, and the signatures the
mirror serves come from the scanner's own pinned image and pass sigtool's signing-key check before use."""

import hashlib
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E2E = os.path.join(ROOT, "deploy", "verify", "tests", "e2e-systemd")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class OnBoxScanCheck(unittest.TestCase):
    script = read("deploy", "verify", "tests", "e2e-systemd", "run.sh")

    def test_the_criteria_are_preregistered(self):
        with open(os.path.join(E2E, "CRITERIA-ONBOX-SCAN.md"), "rb") as fh:
            h = hashlib.sha256(fh.read()).hexdigest()
        self.assertIn(h, read("test", "qemu", "PREREGISTRATION.sha256"))

    def test_run_sh_judges_every_criterion(self):
        for n in range(1, 7):
            self.assertRegex(self.script, rf'(res PASS|check) "OS{n} ')
        self.assertIn('check "$APP becomes Available in k3s"', self.script)  # OS7 is the existing check

    def test_only_the_hubs_copy_of_the_record_is_aged(self):
        self.assertIn('p = "/opt/onemind/apps/%s/scan.json" % sys.argv[1]', self.script)
        self.assertNotRegex(self.script, r"\$REPO/apps/[^ ]*scan\.json")
        self.assertIn("timedelta(days=8)", self.script)

    def test_the_mirror_serves_only_files_the_signing_key_verified(self):
        self.assertIn("sed -n 's/^CLAMAV_IMAGE = ", self.script)  # the box's own pinned ClamAV image
        self.assertIn("grep -q '^Verification OK'", self.script)
        self.assertIn('--network none -v "$CVD:/db:ro"', self.script)
        self.assertIn('-v "$CVD:/srv:ro"', self.script)
        self.assertIn("ONEMIND_APPSTORE_CLAMAV_MIRROR=http://$CVDM_IP:8080", self.script)

    def test_the_image_pin_the_harness_reads_exists(self):
        src = read("core", "onemind_core", "appstore", "imagescan.py")
        self.assertRegex(src, re.compile(r'^CLAMAV_IMAGE = "docker\.io/clamav/clamav@sha256:[0-9a-f]{64}"$', re.M))


if __name__ == "__main__":
    unittest.main()
