# SPDX-License-Identifier: Apache-2.0
"""The first-boot battery's F0 and F10 verdict logic (test/qemu/firstboot.py), fed canned guest output.

No VM: a fake `vm.run` returns what the booted image prints, so these tests pin how F0 and F10 read it.
F0 must take the NATS version from os/versions.lock.yaml (the pin the image build downloads), not a
hard-coded string, and F10 must accept the rescue console started at runtime but not enabled.
"""
import contextlib, importlib.util, io, json, os, re, subprocess, sys, tempfile, unittest, unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeVM:
    def __init__(self, out):
        self.out = out

    def run(self, cmd, timeout=None):
        return 0, self.out


class F11GatewayOrder(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()

    def verdict(self, order, seconds=40.8, results_dir=None):
        echo = "root@onemind:~# grep -E '^(After|Wants|Requires)=' /unit; echo ---; systemctl stop gateway\n"
        result = {"seconds": seconds, "bad": [], "phases": {"first_response_ms": 90, "gateway_exec_ms": 18}}
        quiet(self.fb.f11, FakeVM(echo + order + "\nRESULT " + json.dumps(result) + "\n"), results_dir)
        return self.fb.RESULTS[-1]["verdict"]

    def test_echo_is_ignored_and_actual_order_is_required(self):
        self.assertEqual(self.verdict("After=onemind-starting.service\r\nWants=onemind-starting.service"), "PASS")
        self.assertEqual(self.verdict("Wants=onemind-starting.service"), "FAIL")

    def test_real_network_online_dependency_fails(self):
        for order in ("After=onemind-starting.service network-online.target\nWants=",
                      "After=onemind-starting.service\nWants=network-online.target"):
            with self.subTest(order=order):
                self.assertEqual(self.verdict(order), "FAIL")
                self.assertEqual(self.verdict(order.replace("network-online.target", "")), "PASS")

    def test_incomplete_or_ambiguous_order_is_not_evidence(self):
        after, wants = "After=onemind-starting.service", "Wants=onemind-starting.service"
        for name, order in (
            ("no answer", ""),
            ("Wants= missing", after + "\nRequires=system.slice"),
            ("Wants without its equals sign", after + "\nWants onemind-starting.service"),
            ("Wants= only inside another line", after + "\n# systemctl show " + wants),
            ("missing service", "After=\nWants=\nRequires="),
            ("a second After= hides the first", "After=network-online.target\n" + after + "\n" + wants),
            ("a second Wants= hides the first", after + "\nWants=network-online.target\n" + wants),
            ("answers for two units", "\n".join((after, wants, "Requires=", "", after, wants, "Requires="))),
            ("Requires= twice", "\n".join((after, wants, "Requires=", "Requires=system.slice"))),
        ):
            with self.subTest(name):
                self.assertEqual(self.verdict(order), "FAIL")

    def test_empty_wants_and_requires_are_real_answers(self):
        self.assertEqual(self.verdict("Requires=\r\nWants=\r\nAfter=onemind-starting.service\r"), "PASS")

    def test_over_budget_fails_and_keeps_phase_evidence(self):
        order = "After=onemind-starting.service\nWants="
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.verdict(order, 40.8, d), "PASS")
            self.assertEqual(self.verdict(order, 105.6, d), "FAIL")
            with open(os.path.join(d, "perf-dashboard.json")) as stream:
                summary = json.load(stream)
            self.assertEqual(summary["time_to_dashboard_s"], 105.6)
            self.assertEqual(summary["phases"]["gateway_exec_ms"], 18)


class F11LifespanEvidence(unittest.TestCase):
    unit = "onemind-gateway.service"
    begin = "Waiting for application startup."
    end = "Application startup complete."

    def observe(self, entries, *, apply_grep=True):
        def check_output(argv, **kwargs):
            if argv[0] == "systemctl":
                return b"1008000" if argv[-1] == self.unit else b"1004000"
            self.assertEqual(argv[:6], ["journalctl", "-b", "-u", self.unit, "-n", "4"])
            self.assertEqual(argv[7:], ["--output=json", "--output-fields=MESSAGE", "--no-pager"])
            self.assertEqual(kwargs, {"stderr": subprocess.DEVNULL, "timeout": 5})
            # Model journalctl's MESSAGE filter. Translate PCRE2's strict end for Python < 3.14.
            pattern = argv[6].removeprefix("--grep=").replace(r"\z", r"\Z")
            return "\n".join(
                json.dumps({"MESSAGE": message, "__MONOTONIC_TIMESTAMP": str(stamp)})
                for unit, stamp, message in entries
                if unit == argv[3] and (not apply_grep or re.search(pattern, message))
            ).encode()

        probe = load_firstboot().F11_PY
        with unittest.mock.patch("subprocess.check_output", side_effect=check_output), \
             unittest.mock.patch("time.time", side_effect=[0, 180]), \
             unittest.mock.patch("time.monotonic_ns", return_value=1_000_000_000), \
             unittest.mock.patch("socket.create_connection") as connect, \
             contextlib.redirect_stdout(io.StringIO()) as stream:
            exec(probe, {})
        connect.assert_not_called()
        self.assertNotIn("synthetic-secret", stream.getvalue())
        return json.loads(stream.getvalue().removeprefix("RESULT "))["phases"]

    def test_reports_both_phases_with_or_without_uvicorn_prefix(self):
        for prefix in ("INFO:     ", ""):
            with self.subTest(prefix=prefix):
                phases = self.observe([(self.unit, 1_020_000, prefix + self.begin),
                                       (self.unit, 1_030_000, prefix + self.end)])
                self.assertEqual(phases, {"first_response_ms": None, "page_ready_ms": 4,
                                          "gateway_exec_ms": 8, "lifespan_begin_ms": 20, "lifespan_end_ms": 30})

    def test_ignores_other_units_suffixes_and_unrelated_messages(self):
        entries = [("other.service", 1_015_000, self.begin),
                   (self.unit, 1_020_000, "INFO:     " + self.begin + " synthetic-secret"),
                   (self.unit, 1_030_000, self.end + "\n"),
                   (self.unit, 1_040_000, "INFO:     Unrelated message synthetic-secret")]
        for apply_grep in (True, False):
            with self.subTest(apply_grep=apply_grep):
                self.assertEqual(self.observe(entries, apply_grep=apply_grep),
                                 {"first_response_ms": None, "page_ready_ms": 4, "gateway_exec_ms": 8})


