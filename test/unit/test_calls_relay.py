# SPDX-License-Identifier: Apache-2.0
"""The Calls relay (F4 Calls; docs/learning/lane-f-calls-relay.md): Debian's coturn on the hub, a per-box secret made by
first boot, a config rendered at each start with box-only peers (no open relay), port 3479 opened by the unit in the
host firewall's "turn" chain, and the QEMU checks F72-F73 (test/qemu/CRITERIA-FIRSTBOOT.md section 51). Stdlib only."""
import hashlib, importlib.util, os, re, stat, sys, tempfile, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind")
UNIT = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system", "onemind-turn.service")
sys.path.insert(0, LIB)

import onemind_firstboot as fb  # noqa: E402
import onemind_turn as turn  # noqa: E402

SECRET = "c0" * 32


def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def put(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def words(path):
    return set(re.sub(r"#.*", "", rd(path)).split())


def conf_lines(text):
    return [line for line in text.splitlines() if line and not line.startswith("#")]


class Render(unittest.TestCase):
    def setUp(self):
        self.conf = conf_lines(turn.render(SECRET, "onemind-ab12", "192.0.2.20"))

    def values(self, key):
        return [line.partition("=")[2] for line in self.conf if line.startswith(key + "=")]

    def test_rest_api_credentials_with_the_box_secret_and_name(self):
        self.assertIn("use-auth-secret", self.conf)
        self.assertEqual(self.values("static-auth-secret"), [SECRET])
        self.assertEqual(self.values("realm"), ["onemind-ab12"])
        self.assertNotIn("lt-cred-mech", self.conf)   # no static user list: only time-limited credentials work
        self.assertFalse([line for line in self.conf if line.startswith("user=")])

    def test_port_3479_and_a_bounded_relay_range(self):
        # 3478/udp is Headscale's embedded STUN on the hub (onemind_firstboot.headscale_config); coturn cannot share it.
        self.assertIn("stun_listen_addr: 0.0.0.0:3478", fb.headscale_config("192.0.2.20"))
        self.assertEqual(self.values("listening-port"), ["3479"])
        self.assertEqual((self.values("min-port"), self.values("max-port")), (["49160"], ["49259"]))
        self.assertEqual(self.values("relay-ip"), ["192.0.2.20"])
        self.assertEqual(self.values("total-quota"), ["64"])

    def test_no_open_relay_only_the_box_own_relay_address_is_a_peer(self):
        self.assertIn("denied-peer-ip=0.0.0.0-255.255.255.255", self.conf)
        self.assertIn("denied-peer-ip=::-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff", self.conf)
        self.assertEqual(self.values("allowed-peer-ip"), ["192.0.2.20"])
        self.assertIn("no-multicast-peers", self.conf)
        self.assertFalse({"allow-loopback-peers", "no-loopback-peers"} & set(self.conf))   # coturn denies loopback by default
        for off in ("no-tcp-relay", "no-cli", "no-tls", "no-dtls", "no-stun", "no-rfc5780", "no-software-attribute"):
            self.assertIn(off, self.conf)

    def test_writes_only_into_its_runtime_directory_and_logs_to_the_journal(self):
        for key in ("pidfile", "userdb"):
            self.assertTrue(self.values(key)[0].startswith("/run/onemind-turn/"), key)
        self.assertEqual(self.values("log-file"), ["stdout"])

    def test_refuses_bad_inputs(self):
        for secret, realm, relay in (("short", "box", "192.0.2.20"), (SECRET.upper(), "box", "192.0.2.20"),
                                     (SECRET, "bad realm", "192.0.2.20"), (SECRET, "box", "127.0.0.1"),
                                     (SECRET, "box", str(next(fb.MESH_V4.hosts()))), (SECRET, "box", "169.254.1.1"),
                                     (SECRET, "box", "0.0.0.0"), (SECRET, "box", "fe80::1"), (SECRET, "box", "")):
            with self.assertRaises(turn.RelayError, msg=(secret[:8], realm, relay)):
                turn.render(secret, realm, relay)

    def test_realm_is_the_box_name(self):
        self.assertEqual(turn.realm_for("onemind-ab12.local"), "onemind-ab12")
        self.assertEqual(turn.realm_for(""), "onemind")
        self.assertEqual(turn.realm_for("bad_name"), "onemind")


class Files(unittest.TestCase):
    def test_secret_is_read_only_when_well_formed(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "turn.secret")
            for text in ("", "xyz\n", SECRET.upper() + "\n", SECRET[:-1] + "\n"):
                put(p, text)
                with self.assertRaises(turn.RelayError):
                    turn.read_secret(p)
            put(p, SECRET + "\n")
            self.assertEqual(turn.read_secret(p), SECRET)
            with self.assertRaises(turn.RelayError):
                turn.read_secret(os.path.join(d, "missing"))

    def test_config_is_written_0600_owned_like_the_runtime_directory(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "turnserver.conf")
            turn.write_conf("relay-ip=192.0.2.20\n", p)
            st = os.stat(p)
            self.assertEqual(stat.S_IMODE(st.st_mode), 0o600)
            self.assertEqual((st.st_uid, st.st_gid), (os.stat(d).st_uid, os.stat(d).st_gid))
            self.assertEqual(turn.rendered_relay(p), "192.0.2.20")
            self.assertFalse(os.path.exists(p + ".tmp"))

    def test_changed_only_when_the_lan_address_moved(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "turnserver.conf")
            put(p, "relay-ip=192.0.2.20\n")
            with mock.patch.object(turn, "CONF_FILE", p):
                for now, want in (("192.0.2.20", 1), ("192.0.2.30", 0), (None, 1)):
                    with mock.patch.object(fb, "lan_addr", return_value=now):
                        self.assertEqual(turn.main(["changed"]), want, now)

    def test_render_fails_cleanly_without_a_secret(self):
        with mock.patch.object(turn, "read_secret", side_effect=turn.RelayError("no secret")):
            self.assertEqual(turn.main(["render"]), 1)


class FirstBoot(unittest.TestCase):
    def test_the_secret_is_made_once_per_box_and_the_gateway_points_at_it(self):
        with tempfile.TemporaryDirectory() as d:
            p = fb.Paths(d)
            os.makedirs(p.etc)
            env = os.path.join(p.etc, "gateway.env")
            put(env, "ONEMIND_DATA_DIR=/x\n")
            self.assertTrue(fb.ensure_calls_relay(p, None))
            secret = rd(p.turn_secret).strip()
            self.assertRegex(secret, r"^[0-9a-f]{64}$")
            self.assertEqual(stat.S_IMODE(os.stat(p.turn_secret).st_mode), 0o600)
            self.assertIn("ONEMIND_CALLS_TURN_SECRET_FILE=/data/onemind/etc/turn.secret\n", rd(env))
            self.assertFalse(fb.ensure_calls_relay(p, None))            # the next boot keeps it
            self.assertEqual(rd(p.turn_secret).strip(), secret)
            self.assertEqual(rd(env).count("ONEMIND_CALLS_TURN_SECRET_FILE"), 1)
            put(p.turn_secret, "damaged\n")
            self.assertTrue(fb.ensure_calls_relay(p, None))             # a damaged file is made new
            self.assertNotEqual(rd(p.turn_secret).strip(), secret)
            target = os.path.join(d, "elsewhere")
            put(target, SECRET + "\n")
            os.remove(p.turn_secret)
            os.symlink(target, p.turn_secret)
            self.assertTrue(fb.ensure_calls_relay(p, None))             # a symlink is replaced, never followed
            self.assertFalse(os.path.islink(p.turn_secret))
            self.assertEqual(rd(target), SECRET + "\n")

    def test_two_boxes_never_share_a_secret_and_none_ships_in_the_image(self):
        made = set()
        for _ in range(2):
            with tempfile.TemporaryDirectory() as d:
                p = fb.Paths(d)
                os.makedirs(p.etc)
                fb.ensure_calls_relay(p, None)
                made.add(rd(p.turn_secret))
        self.assertEqual(len(made), 2)
        self.assertEqual(fb.TURN_SECRET_PATH, turn.SECRET_FILE)
        self.assertTrue(turn.SECRET_FILE.startswith("/data/"))
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "os")):
            self.assertNotIn("turn.secret", files, dirpath)

    def test_gateway_env_names_the_secret_and_every_hub_boot_ensures_it_before_the_relay_starts(self):
        env = fb.gateway_env(fb.Paths("/x"), {"box": "b", "node_id": "n1", "name": "n"}, js_max_bytes=1 << 30)
        self.assertIn("ONEMIND_CALLS_TURN_SECRET_FILE=/data/onemind/etc/turn.secret\n", env)
        self.assertNotIn("ONEMIND_CALLS_TURN_HOST", env)   # the gateway uses the host each person reached it by
        src = rd("os/rootfs/layers/onemind/usr/lib/onemind/onemind_firstboot.py")
        hub = src[src.index("def start_units("):src.index("units = ROLE_UNITS")]
        self.assertIn("ensure_calls_relay(p, ids)", hub)
        self.assertIn("onemind-turn.service", fb.ROLE_UNITS["hub"])
        self.assertIn("onemind-turn.service", fb.LEGACY_ROLE_UNITS["hub"])
        for role in ("worker", "leaf"):
            self.assertNotIn("onemind-turn.service", fb.ROLE_UNITS[role])


