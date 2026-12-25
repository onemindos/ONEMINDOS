# SPDX-License-Identifier: Apache-2.0
"""Nothing unscanned runs (§10.3), on every path that can approve an app install or update.

2026-12-13: ntfy's shipped scan.json expired (7 days) and two hosted e2e-systemd runs approved ntfy in about a second.
It was not a bypass: verify.sh had filed its own ntfy request minutes earlier, the request ran the on-box scan
(boxscan.ensure at "request"), that scan passed and stored a box record, and the later approval reused it. Its twin
on the R530 refused, because freshclam failed there. These tests pin the rule for each entry point, so a later change
cannot open one: an expired record with a scan that fails, or cannot run, or no on-box scanner at all, is refused.

Entry points: the owner's approval of app.install and app.update (POST /v1/actions/{id}/approve), a kit's one
approval (kit.install), and a standing approval (the auto-update rule), plus the scan-age edge itself.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from conftest import make_client, owner_approve, write_scan
from test_app_autoupdate import NIGHT, actions, ready_to_update, turn
from test_box_scan import FakeScanner, approve, request, use, with_image
from test_kit_install import FIRST, SECOND, PerApp, file_kit, put_kit, status

from onemind_core.scan import MAX_AGE, ScanRecord, scan_problem

EXPIRED = MAX_AGE + timedelta(seconds=1)


@pytest.fixture
def expired(settings, clock):
    """uptime-kuma pins one image by digest and its shipped scan.json passed 7 days and 1 second ago."""
    app_dir = settings.apps_dir / "uptime-kuma"
    with_image(app_dir)
    write_scan(app_dir, clock.now - EXPIRED)
    return app_dir


# ---- the age rule itself ------------------------------------------------------------------------------------------

def test_a_pass_one_second_past_seven_days_is_refused_whatever_its_utc_offset(clock):
    at = clock.now - EXPIRED
    for tz in (UTC, timezone(timedelta(hours=-5)), timezone(timedelta(hours=9, minutes=30))):
        problem = scan_problem("ntfy", ScanRecord(scanned_at=at.astimezone(tz), result="pass"), clock.now)
        assert problem is not None and "7 days" in problem, tz
    assert scan_problem("ntfy", ScanRecord(scanned_at=clock.now - MAX_AGE, result="pass"), clock.now) is None


def test_the_shipped_ntfy_record_was_refused_after_its_expiry():
    scanned = datetime(2026, 12, 6, 19, 0, 41, tzinfo=UTC)  # apps/ntfy/scan.json, as shipped
    rec = ScanRecord(scanned_at=scanned, result="pass")
    assert scan_problem("ntfy", rec, datetime(2026, 12, 13, 19, 0, 41, tzinfo=UTC)) is None
    for at in (datetime(2026, 12, 13, 19, 35, tzinfo=UTC), datetime(2026, 12, 13, 20, 11, tzinfo=UTC)):
        assert scan_problem("ntfy", rec, at) is not None


# ---- owner approval: app.install and app.update -------------------------------------------------------------------

@pytest.mark.parametrize("type_", ["app.install", "app.update"])
def test_expired_record_and_a_failed_box_scan_refuse(client, clock, executor, expired, type_):
    if type_ == "app.update":
        _installed(client, clock, expired)
    scanner = use(client, FakeScanner("fail", "x: 0 fixable CRITICAL, 0 secret(s), 1 malware hit(s)", infected=1))
    before = list(executor.calls)
    r = approve(client, request(client, clock, key="up", type_=type_))
    assert r.status_code == 409 and r.json()["error"] == "stale_precondition", r.text
    assert scanner.calls and executor.calls == before


@pytest.mark.parametrize("type_", ["app.install", "app.update"])
def test_expired_record_and_a_scan_that_cannot_finish_refuse(client, clock, executor, expired, type_):
    if type_ == "app.update":
        _installed(client, clock, expired)
    use(client, FakeScanner("unavailable", "ClamAV signature update failed: ERROR: Initialization error!"))
    before = list(executor.calls)
    r = approve(client, request(client, clock, key="up", type_=type_))
    assert r.status_code == 409 and r.json()["reason"] == "scan_unavailable", r.text
    assert "ClamAV signature update failed" in r.json()["message"]
    assert executor.calls == before and client.app.state.appstore.repo.image_scans() == {}


@pytest.mark.parametrize("type_", ["app.install", "app.update"])
def test_expired_record_and_no_on_box_scanner_refuse(client, clock, executor, expired, type_):
    if type_ == "app.update":
        _installed(client, clock, expired)
    before = list(executor.calls)  # the default scanner has no scan_digest: nothing can refresh the record
    r = approve(client, request(client, clock, key="up", type_=type_))
    assert r.status_code == 409 and "7 days" in r.json()["message"], r.text
    assert executor.calls == before


def test_a_scan_that_passed_at_request_is_what_lets_the_quick_approval_through(client, clock, executor, settings,
                                                                                expired):
    """The CI case: the request scanned and passed, so the approval a moment later needs no second scan. When the
    request's scan could not finish, the approval tries again and refuses: speed alone never means a skipped scan."""
    scanner = use(client, FakeScanner("unavailable", "freshclam failed"))
    first = request(client, clock, key="a")
    clock.advance(2)
    assert approve(client, first).json()["reason"] == "scan_unavailable"
    assert len(scanner.calls) == 2  # at request and again at approval
    scanner.result = "pass"
    second = request(client, clock, key="b")
    clock.advance(2)
    assert approve(client, second).json()["state"] == "succeeded"
    assert len(scanner.calls) == 3  # the pass from the request is reused once, within its 7 days
    assert '"event":"app.scanned"' in settings.audit_path.read_text().replace(" ", "")