class F24FirmwareEvidence(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()
        self.probe = {"__name__": "test_fwupd"}
        exec(self.fb.F24_FWUPD_PY, self.probe)

    def test_activation_timeout_is_distinct_from_generic_timeout_and_denial(self):
        classify = self.probe["classify"]
        error = b"GDBus.Error:org.freedesktop.DBus.Error."
        self.assertEqual(classify(1, error + b"TimedOut: Failed to activate service 'org.freedesktop.fwupd': timed out"),
                         "activation-timeout")
        self.assertEqual(classify(1, error + b"NoReply: Message recipient disconnected"), "bus-no-reply")
        self.assertEqual(classify(1, error + b"TimedOut: Operation timed out"), "bus-timeout")
        self.assertEqual(classify(1, error + b"AccessDenied: details"), "bus-access-denied")
        self.assertEqual(classify(124, b""), "command-timeout")

    def test_no_devices_is_only_a_success_for_discovery(self):
        no_devices = self.probe["classify"](2, b"Idle...: 0%No detected devices\n")
        self.assertEqual(no_devices, "no-devices")
        lines = ('F24_FWUPD_version={"rc": 2, "error": "no-devices"}\r\n'
                 'F24_FWUPD_discovery={"rc": 2, "error": "no-devices"}\r\n')
        checks = self.fb.f24_fwupd_checks(self.fb.f24_fwupd_evidence(lines))
        self.assertEqual(checks, {"fwupdmgr": False, "fwupd_get_devices_runs": True})
        checks = self.fb.f24_fwupd_checks({"version": {"rc": 0}, "discovery": {"rc": 2, "error": "other-error"}})
        self.assertEqual(checks, {"fwupdmgr": True, "fwupd_get_devices_runs": False})

    def test_probe_emits_only_fixed_error_category_and_runs_version_once(self):
        def call(argv, **kwargs):
            self.assertEqual(argv, ["fwupdmgr", "--version"])
            kwargs["stdout"].write(b"Failed to connect to daemon: synthetic-device-id")
            return 1

        with unittest.mock.patch("tempfile.TemporaryFile", return_value=io.BytesIO()), \
             unittest.mock.patch("subprocess.call", side_effect=call) as command, \
             unittest.mock.patch.dict(self.probe, {"state": lambda: {"ActiveState": "inactive"}}), \
             contextlib.redirect_stdout(io.StringIO()) as stream:
            self.probe["main"]("version")
        command.assert_called_once()
        self.assertNotIn("synthetic-device-id", stream.getvalue())
        evidence = self.fb.f24_fwupd_evidence(stream.getvalue())["version"]
        self.assertEqual((evidence["rc"], evidence["error"]), (1, "daemon-connect-error"))


def quiet(fn, *args):
    """Run a check without its ===> line on the test output (the verdict is read from RESULTS)."""
    with contextlib.redirect_stdout(io.StringIO()):
        fn(*args)


class F0NatsVersion(unittest.TestCase):
    def setUp(self):
        import yaml
        self.fb = load_firstboot()
        self.fb.RESULTS.clear()
        nats = yaml.safe_load(open(os.path.join(ROOT, "os", "versions.lock.yaml")))["onemind_layer"]["nats_server"]
        self.version, self.sha = str(nats["version"]), nats["amd64"]["binary"]

    def guest(self, nats_line):
        units = "".join(f"UNIT {u} {'enabled' if u == 'onemind-firstboot' else 'disabled'}\n" for u in self.fb.UNITS)
        return (f"onemindd v0.0.0\nonemind v0.0.0\n{nats_line}\r\nNATSSHA={self.sha}\nGATEWAY-IMPORT ok\n"
                f"DASH ok\nTUF ok\n{units}")

    def test_pinned_version_passes(self):
        quiet(self.fb.f0, FakeVM(self.guest(f"nats-server: {self.version}")), "x86_64-efi")
        self.assertEqual(self.fb.RESULTS[-1]["verdict"], "PASS", self.fb.RESULTS[-1]["detail"])

    def test_other_version_fails(self):
        quiet(self.fb.f0, FakeVM(self.guest("nats-server: v0.0.1")), "x86_64-efi")
        self.assertEqual(self.fb.RESULTS[-1]["verdict"], "FAIL")
        self.assertIn("nats_server_runs=False", self.fb.RESULTS[-1]["detail"])

    def test_version_prefix_is_not_enough(self):
        # v2.15.3 must not match v2.15.30: the version is anchored at the end of the line.
        quiet(self.fb.f0, FakeVM(self.guest(f"nats-server: {self.version}0")), "x86_64-efi")
        self.assertEqual(self.fb.RESULTS[-1]["verdict"], "FAIL")

    def test_no_hard_coded_nats_version(self):
        src = open(os.path.join(ROOT, "test", "qemu", "firstboot.py")).read()
        self.assertNotIn(r"nats-server: v2\.", src)


class F10RescueRuntimeStarted(unittest.TestCase):
    def setUp(self):
        self.fb = load_firstboot()
        self.fb.RESULTS.clear()

    def run_f10(self, enabled):
        out = (f"ENABLED={enabled}\nACTIVE=active\nK3S=inactive\nNOAUTH=401\nWITH=200\nJSON=200\n"
               "JSONOK=yes\nAFTER=active\n")
        quiet(self.fb.f10, FakeVM(out), "0" * 64)
        return self.fb.RESULTS[-1]

    def test_not_enabled_but_active_passes(self):
        r = self.run_f10("disabled")
        self.assertEqual(r["verdict"], "PASS", r["detail"])

    def test_enabled_in_etc_fails(self):
        # The image never enables it (F0); an enabled unit means the image changed and F0/F10 disagree.
        self.assertEqual(self.run_f10("enabled")["verdict"], "FAIL")

    def test_missing_or_masked_unit_fails(self):
        for state in ("not-found", "masked", ""):
            with self.subTest(state=state):
                self.assertEqual(self.run_f10(state)["verdict"], "FAIL")


GOOD_F15 = (
    "PKG=libpam-systemd openssh-server sudo\nADMIN=admin:x:1000:1000:OneMind admin:/home/admin:/bin/bash\n"
    "SHADOWLINE=0\nEXTRASH=0\nSLOTKEYS0=0\nSSH0=inactive\nLISTEN0=0\nNFT0=0\n"
    "ADDRC=0\nSSH1=active\nLISTEN1=2\nNFT1=1\nHK=/data/onemind/ssh/ssh_host_ed25519_key\nSLOTKEYS1=0\nKEYLOGIN=admin\n"
    "PWRC=0\nPWRC2=255\nPWOUT=admin@127.0.0.1: Permission denied (publickey).\n"
    "permitrootlogin no\npasswordauthentication no\nkbdinteractiveauthentication no\nauthenticationmethods publickey\n"
    "allowusers admin\nTTY2=enabled\nF15LOGIN good_who=admin good_sudo=0 bad_denied=True bad_shell=False\n"
    "KIOSK=active\nSESS=1\n")


class F15OwnerShell(unittest.TestCase):
    """F15 (CRITERIA-FIRSTBOOT.md section 11): every sub-check must be able to fail on its own."""

    def setUp(self):
        self.fb = load_firstboot()

    def verdict(self, out):
        return self.fb.f15_judge(out)

    def test_good_output_passes_every_check(self):
        c = self.verdict(GOOD_F15)
        self.assertTrue(all(c.values()), c)

    def mutate(self, old, new):
        self.assertIn(old, GOOD_F15)
        return self.verdict(GOOD_F15.replace(old, new))

    def test_each_failure_is_caught(self):
        for old, new, key in (
            ("SHADOWLINE=0", "SHADOWLINE=1", "no_baked_password"),            # a hash baked into /etc/shadow
            ("EXTRASH=0", "EXTRASH=1", "no_baked_password"),
            ("SLOTKEYS0=0", "SLOTKEYS0=2", "no_slot_hostkeys"),               # shared host keys in the image
            ("SSH0=inactive", "SSH0=active", "no_key_sshd_inactive"),         # sshd up with no owner key
            ("LISTEN0=0", "LISTEN0=1", "no_key_nothing_listens"),
            ("SSH1=active", "SSH1=inactive", "key_starts_sshd"),              # the first key did not start sshd
            ("NFT1=1", "NFT1=0", "firewall_opens_22"),
            ("KEYLOGIN=admin", "KEYLOGIN=Permission denied", "key_login"),
            ("PWRC2=255", "PWRC2=0", "password_refused"),                     # password login accepted
            ("Permission denied (publickey)", "Welcome", "password_refused"),
            ("passwordauthentication no", "passwordauthentication yes", "sshd_config"),
            ("allowusers admin", "allowusers admin root", "sshd_config"),
            ("TTY2=enabled", "TTY2=disabled", "tty2_enabled"),
            ("good_sudo=0", "good_sudo=None", "tty2_login"),
            ("good_who=admin", "good_who=None", "tty2_login"),
            ("bad_denied=True", "bad_denied=False", "tty2_wrong_password_refused"),
            ("bad_shell=False", "bad_shell=True", "tty2_wrong_password_refused"),  # a wrong password reached a shell
            ("KIOSK=active", "KIOSK=failed", "kiosk_starts"),
            ("SESS=1", "SESS=0", "kiosk_starts"),                             # no logind session: libpam-systemd missing
            ("PKG=libpam-systemd openssh-server sudo", "PKG=openssh-server sudo", "packages"),
            ("/bin/bash", "/usr/sbin/nologin", "admin_uid1000_bash"),
        ):
            with self.subTest(change=new):
                self.assertFalse(self.mutate(old, new)[key], key)

    def test_f15_guest_login_survives_early_input_being_dropped(self):
        # #1217: the shell prompt can appear before the session reads input, and the first command typed then is lost
        # (good_who=None although the login worked). Run F15's real guest script against a fake login(1) that prints
        # its prompt, drops what arrives in the next 2 s (as a tty flush would), then answers; the script must ask again.
        import shutil, stat, subprocess, sys, tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        fake = os.path.join(d, "login")
        open(fake, "w").write(f"""#!{sys.executable}
import sys, time, termios
w = lambda t: (sys.stdout.write(t), sys.stdout.flush())
w("Password: ")
a = termios.tcgetattr(0); a[3] &= ~termios.ECHO; termios.tcsetattr(0, termios.TCSAFLUSH, a)
pw = sys.stdin.readline()
a[3] |= termios.ECHO; termios.tcsetattr(0, termios.TCSANOW, a)
if "wrong" in pw:
    w("\\nLogin incorrect\\n"); sys.exit(1)
w("\\n$ ")
time.sleep(2); termios.tcflush(0, termios.TCIFLUSH)
for line in sys.stdin:
    if "SUDOID" in line: w("SUDOID=0 DONE5\\n")
    elif "WHO=" in line: w("WHO=admin MARK2\\n$ ")
    elif line.startswith("exit"): break
""")
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        script = self.fb.F15_PY.replace('"/bin/login"', repr(fake))
        r = subprocess.run([sys.executable, "-I", "-c", script], capture_output=True, text=True, timeout=120,
                           env={"F15_PW": "pw-for-the-test", "PATH": os.environ["PATH"]})
        self.assertIn("F15LOGIN good_who=admin good_sudo=0 bad_denied=True bad_shell=False", r.stdout, r.stdout + r.stderr)
        self.assertIn("F15GOT good=", r.stdout)

    def test_f15_guest_login_waits_for_echo_off_before_typing_the_password(self):
        # Battery flake F15 tty2_login=False (runs 47268429206, 47277397388): PAM's misc_conv prints "Password: " and
        # only then turns echo off with tcsetattr(TCSAFLUSH), discarding anything typed in between. This fake login(1)
        # does the same with a 1 s gap, and hangs (as login would until its timeout) when the password was flushed.
        # The script must wait for echo off, so the good login reaches the shell and the bad one is refused.
        import shutil, stat, subprocess, sys, tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        fake = os.path.join(d, "login")
        open(fake, "w").write(f"""#!{sys.executable}
import select, sys, time, termios
w = lambda t: (sys.stdout.write(t), sys.stdout.flush())
w("Password: ")
time.sleep(1)
a = termios.tcgetattr(0); a[3] &= ~termios.ECHO; termios.tcsetattr(0, termios.TCSAFLUSH, a)
if not select.select([sys.stdin], [], [], 30)[0]:
    w("\\nLogin timed out\\n"); sys.exit(1)
pw = sys.stdin.readline()
a[3] |= termios.ECHO; termios.tcsetattr(0, termios.TCSANOW, a)
if "wrong" in pw:
    w("\\nLogin incorrect\\n"); sys.exit(1)
w("\\n$ ")
for line in sys.stdin:
    if "SUDOID" in line: w("SUDOID=0 DONE5\\n")
    elif "WHO=" in line: w("WHO=admin MARK2\\n$ ")
    elif line.startswith("exit"): break
""")
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        script = self.fb.F15_PY.replace('"/bin/login"', repr(fake))
        r = subprocess.run([sys.executable, "-I", "-c", script], capture_output=True, text=True, timeout=120,
                           env={"F15_PW": "pw-for-the-test", "PATH": os.environ["PATH"]})
        self.assertIn("F15LOGIN good_who=admin good_sudo=0 bad_denied=True bad_shell=False", r.stdout, r.stdout + r.stderr)
        self.assertIn("'echo_off': True", r.stdout)
        self.assertNotIn("'retyped': True", r.stdout)

    def test_f15_got_line_does_not_disturb_the_verdict(self):
        c = self.verdict(GOOD_F15.replace("F15LOGIN", "F15GOT good={'prompt': True} bad={}\nF15LOGIN"))
        self.assertTrue(c["tty2_login"])
    def test_f15_login_waits_through_the_vhangup_eio(self):
        # login(1)'s vhangup() makes the pty master read EIO for a moment; returning there sent the password early.
        py = self.fb.F15_PY
        handler = py.split("except OSError:", 1)[1].split("if not d:", 1)[0]
        self.assertIn("continue", handler)
        self.assertNotIn("return", handler)

    def test_f15_never_prints_the_password_or_key(self):
        src = open(os.path.join(ROOT, "test", "qemu", "firstboot.py")).read()
        body = src[src.index("def f15("):src.index("def main(")]
        self.assertNotIn("echo $F15_PW", body)
        self.assertNotIn("cat /run/f15/k\n", body)
        self.assertIn("F15_PW=$(head -c 18 /dev/urandom", body)         # generated in the guest, never baked


GOOD_F23 = (
    "F23 noauth=401\nF23 get=200\nF23 available=True\nF23 password_login=False\nF23 port=22\nF23 user=admin\n"
    "F23 b_code=202\nF23 b_state=awaiting_approval\nF23 b_type=ssh.key.add\nF23 b_pre_login=Permission denied (publickey).\n"
    "F23 c_state=succeeded\nF23 c_login=admin\nF23 c_listed=True\n"
    "F23 d_add_code=202\nF23 d_add_state=succeeded\nF23 d_k2_login=admin\n"
    "F23 d_del_code=202\nF23 d_del_state0=awaiting_approval\nF23 d_k2_before_approval=admin\nF23 d_del_state=succeeded\n"
    "F23 d_k2_after_rc=255\nF23 d_k2_after_denied=True\nF23 d_k1_still=admin\nF23 d_k2_listed=False\nF23 d_k1_listed=True\n"
    "F23 e_limit_first=True\n"
    "F23 f_code=202\nF23 f_state0=awaiting_approval\nF23 f_listen_before=2\nF23 f_state=succeeded\nF23 f_active=inactive\n"
    "F23 f_listen=0\nF23 f_nft=0\nF23 f_flag=True\nF23 f_login_rc=255\nF23 f_restart_active=inactive\n"
    "F23 g_state=succeeded\nF23 g_active=active\nF23 g_listen=2\nF23 g_flag=False\nF23 g_login=admin\n"
    "F23 e_limit_after_on=True\nF23 e_limit_after_fw=True\nF23 e_fw_login=admin\n"
    "F23 i_code=422\nF23 i_filed=0\n")


class F23SshKeysAndSwitch(unittest.TestCase):
    """F23 (CRITERIA-FIRSTBOOT.md section 16): every sub-check must be able to fail on its own."""

    def setUp(self):
        self.fb = load_firstboot()
        self.fb.RESULTS.clear()

    def mutate(self, old, new):
        self.assertIn(old, GOOD_F23)
        return self.fb.f23_judge(GOOD_F23.replace(old, new))

    def test_good_output_passes_every_check(self):
        c = self.fb.f23_judge(GOOD_F23)
        self.assertTrue(all(c.values()), c)

    def test_each_failure_is_caught(self):
        for old, new, key in (
            ("noauth=401", "noauth=200", "reads"),                                  # the API answered without a token
            ("password_login=False", "password_login=True", "reads"),
            ("b_state=awaiting_approval", "b_state=succeeded", "request_waits"),    # a request ran before approval
            ("b_pre_login=Permission denied (publickey).", "b_pre_login=admin", "request_waits"),
            ("c_login=admin", "c_login=Permission denied", "approval_adds"),
            ("c_listed=True", "c_listed=False", "approval_adds"),
            ("d_k2_login=admin", "d_k2_login=", "second_key"),
            ("d_k2_before_approval=admin", "d_k2_before_approval=", "removal_waits"),  # removed before approval
            ("d_k2_after_rc=255", "d_k2_after_rc=0", "removal_refuses"),            # the removed key still logs in
            ("d_k2_after_denied=True", "d_k2_after_denied=False", "removal_refuses"),
            ("d_k1_still=admin", "d_k1_still=", "removal_refuses"),                 # removal took the other key too
            ("d_k2_listed=False", "d_k2_listed=True", "removal_refuses"),
            ("e_limit_first=True", "e_limit_first=False", "rate_limit_rule"),
            ("e_limit_after_on=True", "e_limit_after_on=False", "rate_limit_rule"),   # lost on the second start of sshd
            ("e_limit_after_fw=True", "e_limit_after_fw=False", "rate_limit_rule"),   # lost after a firewall restart
            ("e_fw_login=admin", "e_fw_login=", "rate_limit_rule"),
            ("f_listen_before=2", "f_listen_before=0", "off_waits"),
            ("f_listen=0", "f_listen=1", "off_closes_port"),                        # the port is still open
            ("f_active=inactive", "f_active=active", "off_closes_port"),
            ("f_nft=0", "f_nft=1", "off_closes_port"),
            ("f_flag=True", "f_flag=False", "off_closes_port"),
            ("f_restart_active=inactive", "f_restart_active=active", "off_holds"),  # systemctl start undid the switch
            ("g_active=active", "g_active=inactive", "on_opens_it"),
            ("g_flag=False", "g_flag=True", "on_opens_it"),
            ("g_login=admin", "g_login=", "on_opens_it"),
            ("i_code=422", "i_code=202", "bad_key_refused"),
            ("i_filed=0", "i_filed=1", "bad_key_refused"),
        ):
            with self.subTest(change=new):
                self.assertFalse(self.mutate(old, new)[key], key)

    def test_missing_output_is_a_failure_not_a_pass(self):
        self.assertFalse(any(self.fb.f23_judge("").values()))

    def test_f23_runs_after_f15_and_prints_no_secret(self):
        src = open(os.path.join(ROOT, "test", "qemu", "firstboot.py")).read()
        main = src[src.index("def main("):]
        self.assertLess(main.index("f15(vm)"), main.index("f23(vm, token)"))
        script = src[src.index("F23_PY = "):src.index("def f23_judge(")]
        self.assertNotIn("print(TOKEN", script)
        self.assertNotRegex(script, r"out\([^)]*open\(K[12]\)(?!\.pub)")      # never the private key
        self.assertIn("ssh-keygen -q -t ed25519 -N ''", script)                   # keys are made in the guest


if __name__ == "__main__":
    unittest.main()


class F34KioskByDefault(unittest.TestCase):
    """F34/F34r (CRITERIA-FIRSTBOOT.md section 27): kiosk on by default on a screen board, the text screen inside it
    with no monitor, the owner's off kept after a reboot; none of it on a no-screen board."""

    GOOD = ("PKGS=cage chromium \nBINS=yes\nFLAG=yes\nDIROWNER=onemind\nMARKER=yes\nKIOSK=active\nSCREEN=inactive\n"
            "TEXTPROC=1\nCHROMIUM=0\nKLOG kiosk: no monitor is connected; showing the text screen until one is\n")

    def setUp(self):
        self.fb = load_firstboot()

    def test_good_output_passes_every_check(self):
        c = self.fb.f34_judge(self.GOOD, "x86_64-efi")
        self.assertTrue(all(c.values()), c)

    def test_each_failure_is_caught(self):
        for old, new, check in [("PKGS=cage chromium", "PKGS=cage", "image_packages"),
                                ("FLAG=yes", "FLAG=no", "default_on"),
                                ("DIROWNER=onemind", "DIROWNER=root", "default_on"),
                                ("MARKER=yes", "MARKER=no", "default_on"),
                                ("KIOSK=active", "KIOSK=failed", "kiosk_active"),
                                ("SCREEN=inactive", "SCREEN=active", "text_unit_skipped"),
                                ("TEXTPROC=1", "TEXTPROC=0", "no_monitor_fallback"),
                                ("CHROMIUM=0", "CHROMIUM=1", "no_monitor_fallback"),
                                ("KLOG kiosk: no monitor", "KLOG kiosk: cage", "no_monitor_fallback")]:
            c = self.fb.f34_judge(self.GOOD.replace(old, new), "x86_64-efi")
            self.assertFalse(c[check], (old, new))
        leak = self.GOOD + "KLOG token " + "ab" * 32 + "\n"
        self.assertFalse(self.fb.f34_judge(leak, "x86_64-efi")["nothing_secret"])

    def test_no_screen_board(self):
        good = "PKGS=\nFLAG=no\nSCREEN=active\n"
        self.assertTrue(all(self.fb.f34_judge(good, "arm64-efi").values()))
        self.assertFalse(all(self.fb.f34_judge(good.replace("PKGS=", "PKGS=cage"), "arm64-efi").values()))
        self.assertFalse(all(self.fb.f34_judge(good.replace("FLAG=no", "FLAG=yes"), "arm64-efi").values()))

    def test_after_the_reboot_the_owners_off_is_kept(self):
        good = "FLAG=no\nSCREEN=active\nKIOSK=inactive\n"
        self.assertTrue(all(self.fb.f34_judge(good, "x86_64-efi", after_reboot=True).values()))
        self.assertFalse(all(self.fb.f34_judge(good.replace("FLAG=no", "FLAG=yes"), "x86_64-efi", True).values()))
        self.assertFalse(all(self.fb.f34_judge(good.replace("KIOSK=inactive", "KIOSK=active"), "x86_64-efi", True).values()))

    def test_f34_runs_before_f15_removes_the_flag(self):
        src = open(os.path.join(ROOT, "test", "qemu", "firstboot.py")).read()
        self.assertLess(src.index("f34(vm, a.board)"), src.index("f15(vm)\n"))
        self.assertIn('f34(vm, a.board, "F34r", after_reboot=True)', src)


class F66F67NativeApps(unittest.TestCase):
    """F66 and F67 (CRITERIA-FIRSTBOOT.md section 50): the verdicts read from canned probe facts."""

    NONE = {"listed": True, "names": [], "remotes_d": [], "none": True}
    GOOD66 = {"a": {"exec": True, "pkg": "flatpak"},
              "b": {"conf": True, "installations": True, "mount": "/data"},
              "c": NONE,
              "d": {"status": 409, "reason": "source_not_trusted", "after": NONE},
              "e": {"view": 200, "available": True, "trusted": [], "install": 409, "install_reason": "source_not_trusted"},
              "f": {"status": 201, "state": "awaiting_approval", "after": NONE, "deny": 200}}
    GOOD67 = {"A": "/data/onemind/flatpak/exports/share:/usr/local/share:/usr/share", "B": "ok", "C": "active", "CW": "ok",
              "D": "root:755", "DW": "no"}

    def setUp(self):
        self.fb = load_firstboot()

    def test_good_facts_pass_every_check(self):
        self.assertTrue(all(self.fb.f66_judge(self.GOOD66).values()))
        self.assertTrue(all(self.fb.f67_judge(self.GOOD67).values()))

    def test_each_f66_failure_is_caught(self):
        remote = {"listed": True, "names": ["flathub"], "remotes_d": [], "none": False}
        bad = {"a": {"pkg": "local-build"}, "b": {"mount": "/"}, "c": remote,
               "d": {"after": remote}, "e": {"trusted": ["flathub"]}, "f": {"state": "approved"}}
        for key, change in bad.items():
            facts = {**self.GOOD66, key: {**self.GOOD66[key], **change}}
            checks = self.fb.f66_judge(facts)
            self.assertFalse(all(checks.values()), key)
        self.assertFalse(any(self.fb.f66_judge({}).values()))   # missing output fails, never passes

    def test_each_f67_failure_is_caught(self):
        for key, value in {"A": "/usr/local/share:/usr/share:/data/onemind/flatpak/exports/share", "B": "bad", "C": "inactive",
                           "CW": "bad", "D": "onemind-kiosk:755", "DW": "writable"}.items():
            self.assertFalse(all(self.fb.f67_judge({**self.GOOD67, key: value}).values()), key)
        self.assertFalse(any(self.fb.f67_judge({}).values()))

    def test_f66_runs_after_f47_with_the_token(self):
        src = open(os.path.join(ROOT, "test", "qemu", "firstboot.py")).read()
        self.assertLess(src.index("; f47(vm, token)\n"), src.index("\n        f66(vm, token)"))


class F74ForeignInstall(unittest.TestCase):
    """F74 (CRITERIA-FIRSTBOOT.md section 54, PR #2383): the update service leaves a foreign install to the owner."""
    BEFORE = ('F74 STATE="state": "pending_reboot"\n'
              'F74 RESULT="last_result": "installed 2 outside the update service, reboot waits for the owner (run `onemind update apply` to restart into it)"\n'
              "F74 UNIT=active\n")
    GATE = ("mark-good", "B", "2")

    def setUp(self):
        self.fb = load_firstboot()

    def test_pass(self):
        self.assertTrue(all(self.fb.f74_judge(self.BEFORE, "rebooting into 2\n", self.GATE).values()))

    def test_each_failure_is_caught(self):
        unknown = self.BEFORE.replace("outside the update service, reboot waits for the owner",
                                      "reboot deferred: cannot ask RAUC whether an install is running")
        for before, console, gate in [
            (unknown, "", self.GATE),
            (self.BEFORE.replace("pending_reboot", "idle"), "", self.GATE),
            (self.BEFORE, "F74-FALLBACK\n", self.GATE),
            (self.BEFORE, "", ("mark-bad", "B", "2")),
            (self.BEFORE, "", None),
        ]:
            self.assertFalse(all(self.fb.f74_judge(before, console, gate).values()), (before, console, gate))
        self.assertFalse(any(self.fb.f74_judge("", "F74-FALLBACK", None).values()))

    def test_typed_command_never_matches_the_fallback_marker(self):
        self.assertNotIn("F74-FALLBACK", self.fb.F74_APPLY)
        self.assertIn("onemind update apply --local", self.fb.F74_APPLY)

    def test_f74_is_preregistered(self):
        import hashlib
        with open(os.path.join(ROOT, "test", "qemu", "CRITERIA-FIRSTBOOT.md"), "rb") as f:
            crit = f.read()
        self.assertIn("## 54. Amendment (2026-12-13): F74", crit.decode())
        with open(os.path.join(ROOT, "test", "qemu", "PREREGISTRATION.sha256")) as f:
            reg = f.read()
        self.assertIn(hashlib.sha256(crit).hexdigest() + "  CRITERIA-FIRSTBOOT.md", reg)


class F81F83ScreenLock(unittest.TestCase):
    """Section 55 (#2384, #2385): the verdicts of F81-F83 from canned guest facts and screenshots. No VM."""

    PRE = {"options": 200, "challenge": True, "screen": 200, "six_digits": True, "setup": 201, "token": True,
           "kit": 200, "finish": 204}
    OPENED = {"A": "1", "FOOT": "4242", "FOOTLATER": "4242", "LOCKS": "0"}
    LOCKED = {"D": "200:true", "E": "1", "FOOT": "4242"}
    GOOD82 = {"PRE": "0", "BSAVED": "no", "B": "1", "C": "200", "CCONF": "ok", "CRUN": "1", "D": "1"}
    PICTURE = {"around": 1.0, "background": 0.93, "foreign": 0.01, "red": 700, "accent": 4000, "single": 0.93}
    SHUT = {"program": ["1690"], "second": "2", "picture": PICTURE}   # section 72: all three parts of "locked"
    JOURNAL = {"JREAD": "0", "JENTRIES": "5120", "JMARKS": "2/2", "LOGGED": "0"}
    DESK = (0.10, False, False)                                        # f8x_shot of the open desktop
    GOOD83 = {"A": "0", "B": "644:signed-out", "CSAFE": "1", "CSIGNED": "1", "CFAILED": "0"}

    def setUp(self):
        import base64
        self.fb = load_firstboot()
        self.GOOD82 = dict(self.GOOD82, A=base64.b64encode(
            b"timeout 600 '/usr/lib/onemind/onemind-display lock'\nbefore-sleep '/usr/lib/onemind/onemind-display lock'\n"
        ).decode())

    def ppm(self, colours):
        import tempfile
        f = tempfile.NamedTemporaryFile("wb", suffix=".ppm", delete=False)
        self.addCleanup(os.unlink, f.name)
        f.write(b"P6\n%d 1\n255\n" % len(colours) + b"".join(bytes(c) for c in colours))
        f.close()
        return f.name

    def test_the_locked_colour_share_reads_the_screenshot(self):
        lock, desk = (0x0B, 0x0F, 0x14), (200, 200, 200)
        self.assertEqual(self.fb.locked_share(self.ppm([lock] * 99 + [desk])), 0.99)
        self.assertEqual(self.fb.locked_share(self.ppm([(0x0D, 0x0C, 0x17)] * 4)), 1.0)   # within 3 per channel
        self.assertEqual(self.fb.locked_share(self.ppm([(0x0F, 0x0F, 0x14)] * 4)), 0.0)   # 4 off: not the lock
        with self.assertRaises(ValueError):
            self.fb.locked_share(self.ppm([]))

    def test_f81_passes_only_when_the_lock_comes_over_the_open_window(self):
        pre, checks = self.fb.f81_judge(self.PRE, self.OPENED, self.LOCKED, self.DESK, self.SHUT)
        self.assertTrue(pre and all(checks.values()), checks)
        bad = {"no session loop": (self.PRE, {**self.OPENED, "A": "0"}, self.LOCKED, self.DESK, self.SHUT),
               "already locked": (self.PRE, {**self.OPENED, "LOCKS": "1"}, self.LOCKED, self.DESK, self.SHUT),
               # Section 62 (R530 run of 7a127955c): a terminal that closed by itself before the lock is no open window.
               "window closed by itself": (self.PRE, {**self.OPENED, "FOOTLATER": ""}, self.LOCKED, self.DESK,
                                           self.SHUT),
               "another window later": (self.PRE, {**self.OPENED, "FOOTLATER": "4243"}, self.LOCKED, self.DESK,
                                        self.SHUT),
               "flat before": (self.PRE, self.OPENED, self.LOCKED, (0.1, True, False), self.SHUT),
               "lock refused": (self.PRE, self.OPENED, {**self.LOCKED, "D": "200:false"}, self.DESK, self.SHUT),
               "no lock (the Latitude, #2384)": (self.PRE, self.OPENED, {**self.LOCKED, "E": "0"}, self.DESK,
                                                    None),
               "window closed": (self.PRE, self.OPENED, {**self.LOCKED, "FOOT": ""}, self.DESK, self.SHUT),
               "not covered": (self.PRE, self.OPENED, self.LOCKED, self.DESK, {**self.SHUT, "picture": {**self.PICTURE, "around": 0.9}})}
        bad["the fallback's colour before"] = (self.PRE, self.OPENED, self.LOCKED, (0.99, False, False), self.SHUT)
        bad["the sign-in picture before"] = (self.PRE, self.OPENED, self.LOCKED, (0.1, False, True), self.SHUT)
        for why, args in bad.items():
            pre, checks = self.fb.f81_judge(*args)
            self.assertFalse(pre and all(checks.values()), why)
        self.assertFalse(self.fb.f81_judge({**self.PRE, "setup": 409}, self.OPENED, self.LOCKED, self.DESK,
                                           self.SHUT)[0])
        # Section 58: without the first owner's own bearer token the precondition is not met.
        # Section 59: and setup is finished with the recovery kit (a pending owner gets 403 on the lock and the PUT).
        for pre in ({**self.PRE, "token": False}, {k: v for k, v in self.PRE.items() if k != "token"},
                    {**self.PRE, "kit": 403}, {**self.PRE, "finish": 422}, {**self.PRE, "finish": 0}):
            self.assertFalse(self.fb.f81_judge(pre, self.OPENED, self.LOCKED, self.DESK, self.SHUT)[0])

    def test_f81_and_f82_use_the_owners_own_token_not_the_retired_first_boot_one(self):
        # R530 FDESKTOP run of 5013a65ab: the first-boot token is retired once F81's owner exists (auth.py
        # retire_on_setup), so the lock went in as the screen's own idle timer (no lock-request) and the PUT got 401.
        owner = self.fb.F81_OWNER
        self.assertIn('"client": "cli"', owner)
        self.assertIn('made.get("access_token")', owner)
        self.assertIn("0o600", owner)
        self.assertIn("O_NOFOLLOW", owner)
        self.assertNotIn("print(access", owner)
        # Section 59: as the box's own screen (a password-only session is home-only), never as forwarded.
        for script in (self.fb.F81_LOCK, self.fb.F82_IDLE):
            self.assertIn('as_screen curl', script)
            self.assertIn('Authorization: Bearer $(cat /run/f81-owner-token)', script)
            self.assertNotIn("Bearer $1", script)
            self.assertNotIn("X-Forwarded-For", script)
        self.assertIn('"/v1/auth/setup/kit"', owner)
        self.assertIn('"/v1/auth/setup/finish"', owner)
        self.assertNotIn("print(kit", owner)
        self.assertNotIn("print(recovery", owner)

    def test_f84_evidence_starts_at_its_marker_not_at_the_echoed_command(self):
        # R530 run of 97734ca11: the evidence field held the serial echo of the base64 probe, not its output.
        out = "root@onemind:~# echo aGVsbG8= | base64 -d > /run/f8x-probe.sh; bash /run/f8x-probe.sh\n" \
              "== F84 evidence\n== versions\nswaylock 1.8.2-1\n== processes\n 1715 1 x\n== end\n"
        got = self.fb.f84_evidence(out)
        self.assertTrue(got.startswith("== F84 evidence"), got)
        self.assertNotIn("base64", got)
        self.assertIn("swaylock 1.8.2-1", got)
        self.assertEqual(self.fb.f84_evidence("nothing"), "no evidence marker in the probe output")
        self.assertLessEqual(len(self.fb.f84_evidence(out, limit=20)), 20)
        self.assertIn("wayland_connections=", self.fb.F84_EVIDENCE)

    def test_f81_starts_after_the_hubs_mesh_setup_restarted_the_gateway(self):
        # Section 60 (R530 run of 912152c59): `onemind-firstboot mesh` try-restarts the gateway once on a new hub, and
        # F81's lock call fell into that restart (no HTTP answer). F81 waits for it, then for the gateway, first.
        import inspect
        src = inspect.getsource(self.fb.f81_to_f83)
        self.assertLess(src.index("MESH_SETTLED"), src.index("F81_OWNER"))
        settled = self.fb.MESH_SETTLED
        self.assertIn("onemind-mesh-setup.service", settled)
        self.assertIn("= activating ] && [ $((SECONDS - s)) -lt 600 ]", settled)
        self.assertIn("-ge 60 ]", settled)
        self.assertIn("http://127.0.0.1:8080/healthz)\" = 200", settled)
        self.assertIn("timeout=720", src)
        # Evidence that tells a session or gateway restart apart, recorded at the window and after the lock.
        for script in (self.fb.F81_OPEN, self.fb.F81_LOCK):
            self.assertIn("ok LW ", script)
            self.assertIn("ok GWSINCE ", script)

    def test_the_compositor_picture_is_evidence_and_never_judged(self):
        # Section 60: grim's picture is recorded next to each QMP screenshot; every PASS still uses the QMP one.
        import inspect
        shot = self.fb.COMPOSITOR_SHOT
        self.assertIn("in_session /usr/bin/grim -t ppm", shot)
        self.assertEqual(self.fb.LOCKED_RGB, (11, 15, 20))
        self.assertIn("abs(d[i] - 11) <= 3 and abs(d[i + 1] - 15) <= 3 and abs(d[i + 2] - 20) <= 3", shot)
        self.assertIn('echo "CSHARE=none"', shot)
        for judge in (self.fb.f81_judge, self.fb.f82_judge, self.fb.f84_judge):
            self.assertNotIn("compositor", inspect.signature(judge).parameters)
            self.assertNotIn("CSHARE", inspect.getsource(judge))
        self.assertEqual(inspect.getsource(self.fb.f81_to_f83).count("compositor_share(vm, work, "), 3)
        self.assertEqual(inspect.getsource(self.fb.f84).count("compositor_share(vm, work, "), 2)

        class Broken:
            def run(self, *a, **k):
                raise RuntimeError("serial gone")
        self.assertEqual(self.fb.compositor_share(Broken()), "none")

    def test_the_desktop_run_uses_standard_vga_so_qmp_shows_what_is_scanned_out(self):
        # Section 61 (R530 run of 7853949ad): with virtio-vga the QMP picture stayed 0.7302 while the compositor's was
        # 1.0. The judged picture is still the QMP one.
        class V:
            extra_args = []
        v = V()
        self.fb.desktop_display(v, "/w/f36.qmp")
        self.fb.desktop_display(v, "/w/f36.qmp")   # once only
        self.assertEqual(v.extra_args, ["-device", "VGA,edid=on,xres=1280,yres=800", "-qmp", "unix:/w/f36.qmp,server=on,wait=off"])
        import inspect
        self.assertNotIn("virtio-vga", inspect.getsource(self.fb.desktop_display))
        self.assertIn("qmp_screenshot(", inspect.getsource(self.fb.f8x_shot))

    def test_the_compositor_picture_is_kept_and_its_data_never_logged(self):
        import base64, importlib.util, os
        png = b"\x89PNG\r\n\x1a\n" + bytes(range(200)) + b"IEND\xaeB`\x82"
        body = base64.encodebytes(png).decode()
        out = f"CSHARE=1.0\nCDRV=bochs-drm \n== QUIET BEGIN\n{body}== QUIET END\n__RC=0__\n"
        self.assertEqual(self.fb.compositor_picture(out), png)
        self.assertIsNone(self.fb.compositor_picture("CSHARE=none\n"))
        self.assertIsNone(self.fb.compositor_picture("== QUIET BEGIN\nbm90IGEgcG5n\n== QUIET END\n"))  # not a PNG
        # Section 63 (run on fb82ea676): a console message in the middle of the block is skipped, and a cut picture
        # (no IEND chunk) is not kept.
        whole = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4 + b"IEND\xaeB`\x82"
        lines = base64.encodebytes(whole).decode().splitlines()
        noisy = "\n".join(lines[:3] + ["ONEMIND-FIRSTBOOT: k3s finished its first setup and /data is synced"] + lines[3:])
        self.assertEqual(self.fb.compositor_picture(f"== QUIET BEGIN\n{noisy}\n== QUIET END\n"), whole)
        cut = "\n".join(base64.encodebytes(whole[:-12]).decode().splitlines())
        self.assertIsNone(self.fb.compositor_picture(f"== QUIET BEGIN\n{cut}\n== QUIET END\n"))
        shot = self.fb.COMPOSITOR_SHOT
        spec = importlib.util.spec_from_file_location(
            "rt_quiet", os.path.join(os.path.dirname(os.path.abspath(self.fb.__file__)), "run-tests.py"))
        rt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rt)
        self.assertIn(f'echo "{rt.QUIET_BEGIN}"', shot)
        self.assertIn(f'echo "{rt.QUIET_END}"', shot)
        logged, rest = rt.log_lines("", out, set())
        self.assertEqual(rest, "")
        self.assertNotIn(body.splitlines()[0], logged)
        self.assertIn("CSHARE=1.0", logged)
        self.assertIn("<data block not logged>", logged)
        self.assertIn("__RC=0__", logged)

    def test_f81_opens_the_desktops_own_terminal(self):
        # Section 62: bare foot ran onemind-kiosk's login shell (/usr/sbin/nologin) and closed at once.
        import os, re
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(self.fb.__file__))))
        launcher = open(os.path.join(root, "os/rootfs/layers/desktop-pc/usr/lib/onemind/onemind-desktop")).read()
        config = re.search(r'^FOOT_CONFIG = "([^"]+)"', launcher, re.M).group(1)
        self.assertIn('return ["/usr/bin/foot", f"--config={FOOT_CONFIG}"]', launcher)
        ini = open(os.path.join(root, "os/rootfs/layers/desktop-pc", config.lstrip("/"))).read()
        self.assertIn("shell=/usr/lib/onemind/onemind-shell", ini)
        self.assertIn("sleep 3", self.fb.F81_OPEN)
        self.assertIn('ok FOOTLATER', self.fb.F81_OPEN)
        # Section 63: as the desktop's own key for the terminal (the bar had a button for it until section 78): the launcher,
        # with the environment of the session.
        keys = open(os.path.join(root, "os/rootfs/layers/desktop-pc/etc/xdg/onemind-labwc/rc.xml")).read()
        self.assertIn('command="/usr/lib/onemind/onemind-desktop terminal"', keys)
        self.assertIn('env -i "${senv[@]}" /usr/lib/onemind/onemind-desktop terminal', self.fb.F81_OPEN)
        self.assertIn("pgrep -u $u -x waybar", self.fb.F81_OPEN)
        self.assertIn("mapfile -d '' senv < /proc/$src/environ", self.fb.F81_OPEN)
        # The direct foot in the evidence runs only after FOOTLATER is recorded, and only when it is empty.
        o = self.fb.F81_OPEN
        self.assertLess(o.index('ok FOOTLATER'), o.index('if [ -z "$later" ]'))
        self.assertLess(o.index('if [ -z "$later" ]'), o.index(f"/usr/bin/foot --config={config}"))

    def test_f81_terminal_evidence_is_kept_from_its_markers(self):
        out = ("FOOTLATER=\n== F81 terminal evidence\nfoot: wayland: failed to connect\n"
               "== direct foot exit 1 (124: still running after 5 s)\n== F81 terminal evidence end\n__RC=0__\n")
        got = self.fb.f81_terminal_evidence(out)
        self.assertIn("failed to connect", got)
        self.assertIn("direct foot exit 1", got)
        self.assertNotIn("__RC", got)
        self.assertEqual(self.fb.f81_terminal_evidence("FOOTLATER=5221\n"), "")

    def test_the_starting_page_probe_is_evidence_only(self):
        # Section 64: after F36, never judged, never a test result; any failure is kept as text.
        import inspect, tempfile, os
        src = inspect.getsource(self.fb.desktop_firstboot)
        self.assertLess(src.index("f36(vm, args.work)"), src.index("starting_probe(vm, args.work)"))
        self.assertLess(src.index("starting_probe(vm, args.work)"), src.index("f44(vm)"))
        self.assertNotIn("record(", inspect.getsource(self.fb.starting_probe))
        p = self.fb.STARTING_PROBE
        for part in ('nsenter --target "$lw" --mount setpriv --reuid=$u', "env -i HOME=/home/$u",
                     "file:///usr/share/onemind/screen/starting.html?next=%2Ff8xprobe-$n%3Fkiosk%3D1",
                     "timeout 20 /usr/bin/chromium", "--dump-dom", "--version", 'grep -c "GET /f8xprobe-$n "',
                     "GET /healthz"):
            self.assertIn(part, p)
        # Section 66: the gateway's log holds no query, so the marker is in the path of the page's next address.
        from urllib.parse import unquote
        after = unquote(p.split("starting.html?next=", 1)[1].split('"', 1)[0])
        self.assertEqual(after.partition("?")[0], "/f8xprobe-$n")
        self.assertNotIn("Authorization", p)       # no sign-in
        self.assertNotIn("f81-owner-token", p)

        class Broken:
            def run(self, *a, **k):
                raise RuntimeError("serial gone")
        with tempfile.TemporaryDirectory() as work:
            text = self.fb.starting_probe(Broken(), work)
            self.assertIn("probe did not run", text)
            self.assertTrue(os.path.exists(os.path.join(work, "starting-probe.txt")))
        out = "echo x\n== starting probe\nVERSION=Chromium 1\nNAVIGATED=0\n== starting probe end\n__RC=0__\n"
        self.assertEqual(self.fb.starting_probe_text(out), "VERSION=Chromium 1\nNAVIGATED=0")
        self.assertEqual(self.fb.starting_probe_text("nothing"), "")

    def test_f84_evidence_says_where_the_session_writes_its_errors(self):
        # Section 60: greetd's journal held nothing; the lock's stderr is followed to wherever it goes.
        ev = self.fb.F84_EVIDENCE
        for part in ("== power", "/usr/bin/wlopm", "readlink /proc/$p/fd/2", '/dev/vcs${e#/dev/tty}',
                     "journalctl -b _UID=$uid"):
            self.assertIn(part, ev)
        self.assertLess(ev.index("== F84 evidence"), ev.index("== power"))

    def test_f36_shoots_after_the_start_up_lock_lifts(self):
        import inspect
        src = inspect.getsource(self.fb.f36)
        self.assertLess(src.index("while pgrep -u onemind-kiosk -x '{LOCK_PROCESSES}'"), src.index("qmp_screenshot("))
        self.assertIn("-lt 240", src)

    def test_f84_keeps_its_judgement_and_only_adds_evidence(self):
        import inspect
        src = inspect.getsource(self.fb.f84)
        self.assertIn('("A", "B", "C")', src)
        self.assertIn('("D",)', src)
        self.assertIn("f84_judge(owner, got, state)", src)
        self.assertIn("sleep 90", self.fb.F84_LATER)
        self.assertNotIn("sleep", self.fb.F84_BOOT.split("ok C")[1])   # (b) and (c) are read before the early shot

    # ---- section 72 (WO-72): "locked" is three facts, and each can fail alone ----
    def screen(self, change=None, red=True, button=True):
        """A drawing of the sign-in screen, 1280 by 800, with `change` = (x, y, width, height, colour) painted over it."""
        import tempfile
        w, h = 1280, 800
        rows = [bytearray(bytes(self.fb.SIGN_IN_BACKGROUND) * w) for _ in range(h)]

        def paint(x, y, width, height, colour):
            for row in rows[y:y + height]:
                row[3 * x:3 * (x + width)] = bytes(colour) * width
        if red:
            paint(611, 150, 20, 40, self.fb.MARK_RED)
        paint(560, 220, 160, 40, (0xF3, 0xF2, 0xEF))                 # the time
        paint(540, 340, 90, 110, (0x23, 0x24, 0x28))                 # a tile
        paint(500, 480, 220, 44, (0x17, 0x18, 0x1B))                 # the password field
        if button:
            paint(732, 480, 100, 44, self.fb.SIGN_IN_ACCENT)
        if change:
            paint(*change)
        f = tempfile.NamedTemporaryFile("wb", suffix=".ppm", delete=False)
        self.addCleanup(os.unlink, f.name)
        f.write(b"P6\n%d %d\n255\n" % (w, h) + b"".join(rows))
        f.close()
        return self.fb.sign_in_shown(self.fb.sign_in_measures(f.name))

    def test_the_sign_in_picture_and_nothing_that_was_open_before(self):
        self.assertTrue(self.screen())
        page, dark = (0xFA, 0xFA, 0xFA), (0x1B, 0x1C, 0x1F)
        for why, change in {"a window beside the form": (0, 200, 200, 300, dark), "the bar along the top": (0, 0, 1280, 36, dark),
                            "a window around the form": (300, 90, 700, 55, (0x40, 0x60, 0x20)),
                            "a white page": (0, 0, 1280, 800, page), "one plain colour": (0, 0, 1280, 800, (0, 0, 0)),
                            "the fallback's colour": (0, 0, 1280, 800, self.fb.LOCKED_RGB),
                            "only its background": (0, 0, 1280, 800, self.fb.SIGN_IN_BACKGROUND),
                            "a white window in the middle": (330, 150, 620, 500, page)}.items():
            self.assertFalse(self.screen(change), why)
        self.assertFalse(self.screen(red=False))
        self.assertFalse(self.screen(button=False))

    def test_locked_needs_the_program_the_compositor_and_the_picture(self):
        self.assertTrue(self.fb.is_locked(self.SHUT))
        for part in ({"program": []}, {"second": "124"}, {"second": "0"}, {"second": "1"}, {"second": None},
                     {"picture": {**self.PICTURE, "around": 0.99}}, {"picture": {**self.PICTURE, "background": 0.79}},
                     {"picture": {**self.PICTURE, "foreign": 0.031}}, {"picture": {**self.PICTURE, "red": 99}},
                     {"picture": {**self.PICTURE, "accent": 999}}):
            self.assertFalse(self.fb.is_locked({**self.SHUT, **part}), part)
        self.assertFalse(self.fb.is_locked(None))

    def test_the_second_lock_is_lifted_again_should_it_be_granted(self):
        env = self.fb.SCREEN_ENV
        self.assertIn("in_session timeout -k 5 -s USR1 8 /usr/bin/swaylock", env)
        self.assertIn("pgrep -u $u -x 'onemind-sign-in|swaylock'", env)
        import inspect
        src = inspect.getsource(self.fb.locked_state)
        self.assertLess(src.index("f8x_image("), src.index("LOCKED_PROBE"))   # the picture before the second lock

    def test_the_checks_colours_are_the_programs(self):
        import importlib.util
        path = os.path.join(ROOT, "os/rootfs/layers/desktop-pc/usr/lib/onemind/onemind_sign_in.py")
        spec = importlib.util.spec_from_file_location("onemind_sign_in", path)
        program = importlib.util.module_from_spec(spec)
        # This source is in the image layer, which desktop tests scan for startup commands.
        with unittest.mock.patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(program)
        rgb = {tuple(bytes.fromhex(v[1:])) for v in program.COLORS.values()}
        self.assertEqual(set(self.fb.SIGN_IN_COLOURS), rgb | {self.fb.MARK_RED, (255, 255, 255)})
        self.assertEqual(self.fb.SIGN_IN_BACKGROUND, tuple(bytes.fromhex(program.COLORS["bg"][1:])))
        self.assertEqual(self.fb.SIGN_IN_ACCENT, tuple(bytes.fromhex(program.COLORS["accent"][1:])))
        with open(os.path.join(ROOT, "os/rootfs/layers/desktop-pc/usr/share/onemind/sign-in/mark.svg")) as f:
            mark = f.read()
        self.assertEqual(set(re.findall(r'fill="(#[0-9A-Fa-f]{6})"', mark)), {"#FF333A", "#FFFFFF"})

    def test_f92_a_dead_sign_in_screen_never_opens_the_box(self):
        good = dict(owner=True, start=self.SHUT, killed={"KEEPER": "1600", "OLD": "1690", "SAME": "yes", "LW": "1500", "GONE": "0"}, blank=1.0,
                    back={"NEW": "1800"}, state=self.SHUT, twice={"SECONDNEW": "1900", "SWAYLOCK": "1", "SIGNIN": "0"},
                    second="2", shot=(0.99, False, False), opened={"LEFT": "0", "LW": "1500"})

        def passes(**change):
            pre, checks = self.fb.f92_judge(**{**good, **change})
            return bool(pre and all(checks.values()))
        self.assertTrue(passes())
        for change in ({"owner": False}, {"start": None}, {"killed": {**good["killed"], "GONE": "1"}}, {"blank": 0.4}, {"blank": None},
                       {"back": {}}, {"state": {**self.SHUT, "second": "124"}}, {"twice": {**good["twice"], "SWAYLOCK": "0"}},
                       {"twice": {**good["twice"], "SIGNIN": "1"}}, {"twice": {**good["twice"], "SECONDNEW": ""}},
                       {"second": "124"}, {"shot": (0.4, False, False)}, {"shot": None}, {"opened": {"LEFT": "1", "LW": "1500"}},
                       {"opened": {}}, {"opened": {"LEFT": "0", "LW": "2500"}},                     # another compositor: the session ended
                       {"opened": {"LEFT": "0", "LW": ""}, "killed": {**good["killed"], "LW": ""}},
                       {"killed": {**good["killed"], "KEEPER": ""}}, {"killed": {**good["killed"], "SAME": ""}}, {"killed": {}}):
            self.assertFalse(passes(**change), change)

    def test_f93_only_the_owners_password_opens(self):
        good = dict(owner=True, rc="0", rest=self.SHUT, wrong=self.SHUT, left="0", shot=self.DESK, journal=self.JOURNAL)

        def passes(**change):
            pre, checks = self.fb.f93_judge(**{**good, **change})
            return bool(pre and all(checks.values()))
        self.assertTrue(passes())
        for change in ({"owner": False}, {"rc": "1"}, {"rc": None}, {"rest": None}, {"wrong": None}, {"wrong": {**self.SHUT, "program": ["1"]}},
                       {"wrong": {**self.SHUT, "second": "124"}}, {"left": "1"}, {"shot": (0.99, False, False)},
                       {"shot": (0.1, False, True)}, {"shot": None}, {"journal": {}}, {"journal": {**self.JOURNAL, "LOGGED": "1"}}):
            self.assertFalse(passes(**change), change)
        import inspect
        src = inspect.getsource(self.fb.desktop_firstboot)
        order = [src.index(x) for x in ("f86(vm, args.work, owner)", "f92(vm, args.work, owner)", "f93(vm, args.work, owner)",
                                        "sign_in_pictures(vm", "vm.poweroff()")]
        self.assertEqual(order, sorted(order))
        compile(self.fb.F8X_TYPE, "f8x-type.py", "exec")

    def test_the_pictures_reach_someone_else_with_the_keyboard(self):
        """Shift+Tab lands on the last tile, "Someone else", where Right does nothing; Enter chooses it."""
        import inspect
        self.assertIn('f8x_type(vm, "+shift+tab", "+enter", "maria")', inspect.getsource(self.fb.sign_in_pictures))

    def test_the_guest_scripts_of_section_72_parse_and_name_the_keeper_from_its_note(self):
        for name in ("F92_KILL", "F92_BACK", "F92_TWICE", "F93_LOCK", "F8X_SECOND", "F8X_OPEN", "F8X_1366", "F8X_ANSWERS", "LOCKED_PROBE",
                     "F81_LOCK", "F82_IDLE", "F84_BOOT", "F84_LATER", "F84_EVIDENCE", "F85_FRESH", "F86_PROBE", "F90_SLOW_HUB"):
            self.assertEqual(subprocess.run(["bash", "-n"], input=getattr(self.fb, name), text=True, capture_output=True).stderr, "", name)
        self.assertIn('"$rt/onemind-lock.json"', self.fb.F92_KILL)
        self.assertIn('note["keeper"][0], note["window"][0]', self.fb.F92_KILL)
        self.assertIn('kill -STOP "$g" && kill -KILL "$p"', self.fb.F92_KILL)

    def test_f82_needs_the_default_the_owner_timer_and_the_idle_lock(self):
        pre, checks = self.fb.f82_judge(self.GOOD82, self.SHUT)
        self.assertTrue(pre and all(checks.values()), checks)
        for key, value in (("A", ""), ("BSAVED", "yes"), ("B", "0"), ("C", "403"), ("CCONF", "bad"), ("CRUN", "0"),
                           ("D", "0")):
            self.assertFalse(all(self.fb.f82_judge({**self.GOOD82, key: value}, self.SHUT)[1].values()), key)
        self.assertFalse(all(self.fb.f82_judge(self.GOOD82, {**self.SHUT, "second": "124"})[1].values()))
        self.assertFalse(self.fb.f82_judge({**self.GOOD82, "PRE": "1"}, self.SHUT)[0])

    def test_f83_needs_the_mark_and_the_sign_out_wording(self):
        self.assertTrue(all(self.fb.f83_judge(self.GOOD83).values()))
        for key, value in (("A", "1"), ("B", "600:signed-out"), ("B", ":"), ("CSAFE", "0"), ("CSIGNED", "0"),
                           ("CFAILED", "1")):
            self.assertFalse(all(self.fb.f83_judge({**self.GOOD83, key: value}).values()), (key, value))

    def test_f84_needs_the_lock_at_start_and_still_after_boot_open(self):
        # Section 73: (c) and (f) are judged on lock_recorder.py's facts (test_qemu_lock_recorder.py), never on the early C.
        rec = {"session": 20.0, "late": False, "address": True, "lock": 30.0, "locked": 30.3, "written": 30.29,
               "programs": []}
        good = {"A": "812", "B": "1", "C": "", "D": "1", "RECORD": rec}
        pre, checks = self.fb.f84_judge(True, good, self.SHUT)
        self.assertTrue(pre and all(checks.values()), checks)
        for key, value in (("A", ""), ("B", "0"), ("RECORD", {**rec, "locked": None, "text": "open: the box has no role yet"}),
                           ("RECORD", None), ("D", "0")):
            self.assertFalse(all(self.fb.f84_judge(True, {**good, key: value}, self.SHUT)[1].values()), key)
        self.assertFalse(all(self.fb.f84_judge(True, good, {**self.SHUT, "picture": {**self.PICTURE, "foreign": 0.4}})[1].values()))   # the desktop shows
        self.assertFalse(self.fb.f84_judge(False, good, self.SHUT)[0])

    def test_f86_the_brightness_keys_work_at_the_lock_and_nothing_else_does(self):
        good = {"LOCKA": "1690 1702", "BEFORE": "0", "UP": "31", "DOWN": "29", "OTHER": "0", "LOCKB": "1690 1702", "LOG": "0"}
        pre, checks = self.fb.f86_judge(True, good, self.SHUT)
        self.assertTrue(pre and all(checks.values()), checks)
        for key, value in (("BEFORE", "1"), ("UP", "0"), ("DOWN", "0"), ("OTHER", "2"), ("LOCKB", "1702"), ("LOCKB", ""),
                           ("LOG", "1")):
            self.assertFalse(all(self.fb.f86_judge(True, {**good, key: value}, self.SHUT)[1].values()), (key, value))
        for key in good:                                                             # an unreadable value never passes
            pre, checks = self.fb.f86_judge(True, {k: v for k, v in good.items() if k != key}, self.SHUT)
            self.assertFalse(pre and all(checks.values()), key)
        for shot in (None, {**self.SHUT, "program": []}, {**self.SHUT, "picture": {**self.PICTURE, "background": 0.4}}):   # the desktop shows
            self.assertFalse(all(self.fb.f86_judge(True, good, shot)[1].values()))
        self.assertFalse(self.fb.f86_judge(True, {**good, "LOCKA": "", "LOCKB": ""}, self.SHUT)[0])    # not locked
        self.assertFalse(self.fb.f86_judge(False, good, self.SHUT)[0])

    def test_f86_presses_the_kernels_keys_after_f84_and_looks_for_the_shipped_command(self):
        import inspect
        src = inspect.getsource(self.fb.desktop_firstboot)
        self.assertLess(src.index("f84(vm, args.work, owner)"), src.index("f86(vm, args.work, owner)"))
        self.assertLess(src.index("f86(vm, args.work, owner)"), src.index("vm.poweroff()"))
        script = self.fb.F86_KEYS
        compile(script, "f86-keys.py", "exec")
        self.assertIn('hold(225, "brightness-up")', script)                          # linux/input-event-codes.h
        self.assertIn('hold(224, "brightness-down")', script)
        with open(os.path.join(ROOT, "os/rootfs/layers/onemind/usr/lib/onemind/onemind-display")) as f:
            wrapper = f.read()
        for part in ("/usr/lib/onemind/gateway/venv/bin/python3", "/usr/lib/onemind/onemind_display.py"):
            self.assertIn(part, script)
            self.assertIn(part, wrapper)

    def test_f85_a_fresh_box_shows_the_setup_page_and_never_locks(self):
        good = {"A": "812:ready", "B": "open: the box has no role yet", "CMODE": "711",
                "CSTAT": "No such file or directory", "D": "0", "ECODE": "yes", "E": "1"}
        pre, checks = self.fb.f85_judge(True, good, (0.02, False, False))
        self.assertTrue(pre and all(checks.values()), checks)
        self.assertTrue(all(self.fb.f85_judge(True, {**good, "CMODE": "absent"}, (0.02, False, False))[1].values()))
        # What the R530 VM 733 run of #2387 saw: the folder root 0700, the stat refused, swaylock up, the screen flat.
        for key, value in (("A", "812:"), ("A", ""), ("B", "locked"), ("B", ""), ("CMODE", "700"),
                           ("CSTAT", "Permission denied"), ("CSTAT", ""), ("D", "1"), ("D", ""), ("ECODE", "no"),
                           ("E", "0"), ("E", "")):
            self.assertFalse(all(self.fb.f85_judge(True, {**good, key: value}, (0.02, False, False))[1].values()), (key, value))
        self.assertFalse(all(self.fb.f85_judge(True, good, (1.0, True, False))[1].values()))    # the flat lock colour
        self.assertFalse(all(self.fb.f85_judge(True, good, (0.0, False, True))[1].values()))   # the sign-in screen
        self.assertFalse(all(self.fb.f85_judge(True, good, None)[1].values()))
        self.assertFalse(self.fb.f85_judge(False, good, (0.02, False, False))[0])

    def test_f85_boots_without_the_seed_first_and_puts_it_back(self):
        import inspect
        src = inspect.getsource(self.fb.desktop_firstboot)
        self.assertLess(src.index("f85(vm, args.work)"), src.index("f36(vm, args.work)"))
        f85 = inspect.getsource(self.fb.f85)
        self.assertLess(f85.index("os.replace(seed, aside)"), f85.index("vm.start()"))
        self.assertIn("finally:", f85)
        self.assertGreater(f85.index("os.replace(aside, seed)"), f85.index("finally:"))


