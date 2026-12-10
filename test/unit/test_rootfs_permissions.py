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
        for source_tree, staged_tree in (
            ("os/rootfs/layers/", "/image-context/layers/"),
            ("os/boards/${BOARD}/rootfs/", "/image-context/board/"),
        ):
            with self.subTest(source_tree=source_tree):
                self.assertLess(stage.index(f"COPY {source_tree} {staged_tree}"), stage.index(f"RUN {command}"))

        with tempfile.TemporaryDirectory() as temp:
            context = Path(temp, "image-context")
            base = context / "layers/base"
            # These are the installed directories found at 0700 on the failed disk.
            for name in ("etc", "usr/bin", "usr/lib", "var"):
                (base / name).mkdir(parents=True)
            config = base / "etc/fstab"
            config.write_text("# root filesystem\n")
            config.chmod(0o600)
            policy = context / "sdk/policy/app-objects.yaml"
            policy.parent.mkdir(parents=True)
            policy.write_text("allow: []\n")
            policy.chmod(0o600)
            program = base / "usr/bin/gate"
            program.write_text("#!/bin/sh\n")
            program.chmod(0o700)
            context.chmod(0o700)
            for directory in (path for path in context.rglob("*") if path.is_dir()):
                directory.chmod(0o700)

            subprocess.run([chmod, recursive, mode, context], check=True)

            for name in ("etc", "usr", "usr/bin", "usr/lib", "var"):
                with self.subTest(directory=name):
                    self.assertEqual(stat.S_IMODE((base / name).stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(config.stat().st_mode), 0o644)
            self.assertEqual(stat.S_IMODE(policy.parent.parent.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(policy.parent.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(policy.stat().st_mode), 0o644)
            self.assertEqual(stat.S_IMODE(program.stat().st_mode), 0o755)
        self.assertIn("COPY --from=image-context /image-context/layers/base/ /", recipe)
        self.assertIn("COPY --from=image-context /image-context/layers/onemind/ /", recipe)
        self.assertIn("COPY --from=image-context /image-context/board/ /", recipe)

    def test_runtime_overlays_are_staged_before_preserving_their_modes(self):
        recipe = (ROOT / "os/rootfs/Containerfile").read_text()
        desktop_install = (ROOT / "os/boards/x86_64-efi/post-install.sh").read_text()
        for layer, install in (
            ("networkmanager", recipe),
            ("desktop-pc", desktop_install),
            ("debian-services", recipe),
        ):
            with self.subTest(layer=layer):
                self.assertIn(
                    f"COPY --from=image-context /image-context/layers/{layer}/ /tmp/onemind/{layer}/",
                    recipe.splitlines(),
                )
                self.assertIn(f"cp -a /tmp/onemind/{layer}/. /", install)
