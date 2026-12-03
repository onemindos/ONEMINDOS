# SPDX-License-Identifier: Apache-2.0
"""Market 2.0 tasks 8 and 9: curated Flathub browsers through the same approval, and one registry of every app."""

from __future__ import annotations

from conftest import ADULT, AGENT, OWNER
from onemind_core.desktopapps import CURATED
from test_appstore import run
from test_desktop_apps import RecordingHost, approve, ask, box, settled  # noqa: F401

BRAVE = "com.brave.Browser"


def registry(c, headers=OWNER):
    r = c.get("/v1/app-registry", headers=headers)
    assert r.status_code == 200, r.text
    return {row["id"]: row for row in r.json()}


def test_curated_browsers_carry_flathub_facts_and_install_only_after_owner_approval(box):
    view = box.get("/v1/desktop-apps", headers=OWNER).json()
    curated = {c["app_id"]: c for c in view["curated"]}
    assert list(curated) == ["com.brave.Browser", "org.mozilla.firefox", "org.chromium.Chromium"]
    assert (curated[BRAVE]["risk"], curated[BRAVE]["verified_by"], curated[BRAVE]["licence"]) == ("green", "Brave Software", "MPL-2.0")
    assert curated["org.chromium.Chromium"]["risk"] == "amber" and curated["org.chromium.Chromium"]["verified_by"] is None
    assert "com.google.Chrome" not in curated  # MARKET-Z4 is the founder's call
    r = ask(box, "install", BRAVE)
    assert r.json()["state"] == "awaiting_approval" and box.svc.host.installed == {}
    assert box.post(f"/v1/actions/{r.json()['id']}/approve", headers=ADULT).status_code == 403
    assert approve(box, r).status_code == 200 and settled(box, r)["state"] == "succeeded"
    assert {c["app_id"]: c["installed"] for c in box.get("/v1/desktop-apps", headers=OWNER).json()["curated"]}[BRAVE] is True


def test_every_installed_app_is_in_the_registry_and_leaves_it_when_removed(box):
    rows = registry(box)
    notes = rows["notes"]
    assert notes["kind"] == "builtin" and notes["open"]["route"] and notes["verbs"] == ["open"]
    assert "uptime-kuma" not in rows and BRAVE not in rows  # nothing installed yet: not registered
    assert run(box, box.clock, "app.install", {"app_id": "uptime-kuma"}).json()["state"] == "succeeded"
    box.svc.host.install(BRAVE)
    rows = registry(box)
    kuma, brave = rows["uptime-kuma"], rows[BRAVE]
    assert (kuma["kind"], kuma["open"], kuma["cli"]) == ("market", {"route": "/installed/uptime-kuma", "flatpak": None}, "apps info uptime-kuma")
    assert {"update", "remove"} <= set(kuma["verbs"]) and "request_action" in kuma["mcp_tools"]
    assert "uptime-kuma" in kuma["search"] and kuma["panels"]
    assert (brave["kind"], brave["open"]["flatpak"], brave["verbs"]) == ("desktop", BRAVE, ["launch", "update", "remove"])
    box.svc.host.remove(BRAVE)
    assert BRAVE not in registry(box)


def test_registry_follows_each_lists_own_audience(box):
    run(box, box.clock, "app.install", {"app_id": "uptime-kuma"})
    box.svc.host.install(BRAVE)
    adult = registry(box, ADULT)
    assert BRAVE not in adult  # desktop apps are the owner's, as in GET /v1/desktop-apps
    agent = registry(box, AGENT)
    assert BRAVE not in agent and all(r["kind"] != "builtin" or r["mcp_tools"] for r in agent.values())
    box.svc.host.up = False  # no Flatpak host: desktop rows simply vanish, the rest stays
    assert BRAVE not in registry(box) and "uptime-kuma" in registry(box)


def test_curated_list_is_well_formed():
    ids = [c["app_id"] for c in CURATED]
    assert len(ids) == len(set(ids)) and all(c["category"] == "browser" for c in CURATED)
