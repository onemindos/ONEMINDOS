# SPDX-License-Identifier: Apache-2.0
"""Static checks that the image keeps a clock (Step 2 PR 1): a time provider, tzdata and LANG=C.UTF-8.

apt runs with recommends off, so a package that only another package recommends is never installed; that is how the
image shipped without an NTP client while deploy/verify/node-check.sh reads NTPSynchronized. The booted proof is F17
in test/qemu/firstboot.py; this test keeps the files it reads from drifting.
"""
import importlib.util, os, re, subprocess, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOTFS = os.path.join(ROOT, "os", "rootfs")


def rd(*p):
    with open(os.path.join(ROOT, *p)) as f:
        return f.read()


def pkgs(path):
    text = re.sub(r"#.*", "", rd(path))
    return set(text.split())


class Clock(unittest.TestCase):
    def test_packages_are_listed_by_name(self):
        debian = pkgs("os/rootfs/packages/debian-common.txt")
        self.assertTrue({"chrony", "unbound", "dns-root-data", "msmtp", "tzdata"} <= debian)
        self.assertNotIn("systemd-timesyncd", debian)
        self.assertTrue({"systemd-timesyncd", "tzdata"} <= pkgs("os/rootfs/packages/ubuntu-common.txt"))

    def test_the_leg_selects_its_clock_provider(self):
        cf = rd("os/rootfs/Containerfile")
        self.assertRegex(cf, r'systemctl enable chrony.service unbound.service[^;]+;')
        self.assertRegex(cf, r'else systemctl enable systemd-timesyncd.service[^;]+;')
        # the Debian leg appends its binds from a file (so the data check's generated order sees them, rv7 OS-01)
        self.assertRegex(cf, r"cp -a /tmp/onemind/debian-services/\. /; [^\n]*\n[^\n]*\n\s*cat /usr/lib/onemind/fstab\.debian-services >> /etc/fstab;")
        binds = rd("os/rootfs/layers/debian-services/usr/lib/onemind/fstab.debian-services")
        for name in ("chrony", "unbound"):
            self.assertIn(f"/data/state/var-lib-{name} /var/lib/{name} none bind", binds)
            unit = rd(f"os/rootfs/layers/debian-services/usr/lib/systemd/system/{name}.service")
            self.assertIn(f"RequiresMountsFor=/var/lib/{name}", unit)
            self.assertIn("ProtectSystem=strict", unit)

    def test_chronyd_can_start_under_its_sandbox(self):
        # F17 failed on first boot (CI run 46914733594): chronyd started as root ("!" prefix) under a bounding set
        # without CAP_DAC_OVERRIDE, so it could not write its pidfile into the _chrony-owned 0700 /run/chrony, and
        # -F 1's seccomp(2) call is outside @system-service. It now runs as _chrony from the start (-U) with only
        # the capabilities it keeps after dropping root, and the allow-list admits seccomp.
        unit = rd("os/rootfs/layers/debian-services/usr/lib/systemd/system/chrony.service")
        directives = dict(re.findall(r"^(\w+)=(.*)$", unit, re.M))
        execstart = directives["ExecStart"]
        self.assertFalse(execstart[:1] in "!+", "chronyd must not start as root under a reduced bounding set")
        self.assertEqual(directives["User"], "_chrony")
        self.assertIn(" -U", execstart)
        # The LAN NTP server binds UDP 123 (conf.d "allow"), and chronyd steers the clock.
        needed = {"CAP_SYS_TIME", "CAP_NET_BIND_SERVICE"}
        self.assertEqual(set(directives["AmbientCapabilities"].split()), needed)
        self.assertEqual(set(directives["CapabilityBoundingSet"].split()), needed)
        self.assertIn("RuntimeDirectory", directives)
        if re.search(r"(^|\s)-F\s*[1-9]", execstart):
            allowed = directives["SystemCallFilter"].split()
            self.assertFalse(allowed[0].startswith("~"))
            self.assertTrue({"seccomp", "@sandbox"} & set(allowed), "chronyd -F loads seccomp rules itself")
        self.assertIn("NoNewPrivileges=yes", unit)

    def test_dns_and_ntp_are_bound_to_their_intended_clients(self):
        layer = "os/rootfs/layers/debian-services/etc"
        resolver = rd(layer, "unbound/unbound.conf.d/zz-onemind.conf")
        self.assertEqual(re.findall(r"^\s+interface: (.+)$", resolver, re.M), ["127.0.0.1", "::1"])
        self.assertIn("DNS=127.0.0.1", rd(layer, "systemd/resolved.conf.d/20-onemind-unbound.conf"))
        self.assertIn("cmdport 0", rd(layer, "chrony/conf.d/20-onemind-lan.conf"))
        firewall = rd("os/rootfs/layers/onemind/usr/lib/onemind/host.nft")
        self.assertEqual(len(re.findall(r"udp dport \{[^}]*\b123\b", firewall)), 1)
        self.assertRegex(firewall, r"(?s)chain lan \{[^}]*?tcp dport \{[^}]*\}.*?udp dport \{[^}]*\b123\b")

    def test_locale_is_c_utf8(self):
        lines = [l for l in rd("os/rootfs/layers/base/etc/locale.conf").splitlines() if l and not l.startswith("#")]
        self.assertEqual(lines, ["LANG=C.UTF-8"])

    def test_the_booted_check_exists(self):
        fb = rd("test/qemu/firstboot.py")
        self.assertIn("def f17(", fb)
        self.assertIn("f17(vm)", fb)
        self.assertIn("| F17 |", rd("test/qemu/CRITERIA-FIRSTBOOT.md"))

    def test_zone_lives_on_data_because_the_root_is_read_only(self):
        # P-04: /etc/localtime is a symlink to /data/state/localtime; onemind-data-layout seeds it as UTC and the
        # host service swaps it. The host unit may write /data and nothing else on the root.
        self.assertIn("ln -sfn /data/state/localtime /etc/localtime", rd("os/rootfs/Containerfile"))
        layout = rd("os/rootfs/layers/base/usr/lib/systemd/system/onemind-data-layout.service")
        self.assertIn("[ -L /data/state/localtime ] || ln -s /usr/share/zoneinfo/UTC /data/state/localtime", layout)
        unit = rd("os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-host.service")
        self.assertIn("ReadWritePaths=/data", unit)
        go = rd("internal/host/timezone.go")
        self.assertIn('DefaultZoneLink = "/data/state/localtime"', go)

    def test_the_zone_name_is_where_programs_look_for_it(self):
        # WO-86: the C++ library, GLib and Flatpak read /etc/timezone when /etc/localtime is a link to a link.
        cf = rd("os/rootfs/Containerfile")
        self.assertIn("ln -sfn /data/state/timezone /etc/timezone", cf)
        self.assertIn('test "$(readlink /etc/timezone)" = /data/state/timezone', cf)
        self.assertIn('DefaultZoneNameFile = "/data/state/timezone"', rd("internal/host/timezone.go"))

    def test_every_start_writes_the_name_from_the_link(self):
        # The unit's own command, as systemd hands it to the shell ("$$" is "$"), on a throwaway folder.
        layout = rd("os/rootfs/layers/base/usr/lib/systemd/system/onemind-data-layout.service")
        (line,) = re.findall(r"^ExecStart=-/bin/sh -c '(.*)'$", layout, re.M)
        self.assertNotIn("%", line)      # a systemd specifier
        zi = "/usr/share/zoneinfo/"
        for target, old, want in ((zi + "America/New_York", None, "America/New_York\n"),
                                  (zi + "America/Argentina/Buenos_Aires", "UTC\n", "America/Argentina/Buenos_Aires\n"),
                                  (zi + "UTC", "UTC\n", "UTC\n"),
                                  ("/somewhere/else", "UTC\n", None), (zi, "UTC\n", None), (None, "UTC\n", None)):
            with self.subTest(target=target, old=old), tempfile.TemporaryDirectory() as tmp:
                name = os.path.join(tmp, "timezone")
                if target:
                    os.symlink(target, os.path.join(tmp, "localtime"))
                if old:
                    with open(name, "w") as f:
                        f.write(old)
                sh = line.replace("$$", "$").replace("/data/state/", tmp + "/")
                subprocess.run(["sh", "-c", "umask 077; " + sh], check=True)
                if want is None:
                    self.assertFalse(os.path.lexists(name))
                else:
                    with open(name) as f:
                        self.assertEqual(f.read(), want)
                    self.assertEqual(os.stat(name).st_mode & 0o777, 0o644)
                self.assertFalse(os.path.lexists(name + ".new"))

    def test_the_booted_zone_checks_exist(self):
        fb = rd("test/qemu/firstboot.py")
        self.assertIn("def f18(", fb)
        self.assertIn("def f19(", fb)
        crit = rd("test/qemu/CRITERIA-FIRSTBOOT.md")
        self.assertIn("| F18 |", crit)
        self.assertIn("| F19 |", crit)

    def test_node_check_still_reads_ntp(self):
        self.assertIn("NTPSynchronized", rd("deploy/verify/node-check.sh"))



