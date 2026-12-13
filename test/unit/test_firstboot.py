# SPDX-License-Identifier: Apache-2.0
"""onemind-firstboot and the setup wizard (docs/leap/core/IMAGES.md §3, IMG-MESH-01), against a temp root.

The hub tests use the gateway's own box CA and NATS key code (core/onemind_core: ca.py, natsconf.py),
which needs the `cryptography` package: run them with core's venv, as CI's `unit` job does
(`uv sync --project core`, then core/.venv/bin/python -I -m unittest ...). Without it they are skipped.
"""
import contextlib, io, json, os, re, shutil, stat, subprocess, sys, tempfile, threading, unittest, urllib.error, urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "onemind")
sys.path.insert(0, LIB)
sys.path.insert(1, os.path.join(ROOT, "core"))     # onemind_core, as the gateway venv has it
import onemind_firstboot as fb  # noqa: E402
import onemind_setup as setup  # noqa: E402
import onemind_setup_helper as setup_helper  # noqa: E402

try:
    from cryptography import x509 as _x509
    from onemind_core import ca as core_ca  # noqa: F401
    # A distribution's older cryptography (no *_utc accessors) is not what the gateway venv pins.
    HAVE_CORE = hasattr(_x509.Certificate, "not_valid_after_utc")
except ImportError:
    HAVE_CORE = False
needs_core = unittest.skipUnless(HAVE_CORE, "needs onemind_core and cryptography (core's venv)")

CA_SHA = "ab" * 32
JOIN = f"onemind-join:v1?code=7KQ4-M2XP-9D3F&ca={CA_SHA}&role=worker&hub=https%3A%2F%2Fhome-box.local"
LEAF_JOIN = JOIN.replace("role=worker", "role=leaf")
LAN = "192.0.2.10"            # TEST-NET-1 (RFC 5737)


