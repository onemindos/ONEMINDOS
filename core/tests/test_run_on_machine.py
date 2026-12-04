# SPDX-License-Identifier: Apache-2.0
"""Market 3.0 task 9 ("Run on…"): the owner picks the machine an app runs on.

Done when (unit level; the two-node QEMU run is UNVERIFIED, see the change fragment): app.install and
app.update take params.target_node; only that machine is assessed and nothing falls back to another
one; an app without an arm64 build is refused for a Pi with a clear reason; app data on an SD card or
eMMC is refused unless the owner says yes; the machine and its data disk are in the plan hash; the
box scans the target machine's CPU build too; and after approval the machine gets a signed
image.fetch job naming the exact digests. The Pi's hardware profile is the real one onemindd's
detector records for a Raspberry Pi 5 (internal/detect/testdata/profile/rpi5.json).
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization

from conftest import OWNER, action_body, write_scan
from onemind_core import placement
from onemind_core.backups.jobs import canonical
from test_appstore import CtxSpyExecutor, add_app, request
from test_box_scan import REF_A, FakeScanner, with_image
from test_cpufit import ingest
from conftest import make_client

REPO = Path(__file__).resolve().parents[2]
PI_CAPS = json.loads((REPO / "internal/detect/testdata/profile/rpi5.json").read_text())  # data_disk: sd
NVME_CAPS = {**PI_CAPS, "data_disk": {"kind": "nvme", "ssd": True}}

HUB = {"node_id": "hub1", "hostname": "hub1", "role": "hub", "status": "online", "arch": "amd64",
       "mem_total_mb": 16000, "mem_available_mb": 11000, "k3s": {"present": True, "ready": True}}
PI = {**HUB, "node_id": "pi5", "hostname": "Pi-Garage", "role": "node", "arch": "arm64", "board": "rpi5",
      "mem_total_mb": 8052, "mem_available_mb": 6000, "fabric": {"role": "worker"}, "capabilities": PI_CAPS,
      "disk_free_gb": 412.3}
PI_NVME = {**PI, "capabilities": NVME_CAPS}


def manifest(archs=("amd64", "arm64")):
    return {"metadata": {"id": "immich", "name": "Immich"}, "spec": {"archs": list(archs), "requires": {"minMemoryMb": 64}}}


# ---- pure: placement.target ------------------------------------------------------------------------

def test_an_app_without_arm64_is_refused_for_the_pi_with_a_clear_reason():
    sched, refusal = placement.target(manifest(archs=["amd64"]), [HUB, PI_NVME], "pi5")
    assert sched is None and refusal[0] == "arch_unsupported"
    assert refusal[1] == "Immich is built for x86 (amd64) only, and machine pi5 is ARM (arm64)."


def test_sd_card_data_is_refused_by_default_and_allowed_when_the_owner_says_so():
    sched, refusal = placement.target(manifest(), [HUB, PI], "pi5")
    assert sched is None and refusal[0] == "storage_sd_card" and "an SD card" in refusal[1]
    sched, refusal = placement.target(manifest(), [HUB, PI], "pi5", allow_sd=True)
    assert refusal is None and sched["storage"] == {"kind": "sd", "allow_sd": True}


def test_the_chosen_worker_is_pinned_even_when_the_hub_would_win():
    assert placement.schedule(manifest(), [HUB, PI_NVME]) is None  # left alone, the hub takes it
    sched, refusal = placement.target(manifest(), [HUB, PI_NVME], "pi5")
    assert refusal is None
    assert sched == {"node_id": "pi5", "hostname": "pi-garage", "pin": True, "gpu": None,
                     "storage": {"kind": "nvme", "allow_sd": False}, "free_gb": 412.3}
    hub, _ = placement.target(manifest(), [HUB, PI_NVME], "hub1")
    assert hub["pin"] is False and hub["storage"] == {"kind": None, "allow_sd": False}  # an unreported disk is not refused


@pytest.mark.parametrize("nodes, code", [
    ([HUB], "target_node_unknown"),
    ([HUB, {**PI_NVME, "status": "offline"}], "node_offline"),
    ([HUB, {k: v for k, v in PI_NVME.items() if k != "hostname"}], "target_node_unnamed"),
])
def test_no_other_machine_stands_in(nodes, code):
    sched, refusal = placement.target(manifest(), nodes, "pi5")
    assert sched is None and refusal[0] == code


# ---- through the gateway ---------------------------------------------------------------------------

def _nodes(c, pi_caps=NVME_CAPS):
    ingest(c, node_id="hub1", role="hub", hostname="hub1", mem_total_mb=16000, mem_available_mb=11000)
    ingest(c, node_id="pi5", role="node", hostname="Pi-Garage", arch="arm64", board="rpi5", mem_total_mb=8052,
           mem_available_mb=6000, capabilities=pi_caps, disk_free_gb=412.3)


def _plan(c, **params):
    r = c.post("/v1/plans", json={"type": "app.install", "params": {"app_id": "immich", **params}}, headers=OWNER)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def gw(settings, clock, executor):
    add_app(settings, clock, "immich")
    add_app(settings, clock, "x86only", archs=["amd64"])
    with make_client(settings, clock, executor) as c:
        yield c


def test_the_plan_hash_includes_the_machine_but_not_its_free_space(gw):
    _nodes(gw)
    hub, pi = _plan(gw), _plan(gw, target_node="pi5")
    assert hub["plan_sha256"] != pi["plan_sha256"]
    assert pi["plan"]["nodes"] == [{"node_id": "pi5", "pinned": True, "gpu": None}]
    assert "Immich's data will live on machine pi5 (412.3 GB free, nvme)." in pi["plan"]["warnings"]
    ingest(gw, node_id="pi5", role="node", hostname="Pi-Garage", arch="arm64", mem_total_mb=8052,
           mem_available_mb=6000, capabilities=NVME_CAPS, disk_free_gb=411.9)
    assert _plan(gw, target_node="pi5")["plan_sha256"] == pi["plan_sha256"]


def test_requests_are_refused_with_the_machine_s_reason(gw, clock):
    _nodes(gw, PI_CAPS)
    r = request(gw, clock, "app.install", {"app_id": "x86only", "target_node": "pi5"})
    assert r.status_code == 409 and r.json()["reason"] == "arch_unsupported", r.text
    assert "machine pi5 is ARM (arm64)" in r.json()["message"]
    r = request(gw, clock, "app.install", {"app_id": "immich", "target_node": "pi5"})
    assert r.status_code == 409 and r.json()["reason"] == "storage_sd_card"
    assert request(gw, clock, "app.install", {"app_id": "immich", "target_node": "pi5",
                                             "allow_sd_storage": True}).status_code == 201
    assert request(gw, clock, "app.remove", {"app_id": "immich", "target_node": "pi5"}).status_code == 422
    assert request(gw, clock, "app.install", {"app_id": "immich", "allow_sd_storage": True}).status_code == 422


def test_the_approved_install_is_pinned_and_the_worker_gets_a_signed_fetch_job(settings, clock, monkeypatch):
    with_image(settings.apps_dir / "uptime-kuma")
    write_scan(settings.apps_dir / "uptime-kuma", clock.now)
    spy = CtxSpyExecutor()
    with make_client(settings, clock, spy) as c:
        _nodes(c)
        bus, sent = c.app.state.appstore.gw.bus, []
        monkeypatch.setattr(type(bus), "connected", property(lambda _: True))
        monkeypatch.setattr(bus, "publish_threadsafe", lambda subject, data: sent.append((subject, json.loads(data))))
        body = action_body(clock)
        body["params"]["target_node"] = "pi5"
        r = c.post("/v1/actions", json=body, headers=OWNER)
        assert r.status_code == 201, r.text
        r = c.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
        assert r.status_code == 200 and r.json()["state"] == "succeeded", r.text
        action_id = r.json()["id"]
    ctx = [x for t, x in spy.ctxs if t == "app.install"][0]
    assert ctx.placement["node_id"] == "pi5" and ctx.placement["pin"] and ctx.placement["hostname"] == "pi-garage"
    [(subject, job)] = sent
    assert subject == "onemind.node.pi5.job.image.fetch"
    assert job["kind"] == "image.fetch" and job["action_id"] == action_id
    assert job["params"] == {"node_id": "pi5", "app_id": "uptime-kuma", "arch": "arm64", "images": [REF_A]}
    assert job["schema"] == "onemind.job/v2" and job["aud"] == "node:pi5"  # D-029: for that machine only
    pub = serialization.load_pem_public_key((settings.audit_path.parent / "custodian" / "job.pub").read_bytes())
    sig = base64.b64decode(job.pop("sig"))
    pub.verify(sig, canonical(job))  # raises if the job is not the gateway's
    assert "app.image_fetch.sent" in settings.audit_path.read_text()


def test_the_box_scans_the_target_machine_s_build_and_refuses_when_it_fails(settings, clock, executor):
    app_dir = settings.apps_dir / "uptime-kuma"
    with_image(app_dir)
    (app_dir / "scan.json").unlink()  # no CI record: the box scans
    with make_client(settings, clock, executor) as c:
        _nodes(c)

        class ArmFails(FakeScanner):
            def scan_digest(self, ref, arch):
                self.result = "fail" if arch == "arm64" else "pass"
                return super().scan_digest(ref, arch)

        scanner = ArmFails()
        c.app.state.appstore.image_scanner = scanner
        body = action_body(clock)
        body["params"]["target_node"] = "pi5"
        r = c.post("/v1/actions", json=body, headers=OWNER)
        assert r.status_code == 201, r.text
        assert scanner.calls == [(REF_A, "amd64"), (REF_A, "arm64")]
        r = c.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert r.status_code == 409 and r.json()["reason"] == "scan_failed" and "arm64 build" in r.json()["message"]
    assert executor.calls == []


# ---- second review N-04: every kind of app is scanned for the chosen machine's CPU -----------------

def _community(settings, clock):
    """A community-source copy of the fixture app: its own record is a fresh pass of the hub's build only."""
    import yaml
    from onemind_core.appstore.sources import SourceAppEntry
    from onemind_core.scan import read_scan

    app_dir = settings.apps_dir / "uptime-kuma"
    with_image(app_dir)
    write_scan(app_dir, clock.now)
    doc = yaml.safe_load((app_dir / "onemind.app.yaml").read_text())
    return SourceAppEntry(id="uptime-kuma", dir=app_dir, manifest=doc, source={"id": "src_X"},
                          scan_record=read_scan(app_dir))


