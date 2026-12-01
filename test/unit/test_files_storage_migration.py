# SPDX-License-Identifier: Apache-2.0
"""Test the Files migration's durable states without mounting over the test runner."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

LIB = Path(__file__).resolve().parents[2] / "os/rootfs/layers/onemind/usr/lib/onemind"
sys.path.insert(0, str(LIB))
import onemind_files_storage as migration  # noqa: E402
import onemind_firstboot as firstboot  # noqa: E402


class FilesStorageMigration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.paths = firstboot.Paths(temp.name)
        self.legacy, self.storage = Path(self.paths.files), Path(self.paths.storage)
        self.legacy.parent.mkdir(parents=True, mode=0o755)
        self.legacy.mkdir(mode=0o750)
        self.storage.mkdir(mode=0o755)
        self.live = self.storage / "files"
        self.retained = self.legacy.parent / migration.JOURNAL_NAME / "original"
        self.candidate = self.storage / migration.WORK_NAME / "files"
        self.host_mounted = False
        self.publish_mount = True
        self.bind_details = "0:31 btrfs /@storage/files\n"
        self.mounted = self.start_patch("_storage_is_mounted", return_value=True)
        self.rollback = self.start_patch("_rollback_slot_supports_migration", return_value=True)
        self.writers = self.start_patch("_writers_are_stopped", return_value=True)
        self.matches = self.start_patch("_matches", side_effect=lambda old, new:
                                        (old / "keep.txt").read_bytes() == (new / "keep.txt").read_bytes())
        self.start_patch("_sync", return_value=None)
        self.run_command = patch.object(migration.subprocess, "run", side_effect=self.simulate_command)
        self.command = self.run_command.start()
        self.addCleanup(self.run_command.stop)
        self.log = Mock()
        (self.legacy / "keep.txt").write_bytes(b"original")
        (self.legacy / "link").symlink_to("not-there")

    def start_patch(self, name, **kwargs):
        handle = patch.object(migration, name, **kwargs)
        self.addCleanup(handle.stop)
        return handle.start()

    def simulate_command(self, args, **kwargs):
        # Simulate exchange and the mount manager without mounting on the runner.
        if args[0] == "cp":
            source, target = map(Path, args[-2:])
            shutil.copytree(source, target, symlinks=True)
        elif args[0] == "mv":
            source, target = map(Path, args[-2:])
            intermediate = source.with_name("exchange")
            source.rename(intermediate)
            target.rename(source)
            intermediate.rename(target)
        elif args[0] == "findmnt":
            self.assertEqual(args[:-1], ["findmnt", "--task", "1", "-n", "-o", "MAJ:MIN,FSTYPE,FSROOT", "--mountpoint"])
            if args[-1] == str(self.storage):
                return subprocess.CompletedProcess(args, 0, "0:31 btrfs /@storage\n")
            self.assertEqual(args[-1], str(self.legacy))
            if self.host_mounted:
                return subprocess.CompletedProcess(args, 0, self.bind_details)
            return subprocess.CompletedProcess(args, 1, "")
        elif args[0] == "systemctl":
            self.assertEqual(args, ["systemctl", "start", "data-onemind-files.mount"])
            self.assertTrue(kwargs["check"])
            self.assertTrue(migration.committed(self.legacy))
            self.assertEqual(self.legacy.stat().st_mode & 0o777, 0o700)
            self.assertEqual(self.live.stat().st_mode & 0o777, 0o750)
            self.host_mounted = self.publish_mount
        else:
            raise AssertionError(args)
        return subprocess.CompletedProcess(args, 0)

    def test_copy_then_verify_then_switch_and_mount_again(self):
        self.assertTrue(migration.prepare(self.legacy, self.storage, self.log))
        self.assertEqual((self.live / "keep.txt").read_bytes(), b"original")
        self.assertEqual(os.readlink(self.live / "link"), "not-there")
        self.assertEqual((self.retained / "keep.txt").read_bytes(), b"original")
        self.assertEqual(list(self.legacy.iterdir()), [])  # mount point
        self.assertTrue(migration.committed(self.legacy))
        self.matches.assert_called_once_with(self.legacy, self.candidate)
        self.assertEqual([call.args[0][0] for call in self.command.call_args_list if call.args[0][0] != "findmnt"],
                         ["cp", "mv", "systemctl"])
        self.assertIn(self.paths.files, firstboot.backup_system_paths(self.paths))
        self.assertIn(str(self.live), firstboot.backup_system_excludes(self.paths))
        self.command.reset_mock()
        self.assertTrue(migration.prepare(self.legacy, self.storage, self.log))
        self.assertTrue(all(call.args[0][0] == "findmnt" for call in self.command.call_args_list))
        self.host_mounted = False  # A reboot drops the bind while the committed journal survives.
        self.command.reset_mock()
        self.assertTrue(migration.prepare(self.legacy, self.storage, self.log))
        self.assertEqual([call.args[0][0] for call in self.command.call_args_list if call.args[0][0] != "findmnt"],
                         ["systemctl"])

    def test_firstboot_sets_canonical_owner_without_touching_the_stub(self):
        self.legacy.chmod(0o700)
        with patch.object(firstboot, "onemind_ids", return_value=(961, 961)), patch.object(migration.os, "chown") as own:
            def verify_owner_before_publication(args, **kwargs):
                if args[0] == "systemctl":
                    own.assert_called_once_with(self.live, 961, 961)
                return self.simulate_command(args, **kwargs)

            self.command.side_effect = verify_owner_before_publication
            firstboot.ensure_files_root(self.paths)
            own.assert_called_once_with(self.live, 961, 961)
        self.assertEqual(self.live.stat().st_mode & 0o777, 0o750)
        self.assertEqual(self.legacy.stat().st_mode & 0o777, 0o700)

    def test_firstboot_requires_positive_readback_from_pid_one(self):
        self.publish_mount = False
        with self.assertRaisesRegex(RuntimeError, "PID 1 did not publish"):
            firstboot.ensure_files_root(self.paths)
        self.assertEqual(self.legacy.stat().st_mode & 0o777, 0o700)
        self.assertTrue(migration.committed(self.legacy))
        self.publish_mount = True
        self.bind_details = "0:32 btrfs /@storage/files\n"
        with self.assertRaisesRegex(RuntimeError, "PID 1 did not publish"):
            firstboot.ensure_files_root(self.paths)

    def test_interrupted_copy_retries_from_the_original(self):
        def interrupt(args, **kwargs):
            if args[0] == "cp":
                self.candidate.mkdir()
                (self.candidate / "keep.txt").write_bytes(b"truncated")
                raise subprocess.CalledProcessError(137, args)
            return self.simulate_command(args, **kwargs)

        self.command.side_effect = interrupt
        with self.assertRaises(subprocess.CalledProcessError):
            migration.prepare(self.legacy, self.storage, self.log)
        self.assertEqual((self.legacy / "keep.txt").read_bytes(), b"original")
        self.assertFalse(self.live.exists())
        self.assertFalse(migration.committed(self.legacy))
        self.assertIn(str(self.candidate.parent), firstboot.backup_system_excludes(self.paths))
        self.command.side_effect = self.simulate_command
        migration.prepare(self.legacy, self.storage, self.log)
        self.assertEqual((self.live / "keep.txt").read_bytes(), b"original")
        self.assertEqual((self.retained / "keep.txt").read_bytes(), b"original")

    def test_interrupted_exchange_rechecks_a_changed_legacy_file(self):
        def interrupt(args, **kwargs):
            if args[0] == "mv":
                raise subprocess.CalledProcessError(137, args)
            return self.simulate_command(args, **kwargs)

        self.command.side_effect = interrupt
        with self.assertRaises(subprocess.CalledProcessError):
            migration.prepare(self.legacy, self.storage, self.log)
        self.assertFalse(migration.committed(self.legacy))
        self.assertEqual((self.live / "keep.txt").read_bytes(), b"original")
        (self.legacy / "keep.txt").write_bytes(b"later write")
        self.command.side_effect = self.simulate_command
        migration.prepare(self.legacy, self.storage, self.log)
        self.assertEqual((self.live / "keep.txt").read_bytes(), b"later write")
        self.assertEqual((self.retained / "keep.txt").read_bytes(), b"later write")

    def test_bad_checksum_keeps_the_original_live(self):
        self.matches.side_effect = None
        self.matches.return_value = False
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            migration.prepare(self.legacy, self.storage, self.log)
        self.assertFalse(self.live.exists())
        self.assertFalse(self.retained.exists())
        self.assertEqual((self.legacy / "keep.txt").read_bytes(), b"original")

    def test_migrated_box_refuses_to_use_an_unmounted_storage_directory(self):
        migration.prepare(self.legacy, self.storage, self.log)
        self.mounted.return_value = False
        with self.assertRaisesRegex(RuntimeError, "not mounted"):
            firstboot.ensure_files_root(self.paths)
        self.assertEqual(list(self.legacy.iterdir()), [])

    def test_ext4_and_unsupported_slot_leave_files_untouched(self):
        self.mounted.return_value = False
        migration.prepare(self.legacy, self.storage, self.log)
        self.rollback.assert_not_called()
        self.mounted.return_value = True
        self.rollback.return_value = False
        migration.prepare(self.legacy, self.storage, self.log)
        self.rollback.assert_called_once_with(fresh=False)
        self.command.assert_not_called()
        self.assertEqual((self.legacy / "keep.txt").read_bytes(), b"original")

    def test_pending_update_or_active_writer_defers_the_move(self):
        (self.legacy.parent / "pending").touch()
        migration.prepare(self.legacy, self.storage, self.log)
        self.rollback.assert_not_called()
        (self.legacy.parent / "pending").unlink()
        self.writers.return_value = False
        with self.assertRaisesRegex(RuntimeError, "stopped"):
            migration.prepare(self.legacy, self.storage, self.log)
        self.command.assert_not_called()

    def test_existing_destination_is_preserved(self):
        self.live.mkdir()
        (self.live / "keep.txt").write_bytes(b"someone else's data")
        with self.assertRaisesRegex(RuntimeError, "not published"):
            migration.prepare(self.legacy, self.storage, self.log)
        self.command.assert_not_called()
        self.assertEqual((self.live / "keep.txt").read_bytes(), b"someone else's data")
        self.assertEqual((self.legacy / "keep.txt").read_bytes(), b"original")