def recorded_qrencode(argv, **kw):
    """What Debian's qrencode 4.1.1 printed for the setup address (test/unit/fixtures, test_screen.py checks the real
    tool), in place of running it: the setup page's QR comes from onemind_screen.qr_matrix."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "qrencode-4.1.1.json")) as f:
        codes = {(c["text"], c["level"]): c["rows"] for c in json.load(f)["codes"]}
    rows = codes[(kw["input"].decode(), argv[argv.index("-l") + 1])]
    out = "".join("".join("##" if b == "1" else "  " for b in row) + "\n" for row in rows)
    return subprocess.CompletedProcess(argv, 0, out.encode(), b"")
MESH_IP = "100.64.0.1"
PREAUTH = "hskey-auth-" + "5" * 40
APIKEY = "hskey-api-" + "7" * 40


class Box(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = fb.Paths(self.tmp.name)
        os.makedirs(os.path.join(self.tmp.name, "dev"))
        open(self.p.console, "w").close()
        # The kernel console as on an x86 or cloud board (console=tty0 console=ttyS0): the screen and the serial port.
        for t in ("tty0", "ttyS0"):
            open(os.path.join(self.p.dev, t), "w").close()
        self.put("sys/class/tty/console/active", "tty0 ttyS0\n")
        self.started = []
        self.out = io.StringIO()
        patches = [mock.patch.object(fb, "systemctl", lambda *a: self.started.append(a) or 0),
                   mock.patch.object(fb, "find_seed_device", lambda: None),
                   mock.patch.object(fb.socket, "gethostname", lambda: "Home_Box"),
                   mock.patch.object(fb, "lan_addr", lambda: LAN),
                   mock.patch.object(fb.time, "sleep", lambda s: None),
                   # The fake box has its own data disk, independent of the runner's temp filesystem.
                   mock.patch("shutil.disk_usage", return_value=shutil._ntuple_diskusage(24 << 30, 0, 24 << 30))]
        for pt in patches:
            pt.start()
            self.addCleanup(pt.stop)
        redirect = contextlib.redirect_stdout(self.out)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, text):
        path = os.path.join(self.tmp.name, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").write(text)
        return path

    def console(self):
        return open(self.p.console).read()

    def screen(self):
        return open(os.path.join(self.p.dev, "tty0")).read()

    def serial(self):
        return open(os.path.join(self.p.dev, "ttyS0")).read()

    def read(self, path):
        return open(path).read()

    def mode(self, path):
        return stat.S_IMODE(os.lstat(path).st_mode)

    def etc(self, name):
        return self.read(os.path.join(self.p.etc, name))


class Parsing(unittest.TestCase):
    def test_builtin_storage_uses_apps_directory_on_plain_and_snapshotted_disks(self):
        for btrfs in (False, True):
            with self.subTest(btrfs=btrfs), tempfile.TemporaryDirectory() as root:
                p = fb.Paths(root)
                if btrfs:
                    os.makedirs(os.path.join(p.storage, ".snapshots"))
                fb.ensure_builtin_app_storage(p, None)
                fb.ensure_builtin_app_storage(p, None)
                self.assertEqual(stat.S_IMODE(os.stat(os.path.join(p.storage, "apps")).st_mode), 0o700)
                self.assertEqual(os.path.exists(os.path.join(p.storage, ".onemind-plain-storage")), not btrfs)
                self.assertIn(p.storage, fb.backup_system_paths(p))

    def test_builtin_storage_does_not_write_below_a_missing_subvolume_mount(self):
        with tempfile.TemporaryDirectory() as root:
            p = fb.Paths(root)
            os.makedirs(p.storage)
            fb.ensure_builtin_app_storage(p, None)
            self.assertEqual(os.listdir(p.storage), [])

    def test_conf_lines_comments_quotes(self):
        self.assertEqual(fb.parse_conf("# c\nrole = hub  # inline\nname = \"My box\"\n\n"),
                         {"role": "hub", "name": "My box"})
        self.assertEqual(fb.parse_conf(f"role = worker\njoin_code = {JOIN}\nhub-addr = {LAN}\n"),
                         {"role": "worker", "join_code": JOIN, "hub_addr": LAN})

    def test_conf_rejects_unknown_key_and_garbage(self):
        for bad in ("rolle = hub\n", "role hub\n"):
            with self.assertRaises(fb.ConfigError):
                fb.parse_conf(bad)

    def test_old_keys_are_unknown_now(self):
        """The shared NATS password is gone: join_token, nats_tls and hub are refused, not ignored."""
        for key in ("join_token", "nats_tls", "hub"):
            with self.assertRaisesRegex(fb.ConfigError, "unknown key"):
                fb.parse_conf(f"role = worker\n{key} = x\n")
            with self.assertRaisesRegex(fb.ConfigError, "unknown key"):
                fb.parse_userdata(f"#cloud-config\nonemind:\n  role: worker\n  {key}: x\n")

    def test_template_on_esp_configures_nothing(self):
        text = open(os.path.join(ROOT, "os", "assemble", "onemind.conf.in")).read()
        self.assertEqual(fb.parse_conf(text), {})

    def test_userdata(self):
        self.assertEqual(fb.parse_userdata("#cloud-config\nonemind:\n  role: hub\n"), {"role": "hub"})
        self.assertIsNone(fb.parse_userdata("#cloud-config\nssh_authorized_keys: []\n"))
        self.assertIsNone(fb.parse_userdata("#!/bin/sh\necho hi\n"))
        with self.assertRaises(fb.ConfigError):
            fb.parse_userdata("#cloud-config\nonemind: hub\n")
        with self.assertRaises(fb.ConfigError):
            fb.parse_userdata("#cloud-config\nonemind: {bogus: 1}\n")

    def test_join_code_fields(self):
        t = fb.parse_join_code(JOIN)
        self.assertEqual(t, {"code": "7KQ4-M2XP-9D3F", "ca": CA_SHA, "role": "worker", "hub": "https://home-box.local"})
        self.assertEqual(fb.parse_join_code(JOIN.replace("&role=worker", ""))["role"], "")

    def test_join_code_refuses_anything_else(self):
        bad = [
            "", "7KQ4-M2XP-9D3F", JOIN.replace("onemind-join:v1", "onemind-join:v2"),
            JOIN.replace("7KQ4-M2XP-9D3F", "7KQ4-M2XP"),                       # short code
            JOIN.replace(CA_SHA, "ab" * 31),                                   # short fingerprint
            JOIN.replace("role=worker", "role=hub"),
            JOIN.replace("https%3A%2F%2F", "http%3A%2F%2F"),                   # not https
            JOIN.replace("home-box.local", "home-box.local%2Fpath"),           # a path
            JOIN.replace("home-box.local", "user%40home-box.local"),           # user info
            JOIN.replace("hub=https%3A%2F%2Fhome-box.local", ""),              # no hub
            JOIN + "&code=AAAA-BBBB-CCCC",                                     # repeated field
            JOIN + "&x=1",                                                     # unknown field
            JOIN + " extra", JOIN + "\nrole=hub", JOIN.replace("&", ";"),
            "onemind-join:v1?" + "a" * 700,
        ]
        for b in bad:
            with self.assertRaises(fb.ConfigError, msg=b):
                fb.parse_join_code(b)

    def test_validate(self):
        self.assertEqual(fb.validate({"role": "HUB"}), {"role": "hub", "name": "OneMind"})
        w = fb.validate({"role": "worker", "join_code": JOIN})
        self.assertEqual(w, {"role": "worker", "name": "OneMind", "join_code": JOIN})
        lf = fb.validate({"role": "leaf", "join_code": LEAF_JOIN, "hub_addr": LAN})
        self.assertEqual(lf["hub_addr"], LAN)
        for bad in ({"role": "master"}, {"role": "worker"}, {"role": "worker", "join_code": "nope"},
                    {"role": "leaf", "join_code": JOIN},                       # the code is for a worker
                    {"role": "worker", "join_code": JOIN, "hub_addr": "hub.local"},
                    {"role": "hub", "join_code": JOIN}, {"role": "hub", "hub_addr": LAN},
                    {"role": "hub", "name": 'say "hi"'}):
            with self.assertRaises(fb.ConfigError, msg=bad):
                fb.validate(bad)


class Files(unittest.TestCase):
    def test_map_gateway_env_matches_installer_and_preserves_existing_settings(self):
        with open(os.path.join(ROOT, "deploy", "install.sh"), encoding="utf-8") as file:
            function = re.search(r"^gateway_env\(\) \{\n.*?^\}", file.read(), re.M | re.S).group()
        installer = subprocess.check_output(["bash", "-c", function + "\ngateway_env ''"], text=True)
        map_lines = [line for line in installer.splitlines() if line.startswith("ONEMIND_MAP_")]
        self.assertEqual(len(map_lines), 3)
        self.assertEqual(map_lines, fb.map_gateway_env(fb.Paths()).splitlines())

        with tempfile.TemporaryDirectory() as root:
            p = fb.Paths(root)
            env = os.path.join(p.etc, "gateway.env")
            fb.write(env, "ONEMIND_MAP_PACKS_DIR=/example/explicit\n")
            fb.ensure_map_storage(p, None)
            self.assertTrue(os.path.isdir(p.map_packs))
            with open(env, encoding="utf-8") as file:
                actual = file.read().splitlines()
            self.assertEqual(actual, ["ONEMIND_MAP_PACKS_DIR=/example/explicit", *fb.map_gateway_env(p).splitlines()[1:]])

    def test_the_gateway_can_reach_the_map_packs_on_a_new_and_an_old_box(self):
        # Alpha lab box: firstboot runs with UMask=0077, so os.makedirs made the parent /data/onemind/maps root 0700
        # and GET /v1/map/packs answered 500 (PermissionError on maps/packs). Every boot puts it right, so a box set
        # up before the fix is repaired by its next boot.
        old = os.umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as root:
                p = fb.Paths(root)
                maps = os.path.dirname(p.map_packs)
                fb.ensure_map_storage(p, None)                       # a new box
                self.assertEqual(stat.S_IMODE(os.stat(maps).st_mode), 0o755)
                self.assertEqual(stat.S_IMODE(os.stat(p.map_packs).st_mode), 0o755)
                os.chmod(maps, 0o700)                                # what the alpha lab box has
                fb.ensure_map_storage(p, None)
                self.assertEqual(stat.S_IMODE(os.stat(maps).st_mode), 0o755)
                fb.ensure_map_storage(p, None)                       # idempotent
                self.assertEqual(stat.S_IMODE(os.stat(maps).st_mode), 0o755)
        finally:
            os.umask(old)

    def test_the_gateway_can_open_the_trial_flag_on_a_new_and_an_old_box(self):
        # Alpha lab box: /data/onemind/firstboot was root 0700, so the gateway's look for trial.json raised
        # PermissionError and GET /v1/os/about answered 500 (91 times). Every hub boot lets it in (0711: it opens the
        # flag by name, it cannot list the folder); a box with no folder yet gets none made.
        old = os.umask(0o077)
        try:
            with tempfile.TemporaryDirectory() as root:
                p = fb.Paths(root)
                folder = os.path.dirname(p.trial_flag)
                fb.ensure_flags_readable(p)
                self.assertFalse(os.path.exists(folder))
                os.makedirs(folder)                                  # what the alpha lab box has: root 0700
                self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o700)
                fb.ensure_flags_readable(p)
                self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o711)
                fb.ensure_flags_readable(p)                          # idempotent
                self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o711)
        finally:
            os.umask(old)

    def test_the_box_voice_is_turned_on_when_espeak_ng_ships_and_never_over_the_owner(self):
        # Alpha worklist: the x86 image ships espeak-ng, but no box ever set ONEMIND_LEGACY_SPEECH_ENGINE, so Legacy
        # said "no voice" everywhere. Every hub boot adds it when the program is there; an owner's own line stays.
        def env_after(start, espeak):
            with tempfile.TemporaryDirectory() as root:
                p = fb.Paths(root)
                if espeak:
                    fb.write(p.espeak, "#!/bin/sh\n", 0o755)
                path = os.path.join(p.etc, "gateway.env")
                if start is not None:
                    fb.write(path, start, 0o600)
                fb.ensure_voice(p)
                fb.ensure_voice(p)                                   # idempotent
                if not os.path.exists(path):
                    return None
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
                with open(path, encoding="utf-8") as f:
                    return f.read()
        base = "ONEMIND_PORT=8080\n"
        self.assertEqual(env_after(base, True), base + fb.VOICE_ENV)
        self.assertEqual(env_after(base, True).count("ONEMIND_LEGACY_SPEECH_ENGINE="), 1)
        self.assertEqual(env_after(base, False), base)                        # no espeak-ng: no line, honest "no voice"
        self.assertIsNone(env_after(None, True))                              # no gateway.env yet: nothing invented
        for own in ("ONEMIND_LEGACY_SPEECH_ENGINE=\n", "ONEMIND_LEGACY_SPEECH_ENGINE=/opt/voice/say\n"):
            self.assertEqual(env_after(base + own, True), base + own)        # the owner's value (even "off") stays
        self.assertIn("ONEMIND_LEGACY_SPEECH_ENGINE=espeak-ng\n", fb.VOICE_ENV)
        # The mesh step's rewrite of gateway.env keeps it (first boot's gateway_env never writes the key).
        kept = fb.keep_operator_env(base + fb.VOICE_ENV, "ONEMIND_PORT=8080\n")
        self.assertIn("ONEMIND_LEGACY_SPEECH_ENGINE=espeak-ng", kept)

    def test_the_gateway_profile_may_run_the_box_voice(self):
        prof = open(os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "etc", "apparmor.d", "onemind-gateway")).read()
        self.assertRegex(prof, r"(?m)^\s*/usr/bin/espeak-ng ix,")

    def test_every_hub_boot_repairs_both_folders_before_the_gateway_starts(self):
        src = open(os.path.join(LIB, "onemind_firstboot.py")).read()
        hub = src[src.index("def start_units("):src.index("units = ROLE_UNITS")]
        self.assertIn("ensure_map_storage(p, ids)", hub)
        self.assertIn("ensure_flags_readable(p)", hub)
        self.assertIn("ensure_voice(p)", hub)

    def test_hosts_block_like_install_sh(self):
        with tempfile.TemporaryDirectory() as d:
            h = os.path.join(d, "hosts")
            open(h, "w").write("127.0.0.1\tlocalhost\n")
            ino = os.stat(h).st_ino
            self.assertTrue(fb.set_hosts(h, "127.0.0.1"))
            want = ("127.0.0.1\tlocalhost\n# BEGIN onemind fabric (managed by onemind fabric join)\n"
                    "127.0.0.1 control.onemind.internal join.onemind.internal\n# END onemind fabric\n")
            self.assertEqual(open(h).read(), want)
            self.assertEqual(os.stat(h).st_ino, ino)        # rewritten in place: /etc/hosts is a bind mount
            self.assertFalse(fb.set_hosts(h, "127.0.0.1"))  # idempotent
            fb.set_hosts(h, LAN)                            # the block is replaced, never doubled
            self.assertEqual(open(h).read().count("BEGIN onemind fabric"), 1)
            self.assertIn(f"{LAN} control.onemind.internal", open(h).read())

    def test_headscale_config(self):
        c = fb.headscale_config(LAN)
        for line in ("server_url: https://control.onemind.internal:8444", "listen_addr: 0.0.0.0:8444",
                     "tls_cert_path: /run/onemind-headscale/tls.crt", "tls_key_path: /run/onemind-headscale/tls.key",
                     "private_key_path: /var/lib/onemind-headscale/noise_private.key",
                     "private_key_path: /var/lib/onemind-headscale/derp_server_private.key",
                     "path: /var/lib/onemind-headscale/db.sqlite", f"ipv4: {LAN}", "v4: 100.64.0.0/10",
                     "unix_socket: /run/onemind-headscale/headscale.sock", "disable_check_updates: true",
                     "grpc_allow_insecure: false"):
            self.assertIn(line, c)
        self.assertRegex(c, r"logtail:\n  enabled: false")
        import yaml
        doc = yaml.safe_load(c)
        self.assertEqual(doc["derp"]["server"]["ipv4"], LAN)
        self.assertEqual(doc["derp"]["urls"], [])            # no DERP map from Tailscale Inc (NETWORKING S12)
        self.assertEqual(doc["dns"]["extra_records_path"], fb.HS_RECORDS_PATH)
        self.assertEqual(doc["dns"]["base_domain"], "onemind.internal")
        # Headscale 0.29 warns that the old top-level key is deprecated; the new one is node.ephemeral.
        self.assertNotIn("ephemeral_node_inactivity_timeout", doc)
        self.assertEqual(doc["node"]["ephemeral"]["inactivity_timeout"], "30m")

    def test_hub_nats_conf(self):
        for conf in (fb.hub_nats_conf(None), fb.hub_nats_conf(MESH_IP)):
            self.assertIn("listen: 127.0.0.1:4222", conf)
            self.assertIn("http: 127.0.0.1:8222", conf)
            self.assertIn('include "nats-accounts.conf"', conf)
            self.assertNotIn("password", conf)
            self.assertNotIn("0.0.0.0", conf)
        self.assertNotIn("leafnodes", fb.hub_nats_conf(None))
        c = fb.hub_nats_conf(MESH_IP)
        self.assertIn(f'listen: "{MESH_IP}:7422"', c)
        self.assertIn("verify: true", c)
        for f in ("nats.crt", "nats.key", "ca.crt"):
            self.assertIn(f'"/run/onemind-nats/{f}"', c)

    def test_hub_nats_conf_has_bounded_jetstream_on_the_data_disk(self):
        cap = 3 << 30
        for conf in (fb.hub_nats_conf(None, cap), fb.hub_nats_conf(MESH_IP, cap)):
            self.assertIn('store_dir: "/var/lib/onemind-nats/jetstream"', conf)
            self.assertIn(f"max_file_store: {cap}", conf)
            self.assertIn("max_memory_store: 0", conf)  # a restart must not lose events silently
        p = fb.Paths("/x")
        env = fb.gateway_env(p, {"box": "b", "node_id": "n1", "name": "n"}, js_max_bytes=cap)
        self.assertIn(f"ONEMIND_FABRIC_JETSTREAM_MAX_BYTES={cap}", env)
        self.assertIn("ONEMIND_FABRIC_JETSTREAM_PATH=/var/lib/onemind-nats\n", env)

    def test_installer_enables_the_same_capped_file_store(self):
        with open(os.path.join(ROOT, "deploy", "install.sh")) as file:
            installer = file.read()
        extract = lambda name: re.search(rf"^{name}\(\) \{{\n.*?^\}}", installer, re.M | re.S).group()
        cap = 3 << 30
        env = subprocess.check_output(["bash", "-c", extract("gateway_env") +
            "\nNATS_STATE=/var/lib/onemind-nats NATS_JS_CAP=$1 gateway_env ''", "test", str(cap)], text=True)
        native_env = fb.gateway_env(fb.Paths("/x"), {"box": "b", "node_id": "n1", "name": "n"}, js_max_bytes=cap)
        values = lambda text: [line for line in text.splitlines() if line.startswith("ONEMIND_FABRIC_JETSTREAM_")]
        self.assertEqual(values(env), values(native_env))
        nats = extract("nats_install")
        self.assertIn("cap_for_path", nats)
        self.assertIn("ONEMIND_FABRIC_JETSTREAM_MAX_BYTES=\"$NATS_JS_CAP\"", nats)
        self.assertIn("  max_file_store: $NATS_JS_CAP", installer)
        self.assertIn("  max_memory_store: 0", installer)

    def test_jetstream_cap_is_a_share_of_the_data_disk_and_never_missing(self):
        # #601: the cap follows /data (10 %, clamped), not a fixed 4 GiB; nats.conf and gateway.env agree.
        GIB = 1 << 30
        usage = lambda total: mock.patch("shutil.disk_usage", return_value=shutil._ntuple_diskusage(total, 0, total))
        with tempfile.TemporaryDirectory() as d:
            p = fb.Paths(d)
            os.makedirs(os.path.join(d, "data"))
            with usage(24 * GIB):
                cap = fb.jetstream_max_bytes(p)
                env = fb.gateway_env(p, {"box": "b", "node_id": "n1", "name": "n"})
            self.assertEqual(cap, int(24 * GIB * 0.10))
            self.assertIn(f"ONEMIND_FABRIC_JETSTREAM_MAX_BYTES={cap}\n", env)
            with usage(2000 * GIB):
                self.assertEqual(fb.jetstream_max_bytes(p), 64 * GIB)       # the ceiling
        for bad in (0, -1):
            with self.assertRaises(ValueError):
                fb.hub_nats_conf(None, bad)                                # JetStream without a cap is refused

    def test_jetstream_refuses_a_data_disk_below_its_minimum(self):
        from onemind_core.jetstream import JetStreamCapError

        total = 2 << 30  # 10% of 2 GiB is below the 256 MiB floor
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "data")
            os.mkdir(path)
            with mock.patch("shutil.disk_usage", return_value=shutil._ntuple_diskusage(total, 0, total)) as disk:
                with self.assertRaisesRegex(JetStreamCapError, "too small for JetStream"):
                    fb.jetstream_max_bytes(fb.Paths(root))
            disk.assert_called_once_with(path)

    def test_hub_nats_refuses_to_start_jetstream_without_a_cap(self):
        # #601: onemind-nats-files runs the check before every start and reload, after the copies (it reads
        # the include too); a refusal fails the unit. The wrapper runs the parser with the gateway venv.
        wrapper = os.path.join(LIB, "onemind-nats-capcheck")
        files = open(os.path.join(LIB, "onemind-nats-files")).read()
        self.assertIn('/usr/lib/onemind/onemind-nats-capcheck "$d/nats.conf"', files)
        self.assertLess(files.index("copy /data/onemind/gateway/nats/accounts.conf"),
                        files.index('/usr/lib/onemind/onemind-nats-capcheck "$d/nats.conf"'))
        self.assertTrue(os.access(wrapper, os.X_OK))
        self.assertIn("venv/bin/python3 -I /usr/lib/onemind/onemind_nats_capcheck.py", open(wrapper).read())
        from onemind_core import natsconf
        cap = 2 << 30
        good = fb.hub_nats_conf(MESH_IP, cap)
        blk = 'jetstream {\n  store_dir: "/var/lib/onemind-nats/jetstream"\n  max_file_store: %s\n  max_memory_store: 0\n}\n' % cap
        self.assertIn(blk, good)
        base = good.replace(blk, "")  # the rest of the rendered conf, includes and the leaf listener too
        js = lambda text: base + text  # noqa: E731
        cases = {
            "rendered": (good, 0),
            "no jetstream (old box)": ("server_name: hub\nlisten: 127.0.0.1:4222\n", 0),
            "no file cap": (good.replace(f"  max_file_store: {cap}\n", ""), 1),
            "zero file cap": (good.replace(f"max_file_store: {cap}", "max_file_store: 0"), 1),
            "negative file cap (dynamic)": (good.replace(f"max_file_store: {cap}", "max_file_store: -1"), 1),
            "no memory cap": (good.replace("  max_memory_store: 0\n", ""), 1),
            "memory store": (good.replace("max_memory_store: 0", "max_memory_store: 1GB"), 1),
            "negative memory (dynamic)": (good.replace("max_memory_store: 0", "max_memory_store: -1"), 1),
            "alias": (good.replace("max_memory_store: 0", "max_memory_store: 0\n  max_mem: 1G"), 1),
            "alias only": (good.replace("max_memory_store: 0", "max_mem: 0"), 1),
            # nats-server turns JetStream on for all of these (conf/parse.go itemBool, opts.go parseJetStream)
            "jetstream enabled": ("server_name: hub\njetstream: enabled\n", 1),
            **{f"jetstream: {w}": (js(f"jetstream: {w}\n"), 1) for w in ("on", "yes", "enable", "True", "ENABLED")},
            "jetstream = on, comment": (js("jetstream = on  # no cap\n"), 1),
            "jetstream true, space separator": (js("jetstream true\n"), 1),
            "quoted key": (js('"jetstream": enabled\n'), 1),
            # off is off: nats-server starts without JetStream
            **{f"jetstream: {w}": (js(f"jetstream: {w}\n"), 0) for w in ("off", "false", "NO", "disabled")},
            # NATS lowercases keys: the check does too
            "JetStream block, no cap": (js("JetStream {\n  store_dir: /x\n}\n"), 1),
            "upper-case keys, capped": (js("JETSTREAM {\n  MAX_FILE_STORE: 4GB\n  Max_Memory_Store: 0\n}\n"), 0),
            "upper-case memory store": (good.replace("max_memory_store: 0", "MAX_MEMORY_STORE: 1GB"), 1),
            "jetstream twice, cases differ": (good + "JetStream: on\n", 1),
            # the limits count only inside the block
            "stray memory cap outside": (js("max_memory_store: 0\njetstream {\n  max_file_store: 4GB\n"
                                            "  max_memory_store: 4GB\n}\n"), 1),
            "stray file cap outside": (js("max_file_store: 4GB\njetstream {\n  max_memory_store: 0\n}\n"), 1),
            "cap only in a comment": (good.replace("max_memory_store: 0", "max_memory_store: 1GB # max_memory_store: 0"), 1),
            "last same-case key wins": (good.replace("max_memory_store: 0", "max_memory_store: 0\n  max_memory_store: 1G"), 1),
            "later block wins": (good + "jetstream: on\n", 1),
            "later capped block wins": (js("jetstream: on\n") + blk, 0),
            "inline block, = and space": (js("jetstream {max_file_store = 1G, max_memory_store 0}\n"), 0),
            "quoted size": (js('jetstream: {max_file_store: "4G", max_memory_store: "0K"}\n'), 0),
            "overflowing size": (js("jetstream {max_file_store: 9223372036854775807G, max_memory_store: 0}\n"), 1),
            "variable": (js("CAP: 4GB\njetstream {max_file_store: $CAP, max_memory_store: 0}\n"), 1),
            "size nats-server cannot read": (good.replace("max_memory_store: 0", "max_memory_store: 0B"), 1),
            "jetstream in an include": (good + 'include "more.conf"\n', 1),
            "missing include": (good.replace('include "nats-accounts.conf"', 'include "gone.conf"'), 1),
            "parse error": (good + "jetstream {\n", 1),
        }
        with tempfile.TemporaryDirectory() as d:
            # the real include, as the gateway writes it: its account-level max_mem must not count
            with open(os.path.join(d, "nats-accounts.conf"), "w") as f:
                f.write(natsconf.render_accounts([], (), jetstream_max_bytes=cap // 2))
            with open(os.path.join(d, "more.conf"), "w") as f:
                f.write("jetstream: on\n")
            for name, (conf, want) in cases.items():
                path = os.path.join(d, "nats.conf")
                with open(path, "w") as f:
                    f.write(conf)
                r = subprocess.run([sys.executable, "-I", os.path.join(LIB, "onemind_nats_capcheck.py"), path],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, want, f"{name}: {r.stderr}")
                if want:
                    self.assertIn("(#601)", r.stderr)

    def test_jetstream_store_is_a_bind_from_the_data_disk_owned_for_the_nats_user(self):
        base = os.path.join(ROOT, "os", "rootfs", "layers")
        fstab = open(os.path.join(base, "base", "etc", "fstab")).read()
        self.assertIn("/data/state/var-lib-onemind-nats ", fstab)
        script = open(os.path.join(LIB, "onemind-nats-files")).read()
        self.assertIn("/var/lib/onemind-nats/jetstream", script)
        unit = open(os.path.join(base, "onemind", "usr", "lib", "systemd", "system", "onemind-nats.service")).read()
        self.assertIn("ReadWritePaths=-/var/lib/onemind-nats", unit)

    def test_nats_files_script_copies_what_the_conf_names(self):
        script = open(os.path.join(LIB, "onemind-nats-files")).read()
        unit = open(os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system",
                                 "onemind-nats.service")).read()
        self.assertIn("copy /data/onemind/gateway/nats/accounts.conf nats-accounts.conf", script)
        self.assertIn("/data/onemind/gateway/tls/$f", script)
        self.assertIn("ExecStart=/usr/bin/nats-server -c /run/onemind-nats/nats.conf", unit)
        self.assertIn("ExecReload=+/usr/lib/onemind/onemind-nats-files", unit)
        self.assertNotIn("LoadCredential=", unit)


@needs_core
class Hub(Box):
    def first_boot(self):
        self.put("boot/efi/onemind.conf", "role = hub\nname = Home\n")
        fb.apply(self.p)
        return json.load(open(self.p.state))

    def test_first_boot_hub_then_reboot(self):
        st = self.first_boot()
        con = self.console()
        self.assertIn("ONEMIND-FIRSTBOOT: configured role=hub source=esp", con)
        toks = re.findall(r"ONEMIND OWNER TOKEN: ([0-9a-f]{64})$", self.screen(), re.M)
        self.assertEqual(len(toks), 1)                                   # once, on the screen (rv7 OS-03)
        self.assertNotIn(toks[0], self.out.getvalue())                   # never in the journal
        self.assertNotIn(toks[0], con)                                   # never on /dev/console (the serial port)
        self.assertNotIn(toks[0], self.serial())                         # nor on the serial port itself
        self.assertNotIn("ONEMIND OWNER TOKEN", con + self.serial())
        self.assertIn("sudo cat /run/onemind/owner-token", con)          # where to find it without a screen
        self.assertEqual(self.read(os.path.join(self.p.run, "owner-token")), toks[0] + "\n")
        tokens = self.read(os.path.join(self.p.gateway, "tokens.yaml"))
        self.assertNotIn(toks[0], tokens)
        import hashlib
        self.assertIn("sha256:" + hashlib.sha256(toks[0].encode()).hexdigest(), tokens)
        self.assertIn("retire_on_setup: true", tokens)   # the gateway retires it once an owner exists
        self.assertTrue(os.path.exists(self.p.esp_conf + ".applied"))
        self.assertEqual((st["box"], st["mesh"]), ("home-box", 1))
        self.assertEqual(st["node_id"], self.etc("node-id").strip())
        # the join line names the hub's LAN address and the new way to join
        self.assertIn("onemind fabric ticket", con)
        self.assertIn(f"hub_addr = {LAN}", con)
        self.assertEqual(self.etc("lan-addr").strip(), LAN)
        for f in ("gateway.env", "onemindd.env", "nats.conf"):
            self.assertEqual(self.mode(os.path.join(self.p.etc, f)), 0o600, f)
        self.assertEqual(self.mode(self.p.etc), 0o711)
        self.assertEqual(self.mode(self.p.secrets), 0o700)
        self.assertEqual(self.started[-1][:2], ("start", "--no-block"))
        for u in ("onemind-gateway.service", "onemind-nats.service", "onemind-nats-accounts.path",
                  "onemind-mesh-setup.service", "tailscaled.service", "onemind-headscale.service"):
            self.assertIn(u, self.started[-1])
        before = {f: self.etc(f) for f in os.listdir(self.p.etc) if os.path.isfile(os.path.join(self.p.etc, f))}
        ca_before = self.read(os.path.join(self.p.tls, "ca.crt"))
        # reboot: nothing regenerated, no new token, same units started
        open(self.p.console, "w").close(); open(os.path.join(self.p.dev, "tty0"), "w").close(); self.started.clear()
        fb.apply(self.p)
        self.assertIn("already configured role=hub", self.console())
        self.assertNotIn("OWNER TOKEN", self.console() + self.screen())
        self.assertNotIn("before the mesh", self.console())
        self.assertEqual(before, {f: self.etc(f) for f in before})
        self.assertEqual(ca_before, self.read(os.path.join(self.p.tls, "ca.crt")))
        self.assertIn("onemind-mesh-setup.service", self.started[-1])

    def test_one_box_ca(self):
        """identity/ca.pem is the gateway's CA (tailscaled trusts it); no second CA, no CA key outside tls/."""
        st = self.first_boot()
        ca = self.read(os.path.join(self.p.tls, "ca.crt"))
        self.assertEqual(self.read(os.path.join(self.p.identity, "ca.pem")), ca)
        self.assertEqual(self.mode(os.path.join(self.p.identity, "ca.pem")), 0o644)
        self.assertEqual(sorted(os.listdir(self.p.identity)), ["ca.pem"])
        self.assertEqual(self.mode(os.path.join(self.p.tls, "ca.key")), 0o600)
        from cryptography import x509
        cert = x509.load_pem_x509_certificate(ca.encode())
        import hashlib
        from cryptography.hazmat.primitives.serialization import Encoding
        self.assertEqual(st["ca_sha256"], hashlib.sha256(cert.public_bytes(Encoding.DER)).hexdigest())
        self.assertTrue(cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
        for name in ("https", "control"):
            leaf = x509.load_pem_x509_certificate(open(os.path.join(self.p.tls, f"{name}.crt"), "rb").read())
            self.assertEqual(leaf.issuer, cert.subject)
            leaf.verify_directly_issued_by(cert)
        ctl = x509.load_pem_x509_certificate(open(os.path.join(self.p.tls, "control.crt"), "rb").read())
        self.assertIn("control.onemind.internal",
                      ctl.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName))
        self.assertFalse(os.path.exists(os.path.join(self.p.tls, "nats.crt")))   # needs the mesh IP first

    def test_https_certificate_names_the_box_and_its_lan_address(self):
        """#1719: a phone pairs by the address in the join QR, so the first certificate names the LAN address first
        boot found, beside the box's own name (two boxes on one LAN cannot share onemind.local)."""
        with mock.patch.object(fb, "lan_addr", lambda: "192.168.1.21"):
            self.first_boot()
        from cryptography import x509
        leaf = x509.load_pem_x509_certificate(open(os.path.join(self.p.tls, "https.crt"), "rb").read())
        san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        self.assertIn("home-box.local", san.get_values_for_type(x509.DNSName))
        self.assertEqual([str(i) for i in san.get_values_for_type(x509.IPAddress)], ["192.168.1.21"])

    def test_a_late_lease_still_gives_the_ca_its_lan_subnet(self):
        """F40: first boot runs before network-online, so the DHCPv4 lease can come a few seconds after it starts.
        The box CA permits only the subnet the box is on when it is made, so first boot waits (bounded) for the
        address before making it: the CA permits 192.168.1.0/24 and the HTTPS certificate names the address."""
        from cryptography import x509
        answers = [None, None, None, "192.168.1.21"]
        with mock.patch.object(fb, "lan_addr", lambda: answers.pop(0) if answers else "192.168.1.21"), \
                mock.patch("onemind_core.ca.interface_prefixes", lambda: {}):
            self.first_boot()
        self.assertEqual(self.read(self.p.lan_file), "192.168.1.21\n")
        ca = x509.load_pem_x509_certificate(open(os.path.join(self.p.tls, "ca.crt"), "rb").read())
        nc = ca.extensions.get_extension_for_class(x509.NameConstraints).value
        self.assertIn("192.168.1.0/24", [str(t.value) for t in nc.permitted_subtrees if isinstance(t, x509.IPAddress)])
        leaf = x509.load_pem_x509_certificate(open(os.path.join(self.p.tls, "https.crt"), "rb").read())
        san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        self.assertEqual([str(i) for i in san.get_values_for_type(x509.IPAddress)], ["192.168.1.21"])

    def test_the_lan_wait_before_the_ca_is_bounded(self):
        naps = []
        with mock.patch.object(fb, "lan_addr", lambda: None):
            self.assertIsNone(fb.wait_for_lan(fb.CA_LAN_WAIT_S, sleep=naps.append))
        self.assertEqual(len(naps), fb.CA_LAN_WAIT_S)
        with mock.patch.object(fb, "lan_addr", lambda: "192.168.1.21"):
            self.assertEqual(fb.wait_for_lan(fb.CA_LAN_WAIT_S, sleep=naps.append), "192.168.1.21")
        self.assertEqual(len(naps), fb.CA_LAN_WAIT_S)       # an address at once: no wait

    def test_nats_keys_and_conf(self):
        self.first_boot()
        conf = self.etc("nats.conf")
        self.assertIn("listen: 127.0.0.1:4222", conf)
        self.assertIn('include "nats-accounts.conf"', conf)
        self.assertNotIn("leafnodes", conf)                  # until `mesh` knows the hub's mesh address
        self.assertNotIn("password", conf)
        for name in ("gateway", "onemindd"):
            self.assertEqual(self.mode(os.path.join(self.p.nats_keys, f"{name}.nk")), 0o600)
            pub = self.read(os.path.join(self.p.nats_keys, f"{name}.pub")).strip()
            self.assertRegex(pub, r"^U[A-Z2-7]{55}$")
            self.assertIn(pub, self.read(self.p.accounts))
        env = self.etc("onemindd.env")
        self.assertIn("ONEMIND_NATS_URL=nats://127.0.0.1:4222\n", env)
        self.assertIn(f"ONEMIND_NATS_NKEY_SEED={self.p.nats_keys}/onemindd.nk\n", env)
        self.assertIn("ONEMIND_NODE_ROLE=hub", env)

    def test_gateway_env(self):
        st = self.first_boot()
        env = self.etc("gateway.env")
        g = self.p.gateway
        for line in (f"ONEMIND_NODE_ID={st['node_id']}", "ONEMIND_INSTANCE_NAME=Home",
                     "ONEMIND_SANDBOX_RULES=/usr/lib/onemind/sdk/policy/app-objects.yaml",
                     "ONEMIND_NATS_URL=nats://127.0.0.1:4222", "ONEMIND_PORT=8080",
                     "ONEMIND_NET_BOX_NAME=home-box", f"ONEMIND_NET_LAN_ADDR={LAN}", "ONEMIND_NET_TLS=1",
                     f"ONEMIND_NET_TLS_DIR={g}/tls", "ONEMIND_NET_MDNS=1",
                     "ONEMIND_FABRIC_HUB_URL=https://home-box.local",
                     f"ONEMIND_FABRIC_NATS_ACCOUNTS_FILE={g}/nats/accounts.conf",
                     f"ONEMIND_FABRIC_NATS_SERVICE_KEYS={self.p.nats_keys}",
                     f"ONEMIND_FABRIC_NATS_NKEY_SEED={self.p.nats_keys}/gateway.nk"):
            self.assertIn(line + "\n", env)
        # the mesh lines come with `mesh` (MeshSettings.validate refuses ENABLED=1 without HUB_IP)
        self.assertNotIn("ONEMIND_MESH_", env)
        self.assertNotIn("ONEMIND_FABRIC_K3S=1", env)
        self.assertNotIn("nats://gateway:", env)             # no password in the URL any more
        self.assertNotIn("@", env)
        with_mesh = fb.gateway_env(self.p, st, MESH_IP)
        for line in ("ONEMIND_MESH_ENABLED=1", "ONEMIND_MESH_HEADSCALE_URL=https://127.0.0.1:8444",
                     "ONEMIND_MESH_CONTROL_URL=https://control.onemind.internal:8444",
                     f"ONEMIND_MESH_HEADSCALE_KEY_FILE={self.p.hs_key}", f"ONEMIND_MESH_HUB_IP={MESH_IP}"):
            self.assertIn(line + "\n", with_mesh)

    def test_backup_is_wired_on_a_new_hub(self):
        st = self.first_boot()
        self.assertEqual(self.mode(self.p.job_key), 0o600)
        pub = os.path.join(self.p.backup, "job.pub")
        self.assertEqual(self.read(pub), self.read(os.path.join(self.p.custodian, "job.pub")))
        conf = json.load(open(self.p.backup_conf))
        self.assertEqual(conf, fb.backup_agent_conf(self.p, st["node_id"]))
        self.assertEqual(conf["targets"], [])               # the owner adds and approves a destination
        self.assertIn(f"ONEMIND_BACKUP_CONF={self.p.backup_conf}\n", self.etc("onemindd.env"))
        gw = self.etc("gateway.env")
        self.assertIn("ONEMIND_BACKUPS_ENABLED=1\n", gw)
        self.assertIn(f"ONEMIND_BACKUPS_JOB_KEY_FILE={self.p.job_key}\n", gw)
        self.assertIn("ONEMIND_BACKUPS_ENABLED=1\n", fb.gateway_env(self.p, st, MESH_IP))   # `mesh` rewrites the file

    def test_backup_catches_up_on_a_hub_set_up_before_it_and_keeps_its_key(self):
        st = self.first_boot()
        key = self.read(self.p.job_key)
        os.unlink(self.p.backup_conf)
        for name, marker in (("onemindd.env", "ONEMIND_BACKUP_CONF"), ("gateway.env", "ONEMIND_BACKUPS")):
            text = "".join(l for l in self.etc(name).splitlines(True) if marker not in l and "Backups" not in l)
            open(os.path.join(self.p.etc, name), "w").write(text)
        fb.apply(self.p)                                    # a reboot of the old box
        self.assertTrue(os.path.exists(self.p.backup_conf))
        self.assertEqual(self.read(self.p.job_key), key)    # never a new key: old jobs stay valid
        self.assertIn("ONEMIND_BACKUP_CONF=", self.etc("onemindd.env"))
        self.assertEqual(self.etc("gateway.env").count("ONEMIND_BACKUPS_ENABLED=1"), 1)
        fb.apply(self.p)
        self.assertEqual(self.etc("gateway.env").count("ONEMIND_BACKUPS_ENABLED=1"), 1)
        self.assertEqual(json.load(open(self.p.backup_conf))["node_id"], st["node_id"])

    def test_built_in_data_is_in_the_system_unit_on_a_new_hub(self):
        # #616: the gateway writes the built-ins' table export into backup-export before each run, and the
        # agent's system unit copies it with both media folders.
        st = self.first_boot()
        system = json.load(open(self.p.backup_conf))["units"]["system"]
        self.assertEqual(system["paths"][-3:], [self.p.files, self.p.photos, self.p.storage])
        self.assertTrue(os.path.isdir(os.path.join(self.p.storage, "apps")))
        self.assertEqual(self.mode(self.p.backup_export), 0o700)
        self.assertEqual(self.mode(self.p.photos), 0o700)
        for gw in (self.etc("gateway.env"), fb.gateway_env(self.p, st, MESH_IP)):
            self.assertIn(f"ONEMIND_BACKUPS_EXPORT_DIR={self.p.backup_export}\n", gw)
            self.assertIn("ONEMIND_BACKUPS_AGENT_DIRS=ONEMIND_FILES_ROOT,ONEMIND_PHOTOS_DIR\n", gw)
        self.assertEqual(self.etc("gateway.env").count("ONEMIND_BACKUPS_EXPORT_DIR="), 1)

    def test_a_hub_set_up_before_616_gets_the_built_in_paths_and_keeps_the_rest(self):
        self.first_boot()
        conf = json.load(open(self.p.backup_conf))
        conf["units"]["system"]["paths"] = [self.p.etc, self.p.tls, self.p.nats_keys]  # the old agent.json
        conf["retention"]["daily"] = 9                                               # an owner's own change
        open(self.p.backup_conf, "w").write(json.dumps(conf))
        text = "".join(l for l in self.etc("gateway.env").splitlines(True)
                       if "EXPORT_DIR" not in l and "AGENT_DIRS" not in l and "#616" not in l)
        open(os.path.join(self.p.etc, "gateway.env"), "w").write(text)
        fb.apply(self.p)                                    # the reboot after the update
        fb.apply(self.p)
        got = json.load(open(self.p.backup_conf))
        self.assertEqual(got["units"]["system"]["paths"], fb.backup_system_paths(self.p))
        self.assertEqual(got["retention"]["daily"], 9)
        self.assertEqual({k: v for k, v in got.items() if k != "units"}, {k: v for k, v in conf.items() if k != "units"})
        self.assertEqual(self.etc("gateway.env").count("ONEMIND_BACKUPS_EXPORT_DIR="), 1)

    def test_calendar_and_contacts_storage_joins_the_backup_on_upgrade(self):
        self.first_boot()
        self.assertNotIn(self.p.pim_dav, fb.backup_system_paths(self.p))
        user_ids = fb.user_ids
        with mock.patch.object(fb, "user_ids", side_effect=lambda user:
                               (os.getuid(), os.getgid()) if user == "onemind-pim-dav" else user_ids(user)):
            fb.apply(self.p)
            fb.apply(self.p)
        self.assertEqual(self.mode(self.p.pim_dav), 0o700)
        with open(self.p.backup_conf) as handle:
            system = json.load(handle)["units"]["system"]
        self.assertEqual(system["paths"].count(self.p.pim_dav), 1)
        self.assertIn(os.path.join(self.p.pim_dav, "**", ".Radicale.cache"), system["excludes"])
        self.assertEqual(self.etc("gateway.env").count("ONEMIND_BACKUPS_ENABLED=1"), 1)
        self.assertEqual(self.etc("gateway.env").count("ONEMIND_BACKUPS_AGENT_PATHS="), 1)

    def test_a_hub_upgrades_existing_backup_configuration_to_include_photos(self):
        self.first_boot()
        photo_dir = os.path.join(self.p.gateway, "photos")
        conf = json.loads(self.read(self.p.backup_conf))
        conf["units"]["system"]["paths"] = [p for p in conf["units"]["system"]["paths"] if p != photo_dir]
        conf["retention"]["daily"] = 9
        self.put("data/onemind/backup/agent.json", json.dumps(conf))
        env = self.etc("gateway.env").replace("ONEMIND_FILES_ROOT,ONEMIND_PHOTOS_DIR", "ONEMIND_FILES_ROOT")
        self.put("data/onemind/etc/gateway.env", env)
        if os.path.exists(photo_dir):
            os.rmdir(photo_dir)

        fb.apply(self.p)
        fb.apply(self.p)
        conf["units"]["system"]["paths"].append(photo_dir)
        self.assertEqual(json.loads(self.read(self.p.backup_conf)), conf)
        self.assertEqual(self.mode(photo_dir), 0o700)
        self.assertEqual(self.etc("gateway.env").count("ONEMIND_BACKUPS_AGENT_DIRS="), 1)
        self.assertIn("ONEMIND_BACKUPS_AGENT_DIRS=ONEMIND_FILES_ROOT,ONEMIND_PHOTOS_DIR\n", self.etc("gateway.env"))

    def test_a_failed_job_key_leaves_backups_off_but_the_box_boots(self):
        with mock.patch("onemind_core.backups.jobs.load_or_create_job_key", side_effect=OSError("disk full")):
            st = self.first_boot()
        self.assertEqual(st["role"], "hub")
        self.assertNotIn("ONEMIND_BACKUPS_ENABLED", self.etc("gateway.env"))
        self.assertFalse(os.path.exists(self.p.backup_conf))
        self.assertIn("backups not set up: disk full", self.out.getvalue())

    def test_a_half_done_backup_setup_never_reports_backups_on(self):
        # The job key exists but agent.json could not be written: the gateway must not say backups are on.
        with mock.patch.object(fb, "backup_agent_conf", side_effect=OSError("disk full")):
            st = self.first_boot()
        self.assertTrue(os.path.exists(self.p.job_key))
        self.assertFalse(os.path.exists(self.p.backup_conf))
        self.assertNotIn("ONEMIND_BACKUPS_ENABLED", self.etc("gateway.env"))
        self.assertNotIn("ONEMIND_BACKUPS_ENABLED", fb.gateway_env(self.p, st, MESH_IP))   # nor after `mesh`
        self.assertIn("backups not set up: disk full", self.out.getvalue())

    def test_a_photos_link_in_the_gateway_tree_is_not_followed(self):
        # The gateway owns its tree: a link it put where the Photos folder goes must not make root
        # create, chmod or chown anything through it, and backups stay honestly off.
        outside = os.path.join(self.tmp.name, "outside")
        os.makedirs(outside, mode=0o755)
        os.chmod(outside, 0o755)
        os.makedirs(self.p.gateway)
        os.symlink(outside, self.p.photos)
        self.first_boot()
        self.assertEqual(self.mode(outside), 0o755)
        self.assertTrue(os.path.islink(self.p.photos))
        self.assertFalse(os.path.exists(self.p.backup_conf))
        self.assertNotIn("ONEMIND_BACKUPS_ENABLED", self.etc("gateway.env"))
        self.assertIn("backups not set up:", self.out.getvalue())

    def test_the_agent_paths_follow_agent_json(self):
        # ONEMIND_BACKUPS_AGENT_PATHS tells the gateway which folders the agent really copies; it follows an
        # agent.json an owner extended and is never duplicated.
        st = self.first_boot()
        line = "ONEMIND_BACKUPS_AGENT_PATHS=" + ",".join(fb.backup_system_paths(self.p)) + "\n"
        self.assertIn(line, self.etc("gateway.env"))
        self.assertIn(line, fb.gateway_env(self.p, st, MESH_IP))
        conf = json.load(open(self.p.backup_conf))
        conf["units"]["system"]["paths"].append("/data/extra")
        open(self.p.backup_conf, "w").write(json.dumps(conf))
        fb.apply(self.p)
        fb.apply(self.p)
        env = self.etc("gateway.env")
        self.assertEqual(env.count("ONEMIND_BACKUPS_AGENT_PATHS="), 1)
        self.assertIn(line.rstrip("\n") + ",/data/extra\n", env)

    def test_workers_get_no_backup_files(self):
        fb.ensure_backup(self.p, {"role": "worker", "node_id": "abc"})
        self.assertFalse(os.path.exists(self.p.backup))

    def test_old_box_keeps_its_units_and_gets_a_note(self):
        os.makedirs(os.path.dirname(self.p.state))
        open(self.p.state, "w").write(json.dumps({"schema": fb.SCHEMA, "role": "leaf", "node_id": "abc"}))
        fb.apply(self.p)
        self.assertIn("set up before the mesh", self.console())
        self.assertIn("reinstall", self.console())
        self.assertEqual(self.started[-1], ("start", "--no-block", "onemind-nats.service", "onemindd.service"))
        self.assertEqual(fb.mesh(self.p), 0)                 # an old hub is not touched either


