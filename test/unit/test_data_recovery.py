# SPDX-License-Identifier: Apache-2.0
"""Recovery mode when the data partition fails (os/recovery/README.md): static checks of the fstab and
unit wiring, and the status page responder. The boot behaviour itself is TD1-TD3 in the QEMU battery
(test/qemu/CRITERIA-DATAFAIL.md)."""
import configparser, os, re, shutil, subprocess, tempfile, types, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REC = os.path.join(ROOT, "os", "recovery")
FSTABS = ["os/rootfs/layers/base/etc/fstab", "os/boards/rpi5/rootfs/etc/fstab"]


def read(p):
    return open(os.path.join(ROOT, p)).read()


def entries(text):
    return [l.split() for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]


def unit(name):
    c = configparser.ConfigParser(strict=False, interpolation=None)
    c.optionxform = str
    c.read_string(read(f"os/recovery/{name}"))
    return c


def mount_unit(path):
    # systemd path escaping: "/" becomes "-" and a literal "-" becomes \\x2d (systemd-escape --path).
    return path.strip("/").replace("-", "\\x2d").replace("/", "-") + ".mount"


class Wiring(unittest.TestCase):
    def test_data_and_its_binds_are_nofail(self):
        for f in FSTABS:
            rows = entries(read(f))
            data = [r for r in rows if r[1] == "/data"]
            self.assertEqual(len(data), 1, f)
            self.assertIn("nofail", data[0][3].split(","), f)
            self.assertIn("x-systemd.device-timeout=30s", data[0][3].split(","), f)
            binds = [r for r in rows if r[0].startswith("/data/")]
            self.assertGreater(len(binds), 0, f)
            for r in binds:
                self.assertIn("nofail", r[3].split(","), f"{f}: {r[1]}")
            esp = [r for r in rows if r[1] == "/boot/efi"]
            self.assertNotIn("nofail", esp[0][3], "the ESP stays required: it holds the bootloader and grubenv")

    def test_check_waits_for_every_data_mount(self):
        u = unit("onemind-data-check.service")["Unit"]
        after = u["After"].split()
        for f in FSTABS:
            for r in entries(read(f)):
                if r[1] == "/data" or r[0].startswith("/data/"):
                    self.assertIn(mount_unit(r[1]), after, f"{f}: {r[1]}")
        self.assertIn("onemind-data-layout.service", after)
        self.assertEqual(u["Before"], "local-fs.target")
        self.assertEqual(u["DefaultDependencies"], "no")
        self.assertEqual(u["OnFailure"], "onemind-recovery.target")
        self.assertEqual(u["OnFailureJobMode"], "isolate")
        # The isolate re-pulls local-fs.target; without this the check reruns, fails and isolates forever
        # (found in CI: TD1 never saw the recovery line). The check writes the status file before it exits 1.
        self.assertEqual(u["ConditionPathExists"], "!/run/onemind-recovery/status")
        script = read("os/recovery/onemind-data-check")
        self.assertLess(script.index("$RUN/status.new"), script.index("exit 1"))

    def test_recovery_target_is_minimal(self):
        u = unit("onemind-recovery.target")["Unit"]
        self.assertEqual(u["AllowIsolate"], "yes")
        # A running plymouth splash swallows /dev/console writes; the ONEMIND-RECOVERY lines must be seen.
        self.assertIn("plymouth-quit.service", u["Wants"].split())
        self.assertIn("plymouth-quit.service", unit("onemind-recovery.service")["Unit"]["After"].split())
        wants = u["Wants"].split()
        for w in ("systemd-networkd.service", "avahi-daemon.service", "getty.target",
                  "onemind-recovery.service", "onemind-recovery-web.service"):
            self.assertIn(w, wants)
        for never in ("k3s", "onemind-gateway", "onemind-health-gate", "onemindd", "onemind-nats"):
            self.assertNotIn(never, u["Wants"])

    def test_image_installs_and_enables_the_check(self):
        c = read("os/rootfs/Containerfile")
        for f in ("onemind-data-check", "onemind-recovery", "onemind-recovery-respond", "onemind-data-check.service",
                  "onemind-recovery.target", "onemind-recovery.service", "onemind-recovery-web.service"):
            self.assertIn(f"os/recovery/{f}", c)
        self.assertTrue(re.search(r"systemctl enable [^;]*onemind-data-check\.service", c), "onemind-data-check not enabled")

    def test_nothing_formats_or_repairs(self):
        for f in ("onemind-data-check", "onemind-recovery", "onemind-recovery-respond"):
            code = "\n".join(l for l in read(f"os/recovery/{f}").splitlines() if not l.lstrip().startswith("#"))
            hit = re.search(r"\b(mkfs|mke2fs|e2fsck|fsck|wipefs|sgdisk|parted|resize2fs)\b|\bdd\s+if=|rauc status mark-bad", code)
            self.assertIsNone(hit, f"{f}: {hit and hit.group(0)}")

    def test_marker_copy_and_gate_verdict(self):
        pre = read("os/rauc/handlers/rauc-pre-install")
        self.assertIn("/boot/efi/onemind/pending", pre)
        self.assertLess(pre.index("/data/onemind/pending"), pre.index("/boot/efi/onemind/pending"))
        gate = read("os/gate/onemind-health-gate")
        self.assertIn('verdict=environment-bad; again=', gate)
        self.assertIn('decision=trial', gate)
        self.assertNotIn('rm -f "$PENDING"; sync', gate, "every clear goes through clear_pending (ESP copy too)")
        rec = read("os/recovery/onemind-recovery")
        self.assertIn("decision=$DECISION", rec)   # the note the gate greps for