class F18OnASlowGuest(unittest.TestCase):
    """F18 runs the same request and section 13's seven checks plus section 69's two, with limits a stalling guest cannot
    outrun (#2307)."""
    UTC = "LINK=/usr/share/zoneinfo/Etc/UTC\nOFFSET=+0000\nNAME=UTC|\nTIME={\"zone\":\"UTC\"}\n"
    NZ = "LINK=/usr/share/zoneinfo/Pacific/Auckland\nOFFSET=+1300\nNAME=Pacific/Auckland|\nTIME={\"zone\":\"Pacific/Auckland\"}\n"

    def setUp(self):
        spec = importlib.util.spec_from_file_location("firstboot_f18", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
        self.q = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.q)

    def run_f18(self, out, before=None, after=None):
        calls, probes = [], iter([before or self.UTC, after or self.NZ])

        self.sent = []      # every command F18 sent, in order

        def run(cmd, timeout=180):
            self.sent.append(cmd)
            if cmd.startswith("echo LINK="):
                return 0, next(probes)
            if cmd.startswith("rm -f /data/state/timezone"):
                return 0, ""
            calls.append((cmd, timeout))
            return 0, out
        with mock.patch.object(self.q, "record") as rec:
            self.q.f18(mock.Mock(run=run))
        (tid, ok, detail), = [c.args for c in rec.call_args_list]
        self.assertEqual(tid, "F18")
        return calls, ok, detail

    GOOD = "POST=202\nSTATE=succeeded\n{\"reason\":\"unknown_zone\"}\nBAD=409\n"

    def test_limits_outlast_a_stalling_guest(self):
        (cmd, timeout), = self.run_f18(self.GOOD)[0]
        post = cmd[:cmd.index("http://host/v1/operations ")]
        self.assertIn("--max-time 60", post)
        self.assertIn("end=$(($(date +%s) + 120))", cmd)
        # POST 60 s + polls 120 s (+ one 10 s poll) + the refusal 10 s, with room to spare.
        self.assertGreaterEqual(timeout, 60 + 120 + 10 + 10 + 60)

    def test_passes_only_when_every_check_holds(self):
        self.assertTrue(self.run_f18(self.GOOD)[1])

    def test_a_missing_wrong_or_second_name_fails(self):
        for name in ("", "UTC|", "Pacific/Auckland|UTC|"):
            with self.subTest(name=name):
                _, ok, detail = self.run_f18(self.GOOD, after=self.NZ.replace("NAME=Pacific/Auckland|", "NAME=" + name))
                self.assertFalse(ok)
                self.assertIn("name_auckland=False", detail)
        self.assertFalse(self.run_f18(self.GOOD, before=self.UTC.replace("NAME=UTC|", "NAME="))[1])

    def test_the_last_step_deletes_the_name_so_f19_proves_the_start_wrote_it(self):
        # Section 69: without this step the name would still be there from the change, and F19 would pass on a box whose
        # start writes nothing.
        self.run_f18(self.GOOD)
        self.assertEqual(self.sent[-1], "rm -f /data/state/timezone")
        self.assertEqual(sum(c.startswith("echo LINK=") for c in self.sent[:-1]), 2)     # both readings came before it

    def test_a_post_curl_gave_up_on_still_fails_and_says_so(self):
        _, ok, detail = self.run_f18(self.GOOD.replace("POST=202", "POST=000").replace("STATE=succeeded", "STATE=running"))
        self.assertFalse(ok)
        self.assertIn("accepted=False", detail)
        self.assertIn("post='000'", detail)
        self.assertIn("state='running'", detail)