def _installed(client, clock, app_dir):
    """Install the app while its record is fresh, then let the record expire again."""
    write_scan(app_dir, clock.now - timedelta(hours=1))
    assert approve(client, request(client, clock, key="first")).json()["state"] == "succeeded"
    write_scan(app_dir, clock.now - EXPIRED)


# ---- a kit's one approval -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("result", ["fail", "unavailable"])
def test_a_kit_member_with_an_expired_record_and_no_passing_box_scan_fails_the_kit(settings, clock, result):
    put_kit(settings)
    with_image(settings.apps_dir / SECOND)
    ex = PerApp()
    c = make_client(settings, clock, ex)
    with c:
        c.app.state.actions.spawn = lambda fn: fn()
        a = file_kit(c).json()
        write_scan(settings.apps_dir / SECOND, clock.now - EXPIRED)  # after the request, before approval
        scanner = use(c, FakeScanner(result, "freshclam failed" if result == "unavailable" else "x: 1 malware hit(s)",
                                     infected=1))
        r = owner_approve(c, a["id"])
        assert r.status_code == 409 and r.json()["reason"] == "kit_member_refused", r.text
        assert scanner.calls and ex.calls == [] and status(c, FIRST) == status(c, SECOND) == "not_installed"


# ---- a standing approval (the auto-update rule) -------------------------------------------------------------------

@pytest.mark.rules_may_fire
@pytest.mark.parametrize("result", ["fresh", None, "fail", "unavailable"])
def test_auto_update_never_runs_an_update_whose_record_expired(settings, clock, result):
    """`fresh` is the control: the same rule, window and app update by themselves when the record is in date."""
    with make_client(settings, clock) as c:
        ready_to_update(c, clock, settings)
        r = turn(c, True)
        assert r.status_code == 200, r.text
        app_dir = settings.apps_dir / "uptime-kuma"
        with_image(app_dir)
        write_scan(app_dir, NIGHT - (timedelta(hours=1) if result == "fresh" else EXPIRED))
        if result not in (None, "fresh"):
            use(c, FakeScanner(result, "freshclam failed", infected=1))
        c.app.state.app_autoupdate.tick()
        done = [u for u in actions(c, "app.update") if u["state"] == "succeeded"]
        assert len(done) == (1 if result == "fresh" else 0), actions(c, "app.update")
