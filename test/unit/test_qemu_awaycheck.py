# SPDX-License-Identifier: Apache-2.0
"""The away-from-home checks of the firewall battery (WO-122, AW1-AW10): their verdicts, and that what they send into
the guest is sound. The run itself needs an image and two virtual machines."""
import ast, hashlib, importlib.util, json, os, re, socket, subprocess, sys, tempfile, threading, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
QEMU = os.path.join(HERE, "..", "qemu")


def load(fn):
    s = importlib.util.spec_from_file_location(fn, os.path.join(QEMU, fn))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def rd(fn):
    with open(os.path.join(QEMU, fn), encoding="utf-8") as f:
        return f.read()


aw, fw, wz = load("awaycheck.py"), load("firewall.py"), load("wizard.py")


class Verdicts(unittest.TestCase):
    READ = {"seen_tcp": 3, "seen_udp": [5353], "passed_count": 0, "passed": []}

    def test_a_check_in_which_nothing_arrived_is_no_pass(self):
        self.assertTrue(aw.nothing_past(self.READ))
        self.assertFalse(aw.nothing_past({}))
        self.assertFalse(aw.nothing_past(dict(self.READ, seen_tcp=0, seen_udp=[])))
        self.assertFalse(aw.nothing_past(dict(self.READ, passed_count=1, passed=[["tcp", 443]])))
        self.assertFalse(aw.nothing_past(dict(self.READ, passed_count=50, passed=[]), aw.MESH))   # a cut list is not trusted

    def test_aw1_needs_packets_in_all_three_spans(self):
        up = {"rc": 0, "before": 9, "between": 2, "after": 40}
        self.assertTrue(aw.aw1(up, self.READ))
        for k in ("before", "between", "after"):
            self.assertFalse(aw.aw1(dict(up, **{k: 0}), self.READ), k)
        self.assertFalse(aw.aw1(dict(up, rc=4), self.READ))
        self.assertFalse(aw.aw1(up, dict(self.READ, passed_count=1, passed=[["tcp", 443]])))

    def test_aw2_a_few_seconds_are_fine_never_is_not(self):
        self.assertTrue(aw.aw2({"rc": 0, "address_to_open_s": 0.2}, True))
        self.assertTrue(aw.aw2({"rc": 0, "address_to_open_s": 0.0}, True))
        self.assertFalse(aw.aw2({"rc": 0, "address_to_open_s": 5.1}, True))
        self.assertFalse(aw.aw2({"rc": 0, "address_to_open_s": None}, True))
        self.assertFalse(aw.aw2({"rc": 0, "address_to_open_s": 0.2}, False))
        self.assertFalse(aw.aw2({}, True))

    def test_aw3_only_the_mesh_port_and_every_port_was_tried(self):
        read = {"seen_tcp": 65535, "seen_udp": aw.UDP, "passed_count": 1, "passed": [["udp", 41641]]}
        none = {"open": [], "refused": []}
        self.assertTrue(aw.aw3(read, none))
        self.assertFalse(aw.aw3(dict(read, seen_tcp=65534), none))
        self.assertFalse(aw.aw3(dict(read, seen_udp=aw.UDP[1:]), none))
        self.assertFalse(aw.aw3(dict(read, passed=[], passed_count=0), none))                       # the mesh port must be open
        self.assertFalse(aw.aw3(dict(read, passed=[["tcp", 30053], ["udp", 41641]], passed_count=2), none))
        self.assertFalse(aw.aw3(read, {"open": [], "refused": [80]}))                              # refused: the packet got in
        self.assertFalse(aw.aw3(read, {}))

    def test_aw10_needs_the_home_side_to_hear_the_box(self):
        self.assertTrue(aw.aw10({"udp-41641": 2, "ip-58": 4}, {"udp-5353": 3}))
        self.assertFalse(aw.aw10({"udp-5353": 1}, {"udp-5353": 3}))
        self.assertFalse(aw.aw10({}, {}))

    def test_line_reads_the_last_answer_not_the_echo(self):
        self.assertEqual(aw.line('# echo "AWREAD $(x)"\nAWREAD {"a": 1}\r\n', "AWREAD"), {"a": 1})
        self.assertEqual(aw.line("nothing\n", "AWREAD"), {})
        self.assertEqual(aw.line("AWREAD {cut\n", "AWREAD"), {})