class Image(unittest.TestCase):
    def test_debian_coturn_is_in_both_legs_and_watched_by_the_licence_gate(self):
        self.assertIn("coturn", words("os/rootfs/packages/debian-common.txt"))
        self.assertIn("coturn", words("os/rootfs/packages/ubuntu-common.txt"))
        self.assertIn("coturn", rd("os/update/licence-watch.txt").split())

    def test_debian_unit_is_masked_and_ours_is_started_by_first_boot_not_enabled(self):
        cf = rd("os/rootfs/Containerfile")
        self.assertIn("systemctl mask coturn.service >/dev/null", cf)
        self.assertIn("test -x /usr/bin/turnserver", cf)
        self.assertNotRegex(cf, r"systemctl (enable|unmask)[^;]*(coturn|onemind-turn)")

    def test_unit_renders_then_runs_turnserver_sandboxed(self):
        u = rd(UNIT)
        self.assertIn("ExecStartPre=+/usr/lib/onemind/onemind-turn-config render", u)
        self.assertIn("ExecStart=/usr/bin/turnserver -c /run/onemind-turn/turnserver.conf", u)
        self.assertIn("ConditionPathExists=/data/onemind/etc/turn.secret", u)
        self.assertIn("RuntimeDirectory=onemind-turn", u)
        for line in ("DynamicUser=yes", "NoNewPrivileges=yes", "CapabilityBoundingSet=\n", "ProtectSystem=strict",
                     "PrivateDevices=yes", "IPAddressDeny=any", "SystemCallFilter=@system-service"):
            self.assertIn(line, u)
        self.assertNotIn("ReadWritePaths", u)
        allow = re.search(r"^IPAddressAllow=(.*)$", u, re.M).group(1).split()
        self.assertNotIn("0.0.0.0/0", allow)
        self.assertNotIn("any", allow)
        wrapper = os.path.join(LIB, "onemind-turn-config")
        self.assertTrue(os.access(wrapper, os.X_OK))
        self.assertIn("onemind_turn.py", rd(wrapper))

    def test_firewall_opens_3479_only_from_lan_and_mesh_while_the_relay_runs(self):
        r = rd("os/rootfs/layers/onemind/usr/lib/onemind/host.nft")
        self.assertRegex(r, r"chain turn \{\s*\}")   # empty in the ruleset: closed until the relay runs
        lan = re.search(r"chain lan \{(.*?)\n  \}", r, re.S).group(1)
        inp = re.search(r"chain input \{(.*?)\n  \}", r, re.S).group(1)
        self.assertIn("jump turn", lan)
        self.assertIn('iifname "tailscale0" jump turn', inp)
        self.assertEqual(inp.count("jump turn"), 1)          # never from a public source
        self.assertNotIn("3479", lan + inp)
        self.assertNotIn("jump turn", re.search(r"chain pods \{(.*?)\n  \}", r, re.S).group(1))
        u = rd(UNIT)
        for proto in ("udp", "tcp"):
            self.assertIn(f"ExecStartPre=-+/usr/sbin/nft add rule inet onemind_host turn {proto} dport 3479 accept", u)
        self.assertIn("ExecStartPre=-+/usr/sbin/nft flush chain inet onemind_host turn", u)
        self.assertIn("ExecStopPost=-+/usr/sbin/nft flush chain inet onemind_host turn", u)
        self.assertIn("PartOf=onemind-firewall.service", u)

    def test_address_change_hook_restarts_only_a_running_relay_whose_address_moved(self):
        hook = os.path.join(ROOT, "os", "rootfs", "layers", "networkmanager", "usr", "lib", "NetworkManager",
                            "dispatcher.d", "50-onemind-turn")
        self.assertTrue(os.access(hook, os.X_OK))
        text = rd(hook)
        self.assertIn("onemind-turn-config changed &&", text)
        self.assertIn("try-restart onemind-turn.service", text)

    def test_apps_cannot_claim_the_relay_port(self):
        pol = rd("sdk/policy/host-ports.yaml")
        self.assertIn("{port: 3479, protocol: udp, what: calls-turn}", pol)
        self.assertIn("{port: 3479, protocol: tcp, what: calls-turn}", pol)


