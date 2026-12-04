# SPDX-License-Identifier: Apache-2.0
"""The mesh suite (test/net/CRITERIA-MESH.md, harness test/net/mesh_vm.py): pre-registration and the harness's
parsers, on recorded output. The VM run itself is .github/workflows/net-mesh.yml. Stdlib only."""
import hashlib, json, os, re, struct, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NET = os.path.join(ROOT, "test", "net")
sys.path.insert(0, NET)
import mesh_vm as m  # noqa: E402


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class Preregistration(unittest.TestCase):
    def test_criteria_file_matches_its_preregistered_hash(self):
        with open(os.path.join(NET, "CRITERIA-MESH.md"), "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        self.assertIn(f"{digest}  CRITERIA-MESH.md", rd("test", "net", "PREREGISTRATION.sha256"))

    def test_harness_records_every_criterion(self):
        crit = rd("test", "net", "CRITERIA-MESH.md")
        src = rd("test", "net", "mesh_vm.py")
        for cid, _ in m.CRITERIA:
            self.assertIn(f"| {cid} |", crit)
            self.assertIn(f'"{cid}"', src)
        self.assertEqual([c for c, _ in m.CRITERIA], [f"M-{i}" for i in range(1, 10)])
        self.assertEqual(m.INFORMATIONAL, {"M-8"})            # §2 verdict rule; §5: M-9 is judged
        self.assertEqual(m.M1_URLS, ["https://control.onemind.internal:8444", "https://control.onemind.internal",
                                     "https://onemind.internal:8444", "https://control.onemind-box.internal"])

    def test_workflow_runs_both_parts(self):
        wf = rd(".github", "workflows", "net-mesh.yml")
        self.assertIn("python3 -I test/net/mesh_vm.py --only M-1", wf)
        self.assertIn("python3 -I test/net/mesh_vm.py $NEWEST", wf)
        self.assertIn("--with-newest-client", wf)
        self.assertIn("cron:", wf)

    def test_pull_requests_touching_mesh_deploy_or_os_files_run_m9(self):
        """#1648 step 6: the VM job (M-5 and M-9) runs on every pull request that changes the mesh, its install path
        or its image files, with the same paths as pushes to main."""
        wf = rd(".github", "workflows", "net-mesh.yml")
        pr = wf[wf.index("  pull_request:"):wf.index("  push:")]
        push = wf[wf.index("  push:"):wf.index("  schedule:")]
        paths = lambda block: sorted(re.findall(r"^\s+- '([^']+)'$", block, re.M))
        self.assertEqual(paths(pr), paths(push))
        for want in ("deploy/install.sh", "deploy/pins.env", "deploy/bundle.sh", "internal/mesh/**",
                     "os/rootfs/layers/onemind/usr/lib/onemind/mesh-*.nft",
                     "os/rootfs/layers/onemind/usr/lib/systemd/system/tailscaled.service"):
            self.assertIn(want, paths(pr))
        self.assertIn("python3 -I test/net/mesh_vm.py $NEWEST --results", wf)   # no --only: the full suite, M-9 included
        src = rd("test", "net", "mesh_vm.py")
        self.assertIn("*((s.m8,) if a.with_newest_client else ()), s.m9)", src)


class Parsers(unittest.TestCase):
    def test_derp_map(self):
        out = json.dumps({"Regions": {"999": {"RegionID": 999, "RegionCode": "onemind-hub",
                                              "Nodes": [{"Name": "999", "HostName": "control.onemind.internal", "IPv4": "192.0.2.10"}]}}})
        self.assertEqual(m.derp_regions(out), ({999}, ["control.onemind.internal"]))
        tsinc = json.dumps({"Regions": {"1": {"RegionID": 1, "Nodes": [{"HostName": "derp1.tailscale.com"}]},
                                        "999": {"RegionID": 999, "Nodes": []}}})
        self.assertEqual(m.derp_regions("warning: x\n" + tsinc), ({1, 999}, ["derp1.tailscale.com"]))

    def test_ping_paths(self):
        derp = ("pong from hub (192.0.2.1) via DERP(onemind-hub) in 12ms\n"
                "pong from hub (192.0.2.1) via DERP(onemind-hub) in 9ms\n"
                "pong from hub (192.0.2.1) via DERP(onemind-hub) in 8ms\n"
                "direct connection not established\n")
        self.assertEqual(m.ping_paths(derp), ["DERP(onemind-hub)"] * 3)
        direct = "pong from hub (192.0.2.1) via 192.0.2.10:41641 in 1ms\n"
        self.assertEqual(m.ping_paths(direct), ["192.0.2.10:41641"])
        self.assertEqual(m.ping_paths("timeout waiting for ping reply\n"), [])

    def test_nft_counters(self):
        text = ("table inet m5 {\n\tchain output {\n\t\ttype filter hook output priority -10; policy accept;\n"
                "\t\tip daddr { 198.51.100.1, 198.51.100.2 } counter packets 0 bytes 0\n"
                "\t\tip6 daddr { 2001:db8::1 } counter packets 3 bytes 180\n\t}\n}\n")
        self.assertEqual(m.nft_counters(text), [0, 3])

    def test_tailscale_inc_queries_in_a_dns_log(self):
        log = ("12:00:01.1 lo In IP 127.0.0.1.41000 > 127.0.0.53.53: 4242+ A? controlplane.tailscale.com. (44)\n"
               "12:00:01.2 wan0 Out IP 198.51.100.15.5353 > 198.51.100.3.53: 1+ AAAA? derp12.tailscale.com. (38)\n"
               "12:00:02.0 wan0 Out IP 198.51.100.15.5353 > 198.51.100.3.53: 2+ A? pkgs.tailscale.com. (36)\n"
               "12:00:02.1 wan0 In IP 198.51.100.3.53 > 198.51.100.15.5353: 2 1/0/0 A 198.51.100.9 (52)\n"
               "12:00:03.0 wan0 Out IP 198.51.100.15.5353 > 198.51.100.3.53: 3+ A? deb.debian.org. (32)\n")
        # pkgs.tailscale.com is the pinned download, not a control, log or relay contact (criteria §1)
        self.assertEqual(m.ts_inc_queries(log), ["controlplane.tailscale.com", "derp12.tailscale.com"])
        self.assertEqual(m.ts_inc_queries("12:00 x > y.53: 5+ A? log.tailscale.io. (30)\n"), ["log.tailscale.io"])
        self.assertEqual(m.ts_inc_queries(""), [])

    def test_dns_round_trip(self):
        q = m.dns_query("hub.onemind.internal", 7)
        self.assertEqual(q[:2], b"\x00\x07")
        self.assertIn(b"\x03hub\x07onemind\x08internal\x00", q)
        # A reply with the question echoed and one compressed A answer pointing at it, as quad-100 sends it.
        answer = b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 600, 4) + bytes([192, 0, 2, 1])
        reply = struct.pack(">HHHHHH", 7, 0x8180, 1, 1, 0, 0) + q[12:] + answer
        self.assertEqual(m.dns_a_answers(reply), ["192.0.2.1"])
        nx = struct.pack(">HHHHHH", 7, 0x8183, 1, 0, 0, 0) + q[12:]
        self.assertEqual(m.dns_a_answers(nx), [])

    def test_tls_answer_through_a_pipe_command(self):
        """M-7's "connects" check, with a stand-in for `tailscale nc`: a tiny stdin/stdout to TCP bridge."""
        import socket, threading
        bridge = ("import socket, sys, threading; s = socket.create_connection(('127.0.0.1', int(sys.argv[1])))\n"
                  "threading.Thread(target=lambda: [(sys.stdout.buffer.write(b), sys.stdout.buffer.flush()) for b in iter(lambda: s.recv(4096), b'')], daemon=True).start()\n"
                  "for b in iter(lambda: sys.stdin.buffer.read1(4096), b''): s.sendall(b)\n")

        def server(reply):
            ls = socket.socket()
            ls.bind(("127.0.0.1", 0))
            ls.listen(1)

            def serve():
                c, _ = ls.accept()
                c.recv(4096)                      # the ClientHello
                if reply:
                    c.sendall(reply)              # a TLS alert record: the far end answered
                c.close()
                ls.close()
            threading.Thread(target=serve, daemon=True).start()
            return str(ls.getsockname()[1])
        alert = bytes([21, 3, 3, 0, 2, 2, 40])     # fatal handshake_failure
        self.assertTrue(m.tls_answers_via([sys.executable, "-c", bridge, server(alert)], timeout=5))
        self.assertFalse(m.tls_answers_via([sys.executable, "-c", bridge, server(b"")], timeout=5))
        self.assertFalse(m.tls_answers_via([sys.executable, "-c", "pass"], timeout=3))

    def test_pins(self):
        p = m.pins(os.path.join(ROOT, "deploy", "pins.env"))
        self.assertRegex(p["HEADSCALE_VERSION"], r"^\d+\.\d+\.\d+$")
        self.assertRegex(p["HEADSCALE_SHA256_amd64"], r"^[0-9a-f]{64}$")


