# SPDX-License-Identifier: Apache-2.0
"""The packed image must keep the directory times recorded by Debian fontconfig."""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class ImageFontCache(unittest.TestCase):
    def setUp(self):
        containerfile = (ROOT / "os/rootfs/Containerfile").read_text(encoding="utf-8")
        self.rootfs = containerfile.split("FROM base AS rootfs\n", 1)[1].split("FROM base AS tools\n", 1)[0]

    def test_fonts_are_normalized_before_the_final_system_cache_in_the_board_run(self):
        runs = re.findall(r"(?ms)^RUN\s+.*?(?=^[A-Z][A-Z_]*\s|\Z)", self.rootfs)
        board_run, = [run for run in runs if "/tmp/onemind/board/post-install.sh; fi;" in run]
        steps = [
            "/tmp/onemind/board/post-install.sh; fi;",
            'font_epoch="${SOURCE_DATE_EPOCH:-$(date +%s)}"',
            "for font_dir in /usr/share/fonts /usr/local/share/fonts; do",
            'find "$font_dir" -type d -exec touch -m -d "@$font_epoch" {} +',
            "fc-cache -sf;",
        ]
        positions = [board_run.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("ARG SOURCE_DATE_EPOCH\n", self.rootfs)

    def test_later_rootfs_steps_do_not_touch_fonts_or_rebuild_the_cache(self):
        self.assertEqual(self.rootfs.count("fc-cache -sf;"), 1)
        later = self.rootfs.split("fc-cache -sf;", 1)[1]
        self.assertNotRegex(later, r"/usr/(?:local/)?share/fonts\b|\b(?:fc-cache|apt-get)\b|\bdpkg\s+(?:-i|--install|--unpack|--configure)\b")