def test_a_community_app_on_another_machine_is_scanned_for_that_machine_s_cpu(settings, clock, executor):
    from onemind_core.errors import ApiError

    app = _community(settings, clock)
    with make_client(settings, clock, executor) as c:
        box = c.app.state.appstore.box

        class ArmFails(FakeScanner):
            def scan_digest(self, ref, arch):
                self.result = "fail" if arch == "arm64" else "pass"
                return super().scan_digest(ref, arch)

        scanner = ArmFails()
        c.app.state.appstore.image_scanner = scanner
        box.ensure("app.install", app, "request", arch="amd64")  # the hub's own CPU: its record covers it
        assert scanner.calls == []
        box.ensure("app.install", app, "request", arch="arm64")
        assert scanner.calls == [(REF_A, "arm64")]  # the Pi's build, not the hub's
        with pytest.raises(ApiError) as err:
            box.ensure("app.install", app, "approve", arch="arm64")
        assert err.value.reason == "scan_failed" and "arm64 build" in err.value.message
        assert scanner.calls == [(REF_A, "arm64")]  # the stored record is reused within 7 days


def test_a_custom_app_on_another_machine_is_refused_when_its_build_cannot_be_scanned(settings, clock, executor):
    from onemind_core.appstore.sources import NoImageScanner
    from onemind_core.errors import ApiError

    app = _community(settings, clock)
    with make_client(settings, clock, executor) as c:
        c.app.state.appstore.image_scanner = NoImageScanner()
        box = c.app.state.appstore.box
        target = "arm64" if box.arch() != "arm64" else "amd64"
        box.ensure("app.install", app, "request", arch=target)  # a request is not refused, only audited
        with pytest.raises(ApiError) as err:
            box.ensure("app.install", app, "approve", arch=target)
        assert err.value.reason == "scan_unavailable" and target in err.value.message


def test_the_plan_says_the_box_scans_the_target_machine_s_build(gw):
    _nodes(gw)
    gw.app.state.appstore.image_scanner = FakeScanner()  # the hub scans as amd64; the Pi is arm64
    pi = _plan(gw, target_node="pi5")
    assert pi["plan"]["objects"][0]["placement"]["scan_arch"] == "arm64"  # hashed: part of what is approved
    assert any("runs the arm64 build" in w and "scans that build" in w for w in pi["plan"]["warnings"])
    hub = _plan(gw, target_node="hub1")["plan"]
    assert "scan_arch" not in hub["objects"][0]["placement"]
    assert not any("scans that build" in w for w in hub["warnings"])
