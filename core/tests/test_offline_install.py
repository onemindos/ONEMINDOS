# SPDX-License-Identifier: Apache-2.0
"""Alpha item 9: starter apps whose images ship in the OS image install offline, with the release scan rule.

What is proven here (no VM, no registry):
- the plan of an app whose every image is preloaded says "installs offline" (plan.offline and a card line), the
  fingerprint is unchanged, and an app that would download its images says nothing of the kind;
- the release scan rule: a shipped scan that was at most 7 days old on the release date is valid for the release;
  an older one needs the owner's typed accept_scan; a failed scan, a downloaded image, other digests or another CPU
  keep the strict 7-day rule; a standing approval or a non-owner never confirms;
- the box scan that cannot finish (offline) does not refuse a preloaded app; it still refuses a downloaded one;
- every app in os/rootfs/starter-apps.txt is shipped by the fetch script (its committed scan passes and names its
  digests), the script reads the same images as the install plan, and the app keeps its database on a volume with
  nothing downloaded at first start.
"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from conftest import OWNER, ScriptedExecutor, action_body, write_scan
from onemind_core.app import create_app
from onemind_core.appstore import boxscan
from onemind_core.appstore import preloaded as pre
from onemind_core.appstore.imagescan import host_arch
from onemind_core.appstore.sources import static_scan
from onemind_core.catalog import Catalog
from onemind_core.lifecycle import plan_images

ROOT = Path(__file__).resolve().parents[2]
APP = "uptime-kuma"
IMAGE = "docker.io/louislam/uptime-kuma:2.0.2@sha256:" + "ab" * 32
DEPLOYMENT = f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: uptime-kuma
spec:
  replicas: 1
  selector:
    matchLabels: {{app: uptime-kuma}}
  template:
    metadata:
      labels: {{app: uptime-kuma}}
    spec:
      containers:
        - name: uptime-kuma
          image: {IMAGE}
"""


