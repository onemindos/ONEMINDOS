# SPDX-License-Identifier: Apache-2.0
"""WO-135: the box's "OneMind is starting" page, a file, may see that the hub answers; nobody else's page may.

Only /healthz, only over a plain connection from the box itself, only asked for localhost or 127.0.0.1, says
Cross-Origin-Resource-Policy: cross-origin. Everything else keeps same-origin.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from conftest import OWNER

HEADER = "cross-origin-resource-policy"
HOME = ("192.0.2.10", 40000)          # RFC 5737: stands for a device in the home
BOX = ("127.0.0.1", 40000)


def ask(app, peer, host="localhost:8080", path="/healthz", scheme="http", **headers):
    c = TestClient(app, client=peer, base_url=f"{scheme}://{host}")
    return c.get(path, headers=headers)


@pytest.mark.parametrize("peer", [BOX, ("127.0.0.2", 1), ("::1", 40000), ("::ffff:127.0.0.1", 40000)])
@pytest.mark.parametrize("host", ["localhost:8080", "127.0.0.1:8080", "localhost", "127.0.0.1", "LOCALHOST:8080"])
def test_the_box_itself_may_read_the_health_check_from_a_page_that_is_a_file(client, peer, host):
    r = ask(client.app, peer, host)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert r.headers.get_list(HEADER) == ["cross-origin"]


@pytest.mark.parametrize("peer,host,scheme", [
    (HOME, "localhost:8080", "http"),                 # a forged Host from the home
    (HOME, "127.0.0.1:8080", "http"),
    (HOME, "onemind.local", "https"),
    (HOME, "localhost:8443", "https"),
    (("::ffff:192.0.2.10", 1), "localhost:8080", "http"),
    (("unix", 0), "localhost:8080", "http"),          # an address that is none
    (BOX, "localhost:8443", "https"),                 # the HTTPS doors, from the box too
    (BOX, "onemind.local:8443", "https"),
    (BOX, "onemind.local:8080", "http"),
    (BOX, "evil.example", "http"),                    # a foreign name that points at 127.0.0.1
    (BOX, "localhost.evil.example:8080", "http"),
    (BOX, "127.0.0.1.evil.example", "http"),
    (BOX, "localhost.:8080", "http"),
])
def test_everyone_else_gets_the_header_as_before(client, peer, host, scheme):
    r = ask(client.app, peer, host, scheme=scheme)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert r.headers.get_list(HEADER) == ["same-origin"]


@pytest.mark.parametrize("name", ["forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip"])
def test_a_forwarded_header_never_opens_it_and_closes_it_on_the_box(client, name):
    # From the home it claims to be the box; on the box it says that a program passes on somebody else's question.
    for peer in (HOME, BOX):
        r = ask(client.app, peer, **{name: "for=127.0.0.1" if name == "forwarded" else "127.0.0.1"})
        assert r.headers.get_list(HEADER) == ["same-origin"], (peer, name)


def test_two_host_headers_are_not_the_page(client):
    c = TestClient(client.app, client=BOX, base_url="http://localhost:8080")
    r = c.get("/healthz", headers=[("host", "localhost:8080"), ("host", "evil.example")])
    assert r.headers.get_list(HEADER) == ["same-origin"]


@pytest.mark.parametrize("path,status", [("/", 200), ("/v1/instance", 401), ("/v1/instance/name", 200),
                                         ("/v1/instance/dev-layer", 200), ("/openapi.json", None), ("/v1/nope", 404)])
def test_every_other_route_keeps_same_origin_on_the_box(client, path, status):
    r = ask(client.app, BOX, path=path)
    assert status is None or r.status_code == status
    assert r.headers.get_list(HEADER) == ["same-origin"]
    assert ask(client.app, BOX, path="/v1/nodes", **OWNER).headers.get_list(HEADER) == ["same-origin"]


def test_all_other_safety_headers_are_the_same_on_both(client):
    def rest(r):
        return sorted((k, v) for k, v in r.headers.multi_items() if k != HEADER)
    ours, theirs = ask(client.app, BOX), ask(client.app, HOME)
    assert ours.headers[HEADER] != theirs.headers[HEADER]
    assert rest(ours) == rest(theirs)
    assert {"content-security-policy", "x-content-type-options", "x-frame-options", "referrer-policy",
            "cross-origin-opener-policy", "permissions-policy"} <= {k for k, _ in rest(ours)}