class HeadscaleReachModes(unittest.TestCase):
    """dive-mesh R1, R2 and M-1: a Headscale config that starts in every reach mode (lan, relay, direct)."""

    SUFFIX = "server_url cannot be part of base_domain in a way that could make the DERP and headscale server unreachable"
    SAME = "server_url cannot use the same domain as base_domain in a way that could make the DERP and headscale server unreachable"

    def test_mirror_agrees_with_headscales_own_cases(self):
        # TestSafeServerURL in hscontrol/types/config_test.go at v0.29.8, case for case.
        cases = [("https://example.com", "example.org", None),
                 ("https://headscale.com", "headscale.com", self.SAME),
                 ("https://headscale.com", "clients.headscale.com", None),
                 ("https://headscale.com", "clients.subdomain.headscale.com", None),
                 ("https://headscale.kristoffer.com", "mybase", None),
                 ("https://server.headscale.com", "headscale.com", self.SUFFIX),
                 ("https://server.subdomain.headscale.com", "headscale.com", self.SUFFIX)]
        for url, base, want in cases:
            with self.subTest(url=url, base=base):
                self.assertEqual(fb.server_url_problem(url, base), want)

    def test_mirror_on_onemind_control_names(self):
        base = "onemind.internal"
        cases = [("https://control.onemind.internal:8444", None),     # today: passes only through the port quirk
                 ("https://control.onemind.internal:443", None),      # an explicit port passes the same way (option c)
                 ("https://control.onemind.internal", self.SUFFIX),   # control on :443 behind the edge: refused
                 ("https://onemind.internal", self.SAME),
                 ("https://onemind.internal:8444", self.SAME),        # Hostname() drops the port for this check
                 ("https://control.onemind-box.internal", None),      # option a: control name outside base_domain
                 ("https://[fd00::1]:8444", None)]
        for url, want in cases:
            with self.subTest(url=url):
                self.assertEqual(fb.server_url_problem(url, base), want)
        # option b: base_domain mesh.onemind.internal keeps control.onemind.internal outside MagicDNS
        self.assertIsNone(fb.server_url_problem("https://control.onemind.internal", "mesh.onemind.internal"))

    def test_today_control_url_is_safe(self):
        self.assertIsNone(fb.server_url_problem(fb.CONTROL_URL))

    def test_unsafe_control_url_is_refused_when_rendering(self):
        with self.assertRaises(fb.UnsafeControlURL) as cm:
            fb.headscale_config(LAN, "lan", control_url="https://control.onemind.internal")
        self.assertIn("server_url cannot be part of base_domain", str(cm.exception))
        self.assertIn("founder call", str(cm.exception))

    @unittest.expectedFailure
    def test_control_on_443_without_a_port(self):
        """Expected to fail until Zeus picks dive-mesh R1 option a, b or c (open founder call 2 in TASKS-I):
        with control behind the edge on :443 the URL has no port, the control name sits inside the MagicDNS domain
        and Headscale refuses to start. When the pick lands, this test passes and the marker comes off."""
        fb.headscale_config(LAN, "lan", control_url="https://control.onemind.internal")

    def derp(self, conf):
        import yaml
        doc = yaml.safe_load(conf)
        self.assertEqual(doc["derp"]["urls"], [])
        self.assertEqual(doc["derp"]["server"]["region_id"], 999)
        self.assertEqual(doc["server_url"], fb.CONTROL_URL)
        return doc["derp"]["server"].get("ipv4")

    def test_derp_address_per_reach_mode(self):
        self.assertEqual(self.derp(fb.headscale_config(LAN, "lan")), LAN)
        # relay: a LAN address would send a phone away from home to a private IP; the host name is used instead
        self.assertIsNone(self.derp(fb.headscale_config(LAN, "relay")))
        self.assertNotIn(LAN, fb.headscale_config(LAN, "relay"))
        self.assertEqual(self.derp(fb.headscale_config(LAN, "direct", "198.51.100.7")), "198.51.100.7")
        self.assertIsNone(self.derp(fb.headscale_config(LAN, "direct")))
        self.assertNotIn(LAN, fb.headscale_config(LAN, "direct"))

    def test_bad_reach_input_is_refused(self):
        for mode in ("hosted", "off", "", "LAN"):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                fb.headscale_config(LAN, mode)
        rfc1918 = [str(n[2]) for n in fb.LAN_V4]                  # one address from each private range
        self.assertEqual([n.prefixlen for n in fb.LAN_V4], [8, 12, 16])
        for public in (*rfc1918, "100.64.0.9", "127.0.0.1", "0.0.0.0", "not-an-ip"):
            with self.subTest(public=public), self.assertRaises(ValueError):
                fb.headscale_config(LAN, "direct", public)
        for lan in ("100.64.0.1", "127.0.0.1", "nope"):
            with self.subTest(lan=lan), self.assertRaises(ValueError):
                fb.headscale_config(lan, "lan")

    def test_extra_records(self):
        self.assertEqual(fb.mesh_extra_records(None), "[]\n")       # Headscale refuses a missing file
        recs = fb.mesh_extra_records(MESH_IP, ["photos", "files", "photos"])
        self.assertEqual(json.loads(recs), [
            {"name": "files.apps.onemind.internal", "type": "A", "value": MESH_IP},
            {"name": "hub.onemind.internal", "type": "A", "value": MESH_IP},
            {"name": "photos.apps.onemind.internal", "type": "A", "value": MESH_IP}])
        self.assertEqual(recs, fb.mesh_extra_records(MESH_IP, ["files", "photos"]))   # same bytes: same checksum
        with self.assertRaises(ValueError):
            fb.mesh_extra_records(LAN)                                  # only a mesh address
        for bad in ("Photos", "a.b", "-x", "x" * 64):
            with self.subTest(app=bad), self.assertRaises(ValueError):
                fb.mesh_extra_records(MESH_IP, [bad])

    def test_install_sh_writes_the_same_records_file(self):
        with open(os.path.join(ROOT, "deploy", "install.sh")) as file:
            installer = file.read()
        line = re.search(r"printf '(\[\\n  \{.*?)' \"\$HUB_MESH_IP\"", installer).group(1)
        rendered = subprocess.check_output(["bash", "-c", f"printf '{line}' {MESH_IP}"], text=True)
        self.assertEqual(rendered, fb.mesh_extra_records(MESH_IP))

    def test_install_sh_follows_the_same_reach_rules(self):
        with open(os.path.join(ROOT, "deploy", "install.sh")) as file:
            installer = file.read()
        for needle in ('lan) derp_ipv4="    ipv4: $LAN_ADDR"', 'direct) [ -z "$PUBLIC_ADDR" ] || derp_ipv4="    ipv4: $PUBLIC_ADDR"',
                       "  extra_records_path: $ETC/headscale/extra-records.json", "node:\n  ephemeral:\n    inactivity_timeout: 30m",
                       'case "$REACH" in lan|relay|direct) ;;'):
            self.assertIn(needle, installer)
        self.assertNotIn("ephemeral_node_inactivity_timeout", installer)
        self.assertNotIn("    ipv4: $LAN_ADDR\n  urls", installer)        # no unconditional LAN address any more


