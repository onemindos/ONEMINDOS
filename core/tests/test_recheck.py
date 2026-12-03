"""Market 3.0 task 8: the daily re-check and the update watch of installed catalogue apps.

The scanner is a stand-in for imagescan.KubeJobImageScanner (its Jobs are tested in test_image_fetch.py);
the clock is the fixture clock, so every timer is tested without sleeping.
"""

import gzip
import json
from datetime import timedelta

import pytest

from conftest import OWNER
from onemind_core.appstore.imagescan import ScanError, fixable_critical
from onemind_core.appstore.recheck import version_key
from test_box_scan import REF_A, DIGEST_A, FakeScanner, approve, request, stale  # noqa: F401  (stale is a fixture)


class Scanner(FakeScanner):
    def __init__(self, infected=0):
        super().__init__(infected=infected)
        self.ids, self.rematches, self.broken = [], 0, False

    def rematch_sbom(self, sbom_gz):
        self.rematches += 1
        assert json.loads(gzip.decompress(sbom_gz))["bomFormat"] == "CycloneDX"
        if self.broken:
            raise ScanError("the SBOM match did not finish: no database")
        return list(self.ids)


@pytest.fixture
def box(client, clock, executor, stale):  # noqa: F811
    """uptime-kuma installed through the real approval, with its box scan and SBOM stored."""
    scanner = client.app.state.appstore.image_scanner = Scanner()
    r = approve(client, request(client, clock))
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    return client.app.state.appstore, scanner


def app_row(client):
    return next(a for a in client.get("/v1/apps", headers=OWNER).json() if a["id"] == "uptime-kuma")


def alerts(client, kind):
    return [a for a in client.get("/v1/alerts", headers=OWNER).json() if a["type"] == kind and a["state"] != "resolved"]


def stops(client):
    return [a for a in client.get("/v1/actions", headers=OWNER).json() if a["type"] == "app.stop"]


def test_the_timer_runs_each_job_once_per_period(client, clock, box):
    store, scanner = box
    assert store.recheck.run_due(clock.now) == ["daily", "weekly"]  # never run: both are due
    assert store.recheck.run_due(clock.now + timedelta(hours=1)) == []
    clock.advance(86400)
    assert store.recheck.run_due(clock.now) == ["daily"]
    clock.advance(6 * 86400)
    assert store.recheck.run_due(clock.now) == ["daily", "weekly"]
    assert scanner.rematches == 3 and len(scanner.calls) == 3  # one install scan, two weekly scans


def test_a_new_fixable_critical_needs_attention_and_does_not_stop_the_app(client, clock, box, executor):
    store, scanner = box
    before = len(executor.calls)
    assert app_row(client)["attention"] == []
    scanner.ids = ["CVE-2026-0001"]
    store.recheck.run_due(clock.now)
    row = app_row(client)
    assert row["status"] == "installed" and row["installed"] is True  # still running
    assert [(a["kind"], a["since"]) for a in row["attention"]] == [("cve", row["attention"][0]["since"])]
    assert "CVE-2026-0001" in row["attention"][0]["detail"]
    assert len(executor.calls) == before and stops(client) == []  # nothing was stopped, removed or updated
    assert len(alerts(client, "app.needs_attention")) == 1
    clock.advance(86400)
    store.recheck.run_due(clock.now)  # the same CVE tomorrow is not news
    assert len(alerts(client, "app.needs_attention")) == 1
    scanner.ids = []  # a fixed image or an updated database: the app is fine again
    clock.advance(86400)
    store.recheck.run_due(clock.now)
    assert app_row(client)["attention"] == []


def test_a_match_that_could_not_finish_changes_nothing_and_is_retried(client, clock, box, settings):
    store, scanner = box
    scanner.broken = True
    assert store.recheck.run_due(clock.now) == ["weekly"]  # daily did not finish: not recorded
    assert app_row(client)["attention"] == [] and "app.recheck.unavailable" in settings.audit_path.read_text()
    scanner.broken, scanner.ids = False, ["CVE-2026-0002"]
    assert store.recheck.run_due(clock.now + timedelta(hours=1)) == ["daily"]  # the next poll tries again
    assert [a["kind"] for a in app_row(client)["attention"]] == ["cve"]