class NoTailscaleInc(unittest.TestCase):
    """M-5 and M-7 on combined train #1647: the harness must not log its own Tailscale Inc lookups, must approve
    bound to the plan (G-03), and the product must name OneMind's coordinator before tailscaled's first start."""

    def _monitor_script(self):
        class VM:
            def __init__(self, name):
                self.name, self.scripts = name, []

            def run(self, script, timeout, others=()):
                self.scripts.append(script)
                return 0, "m5 started: v4=[] v6=[] left out (pkgs.tailscale.com)=[]"
        s = object.__new__(m.MeshSuite)
        s.hub, s.node = VM("hub"), VM("node")
        s.monitor_start()
        self.assertEqual(set(s.m5), {"hub", "node"})
        return s.hub.scripts[0]

    def test_dns_log_starts_after_the_harness_resolved_the_names(self):
        script = self._monitor_script()
        resolve, dnslog = script.index("socket.getaddrinfo"), script.index("tcpdump -i any")
        self.assertLess(resolve, dnslog, "the DNS log would record the harness's own Tailscale Inc lookups")
        self.assertLess(dnslog, script.index("nft add table inet m5"), "the DNS log still starts before the counters")
        self.assertEqual(script.count("tcpdump -i any"), 1)

    def test_the_m5_criterion_is_unchanged(self):
        self.assertEqual(set(m.TS_INC_NAMES) - {"controlplane.tailscale.com", "login.tailscale.com", "log.tailscale.io"},
                         {f"derp{i}.tailscale.com" for i in range(1, 31)})
        self.assertEqual(m.ts_inc_queries("12:00 IP 192.0.2.2.5 > 192.0.2.1.53: 1+ A? derp7.tailscale.com. (37)"),
                         ["derp7.tailscale.com"])

    def test_m7_approves_once_bound_to_the_plan(self):
        args = m.approve_args({"id": "act_1", "plan_sha256": "ab" * 32})
        self.assertIn("-X POST", args)
        self.assertIn(json.dumps({"plan_sha256": "ab" * 32}), args)
        self.assertIn("{}", m.approve_args({"id": "act_2", "plan_sha256": None}))
        src = rd("test", "net", "mesh_vm.py")
        self.assertIn("approve_args(filed)", src)
        self.assertEqual(src.count('/approve", "-X POST")'), 0, "a bare approve is 409 plan_unchecked (G-03)")
        self.assertIn("if acode != 200:", src)

    def test_hub_names_its_coordinator_before_tailscaled_starts(self):
        sh = rd("deploy", "install.sh")
        hub = sh[sh.index("mesh_hub() {"):]
        hub = hub[:hub.index("\n}\n")]
        pol, restart = hub.index("/etc/tailscale/syspolicy.json"), hub.index("systemctl restart tailscaled")
        self.assertLess(pol, restart, "tailscaled would start with Tailscale Inc's default control URL")
        self.assertIn('"LoginURL": "https://control.onemind.internal:%s"', hub)
        line = next(l for l in hub.splitlines() if "syspolicy.json" in l and "printf" in l)
        self.assertNotIn("tailscale.com", line)
        self.assertIn("/etc/tailscale/syspolicy.json", sh[sh.index("rm -f /usr/bin/tailscale"):][:200])
        # the captive-portal switch is in Headscale's policy before the hub's own first join
        self.assertLess(hub.index("hs policy set -f"), hub.index("tailscale up --reset"))
        self.assertIn("render_policy([])", hub)
        self.assertIn('FLAGS="--no-logs-no-support"', sh)
        self.assertIn("Environment=TS_NO_LOGS_NO_SUPPORT=true", sh)
        # a failed port-80 control dial makes tailscaled ask Tailscale Inc's DERP servers (bootstrap DNS, M-5)
        self.assertIn("Environment=TS_FORCE_NOISE_443=true", sh)

    def test_m9_set_parser_reads_the_shipped_block_list(self):
        nft = ("# set ts_inc4 { elements = { 9.9.9.9 } }\ntable inet t {\n  set ts_inc4 {\n    type ipv4_addr; flags interval;\n"
               "    elements = {\n      192.0.2.0/24,\n      198.51.100.7\n    }\n  }\n  set ts_inc6 { type ipv6_addr; elements = { 2001:db8::1 } }\n}\n")
        self.assertEqual(m.nft_set_elements(nft, "ts_inc4"), ["192.0.2.0/24", "198.51.100.7"])
        self.assertEqual(m.nft_set_elements(nft, "ts_inc6"), ["2001:db8::1"])
        self.assertEqual(m.nft_set_elements(nft, "nope"), [])
        shipped = rd(m.NO_TS_INC)
        self.assertIn("192.200.0.0/24", m.nft_set_elements(shipped, "ts_inc4"))
        self.assertIn("2606:b740::/32", m.nft_set_elements(shipped, "ts_inc6"))
        self.assertGreater(len(m.nft_set_elements(shipped, "ts_inc4")), 10)

    def test_m9_judges_only_its_windows_in_the_dns_log(self):
        log = "a A? deb.debian.org.\nb A? derp3.tailscale.com.\nc A? control.onemind.internal.\n"
        self.assertEqual(m.ts_inc_queries(m.dns_lines_after(log, 2)), [])
        self.assertEqual(m.ts_inc_queries(m.dns_lines_after(log, 1)), ["derp3.tailscale.com"])

    def test_m9_counts_attempts_before_the_products_reject(self):
        src = rd("test", "net", "mesh_vm.py")
        m9 = src[src.index("    def m9(self):"):src.index("\ndef main():")]
        self.assertIn("priority -10", m9)
        self.assertIn("systemctl stop onemind-headscale", m9)
        self.assertIn("systemctl restart tailscaled", m9)
        self.assertIn("--auth-key file:", m9)
        self.assertIn("TS_FORCE_NOISE_443=true", m9)   # the product's environment (tailscaled.service)
        self.assertIn("nft list table inet m5", m9)    # M-5's counters must still be zero
        self.assertLess(m9.index('"FAIL", evidence'), m9.index('"BLOCKED", f"a window'), "a leak must fail, never be BLOCKED")
        nft = rd(m.NO_TS_INC)
        self.assertIn("type filter hook output priority filter;", nft)   # 0, after the counters at -10

    def test_headscale_never_points_at_tailscale_inc(self):
        sh = rd("deploy", "install.sh")
        cfg = sh[sh.index("cat > \"$ETC/headscale/config.yaml\""):]
        cfg = cfg[:cfg.index("\nEOF\n")]
        self.assertIn("  urls: []", cfg)
        self.assertIn("disable_check_updates: true", cfg)
        self.assertIn("logtail:\n  enabled: false", cfg)
        self.assertNotIn("tailscale.com", cfg)


if __name__ == "__main__":
    unittest.main()