class Harness(unittest.TestCase):
    def test_gate_regex_reads_the_fell_back_line(self):
        # TD3 (and T6/T7) compare the version the gate logs; "version=2;" must parse as "2".
        import importlib.util
        spec = importlib.util.spec_from_file_location("rt", os.path.join(ROOT, "test", "qemu", "run-tests.py"))
        rt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rt)
        line = ("HEALTH-GATE: 21:37:34 RESULT fell-back slot=A version=2; slot B (v2) marked bad "
                "verdict=environment-bad, re-offered (REC-DEC-45) (why)")
        m = re.search(rt.GATE, line)
        self.assertEqual(m.groups()[:3], ("fell-back", "A", "2"))
        m = re.search(rt.GATE, "HEALTH-GATE: 19:58:46 RESULT committed-boot slot=A version=1")
        self.assertEqual(m.groups()[:3], ("committed-boot", "A", "1"))
    def _rt(self, name):
        import importlib.util
        spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "test", "qemu", "run-tests.py"))
        rt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rt)
        return rt

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_recovery_ip_read_waits_for_the_dhcp_lease(self):
        # #955: the guest had no address yet when recovery_check read it, so curl went to http://:8080/ and TD1/TD2
        # failed although recovery was fine. The read must retry until an address shows up. A fake `ip` returns nothing
        # for the first three calls, then an address; a fake `sleep` keeps the test instant.
        rt = self._rt("rt955")
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        fake = lambda n, body: (open(os.path.join(d, n), "w").write("#!/bin/bash\n" + body), os.chmod(os.path.join(d, n), 0o755))
        fake("ip", f'n=$(cat {d}/n 2>/dev/null || echo 0); echo $((n+1)) > {d}/n; '
                   f'[ "$n" -ge 3 ] && echo "2: eth0    inet 10.0.2.15/24 brd 10.0.2.255 scope global eth0"')
        fake("sleep", "exit 0")
        r = subprocess.run(["bash", "-c", rt.IP_WAIT_CMD], capture_output=True, text=True, timeout=20,
                           env={"PATH": d + ":" + os.environ["PATH"]})
        self.assertEqual(rt.tag(r.stdout, "IP"), "10.0.2.15", r.stdout + r.stderr)
        self.assertEqual(open(os.path.join(d, "n")).read().strip(), "4", "three empty reads, then the lease")

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_recovery_ip_read_still_reports_no_address(self):
        # The check stays as strict: with no lease at all the IP is empty and recovery_check's "ip" check fails.
        rt = self._rt("rt955b")
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        for n, body in (("ip", "exit 0"), ("sleep", "exit 0")):
            open(os.path.join(d, n), "w").write("#!/bin/bash\n" + body)
            os.chmod(os.path.join(d, n), 0o755)
        r = subprocess.run(["bash", "-c", rt.IP_WAIT_CMD], capture_output=True, text=True, timeout=20,
                           env={"PATH": d + ":" + os.environ["PATH"]})
        self.assertEqual(rt.tag(r.stdout, "IP"), "")

    def test_recovery_check_uses_the_waiting_ip_read(self):
        rt = self._rt("rt955c")
        cmds = []

        class VM:
            def expect_line(self, pat, t):
                return re.search(rt.RECOV, "ONEMIND-RECOVERY: entered slot=A version=1 reason=data-disk decision=fell-back")
            def shell_ready(self): pass
            def run(self, cmd, timeout=None):
                cmds.append(cmd)
                return 0, ""
        rt.host_get = lambda path: (0, "")
        rt.time.sleep = lambda s: None
        rt.recovery_check(VM())
        self.assertIn(rt.IP_WAIT_CMD, cmds[0])

    def test_wait_gate_waits_for_the_whole_serial_line(self):
        # #324: the gate line can arrive in two serial reads. wait_gate must not return the half line,
        # or TD3 reads verdict=None although the rollback and the last-bad marker are correct.
        import importlib.util, threading, time
        spec = importlib.util.spec_from_file_location("rt324", os.path.join(ROOT, "test", "qemu", "run-tests.py"))
        rt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(rt)
        vm = object.__new__(rt.VM)
        vm.buf, vm.pos, vm.lock, vm.failfast = "", 0, threading.Lock(), False
        vm.proc = types.SimpleNamespace(poll=lambda: None)
        head = "HEALTH-GATE: 06:42:34 RESULT fell-back slot=A version=2; slot B (v2) marked bad verdict=env"
        vm.buf = "boot noise\r\n" + head

        def rest():
            time.sleep(0.5)
            with vm.lock:
                vm.buf += "ironment-bad, re-offered (why)\r\n"
        threading.Thread(target=rest).start()
        self.assertEqual(vm.wait_gate(timeout=5), ("fell-back", "A", "2"))
        self.assertIn("verdict=environment-bad", vm.last_gate)


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class Page(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        open(os.path.join(self.d, "index.html"), "w").write("<p>data disk</p>\n")
        open(os.path.join(self.d, "status.json"), "w").write('{"state": "recovery"}\n')

    def tearDown(self):
        shutil.rmtree(self.d)

    def ask(self, req):
        r = subprocess.run(["bash", os.path.join(REC, "onemind-recovery-respond")], input=req.encode(),
                           capture_output=True, timeout=20, env={"ONEMIND_RECOVERY_RUN": self.d, "PATH": os.environ["PATH"]})
        self.assertEqual(r.returncode, 0, r.stderr)
        head, _, body = r.stdout.decode().partition("\r\n\r\n")
        return head, body

    def test_html_and_json_are_503(self):
        head, body = self.ask("GET / HTTP/1.1\r\nHost: onemind.local\r\n\r\n")
        self.assertTrue(head.startswith("HTTP/1.0 503 "))
        self.assertIn("text/html", head)
        self.assertIn("data disk", body)
        self.assertIn(f"Content-Length: {len(body)}", head)
        head, body = self.ask("GET /status.json HTTP/1.1\r\n\r\n")
        self.assertIn("application/json", head)
        self.assertEqual(body, '{"state": "recovery"}\n')

    def test_head_and_hostile_requests(self):
        head, body = self.ask("HEAD / HTTP/1.0\r\n\r\n")
        self.assertTrue(head.startswith("HTTP/1.0 503 ") and body == "")
        head, body = self.ask("GET /../../etc/passwd?<script>* HTTP/1.0\r\nX: $(id)\r\n\r\n")
        self.assertIn("data disk", body)
        self.assertNotIn("<script>", head + body)
        self.assertNotIn("root:", body)
        head, body = self.ask("")
        self.assertEqual(head + body, "")


if __name__ == "__main__":
    unittest.main()