def test_weekly_malware_offers_isolation_but_never_stops_the_app(client, clock, box, executor):
    store, scanner = box
    scanner.infected = 2
    store.recheck.run_due(clock.now)
    row = app_row(client)
    assert row["status"] == "installed" and [a["kind"] for a in row["attention"]] == ["malware"]
    assert "2 malware hit(s)" in row["attention"][0]["detail"]
    alert = alerts(client, "app.malware_found")[0]
    r = client.get(f"/v1/alerts/{alert['id']}", headers=OWNER)
    assert r.status_code == 200
    fix = client.get(f"/v1/alerts/{alert['id']}", headers=OWNER).json().get("fix")
    assert fix and fix["type"] == "app.stop" and fix["params"] == {"app_id": "uptime-kuma"}  # an offer
    assert stops(client) == []  # nobody asked for it yet: it waits for the owner
    rows = store.repo.image_scans()
    assert rows[(DIGEST_A, "amd64")].entry["clamav"]["infected"] == 2 and rows[(DIGEST_A, "amd64")].scanned_at == clock.now


def test_a_weekly_scan_that_could_not_finish_keeps_the_old_record(client, clock, box):
    store, scanner = box
    scanner.result = "unavailable"
    assert store.recheck.run_due(clock.now) == ["daily"]
    assert store.repo.image_scans()[(DIGEST_A, "amd64")].result == "pass"
    assert app_row(client)["attention"] == []


def test_track_watch_tells_once_per_version_and_stops_when_updated(client, clock, box):
    store, _ = box
    gw = store.gw
    gw.repo.set_runtime("uptime-kuma", clock.now, version="0.9.0")  # installed older than the catalogue's
    store.recheck.run_due(clock.now)
    [alert] = alerts(client, "app.update_available")
    assert "0.9.0" in alert["body"] and app_row(client)["attention"] == []  # an update is not "needs attention"
    clock.advance(86400)
    store.recheck.run_due(clock.now)
    assert len(alerts(client, "app.update_available")) == 1
    gw.repo.set_runtime("uptime-kuma", clock.now, version=app_row(client)["version"])
    clock.advance(86400)
    store.recheck.run_due(clock.now)
    assert alerts(client, "app.update_available") == []


def test_no_scanner_means_no_scan_and_no_error(client, clock, executor, stale):
    approve(client, request(client, clock))  # the repository's fresh-enough path is not needed: just run the timer
    store = client.app.state.appstore
    assert store.recheck.run_due(clock.now) == ["daily", "weekly"]
    assert store.repo.watch() == {}


def test_version_key_never_guesses():
    assert version_key("v1.2.3") == (1, 2, 3) and version_key("2.5") == (2, 5)
    assert version_key("2.5.12-rc1") is None and version_key("latest") is None and version_key(None) is None


def test_fixable_critical_reads_trivy_json():
    raw = "log line\n" + json.dumps({"SchemaVersion": 2, "Results": [{"Vulnerabilities": [
        {"VulnerabilityID": "CVE-1", "Severity": "CRITICAL", "FixedVersion": "1.1"},
        {"VulnerabilityID": "CVE-2", "Severity": "CRITICAL"},               # no fix: not fixable
        {"VulnerabilityID": "CVE-3", "Severity": "HIGH", "FixedVersion": "2"},
        {"VulnerabilityID": "CVE-1", "Severity": "CRITICAL", "FixedVersion": "1.1"}]}]})
    assert fixable_critical(raw) == ["CVE-1"]
    for bad in ("", "no json", "{}"):
        with pytest.raises(ScanError):
            fixable_critical(bad)
