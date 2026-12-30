# SPDX-License-Identifier: Apache-2.0
"""Exercise the real firstboot recipe with modeled Docker and disk removal."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class FirstbootRunner(unittest.TestCase):
    def test_runner_prepares_unlink_directory_and_preserves_verdict(self):
        for verdict, cleanup in ((0, 0), (0, 1), (7, 0), (7, 1)):
            with self.subTest(verdict=verdict, cleanup=cleanup), tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp)
                fixture = output / "fx-arm64-efi/disk.img"
                fixture.parent.mkdir()
                fixture.touch()
                work = output / "firstboot-arm64-efi/work"
                (output / "docker").write_text(
                    '#!/bin/bash\n'
                    'test -O "$TEST_WORK" && test -w "$TEST_WORK" || exit 88\n'
                    'echo modeled-container\n'
                    'exit "$TEST_VERDICT"\n'
                )
                shell_env = output / "bash-env"
                shell_env.write_text(
                    'rm() {\n'
                    '    test "$*" = "-f -- $TEST_WORK/disk.img" || return 99\n'
                    '    echo modeled-cleanup\n'
                    '    return "$TEST_CLEANUP"\n'
                    '}\n'
                )
                # Launch both stubs through Bash so the test never needs to change permissions.
                result = subprocess.run(
                    ["make", "firstboot", "BOARD=arm64-efi", f"OUT={output}", "KVM=", "TOOLS=stub",
                     "REQUIRE_PREBUILT=1", f"DOCKER_RUN=bash {output}/docker"],
                    cwd=ROOT, capture_output=True, text=True,
                    env={**os.environ, "BASH_ENV": str(shell_env), "TEST_WORK": str(work), "TEST_VERDICT": str(verdict),
                         "TEST_CLEANUP": str(cleanup)},
                )
                self.assertIn("modeled-container", result.stdout)
                self.assertIn("modeled-cleanup", result.stdout)
                self.assertEqual(result.returncode == 0, verdict == 0)
                if verdict:
                    self.assertIn("Error 7", result.stderr)
                self.assertEqual("firstboot cleanup failed" in result.stderr, cleanup != 0)
