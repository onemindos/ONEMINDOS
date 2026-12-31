# SPDX-License-Identifier: Apache-2.0
"""F99's judges and measures (test/qemu/screenbar.py, CRITERIA-FIRSTBOOT.md section 78): each fault that F99 is there for makes
it fail, also the bar that stood on main before (the old strip, a missing item, a second bar, the loose button)."""
import copy
import importlib.util
import json
from pathlib import Path
import re
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("screenbar", ROOT / "test/qemu/screenbar.py")
sb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sb)
FB = types.SimpleNamespace(is_locked=lambda state: state == "locked")
WIDTH, HEIGHT, INK = 640, 100, (241, 244, 243)
DESK = [(10, 20, INK), (30, 70, INK), *((350 + 25 * i, 364 + 25 * i, INK) for i in range(5)), (480, 520, sb.STOP_RED), (540, 600, INK)]


def picture(bar=DESK, under=()):
    raw = bytearray(bytes((21, 27, 28)) * (WIDTH * HEIGHT))
    for blocks, rows in ((bar, range(8, 28)), (under, range(42, 62))):
        for a, b, colour in blocks:
            for y in rows:
                for x in range(a, b + 1):
                    raw[3 * (WIDTH * y + x):3 * (WIDTH * y + x) + 3] = bytes(colour)
    return sb.bar_measures(WIDTH, HEIGHT, bytes(raw))


def line(text, *classes):
    return json.dumps({"text": text, "class": list(classes)})


WORDS = {"space": line("Desktop"), "app": line("Terminal", "tile"), "notes": line(" "), "health": line(" ", "warn"),
         "stop": line("STOP"), "clock": line("Thu, Dec 31 3:15 AM"), "count": line("1")}
GONE = {"space": line("OneMind"), "app": line(""), "notes": line(""), "health": line(" ", "unknown"), "stop": line("STOP"),
        "clock": line("Thu, Dec 31 3:15 AM"), "count": line("")}
FACTS = {"bars": 1, "helpers": 1, "battery": False, "words": WORDS, "pressed": {name: [1, 0, True] for name in sb.PANELS}, "moved": 1,
         "app": WORDS["app"], "held": {"before": 1, "rc": 0, "panels": 0, "words": GONE, "pressed_at_the_lock": 0},
         "after_password": [0, 0], "menu_opened": 1, "menu_left": 0, "seat_after": "gone"}


