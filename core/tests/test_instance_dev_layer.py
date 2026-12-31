# SPDX-License-Identifier: Apache-2.0
"""GET /v1/instance/dev-layer: the DEV banner's source (scripts/lab-dev.sh, docs/learning/lab-live-loop.md)."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from conftest import make_client

from onemind_core.routers import instance

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _no_real_unlock(tmp_path, monkeypatch):
    monkeypatch.setattr(instance, "LAB_UNLOCK_STATE", tmp_path / "no-unlock.json")
    monkeypatch.setattr(instance, "LAB_DEV_APPS", tmp_path / "no-app-copies")


def test_open_and_inactive_without_the_dev_folder(settings, clock, tmp_path, monkeypatch):
    monkeypatch.setattr(instance, "LAB_DEV_DIR", tmp_path / "dev")
    with make_client(settings, clock) as c:
        r = c.get("/v1/instance/dev-layer")  # no Authorization header: the sign-in screen shows it too
        assert r.status_code == 200
        assert r.json() == {"active": False, "parts": [], "unlocked_until": None}


def test_active_names_only_the_parts_present(settings, clock, tmp_path, monkeypatch):
    dev = tmp_path / "dev"
    (dev / "core" / "onemind_core").mkdir(parents=True)
    (dev / "dashboard").mkdir()
    (dev / "core.new").mkdir()  # a half-done sync's leftovers are not a part
    monkeypatch.setattr(instance, "LAB_DEV_DIR", dev)
    with make_client(settings, clock) as c:
        assert c.get("/v1/instance/dev-layer").json() == {"active": True, "parts": ["gateway", "dashboard"], "unlocked_until": None}
    (dev / "bin").mkdir()
    assert instance.dev_layer(dev) == {"active": True, "parts": ["gateway", "daemon", "dashboard"], "unlocked_until": None}


def test_an_empty_dev_folder_is_still_active(tmp_path):
    (tmp_path / "dev").mkdir()
    assert instance.dev_layer(tmp_path / "dev") == {"active": True, "parts": [], "unlocked_until": None}


def test_a_symlink_is_not_trusted_as_the_dev_folder(tmp_path):
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "dev").symlink_to(tmp_path / "elsewhere")
    assert instance.dev_layer(tmp_path / "dev") == {"active": False, "parts": [], "unlocked_until": None}


def test_the_folder_is_the_one_lab_dev_writes_and_boot_clears():
    script = (REPO / "scripts" / "lab-dev.sh").read_text()
    assert f"DEV={instance.LAB_DEV_DIR}\n" in script
    tmpfiles = REPO / "os/rootfs/layers/onemind/usr/lib/tmpfiles.d/onemind-lab-dev.conf"
    lines = [l.split() for l in tmpfiles.read_text().splitlines() if l.strip() and not l.startswith("#")]
    assert ["R", str(instance.LAB_DEV_DIR), "-", "-", "-", "-"] in lines


NOW = datetime(2026, 12, 12, 22, 0, tzinfo=timezone.utc)


def test_unlocked_until_while_the_unlock_lasts(settings, clock, tmp_path, monkeypatch):
    state = tmp_path / "lab-unlock.json"
    state.write_text(json.dumps({"until": "2099-01-01T06:00:00Z", "user": "admin"}))
    monkeypatch.setattr(instance, "LAB_UNLOCK_STATE", state)
    monkeypatch.setattr(instance, "LAB_DEV_DIR", tmp_path / "dev")
    with make_client(settings, clock) as c:
        assert c.get("/v1/instance/dev-layer").json() == {
            "active": False, "parts": [], "unlocked_until": "2099-01-01T06:00:00Z"}  # no user name leaves the box


def test_a_past_broken_or_linked_unlock_says_nothing(tmp_path):
    state = tmp_path / "s.json"
    state.write_text(json.dumps({"until": "2026-12-12T21:59:59Z"}))
    assert instance.lab_unlocked_until(state, NOW) is None
    state.write_text(json.dumps({"until": "2026-12-13T06:00:00Z"}))
    assert instance.lab_unlocked_until(state, NOW) == "2026-12-13T06:00:00Z"
    for bad in ("{", "[]", '{"until": 5}', '{"until": "tomorrow"}', "x" * 5000):
        state.write_text(bad)
        assert instance.lab_unlocked_until(state, NOW) is None, bad
    link = tmp_path / "l.json"
    link.symlink_to(state)
    state.write_text(json.dumps({"until": "2026-12-13T06:00:00Z"}))
    assert instance.lab_unlocked_until(link, NOW) is None
    assert instance.lab_unlocked_until(tmp_path / "missing.json", NOW) is None


def test_the_unlock_state_is_the_file_lab_dev_writes():
    source = Path(instance.__file__).read_text()  # the module's own path (the fixture above swaps it in tests)
    assert 'LAB_UNLOCK_STATE = Path("/run/onemind/lab-unlock.json")' in source
    assert "UNLOCK_STATE=/run/onemind/lab-unlock.json\n" in (REPO / "scripts" / "lab-dev.sh").read_text()


def test_a_recorded_app_copy_turns_the_banner_on_even_after_boot_cleared_the_dev_folder(tmp_path, monkeypatch):
    record = tmp_path / "lab-dev-apps"
    record.mkdir()
    monkeypatch.setattr(instance, "LAB_DEV_APPS", record)
    assert instance.dev_layer(tmp_path / "dev") == {"active": False, "parts": [], "unlocked_until": None}
    (record / "demo").write_text("docker.io/library/demo:dev\n")
    assert instance.dev_layer(tmp_path / "dev") == {"active": True, "parts": ["app copy"], "unlocked_until": None}
    (tmp_path / "dev" / "core").mkdir(parents=True)
    assert instance.dev_layer(tmp_path / "dev")["parts"] == ["gateway", "app copy"]


def test_the_app_record_is_the_one_lab_dev_and_the_boot_clean_up_use():
    source = Path(instance.__file__).read_text()
    assert 'LAB_DEV_APPS = Path("/data/onemind/lab-dev-apps")' in source
    script = (REPO / "scripts" / "lab-dev.sh").read_text()
    assert "APPS_RECORD=/data/onemind/lab-dev-apps\n" in script
    clean = (REPO / "os/rootfs/layers/onemind/usr/lib/onemind/onemind_labdev_clean.py").read_text()
    assert 'RECORD = Path("/data/onemind/lab-dev-apps")' in clean
    unit = (REPO / "os/rootfs/layers/onemind/usr/lib/systemd/system/onemind-labdev-clean.service").read_text()
    assert "ConditionPathExists=/data/onemind/lab-dev-apps\n" in unit