class FakeMesh:
    """Stands in for headscale, tailscale and `onemindd mesh wait-ip`; records every call."""

    def __init__(self, test, joined=False):
        self.t, self.calls, self.joined, self.users = test, [], joined, []

    def __call__(self, argv, env=None):
        self.calls.append(list(argv))
        ok = lambda out="": fb.subprocess.CompletedProcess(argv, 0, out, "")
        fail = lambda: fb.subprocess.CompletedProcess(argv, 1, "", "not yet")
        if argv[0] == fb.HEADSCALE:
            args = argv[3:]
            if args[:2] == ["users", "list"]:
                return ok(json.dumps(self.users))
            if args[:2] == ["users", "create"]:
                self.users.append({"id": 1, "name": args[2]})
                return ok("User created")
            if args[:2] == ["preauthkeys", "create"]:
                return ok(json.dumps({"key": PREAUTH, "reusable": False}))
            if args[:2] == ["apikeys", "create"]:
                return ok("Some banner\n" + APIKEY + "\n")
        if argv[0] == fb.TAILSCALE and argv[1] == "up":
            keyfile = argv[argv.index("--auth-key") + 1].removeprefix("file:")
            self.t.assertEqual(open(keyfile).read(), PREAUTH)
            self.t.assertEqual(stat.S_IMODE(os.stat(keyfile).st_mode), 0o600)
            self.joined = True
            return ok()
        if argv[:3] == [fb.ONEMINDD, "mesh", "wait-ip"]:
            return ok(MESH_IP + "\n") if self.joined else fail()
        raise AssertionError(f"unexpected command {argv}")

    def names(self):
        out = []
        for a in self.calls:
            if a[0] == fb.HEADSCALE:
                out.append("hs " + " ".join(a[3:5]))
            elif a[0] == fb.TAILSCALE:
                out.append("tailscale " + a[1])
            else:
                out.append("wait-ip " + a[-1])
        return out


