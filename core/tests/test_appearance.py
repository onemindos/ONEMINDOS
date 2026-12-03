# SPDX-License-Identifier: Apache-2.0
"""GET /v1/appearance: one look for the hub, the phone and the desktop app (theme from the box)."""
from conftest import ADULT, AGENT, OWNER
from onemind_core.appearance import catalog

PATH = "/v1/appearance"
HOME = "/v1/me/home"


def lum(hex_):
    def ch(i):
        c = int(hex_[1 + 2 * i:3 + 2 * i], 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(0) + 0.7152 * ch(1) + 0.0722 * ch(2)


def contrast(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_every_accent_set_passes_wcag_aa_on_the_atlas_surfaces():
    cat = catalog()
    for accent_id, preset in cat["accents"].items():
        for theme in ("light", "dark"):
            s = preset[theme]
            for surface in cat["surfaces"][theme].values():
                assert contrast(s["accent"], surface) >= 4.5, (accent_id, theme, surface)
            assert contrast(s["text"], s["accent"]) >= 4.5, (accent_id, theme)
            assert contrast(s["text"], s["hover"]) >= 4.5, (accent_id, theme)
    assert cat["default"] in cat["accents"]


def test_defaults_before_anyone_chooses(client):
    r = client.get(PATH, headers=ADULT)
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["mode"] == "system" and v["from_person"] is False
    assert v["accent"]["id"] == "teal" and v["accent"]["source"] == "default"
    assert v["brand"]["name"] == "OneMind OS" and v["brand"]["box_name"]
    assert r.headers["etag"].startswith('"') and r.headers["cache-control"] == "no-store"


def test_follows_the_persons_home_and_changes_live(client):
    doc = client.get(HOME, headers=ADULT)
    body = doc.json()
    body["appearance"].update(theme="dark", accent="onemind", wallpaper="om-dusk-02", density="compact", reduce_motion="on")
    assert client.put(HOME, headers={**ADULT, "If-Match": doc.headers["etag"]}, json=body).status_code == 200
    first = client.get(PATH, headers=ADULT)
    v = first.json()
    assert (v["mode"], v["accent"]["id"], v["accent"]["source"]) == ("dark", "onemind", "chosen")
    assert v["accent"]["light"]["accent"] == "#b8141f" and v["accent"]["dark"]["accent"] == "#ff6a6f"
    assert v["wallpaper"] == {"id": "om-dusk-02"} and v["density"] == "compact" and v["reduce_motion"] == "on"
    assert v["from_person"] is True
    # Another person is untouched by it: the look is per person, the accent colours and brand come from the box.
    other = client.get(PATH, headers=OWNER).json()
    assert other["mode"] == "system" and other["from_person"] is False

    # A poll that sends the ETag back costs a 304 until something changes.
    same = client.get(PATH, headers={**ADULT, "If-None-Match": first.headers["etag"]})
    assert same.status_code == 304 and same.content == b""
    body["appearance"]["theme"] = "light"
    current = client.get(HOME, headers=ADULT).headers["etag"]
    assert client.put(HOME, headers={**ADULT, "If-Match": current}, json=body).status_code == 200
    changed = client.get(PATH, headers={**ADULT, "If-None-Match": first.headers["etag"]})
    assert changed.status_code == 200 and changed.json()["mode"] == "light"


def test_wallpaper_accent_and_unknown_names_fall_back_to_the_default_honestly(client):
    doc = client.get(HOME, headers=ADULT)
    body = doc.json()
    body["appearance"]["accent"] = "no-such-accent"
    assert client.put(HOME, headers={**ADULT, "If-Match": doc.headers["etag"]}, json=body).status_code == 200
    v = client.get(PATH, headers=ADULT).json()
    assert v["accent"]["id"] == "teal" and v["accent"]["source"] == "default"


def test_an_agent_has_no_look_and_no_token_is_refused(client):
    assert client.get(PATH, headers=AGENT).status_code == 403
    assert client.get(PATH).status_code == 401


def test_the_route_is_in_the_contract(client):
    op = client.app.openapi()["paths"][PATH]["get"]
    assert op["operationId"] == "appearance.get"
    assert "AppearanceView" in client.app.openapi()["components"]["schemas"]
