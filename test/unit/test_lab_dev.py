# SPDX-License-Identifier: Apache-2.0
"""scripts/lab-dev.sh (docs/learning/lab-live-loop.md): its refusals, run for real against a fake `ssh`.

No box is touched. `ssh`, `go` and `git`-free fakes come first on PATH: the fake ssh records every call, decodes the
root script the real one would send (base64 inside the command), answers the read-only preflight from the test's
settings, and swallows any tarball on stdin. The tests prove the script refuses before any change unless the host is
in the founder's allow-list file AND the box carries the lab-ring marker, and that the scripts it sends parse.
"""
import io, os, pty, select, shutil, stat, subprocess, sys, tarfile, tempfile, time, unittest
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
env_dump = "\n".join(f"{k}={v}" for k, v in os.environ.items())
with open(os.path.join(log, f"call-{n}.env"), "w") as f:
    f.write(env_dump)
if not sys.stdin.isatty():
    data = sys.stdin.buffer.read()
    with open(os.path.join(log, f"call-{n}.stdin"), "wb") as f:
        f.write(data)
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
    print("k3s=yes")
    if os.environ.get("FAKE_UNLOCK_UNTIL"):
        print("unlock_until=" + os.environ["FAKE_UNLOCK_UNTIL"])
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

    # ---- sudo: the admin password, typed once by the person at the keyboard ----------------------------------------
    def test_without_a_terminal_nothing_is_asked_and_an_empty_password_line_is_sent(self):
        r = self.run_script("sync", "192.0.2.10", "--core", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("password", (r.stdout + r.stderr).lower())
        for i in range(len(self.calls())):
            data = (self.log / f"call-{i}.stdin").read_bytes()
            self.assertTrue(data.startswith(b"\n"), f"call {i}: the first stdin line must be the (empty) password")
        self.assertGreater(len((self.log / "call-1.stdin").read_bytes()), 1000)  # the tarball still follows

    def run_on_terminal(self, *args, password="Corr3ct horse!$x", marker="yes"):
        """Run the script with a real pseudo-terminal as stdin and controlling terminal; type PASSWORD at the prompt."""
        env = {
            "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '/usr/bin:/bin')}",
            "HOME": str(self.tmp), "FAKE_LOG": str(self.log), "FAKE_MARKER": marker,
            "ONEMIND_LAB_HOSTS_FILE": str(self.hosts), "TERM": "dumb",
        }
        pid, fd = pty.fork()
        if pid == 0:  # child: the pty is stdin, stdout, stderr and the controlling terminal (/dev/tty)
            os.execvpe("bash", ["bash", str(SCRIPT), *args], env)
        out, typed, deadline = b"", False, time.monotonic() + 120
        while time.monotonic() < deadline:
            r, _, _ = select.select([fd], [], [], 0.5)
            if fd in r:
                try:
                    chunk = os.read(fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                out += chunk
            if not typed and b"sudo password for" in out:
                os.write(fd, password.encode() + b"\n")
                typed = True
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        return os.waitstatus_to_exitcode(status), out.decode(errors="replace"), typed

    def test_password_typed_at_a_terminal_reaches_the_box_only_on_stdin(self):
        pw = "Corr3ct horse!$x"
        rc, out, typed = self.run_on_terminal("sync", "192.0.2.10", "--core", "--yes", password=pw)
        self.assertTrue(typed, "the script did not ask for the sudo password at the terminal:\n" + out)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count("sudo password for"), 1, "the password must be asked exactly once")
        self.assertNotIn(pw, out, "the password was echoed or printed")
        calls = self.calls()
        self.assertEqual(len(calls), 2)
        for i in range(len(calls)):
            stdin = (self.log / f"call-{i}.stdin").read_bytes()
            self.assertTrue(stdin.startswith(pw.encode() + b"\n"), f"call {i}: password is not the first stdin line")
            self.assertNotIn(pw, (self.log / f"call-{i}.args").read_text(), "the password is on the ssh command line")
            self.assertNotIn(pw, (self.log / f"call-{i}.env").read_text(), "the password is in ssh's environment")
            self.assertNotIn(pw, calls[i].read_text(), "the password is inside the root script")
        tail = (self.log / "call-1.stdin").read_bytes()[len(pw) + 1:]
        self.assertEqual(tail[:2], b"\x1f\x8b", "the gateway tarball must follow the password line unchanged")
        for f in self.tmp.rglob("*"):  # nothing the script wrote outside the fake box's own log holds it
            if f.is_file() and self.log not in f.parents:
                self.assertNotIn(pw.encode(), f.read_bytes(), f"password stored in {f}")

    # ---- sync --dashboard -------------------------------------------------------------------------------------------
    def built_dist(self):
        dist = self.tmp / "dist"
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_text("<!doctype html><title>OneMind</title>" + "x" * 2000)
        (dist / "assets" / "app.js").write_text("console.log(1)\n" * 200)
        return dist

    def test_dashboard_sync_pushes_a_build_and_bind_mounts_it_in_the_gateway_only(self):
        dist = self.built_dist()
        r = self.run_script("sync", "192.0.2.10", "--dashboard", "--yes", extra={"ONEMIND_LAB_DASHBOARD_DIST": str(dist)})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("BindReadOnlyPaths=/data/onemind/dev/dashboard:/usr/lib/onemind/dashboard", r.stdout)
        calls = self.calls()
        self.assertEqual(len(calls), 2, "preflight, then one dashboard install; no core or Go push")
        install = calls[1].read_text()
        body = install.split("# lab-dev:install-dashboard", 1)[1].splitlines()
        self.assertEqual(body[1], "need_marker")
        for needle in ("write_gateway_dropin", "systemctl restart onemind-gateway.service", "wait_healthz",
                       "chown -R root:root", "-type f -exec chmod 0644", "-type d -exec chmod 0755",
                       "! -type f ! -type d"):
            self.assertIn(needle, install)
        self.assertNotIn("/etc/systemd", install)
        stdin = (self.log / "call-1.stdin").read_bytes()
        self.assertEqual(stdin[:3], b"\n\x1f\x8b", "the (empty) password line, then the gzip of the build")

    def test_dashboard_without_index_or_with_a_link_is_refused_before_any_change(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        linked = self.built_dist()
        (linked / "assets" / "evil").symlink_to("/etc/shadow")
        for dist, needle in ((empty, "no index.html"), (linked, "link or special file"), (self.tmp / "nope", "not a dashboard build")):
            for p in self.log.iterdir():
                p.unlink()
            r = self.run_script("sync", "192.0.2.10", "--dashboard", "--yes", extra={"ONEMIND_LAB_DASHBOARD_DIST": str(dist)})
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn(needle, r.stderr)
            self.assertEqual(len(self.calls()), 1, "only the read-only preflight may run")

    def test_default_sync_does_not_push_the_dashboard(self):
        r = self.run_script("sync", "192.0.2.10", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("dashboard", r.stdout)
        self.assertIn("PYTHONPATH", r.stdout)

    def test_the_gateway_drop_in_keeps_both_dev_parts(self):
        """write_gateway_dropin, as sent to the box, run for real with its paths moved into a temp folder."""
        r = self.run_script("sync", "192.0.2.10", "--core", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        script = self.calls()[1].read_text()
        fn = script[script.index("write_gateway_dropin() {"):]
        fn = fn[:fn.index("\n}\n") + 3]
        run, dev = self.tmp / "run", self.tmp / "dev"
        fn = fn.replace("/run/systemd/system", str(run)).replace("/data/onemind/dev", str(dev))
        dropin = run / "onemind-gateway.service.d" / "90-onemind-lab-dev.conf"
        def compose():
            r = subprocess.run(["bash", "-euc", fn + "\nwrite_gateway_dropin"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return [l for l in dropin.read_text().splitlines() if not l.startswith("#")]
        (dev / "core").mkdir(parents=True)
        self.assertEqual(compose(), ["[Service]", f"Environment=PYTHONPATH={dev}/core"])
        (dev / "dashboard").mkdir()
        self.assertEqual(compose(), ["[Service]", f"Environment=PYTHONPATH={dev}/core",
                                     f"BindReadOnlyPaths={dev}/dashboard:/usr/lib/onemind/dashboard"])
        (dev / "core").rmdir()
        self.assertEqual(compose(), ["[Service]", f"BindReadOnlyPaths={dev}/dashboard:/usr/lib/onemind/dashboard"])

    # ---- unlock (8 hours) and lock ----------------------------------------------------------------------------------
    def test_unlock_without_a_terminal_is_refused_after_the_read_only_check(self):
        r = self.run_script("unlock", "192.0.2.10", "--yes")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("typed at a terminal", r.stderr)
        self.assertEqual(len(self.calls()), 1, "an agent can never unlock: only the preflight ran")

    def test_unlock_typed_at_a_terminal_writes_an_expiring_sudo_rule_under_run_only(self):
        pw = "Lab pw 8h!"
        rc, out, typed = self.run_on_terminal("unlock", "192.0.2.10", "--yes", password=pw)
        self.assertTrue(typed, out)
        self.assertEqual(rc, 0, out)
        self.assertNotIn(pw, out)
        self.assertIn("lab-dev.sh lock 192.0.2.10", out)
        script = self.calls()[1].read_text()
        body = script.split("# lab-dev:unlock", 1)[1].splitlines()
        self.assertEqual(body[1], "need_marker", "unlock only on a marked lab box, checked on the box first")
        self.assertIn("lab_log", body[2])
        for needle in ("NOTAFTER=", "NOPASSWD: ALL", "visudo -cqf", "chmod 0440", "/run/onemind-lab-unlock/lab-dev",
                       "/run/onemind/lab-unlock.json", "28800"):
            self.assertIn(needle, script)
        self.assertNotIn(pw, script)
        for line in script.splitlines():  # every write of the rule or its state is under /run (memory), never /etc or /data
            if "> " in line and ("lab-unlock" in line):
                self.assertRegex(line, r"> \S*(/run/|\$tmp|\\\"\$tmp)")
        self.assertNotIn("/etc/sudoers", script)

    def test_unlock_on_an_unmarked_box_is_refused(self):
        rc, out, typed = self.run_on_terminal("unlock", "192.0.2.10", "--yes", marker="no")
        self.assertEqual(rc, 3, out)
        self.assertIn("no lab-ring marker", out)
        self.assertEqual(len(self.calls()), 1)

    def test_lock_works_even_without_the_marker_and_removes_the_rule_and_state(self):
        r = self.run_script("lock", "192.0.2.10", "--yes", marker="no")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        script = self.calls()[1].read_text()
        self.assertIn("# lab-dev:lock", script)
        self.assertIn("rm -f /run/onemind-lab-unlock/lab-dev", script)
        self.assertIn("/run/onemind/lab-unlock.json", script)
        self.assertIn("lab_log", script.split("# lab-dev:lock", 1)[1])

    def test_status_shows_the_unlock(self):
        r = self.run_script("status", "192.0.2.10", extra={"FAKE_UNLOCK_UNTIL": "2026-12-13T05:00:00Z"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("unlocked (sudo without a password) until 2026-12-13T05:00:00Z", r.stdout)
        r = self.run_script("status", "192.0.2.10")
        self.assertIn("locked (sudo needs the password)", r.stdout)

    def test_every_change_on_the_box_is_logged_first(self):
        dist = self.built_dist()
        for args in (("sync", "192.0.2.10", "--core", "--yes"), ("undo", "192.0.2.10", "--yes"),
                     ("sync", "192.0.2.10", "--dashboard", "--yes")):
            for p in self.log.iterdir():
                p.unlink()
            r = self.run_script(*args, extra={"ONEMIND_LAB_DASHBOARD_DIST": str(dist)})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            script = self.calls()[1].read_text()
            tag = next(l for l in script.splitlines() if l.startswith("# lab-dev:"))
            body = script.split(tag, 1)[1].splitlines()
            self.assertEqual(body[1], "need_marker", tag)
            self.assertTrue(body[2].startswith("lab_log "), f"{tag}: the change is logged before it is made")
        self.assertIn(">> /data/onemind/lab-dev.log", script)

    # ---- app: the throwaway side copy (founder, 2026-12-12, option 1) ---------------------------------------------
    def make_app(self, name="demo"):
        app = self.tmp / "apps" / name
        (app / "manifests").mkdir(parents=True)
        (app / "onemind.app.yaml").write_text(f"metadata:\n  id: {name}\nspec: {{}}\n")
        (app / "manifests" / "kustomization.yaml").write_text("resources: []\n")
        return app

    def pushed_names(self, call):
        data = (self.log / f"{call.stem}.stdin").read_bytes()
        payload = data.split(b"\n", 1)[1]  # after the sudo password line
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as t:
            return {m.name.lstrip("./") for m in t.getmembers()}

    def test_app_push_sends_the_app_its_images_and_the_sandbox_check_and_runs_it_apart(self):
        app = self.make_app()
        img = self.tmp / "demo-image.tar"
        img.write_bytes(b"not really an image")
        r = self.run_script("app", "192.0.2.10", str(app), "--image", str(img), "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("approval", r.stdout)  # the plan says what is skipped
        call = self.calls()[1]
        script = call.read_text()
        self.assertIn("# lab-dev:install-app", script)
        names = self.pushed_names(call)
        for want in ("app/onemind.app.yaml", "app/manifests/kustomization.yaml", "images/0.tar",
                     "tool/onemind_core/labdev_app.py", "tool/onemind_core/policy.py", "tool/app-objects.yaml"):
            self.assertIn(want, names)
        self.assertFalse(any("__pycache__" in n for n in names))
        # the sandbox check runs as the gateway's user, never as root, and nothing is applied when it refuses
        self.assertIn("runuser -u onemind -- env -i", script)
        self.assertIn("from onemind_core.labdev_app import main", script)
        refused = script.index("the install sandbox refused the copy")
        record = script.index(">> /data/onemind/lab-dev-apps/$id")
        fresh = script.index('delete namespace "$ns"')
        apply = script.index('apply -n "$ns" -f "$work/out/objects.yaml"')
        self.assertLess(refused, record)
        self.assertLess(record, fresh, "recorded before anything runs, so undo and boot always find it")
        self.assertLess(fresh, apply, "every push starts with empty data")
        self.assertIn("ns=labdev-$id", script)
        self.assertNotIn("app-$id", script)
        self.assertIn('comm -13 "$work/before" "$work/after" > "$work/imported"', script)
        self.assertIn("port-forward", r.stdout)

    def test_app_push_refuses_a_bad_folder_or_image_before_any_ssh(self):
        app = self.make_app()
        cases = [((str(self.tmp / "nope"),), "not an app folder")]
        bad = self.make_app("Bad_Name")
        cases.append(((str(bad),), "not an app id"))
        linked = self.make_app("linked")
        (linked / "manifests" / "evil.yaml").symlink_to("/etc/passwd")
        cases.append(((str(linked),), "link or special file"))
        cases.append(((str(app), "--image", str(self.tmp / "missing.tar")), "not a plain file"))
        for args, needle in cases:
            r = self.run_script("app", "192.0.2.10", *args, "--yes")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn(needle, r.stderr)
            self.assertEqual(self.calls(), [])

    def test_app_push_on_an_unmarked_box_is_refused(self):
        r = self.run_script("app", "192.0.2.10", str(self.make_app()), "--yes", marker="no")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual(len(self.calls()), 1)

    def test_undo_also_removes_the_app_copies_by_their_label(self):
        r = self.run_script("undo", "192.0.2.10", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        undo = self.calls()[1].read_text()
        self.assertIn("delete namespace -l onemind.io/lab-dev=true", undo)
        self.assertIn("rm -rf /data/onemind/lab-dev-apps", undo)
        self.assertLess(undo.index("delete namespace -l"), undo.index("rm -rf /data/onemind/lab-dev-apps"),
                        "the record goes only after the copies are gone (else boot could not find them)")

    def test_the_app_push_script_parses_and_logs_first(self):
        r = self.run_script("app", "192.0.2.10", str(self.make_app()), "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        script = self.calls()[1]
        p = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        body = script.read_text().split("# lab-dev:install-app", 1)[1].splitlines()
        self.assertEqual(body[1:3], ["need_marker", "lab_log \"${1:-password}\" 'app demo " + body[2].split("app demo ")[1]])

    def test_the_boot_clean_up_unit_is_enabled_and_conditional(self):
        unit = (ROOT / "os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-labdev-clean.service").read_text()
        self.assertIn("ConditionPathExists=/data/onemind/lab-dev-apps\n", unit)
        self.assertIn("ReadWritePaths=/data/onemind/lab-dev-apps\n", unit)
        self.assertIn("onemind-labdev-clean.service", (ROOT / "os/rootfs/Containerfile").read_text())

    def test_the_image_includes_only_the_run_folder_unlock_writes(self):
        inc = ROOT / "os/rootfs/layers/onemind/etc/sudoers.d/zz-onemind-lab-unlock"
        rules = [l for l in inc.read_text().splitlines() if l.strip() and not l.startswith("#")]
        self.assertEqual(rules, ["@includedir /run/onemind-lab-unlock"], "the image itself grants nothing")
        self.assertIn("UNLOCK_DIR=/run/onemind-lab-unlock\n", SCRIPT.read_text())
        self.assertIn("chmod 0440 /etc/sudoers.d/zz-onemind-lab-unlock;", (ROOT / "os/rootfs/Containerfile").read_text())


FAKE_SUDO = r'''#!/usr/bin/env python3
# A stand-in for sudo on the box: reads a password the way sudo -S does (one byte at a time from fd 0, up to the
# newline), records its own argument list, and for a command runs nothing but records the script and its stdin.
import os, sys
log = os.environ["SUDO_LOG"]
args = sys.argv[1:]
with open(os.path.join(log, "sudo-argv"), "a") as f:
    f.write(" ".join(args) + "\n")
def read_line():
    b = b""
    while True:
        c = os.read(0, 1)
        if not c or c == b"\n":
            return b
        b += c
nopasswd = os.environ.get("FAKE_NOPASSWD") == "1"
if args[:2] == ["-n", "true"]:
    sys.exit(0 if nopasswd else 1)
if "-v" in args:
    sys.exit(0 if read_line().decode() == os.environ["FAKE_PW"] else 1)
if "-n" in args and not nopasswd:
    sys.exit(1)
if "-S" in args and read_line().decode() != os.environ["FAKE_PW"]:
    sys.exit(1)
i = args.index("-c")
with open(os.path.join(log, "root-script"), "w") as f:
    f.write(args[i + 1])
with open(os.path.join(log, "root-stdin"), "wb") as f:
    f.write(sys.stdin.buffer.read())
print("root script ran")
'''


class RemoteSudo(unittest.TestCase):
    """The command the box's login shell runs (lab-dev.sh REMOTE_SUDO), run for real with a fake sudo."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin, self.log = self.tmp / "bin", self.tmp / "log"
        self.bin.mkdir(); self.log.mkdir()
        (self.bin / "sudo").write_text(FAKE_SUDO)
        (self.bin / "sudo").chmod(0o755)
        # Record the real command lab-dev.sh sends, through the fake ssh of the tests above.
        box = LabDev(methodName="test_dry_run_changes_nothing")
        box.setUp()
        self.addCleanup(box.doCleanups)
        r = box.run_script("sync", "192.0.2.10", "--core", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.command = (box.log / "call-1.args").read_text().split("admin@192.0.2.10\n", 1)[1]  # all after the host
        self.script = box.calls()[1].read_text()

    def box(self, stdin, pw="right-pw", nopasswd=False):
        env = {"PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '/usr/bin:/bin')}", "SUDO_LOG": str(self.log),
               "FAKE_PW": pw, "FAKE_NOPASSWD": "1" if nopasswd else "0"}
        return subprocess.run(["bash", "-c", self.command], input=stdin, env=env, capture_output=True, timeout=60)

    def test_right_password_runs_the_root_script_with_the_payload_intact(self):
        payload = bytes(range(256)) * 50 + b"\nlast line\n"
        r = self.box(b"right-pw\n" + payload)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.log / "root-stdin").read_bytes(), payload)
        self.assertEqual((self.log / "root-script").read_text().strip(), self.script.strip())
        self.assertNotIn("right-pw", (self.log / "sudo-argv").read_text())
        self.assertIn("-k -S", (self.log / "sudo-argv").read_text())  # never a cached ticket
        self.assertTrue((self.log / "sudo-argv").read_text().strip().endswith("lab-dev password"))

    def test_wrong_password_stops_before_the_root_script(self):
        r = self.box(b"wrong\n" + b"x" * 5000)
        self.assertEqual(r.returncode, 9, r.stderr)
        self.assertIn(b"sudo refused the password", r.stderr)
        self.assertFalse((self.log / "root-script").exists())

    def test_empty_password_without_passwordless_sudo_stops_with_a_hint(self):
        r = self.box(b"\n")
        self.assertEqual(r.returncode, 9, r.stderr)
        self.assertIn(b"run scripts/lab-dev.sh from a terminal", r.stderr)
        self.assertFalse((self.log / "root-script").exists())

    def test_passwordless_sudo_box_needs_no_password_and_keeps_the_payload(self):
        r = self.box(b"\n" + b"tarball-bytes", nopasswd=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.log / "root-stdin").read_bytes(), b"tarball-bytes")
        self.assertNotIn("-S", (self.log / "sudo-argv").read_text())
        self.assertTrue((self.log / "sudo-argv").read_text().strip().endswith("lab-dev nopasswd"))


@unittest.skipUnless(shutil.which("shellcheck"), "shellcheck not installed (CI's make lint runs it)")
class LabDevShellcheck(unittest.TestCase):
    def test_shellcheck_clean(self):
        r = subprocess.run(["shellcheck", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
