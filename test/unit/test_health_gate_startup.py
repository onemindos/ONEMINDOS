# SPDX-License-Identifier: Apache-2.0
"""The shipped trial gate with a deterministic monotonic clock and guest-only commands."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / "os" / "gate" / "onemind-health-gate"


class HealthGateStartupTest(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory(prefix="onemind-gate-"))
        self.root = Path(temp)
        for path in ("bin", "state/etc", "esp"):
            (self.root / path).mkdir(parents=True)
        self.write("defaults", "ONEMIND_GATE_TIMEOUT=300\nONEMIND_GATE_TRIAL_TIMEOUT=900\n")
        self.write("cmdline", "quiet rauc.slot=B\n")
        self.write("os-release", "ONEMIND_VERSION=2\n")
        self.write("uptime", "0.0 0.0\n")
        self.write("state/pending", "B 2\n")
        self.write("esp/pending", "B 2\n")
        self.executable("bin/grub-editenv", "printf 'A_OK=1\\n'\n")
        self.executable("bin/rauc", 'printf "%s\\n" "$*" >> "$GATE_FIXTURE/rauc"\n')
        self.executable("bin/systemctl", 'echo "$*" >> "$GATE_FIXTURE/systemctl"\n')
        self.executable("bin/sync", "exit 0\n")
        self.executable("bin/timeout", 'shift 2\nexec "$@"\n')
        self.executable("bin/sleep", '''
read -r now _ <"$GATE_FIXTURE/uptime"
printf '%d.0 0.0\\n' "$((${now%%.*} + $1))" >"$GATE_FIXTURE/uptime"
''')
        self.executable("k3s", "exit 0\n")
        self.executable("probe", '''
read -r now _ <"$GATE_FIXTURE/uptime"
if [ -f "$GATE_FIXTURE/probe-latency" ]; then
    read -r start end <"$GATE_FIXTURE/probe-latency"
    if [ "${now%%.*}" = "$start" ]; then
        printf '%d.0 0.0\\n' "$end" >"$GATE_FIXTURE/uptime"
    fi
fi
awk -v now="${now%%.*}" '
    $1 <= now { sub(/^[0-9]+ /, ""); result=$0 }
    END { print result; exit (result !~ /^ok /) }
' "$GATE_FIXTURE/readiness"
''')
        replacements = {
            "/etc/default/onemind-health-gate": self.root / "defaults",
            "/dev/console": self.root / "console",
            "/proc/cmdline": self.root / "cmdline",
            "/proc/uptime": self.root / "uptime",
            "/usr/lib/os-release": self.root / "os-release",
            "/usr/lib/onemind/onemind-k3s-check": self.root / "probe",
            "/usr/lib/onemind/onemind-leaf-check": self.root / "probe",
            "/usr/lib/onemind/onemind-uki-check": self.root / "uki-check",
            "/usr/local/bin/k3s": self.root / "k3s",
            "STATE=/data/onemind": f"STATE={self.root / 'state'}",
        }
        script = GATE.read_text()
        for original, target in replacements.items():
            script = script.replace(original, str(target))
        self.write("gate", script)

    def write(self, name, content):
        (self.root / name).write_text(content, encoding="utf-8")

    def executable(self, name, script):
        self.write(name, "#!/bin/bash\n" + script)
        (self.root / name).chmod(0o700)

    def run_gate(self, readiness):
        self.write("readiness", readiness)
        env = dict(os.environ, GATE_FIXTURE=str(self.root),
                   PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
                   ONEMIND_ESP_STATE=str(self.root / "esp"), NOTIFY_SOCKET="")
        subprocess.run(["/bin/bash", "gate"], cwd=self.root, env=env,
                       check=True, timeout=30, capture_output=True)
        return (self.root / "state/gate.log").read_text()

    def assert_rolls_back(self, log, seconds, stage, verdict="image-bad"):
        self.assertIn(f"RESULT mark-bad slot=B version=2 verdict={verdict} after {seconds}s (last: fail G{stage}:", log)
        self.assertNotIn("RESULT mark-good", log)
        self.assertEqual((self.root / "rauc").read_text(), "status mark-bad booted\n")
        self.assertIn("reboot", (self.root / "systemctl").read_text())

    def test_slow_start_still_needs_three_consecutive_fresh_passes(self):
        log = self.run_gate("""0 fail G1: no API
40 fail G2: importing
480 fail G3: node starting
500 ok (full fresh check)
520 fail G4: core pod restarted
530 ok (full fresh check)
""")
        self.assertIn("K3S-READY after 480s; trial deadline 780s", log)
        self.assertIn("CHECK pass 1/3 at 530s", log)
        self.assertIn("CHECK pass 3/3 at 550s", log)
        self.assertIn("RESULT mark-good slot=B version=2 after 550s", log)
        self.assertEqual((self.root / "rauc").read_text(), "status mark-good booted\n")

    def test_missing_kubelet_expires_at_the_absolute_deadline(self):
        log = self.run_gate("0 fail G2: kubelet never answered\n")
        self.assertNotIn("K3S-READY", log)
        self.assert_rolls_back(log, 900, 2)

    def test_readiness_does_not_extend_the_absolute_deadline(self):
        log = self.run_gate("0 fail G2: importing\n880 fail G3: node not ready\n890 ok (one pass)\n")
        self.assertIn("K3S-READY after 880s; trial deadline 900s", log)
        self.assertIn("CHECK pass 1/3 at 890s", log)
        self.assertIn("RESULT mark-bad slot=B version=2 verdict=image-bad after 900s", log)
        self.assertNotIn("status mark-good", (self.root / "rauc").read_text())

    def test_successful_probe_at_the_deadline_cannot_commit(self):
        self.write("probe-latency", "890 900\n")
        log = self.run_gate("0 fail G2: importing\n870 ok (full fresh check)\n")
        self.assertIn("CHECK pass 2/3 at 880s", log)
        self.assertNotIn("CHECK pass 3/3", log)
        self.assertIn("RESULT mark-bad slot=B version=2 verdict=image-bad after 900s", log)
        self.assertEqual((self.root / "rauc").read_text(), "status mark-bad booted\n")

    def test_repeated_core_health_failure_uses_the_existing_verdict(self):
        log = self.run_gate("0 fail G2: importing\n120 fail G4: core pod not Ready\n")
        self.assertIn("K3S-READY after 120s; trial deadline 420s", log)
        self.assert_rolls_back(log, 420, 4, "environment-bad")

    def test_leaf_deadline_is_unchanged(self):
        self.write("state/etc/role", "leaf\n")
        log = self.run_gate("0 fail G3: NATS never started\n")
        self.assertNotIn("K3S-READY", log)
        self.assert_rolls_back(log, 300, 3)

    def test_mismatched_version_is_rejected_without_a_startup_wait(self):
        self.write("state/pending", "B 3\n")
        log = self.run_gate("0 ok (fresh)\n")
        self.assert_rolls_back(log, 0, 7)


if __name__ == "__main__":
    unittest.main()