@needs_core
class Mesh(Box):
    def setUp(self):
        super().setUp()
        self.put("boot/efi/onemind.conf", "role = hub\n")
        fb.apply(self.p)
        self.put("run/onemind-headscale/headscale.sock", "")      # Headscale's socket is there
        self.put("etc/hosts", "127.0.0.1\tlocalhost\n")            # seeded by onemind-data-layout
        self.started.clear()
        self.fake = FakeMesh(self)
        pt = mock.patch.object(fb, "run_cmd", self.fake)
        pt.start(); self.addCleanup(pt.stop)
        open(self.p.console, "w").close()
        self.out.truncate(0)

    def test_mesh_steps_in_order(self):
        self.assertEqual(fb.mesh(self.p), 0)
        names = self.fake.names()
        self.assertEqual(names, ["hs users list", "wait-ip 5s", "hs users list", "hs users create",
                                 "hs users list", "hs preauthkeys create", "tailscale up", "wait-ip 60s",
                                 "hs apikeys create"])
        self.assertEqual(self.started[0], ("restart", "onemind-headscale.service"))
        self.assertIn(("start", "tailscaled.service"), self.started)
        self.assertEqual(self.started[-1], ("try-restart", "onemind-nats.service", "onemind-gateway.service"))
        up = next(a for a in self.fake.calls if a[0] == fb.TAILSCALE)
        for flag in ("--reset", "--login-server", "https://control.onemind.internal:8444", "--hostname", "hub",
                     "--accept-routes=false", "--accept-dns=false", "--ssh=false", "60s"):
            self.assertIn(flag, up)
        pk = next(a for a in self.fake.calls if a[3:5] == ["preauthkeys", "create"])
        self.assertIn("tag:onemind-hub,tag:onemind-k3s", pk)
        self.assertEqual(pk[pk.index("--expiration") + 1], "10m")
        self.assertEqual(pk[pk.index("--user") + 1], "1")
        self.assertFalse(os.path.exists(os.path.join(self.p.run, "hub-authkey")))   # the key file is gone
        # what it wrote
        self.assertEqual(self.read(self.p.hs_conf), fb.headscale_config(LAN))
        self.assertEqual(self.mode(self.p.hs_conf), 0o640)
        self.assertEqual(self.read(self.p.hs_records), fb.mesh_extra_records(MESH_IP))   # hub.onemind.internal
        self.assertEqual(self.mode(self.p.hs_records), 0o640)
        self.assertIn("127.0.0.1 control.onemind.internal join.onemind.internal", self.read(self.p.hosts))
        self.assertEqual(self.read(self.p.hs_key), APIKEY + "\n")
        self.assertEqual(self.mode(self.p.hs_key), 0o600)
        conf = self.etc("nats.conf")
        self.assertIn(f'listen: "{MESH_IP}:7422"', conf)
        self.assertIn("verify: true", conf)
        self.assertNotIn("password", conf)
        env = self.etc("gateway.env")
        self.assertIn(f"ONEMIND_MESH_HUB_IP={MESH_IP}\n", env)
        self.assertIn("ONEMIND_MESH_ENABLED=1\n", env)
        from cryptography import x509
        nats = x509.load_pem_x509_certificate(open(os.path.join(self.p.tls, "nats.crt"), "rb").read())
        ips = nats.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress)
        self.assertEqual([str(i) for i in ips], [MESH_IP])
        self.assertIn(f"mesh up: hub {MESH_IP} on the mesh", self.console())

    def test_no_secret_in_journal_or_console(self):
        fb.mesh(self.p)
        for where in (self.out.getvalue(), self.console()):
            self.assertNotIn(PREAUTH, where)
            self.assertNotIn(APIKEY, where)
            self.assertNotIn("hskey", where)

    def test_idempotent_every_boot(self):
        fb.mesh(self.p)
        files = {f: self.read(f) for f in (self.p.hs_conf, self.p.hs_records, self.p.hs_key, self.p.hosts,
                                           os.path.join(self.p.etc, "nats.conf"), os.path.join(self.p.etc, "gateway.env"))}
        self.fake.calls.clear(); self.started.clear()
        self.put("var/lib/tailscale/tailscaled.state", "{}")     # tailscaled remembers its login
        self.assertEqual(fb.mesh(self.p), 0)
        self.assertEqual(self.fake.names(), ["hs users list", "wait-ip 60s", "wait-ip 60s"])  # no new key, no API key
        self.assertEqual(self.started, [("start", "onemind-headscale.service"), ("start", "tailscaled.service")])
        self.assertEqual(files, {f: self.read(f) for f in files})

    def set_reach(self, **kw):
        st = json.load(open(self.p.state))
        st.update(kw)
        open(self.p.state, "w").write(json.dumps(st))

    def test_relay_mode_advertises_no_lan_address(self):
        self.set_reach(reach="relay")
        self.assertEqual(fb.mesh(self.p), 0)
        self.assertEqual(self.read(self.p.hs_conf), fb.headscale_config(LAN, "relay"))
        self.assertNotIn(f"ipv4: {LAN}", self.read(self.p.hs_conf))
        self.assertIn("reach mode relay", self.out.getvalue())

    def test_direct_mode_advertises_the_public_address(self):
        self.set_reach(reach="direct", public_addr="198.51.100.7")
        self.assertEqual(fb.mesh(self.p), 0)
        self.assertIn("    ipv4: 198.51.100.7\n", self.read(self.p.hs_conf))

    def test_reach_mode_without_a_coordinator_fails_clearly(self):
        self.set_reach(reach="hosted")
        self.assertEqual(fb.mesh(self.p), 1)
        self.assertIn("reach mode 'hosted' has no coordinator on the box", self.console())
        self.assertEqual(self.started, [])
        self.assertFalse(os.path.exists(self.p.hs_conf))

    def test_bad_public_address_fails_before_headscale_starts(self):
        self.set_reach(reach="direct", public_addr=str(fb.LAN_V4[2][9]))
        self.assertEqual(fb.mesh(self.p), 1)
        self.assertIn("Headscale config for reach mode direct", self.console())
        self.assertEqual(self.started, [])

    def test_mesh_keeps_the_operators_photos_settings(self):
        # The operator's Photos hard-off and library folder survive the mesh step's rewrite of gateway.env,
        # every boot, without duplicating them (or restarting the gateway again for nothing).
        env = os.path.join(self.p.etc, "gateway.env")
        with open(env, "a") as f:
            f.write("ONEMIND_PHOTOS_ENABLED=0\nONEMIND_PHOTOS_DIR=/data/elsewhere/photos\n")
        self.assertEqual(fb.mesh(self.p), 0)
        self.assertIn(f"ONEMIND_MESH_HUB_IP={MESH_IP}\n", self.etc("gateway.env"))
        self.started.clear()
        self.assertEqual(fb.mesh(self.p), 0)
        got = self.etc("gateway.env")
        for line in ("ONEMIND_PHOTOS_ENABLED=0\n", "ONEMIND_PHOTOS_DIR=/data/elsewhere/photos\n"):
            self.assertEqual(got.count(line), 1, got)
        self.assertNotIn(("try-restart", "onemind-gateway.service"), self.started)
        self.assertEqual(got.count("ONEMIND_BACKUPS_ENABLED=1"), 1)

    def test_headscale_down_fails_clearly_and_mints_nothing(self):
        os.remove(self.p.hs_sock)
        self.assertEqual(fb.mesh(self.p), 1)
        self.assertIn("mesh setup failed: Headscale did not start", self.console())
        self.assertNotIn("hs preauthkeys create", self.fake.names())
        self.assertNotIn("ONEMIND_MESH_", self.etc("gateway.env"))

    def test_lan_address_without_a_router(self):
        # QEMU's restrict=on network (and an offline LAN) leases an address with no default route.
        out = ("2: enp0s1    inet " + LAN + "/24 metric 1024 brd 192.0.2.255 scope global dynamic enp0s1\\\n"
               "3: tailscale0    inet 100.64.0.1/32 scope global tailscale0\\\n"
               "4: flannel.1    inet 198.51.100.0/32 scope global flannel.1\\\n"
               "5: cni0    inet 198.51.100.1/24 brd 198.51.100.255 scope global cni0\\\n")
        self.assertEqual(fb.only_lan_addr(out), LAN)
        two = out + "6: enp0s2    inet 203.0.113.5/24 scope global enp0s2\\\n"
        self.assertIsNone(fb.only_lan_addr(two))           # two LANs: no guessing
        self.assertIsNone(fb.only_lan_addr(""))

    def test_waits_for_a_late_ipv4_lease(self):
        os.remove(self.p.lan_file)                         # first boot ran before the DHCPv4 lease
        answers = [None, None, LAN]
        with mock.patch.object(fb, "lan_addr", lambda: answers.pop(0)):
            self.assertEqual(fb.mesh(self.p, sleep=lambda s: None), 0)
        self.assertEqual(self.read(self.p.lan_file), LAN + "\n")
        self.assertIn("mesh up", self.console())

    def test_no_ipv4_route_fails_clearly_and_starts_nothing(self):
        os.remove(self.p.lan_file)
        naps = []
        with mock.patch.object(fb, "lan_addr", lambda: None):
            self.assertEqual(fb.mesh(self.p, sleep=naps.append), 1)
        self.assertEqual(len(naps), fb.LAN_WAIT_S)
        self.assertIn("no LAN IPv4 address in 60 s", self.console())
        self.assertEqual(self.started, [])
        self.assertEqual(self.fake.names(), [])

    def test_no_mesh_address_leaves_gateway_alone(self):
        class NeverUp(FakeMesh):
            def __call__(fake, argv, env=None):
                r = super().__call__(argv, env)
                fake.joined = False                        # tailscale up "worked", but no address comes
                return r
        with mock.patch.object(fb, "run_cmd", NeverUp(self)):
            self.assertEqual(fb.mesh(self.p), 1)
        self.assertIn("did not get a mesh address", self.console())
        self.assertNotIn("ONEMIND_MESH_", self.etc("gateway.env"))
        self.assertNotIn("leafnodes", self.etc("nats.conf"))


class Node(Box):
    def test_worker_configure(self):
        self.put("boot/efi/onemind.conf", f"role = worker\njoin_code = {JOIN}\nhub_addr = {LAN}\n")
        fb.apply(self.p)
        self.assertEqual(self.read(self.p.join_code), JOIN + "\n")
        self.assertEqual(self.mode(self.p.join_code), 0o600)
        self.assertEqual(self.mode(self.p.secrets), 0o700)
        self.assertEqual(self.mode(self.p.etc), 0o711)
        st = json.load(open(self.p.state))
        self.assertEqual((st["hub"], st["hub_addr"], st["mesh"]), ("https://home-box.local", LAN, 1))
        # tailscaled's CA file and the fabric installer's identity dir are one place
        self.assertTrue(os.path.islink(self.p.identity))
        self.assertEqual(os.readlink(self.p.identity), os.path.join("etc", "identity"))
        env = self.etc("onemindd.env")
        self.assertIn("ONEMIND_NODE_ROLE=node", env)
        self.assertNotIn("@", env)
        for f in ("nats.conf", "gateway.env"):
            self.assertFalse(os.path.exists(os.path.join(self.p.etc, f)))
        self.assertNotIn("OWNER TOKEN", self.console())
        self.assertNotIn(JOIN, self.console() + self.out.getvalue())
        self.assertEqual(self.started[-1], ("start", "--no-block", "tailscaled.service", "onemind-nats-leaf.service",
                                            "onemindd.service", "onemind-fabric-join.service"))

    def test_leaf_has_no_hub_nats(self):
        self.put("boot/efi/onemind.conf", f"role = leaf\njoin_code = {LEAF_JOIN}\n")
        fb.apply(self.p)
        self.assertNotIn("onemind-nats.service", self.started[-1])
        self.assertIn("onemind-nats-leaf.service", self.started[-1])
        self.assertNotIn("hub_addr", json.load(open(self.p.state)))

    def test_bad_code_writes_nothing_and_starts_wizard(self):
        for conf in ("role = worker\n", f"role = worker\njoin_code = {JOIN[:-3]}%ZZ\n",
                     f"role = worker\njoin_token = {'a' * 64}\n"):
            self.put("boot/efi/onemind.conf", conf)
            fb.apply(self.p)
            self.assertIn("invalid settings", self.console())
            self.assertFalse(os.path.exists(self.p.etc))
            self.assertFalse(os.path.exists(self.p.join_code))

    def configured(self, addr=True):
        self.put("boot/efi/onemind.conf", f"role = worker\njoin_code = {JOIN}\n" + (f"hub_addr = {LAN}\n" if addr else ""))
        fb.apply(self.p)
        open(self.p.console, "w").close()
        self.out.truncate(0)

    def test_join_runs_the_cli_and_removes_the_code(self):
        self.configured()
        seen = []

        def fake(argv, env, on_line):
            seen.append((argv, env))
            on_line("Code        K7-42   <- check this matches the card on your phone")
            return 0
        with mock.patch.object(fb, "run_stream", fake):
            self.assertEqual(fb.join(self.p), 0)
        argv, env = seen[0]
        # The code is read from its 0600 file, never passed where the process list shows it.
        self.assertEqual(argv[:5], [fb.ONEMIND_CLI, "fabric", "join", "--code-file", self.p.join_code])
        self.assertNotIn(JOIN, " ".join(argv))
        self.assertEqual(argv[argv.index("--hub-addr") + 1], LAN)
        self.assertEqual(argv[argv.index("--timeout") + 1], "20m")
        self.assertEqual(env["ONEMIND_ETC_DIR"], self.p.etc)
        self.assertFalse(os.path.exists(self.p.join_code))
        self.assertIn("K7-42", self.console())                      # the match code the owner compares
        self.assertIn("joined the hub", self.console())
        self.assertNotIn(JOIN, self.console() + self.out.getvalue())

    def test_join_failure_keeps_code_and_says_what_to_do(self):
        self.configured(addr=False)
        with mock.patch.object(fb, "run_stream", lambda argv, env, on_line: 1):
            self.assertEqual(fb.join(self.p), 1)
        self.assertTrue(os.path.exists(self.p.join_code))
        con = self.console()
        self.assertIn("did not finish", con)
        self.assertIn("onemind fabric ticket", con)
        self.assertIn("Approvals", con)

    def test_join_without_hub_addr_and_after_join(self):
        self.configured(addr=False)
        calls = []
        with mock.patch.object(fb, "run_stream", lambda argv, env, on_line: calls.append(argv) or 0):
            fb.join(self.p)
        self.assertNotIn("--hub-addr", calls[0])
        # once fabric.json exists, the join never runs again and a stale code is removed
        self.put("data/onemind/secrets/join-code", JOIN + "\n")
        self.put("data/onemind/etc/fabric.json", "{}")
        calls.clear()
        with mock.patch.object(fb, "run_stream", lambda argv, env, on_line: calls.append(argv) or 0):
            self.assertEqual(fb.join(self.p), 0)
        self.assertEqual(calls, [])
        self.assertFalse(os.path.exists(self.p.join_code))

    def joined(self):
        """A worker whose join finished: what `onemind fabric join` writes, plus data that must survive a rejoin."""
        self.configured()
        with mock.patch.object(fb, "run_stream", lambda argv, env, on_line: 0):
            fb.join(self.p)
        self.put("data/onemind/etc/fabric.json", '{"hub": "old"}')
        self.put("data/onemind/etc/identity/node.key", "OLD-KEY")
        self.put("data/onemind/etc/nats/leaf.conf", "old leaf")
        self.put("data/onemind/etc/nats-local/onemindd.nk", "old seed")
        self.put("var/lib/tailscale/tailscaled.state", "old mesh")
        self.put("data/onemind/files/notes.txt", "keep me")
        self.started.clear()
        open(self.p.console, "w").close()

    def test_rejoin_sets_the_last_join_aside_and_joins_again(self):
        # D-047, #2358: a worker whose hub was reinstalled joins the new hub without erasing.
        self.joined()
        new = JOIN.replace(CA_SHA, "cd" * 32)                       # the reinstalled hub has a new box CA
        code = self.put("run/new-code", new + "\n")
        self.assertEqual(fb.rejoin(self.p, code, "192.0.2.77", now=0), 0)
        left = os.path.join(self.p.data, "firstboot", "left", "19700101T000000Z")
        for name, text in (("fabric.json", '{"hub": "old"}'), ("identity/node.key", "OLD-KEY"),
                           ("nats/leaf.conf", "old leaf"), ("nats-local/onemindd.nk", "old seed")):
            self.assertEqual(self.read(os.path.join(left, name)), text, name)       # set aside, never deleted
            self.assertFalse(os.path.exists(os.path.join(self.p.etc, name.split("/")[0])), name)
        self.assertFalse(os.path.exists(self.p.ts_state))
        self.assertEqual(self.read(self.p.ts_state + ".left-19700101T000000Z"), "old mesh")
        self.assertEqual(self.read(os.path.join(self.p.files, "notes.txt")), "keep me")   # the owner's data stays
        self.assertEqual(self.read(self.p.join_code), new + "\n")
        self.assertEqual(self.mode(self.p.join_code), 0o600)
        st = json.load(open(self.p.state))
        self.assertEqual((st["role"], st["hub_addr"], st["rejoined"]), ("worker", "192.0.2.77", "19700101T000000Z"))
        stops = [a for a in self.started if a[0] == "stop"]
        self.assertEqual([a[1] for a in stops], list(fb.JOIN_UNITS_STOP))
        self.assertEqual(self.started[-1], ("start", "--no-block", "onemind-fabric-join.service"))
        self.assertIn("set aside", self.console())
        self.assertNotIn(new, self.console() + self.out.getvalue())          # the code is never shown
        # and the join service now runs the join again instead of saying "already joined"
        calls = []
        with mock.patch.object(fb, "run_stream", lambda argv, env, on_line: calls.append(argv) or 0):
            self.assertEqual(fb.join(self.p), 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][calls[0].index("--hub-addr") + 1], "192.0.2.77")

    def test_rejoin_refuses_and_changes_nothing(self):
        self.joined()
        before = sorted(os.listdir(self.p.etc))
        bad = self.put("run/bad", "not a code\n")
        leaf = self.put("run/leaf", JOIN.replace("role=worker", "role=leaf") + "\n")
        good = self.put("run/good", JOIN + "\n")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(fb.rejoin(self.p, bad), 1)
            self.assertEqual(fb.rejoin(self.p, leaf), 1)                   # worker <-> leaf is #2359, not a rejoin
            self.assertEqual(fb.rejoin(self.p, good, "not-an-ip"), 1)
            self.assertEqual(fb.rejoin(self.p, os.path.join(self.tmp.name, "missing")), 1)
        self.assertIn("nothing was changed", err.getvalue())
        self.assertEqual(sorted(os.listdir(self.p.etc)), before)
        self.assertTrue(os.path.exists(self.p.ts_state))
        self.assertEqual(self.started, [])
        self.assertNotIn(JOIN, err.getvalue())

    def test_only_a_worker_or_leaf_rejoins(self):
        code = self.put("run/code", JOIN + "\n")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(fb.rejoin(self.p, code), 2)                   # unassigned: join from the setup page
        self.assertIn("not set up", err.getvalue())
        self.put("data/onemind/firstboot/state.json", '{"role": "hub"}')
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(fb.rejoin(self.p, code), 2)
        self.assertIn("this box is hub", err.getvalue())
        self.assertEqual(self.started, [])

    def test_rejoin_from_the_command_line(self):
        self.joined()
        code = self.put("run/code", JOIN + "\n")
        with mock.patch.object(fb, "rejoin", return_value=0) as r:
            self.assertEqual(fb.main(["--root", self.tmp.name, "rejoin", "--code-file", code, "--hub-addr", " 192.0.2.5 "]), 0)
        self.assertEqual(r.call_args.args[1:], (code, "192.0.2.5"))

    def test_hub_has_nothing_to_join(self):
        self.assertEqual(fb.join(self.p), 0)


def in_process_helper(p):
    """The web part's helper client, wired to the root helper's own handle() (the same JSON both ways)."""
    return setup.Helper(call=lambda req: json.loads(json.dumps(setup_helper.handle(p, json.dumps(req).encode()))))


