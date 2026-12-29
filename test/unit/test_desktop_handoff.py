# SPDX-License-Identifier: Apache-2.0
"""Native handoff tests. No compositor, browser, or user programs run here."""

import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

SOURCE = (Path(__file__).resolve().parents[2] /
          "os/rootfs/layers/desktop-pc/usr/lib/onemind/onemind_screen_handoff.py")
SPEC = importlib.util.spec_from_file_location("screen_handoff", SOURCE)
handoff = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(handoff)
NONCE, CODE = "a" * 32, "b" * 22 + "c" * 21


class DesktopHandoff(unittest.TestCase):
    def test_switch_installs_both_markers_before_cleanup_and_retries_the_same_nonce(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            env = {"ONEMIND_SCREEN_READY": str(root / "screen-ready")}
            pending = root / "desktop-switch-pending"
            accepted = root / "desktop-switch-accepted"
            calls = []

            def request(path, body=None):
                calls.append(path)
                return (200, {"switch": NONCE}) if path == handoff.STATE else (204, {})

            def cleanup(native):
                calls.append("closed")
                self.assertEqual(native["ONEMIND_DESKTOP_SWITCH_ID"], NONCE)
                self.assertEqual(pending.read_text(), NONCE)
                self.assertEqual(accepted.read_text(), NONCE)
                return calls.count("closed") == 2

            self.assertFalse(handoff.prepare_switch(env, NONCE, CODE, cleanup, request))
            self.assertTrue(pending.exists() and accepted.exists())
            self.assertTrue(handoff.prepare_switch(env, NONCE, CODE, cleanup, request))
            self.assertEqual(calls, [handoff.STATE, "closed", handoff.STATE, "closed", handoff.CLEANUP])
            self.assertFalse(pending.exists() or accepted.exists())

    def test_a_late_callback_never_cleans_the_new_switch(self):
        with TemporaryDirectory() as tmp:
            env = {"ONEMIND_SCREEN_READY": str(Path(tmp) / "screen-ready")}
            self.assertFalse(handoff.prepare_switch(
                env, NONCE, CODE, lambda _: self.fail("unexpected cleanup"),
                lambda *_: (200, {"switch": "c" * 32}),
            ))

    def test_an_unfinished_end_or_a_stale_receipt_keeps_the_lock_covered(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ready = root / "screen-ready"
            receipt = root / "desktop-end-complete"
            ending = root / "desktop-ending"
            self.assertFalse(handoff.end_is_clear(ready, NONCE))
            receipt.write_text("c" * 32)
            self.assertFalse(handoff.end_is_clear(ready, NONCE))
            receipt.write_text(NONCE)
            ending.write_text(NONCE)
            self.assertFalse(handoff.end_is_clear(ready, NONCE))
            self.assertFalse(handoff.end_is_clear(ready))
            ending.unlink()
            self.assertTrue(handoff.end_is_clear(ready, NONCE))
            self.assertEqual(receipt.read_text(), NONCE)

    def test_form_only_contains_its_half_and_the_supervisor_receives_the_other_half(self):
        with TemporaryDirectory() as tmp:
            form = Path(tmp) / "handoff" / "start.html"
            steps = iter([handoff.OPEN, handoff.STATE])

            def request(path, body=None, **_kw):
                self.assertEqual(path, next(steps))
                if path == handoff.OPEN:
                    self.assertFalse(form.exists())
                    self.assertEqual(body, "grant=" + CODE)
                    return 204, {}
                self.assertEqual(form.stat().st_mode & 0o777, 0o600)
                self.assertEqual(form.parent.stat().st_mode & 0o777, 0o700)
                html = form.read_text()
                self.assertIn(f'<input type=hidden name=grant value="{CODE[:22]}">', html)
                self.assertIn(f'action="http://localhost:8080{handoff.REDEEM}" method="post"', html)
                self.assertIn("history.replaceState", html)
                self.assertIn("if (/^[A-Za-z0-9_-]{21}$/.test(tail))", html)
                self.assertNotIn(CODE[22:], html)
                self.assertNotIn(CODE, html)
                tail = handoff.handoff_tail(form)
                self.assertEqual(tail.stat().st_mode & 0o777, 0o600)
                info = form.stat()
                stamp = info.st_ino, info.st_mtime_ns
                url, profile = handoff.private_launch(form, stamp, lambda: 100)
                self.assertEqual(url, form.as_uri() + "#" + CODE[22:])
                self.assertNotIn(CODE[:22], url)
                self.assertEqual(profile, NONCE)
                self.assertFalse(tail.exists())
                with self.assertRaises(OSError):
                    handoff.private_launch(form, stamp, lambda: 100)
                return 200, {"pending": False}

            self.assertTrue(handoff.deliver(CODE, 125, NONCE, form, request, lambda: 100))
            self.assertFalse(form.exists())
            self.assertFalse(handoff.handoff_tail(form).exists())
            self.assertFalse(form.with_suffix(".profile").exists())

    def test_expiry_removes_both_parts_and_does_not_send_another_open(self):
        with TemporaryDirectory() as tmp:
            form = Path(tmp) / "handoff" / "start.html"
            current, paths = [100.0], []

            def request(path, body=None, **_kw):
                paths.append(path)
                if path == handoff.OPEN:
                    return 204, {}
                current[0] = 125.0
                return 200, {"pending": True}

            self.assertTrue(handoff.deliver(CODE, 125, NONCE, form, request, lambda: current[0]))
            self.assertEqual(paths, [handoff.OPEN, handoff.STATE])
            self.assertFalse(form.exists())
            self.assertFalse(handoff.handoff_tail(form).exists())
            self.assertFalse(form.with_suffix(".profile").exists())

    def test_ordinary_policy_preserves_file_dialogs_and_restricts_only_the_handoff(self):
        onemind = SOURCE.parents[4] / "onemind"
        ordinary = json.loads((onemind / "etc/chromium/policies/managed/onemind-kiosk.json").read_text())
        dashboard = json.loads((onemind / "usr/lib/onemind/chromium-kiosk/onemind-kiosk.json").read_text())
        self.assertNotIn("AllowFileSelectionDialogs", ordinary)
        self.assertEqual(ordinary["URLBlocklist"], [handoff.FORM.as_uri()])
        self.assertFalse(dashboard["AllowFileSelectionDialogs"])
        self.assertIn(handoff.FORM.as_uri(), dashboard["URLAllowlist"])


    def abandoned_pair(self, form, *, deadline=125, partial=False):
        handoff.private_directory(form.parent)
        targets = (form, handoff.handoff_tail(form), form.with_suffix(".profile"))
        rows = []
        for i, (target, content) in enumerate(zip(targets, ("inert document", CODE[22:], NONCE))):
            staged = form.with_name(f".stage-{i:08d}")
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            with os.fdopen(os.open(staged, flags, 0o600), "w") as file:
                file.write(content)
                info = os.fstat(file.fileno())
            rows.append((staged.name, info.st_dev, info.st_ino))
            if not partial or i == 1:
                staged.rename(target)
        handoff.write_marker(form.with_name(".issuance"), json.dumps({"deadline": deadline, "files": rows}))
        return targets

    def test_interrupted_publisher_is_retired_before_next_successful_handoff(self):
        with TemporaryDirectory() as tmp:
            form = Path(tmp) / "handoff" / "start.html"
            form, tail, tag = self.abandoned_pair(form)
            old = form.stat()
            unrelated = form.with_name("unrelated")
            unrelated.write_text("inert")

            def request(path, body=None, **_kwargs):
                if path == handoff.OPEN:
                    return 204, {}
                with self.assertRaises(OSError):
                    handoff.private_launch(form, (old.st_ino, old.st_mtime_ns), lambda: 110)
                self.assertTrue(tail.exists())
                info = form.stat()
                url, profile = handoff.private_launch(form, (info.st_ino, info.st_mtime_ns), lambda: 110)
                self.assertEqual((url[len(form.as_uri()):], profile), ("#" + CODE[22:], NONCE))
                return 200, {"pending": False}

            self.assertTrue(handoff.deliver(CODE, 135, NONCE, form, request, lambda: 110))
            self.assertFalse(any(item.exists() for item in (form, tail, tag)))
            self.assertEqual(unrelated.read_text(), "inert")

    def test_restart_retires_only_expired_known_partial_issuance_without_live_publisher(self):
        with TemporaryDirectory() as tmp:
            form = Path(tmp) / "handoff" / "start.html"
            _, tail, _ = self.abandoned_pair(form, partial=True)
            self.assertFalse(handoff.expire_abandoned(form, lambda: 124))
            with handoff.publication_lock(form, ".publisher"):
                self.assertFalse(handoff.expire_abandoned(form, lambda: 125))
                self.assertTrue(tail.exists())
            self.assertTrue(handoff.expire_abandoned(form, lambda: 125))
            self.assertFalse(tail.exists())
            self.assertEqual(list(form.parent.glob(".stage-*")), [])

    def test_interrupted_cleanup_denies_changed_or_unknown_files_without_removing_any(self):
        with TemporaryDirectory() as tmp:
            form = Path(tmp) / "handoff" / "start.html"
            _, tail, tag = self.abandoned_pair(form)
            unrelated = form.with_name("unrelated")
            unrelated.write_text("inert")
            tail.unlink()
            tail.symlink_to(unrelated)
            self.assertFalse(handoff.expire_abandoned(form, lambda: 125))
            self.assertTrue(form.exists() and tail.is_symlink() and tag.exists())
            self.assertEqual(unrelated.read_text(), "inert")
            with patch.object(handoff.os, "geteuid", return_value=-1):
                self.assertFalse(handoff.expire_abandoned(form, lambda: 125))

    def test_late_supervisor_cannot_consume_expired_pair(self):
        with TemporaryDirectory() as tmp:
            form = Path(tmp) / "handoff" / "start.html"
            _, tail, _ = self.abandoned_pair(form)
            info = form.stat()
            with self.assertRaises(OSError):
                handoff.private_launch(form, (info.st_ino, info.st_mtime_ns), lambda: 125)
            self.assertTrue(tail.exists())
            self.assertTrue(handoff.expire_abandoned(form, lambda: 125))

    def test_restarted_compositor_does_not_consume_a_leftover_form(self):
        with TemporaryDirectory() as tmp:
            form = Path(tmp) / "handoff" / "start.html"
            old, new = "onemind-desktop-old", "onemind-desktop-new"

            def request(path, body=None, **_kwargs):
                if path == handoff.OPEN:
                    return 204, {}
                info = form.stat()
                stamp = info.st_ino, info.st_mtime_ns
                with self.assertRaises(OSError):
                    handoff.private_launch(form, stamp, lambda: 100, seat=new)
                self.assertTrue(handoff.handoff_tail(form).is_file())
                self.assertEqual(handoff.private_launch(form, stamp, lambda: 100, seat=old)[1], NONCE)
                return 200, {"pending": False}

            self.assertTrue(handoff.deliver(CODE, 125, NONCE, form, request, lambda: 100, seat=old))
