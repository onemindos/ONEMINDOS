# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("featuremap", ROOT / "scripts" / "featuremap.py")
fm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fm)


def row(area="Platform", status="works", feature="X"):
    return dict(area=area, feature=feature, what="w|x", status=status, reach="r", proof="p", refs="f", gap="")


class FeatureMapTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "index.md").write_text(f"# T\n{fm.START}\nold\n{fm.END}\nafter\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rows):
        (self.dir / "features.json").write_text(json.dumps({"features": rows}))

    def test_render_pages_and_counts(self):
        self.write([row(), row(status="missing", feature="Y"), row(area="Phone app", status="planned")])
        self.assertEqual(fm.main(["x", str(self.dir)]), 0)
        page = (self.dir / "platform.md").read_text()
        self.assertIn("w\\|x", page)
        self.assertTrue((self.dir / "phone-app.md").exists())
        idx = (self.dir / "index.md").read_text()
        self.assertIn("| [Platform](platform.md) | 1 | 0 | 0 | 1 | 2 |", idx)
        self.assertIn("| **All** | 1 | 0 | 1 | 1 | 3 |", idx)
        self.assertTrue(idx.endswith("after\n"))

    def test_idempotent(self):
        self.write([row()])
        fm.main(["x", str(self.dir)])
        first = (self.dir / "index.md").read_text()
        fm.main(["x", str(self.dir)])
        self.assertEqual(first, (self.dir / "index.md").read_text())

    def test_bad_status_rejected(self):
        self.write([row(status="done")])
        self.assertEqual(fm.main(["x", str(self.dir)]), 1)

    def test_missing_field_rejected(self):
        r = row()
        del r["proof"]
        self.write([r])
        self.assertEqual(fm.main(["x", str(self.dir)]), 1)

    def test_seed_file_is_valid(self):
        rows = fm.load(ROOT / "docs" / "map" / "features.json")
        self.assertGreaterEqual(len(rows), 3)


if __name__ == "__main__":
    unittest.main()