class SecretsOffSerial(Box):
    """rv7 OS-03: the owner token and the boot menu password reach the screen's terminals and /run only, never
    /dev/console or a serial port (cloud and hypervisor serial logs are stored), unless the machine booted with the
    onemind.secrets-serial system credential."""

    def test_screen_only_by_default(self):
        self.assertEqual(fb.secret_terminals(self.p), [os.path.join(self.p.dev, "tty0")])
        self.assertEqual(fb.show_secret(self.p, "S1"), 1)
        self.assertEqual((self.screen(), self.serial(), self.console()), ("S1\n", "", ""))

    def test_serial_only_with_the_credential(self):
        for word, serial in (("no\n", False), ("", False), ("yes\n", True), ("1", True)):
            self.put("run/credentials/@system/onemind.secrets-serial", word)
            got = fb.secret_terminals(self.p)
            self.assertEqual(os.path.join(self.p.dev, "ttyS0") in got, serial, word)
            self.assertIn(os.path.join(self.p.dev, "tty0"), got)
        self.assertEqual(fb.show_secret(self.p, "S2"), 2)
        self.assertEqual((self.screen(), self.serial(), self.console()), ("S2\n", "S2\n", ""))

    def test_credential_from_the_units_own_credentials_directory(self):
        """CI #1627 (smoke F1, cloud C1, installer I5: tokens_printed=0): first boot and the setup helper run with
        PrivateTmp=/ProtectHome=, and in such a mount namespace systemd hides /run/credentials/@system. The unit
        imports the credential (ImportCredential=) and the code reads it from $CREDENTIALS_DIRECTORY."""
        creds = os.path.join(self.tmp.name, "unit-creds")
        os.makedirs(creds)
        with open(os.path.join(creds, "onemind.secrets-serial"), "w") as f:
            f.write("yes")
        self.assertFalse(os.path.exists(self.p.secrets_serial))           # the system copy is not visible
        with mock.patch.dict(os.environ, {"CREDENTIALS_DIRECTORY": creds}):
            p = fb.Paths(self.tmp.name)
        self.assertTrue(fb.serials_opted_in(p))
        self.assertIn(os.path.join(p.dev, "ttyS0"), fb.secret_terminals(p))
        with open(os.path.join(creds, "onemind.secrets-serial"), "w") as f:
            f.write("no")
        self.assertFalse(fb.serials_opted_in(p))
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(fb.Paths(self.tmp.name).unit_secrets_serial, "")  # outside a unit: the system path only

    def test_sandboxed_units_import_the_credential(self):
        """Every unit that shows first-boot secrets and has a mount namespace imports the opt-in credential."""
        sysd = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system")
        for name in ("onemind-firstboot.service", "onemind-setup-helper@.service"):
            text = open(os.path.join(sysd, name)).read()
            dropin = os.path.join(sysd, name + ".d")
            for extra in sorted(os.listdir(dropin)) if os.path.isdir(dropin) else []:
                text += open(os.path.join(dropin, extra)).read()
            self.assertRegex(text, r"(?m)^(PrivateTmp|ProtectHome)=", name)      # the namespace that hides @system
            self.assertRegex(text, r"(?m)^ImportCredential=onemind\.secrets-serial$", name)

    def test_never_console_and_never_creates_a_file(self):
        self.put("sys/class/tty/console/active", "ttyS0 hvc0 ttyAMA0 console\n")   # no screen at all
        self.assertEqual(fb.secret_terminals(self.p), [])
        self.assertEqual(fb.show_secret(self.p, "S3"), 0)
        os.unlink(os.path.join(self.p.dev, "tty0"))
        self.put("sys/class/tty/console/active", "tty0 tty1\n")
        self.assertEqual(fb.show_secret(self.p, "S4"), 0)                    # tty0/tty1 missing: nothing written
        self.assertFalse(os.path.exists(os.path.join(self.p.dev, "tty0")))
        os.unlink(self.p.console_active)
        self.assertEqual(fb.secret_terminals(self.p), [])                     # unknown console: /run only
        self.assertEqual(self.console(), "")

    def test_boot_menu_password_on_the_screen_and_in_run_only(self):
        os.makedirs(self.p.esp_boot)
        self.put("boot/efi/onemind.conf", f"role = worker\njoin_code = {JOIN}\nhub_addr = {LAN}\n")
        fb.apply(self.p)
        pws = re.findall(r"ONEMIND BOOT MENU PASSWORD \(user onemind[^)]*\): (\S+)$", self.screen(), re.M)
        self.assertEqual(len(pws), 1)
        self.assertEqual(self.read(os.path.join(self.p.run, "boot-menu-password")), pws[0] + "\n")
        for where in (self.console(), self.serial(), self.out.getvalue()):
            self.assertNotIn(pws[0], where)
        self.assertIn("/run/onemind/boot-menu-password", self.console())
        self.assertNotIn("BOOT MENU PASSWORD", self.console())


    def test_only_the_test_machines_opt_in(self):
        # The QEMU harness opts its VMs in (CRITERIA-FIRSTBOOT.md section 34); nothing in the image may.
        arg = f"io.systemd.credential:{fb.SECRETS_SERIAL_CREDENTIAL}=yes"
        for f in ("run-tests.py", "cloudboot.py"):
            self.assertIn(arg, open(os.path.join(ROOT, "test", "qemu", f)).read(), f)
        self.assertIn("battery.SECRETS_SERIAL", open(os.path.join(ROOT, "test", "qemu", "installer.py")).read())
        for d, _, files in os.walk(os.path.join(ROOT, "os")):
            for f in files:
                if os.path.islink(os.path.join(d, f)):
                    continue
                with open(os.path.join(d, f), "rb") as fh:
                    body = fh.read()
                for setter in (f"io.systemd.credential:{fb.SECRETS_SERIAL_CREDENTIAL}".encode(),   # SMBIOS / fw_cfg
                               f"set_credential={fb.SECRETS_SERIAL_CREDENTIAL}".encode()):         # kernel command line
                    self.assertNotIn(setter, body, os.path.join(d, f))

class OwnerKeysValidate(unittest.TestCase):
    """Second review V-1612-1: the two owner-only keys of onemind.conf and the user-data."""

    def test_owner_token_sha256(self):
        h = "AB" * 32
        self.assertEqual(fb.validate(fb.parse_conf(f"role = hub\nowner_token_sha256 = {h}\n"))["owner_token_sha256"],
                         h.lower())
        self.assertEqual(fb.validate(fb.parse_userdata(f"#cloud-config\nonemind:\n  role: hub\n"
                                                       f"  owner_token_sha256: {h}\n"))["owner_token_sha256"], h.lower())
        for bad in ("abc", "g" * 64, h + "0", "sha256:" + h):
            with self.assertRaisesRegex(fb.ConfigError, "owner_token_sha256"):
                fb.validate({"role": "hub", "owner_token_sha256": bad})
        with self.assertRaisesRegex(fb.ConfigError, "for a hub"):
            fb.validate({"role": "worker", "join_code": JOIN, "owner_token_sha256": h})

    def test_secrets_serial(self):
        self.assertEqual(fb.validate({"role": "hub", "secrets_serial": "yes"})["secrets_serial"], "yes")
        self.assertNotIn("secrets_serial", fb.validate({"role": "hub", "secrets_serial": "no"}))
        self.assertNotIn("secrets_serial", fb.validate({"role": "hub"}))
        with self.assertRaisesRegex(fb.ConfigError, "secrets_serial"):
            fb.validate({"role": "hub", "secrets_serial": "maybe"})

    def test_wizard_form_cannot_set_them(self):
        self.assertNotIn("owner_token_sha256", fb.WIZARD_KEYS)
        self.assertNotIn("secrets_serial", fb.WIZARD_KEYS)
        self.assertIn("fb.WIZARD_KEYS", open(os.path.join(LIB, "onemind_setup.py")).read())
        self.assertNotIn("fb.KEYS", open(os.path.join(LIB, "onemind_setup.py")).read())

    def test_template_and_docs_explain_them(self):
        tmpl = open(os.path.join(ROOT, "os", "assemble", "onemind.conf.in")).read()
        doc = open(os.path.join(ROOT, "docs", "leap", "core", "IMAGES.md")).read()
        for key in ("owner_token_sha256", "secrets_serial"):
            self.assertIn(key, tmpl)
            self.assertIn(key, doc)
        self.assertIn("Proxmox", doc)


@needs_core
class HeadlessOwner(Box):
    """Second review V-1612-1: a hub set up from onemind.conf with no screen still hands its owner the token."""

    def test_owner_token_sha256_shows_no_secret(self):
        import hashlib
        tok = "c0ffee" * 10 + "abcd"
        h = hashlib.sha256(tok.encode()).hexdigest()
        self.put("boot/efi/onemind.conf", f"role = hub\nowner_token_sha256 = {h}\n")
        fb.apply(self.p)
        st = json.load(open(self.p.state))
        self.assertEqual(st["owner_token"], "owner_token_sha256")
        tokens = self.read(os.path.join(self.p.gateway, "tokens.yaml"))
        self.assertIn(f'"sha256:{h}": {{id: owner, kind: person, role: owner, retire_on_setup: true}}', tokens)
        self.assertEqual(tokens.count("sha256:"), 1)                      # no second, generated owner token
        self.assertNotIn("ONEMIND OWNER TOKEN", self.screen() + self.serial() + self.console())
        self.assertFalse(os.path.exists(os.path.join(self.p.run, "owner-token")))
        self.assertIn("owner_token_sha256", self.console())
        self.assertIn("box CA sha256", self.console())                    # the rest of the hub's lines still come

    def test_secrets_serial_in_onemind_conf_shows_the_token_on_serial(self):
        self.put("boot/efi/onemind.conf", "role = hub\nsecrets_serial = yes\n")
        fb.apply(self.p)
        toks = re.findall(r"ONEMIND OWNER TOKEN: ([0-9a-f]{64})$", self.serial(), re.M)
        self.assertEqual(len(toks), 1)
        self.assertIn(f"ONEMIND OWNER TOKEN: {toks[0]}", self.screen())
        self.assertNotIn(toks[0], self.console())                         # still never /dev/console
        self.assertNotIn(toks[0], self.out.getvalue())                    # nor the journal
        self.assertIn("screen and its serial console", self.console())

    def test_without_the_opt_in_serial_stays_clean(self):
        self.put("boot/efi/onemind.conf", "role = hub\nsecrets_serial = no\n")
        fb.apply(self.p)
        self.assertNotIn("OWNER TOKEN", self.serial() + self.console())
        self.assertIn("ONEMIND OWNER TOKEN", self.screen())

    def test_the_box_code_reaches_a_serial_console_only_with_the_same_opt_in(self):
        """#1724: a VM whose console is serial-only must still see the six-digit box code, under the same rule as
        the owner token: the owner's secrets_serial = yes (kept in state.json for later boots) or the credential."""
        ttys0 = os.path.join(self.p.dev, "ttyS0")
        self.assertEqual(fb.presence_serials(self.p), [])                  # not set up: nothing
        self.put("boot/efi/onemind.conf", "role = hub\nsecrets_serial = yes\n")
        fb.apply(self.p)
        self.assertEqual(fb.load_state(self.p)["secrets_serial"], "yes")
        self.assertEqual(fb.presence_serials(self.p), [ttys0])            # never the screen's tty0: it draws its own
        self.put("sys/class/tty/console/active", "tty0\n")                # no serial system console: nothing
        self.assertEqual(fb.presence_serials(self.p), [])

    def test_without_the_opt_in_the_box_code_stays_off_serial(self):
        self.put("boot/efi/onemind.conf", "role = hub\n")
        fb.apply(self.p)
        self.assertNotIn("secrets_serial", fb.load_state(self.p))
        self.assertEqual(fb.presence_serials(self.p), [])
        self.put("run/credentials/@system/onemind.secrets-serial", "yes\n")   # whoever runs the machine opts in
        self.assertEqual(fb.presence_serials(self.p), [os.path.join(self.p.dev, "ttyS0")])
        self.assertEqual(fb.write_terminals(fb.presence_serials(self.p), "ONEMIND BOX CODE: 123 456"), 1)
        self.assertEqual(self.serial(), "ONEMIND BOX CODE: 123 456\n")      # text mode reads its \r\n as \n
        self.assertNotIn("123 456", self.screen() + self.console())
        self.assertNotIn("123 456", self.out.getvalue())                  # never the journal


class Wizard(Box):
    def serve(self):
        setup.Wizard.helper = in_process_helper(self.p)
        setup.Wizard.done = threading.Event()
        srv = setup.ThreadingHTTPServer(("127.0.0.1", 0), setup.Wizard)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def test_form_asks_for_the_join_code(self):
        page = urllib.request.urlopen(self.serve() + "/").read().decode()
        self.assertIn('name="join_code"', page)
        self.assertIn('name="hub_addr"', page)
        self.assertIn("onemind fabric ticket", page)
        self.assertNotIn("join_token", page)

    def test_form_offers_start_or_join_and_picks_no_hub_in_advance(self):
        # D-047: the box comes up unassigned; "Start a new OneMind" makes the hub, "Join one" a worker or leaf.
        big = {"mem": 16 * 2 ** 30, "disk": 512 * 10 ** 9, "graphics": True, "screen": True}
        with mock.patch.object(setup, "hardware", lambda: big):
            page = urllib.request.urlopen(self.serve() + "/").read().decode()
        self.assertIn("Start a new OneMind", page)
        self.assertIn("Join one", page)
        self.assertEqual(page.count('<form method="post" action="/setup">'), 2)
        start, join = page.split('id="join-h"')
        self.assertIn('<input type="hidden" name="role" value="hub">', start)
        self.assertNotIn('name="join_code"', start)
        self.assertNotIn('value="hub"', join)                     # joining never makes a hub
        self.assertIn('name="role" value="worker" checked', join)
        self.assertIn('name="role" value="leaf"', join)
        self.assertIn('name="join_code"', join)
        self.assertNotIn('type="radio" name="role" value="hub"', page)

    @needs_core
    def test_wizard_configures_hub_and_shows_token_once(self):
        base = self.serve()
        self.assertIn("Set up this OneMind box", urllib.request.urlopen(base + "/").read().decode())
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/setup", data=b"role=worker&join_code=x")
        self.assertEqual(e.exception.code, 400)
        body = urllib.request.urlopen(base + "/setup", data=b"role=hub&name=Lab").read().decode()
        tok = re.search(r"<code>([0-9a-f]{64})</code>", body).group(1)
        self.assertIn(f"ONEMIND OWNER TOKEN: {tok}", self.screen())
        self.assertNotIn(tok, self.console() + self.serial())                     # never on a serial console (rv7 OS-03)
        self.assertFalse(os.path.exists(os.path.join(self.p.run, "owner-token")))   # shown once
        self.assertTrue(setup.Wizard.done.is_set())
        self.assertEqual(json.load(open(self.p.state))["source"], "wizard")
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/setup", data=b"role=hub")
        self.assertEqual(e.exception.code, 409)

    @needs_core
    def test_wizard_sets_up_backups_with_the_gateway_account_present(self):
        # The helper has no CAP_SETUID/CAP_SETGID (onemind-setup-helper@.service), so nothing in setup may
        # switch user: a wizard hub gets agent.json and a Photos folder the gateway owns.
        ids = (os.getuid(), os.getgid())
        real_run = subprocess.run

        def helper_run(argv, *a, **k):
            if argv and argv[0] in ("runuser", "su", "setpriv", "sudo"):
                raise subprocess.CalledProcessError(1, argv, b"", b"runuser: cannot set groups: Operation not permitted")
            return real_run(argv, *a, **k)

        with mock.patch.object(fb, "onemind_ids", lambda: ids), mock.patch.object(fb.subprocess, "run", helper_run):
            body = urllib.request.urlopen(self.serve() + "/setup", data=b"role=hub&name=Lab").read().decode()
        self.assertRegex(body, r"<code>[0-9a-f]{64}</code>")
        self.assertTrue(os.path.exists(self.p.backup_conf), self.out.getvalue())
        self.assertIn(f"ONEMIND_BACKUP_CONF={self.p.backup_conf}\n", self.etc("onemindd.env"))
        self.assertIn("ONEMIND_BACKUPS_ENABLED=1\n", self.etc("gateway.env"))
        st = os.lstat(self.p.photos)
        self.assertTrue(stat.S_ISDIR(st.st_mode))
        self.assertEqual((stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid), (0o700, *ids))
        self.assertNotIn("backups not set up", self.out.getvalue())

    def test_wizard_configures_a_worker_with_a_join_code(self):
        from urllib.parse import urlencode
        base = self.serve()
        body = urllib.request.urlopen(base + "/setup", data=urlencode(
            {"role": "worker", "join_code": JOIN, "hub_addr": LAN}).encode()).read().decode()
        self.assertIn("Approvals", body)
        self.assertEqual(self.read(self.p.join_code), JOIN + "\n")
        self.assertEqual(json.load(open(self.p.state))["hub_addr"], LAN)


