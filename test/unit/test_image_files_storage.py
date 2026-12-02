# SPDX-License-Identifier: Apache-2.0
"""Lab finding: on an image-built hub the files roots route answered 503 storage_unavailable and storage
actions were off. The gateway's sandbox only let it write /data/onemind/gateway, ONEMIND_FILES_ROOT was never
set, and nothing ran `onemindd storage serve`. This pins the image wiring that fixes it."""
import os, re, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "os", "rootfs", "layers", "onemind", "usr", "lib")
sys.path.insert(0, os.path.join(LIB, "onemind"))
sys.path.insert(1, os.path.join(ROOT, "core"))  # onemind_core.jetstream: the JetStream cap (#601)
import onemind_firstboot as fb  # noqa: E402


def unit(name):
    return open(os.path.join(LIB, "systemd", "system", name)).read()


class FilesAndStorageOnTheImage(unittest.TestCase):
    def test_gateway_env_points_files_at_the_data_partition_and_turns_storage_on(self):
        with tempfile.TemporaryDirectory() as d:
            env = fb.gateway_env(fb.Paths(d), {"box": "home-box", "node_id": "abc", "name": "Home"},
                                 js_max_bytes=1 << 30)
        self.assertIn("ONEMIND_FILES_ROOT=/data/onemind/files\n", env)
        self.assertIn("ONEMIND_STORAGE_ENABLED=1\n", env)

    def test_gateway_may_write_the_files_root_and_it_exists_before_the_sandbox(self):
        gw = unit("onemind-gateway.service")
        self.assertRegex(gw, r"(?m)^ReadWritePaths=.*/data/onemind/files\b")
        # PR #621 smoke: an ExecStartPre=+install for the folder never ran; systemd set up the ReadWritePaths=
        # namespace first and failed the unit with 226/NAMESPACE. The folder is made by first boot instead.
        self.assertNotRegex(gw, r"(?m)^ExecStartPre=.*/data/onemind/files")
        src = open(fb.__file__).read()
        start = src[src.index("def start_units("):]
        self.assertLess(start.index("ensure_files_root(p)"), start.index('systemctl("start"'))
        with tempfile.TemporaryDirectory() as d:
            p = fb.Paths(d)
            fb.ensure_files_root(p)
            self.assertEqual(p.files, os.path.join(d, "data", "onemind", "files"))
            self.assertEqual(os.stat(p.files).st_mode & 0o777, 0o750)
            open(os.path.join(p.files, "keep.txt"), "w").close()
            fb.ensure_files_root(p)          # idempotent: every boot, contents untouched
            self.assertTrue(os.path.exists(os.path.join(p.files, "keep.txt")))

    def test_files_alias_is_a_static_mount_ordered_after_the_storage_subvolume(self):
        alias = unit("data-onemind-files.mount")
        for declaration in ("DefaultDependencies=no", "Requires=data-storage.mount", "After=data-storage.mount",
                            "ConditionPathIsMountPoint=/data/storage", "What=/data/storage/files",
                            "Where=/data/onemind/files", "Options=bind"):
            self.assertIn(declaration, alias.splitlines())
        self.assertNotIn("[Install]", alias)
        self.assertNotRegex(alias, r"(?m)^(?:After|Requires|Wants)=.*(?:firstboot|local-fs)")
        self.assertNotIn("data-onemind-files.mount", unit("onemind-firstboot.service"))

    def test_storage_service_runs_on_the_hub_only_and_is_not_enabled_at_build(self):
        self.assertIn("onemind-storage.service", fb.ROLE_UNITS["hub"])
        for role in ("worker", "leaf"):
            self.assertNotIn("onemind-storage.service", fb.ROLE_UNITS[role])
        cf = open(os.path.join(ROOT, "os", "rootfs", "Containerfile")).read()
        for line in re.findall(r"systemctl enable [^;]*", cf):
            self.assertNotIn("onemind-storage", line)

    def test_storage_service_command_matches_the_gateway_socket(self):
        u = unit("onemind-storage.service")
        self.assertIn("ExecStart=/usr/bin/onemindd storage serve --group onemind", u)
        self.assertIn("RequiresMountsFor=/data", u)
        self.assertIn("ConditionPathExists=/data/onemind/firstboot/state.json", u)
        # the gateway default socket (core/onemind_core/storage.py) is the service default (cmd/onemindd/storage.go)
        self.assertIn("/run/onemind/storage.sock", open(os.path.join(ROOT, "core", "onemind_core", "storage.py")).read())
        self.assertIn("/run/onemind/storage.sock", open(os.path.join(ROOT, "cmd", "onemindd", "storage.go")).read())

    def test_storage_service_has_no_mount_namespace_directive(self):
        # mirror create runs mount/umount here; a private mount namespace (slave propagation) would hide
        # the mounted btrfs set from the host and the gateway while the operation reports success.
        u = unit("onemind-storage.service")
        banned = ("PrivateTmp", "PrivateMounts", "PrivateDevices", "ProtectHome", "ProtectSystem", "ProtectProc",
                  "ProtectKernelModules", "ProtectKernelLogs", "ProtectControlGroups", "ReadOnlyPaths",
                  "ReadWritePaths", "InaccessiblePaths", "TemporaryFileSystem", "BindPaths", "BindReadOnlyPaths",
                  "MountFlags", "RootDirectory", "RootImage", "PrivateUsers")
        for line in u.splitlines():
            if line.startswith("#"):
                continue
            for d in banned:
                self.assertFalse(line.strip().startswith(d + "="), line)


if __name__ == "__main__":
    unittest.main()
