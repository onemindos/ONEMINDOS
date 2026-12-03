# SPDX-License-Identifier: Apache-2.0
"""I26 ("Check my connection"): the image carries mtr-tiny and nothing around it. The report parser and the sandbox
arguments are tested in Go (internal/mtr); the route in core/tests/test_network_check.py."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


class MtrImage(unittest.TestCase):
    def test_mtr_tiny_is_in_the_debian_leg_without_the_gtk_build(self):
        pkgs = re.sub(r"#.*", "", read("os", "rootfs", "packages", "debian-common.txt")).split()
        self.assertIn("mtr-tiny", pkgs)
        self.assertNotIn("mtr", pkgs)  # the full package depends on GTK

    def test_the_command_the_host_runs_is_the_one_that_was_measured(self):
        go = read("internal", "mtr", "mtr.go")
        self.assertIn('"mtr", "--report", "--json", "-n", "-c", strconv.Itoa(Cycles)', go)
        self.assertIn("Cycles    = 10", go)

    def test_the_host_unit_gains_no_capability_for_it(self):
        unit = read("os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system", "onemind-host.service")
        self.assertIn("CapabilityBoundingSet=CAP_DAC_READ_SEARCH", unit)  # raw sockets live in the probe's own unit


if __name__ == "__main__":
    unittest.main()