class F19AfterTheRestart(unittest.TestCase):
    """F19 judges the zone's name after the start, next to section 13's three checks (section 69)."""
    setUp = F18OnASlowGuest.setUp
    NZ = F18OnASlowGuest.NZ

    def run_f19(self, name):
        out = self.NZ.replace("NAME=Pacific/Auckland|", "NAME=" + name)
        with mock.patch.object(self.q, "record") as rec:
            self.q.f19(mock.Mock(run=lambda cmd, timeout=180: (0, out)))
        (tid, ok, detail), = [c.args for c in rec.call_args_list]
        self.assertEqual(tid, "F19")
        return ok, detail

    def test_passes_with_the_right_name(self):
        ok, detail = self.run_f19("Pacific/Auckland|")
        self.assertTrue(ok, detail)
        self.assertIn("name_auckland=True", detail)

    def test_a_missing_wrong_or_second_name_fails(self):
        for name in ("", "UTC|", "Pacific/Auckland|UTC|"):
            with self.subTest(name=name):
                ok, detail = self.run_f19(name)
                self.assertFalse(ok)
                self.assertIn("name_auckland=False", detail)
                self.assertIn("link_auckland=True offset_plus_1300=True host_reports_zone=True", detail)


class ResolvedLeavesNamesToAvahi(unittest.TestCase):
    """Debian-native audit row 6: systemd-resolved answers neither LLMNR nor mDNS, so Avahi is the only responder
    (onemind.local) on both legs. A global "no" also wins over any per-link setting from networkd or NetworkManager."""

    def test_llmnr_and_mdns_are_off_in_resolved_on_both_legs(self):
        conf = rd("os/rootfs/layers/onemind/usr/lib/systemd/resolved.conf.d/10-onemind-names.conf")
        lines = [l.strip() for l in conf.splitlines() if l.strip() and not l.startswith("#")]
        self.assertEqual(lines, ["[Resolve]", "LLMNR=no", "MulticastDNS=no"])
        # The Debian-only unbound drop-in must not turn either back on.
        unbound = rd("os/rootfs/layers/debian-services/etc/systemd/resolved.conf.d/20-onemind-unbound.conf")
        self.assertNotRegex(unbound, r"(?m)^(LLMNR|MulticastDNS)=")


if __name__ == "__main__":
    unittest.main()