class F90AndF91(unittest.TestCase):
    """CRITERIA-FIRSTBOOT.md section 71 (WO-101): a box with no owner yet never stays black or locked."""
    GOOD90 = {"A": "0:locked", "B": "2:503:200", "C": "200:247", "D": "0:12"}

    def setUp(self):
        self.fb = load_firstboot()
        spec = importlib.util.spec_from_file_location("lock_rounds", os.path.join(self.fb.HERE, "lock_rounds.py"))
        self.lr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.lr)

    def test_f90_needs_every_step_of_the_slow_hub(self):
        self.assertTrue(all(self.fb.f90_judge(self.GOOD90, (0.02, False)).values()))
        for key, value in (("A", "1:"), ("A", "0:open"), ("A", ""), ("B", "0:503:200"), ("B", "2:200:200"), ("B", "2:503:90"),
                           ("B", "2:503:241"), ("B", ""), ("C", "503:420"), ("C", "200:30"), ("C", "200:421"), ("C", ""),
                           ("D", "2:60"), ("D", "1:60"), ("D", "")):
            self.assertFalse(all(self.fb.f90_judge({**self.GOOD90, key: value}, (0.02, False)).values()), (key, value))
        for shot in (None, (1.0, True), (0.02, True), (0.99, False), (0.02, False, True)):   # the last: the sign-in screen (WO-72)
            self.assertFalse(all(self.fb.f90_judge(self.GOOD90, shot).values()), shot)

    def test_f90_runs_autostarts_two_commands_behind_a_hub_that_sleeps_first(self):
        probe = self.fb.F90_SLOW_HUB
        self.assertEqual((self.fb.F90_SLOW, self.fb.F90_LOOK), (240, 200))
        self.assertLess(probe.index("systemctl restart --no-block onemind-gateway.service"), probe.index("onemind-display boot-lock"))
        self.assertLess(probe.index("onemind-display boot-lock"), probe.index("onemind-display boot-open"))
        self.assertGreater(probe.rindex("rm -f $drop/90-f90.conf"), probe.index("ok D"))
        self.assertEqual(subprocess.run(["bash", "-n"], input=probe, text=True, capture_output=True).stderr, "")

    def test_f90_and_f91_run_while_nobody_has_a_password(self):
        import inspect
        src = inspect.getsource(self.fb.desktop_firstboot)
        order = [src.index(call) for call in ("f36(vm, args.work)", "f68(vm)", "f90(vm, args.work)", "f91(vm)", "f81_to_f83(")]
        self.assertEqual(order, sorted(order))

    def test_f82_signals_the_window_and_never_its_helper(self):
        head = self.fb.F82_IDLE.split("ok PRE")[0]
        self.assertNotIn("pkill", head)
        self.assertIn('/comm 2>/dev/null)" = swaylock ] || kill -USR1 $p', head)
        self.assertEqual(subprocess.run(["bash", "-n"], input=self.fb.F82_IDLE, text=True, capture_output=True).stderr, "")

    def test_f91_one_black_picture_fails_it(self):
        good = {"locked": "locked", "lifted": True, "then": "open"}
        result = {"rounds": 100, "bad": [], "problem": None, "window": good, "helper": good}
        self.assertTrue(all(self.lr.judge(result, 100).values()))
        for bad in ({"rounds": 99}, {"bad": [{"round": 3, "then": "black"}]}, {"problem": "no picture"},
                    {"window": {**good, "locked": "black"}}, {"window": {**good, "then": "locked"}}, {"helper": None},
                    {"helper": {**good, "lifted": False}}):
            self.assertFalse(all(self.lr.judge({**result, **bad}, 100).values()), bad)
        self.assertFalse(any(self.lr.judge({}, 100).values()))
        self.assertEqual(self.fb.f91_result("x\nLOCK_ROUNDS={\"rounds\": 100}\n"), {"rounds": 100})
        self.assertEqual(self.fb.f91_result("LOCK_ROUNDS={half}\n"), {})
        self.assertEqual(self.fb.f91_result("python3 lock-rounds.py; echo LOCK_ROUNDS=\n"), {})

    def test_f91_throws_one_picture_away_and_judges_the_next(self):
        class Screen:
            def __init__(self, pictures):
                self.pictures = iter(pictures)
            lock, lift = (lambda self: 0), (lambda self: True)
            look = lambda self: next(self.pictures)
            comes_to_show = lambda self, want, seconds: want
        for pictures, bad in ((["open", "locked"], 0), (["locked", "locked"], 0),   # the first is never judged
                              (["open", "open", "locked"], 1), (["locked", "black"], 1)):   # a late lock still fails
            result = {"rounds": 0, "bad": []}
            self.lr.rounds(Screen(pictures), 1, result)
            self.assertEqual((result["rounds"], len(result["bad"])), (1, bad), pictures)

    def test_f91_tells_locked_open_and_black_apart(self):
        def picture(*areas):
            return b"P6\n10 10\n255\n" + b"".join(bytes(rgb) * count for rgb, count in areas)
        locked, opened, black = (11, 15, 20), (32, 192, 160), (0, 0, 0)
        self.assertEqual(self.lr.shows(picture((locked, 98), (opened, 2))), "locked")
        self.assertEqual(self.lr.shows(picture((locked, 97), (black, 3))), "black")
        self.assertEqual(self.lr.shows(picture((opened, 60), (black, 40))), "open")
        self.assertEqual(self.lr.shows(picture((black, 100))), "black")
        for broken in (b"P6\n10 10\n255\n" + b"x" * 9, b"P5\n1 1\n255\nxxx"):
            with self.assertRaises(ValueError):
                self.lr.shows(broken)
        spec = importlib.util.spec_from_file_location("onemind_display", os.path.join(
            os.path.dirname(os.path.dirname(self.fb.HERE)), "os/rootfs/layers/onemind/usr/lib/onemind/onemind_display.py"))
        disp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(disp)
        self.assertEqual("".join(f"{c:02x}" for c in self.lr.LOCKED), disp.SWAYLOCK[disp.SWAYLOCK.index("-c") + 1])


