# SPDX-License-Identifier: Apache-2.0
"""onemind-bar, between Debian's Waybar and OneMind's page: what it shows, what a press may do, and what is left of both when
the page, the browser or the gateway is gone. The gateway's side is tested in core/tests/test_screen_bar.py."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import signal
import socket
import struct
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "os/rootfs/layers/desktop-pc/usr/lib/onemind/onemind-bar"
STOP_WINDOW, CONTROLS_WINDOW = "chrome-localhost__desktop-stop-Default", "chrome-localhost__desktop-panel-Default"


def load(runtime):
    """The program as a module. Its line to the gateway is not opened here, so the library may be missing."""
    gone, client = types.ModuleType("websockets.exceptions"), types.ModuleType("websockets.sync.client")
    gone.WebSocketException = type("WebSocketException", (Exception,), {})
    client.connect = None
    fake = {"websockets": types.ModuleType("websockets"), "websockets.exceptions": gone,
            "websockets.sync": types.ModuleType("websockets.sync"), "websockets.sync.client": client}
    with patch.dict(sys.modules, fake), patch.dict(os.environ, {"XDG_RUNTIME_DIR": runtime}), patch.object(sys, "dont_write_bytecode", True), \
            patch.object(sys, "path", [str(FILE.parent), *sys.path]):
        loader = importlib.machinery.SourceFileLoader("onemind_bar", str(FILE))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader("onemind_bar", loader))
        loader.exec_module(module)
    return module


class FakeLine:
    def __init__(self, works=True):
        self.works, self.asked = works, []

    def ask(self, item, number):
        self.asked.append((item, number))
        return self.works


class Case(unittest.TestCase):
    def setUp(self):
        self.runtime = tempfile.TemporaryDirectory()
        self.addCleanup(self.runtime.cleanup)
        self.m = load(self.runtime.name)
        self.m.HERE.mkdir()
        (self.m.HERE / "style.css").write_text("")
        self.line = FakeLine()
        self.bar = self.m.Bar(self.line)
        self.signals, self.out, self.keys, self.real_way_out = [], [], [], self.m.way_out
        for name, value in (("way_out", lambda command: self.out.append(command[1:])),
                            ("wlrctl", lambda *words: self.keys.append(words) or True),
                            ("program_name", lambda app_id: {"foot": ("Terminal", "terminal")}.get(app_id, ("<b>Mine</b>", "")))):
            self.enterContext(patch.object(self.m, name, value))
        self.enterContext(patch.object(signal, "SIGRTMIN", getattr(signal, "SIGRTMIN", 34), create=True))   # a Mac has none
        # Waybar, as /proc shows it once it runs: it waits for every real-time signal.
        self.status = Path(self.runtime.name, "status")
        self.status.write_text("Name:\twaybar\nSigCgt:\tfffffffd80000a02\n")
        self.enterContext(patch.object(self.m, "WAYBAR", 4242))
        self.enterContext(patch.object(self.m, "Path", lambda path: self.status if path == "/proc/4242/status" else Path(path)))
        self.enterContext(patch.object(self.m.os, "kill", lambda pid, number: self.signals.append((pid, number))))
        # A way out has a thread of its own; here it runs at once.
        self.enterContext(patch.object(self.m.threading, "Thread", lambda target, args, daemon: types.SimpleNamespace(start=lambda: target(*args))))

    def said(self, name):
        found = json.loads((self.m.HERE / name).read_text())
        return found["text"], found["class"]

    def page(self, **items):
        self.bar.hear({"page": True, "words": {"look": "dark", "items": items}})
        self.bar.show()

    def windows(self, *names, front=None, title=""):
        self.bar.see([{"app_id": name, "title": title if name == front else "", "front": name == front} for name in names])


class Shows(Case):
    def test_what_the_page_says(self):
        self.page(**{"space": {"text": "Work"}, "app-notes": {}, "health": {"tone": "warn", "open": True}, "stop": {"text": "STOP 2"},
                     "notifications": {"text": "Thu, Dec 31 14:05", "count": "3"}, "app": {"text": "Notes", "picture": "notes"}})
        self.assertEqual(self.said("space"), ("Work", []))
        self.assertEqual(self.said("app"), ("Notes", ["tile", "i-notes"]))
        self.assertEqual(self.said("notes"), (" ", []))
        self.assertEqual(self.said("health"), (" ", ["open", "warn"]))
        self.assertEqual(self.said("stop")[0], "STOP   2")
        self.assertEqual(self.said("count"), ("3", []))
        self.assertRegex(self.said("clock")[0], r"^[A-Z][a-z]{2}, [A-Z][a-z]{2} \d{1,2} \d\d:\d\d$")   # this person's 24 hours
        self.assertIn("onemind-dark.css", (self.m.HERE / "style.css").read_text())

    def test_nothing_of_the_page_stays_when_it_is_gone(self):
        self.page(space={"text": "Private plan"}, app={"text": "Letter to Ada"}, notifications={"text": "Thu, Dec 31 2:05 PM", "count": "9"}, health={"tone": "ok"})
        self.bar.hear({"page": False, "words": None})
        self.bar.show()
        self.assertEqual({name: self.said(name)[0] for name in ("space", "app", "notes", "stop", "count")},
                         {"space": "OneMind", "app": "", "notes": "", "stop": "STOP", "count": ""})
        self.assertEqual(self.said("health"), (" ", ["unknown"]))
        self.assertRegex(self.said("clock")[0], r"[AP]M$")          # the minute goes on: it is the box's own
        kept = "".join(p.read_text() for p in self.m.HERE.iterdir())
        for private in ("Private plan", "Ada", "9"):
            self.assertNotIn(f'"{private}', kept)

    def test_the_program_in_front_also_under_a_panel(self):
        self.page(app={"text": "Notes", "picture": "notes"})
        front = next(iter(self.m.DASHBOARD_WINDOWS))
        self.windows("foot", front, front="foot")
        self.bar.show()
        self.assertEqual(self.said("app"), ("Terminal", ["tile", "i-terminal"]))
        self.windows("foot", front, front=front, title="about:blank#onemind-panel-L-000000000001")
        self.bar.show()
        self.assertEqual(self.said("app")[0], "Terminal")
        self.windows("foot", front, front=front, title="OneMind")
        self.bar.show()
        self.assertEqual(self.said("app")[0], "Notes")

    def test_waybar_is_told_once_for_each_change_with_the_signal_of_that_item(self):
        self.page(space={"text": "Work"})
        self.signals.clear()
        self.page(space={"text": "Work"})
        self.assertEqual(self.signals, [])
        self.page(space={"text": "Home"})
        self.assertEqual(self.signals, [(4242, signal.SIGRTMIN + 1)])
        conf = "\n".join(line for line in (ROOT / "os/rootfs/layers/desktop-pc/etc/xdg/waybar/onemind.conf").read_text().splitlines()
                         if not line.lstrip().startswith("//"))
        for item in json.loads(conf).values():
            if isinstance(item, dict) and "signal" in item:
                self.assertIn(f"/onemind-bar/{self.m.SIGNALS[item['signal'] - 1]} ", item["exec"])

    def test_a_waybar_that_only_starts_or_has_gone_gets_no_signal(self):
        """A real-time signal would end it before it waits for them. What the item says is in its file either way."""
        self.status.write_text("Name:\twaybar\nSigCgt:\t0000000000000000\n")
        self.page(space={"text": "Work"})
        self.status.unlink()
        self.page(space={"text": "Home"})
        self.assertEqual((self.signals, self.said("space")[0]), ([], "Home"))

    def test_the_onemind_item_shows_that_its_menu_is_open(self):
        self.page(onemind={"open": True})
        self.assertEqual(self.said("logo"), (" ", ["open"]))
        self.page(onemind={})
        self.assertEqual(self.said("logo"), (" ", []))


class Presses(Case):
    def test_a_press_is_one_question_to_the_page(self):
        self.page(app={"text": "Notes"})
        for number, item in enumerate(self.m.ITEMS, 1):
            self.bar.press(item)
            self.assertEqual(self.line.asked[-1], (item, number))
            self.bar.hear({"done": number})
        self.assertEqual((self.bar.waits, self.out, self.keys), ({}, [], []))

    def test_other_words_do_nothing(self):
        self.page()
        for word in ("approve", "stop-all", "password", "../stop", "", "STOP"):
            self.bar.press(word)
        self.assertEqual((self.line.asked, self.out, self.keys), ([], [], []))

    def test_without_a_page_stop_and_controls_have_their_own_window_and_the_rest_leads_to_onemind(self):
        for item in self.m.ITEMS:
            self.out.clear()
            self.bar.press(item)
            self.assertEqual(self.out, [["panel", item]] if item in ("stop", "controls") else [["dashboard"]], item)
        self.assertEqual(self.line.asked, [])

    def test_a_choice_in_a_panel_brings_onemind_to_the_front(self):
        self.page()
        self.bar.hear({"front": True})
        self.assertEqual((self.out, self.line.asked, self.bar.page), ([["dashboard"]], [], True))

    def test_a_page_that_goes_or_hangs_with_a_press_on_its_way_gives_one_way_out(self):
        self.page()
        self.bar.press("stop")
        self.bar.late()
        self.assertEqual(self.out, [])                          # not before its time
        with patch.object(self.m.time, "monotonic", return_value=self.bar.waits[1][1] + 0.01):
            self.bar.late()
            self.bar.late()
        self.assertEqual(self.out, [["panel", "stop"]])
        self.bar.hear({"done": 1})                              # an answer after that changes nothing
        self.bar.press("controls")
        self.bar.hear({"page": False, "words": None})
        self.bar.late()
        self.assertEqual(self.out, [["panel", "stop"], ["panel", "controls"]])

    def test_a_line_that_breaks_at_the_press_is_a_missing_page(self):
        self.page()
        self.line.works = False
        self.bar.press("stop")
        self.assertEqual((self.out, self.bar.waits), ([["panel", "stop"]], {}))

    def test_the_page_lets_a_press_go_before_the_bar_opens_its_own_window(self):
        bridge = (ROOT / "dashboard/src/shell/bar/StripBridge.tsx").read_text()
        fresh = int(bridge.split("const FRESH_MS = ")[1].split(";")[0]) / 1000
        self.assertGreaterEqual(self.m.ANSWER_S, fresh * 2)     # never two panels for one press
        self.assertEqual(set(self.m.ITEMS), set(json.loads("[" + bridge.split("const ITEMS = [")[1].split("]")[0].replace("'", '"') + "]")))

    def test_the_second_press_closes_onemind_s_own_window(self):
        self.windows("foot", STOP_WINDOW, front=STOP_WINDOW)
        self.bar.press("stop")
        self.assertEqual((self.keys, self.out), ([("toplevel", "close", f"app_id:{STOP_WINDOW}")], []))
        self.keys.clear()
        self.bar.press("controls")                              # another item: that one goes, this one comes
        self.assertEqual((self.keys, self.out), ([("toplevel", "close", f"app_id:{STOP_WINDOW}")], [["panel", "controls"]]))

    def test_the_item_of_a_program_opens_the_window_managers_own_menu(self):
        self.page()
        self.windows("foot", front="foot")
        self.bar.press("app")
        self.assertEqual((self.keys, self.line.asked), ([("keyboard", "type", " ", "modifiers", "CTRL,ALT")], []))

    def test_a_panel_over_the_program_goes_before_the_menu_of_the_program(self):
        self.page()
        front, menu = next(iter(self.m.DASHBOARD_WINDOWS)), ("keyboard", "type", " ", "modifiers", "CTRL,ALT")
        self.windows("foot", front="foot")
        self.windows("foot", front, front=front, title="OneMind panel")
        self.bar.press("app")
        self.assertEqual(self.keys, [("toplevel", "close", "title:OneMind panel")])      # not yet: the menu would be the panel's
        self.windows("foot", front="foot")
        self.windows("foot", front="foot")
        self.assertEqual(self.keys[1:], [menu])                  # once
        self.windows("foot", front, front=front, title="OneMind panel")
        self.bar.press("app")
        with patch.object(self.m.time, "monotonic", return_value=self.bar.menu_until + 0.01):
            self.windows("foot", front="foot")                   # much later: nobody waits for a menu now
        self.assertEqual(self.keys.count(menu), 1)

    def test_the_item_of_a_program_that_has_just_gone_does_nothing(self):
        self.page(space={"text": "Work"})
        self.bar.press("app")
        self.assertEqual((self.line.asked, self.out, self.keys), ([], [], []))

    def test_when_nothing_opens_the_person_is_told(self):
        way_out, ran = self.real_way_out, []

        def run(command, **_):
            ran.append(command)
            return types.SimpleNamespace(returncode=1)
        with patch.object(self.m.subprocess, "run", run):
            way_out([self.m.DESKTOP, "panel", "stop"])
        self.assertEqual([command[0] for command in ran], ["/usr/lib/onemind/onemind-desktop", "/usr/bin/notify-send"])
        self.assertIn("OneMind does not answer", ran[1])


class Wire(Case):
    def test_reads_the_windows_from_the_compositors_wire_also_in_pieces(self):
        def text(word):
            raw = word.encode() + b"\0"
            return struct.pack("=I", len(raw)) + raw + b"\0" * (-len(raw) % 4)

        def message(thing, code, body=b""):
            return struct.pack("=II", thing, (8 + len(body)) << 16 | code) + body
        path = str(Path(self.runtime.name) / "wayland-0")
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(path)
            server.listen(1)
            with patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0"}):
                windows = self.m.Windows()
            self.addCleanup(windows.wire.close)
            peer, _ = server.accept()
            with peer:
                self.assertEqual(peer.recv(64), message(1, 1, struct.pack("=I", 2)))
                peer.sendall(message(2, 0, struct.pack("=I", 7) + text(self.m.MANAGER) + struct.pack("=I", 3)))
                self.assertFalse(windows.read())
                self.assertEqual(peer.recv(256), message(2, 0, struct.pack("=I", 7) + text(self.m.MANAGER) + struct.pack("=II", 1, 3)))
                raw = (message(3, 0, struct.pack("=I", 0xFF000001)) + message(0xFF000001, 0, text("<i>é")) + message(0xFF000001, 1, text("foot"))
                       + message(0xFF000001, 4, struct.pack("=II", 4, 2)) + message(0xFF000001, 5))
                peer.sendall(raw[:37])
                self.assertFalse(windows.read())
                peer.sendall(raw[37:])
                self.assertTrue(windows.read())
                self.assertEqual(list(windows.windows.values()), [{"title": "<i>é", "app_id": "foot", "front": True}])
                peer.sendall(message(0xFF000001, 6))
                self.assertTrue(windows.read())
                self.assertEqual(windows.windows, {})
            with self.assertRaises(SystemExit):                 # the desktop ended, so does the helper
                windows.read()


if __name__ == "__main__":
    unittest.main()