class JoinSuggestsAJob(Box):
    """D-047 question 1: the box reads its own hardware and Join suggests worker or leaf (the owner can override)."""

    GIB, GB = 2 ** 30, 10 ** 9

    def test_hardware_reads_sysfs_and_memory_without_privileges(self):
        self.put("sys/class/drm/card0/dev", "226:0")
        self.put("sys/class/drm/card0-eDP-1/status", "disconnected\n")
        self.put("sys/class/drm/card0-HDMI-A-1/status", "connected\n")
        self.put("sys/class/drm/renderD128/dev", "226:128")
        hw = setup.hardware(self.p.root, phys_bytes=lambda: 8 * self.GIB)
        self.assertEqual((hw["mem"], hw["graphics"], hw["screen"]), (8 * self.GIB, True, True))
        self.assertGreater(hw["disk"], 0)

    def test_no_drm_means_unknown_and_no_screen_connected_means_none(self):
        hw = setup.hardware(self.p.root, phys_bytes=lambda: 2 * self.GIB)
        self.assertEqual((hw["graphics"], hw["screen"]), (None, None))
        self.put("sys/class/drm/card0-DP-1/status", "disconnected\n")
        hw = setup.hardware(self.p.root, phys_bytes=lambda: 2 * self.GIB)
        self.assertEqual((hw["graphics"], hw["screen"]), (False, False))

    def test_unreadable_memory_is_left_out(self):
        def boom():
            raise OSError("no sysinfo")
        self.assertIsNone(setup.hardware(self.p.root, phys_bytes=boom)["mem"])

    def test_suggestions(self):
        role, why = setup.suggest({"mem": 16 * self.GIB, "disk": 512 * self.GB, "graphics": True, "screen": False})
        self.assertEqual(role, "worker")
        self.assertIn("16 GiB memory, 512 GB disk, graphics, no screen", why)
        self.assertEqual(setup.suggest({"mem": 2 * self.GIB, "disk": 512 * self.GB})[0], "leaf")     # a small Pi
        self.assertEqual(setup.suggest({"mem": 16 * self.GIB, "disk": 32 * self.GB})[0], "leaf")     # a 32 GB SD card
        role, why = setup.suggest({"mem": None, "disk": None, "graphics": None, "screen": None})
        self.assertEqual(role, "worker")                                     # unknown: the default job, said plainly
        self.assertIn("could not be read", why)

    def test_the_join_form_preselects_the_suggestion_and_keeps_the_other(self):
        setup.Wizard.helper = in_process_helper(self.p)
        setup.Wizard.done = threading.Event()
        srv = setup.ThreadingHTTPServer(("127.0.0.1", 0), setup.Wizard)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        small = {"mem": 2 * self.GIB, "disk": 32 * self.GB, "graphics": False, "screen": False}
        with mock.patch.object(setup, "hardware", lambda: small):
            page = urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/").read().decode()
        join = page.split('id="join-h"')[1]
        self.assertIn('name="role" value="leaf" checked', join)
        self.assertIn('name="role" value="worker">', join)
        self.assertIn("Suggested from this box&#x27;s hardware: leaf (2 GiB memory, 32 GB disk", join)


class WizardLockdown(Box):
    """From a device on the LAN the wizard needs the one-time code; after setup it refuses the LAN."""

    def serve(self):
        setup.Wizard.helper = in_process_helper(self.p)
        setup.Wizard.done = threading.Event()
        srv = setup.ThreadingHTTPServer(("127.0.0.1", 0), setup.Wizard)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def lan(self):
        patcher = mock.patch.object(setup, "is_local", return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        setup.Wizard.gate = setup.Gate()
        return setup.Wizard.gate.new(in_process_helper(self.p).publish_code)

    def post(self, base, data):
        try:
            return urllib.request.urlopen(base + "/setup", data=data)
        except urllib.error.HTTPError as e:
            return e

    def test_lan_needs_the_code_and_the_screen_can_read_it(self):
        base = self.serve()
        code = self.lan()
        f = os.path.join(self.p.run, "setup-code")
        self.assertEqual(self.read(f).strip(), code)
        self.assertEqual(os.stat(f).st_mode & 0o777, 0o600)
        self.assertIn('name="code"', urllib.request.urlopen(base + "/").read().decode())
        self.assertEqual(self.post(base, b"role=hub&name=Lab").code, 403)
        wrong = "00000000" if code != "00000000" else "11111111"
        self.assertEqual(self.post(base, f"role=hub&name=Lab&code={wrong}".encode()).code, 403)
        self.assertFalse(os.path.exists(self.p.state))
        self.assertEqual(self.post(base, f"role=worker&code={code}".encode()).code, 400)  # code ok, form bad

    def test_wrong_codes_back_off_and_keep_the_code(self):
        base = self.serve()
        first = self.lan()
        self.assertEqual(len(first), setup.CODE_LEN)
        for _ in range(setup.MAX_WRONG):
            self.post(base, b"role=hub&code=x")
        f = os.path.join(self.p.run, "setup-code")
        self.assertEqual(self.read(f).strip(), first)      # not rotated: no fresh target for a guesser
        # locked out: even the right code is refused until the back-off ends
        self.assertEqual(self.post(base, f"role=worker&code={first}".encode()).code, 429)

    def test_gate_backoff_doubles_and_ends(self):
        now = [1000.0]
        g = setup.Gate(clock=lambda: now[0])
        g.new(in_process_helper(self.p).publish_code)
        right = g.code
        for _ in range(setup.MAX_WRONG):
            self.assertFalse(g.check("nope"))
        self.assertEqual(g.locked(), setup.LOCK_MIN_S)
        self.assertFalse(g.check(right))
        now[0] += setup.LOCK_MIN_S + 1
        for _ in range(setup.MAX_WRONG):
            self.assertFalse(g.check("nope"))
        self.assertEqual(g.locked(), setup.LOCK_MIN_S * 2)
        now[0] += setup.LOCK_MIN_S * 2 + 1
        self.assertTrue(g.check(right.lower()))            # owner can still get in after the wait

    def test_guess_rate_is_capped(self):
        now = [0.0]
        g = setup.Gate(clock=lambda: now[0])
        g.new(in_process_helper(self.p).publish_code)
        tries = 0
        for _ in range(100000):                            # a flood of guesses over one simulated hour
            now[0] += 3600 / 100000
            if g.locked() == 0:
                tries += 1
            g.check("AAAAAAAAAA")
        self.assertLess(tries, 50)   # unlimited would be 100000

    def test_lan_is_refused_after_the_owner_exists(self):
        base = self.serve()
        code = self.lan()
        self.put("data/onemind/firstboot/state.json", json.dumps({"role": "hub", "node_id": "n"}))
        self.assertEqual(self.post(base, f"role=hub&code={code}".encode()).code, 403)
        for path in ("/", "/healthz"):
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + path)
            self.assertEqual(e.exception.code, 403)

    def test_lan_cannot_probe_healthz_before_setup(self):
        base = self.serve()
        self.lan()
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/healthz")
        self.assertEqual(e.exception.code, 403)

    def test_the_box_itself_needs_no_code(self):
        base = self.serve()
        self.assertEqual(urllib.request.urlopen(base + "/healthz").read(), b"setup")
        self.assertNotIn('name="code"', urllib.request.urlopen(base + "/").read().decode())

    def test_is_local(self):
        for a in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            self.assertTrue(setup.is_local(a), a)
        for a in ("192.0.2.5", "fe80::1%eth0", "nonsense"):
            self.assertFalse(setup.is_local(a), a)