class F94AndF95(unittest.TestCase):
    """CRITERIA-FIRSTBOOT.md section 72 (WO-72): the rounds with the sign-in screen, and its clock."""
    DEATHS = {"locked": True, "killed": 3, "pictures": 60, "window_seen": 0, "swaylock_after": 4.1, "lifted": True, "then": "open",
              "gone": True}
    SIGN_IN, WINDOW, SWAYLOCK, BLACK = (13, 14, 16), (32, 192, 160), (11, 15, 20), (0, 0, 0)

    def setUp(self):
        self.fb = load_firstboot()
        spec = importlib.util.spec_from_file_location("lock_rounds", os.path.join(self.fb.HERE, "lock_rounds.py"))
        self.lr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.lr)

    @staticmethod
    def picture(*areas):
        return b"P6\n10 100\n255\n" + b"".join(bytes(rgb) * count for rgb, count in areas)

    def test_one_pixel_of_the_window_is_not_locked(self):
        shows, white = self.lr.shows_sign_in, (243, 242, 239)
        self.assertEqual(shows(self.picture((self.SIGN_IN, 800), (white, 200))), "locked")
        self.assertEqual(shows(self.picture((self.SIGN_IN, 799), (white, 201))), "black")
        self.assertEqual(shows(self.picture((self.SIGN_IN, 999), (self.WINDOW, 1))), "black")
        self.assertEqual(shows(self.picture((self.SWAYLOCK, 1000))), "black")
        self.assertEqual(shows(self.picture((self.BLACK, 1000))), "black")
        self.assertEqual(shows(self.picture((self.WINDOW, 600), (white, 400))), "open")

    def test_f94_needs_the_sign_in_screen_in_every_round(self):
        class Screen:
            lock, lift = (lambda self: 0), (lambda self: True)
            look = lambda self: "locked"
            comes_to_show = lambda self, want, seconds: want
            noted, gone = (lambda self: [[1690, 7], [1600, 5]]), (lambda self, noted: True)
        for window, bad in ((lambda: 1690, 0), (lambda: None, 30)):
            result = {"rounds": 0, "bad": [], "problem": None}
            self.lr.rounds(Screen(), 30, result, window=window)
            self.assertEqual((result["rounds"], len(result["bad"])), (30, bad))
            self.assertEqual(self.lr.judge_sign_in(result, 30)["a_locked_by_the_sign_in_screen"], not bad)

    def test_f94_notices_a_sign_in_screen_that_opens_and_never_ends(self):
        """The gate's finding: the picture was right in every round, and the program stayed behind the open screen."""
        class Screen(self.lr.Screen):
            def __init__(self, disp):
                self.disp, self.env = disp, {}
            lock, lift = (lambda self: 0), (lambda self: True)
            look = lambda self: "locked"
            comes_to_show = lambda self, want, seconds: want
        window, keeper = [1690, 7], [1600, 5]
        note = {"window": window, "keeper": keeper}
        for running, noted, good in (([], note, True), ([window], note, False), ([keeper], note, False), ([[1690, 9]], note, True),
                                     ([], None, False)):                 # the fourth: the number was used again
            def read_note(env, noted=noted):
                if noted is None:
                    raise ValueError
                return noted
            disp = unittest.mock.Mock(NO_NOTE=(ValueError,), read_note=read_note, still_runs=lambda entry, r=running: entry in r)
            result = {"rounds": 0, "bad": [], "problem": None}
            with unittest.mock.patch.object(self.lr.time, "sleep"), unittest.mock.patch.object(self.lr.time, "monotonic", self.ticking()):
                self.lr.rounds(Screen(disp), 1, result, window=lambda: 1690)
            self.assertEqual(result["bad"], [] if good else [{"round": 1, "locked": "locked", "lifted": True, "then": "open", "gone": False}])
            checks = self.lr.judge_sign_in({**result, "deaths": self.DEATHS}, 1)
            self.assertEqual((checks["a_locked_by_the_sign_in_screen"], checks["b_every_lift_shows_the_window"]), (True, good), running)
        self.assertEqual(self.lr.GONE_WITHIN, 5.0)

    @staticmethod
    def ticking():
        import itertools
        return lambda n=itertools.count(): float(next(n))

    def test_f94_each_part_can_fail(self):
        result = {"rounds": 30, "bad": [], "problem": None, "deaths": self.DEATHS}
        self.assertEqual(set(self.lr.judge_sign_in(result, 30).values()), {True})
        for part, bad in (("a", {"bad": [{"locked": "black", "lifted": True, "then": "open", "gone": True}]}),
                          ("b", {"bad": [{"locked": "locked", "lifted": True, "then": "black", "gone": True}]}),
                          ("b", {"bad": [{"locked": "locked", "lifted": False, "then": "open", "gone": True}]}),
                          ("b", {"bad": [{"locked": "locked", "lifted": True, "then": "open", "gone": False}]}),
                          ("d", {"deaths": {**self.DEATHS, "gone": False}}),
                          ("d", {"deaths": {k: v for k, v in self.DEATHS.items() if k != "gone"}}),
                          ("ab", {"rounds": 29}), ("ab", {"problem": "no picture"}), ("cd", {"deaths": None}),
                          *(("c", {"deaths": {**self.DEATHS, k: v}}) for k, v in (("window_seen", 1), ("pictures", 9), ("killed", 2),
                                                                                  ("swaylock_after", None), ("swaylock_after", 60.1))),
                          ("d", {"deaths": {**self.DEATHS, "then": "locked"}}), ("d", {"deaths": {**self.DEATHS, "lifted": False}}),
                          ("cd", {"deaths": {"locked": False}})):
            failed = "".join(k[0] for k, v in sorted(self.lr.judge_sign_in({**result, **bad}, 30).items()) if v is not True)
            self.assertEqual(failed, part, bad)
        self.assertNotIn(True, self.lr.judge_sign_in({}, 30).values())

    def deaths(self, during):
        """three_deaths() on a screen whose keeper needs three looks to put up the next one; `during`: what shows meanwhile."""
        test, clock = self, [0.0]

        class Screen:
            up, wait, dead = 100, 0, 0
            lock, lift, look = (lambda self: 0), (lambda self: True), (lambda self: "locked")
            comes_to_show = lambda self, want, seconds: want
            noted, gone = (lambda self: [[104, 7], [90, 5]]), (lambda self, noted: noted == [[104, 7], [90, 5]])

            def sign_in(self):
                return self.up

            def picture(self):
                clock[0] += 0.5
                self.wait -= 1
                if self.up is None and self.wait <= 0:
                    if self.dead == 3:
                        return test.picture((test.SWAYLOCK, 1000))
                    self.up = 100 + self.dead
                return test.picture(*during)
        screen, killed = Screen(), []

        def kill(pid, sig):
            killed.append(pid)
            screen.up, screen.wait, screen.dead = None, 6, screen.dead + 1
        return self.lr.three_deaths(screen, kill=kill, now=lambda: clock[0]), killed

    def test_f94_kills_three_and_looks_all_the_while(self):
        got, killed = self.deaths([(self.BLACK, 1000)])
        self.assertEqual((killed, got["killed"], got["window_seen"], got["then"]), ([100, 101, 102], 3, 0, "open"))
        self.assertGreaterEqual(got["pictures"], 10)
        self.assertTrue(self.lr.judge_sign_in({"deaths": got}, 30)["c_three_deaths_show_nothing"])
        got, _ = self.deaths([(self.BLACK, 999), (self.WINDOW, 1)])                         # one pixel, for a moment
        self.assertGreater(got["window_seen"], 0)
        self.assertFalse(self.lr.judge_sign_in({"deaths": got}, 30)["c_three_deaths_show_nothing"])

    def test_f91_gets_the_images_keeper_with_swaylock_only_and_f94_the_keeper_as_it_is(self):
        import inspect
        src = inspect.getsource(self.lr.main)
        self.assertIn("return disp.lock_keeper(dict(os.environ), disp.say_locked)", src)     # no sign_in: swaylock alone
        self.assertRegex(src, r"if not a\.sign_in:\n\s+disp\.KEEPER = ")
        self.assertIn("lock_rounds(vm)\n", inspect.getsource(self.fb.f91))
        self.assertIn('lock_rounds(vm, "--sign-in --rounds 30")', inspect.getsource(self.fb.f94))
        desktop = inspect.getsource(self.fb.desktop_firstboot)
        order = [desktop.index(call) for call in ("f91(vm)", "f94(vm)", "f95(vm)", "f81_to_f83(")]
        self.assertEqual(order, sorted(order))

    GOOD95 = {"etc": "/data/state/localtime", "was": "/usr/share/zoneinfo/UTC", "exit": 0, "back": True,
              "said": [["09:00", "Friday, December 25"], ["03:00", "Saturday, December 26"]],
              "date": [["09:00", "Friday, December 25"], ["03:00", "Saturday, December 26"]]}

    def test_f95_needs_both_answers_to_be_what_date_says(self):
        self.assertEqual(set(self.fb.f95_judge(self.GOOD95).values()), {True})
        utc = ["14:00", "Friday, December 25"]
        said, date = self.GOOD95["said"], self.GOOD95["date"]
        for bad in ({"said": [utc, said[1]]}, {"said": [said[0], said[0]]}, {"said": [utc, utc]}, {"said": said[:1]}, {"said": []},
                    {"said": [said[0], said[0]], "date": [date[0], date[0]]},                # the same twice proves nothing
                    {"said": [["", ""], ["", ""]], "date": [["", ""], ["", ""]]}, {"etc": "/usr/share/zoneinfo/UTC"}, {"was": "../state/zone"},
                    {"exit": 1}, {"back": False}):
            self.assertNotEqual(set(self.fb.f95_judge({**self.GOOD95, **bad}).values()), {True}, bad)
        self.assertNotIn(True, self.fb.f95_judge({}).values())

    def test_f95s_guest_scripts_run(self):
        """The driver with a stand-in link, `setpriv` and `date`: one process answers twice, and the link is put back."""
        for name in ("F95_CLOCK", "F95_DRIVE"):
            compile(getattr(self.fb, name), name, "exec")
        layers = os.path.join(ROOT, "os", "rootfs", "layers")
        with tempfile.TemporaryDirectory() as folder:
            link, clock = os.path.join(folder, "localtime"), os.path.join(folder, "clock.py")
            os.symlink("/usr/share/zoneinfo/UTC", link)
            with open(clock, "w") as f:
                f.write(self.fb.F95_CLOCK.replace("/usr/lib/onemind/", os.path.join(layers, "desktop-pc/usr/lib/onemind/")))
            drive = self.fb.F95_DRIVE.replace("/usr/lib/onemind/", os.path.join(layers, "onemind/usr/lib/onemind/"))
            drive = drive.replace("/data/state/localtime", link).replace("/run/f95-clock.py", clock).replace("/etc/localtime", link)
            drive = drive.replace('"setpriv", "--reuid=onemind-kiosk", "--regid=onemind-kiosk", "--clear-groups", "/usr/bin/python3"',
                                  repr(sys.executable))
            if sys.platform == "darwin":
                drive = drive.replace('"-d", "@%d" % at', '"-r", "%d" % at')        # BSD date's way to name a moment
            ran = subprocess.run([sys.executable, "-I", "-B", "-c", drive, *self.fb.F95_ZONES], capture_output=True, text=True, timeout=60)
            self.assertEqual(ran.stderr, "")
            got = json.loads(ran.stdout.partition("F95=")[2])
            self.assertEqual((os.readlink(link), got["back"], got["exit"]), ("/usr/share/zoneinfo/UTC", True, 0))
        self.assertNotEqual(got["date"][0], got["date"][1])
        self.assertEqual([len(x) for x in got["said"]], [2, 2])                  # here both are this machine's own time

