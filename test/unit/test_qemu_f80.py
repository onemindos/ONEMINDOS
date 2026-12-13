# SPDX-License-Identifier: Apache-2.0
"""F80's verdict logic (test/qemu/firstboot.py, CRITERIA-FIRSTBOOT.md section 54), fed canned guest output.

No VM: a fake guest answers the F80 probe from a small model of the box (which heads QEMU has plugged in, the lid,
the owner's pick), and a fake display bus records what the harness asks QEMU. These tests pin how each subcheck
(a)-(f) reads the facts, so a run on the R530 judges the box and not the harness.
"""
import contextlib, importlib.util, io, json, os, pathlib, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_firstboot():
    spec = importlib.util.spec_from_file_location("firstboot", os.path.join(ROOT, "test", "qemu", "firstboot.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fb = load_firstboot()
SRC = pathlib.Path(ROOT, "test", "qemu", "firstboot.py").read_text()


def head(name, enabled=True, x=0, y=0, width=1280):
    return {"name": name, "enabled": enabled, "position": {"x": x, "y": y},
            "modes": [{"width": width, "height": 800, "current": True}, {"width": 640, "height": 480, "current": False}]}


def look(heads, main=None, lid="b false", dash="4242"):
    return (f"OUT={json.dumps(heads)}\nMAIN={json.dumps(main) if main is not None else ''}\n"
            f"LID={lid}\nDASH={dash}\n")


class Box:
    """What the guest would print: the rule as the screen session applies it (onemind_display), in miniature."""

    def __init__(self, follow=True, put_code="200", dash="4242", lid_works=True):
        self.plugged, self.lid, self.pick = {"Virtual-1", "Virtual-2"}, False, None
        self.follow, self.put_code, self.dash, self.lid_works = follow, put_code, dash, lid_works
        self.commands = []

    def main(self):
        order = sorted(self.plugged)
        if self.pick in order:
            return self.pick
        return order[0] if order else None

    def run(self, cmd, timeout=None):
        self.commands.append(cmd)
        if "f80-lid.py" in cmd and "base64 -d >" in cmd:
            self.lid = self.lid_works
            return 0, "started"
        if "touch /run/f80-lid-open" in cmd:
            self.lid = False
            return 0, ""
        if "f80-pick.py" in cmd:
            name = re.search(r"' (\S+); rm", cmd).group(1)
            if self.put_code == "200":
                self.pick = None if name == "null" else name
            return 0, f"PICK={self.put_code}\n"
        if "touch /run/f80-lid-done" in cmd:
            return 0, ""
        main = self.main() if self.follow else "Virtual-1"
        heads, x = [], 0
        for name in [main] + sorted(self.plugged - {main}):
            if name in self.plugged:
                heads.append(head(name, x=x))
                x += 1280
        return 0, look(heads, {"connector": main, "id": main, "lid_closed": self.lid, "kiosk": False},
                       lid=f"b {'true' if self.lid else 'false'}", dash=self.dash)


class Bus:
    def __init__(self, box):
        self.box, self.calls = box, []

    def ui_info(self, n, w, h):
        self.calls.append((n, w, h))
        name = f"Virtual-{n + 1}"
        (self.box.plugged.add if w and h else self.box.plugged.discard)(name)


class Clock:
    """A fake clock for f80(): its waits end by the clock, not by the wall."""

    def __init__(self):
        self.now = 1000.0

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s


def run_f80(box, token="t" * 64):
    fb.RESULTS.clear()
    bus = Bus(box)
    clock = Clock()
    box.mark = lambda msg: None
    real_run = box.run

    def run(cmd, timeout=None):
        clock.now += 1          # every guest round trip takes a second
        return real_run(cmd, timeout)
    box.run = run
    with contextlib.redirect_stdout(io.StringIO()):
        orig, fb.time = fb.time, clock
        try:
            fb.f80(box, bus, token)
        finally:
            fb.time = orig
    (r,) = [x for x in fb.RESULTS if x["test"] == "F80"]
    return r, bus


class Look(unittest.TestCase):
    def test_reads_positions_current_mode_main_lid_and_pid(self):
        f = fb.f80_look(look([head("Virtual-1"), head("Virtual-2", x=1280)], {"connector": "Virtual-1", "kiosk": False},
                             lid="b true"))
        self.assertEqual(f["heads"], {"Virtual-1": (True, 0, 0, 1280), "Virtual-2": (True, 1280, 0, 1280)})
        self.assertEqual((f["main"]["connector"], f["lid"], f["dash"]), ("Virtual-1", "true", "4242"))

    def test_unreadable_values_are_no_facts(self):
        f = fb.f80_look("OUT=not json\nMAIN={broken\nLID=\nDASH=\n")
        self.assertEqual((f["heads"], f["main"], f["lid"], f["dash"]), ({}, {}, None, None))


class Judges(unittest.TestCase):
    def facts(self, heads, main, **kw):
        return fb.f80_look(look(heads, dict({"connector": main, "kiosk": False, "lid_closed": False}, **kw)))

    def test_a_first_boot_needs_both_on_the_main_at_0_0_and_the_other_to_its_right(self):
        good = self.facts([head("Virtual-1"), head("Virtual-2", x=1280)], "Virtual-1")
        self.assertTrue(fb.f80_first_boot(good))
        for heads, main in (([head("Virtual-1"), head("Virtual-2", x=1920)], "Virtual-1"),          # a gap
                            ([head("Virtual-1"), head("Virtual-2", enabled=False)], "Virtual-1"),     # second off
                            ([head("Virtual-1", x=1280), head("Virtual-2")], "Virtual-2"),          # wrong main
                            ([head("Virtual-1")], "Virtual-1")):                                      # one head only
            self.assertFalse(fb.f80_first_boot(self.facts(heads, main)), heads)
        self.assertFalse(fb.f80_first_boot(fb.f80_look(look([head("Virtual-1"), head("Virtual-2", x=1280)],
                                                            {"connector": "Virtual-1", "kiosk": True}))))

    def test_b_unplugged_main_moves_to_the_other(self):
        self.assertTrue(fb.f80_unplugged(self.facts([head("Virtual-2")], "Virtual-2")))
        self.assertTrue(fb.f80_unplugged(self.facts([head("Virtual-1", enabled=False, x=1280), head("Virtual-2")], "Virtual-2")))
        self.assertFalse(fb.f80_unplugged(self.facts([head("Virtual-1", x=1280), head("Virtual-2")], "Virtual-2")))
        self.assertFalse(fb.f80_unplugged(self.facts([head("Virtual-2", x=1280)], "Virtual-2")))

    def test_c_and_e_the_named_main_with_both_on(self):
        both = [head("Virtual-2"), head("Virtual-1", x=1280)]
        self.assertTrue(fb.f80_main_is("Virtual-2")(self.facts(both, "Virtual-2")))
        self.assertFalse(fb.f80_main_is("Virtual-1")(self.facts(both, "Virtual-1")))    # reported, but not at 0,0
        self.assertFalse(fb.f80_main_is("Virtual-2")(self.facts([head("Virtual-2")], "Virtual-2")))  # one head off

    def test_d_the_lid_needs_logind_and_main_json_and_turns_nothing_off(self):
        both = [head("Virtual-1"), head("Virtual-2", x=1280)]
        closed = fb.f80_look(look(both, {"connector": "Virtual-1", "lid_closed": True}, lid="b true"))
        self.assertTrue(fb.f80_lid(True)(closed))
        self.assertFalse(fb.f80_lid(True)(fb.f80_look(look(both, {"connector": "Virtual-1", "lid_closed": True}, lid="b false"))))
        self.assertFalse(fb.f80_lid(True)(fb.f80_look(look(both, {"connector": "Virtual-1", "lid_closed": False}, lid="b true"))))
        self.assertFalse(fb.f80_lid(True)(fb.f80_look(look(both[:1], {"connector": "Virtual-1", "lid_closed": True}, lid="b true"))))
        self.assertTrue(fb.f80_lid(False)(fb.f80_look(look(both, {"connector": "Virtual-1", "lid_closed": False}))))


class EndToEnd(unittest.TestCase):
    def test_a_box_that_follows_the_rule_passes_every_subcheck(self):
        r, bus = run_f80(Box())
        self.assertEqual(r["verdict"], "PASS", r["detail"])
        self.assertEqual(bus.calls, [(0, 0, 0), (0, 1920, 1080)])

    def test_a_box_that_never_moves_the_dashboard_fails_b(self):
        r, _ = run_f80(Box(follow=False))
        self.assertEqual(r["verdict"], "FAIL")
        self.assertIn("'b_unplug_main': False", r["detail"])

    def test_a_lid_logind_never_sees_fails_d(self):
        r, _ = run_f80(Box(lid_works=False))
        self.assertIn("'d_lid': False", r["detail"])
        self.assertEqual(r["verdict"], "FAIL")

    def test_a_refused_pick_fails_e(self):
        r, _ = run_f80(Box(put_code="422"))
        self.assertIn("'e_pick_Virtual-2': False", r["detail"])
        self.assertEqual(r["verdict"], "FAIL")

    def test_a_restarted_dashboard_fails_f(self):
        box = Box()
        real = box.run

        def run(cmd, timeout=None):
            if "f80-pick.py" in cmd:
                box.dash = "9999"   # the dashboard came back as a new process after the owner's pick
            return real(cmd, timeout)
        box.run = run
        r, _ = run_f80(box)
        self.assertIn("'f_same_dashboard': False", r["detail"])

    def test_the_token_reaches_only_the_pick_command(self):
        box = Box()
        run_f80(box, token="a" * 64)
        self.assertTrue(all("a" * 64 not in c for c in box.commands if "f80-pick.py" not in c))


class Wiring(unittest.TestCase):
    def test_qemu_gets_two_heads_and_the_private_bus(self):
        bus = fb.DisplayBus("/w")
        self.assertEqual(bus.qemu_args(), ("-display", "dbus,addr=unix:path=/w/f80.bus"))
        self.assertIn('"virtio-vga,max_outputs=2" if bus else "virtio-vga"', SRC)

    def test_set_ui_info_goes_to_the_named_head_on_the_private_bus(self):
        seen = []

        class P:
            returncode, stdout, stderr = 0, "()", ""
        orig = fb.subprocess.run
        fb.subprocess.run = lambda cmd, **kw: (seen.append((cmd, kw["env"]["DBUS_SESSION_BUS_ADDRESS"])), P())[1]
        try:
            fb.DisplayBus("/w").ui_info(0, 0, 0)
        finally:
            fb.subprocess.run = orig
        cmd, addr = seen[0]
        self.assertEqual(addr, "unix:path=/w/f80.bus")
        self.assertEqual(cmd[-7:], ["org.qemu.Display1.Console.SetUIInfo", "0", "0", "0", "0", "0", "0"])
        self.assertIn("/org/qemu/Display1/Console_0", cmd)

    def test_f80_runs_after_f68_on_the_same_boot_and_the_tools_image_has_what_it_needs(self):
        body = SRC[SRC.index("def desktop_firstboot"):]
        self.assertLess(body.index("f68(vm)"), body.index("f80(vm, bus"))
        self.assertLess(body.index("f80(vm, bus"), body.index("vm.poweroff()"))
        cf = pathlib.Path(ROOT, "os", "rootfs", "Containerfile").read_text()
        tools = cf[cf.index("FROM base AS tools"):]
        for pkg in ("qemu-system-modules-opengl", "dbus-daemon", "libglib2.0-bin"):
            self.assertIn(pkg, tools[:tools.index("rm -rf /var/lib/apt/lists")])


if __name__ == "__main__":
    unittest.main()
