# SPDX-License-Identifier: Apache-2.0
"""Market 2.0 task 1: the box scans an official app itself when its repository scan is stale.

The gate does not change (scan.py: a pass at most 7 days old, owner approval, tier blocked, licence):
these tests prove a stale CI record stops blocking once the box has scanned the exact images, and
that a failed or impossible box scan still blocks with a clear reason.
"""

from datetime import timedelta

import pytest

from conftest import OWNER, action_body, write_scan
from onemind_core.scan import ScanRecord, pick_scan

DIGEST_A = "a" * 64
DIGEST_B = "b" * 64


class FakeScanner:
    """Stands in for imagescan.KubeJobImageScanner (scan_images is what boxscan.py calls)."""

    name = "fake-trivy"

    def __init__(self, result="pass", detail="1 image(s): no fixable CRITICAL vulnerability, no secret"):
        self.result, self.detail, self.calls = result, detail, []

    def scan_images(self, images):
        self.calls.append(list(images))
        if self.result == "unavailable":
            return "unavailable", self.detail, []
        return self.result, self.detail, [{"ref": i, "trivy": {"critical_fixable": 0}, "secrets": 0} for i in images]

    def scan(self, images):
        return self.scan_images(images)[:2]


def with_image(app_dir, digest=DIGEST_A):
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
          image: docker.io/louislam/uptime-kuma@sha256:{digest}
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


def test_stale_ci_scan_no_longer_blocks_after_a_box_pass(client, clock, executor, settings, stale):
    scanner = use(client, FakeScanner())
    action_id = request(client, clock)
    assert scanner.calls == [[f"docker.io/louislam/uptime-kuma@sha256:{DIGEST_A}"]]  # scanned at request time
    scan = catalog_scan(client)
    assert scan["origin"] == "box" and scan["result"] == "pass"
    assert scan["licence"] == {"spdx": "MIT", "class": "L1"}  # the gate's licence evidence stays with the app
    r = approve(client, action_id)
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    assert len(scanner.calls) == 1  # the fresh box record is reused at approval
    assert "app.scanned" in settings.audit_path.read_text()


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


def test_unavailable_scan_is_never_stored_and_refuses_with_a_reason(client, clock, executor, settings, stale):
    scanner = use(client, FakeScanner("unavailable", "kubectl not found on PATH"))
    action_id = request(client, clock)  # the request is filed; only the approval is gated (§10.3)
    r = approve(client, action_id)
    assert r.status_code == 409 and r.json()["reason"] == "scan_unavailable"
    assert "kubectl not found on PATH" in r.json()["message"]
    assert executor.calls == [] and len(scanner.calls) == 2  # tried at request and again at approval
    assert catalog_scan(client)["origin"] == "repo"  # still the stale CI record: nothing was stored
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
    assert catalog_scan(client)["origin"] == "repo"


def test_a_new_image_digest_needs_a_new_scan(client, clock, executor, stale):
    scanner = use(client, FakeScanner())
    request(client, clock)
    assert catalog_scan(client)["origin"] == "box"
    with_image(stale, DIGEST_B)  # the app now runs other bytes: the old pass does not cover them
    assert catalog_scan(client)["origin"] == "repo"
    request(client, clock, key="k2")
    assert scanner.calls[-1] == [f"docker.io/louislam/uptime-kuma@sha256:{DIGEST_B}"]
    assert catalog_scan(client)["origin"] == "box"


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
    r = approve(client, request(client, clock))  # the default scanner has no scan_images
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


# ---- pick_scan: which record the gate reads -------------------------------------------------------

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