class F87OpensFiles(unittest.TestCase):
    """F87 (CRITERIA-FIRSTBOOT.md section 70): the verdict read from canned guest output, and the probe's text."""
    def setUp(self):
        self.fb = load_firstboot()
        self.fb.RESULTS.clear()

    def good(self):
        lines = [f"TYPE {t} {entry}" for entry, types in self.fb.F87_TYPES.items() for t in types]
        for n in self.fb.F87_SCRIPTS:
            lines += [f"CONTROL {n} ran", "LAUNCH ()", f"EDITOR {n} open", f"MARK {n} none"]
        return lines + ["OFFICE 0", "MESSAGE shown"]

    def test_all_met_passes_and_each_miss_fails_its_own_check(self):
        good = self.good()
        self.assertEqual(self.fb.f87_judge("\r\n".join(good)), ({"a": True, "b": True, "c": True, "d": True}, []))
        for bad, now, check in (("TYPE application/pdf chromium.desktop", "TYPE application/pdf ", "a"),
                                ("TYPE image/heif org.xfce.ristretto.desktop", "TYPE image/heif mpv.desktop", "a"),
                                ("CONTROL mark.sh ran", "CONTROL mark.sh nothing", "b"),
                                ("EDITOR mark open", "EDITOR mark missing", "c"),
                                ("MARK mark.py none", "MARK mark.py ran", "c"),
                                ("OFFICE 0", "OFFICE 1", "d"), ("MESSAGE shown", "MESSAGE missing", "d")):
            for out in ([now if line == bad else line for line in good], [line for line in good if line != bad]):
                with self.subTest(bad=bad, dropped=len(out) < len(good)):
                    self.assertIn(bad, good)
                    checks, _ = self.fb.f87_judge("\n".join(out))
                    self.assertEqual([k for k, ok in checks.items() if not ok], [check])
        self.assertFalse(any(self.fb.f87_judge("")[0].values()))
        self.assertEqual(self.fb.f87_judge("\n".join(good).replace("application/pdf chromium.desktop", "application/pdf "))[1],
                         ["application/pdf: nothing"])

    def test_the_verdict_is_recorded(self):
        quiet(self.fb.f87, type("VM", (FakeVM,), {"mark": lambda *a: None})("\n".join(self.good())))
        self.assertEqual((self.fb.RESULTS[-1]["test"], self.fb.RESULTS[-1]["verdict"]), ("F87", "PASS"))

    def test_the_probe_is_the_screens_account_and_runs_between_f68_and_f81(self):
        import inspect, subprocess
        script = self.fb.f87_script()
        self.assertNotRegex(script, r"@[A-Z]+@")      # every placeholder is filled in
        self.assertEqual(subprocess.run(["bash", "-n"], input=script, text=True).returncode, 0)
        for part in ("pgrep -u $u -x waybar", 'setpriv --reuid=$u --regid=$u --clear-groups env -i "${senv[@]}"',
                     "org.xfce.FileManager.LaunchFiles", 'chmod 0755 "$d/$n"', "d=/home/$u/f87"):
            self.assertIn(part, script)
        self.assertEqual(script.rstrip().splitlines()[-1], 'rm -rf "$d"')
        # The control runs each script before the double-click, so a mark that never appears means something.
        self.assertLess(script.index("CONTROL $n ran"), script.index("LaunchFiles"))
        src = inspect.getsource(self.fb.desktop_firstboot)
        self.assertLess(src.index("f68(vm)"), src.index("f87(vm)"))
        self.assertLess(src.index("f87(vm)"), src.index("f81_to_f83(vm"))