def load_qemu_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot_f72", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class F72F73(unittest.TestCase):
    RELAY = "10.0.2.15"

    def setUp(self):
        self.q = load_qemu_firstboot()
        alloc = lambda port: {"code": "ok", "ip": self.RELAY, "port": port}
        self.good = {
            "a": {"pkg": "coturn", "coturn": "masked", "active": "active", "exe": "/usr/bin/turnserver", "uid": 61234},
            "b": {"udp": [3479], "tcp": [3479]},
            "c": {"hex64": True, "mode": "0o600", "owner": "onemind", "leaks": [], "env": "/data/onemind/etc/turn.secret"},
            "d": {"auth": True, "realm": "onemind-ab12", "port": ["3479"], "min": ["49160"], "max": ["49259"], "cli": True,
                  "tcprelay": True, "denied4": True, "allowed": [self.RELAY], "relay": self.RELAY},
            "e": {"none": {"code": 401, "realm": "onemind-ab12", "nonce": True}, "wrong": {"code": 401}, "expired": {"code": 401}},
            "f": {"udp": alloc(49160), "tcp": alloc(49161)},
            "g": {"127.0.0.1": 403, "10.0.2.2": 403, "192.0.2.1": 403, self.RELAY: "ok"},
            "h": {"alloc": [alloc(49162), alloc(49163)], "permit": ["ok", "ok"],
                  "a_to_b": {"same": True, "from": [self.RELAY, 49162], "want": [self.RELAY, 49162]},
                  "b_to_a": {"same": True, "from": [self.RELAY, 49163], "want": [self.RELAY, 49163]}},
        }

    def judge(self, facts):
        return self.q.f72_judge(facts)

    def test_the_whole_relay_passes(self):
        c72, c73 = self.judge(self.good)
        self.assertTrue(all(c72.values()), c72)
        self.assertTrue(all(c73.values()), c73)

    def test_each_broken_fact_fails(self):
        import copy
        cases = [
            ("a", "pkg", None, 72, "a_debian_coturn_sandboxed"), ("a", "coturn", "enabled", 72, "a_debian_coturn_sandboxed"),
            ("a", "uid", 0, 72, "a_debian_coturn_sandboxed"), ("b", "udp", [3478, 3479], 72, "b_listens_3479_only"),
            ("b", "tcp", [3479, 5766], 72, "b_listens_3479_only"), ("b", "udp", [], 72, "b_listens_3479_only"),
            ("c", "mode", "0o640", 72, "c_per_box_secret"), ("c", "leaks", ["/etc/x"], 72, "c_per_box_secret"),
            ("c", "env", None, 72, "c_per_box_secret"), ("d", "allowed", [self.RELAY, "198.51.100.0-198.51.100.255"], 72, "d_config"),
            ("d", "denied4", False, 72, "d_config"), ("e", "wrong", {"code": "ok"}, 72, "e_refuses_without_valid_credential"),
            ("e", "expired", {"code": "ok"}, 72, "e_refuses_without_valid_credential"),
            ("f", "tcp", {"code": 401}, 72, "f_gateway_credential_allocates"),
            ("f", "udp", {"code": "ok", "ip": self.RELAY, "port": 50000}, 72, "f_gateway_credential_allocates"),
            ("g", "10.0.2.2", "ok", 72, "g_no_open_relay"), ("g", "127.0.0.1", "ok", 72, "g_no_open_relay"),
            ("h", "permit", ["ok", 403], 73, "permissions"),
            ("h", "a_to_b", {"same": False, "from": [self.RELAY, 49162], "want": [self.RELAY, 49162]}, 73, "a_to_b"),
            ("h", "b_to_a", {"same": True, "from": ["10.0.2.2", 1], "want": [self.RELAY, 49163]}, 73, "b_to_a"),
        ]
        for part, key, value, which, check in cases:
            facts = copy.deepcopy(self.good)
            facts[part][key] = value
            c72, c73 = self.judge(facts)
            self.assertFalse((c72 if which == 72 else c73)[check], (part, key, value))
        c72, c73 = self.judge({})
        self.assertFalse(any(c72.values()) or any(c73.values()))

    def test_the_probe_compiles_and_runs_on_the_first_boot(self):
        compile(self.q.F72_PROBE, "f72-probe", "exec")
        src = rd("test/qemu/firstboot.py")
        self.assertIn("        f72(vm)", src)
        self.assertIn("turn_credential, turn_username", self.q.F72_PROBE)   # the installed gateway's own code

    def probe_leak_search(self, run):
        """The probe's own sh() and leak_search(), with subprocess.run replaced by run (#2306)."""
        src = self.q.F72_PROBE
        body = src[src.index("def sh("):src.index("for _ in range(120):")]
        fake = mock.Mock(run=run, TimeoutExpired=__import__("subprocess").TimeoutExpired)
        ns = {"os": os, "subprocess": fake}
        exec(compile(body, "f72-probe", "exec"), ns)  # noqa: S102 - our own probe text
        return ns["leak_search"]

    def test_leak_search_reads_both_folders_with_a_long_limit(self):
        seen = {}

        def run(cmd, **kw):
            seen.update(cmd=cmd, **kw)
            return mock.Mock(returncode=1, stdout="")
        self.assertEqual(self.probe_leak_search(run)(SECRET), [])
        self.assertEqual(seen["cmd"], ("grep", "-rlsF", "--", SECRET, "/etc", "/usr/lib/onemind"))
        self.assertGreaterEqual(seen["timeout"], 300)
        self.assertEqual(seen["env"]["LC_ALL"], "C")

    def test_a_found_secret_is_a_leak(self):
        leak = self.probe_leak_search(lambda cmd, **kw: mock.Mock(returncode=0, stdout="/etc/x\n/usr/lib/onemind/y\n"))
        self.assertEqual(leak(SECRET), ["/etc/x", "/usr/lib/onemind/y"])

    def test_a_search_that_did_not_finish_is_never_no_leak(self):
        def run(cmd, **kw):
            raise __import__("subprocess").TimeoutExpired(cmd, kw["timeout"])
        leak = self.probe_leak_search(run)(SECRET)
        self.assertEqual(len(leak), 1)
        self.assertTrue(leak[0].startswith("search-did-not-finish: "))
        c72, _ = self.q.f72_judge({**self.good, "c": {**self.good["c"], "leaks": leak}})
        self.assertFalse(c72["c_per_box_secret"])
        self.assertEqual(self.probe_leak_search(run)(""), ["no-secret"])

    def test_f72_and_f73_are_pre_registered(self):
        crit = rd("test/qemu/CRITERIA-FIRSTBOOT.md")
        self.assertIn("| F72 |", crit)
        self.assertIn("| F73 |", crit)
        self.assertIn(hashlib.sha256(crit.encode()).hexdigest() + "  CRITERIA-FIRSTBOOT.md",
                      rd("test/qemu/PREREGISTRATION.sha256"))


if __name__ == "__main__":
    unittest.main()