class WizardUnit(unittest.TestCase):
    UNIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "os", "rootfs", "layers",
                        "onemind", "usr", "lib", "systemd", "system", "onemind-setup.service")

    def test_directives(self):
        text = open(self.UNIT).read()
        for d in ("ProtectSystem=strict", "NoNewPrivileges=yes", "SystemCallFilter=@system-service",
                  "DynamicUser=yes", "MemoryDenyWriteExecute=yes",
                  "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX", "ProtectKernelLogs=yes"):
            self.assertIn(d, text)
        # #578: the web part holds no capability; the root helper (onemind-setup-helper@.service) holds the three
        self.assertRegex(text, r"(?m)^CapabilityBoundingSet=$")
        self.assertNotRegex(text, r"(?m)^[^#]*CAP_(CHOWN|DAC_OVERRIDE|FOWNER)")
        helper_unit = open(os.path.join(os.path.dirname(self.UNIT), "onemind-setup-helper@.service")).read()
        self.assertIn("CapabilityBoundingSet=CAP_CHOWN CAP_DAC_OVERRIDE CAP_FOWNER", helper_unit)

    @unittest.skipUnless(shutil.which("systemd-analyze"), "needs systemd-analyze")
    def test_security_score_is_under_5(self):
        # --threshold is on the 0..100 exposure scale: 49 = under 5.0 on the 0..10 scale of the table
        r = subprocess.run(["systemd-analyze", "security", "--offline=true", "--threshold=49",
                            "--no-pager", self.UNIT], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


FIRSTBOOT_SRC = os.path.join(LIB, "onemind_firstboot.py")


class NoSharedSecret(unittest.TestCase):
    """CORE-SEC-5 (#274): the first-boot code holds no shared NATS password, no passwordless user, no
    `nats_tls` switch and no all-interfaces client port, anywhere, not only in the confs it writes."""

    def test_source_has_none_of_the_old_nats_config(self):
        src = open(FIRSTBOOT_SRC).read()
        self.assertNotIn("def nats_conf", src)               # the old password writer
        for needle in ("nats_tls", "join_token", "0.0.0.0:4222", "0.0.0.0:7422", 'user: "node"',
                       "authorization {", "authorization{"):
            self.assertNotIn(needle, src, needle)
        self.assertNotRegex(src, r"nats://(gateway|onemindd|node):")   # no password in a URL

    @needs_core
    def test_conf_never_lists_a_user_or_a_password(self):
        for conf in (fb.hub_nats_conf(None), fb.hub_nats_conf(MESH_IP)):
            self.assertNotRegex(conf, r"(?mi)^\s*(users?|password|pass|token|authorization)\b")
            self.assertNotIn("0.0.0.0", conf)
        # the client port is the loopback one, and it is the only non-leaf listener
        self.assertRegex(fb.hub_nats_conf(MESH_IP), r"(?m)^listen: 127\.0\.0\.1:4222$")


@needs_core
class LegacyHubAfterUpdate(Box):
    """A hub that ran the pre-mesh first boot (state.json has no "mesh", its own nats.conf with the old
    config) must keep running after an image update: first boot leaves its files alone, starts the units
    it had, and `mesh` does not rewrite its NATS config (the reinstall note says how to move it)."""
    LEGACY_CONF = LEGACY = ("server_name: hub\nlisten: 0.0.0.0:4222\n"
                            'leafnodes { listen: 0.0.0.0:7422, authorization { user: "node", password: "x" } }\n')

    def test_old_hub_is_left_as_it_is(self):
        os.makedirs(self.p.etc)
        self.put("data/onemind/etc/nats.conf", self.LEGACY_CONF)
        os.makedirs(os.path.dirname(self.p.state), exist_ok=True)
        open(self.p.state, "w").write(json.dumps({"schema": fb.SCHEMA, "role": "hub", "node_id": "abc"}))
        self.assertEqual(fb.apply(self.p), 0)
        self.assertEqual(self.etc("nats.conf"), self.LEGACY_CONF)
        self.assertIn("reinstall", self.console())
        # Assert the four legacy units as a subset, so other hub units main adds later
        # (rescue console, host serve) do not break this test.
        started = self.started[-1]
        self.assertEqual(started[:2], ("start", "--no-block"))
        for unit in ("onemind-nats.service", "onemindd.service",
                     "onemind-gateway.service", "onemind-gateway-kube.service"):
            self.assertIn(unit, started)
        self.assertEqual(fb.mesh(self.p), 0)
        self.assertEqual(self.etc("nats.conf"), self.LEGACY_CONF)    # `mesh` is a no-op for it too


@needs_core
class HubAccounts(Box):
    """The hub's first boot makes the pieces the image battery relies on: real service keys that the
    accounts file names, and a nats.conf that nats-server itself accepts."""

    def test_accounts_file_has_service_keys_and_per_node_accounts_are_separate(self):
        from pathlib import Path

        from onemind_core import natsconf
        self.put("boot/efi/onemind.conf", "role = hub\nname = Home\n")
        fb.apply(self.p)
        acc = self.read(self.p.accounts)
        for name in ("gateway", "onemindd"):
            self.assertIn(self.read(os.path.join(self.p.nats_keys, f"{name}.pub")).strip(), acc)
        # #620: the observer's key is in the SYS account, never in the hub account
        obs = self.read(os.path.join(self.p.nats_keys, "observer.pub")).strip()
        self.assertIn(obs, acc)
        self.assertIn("system_account: SYS", acc)
        self.assertNotIn(obs, acc.split("  SYS: {")[0])
        # adding two node accounts gives each its own account (no shared node user)
        a, b = natsconf.new_user_key()[1], natsconf.new_user_key()[1]
        out = natsconf.render_accounts([natsconf.NodeAccount("n1", a), natsconf.NodeAccount("n2", b)],
                                       natsconf.load_service_keys(Path(self.p.nats_keys)))
        self.assertIn(a, out)
        self.assertIn(b, out)
        self.assertIn("NODE_n1", out)
        self.assertIn("NODE_n2", out)                          # one account per node
        self.assertNotIn("password", out)

    def test_a_hub_set_up_before_the_observer_gets_its_key_at_the_next_boot(self):
        # #620: a box updated through RAUC never ran the first-boot key step again
        self.put("boot/efi/onemind.conf", "role = hub\nname = Home\n")
        fb.apply(self.p)
        seed, pub = (os.path.join(self.p.nats_keys, f"observer.{x}") for x in ("nk", "pub"))
        os.remove(seed)
        os.remove(pub)
        fb.apply(self.p)                       # an ordinary later boot
        self.assertTrue(os.path.isfile(seed) and os.path.isfile(pub))
        kept = self.read(pub)
        fb.apply(self.p)                       # and a third boot keeps it
        self.assertEqual(self.read(pub), kept)

    @unittest.skipUnless(__import__("shutil").which("nats-server"), "needs nats-server")
    def test_nats_server_accepts_the_hub_conf(self):
        import subprocess
        self.put("boot/efi/onemind.conf", "role = hub\nname = Home\n")
        fb.apply(self.p)
        d = os.path.join(self.tmp.name, "natsrun")
        os.makedirs(d)
        open(os.path.join(d, "nats.conf"), "w").write(self.etc("nats.conf"))
        open(os.path.join(d, "nats-accounts.conf"), "w").write(self.read(self.p.accounts))
        r = subprocess.run(["nats-server", "-t", "-c", os.path.join(d, "nats.conf")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class ChownTreeRace(unittest.TestCase):
    """Issue #391 (cloud C4): a file that vanishes while the tree is re-owned must not fail first boot."""

    def test_vanished_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("a", "gone", "z"):
                open(os.path.join(d, n), "w").close()
            seen = []

            def chown(path, uid, gid):
                if os.path.basename(path) == "gone":
                    raise FileNotFoundError(path)
                seen.append(os.path.basename(path))

            with mock.patch.object(fb.os, "chown", chown):
                fb.chown_tree(d, (961, 961))
            self.assertEqual(sorted(seen), sorted([os.path.basename(d), "a", "z"]))

    def test_other_errors_still_fail(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(fb.os, "chown", side_effect=PermissionError("no")):
                with self.assertRaises(PermissionError):
                    fb.chown_tree(d, (961, 961))


if __name__ == "__main__":
    unittest.main()


class PimDavOwner(unittest.TestCase):
    """Gate review #1458: onemind-pim-dav's id comes from sysusers.d at image build time, so a new image may
    pick another id; Radicale's storage is then re-owned, the root last."""

    def tree(self, d):
        p = fb.Paths(d)
        os.makedirs(os.path.join(p.pim_dav, "collection-root", "owner", "calendar"))
        for n in ("collection-root/owner/calendar/event.ics", "collection-root/owner/.Radicale.props"):
            open(os.path.join(p.pim_dav, n), "w").close()
        return p

    def test_storage_written_under_an_old_id_is_re_owned_root_last(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.tree(d)
            seen = []
            new = (os.getuid() + 1, os.getgid() + 1)
            with mock.patch.object(fb, "user_ids", return_value=new), \
                 mock.patch.object(fb.os, "chown", lambda path, uid, gid, **kw: seen.append((os.path.relpath(path, p.pim_dav), uid, gid))):
                fb.ensure_pim_dav_root(p)
            self.assertEqual({n for n, *_ in seen}, {".", "collection-root", "collection-root/owner",
                                                     "collection-root/owner/calendar",
                                                     "collection-root/owner/calendar/event.ics",
                                                     "collection-root/owner/.Radicale.props"})
            self.assertTrue(all((uid, gid) == new for _, uid, gid in seen))
            self.assertEqual(seen[-1][0], ".")  # an interrupted pass leaves the root on the old id: retried next boot
            self.assertEqual(self.mode_of(p.pim_dav), 0o700)

    def test_storage_already_owned_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            p = self.tree(d)
            with mock.patch.object(fb, "user_ids", return_value=(os.getuid(), os.getgid())), \
                 mock.patch.object(fb.os, "chown") as chown:
                fb.ensure_pim_dav_root(p)
            chown.assert_not_called()

    def test_no_user_no_storage(self):
        with tempfile.TemporaryDirectory() as d:
            p = fb.Paths(d)
            with mock.patch.object(fb, "user_ids", return_value=None):
                fb.ensure_pim_dav_root(p)
            self.assertFalse(os.path.exists(p.pim_dav))

    @staticmethod
    def mode_of(path):
        return stat.S_IMODE(os.lstat(path).st_mode)


class KioskDefault(Box):
    """Founder decision 2026-11-28: a monitor on a fresh box shows the OneMind desktop (kiosk on), once, on an image
    that has the compositor; the owner's "off" sticks; a worker or leaf screen stays on the text screen."""

    def with_compositor(self):
        self.put(fb.KIOSK_COMPOSITOR.lstrip("/"), "")

    def test_fresh_screen_box_switches_kiosk_on_once_before_setup(self):
        self.with_compositor()
        fb.apply(self.p)                                     # not configured: waits for the wizard
        self.assertTrue(os.path.exists(self.p.kiosk_flag))
        self.assertTrue(os.path.exists(self.p.kiosk_marker))
        self.assertEqual(self.mode(self.p.kiosk_dir), 0o755)  # the kiosk user must see the flag
        self.assertIn(("start", "--no-block", "onemind-setup.service"), self.started)
        self.assertIn("kiosk on", self.console())
        os.unlink(self.p.kiosk_flag)                         # the owner turned it off (onemind kiosk disable)
        fb.apply(self.p)
        self.assertFalse(os.path.exists(self.p.kiosk_flag))  # first boot never turns it back on

    def test_an_image_without_the_compositor_keeps_the_text_screen(self):
        fb.apply(self.p)
        self.assertFalse(os.path.exists(self.p.kiosk_flag))
        self.assertFalse(os.path.exists(self.p.kiosk_marker))

    def test_a_box_set_up_before_keeps_its_screen(self):
        self.with_compositor()
        self.put("data/onemind/firstboot/state.json", json.dumps({"role": "worker", "node_id": "n1", "mesh": 1}))
        fb.apply(self.p)
        self.assertFalse(os.path.exists(self.p.kiosk_flag))
        self.assertFalse(os.path.exists(self.p.kiosk_marker))

    def test_kiosk_setting_is_on_or_off(self):
        self.assertEqual(fb.parse_conf("role = hub\nkiosk = off\n")["kiosk"], "off")
        self.assertEqual(fb.validate({"role": "hub", "kiosk": "Off"})["kiosk"], "off")
        self.assertEqual(fb.validate({"role": "hub", "kiosk": "yes"})["kiosk"], "on")
        self.assertEqual(fb.validate({"role": "hub", "kiosk": "False"})["kiosk"], "off")   # YAML `kiosk: false`
        self.assertNotIn("kiosk", fb.validate({"role": "hub"}))
        with self.assertRaises(fb.ConfigError):
            fb.validate({"role": "hub", "kiosk": "maybe"})

    def test_a_worker_screen_shows_the_text_screen(self):
        self.with_compositor()
        fb.apply(self.p)
        self.assertTrue(os.path.exists(self.p.kiosk_flag))
        fb.configure(self.p, fb.validate({"role": "worker", "join_code": JOIN, "kiosk": "on"}), "wizard")
        self.assertFalse(os.path.exists(self.p.kiosk_flag))
        self.assertEqual(json.load(open(self.p.state))["kiosk"], "off")

    @needs_core
    def test_a_hub_seed_with_kiosk_off_turns_it_off(self):
        self.with_compositor()
        self.put("boot/efi/onemind.conf", "role = hub\nkiosk = off\n")
        fb.apply(self.p)
        self.assertFalse(os.path.exists(self.p.kiosk_flag))
        self.assertTrue(os.path.exists(self.p.kiosk_marker))
        self.assertEqual(json.load(open(self.p.state))["kiosk"], "off")


class TrialBox(Box):
    """Lane L3: a box that first booted from a trial image (a VM download) is flagged, once, from the ESP's
    onemind.conf, its .applied copy or the kernel command line; the gateway is told where the flag is."""

    def flag(self):
        return json.load(open(self.p.trial_flag))

    def test_a_normal_box_is_not_a_trial_box(self):
        fb.apply(self.p)
        self.assertFalse(os.path.exists(self.p.trial_flag))
        self.assertNotIn("trial box", self.console())

    def test_trial_in_the_esp_conf_marks_the_box_before_the_wizard(self):
        self.put("boot/efi/onemind.conf", "# trial image\ntrial = yes\n")
        fb.apply(self.p)                                      # no role: waits for the wizard, but is marked
        self.assertEqual(self.flag()["schema"], fb.TRIAL_SCHEMA)
        self.assertEqual(self.flag()["source"], "esp")
        self.assertRegex(self.flag()["since"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(self.mode(self.p.trial_flag), 0o644)  # the gateway reads it
        self.assertIn(("start", "--no-block", "onemind-setup.service"), self.started)
        self.assertIn("trial box", self.console())

    def test_trial_off_or_missing_does_not_mark(self):
        for conf in ("trial = no\n", "role = hub\n", "trial =\n"):
            self.put("boot/efi/onemind.conf", conf)
            self.assertIsNone(fb.trial_source(self.p), conf)

    def test_the_kernel_command_line_marks_the_box(self):
        self.put("proc/cmdline", "BOOT_IMAGE=/vmlinuz root=LABEL=x quiet onemind.trial=1\n")
        fb.apply(self.p)
        self.assertEqual(self.flag()["source"], "cmdline")

    def test_a_look_alike_on_the_command_line_does_not(self):
        self.put("proc/cmdline", "quiet onemind.trial=10 xonemind.trial=1\n")
        self.assertIsNone(fb.trial_source(self.p))

    def test_the_applied_copy_still_marks_after_setup_renamed_it(self):
        self.put("boot/efi/onemind.conf.applied", "role = hub\ntrial = yes\n")
        self.assertEqual(fb.trial_source(self.p), "esp")

    def test_a_damaged_conf_never_marks_and_never_crashes(self):
        self.put("boot/efi/onemind.conf", "trial = yes\nbogus = 1\n")
        self.assertIsNone(fb.trial_source(self.p))
        self.put("boot/efi/onemind.conf", "no equals sign here\n")
        self.assertIsNone(fb.trial_source(self.p))

    def test_marked_once_the_first_date_stays(self):
        self.put("boot/efi/onemind.conf", "trial = yes\n")
        self.assertTrue(fb.mark_trial(self.p))
        first = self.read(self.p.trial_flag)
        self.assertFalse(fb.mark_trial(self.p))
        self.assertEqual(self.read(self.p.trial_flag), first)

    def test_a_configured_box_is_not_marked_later(self):
        # a box set up before trial images existed, then someone adds the line: apply() returns early
        self.put("data/onemind/firstboot/state.json", json.dumps({"role": "worker", "node_id": "n1", "mesh": 1}))
        self.put("boot/efi/onemind.conf", "trial = yes\n")
        fb.apply(self.p)
        self.assertFalse(os.path.exists(self.p.trial_flag))

    def test_a_factory_reset_marks_it_again_from_the_same_source(self):
        self.put("boot/efi/onemind.conf.applied", "role = hub\ntrial = yes\n")
        fb.apply(self.p)
        shutil.rmtree(os.path.join(self.tmp.name, "data"))     # what the reset wipes
        fb.apply(self.p)
        self.assertEqual(self.flag()["source"], "esp")

    def test_the_wizard_and_cli_keys_do_not_gain_trial(self):
        self.assertNotIn("trial", fb.KEYS)
        self.assertEqual(fb.validate(fb.parse_conf("role = hub\ntrial = yes\n")), {"role": "hub", "name": "OneMind"})
        self.assertEqual(fb.parse_userdata("#cloud-config\nonemind: {role: hub, trial: yes}\n")["trial"], "True")

    @needs_core
    def test_the_gateway_is_told_where_the_flag_is(self):
        self.put("boot/efi/onemind.conf", "role = hub\ntrial = yes\n")
        fb.apply(self.p)
        self.assertIn(f"ONEMIND_TRIAL_FILE={self.p.trial_flag}\n", self.etc("gateway.env"))


class TrialLightProfile(Box):
    """L5: a trial box starts light (heavy optional services off until the owner asks); a real box never does."""
    SYSTEM = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib", "systemd", "system")

    def light(self):
        return os.path.exists(self.p.trial_light)

    @needs_core  # a hub's first boot makes the box CA (onemind_core.ca, cryptography)
    def test_a_trial_box_runs_light_from_its_first_boot_and_says_so(self):
        self.put("boot/efi/onemind.conf", "role = hub\ntrial = yes\n")
        fb.apply(self.p)
        self.assertTrue(self.light())
        self.assertIn("runs light", self.console())
        self.assertIn(("start", "--no-block", *fb.ROLE_UNITS["hub"]), self.started)  # core, gateway, mesh still start

    @needs_core  # a hub's first boot makes the box CA (onemind_core.ca, cryptography)
    def test_a_trial_box_stays_light_on_later_boots(self):
        self.put("boot/efi/onemind.conf", "role = hub\ntrial = yes\n")
        fb.apply(self.p)
        os.unlink(self.p.trial_light)
        fb.apply(self.p)                                       # configured branch
        self.assertTrue(self.light())

    @needs_core  # a hub's first boot makes the box CA (onemind_core.ca, cryptography)
    def test_a_real_box_never_runs_light(self):
        self.put("boot/efi/onemind.conf", "role = hub\n")
        fb.apply(self.p)
        fb.apply(self.p)
        self.assertFalse(self.light())
        self.assertNotIn("runs light", self.console())

    @needs_core  # a hub's first boot makes the box CA (onemind_core.ca, cryptography)
    def test_trial_full_turns_everything_on_and_removes_the_light_file(self):
        self.put("boot/efi/onemind.conf", "role = hub\ntrial = yes\n")
        fb.apply(self.p)
        self.put("data/onemind/firstboot/trial-full", "")
        fb.apply(self.p)
        self.assertFalse(self.light())
        self.assertEqual(fb.trial_profile(self.p), "full")

    def test_a_stale_light_file_on_a_real_box_is_removed(self):
        self.put("data/onemind/firstboot/trial-light", "x")
        self.assertIsNone(fb.trial_profile(self.p))
        self.assertFalse(self.light())

    def test_an_unwritable_folder_never_blocks_boot(self):
        self.put("data/onemind/firstboot/trial.json", "{}")
        with mock.patch.object(fb, "write", side_effect=OSError("ro")):
            self.assertIsNone(fb.trial_profile(self.p))

    def test_every_light_unit_has_a_drop_in_that_tests_the_same_file(self):
        flag = "ConditionPathExists=!/data/onemind/firstboot/trial-light"
        self.assertTrue(fb.Paths("/").trial_light.endswith("data/onemind/firstboot/trial-light"))
        for unit in fb.TRIAL_LIGHT_UNITS:
            text = open(os.path.join(self.SYSTEM, f"{unit}.d", "20-onemind-trial-light.conf")).read()
            self.assertIn(flag, text, unit)
        for core in ("onemind-gateway.service", "onemind-nats.service", "onemindd.service", "onemind-mesh-setup.service"):
            self.assertNotIn(core, fb.TRIAL_LIGHT_UNITS)
            self.assertFalse(os.path.exists(os.path.join(self.SYSTEM, f"{core}.d", "20-onemind-trial-light.conf")), core)


class WizardOnTheBoxScreen(Box):
    """The box's own monitor opens the wizard on loopback: it gets the phone panel (address, QR, setup code) and the
    monitor question; the LAN never gets the code."""

    def serve(self, local=True):
        setup.Wizard.helper = in_process_helper(self.p)
        setup.Wizard.done = threading.Event()
        setup.Wizard.gate = setup.Gate()
        code = setup.Wizard.gate.new(in_process_helper(self.p).publish_code)
        if not local:
            patcher = mock.patch.object(setup, "is_local", return_value=False)
            patcher.start()
            self.addCleanup(patcher.stop)
        for pt in (mock.patch.object(setup, "lan_address", lambda: LAN),
                   mock.patch.object(setup.screen, "_run", recorded_qrencode),
                   mock.patch.object(setup.fb, "KIOSK_COMPOSITOR", self.put("usr/bin/cage", ""))):
            pt.start()
            self.addCleanup(pt.stop)
        srv = setup.ThreadingHTTPServer(("127.0.0.1", 0), setup.Wizard)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}", code

    def test_the_box_screen_shows_how_to_set_up_from_a_phone(self):
        base, code = self.serve()
        page = urllib.request.urlopen(base + "/").read().decode()
        self.assertIn(code, page)
        self.assertIn(f"http://{LAN}:8080/", page)
        self.assertIn("<svg", page)
        self.assertNotIn('name="code"', page)                # the box itself needs no code
        self.assertIn('name="kiosk" value="on" checked', page)

    def test_both_choices_ask_the_lan_for_the_setup_code_and_only_start_asks_about_the_monitor(self):
        base, code = self.serve(local=False)
        page = urllib.request.urlopen(base + "/").read().decode()
        start, join = page.split('id="join-h"')
        self.assertIn('name="code"', start)
        self.assertIn('name="code"', join)
        self.assertIn('name="kiosk"', start)
        self.assertNotIn('name="kiosk"', join)

    def test_the_lan_never_sees_the_code(self):
        base, code = self.serve(local=False)
        page = urllib.request.urlopen(base + "/").read().decode()
        self.assertNotIn(code, page)
        self.assertNotIn("<svg", page)
        self.assertIn('name="code"', page)
        try:
            urllib.request.urlopen(base + "/setup", data=b"role=hub&code=wrong")
        except urllib.error.HTTPError as e:
            self.assertNotIn(code, e.read().decode())

    def test_no_monitor_question_without_the_compositor(self):
        base, _ = self.serve()
        with mock.patch.object(setup.fb, "KIOSK_COMPOSITOR", os.path.join(self.tmp.name, "absent")):
            page = urllib.request.urlopen(base + "/").read().decode()
        self.assertNotIn('name="kiosk"', page)

    def test_qr_code_is_the_setup_address(self):
        with mock.patch.object(setup.screen, "_run", recorded_qrencode):
            svg = setup.qr_svg(f"http://{LAN}:8080/")
            n = len(setup.screen.qr_matrix(f"http://{LAN}:8080/"))
            self.assertIn(f'viewBox="0 0 {n + 4} {n + 4}"', svg)
            self.assertEqual(svg.count("<rect ") - 1, sum(map(sum, setup.screen.qr_matrix(f"http://{LAN}:8080/"))))

    def test_no_qrencode_means_no_qr_and_the_address_as_text(self):
        def missing(argv, **kw):
            raise FileNotFoundError(argv[0])
        with mock.patch.object(setup.screen, "_run", missing):
            self.assertEqual(setup.qr_svg(f"http://{LAN}:8080/"), "")
            panel = setup.phone_panel("", LAN, "box")
        self.assertNotIn("<svg", panel)
        self.assertIn(f"<code>http://{LAN}:8080/</code>", panel)

    @needs_core
    def test_the_box_screen_continues_to_the_desktop_and_keeps_the_token_on_screen(self):
        base, _ = self.serve()
        body = urllib.request.urlopen(base + "/setup", data=b"role=hub&name=Lab&kiosk=on").read().decode()
        self.assertRegex(body, r"<code>[0-9a-f]{64}</code>")
        self.assertIn("Continue to the OneMind desktop", body)
        self.assertIn('location.replace("/"+location.search)', body)   # keeps the kiosk=1 marker
        self.assertIn("setTimeout(hide,120000)", body)                   # the token is hidden again, the page stays
        self.assertIn('id="copy"', body)
        self.assertNotIn("setTimeout(function(){location", body)   # never leaves the token page by itself
        self.assertTrue(os.path.exists(self.p.kiosk_flag))

    @needs_core
    def test_a_hub_set_up_with_the_text_screen(self):
        base, _ = self.serve()
        urllib.request.urlopen(base + "/setup", data=b"role=hub&name=Lab&kiosk=off").read()
        self.assertFalse(os.path.exists(self.p.kiosk_flag))
