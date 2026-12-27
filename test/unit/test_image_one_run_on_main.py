# SPDX-License-Identifier: Apache-2.0
"""One image run at a time on main (WO-85): the concurrency group of image.yml."""
import unittest
from pathlib import Path

import yaml

IMAGE = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "image.yml"


class OneImageRunOnMain(unittest.TestCase):
    def test_one_image_run_at_a_time_on_main(self):
        c = yaml.safe_load(IMAGE.read_text())["concurrency"]
        self.assertEqual(c["group"], "image-${{ github.event_name == 'pull_request' && (github.event.action != 'labeled' || github.event.label.name == 'image:full') && github.ref || "
                         "(github.event_name == 'push' && github.ref == 'refs/heads/release/next' && 'release-next') || "
                         "(github.event_name == 'push' && github.ref == 'refs/heads/main' && 'main') || "
                         "github.run_id }}")        # nightly and manual runs keep their own group
        # Only a pull request and release/next stop a run that is under way; on main it goes on to its end.
        self.assertEqual(c["cancel-in-progress"], "${{ github.event_name == 'pull_request' || "
                         "(github.event_name == 'push' && github.ref == 'refs/heads/release/next') }}")


if __name__ == "__main__":
    unittest.main()