class Harness(unittest.TestCase):
    def test_what_goes_into_the_guest_is_python(self):
        for name in dir(aw):
            if name.endswith("_PY"):
                ast.parse(getattr(aw, name), name)

    def test_the_table_sees_a_packet_before_and_after_the_away_list(self):
        self.assertIn("priority -151", aw.TABLE)      # host-away.nft runs at mangle, -150
        self.assertIn("priority -149", aw.TABLE)      # and k3s forwards at dstnat, -100
        self.assertEqual((aw.TABLE % {"card": "eth9"}).count('iifname "eth9"'), 2)

    def test_the_link_goes_through_networkmanager_without_a_mark_and_by_hand_on_networkd(self):
        for cmd, nets in ((fw.addr_cmd("box"), ["192.168.77.1/24", "198.51.100.1/24"]), (wz.addr_cmd("a"), ["192.168.77.1/24"])):
            nm, networkd = re.search(r"if command -v nmcli >/dev/null; then (.*?); else (.*?); fi; echo ADDR-RC=\$\?$", cmd).groups()
            self.assertIn(f"ipv4.addresses {','.join(nets)} ", nm)
            self.assertNotIn("zone", nm)
            self.assertNotIn("managed no", cmd)
            for n in nets:
                self.assertIn(f"ip addr add {n} dev $IF", networkd)
            self.assertEqual(subprocess.run(["/bin/sh", "-n", "-c", cmd]).returncode, 0)

    def test_the_ports_and_lists_of_the_old_checks_are_unchanged(self):
        self.assertEqual(fw.TCP, [22, 80, 443, 445, 631, 4222, 6443, 7422, 7443, 8080, 8443, 8444, 10250])
        self.assertEqual(fw.UDP, [123, 3478, 5353, 8472, 9999, 41641, 51820])

    def test_criteria_name_every_check_and_are_registered(self):
        text = rd("CRITERIA-FIREWALL.md")
        for i in aw.IDS:
            self.assertIn(f"| {i} |", text)
            self.assertIn(f'record("{i}"', rd("awaycheck.py"))
        for f in ("CRITERIA-FIREWALL.md", "CRITERIA-WIZARD.md"):
            last = [l for l in rd("PREREGISTRATION.sha256").splitlines() if f"  {f}  " in l][-1]
            self.assertEqual(last.split()[0], hashlib.sha256(rd(f).encode()).hexdigest(), f)
        self.assertIn(", ".join(map(str, aw.UDP)), text)

    def test_a_networkd_image_is_reported_and_starts_nothing(self):
        class Box:
            def run(self, cmd, timeout=0):
                return 1, ""
        got = []
        self.assertFalse(aw.away(Box(), None, lambda *a: got.append(a), fw, None))
        self.assertEqual([(i, v) for i, v, _ in got], [(i, "BLOCKED") for i in aw.IDS])


@unittest.skipUnless(sys.platform.startswith("linux"), "SO_BINDTODEVICE is Linux only")
class GuestScripts(unittest.TestCase):
    """The two senders against this machine's own loopback: they must tell open, refused and silence apart."""

    def setUp(self):
        self.srv = socket.socket()
        self.addCleanup(self.srv.close)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(64)
        self.port = self.srv.getsockname()[1]
        spare = socket.socket()
        spare.bind(("127.0.0.1", 0))
        self.closed = spare.getsockname()[1]
        spare.close()

    def script(self, name, *args):
        d = tempfile.mkdtemp(prefix="awscript-")
        p = os.path.join(d, "s.py")
        with open(p, "w") as f:
            f.write(getattr(aw, name))
        return d, [sys.executable, "-I", p, *map(str, args)]

    def test_scan(self):
        _, cmd = self.script("SCAN_PY", "127.0.0.1", "127.0.0.1", "lo", f"{self.port},{self.closed}", "9999")
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        self.assertEqual(aw.line(r.stdout, "AWSCAN"), {"open": [self.port], "refused": [self.closed]}, r.stderr)

    def test_flood_ends_and_says_what_answered(self):
        d, cmd = self.script("FLOOD_PY", "127.0.0.1", "127.0.0.1", "lo")
        stop, out = os.path.join(d, "stop"), os.path.join(d, "out")
        threading.Timer(1.5, lambda: open(stop, "w").close()).start()
        subprocess.run([*cmd, stop, out], check=True, timeout=60)
        with open(out) as f:
            got = json.load(f)
        self.assertGreater(got["sent"], 0)
        self.assertGreater(got["got_count"], 0)       # nothing listens there: "refused" counts as got in


if __name__ == "__main__":
    unittest.main()
