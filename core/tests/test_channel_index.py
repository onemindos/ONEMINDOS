# SPDX-License-Identifier: Apache-2.0
"""Second review N-03: the signed catalogue index.json decides whether a channel app may be installed.

catalogue-build marks an app the nightly CI gate failed for a reason the box scan does not re-check (cosign,
smoke test, licence, ...) "withdrawn"; the gateway refuses it at request and again at approve, and it reads
the per-image CI observation itself. The release folder is laid out by hand as internal/update/catalog.go
leaves it (index.json beside apps/).
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from conftest import OWNER, action_body, make_client
from test_catalog_channel import _release

from onemind_core.appstore.channelindex import channel_problem
from onemind_core.catalog import Catalog

APP = "brand-new"


def image(cosign: str = "unsigned", **obs) -> dict:
    observation = {"scanned_at": "2026-12-02T05:00:00Z", "result": "pass", "smoke": "pass", "critical_fixable": 0,
                   "critical": 0, "high": 0, "secrets": 0, "clamav": 0, **obs}
    return {"ref": "docker.io/traefik/whoami", "observed": {"tag": "v1", "index_digest": "sha256:" + "a" * 64,
            "archs": ["amd64"]}, "provenance": {"class": "P3", "cosign": cosign},
            "ci_observation": observation}


def release(settings, tmp_path: Path, version: str = "1.1", *, state: str = "listed", index: bool = True,
            reason: str | None = None, img: dict | None = None) -> Path:
    channel = tmp_path / "chan"
    rel = _release(channel, version, {APP: settings.apps_dir / "whoami"})
    if index:
        entry = {"state": state, "images": [img or image()], **({"reason": reason} if reason else {})}
        (rel / "index.json").write_text(json.dumps({"apiVersion": "onemind.catalogue/v1", "version": version,
                                                    "built_at": "2026-12-02T06:00:00Z", "apps": {APP: entry}}))
    return channel


def request(c, clock, key="k1"):
    return c.post("/v1/actions", json=action_body(clock, app_id=APP, key=key), headers=OWNER)


def test_a_withdrawn_channel_app_is_refused_at_request(settings, clock, tmp_path):
    channel = release(settings, tmp_path, state="withdrawn", reason="cosign verify failed")
    with make_client(replace(settings, catalog_dir=channel), clock) as c:
        r = request(c, clock)
        assert r.status_code == 409, r.text
        assert "withdrawn" in r.json()["message"] and "cosign verify failed" in r.json()["message"]


def test_a_listed_channel_app_with_a_clean_observation_can_be_requested(settings, clock, tmp_path):
    channel = release(settings, tmp_path)
    with make_client(replace(settings, catalog_dir=channel), clock) as c:
        assert request(c, clock).status_code == 201


def test_withdrawal_after_the_request_is_refused_at_approve(settings, clock, tmp_path):
    channel = release(settings, tmp_path)
    with make_client(replace(settings, catalog_dir=channel), clock) as c:
        r = request(c, clock)
        assert r.status_code == 201, r.text
        release(settings, tmp_path, "1.2", state="incompatible")  # the next signed release moves `current`
        a = c.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
        assert a.status_code == 409 and "incompatible" in a.json()["message"]


def test_the_ci_observation_is_honoured_even_on_a_listed_app(settings, tmp_path):
    cat = lambda ch: Catalog(settings.apps_dir, channel_dir=ch)  # noqa: E731
    for n, (img, word) in enumerate([(image(cosign="failed"), "cosign"),
                                     (image(result="fail", smoke="fail"), "smoke"),
                                     (image(clamav=1, result="fail"), "malware"),
                                     (image(result="fail"), "does not re-check")]):
        ch = release(settings, tmp_path / str(n), img=img)
        app = cat(ch).get(APP)
        assert word in (channel_problem(ch, app) or ""), word
    # A fail that is only a fixable CRITICAL stays with the box scan, which re-checks CVEs itself.
    ch = release(settings, tmp_path / "cve", img=image(result="fail", critical_fixable=2, critical=2))
    assert channel_problem(ch, cat(ch).get(APP)) is None


def test_a_channel_release_without_an_index_is_refused_and_image_apps_are_not_affected(settings, tmp_path):
    ch = release(settings, tmp_path, index=False)
    cat = Catalog(settings.apps_dir, channel_dir=ch)
    assert "index.json" in channel_problem(ch, cat.get(APP))
    assert channel_problem(ch, cat.get("whoami")) is None  # the image's own app: its scan.json decides
