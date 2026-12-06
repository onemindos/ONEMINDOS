# SPDX-License-Identifier: Apache-2.0
"""image.yml skips pull requests that change only files the image never reads (founder, 2026-12-05).

The pull_request `paths:` filter ends with `!` patterns for files under os/ that nothing in the image build
(os/rootfs/Containerfile, the Makefile, os/assemble, os/boards), the first-boot smoke or the battery (test/qemu)
reads: the update and ceremony guides, the ceremony records, the update tools' unit tests and the rehearsal
stand-ins. This test reads the workflow, applies GitHub's rules (patterns in order, the last match wins, a `!`
match excludes) and checks that image files still start the run, those files alone do not, the push trigger and
the nightly are unchanged, and scripts/ci-image-scope.py lists the same exclusions.
"""
import importlib.util
import pathlib
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "image.yml"
spec = importlib.util.spec_from_file_location("ci_image_scope", ROOT / "scripts" / "ci-image-scope.py")
scope = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scope)

FULL_LIST = ['os/**', 'test/qemu/**', 'test/printing/**', 'cmd/**', 'internal/**', 'core/**', 'dashboard/**',
             'ui/src/**', 'apps/**', 'go.mod', 'go.sum', '.dockerignore', 'Makefile', '.github/workflows/image.yml',
             '.github/workflows/battery.yml']
EXCLUDED = ['os/update/*.md', 'os/update/ceremony-records/**', 'os/update/tests/**',
            'os/update/rehearsal-standins.py']


def triggers(patterns: list[str], files: list[str]) -> bool:
    """GitHub's `paths` rule: per file, the last matching pattern decides; the run starts if any file is included."""
    def included(f: str) -> bool:
        keep = False
        for p in patterns:
            neg = p.startswith("!")
            if scope.glob_re(p[1:] if neg else p).match(f):
                keep = not neg
        return keep
    return any(included(f) for f in files)


def on() -> dict:
    return yaml.safe_load(WF.read_text(encoding="utf-8"))[True]   # yaml reads `on:` as True


class ImageTriggerPaths(unittest.TestCase):
    def setUp(self):
        self.pr = on()["pull_request"]["paths"]

    def test_image_files_still_start_the_run(self):
        for f in ("os/rootfs/Containerfile", "os/rootfs/layers/base/etc/onemind/update.conf",
                  "os/rootfs/layers/base/usr/lib/onemind/tuf/README.md",      # a .md that IS image content
                  "os/rootfs/layers/base/usr/lib/onemind/tuf/stable/root.json",
                  "os/boards/installer-x86_64/UPDATES.md",                     # board folders are copied whole
                  "test/qemu/firstboot.py", "test/qemu/CRITERIA.md", "core/onemind_core/serve.py",
                  "cmd/onemindd/main.go", "internal/update/tuf.go", "Makefile", ".github/workflows/battery.yml",
                  # os/update files the build, smoke or battery runs or reads:
                  "os/update/licence-gate.py",       # image.yml licence gate on the rootfs
                  "os/update/pick-snapshot.py",      # battery.yml snapshot apply
                  "os/update/tuf-repo.py", "os/update/requirements-tuf.txt",   # make update-signed, test/qemu/usrepo.py
                  "os/update/check-dev-trust.sh",    # os/assemble/dev-channel-image.sh
                  "os/update/build-release.sh", "os/update/channel.json", "os/update/scan-rootfs.sh",
                  "os/update/tests-helper.py",       # `tests/**` must not swallow look-alike names
                  "os/update/sub/README.md"):        # `*.md` stops at the folder
            self.assertTrue(triggers(self.pr, [f]), f)

    def test_files_the_image_never_reads_do_not(self):
        for f in ("os/update/CEREMONY.md", "os/update/CEREMONY-CHECKLIST.md", "os/update/CEREMONY-RUNBOOK.md",
                  "os/update/STEP5-SIGNED-UPDATE.md", "os/update/KEYS.md", "os/update/CHANNEL.md",
                  "os/update/README.md", "os/update/ceremony-records/README.md",
                  "os/update/ceremony-records/2026/root-v1.json", "os/update/tests/test_tuf_repo.py",
                  "os/update/tests/fixtures/x/y.pem", "os/update/rehearsal-standins.py"):
            self.assertFalse(triggers(self.pr, [f]), f)
        self.assertFalse(triggers(self.pr, ["os/update/CEREMONY.md", "os/update/tests/test_x.py", "docs/x.md"]))
        # Mixed with an image file, the run still starts.
        self.assertTrue(triggers(self.pr, ["os/update/CEREMONY.md", "os/rootfs/Containerfile"]))

    def test_positive_list_is_unchanged_and_exclusions_come_last(self):
        self.assertEqual(self.pr, FULL_LIST + ["!" + p for p in EXCLUDED])

    def test_push_schedule_and_dispatch_are_unchanged(self):
        o = on()
        self.assertEqual(o["push"]["branches"], ["main", "release/next"])
        self.assertEqual(o["push"]["paths"], FULL_LIST)     # main still builds on every os/ change
        self.assertFalse(any(p.startswith("!") for p in o["push"]["paths"]))
        self.assertEqual(o["schedule"], [{"cron": "17 8 * * *"}])
        self.assertIn("workflow_dispatch", o)

    def test_scope_script_lists_the_same_exclusions(self):
        self.assertEqual(list(scope.NOT_IMAGE), [p[1:] for p in self.pr if p.startswith("!")])
        # A PR mixing payload with excluded files gets the smoke only, not the full matrix.
        self.assertFalse(scope.needs_full_image(["core/onemind_core/x.py", "os/update/CEREMONY.md",
                                                 "os/update/tests/test_tuf_repo.py"]))
        self.assertTrue(scope.needs_full_image(["os/update/CEREMONY.md", "os/update/licence-gate.py"]))
        self.assertTrue(scope.is_os("os/update/scan-rootfs.sh"))
        self.assertFalse(scope.is_os("os/update/rehearsal-standins.py"))


if __name__ == "__main__":
    unittest.main()