def load_fetcher():
    spec = importlib.util.spec_from_file_location("fetch_starter_images", ROOT / "os/rootfs/fetch-starter-images.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def give_image(settings, image=IMAGE, app_id=APP):
    mdir = settings.apps_dir / app_id / "manifests"
    (mdir / "deployment.yaml").write_text(DEPLOYMENT.replace(IMAGE, image))
    (mdir / "kustomization.yaml").write_text("resources: [deployment.yaml]\n")


def ship(tmp_path, clock, *, scanned_days_ago=20, released_days_ago=19, images=(IMAGE,), arch=None, archive=True,
         app_images=None, released=True):
    """Write a preloaded index (as os/rootfs/fetch-starter-images.py does) and its archives; return its path."""
    folder = tmp_path / "starter-images"
    folder.mkdir(exist_ok=True)
    rows = []
    for n, ref in enumerate(images):
        name = f"img{n}.tar"
        if archive:
            (folder / name).write_bytes(b"x" * 1000)
        rows.append({"ref": ref, "name": pre.digest_name(ref), "digest": ref.rsplit("@", 1)[1], "file": name,
                     "sha256": "0" * 64, "bytes": 1000})
    stamp = lambda days: (clock.now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    doc = {"version": 1, "arch": arch or host_arch(), "released_at": stamp(released_days_ago) if released else None,
           "images": rows, "bytes": 1000 * len(rows),
           "apps": [{"id": APP, "images": list(app_images or images),
                     "scan": {"scanned_at": stamp(scanned_days_ago), "result": "pass", "malware": 0}}]}
    path = folder / "index.json"
    path.write_text(json.dumps(doc))
    return path


@pytest.fixture
def stale(settings, clock):
    give_image(settings)
    write_scan(settings.apps_dir / APP, clock.now - timedelta(days=20))  # past the 7-day rule


def client_for(settings, clock, index, executor=None):
    return TestClient(create_app(replace(settings, preloaded_index=index), clock=clock,
                                 executor=executor or ScriptedExecutor()))


def file_install(c, clock, key="k1"):
    r = c.post("/v1/actions", json=action_body(clock, app_id=APP, key=key), headers=OWNER)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def approve(c, aid, **body):
    return c.post(f"/v1/actions/{aid}/approve", json=body or None, headers=OWNER)


def audit(settings):
    return [json.loads(line) for line in settings.audit_path.read_text().splitlines()]


# ---- the plan ---------------------------------------------------------------------------------------------------
def test_the_plan_says_installs_offline_and_keeps_its_fingerprint(settings, clock, tmp_path, stale):
    with client_for(settings, clock, None) as c:
        plain = c.get(f"/v1/apps/{APP}/plan", headers=OWNER).json()
    assert "offline" not in plain["plan"]
    with client_for(settings, clock, ship(tmp_path, clock, released_days_ago=19)) as c:
        got = c.get(f"/v1/apps/{APP}/plan", headers=OWNER).json()
    off = got["plan"]["offline"]
    assert off["installs_offline"] is True and off["images"] == off["images_on_box"] == 1 and off["bytes"] == 1000
    assert off["scan"]["valid_for_release"] is True and off["scan"]["age_days"] == 20
    assert any(w.startswith("Installs offline") for w in got["plan"]["warnings"])
    assert any("valid for this release" in w for w in got["plan"]["warnings"])
    assert got["plan_sha256"] == plain["plan_sha256"]  # a fact about the box, never part of what is approved


@pytest.mark.parametrize("case", ["other_image", "archive_missing", "other_cpu"])
def test_an_app_that_would_download_does_not_say_offline(settings, clock, tmp_path, stale, case):
    kw = {"other_image": {"images": ("docker.io/x/y:1@sha256:" + "cd" * 32,)}, "archive_missing": {"archive": False},
          "other_cpu": {}}[case]
    index = ship(tmp_path, clock, **kw)
    if case == "other_cpu":
        doc = json.loads(index.read_text())
        doc["arch"] = "riscv64"
        index.write_text(json.dumps(doc))
    with client_for(settings, clock, index) as c:
        plan = c.get(f"/v1/apps/{APP}/plan", headers=OWNER).json()["plan"]
    assert (plan.get("offline") or {}).get("installs_offline") is not True
    assert not any(w.startswith("Installs offline") for w in plan["warnings"])


def test_a_malformed_index_preloads_nothing(tmp_path):
    folder = tmp_path / "s"
    folder.mkdir()
    for doc in ({"version": 2, "arch": host_arch()}, {"version": 1, "arch": host_arch(), "images": [{"ref": "x"}]},
                {"version": 1, "arch": host_arch(), "images": [],
                 "apps": [{"id": APP, "images": [IMAGE], "scan": {"scanned_at": "2026-11-21T00:00:00Z",
                                                                   "result": "pass", "malware": 0}}]}):
        (folder / "index.json").write_text(json.dumps(doc))
        assert pre.Preloaded(folder / "index.json").index() is None
    assert pre.Preloaded(tmp_path / "missing.json").index() is None


# ---- the release scan rule ----------------------------------------------------------------------------------------
def test_a_scan_fresh_on_the_release_date_is_valid_for_the_release(settings, clock, tmp_path, stale):
    executor = ScriptedExecutor()
    with client_for(settings, clock, ship(tmp_path, clock, scanned_days_ago=20, released_days_ago=15), executor) as c:
        r = approve(c, file_install(c, clock))
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    assert executor.calls == [("app.install", APP)]
    (line,) = [e for e in audit(settings) if e["event"] == "app.scan.release"]
    assert line["data"]["app_id"] == APP and line["data"]["age_days"] == 20


@pytest.mark.parametrize("released", [True, False])
def test_an_older_shipped_scan_needs_the_owner_to_type_the_app_id(settings, clock, tmp_path, stale, released):
    executor = ScriptedExecutor()
    index = ship(tmp_path, clock, scanned_days_ago=20, released_days_ago=5, released=released)
    with client_for(settings, clock, index, executor) as c:
        aid = file_install(c, clock)
        plan = c.get(f"/v1/actions/{aid}", headers=OWNER).json()["plan"]
        assert plan["offline"]["scan"]["needs_confirm"] is True
        assert any("confirm that scan date" in w for w in plan["warnings"])
        r = approve(c, aid)
        assert r.status_code == 409 and r.json()["reason"] == "scan_unconfirmed", r.text
        assert "2026" in r.json()["message"] and "20 days ago" in r.json()["message"]
        assert approve(c, aid, accept_scan="uptime").json()["reason"] == "scan_unconfirmed"
        assert c.get(f"/v1/actions/{aid}", headers=OWNER).json()["state"] == "awaiting_approval"
        assert executor.calls == []
        r = approve(c, aid, accept_scan=APP)
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    lines = audit(settings)
    assert [e for e in lines if e["event"] == "authz.denied"][-1]["data"]["reason"] == "scan_unconfirmed"
    (ok,) = [e for e in lines if e["event"] == "app.scan_date_accepted"]
    assert ok["action_id"] == aid and ok["data"]["scanned_at"].endswith("Z")


def test_downloaded_images_keep_the_strict_rule(settings, clock, tmp_path, stale):
    executor = ScriptedExecutor()
    with client_for(settings, clock, ship(tmp_path, clock, archive=False), executor) as c:
        aid = file_install(c, clock)
        r = approve(c, aid, accept_scan=APP)
    assert r.status_code == 409 and "a scan newer than 7 days is required" in r.json()["message"], r.text
    assert executor.calls == []


def test_a_shipped_scan_for_other_digests_does_not_count(settings, clock, tmp_path, stale):
    other = "docker.io/louislam/uptime-kuma:2.0.1@sha256:" + "ef" * 32
    index = ship(tmp_path, clock, images=(IMAGE, other), app_images=(other,), released_days_ago=19)
    with client_for(settings, clock, index) as c:
        r = approve(c, file_install(c, clock), accept_scan=APP)
    assert r.status_code == 409 and "7 days" in r.json()["message"], r.text


def test_a_failed_scan_is_never_lifted(settings, clock, tmp_path, stale):
    write_scan(settings.apps_dir / APP, clock.now - timedelta(days=1), result="fail")
    with client_for(settings, clock, ship(tmp_path, clock, released_days_ago=19)) as c:
        r = approve(c, file_install(c, clock), accept_scan=APP)
    assert r.status_code == 409 and "failed" in r.json()["message"], r.text


def test_a_fresh_scan_needs_nothing_extra(settings, clock, tmp_path):
    give_image(settings)  # the settings fixture's scan is one day old
    with client_for(settings, clock, ship(tmp_path, clock, released_days_ago=5)) as c:
        r = approve(c, file_install(c, clock))
    assert r.status_code == 200, r.text
    assert not [e for e in audit(settings) if e["event"] in ("app.scan.release", "app.scan_date_accepted")]


def test_only_the_owner_confirms(settings, clock, tmp_path, stale):
    from onemind_core.actions import ApprovalInput
    from onemind_core.auth import Principal

    app = create_app(replace(settings, preloaded_index=ship(tmp_path, clock, released_days_ago=5)), clock=clock,
                     executor=ScriptedExecutor())
    with TestClient(app) as c:
        aid = file_install(c, clock)
        svc = app.state.actions
        a = svc._get(aid)
        entry = svc.catalog.get(APP)
        member = Principal(id="usr_member", kind="person", role="member")
        assert svc._release_scan(member, a, entry, "old", None, ApprovalInput(accept_scan=APP)) == "old"
        owner = Principal(id="usr_owner", kind="person", role="owner")
        assert svc._release_scan(owner, a, entry, "old", {"grant": "g"}, ApprovalInput(accept_scan=APP)) == "old"
        assert svc._release_scan(owner, a, entry, "old", None, ApprovalInput(accept_scan=APP)) is None


# ---- the box scan that cannot finish ------------------------------------------------------------------------------
class OfflineScanner:
    name, arch = "offline-test", host_arch()

    def scan_digest(self, ref, arch, **_):
        return "unavailable", "dial tcp: lookup registry: no such host", None


def test_an_offline_box_scan_does_not_refuse_a_preloaded_app(settings, clock, tmp_path, stale):
    executor = ScriptedExecutor()
    app = create_app(replace(settings, preloaded_index=ship(tmp_path, clock, released_days_ago=19)), clock=clock,
                     executor=executor)
    with TestClient(app) as c:
        app.state.appstore.image_scanner = OfflineScanner()
        r = approve(c, file_install(c, clock))
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    events = [e["event"] for e in audit(settings)]
    assert "app.scan.unavailable" in events and "app.scan.release" in events


class CountingScanner(OfflineScanner):
    def __init__(self):
        self.calls = 0

    def scan_digest(self, ref, arch, **kw):
        self.calls += 1
        return super().scan_digest(ref, arch, **kw)


def test_requesting_a_preloaded_app_does_not_wait_on_the_box_scan_and_the_approval_still_scans(
        settings, clock, tmp_path, stale):
    # Train alpha-4 F47: on a box without internet the on-box scan sat until its Job deadline inside POST /v1/actions.
    app = create_app(replace(settings, preloaded_index=ship(tmp_path, clock, released_days_ago=19)), clock=clock,
                     executor=ScriptedExecutor())
    with TestClient(app) as c:
        scanner = app.state.appstore.image_scanner = CountingScanner()
        apps = c.get("/v1/apps", headers=OWNER).json()
        assert next(a for a in apps if a["id"] == APP)["rescan_on_request"] is False
        aid = file_install(c, clock)
        assert scanner.calls == 0
        r = approve(c, aid)
    assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
    assert scanner.calls >= 1  # the approval scanned first, then the release scan decided


def test_listing_the_apps_reads_no_manifests_of_an_app_outside_the_preloaded_index(
        settings, clock, tmp_path, stale, monkeypatch):
    # The dashboard polls GET /v1/apps; parsing the manifests of every app with an old scan made each read slow.
    give_image(settings, app_id="whoami")
    write_scan(settings.apps_dir / "whoami", clock.now - timedelta(days=20))
    read = []

    def spy(entry):
        read.append(entry.id)
        return static_scan(entry)

    monkeypatch.setattr(boxscan, "static_scan", spy)

    def offered(index):
        read.clear()
        with client_for(settings, clock, index) as c:
            c.app.state.appstore.image_scanner = CountingScanner()
            return {a["id"]: a["rescan_on_request"] for a in c.get("/v1/apps", headers=OWNER).json()}

    flags = offered(ship(tmp_path, clock))  # the index lists uptime-kuma only
    assert read == [APP]
    assert flags[APP] is False and flags["whoami"] is True
    flags = offered(None)  # an OS image that ships no starter images
    assert read == []
    assert flags[APP] is True and flags["whoami"] is True


def test_requesting_a_downloaded_app_still_scans_on_the_box(settings, clock, tmp_path, stale):
    app = create_app(replace(settings, preloaded_index=ship(tmp_path, clock, archive=False)), clock=clock,
                     executor=ScriptedExecutor())
    with TestClient(app) as c:
        scanner = app.state.appstore.image_scanner = CountingScanner()
        file_install(c, clock)
    assert scanner.calls >= 1


def test_an_offline_box_scan_still_refuses_a_downloaded_app(settings, clock, tmp_path, stale):
    app = create_app(replace(settings, preloaded_index=ship(tmp_path, clock, archive=False)), clock=clock,
                     executor=ScriptedExecutor())
    with TestClient(app) as c:
        app.state.appstore.image_scanner = OfflineScanner()
        r = approve(c, file_install(c, clock))
    assert r.status_code == 409 and r.json()["reason"] == "scan_unavailable", r.text


# ---- the shipped starter list --------------------------------------------------------------------------------------
STARTERS = load_fetcher().read_list(ROOT / "os/rootfs/starter-apps.txt")


def test_the_starter_list_is_short():
    assert 1 <= len(STARTERS) <= 4


@pytest.mark.parametrize("app_id", STARTERS)
def test_every_starter_app_is_shipped_with_the_images_the_plan_names(app_id):
    fetch = load_fetcher()
    entry = Catalog(ROOT / "apps").get(app_id)
    assert entry is not None, f"{app_id} is not in the catalogue"
    images = plan_images(entry)
    assert images and fetch.manifest_images(ROOT / "apps" / app_id) == images
    assert [fetch.digest_name(r) for r in images] == [pre.digest_name(r) for r in images]
    scan, why = fetch.shipped_scan(ROOT / "apps" / app_id, images)
    assert scan is not None, f"{app_id} would be left out of the image: {why}"


@pytest.mark.parametrize("app_id", STARTERS)
def test_every_starter_app_keeps_its_database_on_a_volume_and_downloads_nothing_at_start(app_id):
    docs = []
    for f in sorted((ROOT / "apps" / app_id / "manifests").glob("*.yaml")):
        docs += [d for d in yaml.safe_load_all(f.read_text()) if isinstance(d, dict)]
    assert any(d.get("kind") == "PersistentVolumeClaim" for d in docs), f"{app_id}: its data must live on a volume"
    for d in docs:
        spec = ((d.get("spec") or {}).get("template") or {}).get("spec") or {}
        for c in (spec.get("initContainers") or []) + (spec.get("containers") or []):
            words = " ".join(str(x) for x in (c.get("command") or []) + (c.get("args") or []))
            assert not any(t in words for t in ("http://", "https://", "curl", "wget")), \
                f"{app_id}: {c.get('name')} fetches something at start: {words[:120]}"
