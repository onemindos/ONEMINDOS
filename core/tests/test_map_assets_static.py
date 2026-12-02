# SPDX-License-Identifier: Apache-2.0
"""I3 (MAP-2): the gateway serves the map glyphs and sprites from the dashboard build at /map-assets/, so labels
draw with no network. MapLibre asks for the font stack with its spaces percent-encoded."""

from conftest import make_client


def test_glyphs_and_sprites_are_served_by_the_box(settings, clock, tmp_path):
    dist = tmp_path / "dist"
    (dist / "map-assets/fonts/Noto Sans Regular").mkdir(parents=True)
    (dist / "map-assets/sprites/v3").mkdir(parents=True)
    (dist / "index.html").write_text("onemind-test-dist")
    (dist / "map-assets/fonts/Noto Sans Regular/0-255.pbf").write_bytes(b"\x0a\x04glyphs")
    (dist / "map-assets/sprites/v3/light.json").write_text("{}")
    with make_client(settings, clock, dashboard_dist=dist) as c:
        r = c.get("/map-assets/fonts/Noto%20Sans%20Regular/0-255.pbf")
        assert r.status_code == 200 and r.content == b"\x0a\x04glyphs"
        assert c.get("/map-assets/sprites/v3/light.json").status_code == 200
        # A range that was not shipped is a real 404 (never the SPA page), so MapLibre falls back instead of parsing HTML.
        missing = c.get("/map-assets/fonts/Noto%20Sans%20Regular/9999-10000.pbf")
        assert missing.status_code == 404 and "onemind-test-dist" not in missing.text
