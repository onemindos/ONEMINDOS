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


class AgentTrialTest(unittest.TestCase):
    """A worker that runs the hub's k3s agent (WO-56): the shipped gate with the shipped onemind-agent-check.

    Only what the check looks at is made up: a timeline says what this machine and its hub do at which second of the
    fake clock. The check's own rules are tested in test_agent_check.py."""
    write = HealthGateStartupTest.write
    executable = HealthGateStartupTest.executable
    LOCAL_ONLY = "judged by the local part alone: this machine never reached the hub's cluster"

    def setUp(self):
        HealthGateStartupTest.setUp(self)
        box = self.root / "box"
        for path in ("proc/sys/kernel/random", "data/k3s/agent", "usr/local/bin", "usr/bin"):
            (box / path).mkdir(parents=True)
        (box / "data/onemind").symlink_to(self.root / "state")
        (box / "proc/uptime").symlink_to(self.root / "uptime")
        self.write("box/proc/stat", "btime 1500\n")
        self.write("box/proc/sys/kernel/random/boot_id", "this-boot\n")
        self.write("box/data/k3s/agent/server-ca.crt", "reached the cluster before\n")
        self.write("state/etc/role", "worker\n")
        self.write("state/etc/k3s-agent.yaml", 'server: "https://192.0.2.10:6443"\nnode-name: "worker-1"\n')
        self.executable("bin/now", '''
read -r now _ <"$GATE_FIXTURE/uptime"
awk -v now="${now%%.*}" -v key="$1=" '
    $1 <= now { for (i = 2; i <= NF; i++) if (index($i, key) == 1) v = substr($i, length(key) + 1) }
    END { print v }
' "$GATE_FIXTURE/timeline"
''')
        self.executable("bin/curl", '''
case "${@: -1}" in
  http://127.0.0.1:7480/healthz) [ "$(now onemindd)" = up ] && echo '{"boot_id":"this-boot"}' ;;
  http://127.0.0.1:7070/health) echo "ok boot_id=this-boot" ;;
  https://192.0.2.10:6443/ping) [ "$(now hub)" = up ] && printf pong ;;
  *) exit 7 ;;
esac
''')
        self.executable("bin/systemctl", '''
case "$*" in
  "is-active --quiet onemindd.service") ;;
  "show -p ActiveState --value k3s.service") echo inactive ;;
  show*k3s-agent.service) printf 'ActiveState=activating\\nMainPID=0\\nNRestarts=0\\n' ;;
  is-active*) exit 3 ;;
  *) echo "$*" >> "$GATE_FIXTURE/systemctl" ;;
esac
''')
        self.executable("bin/findmnt", "echo rw\n")
        self.executable("bin/date", '[ "$1" = -d ] || exec /bin/date "$@"\necho 1600\n')
        self.executable("box/usr/local/bin/k3s", '''
if [ -f "$GATE_FIXTURE/late" ]; then   # the hub's answer takes until this second
    read -r start end <"$GATE_FIXTURE/late"; read -r now _ <"$GATE_FIXTURE/uptime"
    if [ "$1 ${now%%.*}" = "kubectl $start" ]; then printf '%d.0 0.0\\n' "$end" >"$GATE_FIXTURE/uptime"; fi
fi
[ "$(now engine)" = up ] || exit 1
[ "$1" = kubectl ] && echo "True 2026-12-25T12:00:00Z"
exit 0
''')
        check = self.root / "agent-check"
        self.executable("agent-check", f'ONEMIND_GATE_ROOT="{box}" exec /bin/bash "{GATE.with_name("onemind-agent-check")}"\n')
        script = (self.root / "gate").read_text()
        self.assertEqual(script.count("/usr/lib/onemind/onemind-agent-check"), 1)
        self.write("gate", script.replace("/usr/lib/onemind/onemind-agent-check", str(check)))

    def run_gate(self, timeline, readiness="0 ok (another check)\n"):
        self.write("timeline", timeline)
        self.write("readiness", readiness)
        env = dict(os.environ, GATE_FIXTURE=str(self.root), PATH=f"{self.root / 'bin'}:{os.environ['PATH']}",
                   ONEMIND_ESP_STATE=str(self.root / "esp"), NOTIFY_SOCKET="")
        subprocess.run(["/bin/bash", "gate"], cwd=self.root, env=env, check=True, timeout=120, capture_output=True)
        return (self.root / "state/gate.log").read_text()

    def assert_kept(self, log, seconds):
        self.assertIn(f"RESULT mark-good slot=B version=2 after {seconds}s", log)
        self.assertEqual((self.root / "rauc").read_text(), "status mark-good booted\n")

    def assert_goes_back(self, log, verdict, last):
        self.assertIn(f"RESULT mark-bad slot=B version=2 verdict={verdict} after 900s (last: {last}", log)
        self.assertEqual((self.root / "rauc").read_text(), "status mark-bad booted\n")
        self.assertIn(f"version=2 verdict={verdict}\n", (self.root / "state/bad-releases").read_text())
        self.assertIn("reboot", (self.root / "systemctl").read_text())

    def test_good_update(self):
        log = self.run_gate("0 onemindd=up hub=up engine=up\n")
        self.assertIn("CHECK pass 3/3 at 20s: ok (fresh: onemindd boot_id", log)
        self.assertIn("Ready in the hub's cluster", log)
        self.assert_kept(log, 20)

    def test_hub_silent_for_five_minutes_then_good(self):
        log = self.run_gate("0 onemindd=up hub=silent engine=down\n300 hub=up engine=up\n")
        self.assertIn("CHECK wait at 290s: wait C1: the app engine does not answer; waiting for the hub", log)
        self.assertIn("CHECK pass 1/3 at 300s", log)
        self.assert_kept(log, 320)

    def test_a_short_silence_adds_no_pass_and_takes_none_away(self):
        log = self.run_gate("0 onemindd=up hub=up engine=up\n10 hub=silent engine=down\n40 hub=up engine=up\n")
        self.assertIn("CHECK pass 1/3 at 0s", log)
        self.assertEqual(log.count("CHECK wait"), 3)
        self.assertIn("CHECK pass 2/3 at 40s", log)
        self.assert_kept(log, 50)

    def test_hub_silent_to_the_end_is_the_environment(self):
        log = self.run_gate("0 onemindd=up hub=silent engine=down\n")
        self.assertNotIn("CHECK pass", log)
        self.assertNotIn("K3S-READY", log)
        self.assert_goes_back(log, "environment-bad", "wait C1:")

    def test_hub_answers_and_the_engine_never_comes_up(self):
        log = self.run_gate("0 onemindd=up hub=up engine=down\n")
        self.assert_goes_back(log, "image-bad", "fail C1:")

    def test_hub_comes_back_and_the_engine_never_comes_up(self):
        log = self.run_gate("0 onemindd=up hub=silent engine=down\n300 hub=up\n")
        self.assert_goes_back(log, "image-bad", "fail C1:")

    def test_local_failure_with_a_silent_hub(self):
        log = self.run_gate("0 onemindd=down hub=silent engine=down\n")
        self.assert_goes_back(log, "image-bad", "fail G1:")

    def test_local_failure_after_a_long_silence(self):
        log = self.run_gate("0 onemindd=up hub=silent engine=down\n800 onemindd=down\n")
        self.assertIn("CHECK wait at 790s", log)
        self.assert_goes_back(log, "image-bad", "fail G1:")

    def test_slow_start_then_a_silent_hub_is_the_environment(self):
        log = self.run_gate("0 onemindd=down hub=up engine=down\n200 onemindd=up\n400 hub=silent\n")
        self.assertIn("CHECK fail at 190s: fail G1:", log)
        self.assertIn("CHECK fail at 390s: fail C1:", log)
        self.assert_goes_back(log, "environment-bad", "wait C1:")

    def test_pass_after_the_deadline_does_not_commit(self):
        self.write("late", "890 900\n")
        log = self.run_gate("0 onemindd=up hub=silent engine=down\n870 hub=up engine=up\n")
        self.assertIn("CHECK pass 2/3 at 880s", log)
        self.assertNotIn("CHECK pass 3/3", log)
        self.assert_goes_back(log, "image-bad", "ok (")   # the hub was not silent at the end

    def test_check_that_breaks_off_is_not_a_silent_hub(self):
        broken = 'if [ "$(now check)" = broken ]; then exit 1; fi\necho "wait C1: x"; exit 2\n'
        self.executable("agent-check", broken)
        log = self.run_gate("0 check=fine\n600 check=broken\n")
        self.assertIn("CHECK wait at 590s", log)
        self.assert_goes_back(log, "image-bad", "fail: the check ended without a line")

    def test_first_contact_still_open_is_judged_by_the_local_part(self):
        (self.root / "box/data/k3s/agent/server-ca.crt").unlink()
        log = self.run_gate("0 onemindd=up hub=silent engine=down\n")
        self.assertIn(self.LOCAL_ONLY, log)
        self.assert_kept(log, 20)

    def test_first_contact_still_open_does_not_excuse_a_local_failure(self):
        (self.root / "box/data/k3s/agent/server-ca.crt").unlink()
        log = self.run_gate("0 onemindd=down hub=silent engine=down\n")
        self.assert_goes_back(log, "image-bad", "fail G1:")

    def test_committed_boot_reports_and_never_goes_back(self):
        (self.root / "state/pending").unlink()
        (self.root / "esp/pending").unlink()
        log = self.run_gate("0 onemindd=up hub=up engine=up\n")
        self.assertIn("AGENT-FRESH ok", log)
        self.assertEqual((self.root / "rauc").read_text(), "status mark-good booted\n")

    def test_only_a_worker_with_the_settings_file_gets_the_agent_check(self):
        settings = self.root / "state/etc/k3s-agent.yaml"
        for role, present in (("worker", False), ("hub", True), ("leaf", True), ("hub\nworker", True), (None, True)):
            with self.subTest(role=role, present=present):
                (self.root / "uptime").write_text("0.0 0.0\n")
                self.write("state/pending", "B 2\n")
                self.write("state/gate.log", "")
                settings.unlink(missing_ok=True)
                if present:
                    self.write("state/etc/k3s-agent.yaml", "{}\n")
                (self.root / "state/etc/role").unlink(missing_ok=True)
                if role:
                    self.write("state/etc/role", role + "\n")
                log = self.run_gate("0 onemindd=down hub=silent engine=down\n")
                self.assertIn("CHECK pass 3/3 at 20s: ok (another check)", log)


if __name__ == "__main__":
    unittest.main()