class F6SecretsEncryption(unittest.TestCase):
    """F6 (CRITERIA-FIRSTBOOT.md sections 4 and 65, #2395): the verdict read from canned guest output."""
    ENABLED = ("Encryption Status: Enabled\nCurrent Rotation Stage: start\nServer Encryption Hashes: All hashes match\n\n"
               "Active  Key Type  Name\n------  --------  ----\n *      AES-CBC   aescbckey")
    ERROR = "time=\"2026-12-13T05:22:09Z\" level=fatal msg=\"see server log for details: missing annotation on node onemind-v1g5wz\""
    DISABLED = "Encryption Status: Disabled\nCurrent Rotation Stage: start\nServer Encryption Hashes: All hashes match"

    def setUp(self):
        self.fb = load_firstboot()
        self.fb.RESULTS.clear()

    @staticmethod
    def out(status, enabled, tries="1", rc="0", **over):
        import base64
        facts = {"CREATE_RC": "0", "READBACK": "yes", "DBSIZE": "1245184", "PLAIN": "0", "ENVELOPE": "9", "DELETE_RC": "0", **over}
        # The console first echoes the command (it names every marker), then prints the real lines.
        echo = "end=$(( $(date +%s) + 120 )); ... echo SEC_TRIES=$n; echo SEC_ENABLED=$(printf ...); echo SEC_B64=$(printf ...)\n"
        return (echo + f"SEC_TRIES={tries}\nSEC_ENABLED={enabled}\nSEC_RC={rc}\nSEC_INVALID=no\n"
                + f"SEC_B64={base64.b64encode(status.encode()).decode()}\n"
                + "".join(f"{k}={v}\n" for k, v in facts.items()))

    def test_encryption_working_passes_and_reports_the_raw_status(self):
        ok, detail = self.fb.f6_judge(self.out(self.ENABLED, "yes", tries="4"))
        self.assertTrue(ok, detail)
        self.assertIn("Server Encryption Hashes: All hashes match", detail)
        self.assertIn("status_tries=4", detail)

    def test_encryption_really_off_fails(self):
        # The guest waited the whole 120 s: Disabled never becomes Enabled. Even with the datastore evidence clean.
        ok, detail = self.fb.f6_judge(self.out(self.DISABLED, "no", tries="45"))
        self.assertFalse(ok)
        self.assertIn("Encryption Status: Disabled", detail)

    def test_status_still_erroring_at_the_deadline_fails(self):
        ok, detail = self.fb.f6_judge(self.out(self.ERROR, "no", tries="45", rc="1"))
        self.assertFalse(ok)
        self.assertIn("missing annotation", detail)

    def test_guest_and_status_text_must_agree(self):
        self.assertFalse(self.fb.f6_judge(self.out(self.DISABLED, "yes"))[0])   # a guest yes without the Enabled line
        self.assertFalse(self.fb.f6_judge(self.out(self.ENABLED, "no"))[0])
        cut = self.out(self.ENABLED, "yes").replace("SEC_B64=", "SEC_B64=@@")   # a mangled status line
        self.assertFalse(self.fb.f6_judge(cut)[0])

    def test_each_datastore_failure_is_caught(self):
        for key, value in {"CREATE_RC": "1", "READBACK": "no", "DBSIZE": "0", "PLAIN": "1", "ENVELOPE": "0",
                           "DELETE_RC": "1"}.items():
            self.assertFalse(self.fb.f6_judge(self.out(self.ENABLED, "yes", **{key: value}))[0], key)

    def test_missing_output_fails(self):
        self.assertFalse(self.fb.f6_judge("")[0])
        self.assertFalse(self.fb.f6_judge(self.out(self.ENABLED, "yes").replace("SEC_ENABLED=yes\n", ""))[0])

    def test_previous_failed_shape_and_echo_cannot_supply_status(self):
        for dbsize, hits in ((1073152, 4), (1277952, 10)):
            previous = ("k3s secrets-encrypt status --data-dir /data/k3s 2>&1 | head -12; "
                        "echo SEC-STATUS-E''ND; v=$(head -c 32 /dev/urandom)\r\nSEC-STATUS-END\r\n"
                        f"CREATE_RC=0\r\nREADBACK=yes\r\nDBSIZE={dbsize}\r\nPLAIN=0\r\nENVELOPE={hits}\r\nDELETE_RC=0\r\n")
            ok, detail = self.fb.f6_judge(previous)
            self.assertFalse(ok)
            self.assertIn(f"readback=yes db_bytes={dbsize} plaintext_hits=0 envelope_hits={hits} delete_rc=0", detail)
            self.assertFalse(self.fb.f6_judge(self.fb.f6_status_command() + "\r\n" + previous)[0])

    def test_enabled_claims_must_be_complete_and_successful(self):
        for status in (self.ENABLED.replace("Enabled", "Enabled?"), "log: " + self.ENABLED,
                       self.ENABLED + "\n" + self.DISABLED, self.ENABLED + "\n" + self.ENABLED):
            self.assertFalse(self.fb.f6_judge(self.out(status, "yes"))[0], status)
        for rc in ("1", "124", "137", ""):
            self.assertFalse(self.fb.f6_judge(self.out(self.ENABLED, "yes", rc=rc))[0], rc)

    def run_guest_shell(self, status_script, *, wait=4, readback_rc=0, plaintext=False):
        import shlex
        import subprocess
        from unittest.mock import patch

        # Run the actual guest command in Bash, including the system timeout and base64.
        # Stub the k3s process and datastore operations. Advance the polling clock without sleeping.
        prelude = r'''
timeout() {
    [ "$1 $2" = "-s KILL" ] && [ "$3" -gt 0 ] && [ "$3" -le 20 ] &&
    [ "$4 $5 $6 $7 $8" = "k3s secrets-encrypt status --data-dir /data/k3s" ] || return 99
    command timeout "$1" "$2" "$3" bash -c STATUS_SCRIPT k3s "$n"
}
sleep() { SECONDS=$((SECONDS + $1)); }
k3s() {
    case "$4" in
        create) value=${8#--from-literal=v=} ;;
        get) printf '%s' "$value" | base64 -w0; return READBACK_RC ;;
        delete) return 0 ;;
        *) return 99 ;;
    esac
}
sync() { :; }
stat() { echo 1073152; }
cat() { printf '%s\n' 'k8s:enc:aescbc:v1:' PLAINTEXT; }
'''.replace("STATUS_SCRIPT", shlex.quote(status_script)).replace("READBACK_RC", str(readback_rc))
        prelude = prelude.replace("PLAINTEXT", '"$value"' if plaintext else '""')

        class ShellVM:
            def run(self, cmd, timeout):
                result = subprocess.run(["bash", "-c", prelude + cmd], text=True, capture_output=True,
                                        check=True, timeout=5)
                return result.returncode, cmd + "\r\n" + result.stdout.replace("\n", "\r\n")

        with patch.object(self.fb, "F6_WAIT_S", wait):
            quiet(self.fb.f6, ShellVM())
        return self.fb.RESULTS[-1]

    def test_guest_shell_waits_for_late_ready_and_checks_readback_exit(self):
        late = 'if [ "$1" = 1 ]; then echo "missing annotation" >&2; exit 1; fi; '
        late += "printf '%s\\n' 'Encryption Status: Enabled'"
        result = self.run_guest_shell(late)
        self.assertEqual(result["verdict"], "PASS", result)
        self.assertIn("status_tries=2 status_rc=0", result["detail"])
        result = self.run_guest_shell(late, readback_rc=1)
        self.assertEqual(result["verdict"], "FAIL", result)
        self.assertIn("readback=no", result["detail"])
        result = self.run_guest_shell(late, plaintext=True)
        self.assertEqual(result["verdict"], "FAIL", result)
        self.assertIn("plaintext_hits=1 envelope_hits=1", result["detail"])

    def test_guest_shell_rejects_bad_status_and_still_runs_other_checks(self):
        cases = [
            ("echo 'Encryption Status: Disabled'", "status_rc=0"),
            ("echo 'Encryption Status: Enabled?' ", "status_rc=0"),
            ("echo 'Encryption Status: Enabled'; seq 13; echo 'Encryption Status: Disabled'", "status_rc=0"),
            ("echo 'Encryption Status: Enabled'; exit 1", "status_rc=1"),
            ("echo 'Encryption Status: Enabled'; exec sleep 10", "status_rc=137"),
            ("""if [ "$1" = 1 ]; then echo 'Encryption Status: Disabled'; else echo 'Encryption Status: Enabled'; fi""",
             "status_invalid_reply=yes"),
        ]
        for script, evidence in cases:
            with self.subTest(script=script):
                result = self.run_guest_shell(script, wait=1 if "exec sleep" in script else 4)
                self.assertEqual(result["verdict"], "FAIL", result)
                self.assertIn(evidence, result["detail"])
                self.assertIn("readback=yes db_bytes=1073152 plaintext_hits=0 envelope_hits=1 delete_rc=0", result["detail"])

    def test_f6_records_through_the_judge_and_waits_boundedly(self):
        quiet(self.fb.f6, FakeVM(self.out(self.ENABLED, "yes")))
        self.assertEqual((self.fb.RESULTS[-1]["test"], self.fb.RESULTS[-1]["verdict"]), ("F6", "PASS"))
        self.assertEqual(self.fb.F6_WAIT_S, 120)   # CRITERIA-FIRSTBOOT.md section 65
        self.assertEqual(self.fb.F6_ATTEMPT_S, 20)
