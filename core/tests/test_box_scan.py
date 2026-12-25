# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 3 (PR #1486, Market 2.0 tasks 1-2): the box scans an official app itself when its CI
scan record is stale, and keeps one record per image digest.

The gate does not change (scan.py: a pass at most 7 days old, owner approval, tier blocked, licence):
these tests prove a stale CI record stops blocking once the box has scanned the exact digests, and
that a failed or impossible box scan still blocks with a clear reason. The scanner is a stand-in for
imagescan.KubeJobImageScanner.scan_digest (its Jobs are tested in test_image_fetch.py).
"""

import gzip
import json
from datetime import timedelta

import pytest

from conftest import OWNER, action_body, write_scan
from onemind_core.appstore.boxscan import app_record
from onemind_core.appstore.store import ImageScan
from onemind_core.scan import ScanRecord, pick_scan

DIGEST_A = "sha256:" + "a" * 64
DIGEST_B = "sha256:" + "b" * 64
REF_A = f"docker.io/louislam/uptime-kuma@{DIGEST_A}"
REF_B = f"docker.io/louislam/uptime-kuma@{DIGEST_B}"
SBOM = gzip.compress(json.dumps({"bomFormat": "CycloneDX", "components": [{"name": "busybox"}]}).encode())


class FakeScanner:
    """Answers like KubeJobImageScanner.scan_digest: (pass | fail | unavailable, detail, record)."""

    name, arch = "onbox-trivy", "amd64"

    def __init__(self, result="pass", detail="1 image(s): no fixable CRITICAL vulnerability, no secret", infected=0):
        self.result, self.detail, self.infected, self.calls = result, detail, infected, []

    def scan_digest(self, ref, arch):
        self.calls.append((ref, arch))
        if self.result == "unavailable":
            return "unavailable", self.detail, None
        entry = {"ref": ref, "trivy": {"critical_fixable": 0}, "secrets": 0,
                 "clamav": {"infected": self.infected, "signatures": "clamav-1.4.6-8700000"}}
        return self.result, self.detail, {"arch_digest": "sha256:" + "c" * 64, "entry": entry, "sbom": SBOM}

    def scan(self, images):  # the community-source protocol; the box scan never uses it
        raise AssertionError("official apps are scanned per digest")


def with_image(app_dir, ref=REF_A):
    """Give the fixture app one digest-pinned image, so the box has something to scan."""
    (app_dir / "manifests" / "deployment.yaml").write_text(f"""\
apiVersion: apps/v1
kind: Deployment
metadata: {{name: web}}
spec:
  selector: {{matchLabels: {{app: web}}}}
  template:
    metadata: {{labels: {{app: web}}}}
    spec:
      containers:
        - name: web
          image: {ref}
