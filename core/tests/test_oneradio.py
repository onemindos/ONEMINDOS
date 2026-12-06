# SPDX-License-Identifier: Apache-2.0
"""OneRadio (founder 2026-12-06): GET /v1/oneradio reports the image's radio tools from its own package list, the
RTL-SDR receivers in the machines' heartbeats, the radio cards, and the kits from the Debian Hamradio blend tasks,
with plain reasons for what is not built yet. The heartbeat is the Go probe's real fixture (radiohub.json) with an
RTL2832U dongle (0bda:2838) added on a free port."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from conftest import ADULT, AGENT, OWNER
from onemind_core.oneradio import (KIT_EXTENSION_PREFIX, SCHEMA, OneRadioSettings, read_packages, table)
from test_node_capabilities import SUBJECT, profile
from test_nodes_catalog import heartbeat

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "sdk" / "schema" / "onemind.oneradio.json"
PACKAGES = ROOT / "os" / "rootfs" / "packages" / "debian-common.txt"
NODE = "3f9c2a1b7d4e"
CORE = ["libhamlib-utils", "direwolf", "rtl-sdr", "ax25-tools", "ax25-apps", "soapysdr-tools", "soapysdr-module-rtlsdr"]


def image_list(tmp_path: Path, lines: list[str]) -> Path:
    p = tmp_path / "packages.txt"
    p.write_text("".join(f"{line}\n" for line in lines))
    return p


def point(client, tmp_path: Path, packages: Path | None = None) -> Path:
    ext = tmp_path / "extension-release.d"
    ext.mkdir(exist_ok=True)
    client.app.state.oneradio.settings = OneRadioSettings(packages_file=packages or tmp_path / "missing.txt",
                                                          extension_release_dir=ext)
    return ext


def with_rtlsdr(caps: dict) -> dict:
    caps = copy.deepcopy(caps)
    caps["usb"].append({"port": "1-4", "id": "0bda:2838", "class": "00", "interface_classes": ["ff"]})
    return caps


def get(client, headers=OWNER) -> dict:
    r = client.get("/v1/oneradio", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_the_tools_carry_the_versions_the_image_package_list_says(client, tmp_path):
    point(client, tmp_path, image_list(tmp_path, [
        "libhamlib-utils 4.6.2-1 amd64 1663", "direwolf 1.7+dfsg-2+deb13u1 amd64 1812", "rtl-sdr 2.0.2-2 amd64 254",
        "librtlsdr0:amd64 2.0.2-2 amd64 115", "ax25-tools 0.0.10-rc5+git20230513+d3e6d4f-3 amd64 845"]))
    body = get(client)
    assert body["schema"] == SCHEMA and body["package_list"] is True
    tools = {t["package"]: t for t in body["tools"]}
    assert list(tools) == CORE
    assert tools["direwolf"] == {"package": "direwolf", "command": "direwolf", "purpose": tools["direwolf"]["purpose"],
                                 "present": True, "version": "1.7+dfsg-2+deb13u1"}
    assert tools["libhamlib-utils"]["command"] == "rigctl" and tools["libhamlib-utils"]["version"] == "4.6.2-1"
    # Not in the list: reported missing, never assumed.
    assert tools["ax25-apps"]["present"] is False and tools["ax25-apps"]["version"] is None
    assert tools["soapysdr-module-rtlsdr"]["command"] is None


def test_off_the_image_nothing_is_claimed(client, tmp_path):
    point(client, tmp_path)
    body = get(client)
    assert body["package_list"] is False
    assert all(t["present"] is False and t["version"] is None for t in body["tools"])
    assert all(p["in_image"] is False for k in body["kits"] for p in k["packages"])


def test_an_rtlsdr_dongle_in_a_heartbeat_is_a_receiver_and_other_usb_devices_are_not(client, tmp_path):
    point(client, tmp_path)
    assert client.app.state.registry.ingest(SUBJECT, heartbeat(capabilities=with_rtlsdr(profile("radiohub"))))
    body = get(client)
    assert body["receivers"] == [{"node_id": NODE, "hostname": "beelink", "node_status": "online", "kind": "rtl-sdr",
                                  "model": "RTL2832U receiver (RTL-SDR)", "usb_id": "0bda:2838", "usb_port": "1-4"}]
    # The radio cards are GET /v1/radios's, unchanged.
    assert body["radios"] == client.get("/v1/radios", headers=OWNER).json()
    assert [c["kind"] for c in body["radios"]] == ["zigbee-thread", "lora", None]


def test_the_kits_say_which_packages_the_image_has_and_none_is_installed_without_its_extension(client, tmp_path):
    ext = point(client, tmp_path, image_list(tmp_path, ["direwolf 1.7+dfsg-2+deb13u1 amd64 1812"]))
    body = get(client)
    kits = {k["id"]: k for k in body["kits"]}
    aprs = kits["packet-aprs"]
    assert aprs["task"] == "hamradio-packetmodes" and aprs["installed"] is False
    members = {p["name"]: p for p in aprs["packages"]}
    assert members["direwolf"]["in_image"] is True and members["xastir"]["in_image"] is False
    assert members["xastir"]["gui"] is True and members["direwolf"]["gui"] is False
    assert body["kit_install"]["available"] is False and "signed system extension" in body["kit_install"]["reason"]
    assert body["messages"]["available"] is False and "OneMap" in body["messages"]["reason"]
    # A merged kit extension names itself under /usr/lib/extension-release.d: then, and only then, it is installed.
    (ext / f"extension-release.{KIT_EXTENSION_PREFIX}packet-aprs").write_text("ID=debian\n")
    (ext / "extension-release.something-else").write_text("ID=debian\n")
    kits = {k["id"]: k for k in get(client)["kits"]}
    assert kits["packet-aprs"]["installed"] is True
    assert [k for k, v in kits.items() if v["installed"]] == ["packet-aprs"]


@pytest.mark.parametrize("who", [ADULT, AGENT])
def test_anyone_with_nodes_read_reads_the_same_view(client, tmp_path, who):
    # A child has no nodes:read and is refused (tests/sec_policy.py row GET /v1/oneradio).
    point(client, tmp_path)
    assert get(client, who) == get(client)


def test_without_a_token_it_is_refused(client, tmp_path):
    point(client, tmp_path)
    assert client.get("/v1/oneradio").status_code == 401


def test_read_packages_parses_the_image_format_and_skips_junk(tmp_path):
    p = image_list(tmp_path, ["rtl-sdr 2.0.2-2 amd64 254", "libc6:amd64 2.41-12 amd64 12000", "garbage", "",
                              "python3 3.13.5-1 amd64"])
    assert read_packages(p) == {"rtl-sdr": "2.0.2-2", "libc6": "2.41-12", "python3": "3.13.5-1"}
    assert read_packages(tmp_path / "nope") is None


# ---- the table itself --------------------------------------------------------------------------------------------

def test_the_core_in_the_table_is_exactly_what_the_image_installs():
    words = set(re.sub(r"#.*", "", PACKAGES.read_text()).split())
    core = [t["package"] for t in table()["core"]]
    assert core == CORE
    assert set(core) <= words


def test_every_kit_follows_a_hamradio_task_and_lists_checked_packages():
    doc = json.loads(TABLE.read_text())
    assert doc["schema"] == SCHEMA and doc["checked"]["suite"] == "trixie"
    ids = [k["id"] for k in doc["kits"]]
    assert len(ids) == len(set(ids)) and {"packet-aprs", "digital-modes", "sdr", "satellite", "logging", "digital-voice",
                                          "meshtastic", "rig-control"} <= set(ids)
    for k in doc["kits"]:
        assert re.fullmatch(r"hamradio-[a-z]+", k["task"]), k
        assert k["packages"], k
        for p in k["packages"]:
            assert re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", p["name"]) and p["version"] and isinstance(p["installed_kib"], int), p
            assert isinstance(p["gui"], bool)


@pytest.mark.parametrize("gui", ["wsjtx", "fldigi", "js8call", "gqrx-sdr", "gpredict", "xastir", "freedv", "cqrlog"])
def test_gui_programs_are_kits_never_the_base_image(gui):
    words = set(re.sub(r"#.*", "", PACKAGES.read_text()).split())
    assert gui not in words
    assert any(p["name"] == gui and p["gui"] for k in table()["kits"] for p in k["packages"])


def test_meshtastic_is_a_kit_not_the_base_image_because_it_brings_bluez():
    words = set(re.sub(r"#.*", "", PACKAGES.read_text()).split())
    assert not {"python3-meshtastic", "bluez"} & words
    mesh = next(k for k in table()["kits"] if k["id"] == "meshtastic")
    assert [p["name"] for p in mesh["packages"]] == ["python3-meshtastic"] and "bluez" in mesh["description"].lower()


def test_the_receiver_ids_are_debians_rtlsdr_list():
    rx = table()["receivers"]
    assert rx["source"].startswith("https://sources.debian.org/src/rtl-sdr/")
    assert {"0bda:2838", "0bda:2832"} <= set(rx["ids"]) and len(rx["ids"]) == len(set(rx["ids"])) == 42
    assert all(re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{4}", i) for i in rx["ids"])
