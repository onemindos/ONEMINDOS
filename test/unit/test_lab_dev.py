# SPDX-License-Identifier: Apache-2.0
"""scripts/lab-dev.sh (docs/learning/lab-live-loop.md): its refusals, run for real against a fake `ssh`.

No box is touched. `ssh`, `go` and `git`-free fakes come first on PATH: the fake ssh records every call, decodes the
root script the real one would send (base64 inside the command), answers the read-only preflight from the test's
settings, and swallows any tarball on stdin. The tests prove the script refuses before any change unless the host is
in the founder's allow-list file AND the box carries the lab-ring marker, and that the scripts it sends parse.
"""
import os, shutil, stat, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "lab-dev.sh"

FAKE_SSH = r'''#!/usr/bin/env python3
import base64, os, re, sys
log = os.environ["FAKE_LOG"]
n = len([f for f in os.listdir(log) if f.startswith("call-") and f.endswith(".sh")])
cmd = sys.argv[-1]
m = re.search(r"printf %s ([A-Za-z0-9+/=]+) \| base64 -d", cmd)
script = base64.b64decode(m.group(1)).decode() if m else ""
with open(os.path.join(log, f"call-{n}.sh"), "w") as f:
    f.write(script)
with open(os.path.join(log, f"call-{n}.args"), "w") as f:
    f.write("\n".join(sys.argv[1:]))
if not sys.stdin.isatty():
    data = sys.stdin.buffer.read()
    with open(os.path.join(log, f"call-{n}.stdin-bytes"), "w") as f:
        f.write(str(len(data)))
if "# lab-dev:preflight" in script:
    print("marker=" + os.environ.get("FAKE_MARKER", "no"))
    print("arch=x86_64")
    print("image_version=0.1.0-dev.9")
    print("gateway_unit=yes")
    print("ca_sha256=" + "ab" * 32)
    print("unit=onemind-gateway active=active code=image")
    print("unit=onemindd active=active code=image")
    print("devdir=none")
else:
    print("fake box ran: " + script.splitlines()[-1] if script else "fake box: no script")
sys.exit(int(os.environ.get("FAKE_SSH_RC", "0")))
'''


