# SPDX-License-Identifier: Apache-2.0
"""Image layers must keep their runtime modes when Git checks out under umask 077."""

import shlex
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class RootfsPermissions(unittest.TestCase):
    def test_direct_health_and_recovery_unit_copies_are_public(self):
        recipe = (ROOT / "os/rootfs/Containerfile").read_text().replace("\\\n", " ")
        copies = [shlex.split(line) for line in recipe.splitlines() if line.startswith("COPY ")]
        units = (
            "os/gate/onemind-health-gate.service",
            "os/gate/onemind-local-api.service",
            "os/recovery/onemind-data-check.service",
            "os/recovery/onemind-recovery.target",
            "os/recovery/onemind-recovery.service",
            "os/recovery/onemind-recovery-web.service",
            "os/recovery/onemind-factory-reset.service",
        )
        for unit in units:
            with self.subTest(unit=unit):
                matches = [copy for copy in copies if unit in copy[1:-1]]
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0][1], "--chmod=644")
                self.assertEqual(matches[0][-1], "/usr/lib/systemd/system/")

    def test_image_context_restores_public_modes_without_making_config_executable(self):
        recipe = (ROOT / "os/rootfs/Containerfile").read_text()
        self.assertIn("AS image-context\n", recipe)
        stage = recipe.split("AS image-context\n", 1)[1].split("\nFROM ", 1)[0]
        command = next(line.removeprefix("RUN ") for line in stage.splitlines() if line.startswith("RUN chmod "))
        chmod, recursive, mode, source = shlex.split(command)
        self.assertEqual(source, "/image-context")
        with tempfile.TemporaryDirectory() as temp:
            context = Path(temp, "image-context")
            etc = context / "layers/base/etc"
            etc.mkdir(parents=True)
            config = etc / "fstab"
            program = context / "layers/base/gate"
            for path, contents, initial_mode in ((config, "# root filesystem\n", 0o600),
                                                 (program, "#!/bin/sh\n", 0o700)):
                path.write_text(contents)
                path.chmod(initial_mode)
            for directory in (context, context / "layers", etc.parent, etc):
                directory.chmod(0o700)

            subprocess.run([chmod, recursive, mode, context], check=True)

            self.assertEqual(stat.S_IMODE(etc.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(config.stat().st_mode), 0o644)
            self.assertEqual(stat.S_IMODE(program.stat().st_mode), 0o755)
        self.assertIn("COPY --from=image-context /image-context/layers/base/ /", recipe)
        self.assertIn("COPY --from=image-context /image-context/layers/onemind/ /", recipe)
        self.assertIn("COPY --from=image-context /image-context/board/ /", recipe)