class Judge(unittest.TestCase):
    def failed(self, seen=None, locks=("locked",) * 3, **changed):
        checks = sb.f99_judge(FB, {**copy.deepcopy(FACTS), **changed}, picture() if seen is None else seen, *locks)
        return [name[0] for name, good in checks.items() if not good]

    def test_the_bar_as_it_should_be_passes(self):
        self.assertEqual(self.failed(), [])

    def test_a_missing_item_of_the_bar_fails(self):
        for i, gone in enumerate(DESK):
            with self.subTest(gone=gone):
                self.assertEqual(self.failed(picture(DESK[:i] + DESK[i + 1:])), ["c"])
        self.assertEqual(self.failed(battery=True), ["c"])               # a box with a battery shows one more

    def test_a_second_bar_or_the_loose_button_fails(self):
        self.assertEqual(self.failed(picture(under=[(480, 520, sb.STOP_RED)])), ["d"])
        self.assertEqual(self.failed(picture(under=[(560, 630, INK)])), ["d"])
        self.assertEqual(self.failed(bars=2), ["a"])
        self.assertEqual(self.failed(helpers=0), ["a"])

    def test_the_old_strip_fails(self):
        # main before this change: a green STOP, twelve buttons, "Desktop menu" under them, and nothing said or pressed over the line.
        old = [(10 + 50 * i, 40 + 50 * i, INK) for i in range(8)] + [(480, 520, (0x14, 0x86, 0x74)), (540, 600, INK)]
        nothing = dict.fromkeys(sb.WORDS)
        self.assertEqual(self.failed(picture(old, [(560, 630, INK)]), helpers=0, words=nothing, app=None, moved=0,
                                     pressed={name: [0, 0, True] for name in sb.PANELS}, held={**FACTS["held"], "before": 0, "words": nothing},
                                     menu_opened=0, seat_after="live", locks=("locked", None, None)), list("abcdefgh"))

    def test_what_the_page_did_not_say_fails(self):
        for name, value in (("space", "OneMind"), ("space", ""), ("notes", ""), ("stop", ""), ("clock", "")):
            self.assertEqual(self.failed(words={**WORDS, name: line(value)}), ["b"], (name, value))
        self.assertEqual(self.failed(words={**WORDS, "health": line(" ", "unknown")}), ["b"])
        self.assertEqual(self.failed(words={**WORDS, "health": "not JSON"}), ["b"])
        self.assertEqual(self.failed(words=None), ["b"])

    def test_a_panel_that_does_not_open_close_or_give_way_fails(self):
        for wrong in ([0, 0, True], [2, 0, True], [1, 1, True], [1, 0, False]):
            self.assertEqual(self.failed(pressed={**FACTS["pressed"], "stop": wrong}), ["e"], wrong)
        self.assertEqual(self.failed(moved=2), ["e"])
        self.assertEqual(self.failed(app=line("Notes")), ["e"])

    def test_anything_left_at_a_lock_fails(self):
        for changed in ({"before": 0}, {"rc": 1}, {"panels": 1}, {"pressed_at_the_lock": 1}, {"words": {**GONE, "space": line("Work")}},
                        {"words": {**GONE, "count": line("1")}}, {"words": {**GONE, "notes": line(" ")}}, {"words": WORDS}):
            self.assertEqual(self.failed(held={**FACTS["held"], **changed}), ["f"], changed)
        self.assertEqual(self.failed(after_password=[1, 0]), ["f"])
        self.assertEqual(self.failed(locks=(None, "locked", "locked")), ["f"])

    def test_lock_and_sign_out_from_the_menu(self):
        self.assertEqual(self.failed(menu_opened=0), ["g"])
        self.assertEqual(self.failed(menu_left=None), ["g"])
        self.assertEqual(self.failed(locks=("locked", None, "locked")), ["g"])
        self.assertEqual(self.failed(seat_after="live"), ["h"])
        self.assertEqual(self.failed(locks=("locked", "locked", None)), ["h"])

    def test_nothing_known_passes_nothing(self):
        self.assertFalse(any(sb.f99_judge(FB, {}, {}, None, None, None).values()))


class SameAsTheProduct(unittest.TestCase):
    def test_height_colour_items_and_files(self):
        layer = ROOT / "os/rootfs/layers/desktop-pc"
        conf = (layer / "etc/xdg/waybar/onemind.conf").read_text()
        self.assertIn(f'"height": {sb.BAR},', conf)
        self.assertIn("@define-color action #%02x%02x%02x;" % sb.STOP_RED, (layer / "etc/xdg/waybar/onemind.css").read_text())
        helper = (layer / "usr/lib/onemind/onemind-bar").read_text()
        signals = re.search(r"^SIGNALS = \((.*?)\)", helper, re.M).group(1)
        self.assertEqual(set(re.findall(r'"([\w-]+)"', signals)), {*sb.WORDS, "logo"})   # the OneMind item is a picture, no word
        items = set(re.findall(r'"([\w-]+)"', re.search(r"^ITEMS = \((.*?)\)", helper, re.M).group(1)))
        self.assertEqual(items - set(sb.PANELS), {"app", "battery"})     # the program's own menu, and what this VM does not have

    def test_the_scripts_for_the_guest_are_python(self):
        for name in ("SETUP", "LOOK", "PRESS", "HOLD", "AFTER", "MENU"):
            compile(getattr(sb, name), name, "exec")


if __name__ == "__main__":
    unittest.main()