class LabDev(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin, self.log, self.cfg = self.tmp / "bin", self.tmp / "log", self.tmp / "cfg"
        for d in (self.bin, self.log, self.cfg):
            d.mkdir()
        (self.bin / "ssh").write_text(FAKE_SSH)
        (self.bin / "ssh").chmod(0o755)
        self.hosts = self.cfg / "lab-hosts"
        self.hosts.write_text("# lab ring only\n192.0.2.10   # the R530 lab VM\n")
        self.hosts.chmod(0o600)

    def run_script(self, *args, marker="yes", hosts_file=None, extra=None):
        env = {
            "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '/usr/bin:/bin')}",
            "HOME": str(self.tmp), "FAKE_LOG": str(self.log), "FAKE_MARKER": marker,
            "ONEMIND_LAB_HOSTS_FILE": str(hosts_file or self.hosts),
        }
        env.update(extra or {})
        return subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=120)

    def calls(self):
        return sorted(self.log.glob("call-*.sh"), key=lambda p: int(p.stem.split("-")[1]))

    def scripts(self):
        return [p.read_text() for p in self.calls()]

    def assert_refused_without_ssh(self, r, needle):
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("REFUSED", r.stderr)
        self.assertIn(needle, r.stderr)
        self.assertEqual(self.calls(), [], "the script contacted the box before its local checks passed")

    # ---- refusals: allow-list -------------------------------------------------------------------------------------
    def test_host_not_allow_listed_is_refused_before_any_ssh(self):
        for cmd in ("sync", "undo", "status"):
            r = self.run_script(cmd, "192.0.2.99", "--yes")
            self.assert_refused_without_ssh(r, "not in the allow-list")

    def test_listed_host_must_match_exactly(self):
        r = self.run_script("sync", "192.0.2.1", "--yes")  # a prefix of a listed address is not listed
        self.assert_refused_without_ssh(r, "not in the allow-list")
        r = self.run_script("sync", "0.2.10", "--yes")
        self.assert_refused_without_ssh(r, "not in the allow-list")

    def test_missing_allow_list_is_refused_and_never_created(self):
        missing = self.cfg / "nope" / "lab-hosts"
        r = self.run_script("sync", "192.0.2.10", "--yes", hosts_file=missing)
        self.assert_refused_without_ssh(r, "never creates it")
        self.assertFalse(missing.exists())
        self.assertFalse(missing.parent.exists())

    def test_allow_list_writable_by_others_is_refused(self):
        self.hosts.chmod(0o666)
        r = self.run_script("sync", "192.0.2.10", "--yes")
        self.assert_refused_without_ssh(r, "writable by others")
        self.hosts.chmod(0o620)
        r = self.run_script("sync", "192.0.2.10", "--yes")
        self.assert_refused_without_ssh(r, "writable by others")

    def test_allow_list_symlink_is_refused(self):
        link = self.cfg / "link-hosts"
        link.symlink_to(self.hosts)
        r = self.run_script("sync", "192.0.2.10", "--yes", hosts_file=link)
        self.assert_refused_without_ssh(r, "not a link")

    def test_host_with_shell_or_ssh_option_characters_is_refused(self):
        for bad in ("-oProxyCommand=x", "admin@192.0.2.10", "192.0.2.10;id", "lab box", "$(id)"):
            r = self.run_script("sync", bad, "--yes")
            self.assert_refused_without_ssh(r, "not a plain host")

    def test_bad_go_unit_name_is_refused(self):
        r = self.run_script("sync", "192.0.2.10", "--go", "--yes", extra={"ONEMIND_LAB_GO_UNITS": "sshd"})
        self.assert_refused_without_ssh(r, "not a OneMind unit")

    # ---- refusals: lab-ring marker --------------------------------------------------------------------------------
    def test_box_without_lab_marker_is_refused_after_a_read_only_check(self):
        for args in (("sync", "192.0.2.10", "--yes"), ("sync", "192.0.2.10", "--core", "--yes"),
                     ("undo", "192.0.2.10", "--yes")):
            for p in self.log.iterdir():
                p.unlink()
            r = self.run_script(*args, marker="no")
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertIn("no lab-ring marker", r.stderr)
            scripts = self.scripts()
            self.assertEqual(len(scripts), 1, "only the read-only preflight may run on an unmarked box")
            self.assertIn("# lab-dev:preflight", scripts[0])
            for verb in ("systemctl restart", "rm -rf", "install -d", "daemon-reload"):
                self.assertNotIn(verb, scripts[0])

    def test_script_never_creates_the_marker(self):
        text = SCRIPT.read_text()
        code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
        self.assertNotRegex(code, r"(touch|install|>)\s*[^\n]*lab-ring")
        r = self.run_script("sync", "192.0.2.10", "--core", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for s in self.scripts():
            self.assertNotRegex(s, r"(touch|install [^\n]*/dev/null|>)\s*\S*lab-ring")

    def test_status_reads_only_and_reports_a_missing_marker(self):
        r = self.run_script("status", "192.0.2.10", marker="no")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("MISSING", r.stdout)
        self.assertIn("ab" * 32, r.stdout)  # the box CA fingerprint, to compare with npm run dev:hub-pin
        self.assertEqual(len(self.calls()), 1)

    # ---- consent and the plan ---------------------------------------------------------------------------------------
    def test_without_yes_and_without_a_terminal_it_prints_the_plan_and_refuses(self):
        r = self.run_script("sync", "192.0.2.10", "--core")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("PYTHONPATH=/data/onemind/dev/core", r.stdout)
        self.assertIn("rerun with --yes", r.stderr)
        self.assertEqual(len(self.calls()), 1)

    def test_dry_run_changes_nothing(self):
        r = self.run_script("sync", "192.0.2.10", "--core", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Dry run: nothing changed", r.stdout)
        self.assertEqual(len(self.calls()), 1)

    # ---- the allowed path -------------------------------------------------------------------------------------------
    def test_core_sync_on_a_marked_listed_box_sends_the_gateway_and_a_run_drop_in(self):
        r = self.run_script("sync", "192.0.2.10", "--core", "--yes",
                            extra={"ONEMIND_LAB_SSH_KEY": str(self.tmp / "key"), "ONEMIND_LAB_USER": "admin"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = self.calls()
        self.assertEqual(len(calls), 2)
        install = calls[1].read_text()
        self.assertIn("# lab-dev:install-core", install)
        self.assertIn("need_marker", install.split("# lab-dev:install-core", 1)[1].splitlines()[1])
        self.assertIn("/run/systemd/system/onemind-gateway.service.d/90-onemind-lab-dev.conf", install)
        self.assertIn("Environment=PYTHONPATH=/data/onemind/dev/core", install)
        self.assertIn("wait_healthz", install)
        self.assertNotIn("/etc/systemd", install)  # the root is read-only; runtime drop-ins only
        self.assertGreater(int((self.log / "call-1.stdin-bytes").read_text()), 1000)  # the tarball of onemind_core
        args = (self.log / "call-1.args").read_text().splitlines()
        self.assertIn("admin@192.0.2.10", args)
        self.assertIn(str(self.tmp / "key"), args)
        self.assertIn("BatchMode=yes", args)

    def test_undo_removes_only_its_own_drop_ins_and_dev_dir(self):
        r = self.run_script("undo", "192.0.2.10", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        undo = self.calls()[1].read_text()
        self.assertIn("# lab-dev:undo", undo)
        self.assertIn("need_marker", undo)
        self.assertIn("/run/systemd/system/*.service.d/90-onemind-lab-dev.conf", undo)
        self.assertIn("rm -rf /data/onemind/dev", undo)

    def test_every_script_sent_to_the_box_parses(self):
        self.assertEqual(self.run_script("status", "192.0.2.10").returncode, 0)
        self.assertEqual(self.run_script("sync", "192.0.2.10", "--core", "--yes").returncode, 0)
        self.assertEqual(self.run_script("undo", "192.0.2.10", "--yes").returncode, 0)
        scripts = self.calls()
        self.assertGreaterEqual(len(scripts), 5)
        for p in scripts:
            r = subprocess.run(["bash", "-n", str(p)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{p.name}: {r.stderr}")

    def test_an_unreachable_box_stops_before_any_change(self):
        r = self.run_script("sync", "192.0.2.10", "--core", "--yes", extra={"FAKE_SSH_RC": "255"})
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("could not run the check", r.stderr)


@unittest.skipUnless(shutil.which("shellcheck"), "shellcheck not installed (CI's make lint runs it)")
class LabDevShellcheck(unittest.TestCase):
    def test_shellcheck_clean(self):
        r = subprocess.run(["shellcheck", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
