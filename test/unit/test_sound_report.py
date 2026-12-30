# SPDX-License-Identifier: Apache-2.0
"""WO-91 point 6, the output only: what the screen session writes about its sound (onemind_sound.py). Stdlib only.

The pactl answers are invented. No sound server, card or microphone is asked."""
import hashlib, hmac, importlib.util, json, os, re, stat, subprocess, tempfile, unittest, unittest.mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LAYER = os.path.join(ROOT, "os", "rootfs", "layers", "onemind")
LIB = os.path.join(LAYER, "usr", "lib", "onemind")


def rd(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(LIB, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


snd = load("onemind_sound")
KEY = "a" * 32
LIVE = {"state": "live", "owner": True, "launch_generation": KEY}


def sink(name="alsa_output.fake", **kw):
    return {"name": name, "description": "Zeus's private headset", "flags": ["HARDWARE", "LATENCY"], "mute": False,
            "properties": {"device.api": "alsa", "device.serial": "SECRET-1"}, "active_port": "p1",
            "ports": [{"name": "p1", "type": "Speaker", "availability": "unknown"}],
            "volume": {"front-left": {"value_percent": "40%"}, "front-right": {"value_percent": "40%"}}, **kw}


class Describe(unittest.TestCase):
    def test_a_real_output_is_named_by_its_kind_only(self):
        self.assertEqual(snd.describe("alsa_output.fake", [sink("x"), sink()]),
                         {"state": "ready", "kind": "speakers", "level": 40, "muted": False})
        for port, kind in (("Headphones", "headphones"), ("Headset", "headphones"), ("HDMI", "monitor"), ("Line", "other"), (None, "other")):
            self.assertEqual(snd.describe("a", [sink("a", ports=[{"name": "p1", "type": port}])])["kind"], kind)
        self.assertEqual(snd.describe("a", [sink("a", properties={"device.api": "alsa:acp"})])["kind"], "speakers")
        self.assertEqual(snd.describe("a", [sink("a", properties={"device.api": "bluez5"}, ports=[])])["kind"], "bluetooth")

    def test_the_stream_sink_is_never_an_output(self):
        for name in ("onemind-stream-sink", "auto_null"):
            self.assertEqual(snd.describe(name, [sink(name)])["state"], "no_output")      # even with a hardware flag

    def test_hardware_needs_a_named_card_and_the_hardware_flag_alone_is_no_proof(self):
        for odd in (sink(flags=[]), sink(properties={}), sink(properties={"device.api": "other"}), sink(properties={"device.api": "alsa", "node.virtual": "true"})):
            self.assertEqual(snd.describe("alsa_output.fake", [odd]), {**snd.EMPTY, "state": "unconfirmed"})

    def test_unplugged(self):
        gone = sink(ports=[{"name": "p1", "type": "Headphones", "availability": "not available"}])
        for default, sinks in (("", []), ("alsa_output.fake", []), ("other", [sink()]), ("alsa_output.fake", [gone])):
            self.assertEqual(snd.describe(default, sinks), {**snd.EMPTY, "state": "no_output"})

    def test_answers_that_do_not_fit(self):
        for sinks in ({}, None, [1], [sink(), sink()], [sink(flags="HARDWARE")], [sink(properties=[])], [sink(mute="no")],
                      [sink(volume={})], [sink(volume={"l": {"value_percent": "4x%"}})], [sink(volume={"l": 1})], [sink(ports={})], [sink(ports=[1])]):
            self.assertEqual(snd.describe("alsa_output.fake", sinks), {**snd.EMPTY, "state": "unreadable"}, sinks)

    def test_channels_that_differ_have_no_one_level(self):
        self.assertIsNone(snd.describe("a", [sink("a", volume={"l": {"value_percent": "4%"}, "r": {"value_percent": "9%"}})])["level"])


class Report(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.run_dir, self.out = os.path.join(d.name, "run"), os.path.join(d.name, "sound.json")
        os.makedirs(os.path.join(self.run_dir, "pulse"))
        open(os.path.join(self.run_dir, "pulse", "native"), "w").close()
        self.asked, self.sinks = [], [sink()]
        self.r = snd.SoundReport({"XDG_RUNTIME_DIR": self.run_dir, "PULSE_SERVER": "tcp:elsewhere", "HOME": "/h"},
                                 out=self.out, run=self.pactl, boot_ms=lambda: 77)

    def pactl(self, argv, **kw):
        self.asked.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0, stdout=b"alsa_output.fake\n" if "get-default-sink" in argv else json.dumps(self.sinks).encode())

    def test_it_asks_for_outputs_only_on_this_sessions_own_socket(self):
        self.r.observe(LIVE)
        self.assertTrue(self.r.step())
        server = f"--server=unix:{self.run_dir}/pulse/native"
        self.assertEqual([a for a, _ in self.asked], [["/usr/bin/pactl", server, "get-default-sink"],
                                                      ["/usr/bin/pactl", server, "--format=json", "list", "sinks"]])
        for _, kw in self.asked:
            self.assertEqual(kw["env"], {"XDG_RUNTIME_DIR": self.run_dir, "LC_ALL": "C"})   # no PULSE_SERVER: never another machine
            self.assertLessEqual(kw["timeout"], 2)

    def test_the_file_is_signed_small_and_names_nobody(self):
        self.r.observe(LIVE)
        self.r.step()
        text = rd(self.out)
        doc = json.loads(text)
        self.assertEqual(json.loads(doc["report"]), {"version": 1, "boot_ms": 77, "state": "ready", "kind": "speakers", "level": 40, "muted": False})
        self.assertEqual(doc["mac"], hmac.new(KEY.encode(), snd.PURPOSE + doc["report"].encode(), hashlib.sha256).hexdigest())
        for private in (KEY, "Zeus", "SECRET", "alsa_output"):
            self.assertNotIn(private, text)
        self.assertEqual(stat.S_IMODE(os.stat(self.out).st_mode), 0o644)
        self.assertLess(len(text), 512)

    def test_no_live_seat_no_question_and_no_report(self):
        for seat in (None, {}, {"state": "locked", "launch_generation": KEY}, {"state": "live"}, {"state": "live", "launch_generation": "short"}):
            self.r.observe(LIVE)
            self.r.observe(seat)
            self.assertFalse(self.r.step())
        self.assertEqual(self.asked, [])
        self.assertFalse(os.path.exists(self.out))

    def test_a_seat_that_changes_while_it_looks_writes_nothing(self):
        self.r.observe(LIVE)
        self.r.run = lambda argv, **kw: (self.r.observe(None), self.pactl(argv, **kw))[1]
        self.assertFalse(self.r.step())
        self.assertFalse(os.path.exists(self.out))

    def test_no_sound_server_a_slow_one_and_a_broken_one(self):
        def state():
            self.r.step()
            return json.loads(json.loads(rd(self.out))["report"])["state"]
        self.r.observe(LIVE)
        for failure in (OSError(), subprocess.TimeoutExpired("pactl", 2)):
            self.r.run = unittest.mock.Mock(side_effect=failure)
            self.assertEqual(state(), "no_server")
        self.r.run = lambda argv, **kw: subprocess.CompletedProcess(argv, 1, stdout=b"")
        self.assertEqual(state(), "no_server")
        for noise in (b"{", b"\xff", b"[" * 100_000):
            self.r.run = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, stdout=noise if "list" in argv else b"a\n")
            self.assertEqual(state(), "unreadable")
        self.r.run = self.pactl
        self.assertEqual(state(), "ready")
        os.rename(os.path.join(self.run_dir, "pulse", "native"), os.path.join(self.run_dir, "pulse", "gone"))
        self.asked.clear()
        self.assertEqual((state(), self.asked), ("no_server", []))

    def test_a_link_in_its_place_is_never_followed(self):
        other = self.out + ".other"
        open(other, "w").close()
        os.symlink(other, self.out + ".tmp")
        self.r.observe(LIVE)
        self.assertFalse(self.r.step())
        self.assertEqual(os.path.getsize(other), 0)
        missing = snd.SoundReport({"XDG_RUNTIME_DIR": self.run_dir}, out="/nonexistent/sound.json", run=self.pactl)
        missing.observe(LIVE)
        self.assertFalse(missing.step())                    # no folder: none is made

    def test_the_loop_outlives_a_surprise_and_stops(self):
        self.r.step = unittest.mock.Mock(side_effect=[RuntimeError("x"), True, True, True])
        ticks = iter([False, False, True])
        self.r.stopped = unittest.mock.Mock(wait=lambda s: next(ticks))
        with unittest.mock.patch("sys.stderr"):
            self.r.follow()
        self.assertEqual(self.r.step.call_count, 2)


class Wiring(unittest.TestCase):
    def test_the_two_sides_mean_the_same_file_words_and_purpose(self):
        hub = rd(ROOT, "core/onemind_core/sound.py")
        self.assertIn("PURPOSE = b" + json.dumps(snd.PURPOSE.decode()), hub)
        for word in ("ready", "no_output", "unconfirmed", "no_server", "unreadable", *snd.KINDS):
            self.assertIn(f'"{word}"', hub)
        self.assertEqual(snd.OUT, "/run/onemind-display/sound.json")

    def test_the_gateway_may_read_that_one_file_and_nothing_else_there(self):
        profile = rd(LAYER, "etc/apparmor.d/onemind-gateway")
        rules = [line.strip() for line in profile.splitlines() if "/run/onemind-display" in line and not line.strip().startswith("#")]
        self.assertEqual(rules, ["/run/onemind-display/sound.json r,"])

    def test_the_program_can_only_look(self):
        source = rd(LIB, "onemind_sound.py")
        self.assertIsNone(re.search(r"set-|subscribe|sources|source-outputs|load-module|wpctl|pw-|shell=True", source))

    def test_the_desktop_session_feeds_it_the_seat_and_never_waits_for_it(self):
        disp = load("onemind_display")
        with tempfile.TemporaryDirectory(dir="/tmp") as run:
            open(os.path.join(run, "wayland-0"), "w").close()
            env = {"XDG_RUNTIME_DIR": run, "WAYLAND_DISPLAY": "wayland-0", "ONEMIND_DESKTOP_MODE": "desktop",
                   "ONEMIND_SCREEN_READY": os.path.join(run, "ready")}
            fake = unittest.mock.Mock()
            with unittest.mock.patch.object(disp, "native_lid_events", return_value=None), \
                    unittest.mock.patch.object(disp, "EndedSeatCover"), \
                    unittest.mock.patch.dict("sys.modules", onemind_sound=unittest.mock.Mock(SoundReport=fake),
                                             onemind_desktop_lifecycle=unittest.mock.MagicMock()):
                self.assertEqual(disp.session(env, serve=lambda **kw: kw["watch_seat"](LIVE)), 0)
            report = fake.return_value
            self.assertEqual([c[0] for c in report.method_calls], ["start", "observe", "stop"])
            report.observe.assert_called_once_with(LIVE)


if __name__ == "__main__":
    unittest.main()