""")
    (app_dir / "manifests" / "kustomization.yaml").write_text("resources: [deployment.yaml]\n")


@pytest.fixture
def stale(settings, clock):
    app_dir = settings.apps_dir / "uptime-kuma"
    with_image(app_dir)
    write_scan(app_dir, clock.now - timedelta(days=8))  # the CI record is a week and a day old
    return app_dir


def use(client, scanner):
    client.app.state.appstore.image_scanner = scanner
    return scanner


def request(client, clock, key="k1", type_="app.install"):
    r = client.post("/v1/actions", json=action_body(clock, key=key, type_=type_), headers=OWNER)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def approve(client, action_id):
    return client.post(f"/v1/actions/{action_id}/approve", headers=OWNER)


def catalog_scan(client):
    apps = client.get("/v1/apps", headers=OWNER).json()
    return next(a for a in apps if a["id"] == "uptime-kuma")["scan"]


def iso(dt):
    return dt.isoformat().replace("+00:00", "Z")


def test_market_only_offers_a_stale_request_with_a_box_scanner(client, stale):
    def eligible():
        apps = client.get("/v1/apps", headers=OWNER).json()
        return next(a for a in apps if a["id"] == "uptime-kuma")["rescan_on_request"]

    assert eligible() is False
    scanner = use(client, FakeScanner())
    assert eligible() is True
    assert not scanner.calls  # browsing never starts a scan


@pytest.mark.parametrize("age, offered", [
    (timedelta(hours=1), False), (timedelta(days=6, hours=23), False), (timedelta(days=7, seconds=1), True),
])
def test_market_offers_a_rescan_only_for_a_pass_older_than_seven_days(client, clock, settings, age, offered):
    app_dir = settings.apps_dir / "uptime-kuma"
    with_image(app_dir)
    write_scan(app_dir, clock.now - age)
    use(client, FakeScanner())
    app = next(a for a in client.get("/v1/apps", headers=OWNER).json() if a["id"] == "uptime-kuma")
    assert app["scan"]["result"] == "pass"
    assert app["rescan_on_request"] is offered


def test_stale_ci_scan_no_longer_blocks_after_a_box_pass(client, clock, executor, settings, stale):
    scanner = use(client, FakeScanner())
    action_id = request(client, clock)
    assert scanner.calls == [(REF_A, "amd64")]  # scanned at request time, for this machine's CPU
    scan = catalog_scan(client)
    assert scan["result"] == "pass" and scan["scanned_at"] == iso(clock.now)  # the box record, not the CI one
    assert scan["licence"] == {"spdx": "MIT", "class": "L1"}  # the gate's licence evidence stays with the app
    r = approve(client, action_id)
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    assert len(scanner.calls) == 1  # the fresh digest record is reused at approval
    assert "app.scanned" in settings.audit_path.read_text()


def test_the_record_is_kept_per_digest_with_its_sbom(client, clock, executor, stale):
    use(client, FakeScanner())
    request(client, clock)
    repo = client.app.state.appstore.repo
    row = repo.image_scans()[(DIGEST_A, "amd64")]
    assert (row.ref, row.result, row.scanner, row.scanned_at) == (REF_A, "pass", "onbox-trivy", clock.now)
    assert row.arch_digest == "sha256:" + "c" * 64 and row.entry["clamav"]["infected"] == 0
    assert json.loads(gzip.decompress(repo.image_sbom(DIGEST_A, "amd64")))["bomFormat"] == "CycloneDX"
    assert client.app.state.appstore.box.record_for(client.app.state.catalog.get("uptime-kuma")).malware == 0


def test_box_fail_blocks_with_its_reason(client, clock, executor, stale):
    use(client, FakeScanner("fail", "docker.io/louislam/uptime-kuma: 2 fixable CRITICAL, 0 secret(s)"))
    action_id = request(client, clock)
    r = approve(client, action_id)
    assert r.status_code == 409 and r.json()["error"] == "stale_precondition"
    msg = r.json()["message"]
    assert "failed its last scan on this box" in msg and "2 fixable CRITICAL" in msg
    assert executor.calls == []
    assert client.get(f"/v1/actions/{action_id}", headers=OWNER).json()["state"] == "awaiting_approval"
    assert catalog_scan(client)["reason"].endswith("2 fixable CRITICAL, 0 secret(s)")


def test_malware_found_by_the_box_blocks(client, clock, executor, stale):
    use(client, FakeScanner("fail", "docker.io/louislam/uptime-kuma: 1 malware hit(s)", infected=1))
    r = approve(client, request(client, clock))
    assert r.status_code == 409 and "1 malware hit(s)" in r.json()["message"] and executor.calls == []
    assert client.app.state.appstore.box.record_for(client.app.state.catalog.get("uptime-kuma")).malware == 1


def test_unavailable_scan_is_never_stored_and_refuses_with_a_reason(client, clock, executor, settings, stale):
    scanner = use(client, FakeScanner("unavailable", "the image has no linux/amd64 build"))
    action_id = request(client, clock)  # the request is filed; only the approval is gated (§10.3)
    r = approve(client, action_id)
    assert r.status_code == 409 and r.json()["reason"] == "scan_unavailable"
    assert "no linux/amd64 build" in r.json()["message"]
    assert executor.calls == [] and len(scanner.calls) == 2  # tried at request and again at approval
    assert client.app.state.appstore.repo.image_scans() == {}  # nothing was stored
    assert catalog_scan(client)["scanned_at"] == iso(clock.now - timedelta(days=8))  # still the stale CI record
    assert "app.scan.unavailable" in settings.audit_path.read_text()


def test_a_ci_fail_is_never_lifted_by_the_box(client, clock, executor, settings):
    app_dir = settings.apps_dir / "uptime-kuma"
    with_image(app_dir)
    write_scan(app_dir, clock.now - timedelta(days=9), result="fail")
    scanner = use(client, FakeScanner())
    r = approve(client, request(client, clock))
    assert r.status_code == 409 and "failed its last scan" in r.json()["message"]
    assert scanner.calls == [] and executor.calls == []


def test_tier_blocked_is_not_scanned_or_lifted(client, clock, executor, settings, stale):
    path = stale / "onemind.app.yaml"
    path.write_text(path.read_text().replace("metadata:\n", "metadata:\n  tier: blocked\n", 1))
    scanner = use(client, FakeScanner())
    r = approve(client, request(client, clock))
    assert r.status_code == 409 and "tier blocked" in r.json()["message"]
    assert scanner.calls == [] and executor.calls == []


def test_a_fresh_ci_pass_needs_no_box_scan(client, clock, executor, settings):
    with_image(settings.apps_dir / "uptime-kuma")  # the fixture's record is one day old
    scanner = use(client, FakeScanner())
    assert approve(client, request(client, clock)).json()["state"] == "succeeded"
    assert scanner.calls == []


def test_a_new_image_digest_needs_a_new_scan(client, clock, executor, stale):
    scanner = use(client, FakeScanner())
    request(client, clock)
    with_image(stale, REF_B)  # the app now runs other bytes: the old pass does not cover them
    assert catalog_scan(client)["scanned_at"] == iso(clock.now - timedelta(days=8))
    request(client, clock, key="k2")
    assert scanner.calls == [(REF_A, "amd64"), (REF_B, "amd64")]
    with_image(stale, REF_A)  # back to the first digest: its record is still fresh, no new scan
    clock.advance(60)
    request(client, clock, key="k3")
    assert len(scanner.calls) == 2 and catalog_scan(client)["result"] == "pass"


def test_a_box_pass_ages_out_like_any_record(client, clock, executor, stale):
    scanner = use(client, FakeScanner())
    request(client, clock)
    clock.advance(7 * 86400 + 1)
    scanner.result = "unavailable"
    r = approve(client, request(client, clock, key="k2"))
    assert r.status_code == 409 and r.json()["reason"] == "scan_unavailable"
    assert executor.calls == []


def test_a_box_fail_is_rescanned_after_seven_days(client, clock, executor, stale):
    scanner = use(client, FakeScanner("fail", "x: 1 fixable CRITICAL, 0 secret(s)"))
    request(client, clock)
    request(client, clock, key="k2")
    assert len(scanner.calls) == 1  # a fresh box fail stands
    clock.advance(7 * 86400 + 1)
    scanner.result = "pass"
    action_id = request(client, clock, key="k3")
    assert len(scanner.calls) == 2
    assert approve(client, action_id).json()["state"] == "succeeded"


def test_without_an_on_box_scanner_nothing_changes(client, clock, executor, settings, stale):
    r = approve(client, request(client, clock))  # the default scanner has no scan_digest
    assert r.status_code == 409 and "7 days" in r.json()["message"]
    assert "app.scanned" not in settings.audit_path.read_text()


def test_app_update_is_scanned_too(client, clock, executor, settings, stale):
    write_scan(stale, clock.now - timedelta(hours=1))
    assert approve(client, request(client, clock)).json()["state"] == "succeeded"
    write_scan(stale, clock.now - timedelta(days=8))
    scanner = use(client, FakeScanner("fail", "x: 1 fixable CRITICAL, 0 secret(s)"))
    r = approve(client, request(client, clock, key="k2", type_="app.update"))
    assert len(scanner.calls) == 1
    assert r.status_code == 409 and "on this box" in r.json()["message"]


# ---- which record the gate reads ------------------------------------------------------------------

def rec(clock, days_ago, result="pass", origin="repo", **kw):
    return ScanRecord(scanned_at=clock.now - timedelta(days=days_ago), result=result, origin=origin, **kw)


def test_pick_scan_rules(clock):
    quality = {"tier": "silver", "evidence": {}}
    repo_pass = rec(clock, 8, licence={"spdx": "MIT", "class": "L1"}, quality=quality)
    assert pick_scan(None, None) is None
    assert pick_scan(repo_pass, None) is repo_pass
    box = rec(clock, 0, origin="box")
    assert pick_scan(None, box) is box
    picked = pick_scan(repo_pass, box)
    assert picked.origin == "box" and picked.licence == repo_pass.licence and picked.quality == quality
    box_fail = rec(clock, 0, "fail", "box", reason="x")
    assert pick_scan(repo_pass, box_fail).result == "fail"
    assert pick_scan(repo_pass, box_fail).quality["tier"] == "none"  # a failed record has no tier
    repo_fail = rec(clock, 9, "fail")
    assert pick_scan(repo_fail, box) is repo_fail  # never lifted by the box
    newer_repo = rec(clock, 0)
    assert pick_scan(newer_repo, rec(clock, 2, "fail", "box")) is newer_repo  # the newer record wins


def test_an_app_record_is_as_good_as_its_worst_and_oldest_digest(clock):
    def row(digest, days_ago, result="pass", reason=None, infected=0):
        return ImageScan(digest, "amd64", f"r/x@{digest}", digest, result, reason, {"clamav": {"infected": infected}},
                         "onbox-trivy", clock.now - timedelta(days=days_ago))

    both = app_record([row(DIGEST_A, 1), row(DIGEST_B, 3)])
    assert (both.result, both.scanned_at, both.malware, both.origin) == ("pass", clock.now - timedelta(days=3), 0, "box")
    bad = app_record([row(DIGEST_A, 1), row(DIGEST_B, 2, "fail", "r/x: 1 malware hit(s)", infected=1)])
    assert (bad.result, bad.reason, bad.malware) == ("fail", "r/x: 1 malware hit(s)", 1)
