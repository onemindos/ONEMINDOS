# SPDX-License-Identifier: Apache-2.0
"""Synthetic lifecycle checks. No compositor or user manager runs."""

import os
import runpy
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2] / "os/rootfs/layers"
DESKTOP = ROOT / "desktop-pc/usr/lib/onemind"
COMMON = ROOT / "onemind/usr/lib/onemind"
OLD = "a" * 32
NEW = "b" * 32
LIVE = {"state": "live", "owner": True, "launch_generation": OLD}


class Lifecycle(unittest.TestCase):
    def thunar_manager(self, *answers, control_group="", kill_mode="control-group", uid=None, apps=b"", jobs=b""):
        uid = os.getuid() if uid is None else uid
        manager = f"/user.slice/user-{uid}.slice/user@{uid}.service"
        root = self.directory / "cgroups"
        parent = root / manager.lstrip("/")
        parent.mkdir(parents=True, exist_ok=True)
        (parent / "cgroup.events").write_text("populated 1\n")
        group = parent / "app.slice/thunar.service"
        run = Mock(side_effect=[
            Mock(returncode=0, stdout=f"{manager}\n"),
            Mock(returncode=0, stdout=f"KillMode={kill_mode}\nSlice=app.slice\nControlGroup={control_group}\n"),
            *answers,
            Mock(returncode=0, stdout=apps, stderr=b""),
            Mock(returncode=0, stdout=jobs),
        ])
        return root, group, run

    def test_an_aged_seat_covers_without_discarding_program_or_draft(self):
        seat = self.code["SeatEnd"](self.env)
        program = self.directory / "open-program"
        draft = self.directory / "unsaved-text"
        program.write_text("running")
        draft.write_text("synthetic draft")
        cover = Mock(return_value=True)
        teardown = Mock(side_effect=AssertionError("age must not close work"))
        for _age in (73, 31 * 24):
            seat.observe({"state": "locked", "age_locked": True}, cover, teardown)
            seat.observe({"state": "live", "launch_generation": OLD}, cover, teardown)
            self.assertEqual((program.read_text(), draft.read_text()), ("running", "synthetic draft"))
        self.assertEqual(cover.call_count, 2)
        teardown.assert_not_called()

    def test_age_starts_the_keeper_without_the_authoritative_end_cover(self):
        seat = self.code["SeatEnd"](self.env)
        end_cover = Mock()
        age_cover = Mock(side_effect=[False, True])
        cleanup = Mock()
        for _ in range(2):
            seat.observe({"state": "locked", "age_locked": True}, end_cover, cleanup, cover_age=age_cover)
        self.assertEqual(age_cover.call_count, 2)
        end_cover.assert_not_called()
        cleanup.assert_not_called()

    def test_a_fresh_desktop_has_no_previous_slice_but_still_closes_the_file_manager(self):
        reply = Mock(returncode=0, stdout=b"inactive\n")
        root, _, run = self.thunar_manager(reply, reply, reply, reply)
        cleanup = self.code["cleanup_managed_work"]
        self.assertTrue(cleanup(self.directory, self.env, run, root))
        unit = ["/usr/bin/systemctl", "--user"]
        read = [*unit, "show", "--property=ActiveState", "--value", "thunar.service"]
        self.assertEqual([call.args[0] for call in run.call_args_list[2:]], [
            read, [*unit, "stop", "thunar.service"], read, self.code["DISCONNECT"],
            ["/usr/bin/flatpak", "list", "--app", "--columns=application"],
            [*unit, "list-jobs", "--no-legend", "--no-pager"],
        ])

    def test_failed_sign_out_asks_native_restart_only_when_its_deadline_passes(self):
        now = [100.0]
        restart = Mock(return_value=True)
        cleanup = Mock(return_value=False)  # Busy Files mount
        cover = Mock(return_value=True)
        state = {"state": "ended", "end": NEW}
        self.code["SeatEnd"](self.env, now=lambda: now[0], restart=restart).observe(state, cover, cleanup)
        now[0] = 119.0
        after_restart = self.code["SeatEnd"](self.env, now=lambda: now[0], restart=restart)
        after_restart.observe(state, cover, cleanup)
        restart.assert_not_called()
        now[0] = 120.0
        after_restart.observe(state, cover, cleanup)
        self.write("desktop-restart-in-flight", NEW)
        cleanup.reset_mock()
        after_restart.observe(state, cover, cleanup)
        restart.assert_called_once_with("ended", NEW)
        cleanup.assert_not_called()
        self.assertIsNone(self.read("desktop-end-complete"))

    def test_failed_switch_asks_native_restart_without_tearing_down_from_the_observer(self):
        now = [100.0]
        restart = Mock(return_value=True)
        cleanup = Mock(side_effect=AssertionError("the native switch keeper owns cleanup"))
        cover = Mock(return_value=True)
        seat = self.code["SeatEnd"](self.env, now=lambda: now[0], restart=restart)
        state = {"state": "switching", "switch": NEW}
        seat.observe(state, cover, cleanup)
        now[0] = 120.0
        seat.observe({"state": "live", "launch_generation": OLD}, cover, cleanup)
        restart.assert_not_called()
        seat.observe(state, cover, cleanup)
        restart.assert_called_once_with("switching", NEW)
        cleanup.assert_not_called()

    def test_matching_receipt_prevents_restart_after_interrupted_marker_removal(self):
        restart = Mock()
        cleanup = Mock()
        state = {"state": "ended", "end": NEW}
        self.write("desktop-ending", NEW)
        self.write("desktop-end-complete", NEW)
        self.write(f"desktop-end-done-{NEW}", NEW)
        self.write(f"desktop-close-until-{NEW}", "120.000000")
        seat = self.code["SeatEnd"](self.env, now=lambda: 130.0, restart=restart)
        seat.observe(state, Mock(return_value=True), cleanup)
        restart.assert_not_called()
        cleanup.assert_not_called()
        self.assertIsNone(self.read("desktop-ending"))
        self.assertEqual(self.read("desktop-end-complete"), NEW)

    def test_count_uses_only_running_managed_units_and_counts_each_service_once(self):
        self.write("managed-app-scope", OLD)
        terminal = f"onemind-program-terminal-{'1' * 16}.service"
        browser = f"onemind-program-browser-{'2' * 16}.service"
        files = f"onemind-program-files-{'3' * 16}.service"
        flatpak = f"onemind-flatpak-{'4' * 16}.service"
        helper = f"onemind-helper-{'5' * 16}.service"
        closed = f"onemind-program-files-{'6' * 16}.service"
        units = (terminal, browser, files, flatpak)
        properties = "\n\n".join(f"Id={unit}\nActiveState=active\nSubState=running" for unit in units)
        properties += f"\n\nId={closed}\nActiveState=inactive\nSubState=dead\n"
        run = Mock(side_effect=[
            Mock(returncode=0, stdout=" ".join((*units, terminal, helper, closed, "unrelated.service"))),
            Mock(returncode=0, stdout=properties),
        ])
        self.assertEqual(self.code["managed_program_count"](self.env, run), 4)
        self.assertEqual(run.call_args_list[0].args[0][-1], f"onemind-seat-{OLD}.slice")
        self.assertEqual(run.call_args_list[1].args[0][4:], ["--property=Id,ActiveState,SubState", *sorted((*units, closed))])

    def test_unavailable_or_transitioning_service_state_is_not_zero(self):
        self.write("managed-app-scope", OLD)
        count = self.code["managed_program_count"]
        self.assertIsNone(count(self.env, Mock(return_value=Mock(returncode=1))))
        unit = f"onemind-program-{'1' * 16}.service"
        run = Mock(side_effect=[Mock(returncode=0, stdout=unit),
                                Mock(returncode=0, stdout=f"Id={unit}\nActiveState=activating\nSubState=start\n")])
        self.assertIsNone(count(self.env, run))
        self.write("managed-app-scope", NEW)
        run = Mock(return_value=Mock(returncode=0, stdout=""))
        self.assertEqual(count(self.env, run), 0)
        self.assertEqual(run.call_args.args[0][-1], f"onemind-seat-{NEW}.slice")

    def setUp(self):
        with patch.object(sys, "path", [str(DESKTOP), str(COMMON), *sys.path]):
            self.code = runpy.run_path(str(DESKTOP / "onemind_desktop_lifecycle.py"))
            self.handoff = runpy.run_path(str(DESKTOP / "onemind_screen_handoff.py"))
            self.launch = runpy.run_path(str(DESKTOP / "onemind-desktop"))
        folder = tempfile.TemporaryDirectory(prefix="onemind-desktop-")
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        ready = self.directory / "screen-ready"
        ready.write_text("locked\n")
        self.env = {"ONEMIND_SCREEN_READY": str(ready), "ONEMIND_DESKTOP_SWITCH_ID": OLD}

    def write(self, name, value):
        self.code["write_marker"](self.directory / name, value)

    def read(self, name):
        return self.code["marker"](self.directory / name)

    def test_switch_requires_both_markers_and_rejects_late_callback(self):
        hook = self.code["cleanup_for_switch"]
        with patch.dict(hook.__globals__, cleanup_managed_work=Mock(return_value=True)) as shared:
            cleanup = shared["cleanup_managed_work"]
            self.assertFalse(hook(self.env))
            self.write("desktop-switch-pending", OLD)
            self.assertFalse(hook(self.env))
            self.write("desktop-switch-accepted", NEW)
            self.assertFalse(hook(self.env))
            cleanup.assert_not_called()
            self.write("desktop-switch-accepted", OLD)
            self.assertTrue(hook(self.env))
            self.assertTrue(hook(self.env))
            cleanup.assert_called_once()
            self.write("desktop-switch-pending", NEW)
            self.write("desktop-switch-accepted", NEW)
            self.assertFalse(hook(self.env))
            cleanup.assert_called_once()

    def test_restart_during_end_keeps_old_work_covered_until_verified(self):
        observe = self.code["SeatEnd"]
        cover = Mock(return_value=True)
        cleanup = Mock(side_effect=[False, True])
        ended = {"state": "ended", "end": NEW}
        self.write("desktop-end-complete", OLD)
        observe(self.env).observe(ended, cover, cleanup)
        self.assertEqual(self.read("desktop-ending"), NEW)
        self.assertEqual(self.read("desktop-end-complete"), OLD)
        self.assertFalse(self.handoff["end_is_clear"](self.env["ONEMIND_SCREEN_READY"], NEW))
        observe(self.env).observe(ended, cover, cleanup)
        self.assertIsNone(self.read("desktop-ending"))
        self.assertEqual(self.read("desktop-end-complete"), NEW)
        self.assertTrue(self.handoff["end_is_clear"](self.env["ONEMIND_SCREEN_READY"], NEW))
        observe(self.env).observe(ended, cover, cleanup)
        self.assertEqual(cleanup.call_count, 2)
        (self.directory / "desktop-end-complete").unlink()
        observe(self.env).observe(ended, cover, cleanup)
        self.assertEqual(cleanup.call_count, 2)
        self.assertIsNone(self.read("desktop-end-complete"))

    def test_restart_after_slice_rotation_only_publishes_receipt(self):
        self.write("managed-app-scope", NEW)
        self.write("desktop-ending", NEW)
        cleanup = Mock()
        self.code["SeatEnd"](self.env).observe({"state": "ended", "end": NEW}, Mock(return_value=True), cleanup)
        cleanup.assert_not_called()
        self.assertEqual(self.read("desktop-end-complete"), NEW)

    def test_unknown_state_lock_and_same_person_return_preserve_work(self):
        observe = self.code["SeatEnd"](self.env)
        cover, cleanup = Mock(), Mock()
        for seat in (None, {"state": "ended"}, {"state": "live"}, {"state": "locked"}, {"state": "live"}):
            observe.observe(seat, cover, cleanup)
        cover.assert_not_called()
        cleanup.assert_not_called()

    def test_teardown_targets_the_old_scope_and_verifies_stop_and_disconnect(self):
        self.write("managed-app-scope", OLD)
        root, _, run = self.thunar_manager(Mock(returncode=0, stdout=b"active\n\nactive\n"), Mock(returncode=0),
                                           Mock(returncode=0, stdout=b"inactive\n\ninactive\n"), Mock(returncode=0))
        self.assertTrue(self.code["cleanup_managed_work"](self.directory, self.env, run, root))
        commands = [call.args[0] for call in run.call_args_list[2:]]
        scope = f"onemind-seat-{OLD}.slice"
        self.assertEqual(commands, [
            ["/usr/bin/systemctl", "--user", "show", "--property=ActiveState", "--value", scope, "thunar.service"],
            ["/usr/bin/systemctl", "--user", "stop", scope, "thunar.service"],
            ["/usr/bin/systemctl", "--user", "show", "--property=ActiveState", "--value", scope, "thunar.service"],
            self.code["DISCONNECT"],
            ["/usr/bin/flatpak", "list", "--app", "--columns=application"],
            ["/usr/bin/systemctl", "--user", "list-jobs", "--no-legend", "--no-pager"],
        ])

    def test_teardown_stops_the_slice_even_if_the_manager_reports_it_inactive(self):
        self.write("managed-app-scope", OLD)
        root, _, run = self.thunar_manager(Mock(returncode=0, stdout=b"inactive\n\ninactive\n"), Mock(returncode=5),
                                           Mock(returncode=0, stdout=b"inactive\n\ninactive\n"), Mock(returncode=0))
        self.assertTrue(self.code["cleanup_managed_work"](self.directory, self.env, run, root))
        self.assertEqual(run.call_args_list[3].args[0],
                         ["/usr/bin/systemctl", "--user", "stop", f"onemind-seat-{OLD}.slice", "thunar.service"])

    def test_teardown_stays_incomplete_if_the_service_owned_file_manager_remains_active(self):
        active = Mock(returncode=0, stdout=b"active\n")
        root, _, run = self.thunar_manager(active, Mock(returncode=0), active)
        self.assertFalse(self.code["cleanup_managed_work"](self.directory, self.env, run, root))
        self.assertEqual(run.call_count, 5)
        self.assertNotIn(self.code["DISCONNECT"], [call.args[0] for call in run.call_args_list])

    def test_inactive_or_failed_thunar_with_a_lingering_child_blocks_cleanup(self):
        for state in (b"inactive\n", b"failed\n"):
            with self.subTest(state=state):
                stopped = Mock(returncode=0, stdout=state)
                root, group, run = self.thunar_manager(stopped, Mock(returncode=0), stopped)
                group.mkdir(parents=True, exist_ok=True)
                (group / "cgroup.events").write_text("populated 1\n")
                self.assertFalse(self.code["cleanup_managed_work"](self.directory, self.env, run, root))
                self.assertEqual(run.call_count, 5)

    def test_failed_thunar_can_finish_when_its_group_is_empty_despite_a_stale_pid(self):
        failed = Mock(returncode=0, stdout=b"failed\n")
        root, group, run = self.thunar_manager(failed, Mock(returncode=5), failed, Mock(returncode=0))
        group.mkdir(parents=True)
        (group / "last-observed-pid").write_text("965\n")
        (group / "cgroup.events").write_text("populated 0\n")
        self.assertTrue(self.code["cleanup_managed_work"](self.directory, self.env, run, root))
        self.assertIn(self.code["DISCONNECT"], [call.args[0] for call in run.call_args_list])

    def test_clean_receipt_requires_no_installed_flatpak_or_pending_user_manager_job(self):
        quiet = Mock(returncode=0, stdout=b"inactive\n")
        for options in ({"apps": b"org.example.Office\n"}, {"jobs": b"123 synthetic.scope start waiting\n"}):
            with self.subTest(options=options):
                root, _, run = self.thunar_manager(quiet, Mock(returncode=0), quiet, Mock(returncode=0), **options)
                self.assertFalse(self.code["cleanup_managed_work"](self.directory, self.env, run, root))

    def test_late_escaped_scope_blocks_receipt_without_stopping_the_sibling(self):
        quiet = Mock(returncode=0, stdout=b"inactive\n\ninactive\n")
        self.write("managed-app-scope", OLD)
        root, thunar, run = self.thunar_manager(quiet, Mock(returncode=0), quiet, Mock(returncode=0))
        sibling = thunar.with_name("app-flatpak-org.example.Office-synthetic.scope")
        unrelated = root / "other-uid/app.slice/app-flatpak-org.example.Office-synthetic.scope"
        unrelated.mkdir(parents=True)
        (unrelated / "cgroup.events").write_text("populated 1\n")

        def disconnect_reactivates(*args, **kwargs):
            sibling.mkdir(parents=True)
            (sibling / "cgroup.events").write_text("populated 1\n")
            return Mock(returncode=0)

        answers = run.side_effect
        prefix = [next(answers) for _ in range(5)]
        run.side_effect = lambda argv, **kwargs: (disconnect_reactivates() if argv == self.code["DISCONNECT"]
                                                  else next(prefix_iter, Mock(returncode=0, stdout=b"", stderr=b"")))
        prefix_iter = iter(prefix)
        cleanup = lambda directory, env: self.code["cleanup_managed_work"](directory, env, run, root)
        self.code["SeatEnd"](self.env).observe({"state": "ended", "end": NEW}, Mock(return_value=True), cleanup)
        self.assertIsNone(self.read("desktop-end-complete"))
        self.assertEqual(self.read("desktop-ending"), NEW)
        self.assertEqual([call.args[0][3:] for call in run.call_args_list if call.args[0][2:3] == ["stop"]],
                         [[f"onemind-seat-{OLD}.slice", "thunar.service"]])
        self.assertEqual((unrelated / "cgroup.events").read_text(), "populated 1\n")

    def test_wrong_user_manager_blocks_cleanup_before_any_stop(self):
        root, _, run = self.thunar_manager(uid=os.getuid() + 1)
        self.assertFalse(self.code["cleanup_managed_work"](self.directory, self.env, run, root))
        self.assertEqual(run.call_count, 1)

    def test_no_flatpak_binary_still_requires_empty_managed_group_and_jobs(self):
        jobs = Mock(returncode=0, stdout=b"")

        def run(argv, **kwargs):
            if argv[0] == "/usr/bin/flatpak":
                raise FileNotFoundError
            return jobs

        root, thunar, _ = self.thunar_manager()
        parent = thunar.parent.parent
        self.assertTrue(self.code["desktop_quiescent"](parent, OLD, self.env, run))
        group = parent / "onemind.slice/onemind-seat.slice" / f"onemind-seat-{OLD}.slice"
        group.mkdir(parents=True)
        (group / "cgroup.events").write_text("populated 1\n")
        self.assertFalse(self.code["desktop_quiescent"](parent, OLD, self.env, run))

    def test_proven_recovery_finishes_end_without_restarting_or_cleaning_the_new_manager(self):
        cover, restart, cleanup = Mock(return_value=True), Mock(), Mock()
        ended = {"state": "ended", "end": NEW}
        seat = self.code["SeatEnd"](self.env, restart=restart)
        with patch.dict(self.code["SeatEnd"].observe.__globals__, recovered_seat=Mock(return_value=True)):
            seat.observe(ended, cover, cleanup)
        restart.assert_not_called()
        cleanup.assert_not_called()
        self.assertEqual(self.read("desktop-end-complete"), NEW)

    def test_recovery_receipt_requires_current_boot_exact_nonce_and_root_ownership(self):
        boot_id = self.directory / "boot-id"
        receipt = self.directory / "receipt"
        boot_id.write_text("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa\n")
        fingerprint = self.code["recovery_fingerprint"]
        recovered = self.code["recovered_seat"]
        trusted = Mock(st_mode=stat.S_IFREG | 0o644, st_uid=0)
        with patch.dict(fingerprint.__globals__, BOOT_ID_PATH=boot_id), patch("os.fstat", return_value=trusted):
            receipt.write_text(fingerprint(OLD))
            self.assertTrue(recovered(OLD, receipt))
            self.assertFalse(recovered(NEW, receipt))
            boot_id.write_text("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb\n")
            self.assertFalse(recovered(OLD, receipt))
            receipt.write_text(fingerprint(OLD))
            self.assertTrue(recovered(OLD, receipt))
            trusted.st_uid = 965
            self.assertFalse(recovered(OLD, receipt))

    def test_thunar_with_unreadable_membership_or_wrong_kill_mode_blocks_cleanup(self):
        inactive = Mock(returncode=0, stdout=b"inactive\n")
        for override in ({"kill_mode": "process"}, {"control_group": "/other.slice/thunar.service"}):
            with self.subTest(override=override):
                root, _, run = self.thunar_manager(inactive, **override)
                self.assertFalse(self.code["cleanup_managed_work"](self.directory, self.env, run, root))
                self.assertEqual(run.call_count, 2)
        root, group, run = self.thunar_manager(inactive)
        group.mkdir(parents=True)
        self.assertFalse(self.code["cleanup_managed_work"](self.directory, self.env, run, root))

    def test_thunar_override_is_loaded_only_by_the_screen_user_manager(self):
        screen_uid = 965
        accounts = ROOT / "onemind/usr/lib/sysusers.d/onemind-kiosk.conf"
        declarations = [line.split()[:3] for line in accounts.read_text().splitlines()]
        self.assertIn(["u", "onemind-kiosk", str(screen_uid)], declarations)
        layer = ROOT / "desktop-pc/etc"
        manager = layer / "systemd/system" / f"user@{screen_uid}.service.d" / "20-onemind-screen-units.conf"
        units = layer / "onemind/screen-user-units"
        self.assertIn("Environment=SYSTEMD_UNIT_PATH=/etc/onemind/screen-user-units:", manager.read_text().splitlines())
        self.assertIn("KillMode=control-group",
                      (units / "thunar.service.d/20-onemind-seat.conf").read_text().splitlines())

    def test_launches_refused_while_switching_without_a_marker_and_during_ending(self):
        launch = self.launch["launch"]
        seat = Mock(side_effect=[None, {"state": "switching"}, {"state": "switching"}, {"state": "locked"},
                                 {"state": "live", "owner": False}, {"state": "live", "owner": True}])
        with patch.dict(launch.__globals__, launch_seat=seat), patch("subprocess.run") as process:
            for app in ("browser", "browser", "files", "files", "terminal"):
                with self.assertRaises(SystemExit):
                    launch(app, [], self.env)
            process.assert_not_called()
            self.write("desktop-ending", OLD)
            with self.assertRaises(SystemExit):
                launch("terminal", [], self.env)
            process.assert_not_called()
            self.assertEqual(seat.call_count, 5)

    def test_a_native_denial_only_notifies_on_explicit_waiting_fallback(self):
        require = self.launch["require_live"]
        reply = Mock()
        note = Mock()
        with patch.dict(require.__globals__, launch_seat=reply, write_note=note):
            for verdict in (None, {"state": "switching", "fallback": True}, {"state": "ended", "fallback": True},
                            {"state": "locked", "fallback": True}, {"state": "waiting"},
                            {"state": "live", "owner": False, "fallback": True}):
                reply.return_value = verdict
                with self.assertRaises(SystemExit):
                    require(self.env, owner=True, recovery=True)
            note.assert_not_called()
            reply.return_value = {"state": "waiting", "fallback": True}
            with self.assertRaises(SystemExit):
                require(self.env, recovery=True)
            self.assertEqual(note.call_count, 1)
            self.assertRegex(note.call_args.args[1], r"^person [0-9]{19}\n$")

    def test_opening_a_file_drops_when_the_seat_changes_before_dispatch(self):
        launch = self.launch["launch"]
        moved = dict(LIVE, launch_generation=NEW)
        with patch.dict(launch.__globals__, launch_seat=Mock(side_effect=[LIVE, moved])), patch("subprocess.run") as run:
            self.assertEqual(launch("files", ["/synthetic/sample"], self.env), 1)
            run.assert_not_called()
        with (patch.dict(launch.__globals__, launch_seat=Mock(return_value=LIVE)),
              patch("subprocess.run", return_value=Mock(returncode=0)) as run):
            self.assertEqual(launch("files", ["/synthetic/sample"], self.env), 0)
            self.assertEqual(run.call_args_list[0].args[0][-3:], ["/usr/bin/thunar", "--", "/synthetic/sample"])

    def test_approved_flatpak_drops_when_its_final_check_cannot_be_made(self):
        receive = self.launch["flatpak_request"]
        note = Mock()
        with (patch.dict(receive.__globals__, read_launch_request=Mock(return_value=("org.gimp.GIMP", "42", OLD)),
                         launch_seat=Mock(side_effect=[LIVE, None]), write_note=note),
              patch("subprocess.run") as run):
            receive(dict(self.env, XDG_RUNTIME_DIR=str(self.directory)))
            run.assert_not_called()
            self.assertEqual(note.call_args.args[1], "42 failed\n")

    def test_a_queued_dashboard_window_cannot_start_under_a_new_seat(self):
        reopen = self.launch["reopen_dashboard"]
        old_browser = Mock()
        old_browser.poll.return_value = 0
        start = Mock()
        marker = self.directory / "dashboard-open-request"
        marker.write_text(OLD)
        moved = dict(LIVE, launch_generation=NEW)
        with patch.dict(reopen.__globals__, launch_seat=Mock(side_effect=[LIVE, moved])):
            self.assertIs(reopen(marker, old_browser, self.directory / "profile", self.env, start), old_browser)
            start.assert_not_called()

    def test_a_skipped_service_condition_cannot_acknowledge_an_open(self):
        launch = self.launch["launch"]
        condition = self.launch["check_launch"]
        reply = Mock(return_value=LIVE)
        inspected = []

        def manager(argv, **options):
            inspected.append(argv)
            if argv[0] == "/usr/bin/systemd-run":
                check = next(arg for arg in argv if arg.startswith("--property=ExecCondition=")).split()
                reply.return_value = dict(LIVE, launch_generation=NEW)
                self.assertEqual(condition(options["env"], *check[-3:]), 1)
                return Mock(returncode=0)  # systemd skips conditions without failing the start job
            return Mock(returncode=3 if "is-active" in argv else 0)

        with patch.dict(launch.__globals__, launch_seat=reply), patch("subprocess.run", side_effect=manager):
            self.assertEqual(launch("browser", [], self.env), 1)
        self.assertIn("is-active", inspected[1])
        self.assertIn("stop", inspected[2])

    def test_a_pending_unit_cannot_start_after_the_admission_is_withdrawn(self):
        args = []
        launch = self.launch["launch"]
        condition = self.launch["check_launch"]

        def manager(argv, **options):
            if argv[0] == "/usr/bin/systemd-run":
                check = next(arg for arg in argv if arg.startswith("--property=ExecCondition=")).split()
                args.extend(check[-3:])
                raise subprocess.TimeoutExpired(argv, options["timeout"])
            self.assertIn("stop", argv)
            return Mock(returncode=0)

        with patch.dict(launch.__globals__, launch_seat=Mock(return_value=LIVE)), patch("subprocess.run", side_effect=manager):
            self.assertEqual(launch("browser", [], self.env), 1)
            self.assertEqual(condition(self.env, *args), 1)

    def test_held_condition_requires_the_same_live_generation_and_admission(self):
        check = self.launch["check_launch"]
        attempt = "c" * 32
        self.write(f"managed-start-{attempt}", OLD)
        reply = Mock(side_effect=[{"state": "locked"}, LIVE])
        with patch.dict(check.__globals__, launch_seat=reply):
            self.assertEqual(check(self.env, attempt, OLD, "person"), 1)
            self.assertEqual(check(self.env, attempt, OLD, "person"), 0)

        def withdrawn_while_waiting(_env):
            self.write(f"managed-start-{attempt}", NEW)
            return LIVE

        with patch.dict(check.__globals__, launch_seat=withdrawn_while_waiting):
            self.assertEqual(check(self.env, attempt, OLD, "person"), 1)
