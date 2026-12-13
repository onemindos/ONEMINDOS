# SPDX-License-Identifier: Apache-2.0
"""GET /v1/instance/dev-layer: the DEV banner's source (scripts/lab-dev.sh, docs/learning/lab-live-loop.md)."""

from pathlib import Path

from conftest import make_client

from onemind_core.routers import instance

REPO = Path(__file__).resolve().parents[2]


def test_open_and_inactive_without_the_dev_folder(settings, clock, tmp_path, monkeypatch):
    monkeypatch.setattr(instance, "LAB_DEV_DIR", tmp_path / "dev")
    with make_client(settings, clock) as c:
        r = c.get("/v1/instance/dev-layer")  # no Authorization header: the sign-in screen shows it too
        assert r.status_code == 200
        assert r.json() == {"active": False, "parts": []}


def test_active_names_only_the_parts_present(settings, clock, tmp_path, monkeypatch):
    dev = tmp_path / "dev"
    (dev / "core" / "onemind_core").mkdir(parents=True)
    (dev / "dashboard").mkdir()
    (dev / "core.new").mkdir()  # a half-done sync's leftovers are not a part
    monkeypatch.setattr(instance, "LAB_DEV_DIR", dev)
    with make_client(settings, clock) as c:
        assert c.get("/v1/instance/dev-layer").json() == {"active": True, "parts": ["gateway", "dashboard"]}
    (dev / "bin").mkdir()
    assert instance.dev_layer(dev) == {"active": True, "parts": ["gateway", "daemon", "dashboard"]}


def test_an_empty_dev_folder_is_still_active(tmp_path):
    (tmp_path / "dev").mkdir()
    assert instance.dev_layer(tmp_path / "dev") == {"active": True, "parts": []}


def test_a_symlink_is_not_trusted_as_the_dev_folder(tmp_path):
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "dev").symlink_to(tmp_path / "elsewhere")
    assert instance.dev_layer(tmp_path / "dev") == {"active": False, "parts": []}


def test_the_folder_is_the_one_lab_dev_writes_and_boot_clears():
    script = (REPO / "scripts" / "lab-dev.sh").read_text()
    assert f"DEV={instance.LAB_DEV_DIR}\n" in script
    tmpfiles = REPO / "os/rootfs/layers/onemind/usr/lib/tmpfiles.d/onemind-lab-dev.conf"
    lines = [l.split() for l in tmpfiles.read_text().splitlines() if l.strip() and not l.startswith("#")]
    assert ["R", str(instance.LAB_DEV_DIR), "-", "-", "-", "-"] in lines
