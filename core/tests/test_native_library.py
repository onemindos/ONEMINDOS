# SPDX-License-Identifier: Apache-2.0
"""Native Market readers use real gateway authentication and fixed service routes."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from shutil import copytree

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from conftest import AGENT, OWNER, write_scan
from onemind_core.app import create_app
from onemind_core.builtin_apps.media.catalogue import LibrarySettings, MAX_BYTES
from test_builtin_apps import mcp
from test_identity import LOCAL_PEER, enrol, id_settings, setup_bearer_owner, setup_owner

ROOT = Path(__file__).resolve().parents[2]
MEDIA = "/v1/native-library/media"
NEWS = "/v1/native-library/news"
BOOKS = "/v1/native-library/library"


@pytest.fixture
def reader(settings, clock, executor, request):
    for app in ("jellyfin", "freshrss", "calibre-web"):
        destination = settings.apps_dir / app
        copytree(ROOT / "apps" / app, destination)
        if getattr(request, "param", None) == app:
            # A passing fixture exercises the API those currently blocked engines would
            # expose after an actual clean scan. It leaves the tracked scans untouched.
            manifest = destination / "onemind.app.yaml"
            data = yaml.safe_load(manifest.read_text())
            data["metadata"]["tier"] = "verified"
            manifest.write_text(yaml.safe_dump(data))
            write_scan(destination, clock.now - timedelta(days=1))
    config = id_settings(settings)
    with TestClient(create_app(config, clock=clock, executor=executor), client=LOCAL_PEER) as client:
        yield client


def test_native_library_requires_an_owner_session(reader):
    assert reader.get(MEDIA).status_code == 401
    assert reader.get(MEDIA, headers=OWNER).status_code == 403
    assert reader.get(MEDIA, headers=AGENT).status_code == 403
    setup_owner(reader)
    result = reader.get(MEDIA)
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {"engine": "jellyfin", "state": "not_installed", "items": []}
    adult = enrol(reader, "adult", "reader")
    assert adult.get(MEDIA).status_code == 403
    assert reader.get("/v1/native-library/unknown").status_code == 422


def test_native_library_reports_blocked_and_not_set_up_without_contacting_engine(reader, clock):
    setup_owner(reader)
    gateway = reader.app.state.gateway
    catalogue = reader.app.state.native_library

    def resolve(*_):
        pytest.fail("unavailable catalogue must not contact the resolver")

    catalogue.resolve = resolve
    gateway.repo.set_app_state("jellyfin", "installed", clock.now)
    assert reader.get(MEDIA).json() == {"engine": "jellyfin", "state": "not_set_up", "items": []}
    for app, path in (("freshrss", NEWS), ("calibre-web", BOOKS)):
        gateway.repo.set_app_state(app, "installed", clock.now)
        assert reader.get(path).json() == {"engine": app, "state": "blocked", "items": []}


def test_installed_jellyfin_reads_fixed_local_endpoint_and_mcp_only_exposes_status(reader, clock, tmp_path):
    owner = setup_bearer_owner(reader)
    gateway = reader.app.state.gateway
    gateway.repo.set_app_state("jellyfin", "installed", clock.now)
    catalogue = reader.app.state.native_library
    token_file = tmp_path / "reader-credential"
    token_file.write_text("test-only-credential\n")
    catalogue.settings = replace(catalogue.settings, jellyfin_credential_file=token_file)
    contact = []

    def resolve(namespace, port):
        assert (namespace, port) == ("app-jellyfin", 8096)
        contact.append("resolved")
        return "jellyfin.test"

    def upstream(request):
        assert request.method == "GET" and request.url.path == "/Items"
        assert request.url.host == "jellyfin.test" and request.url.port == 8096
        assert request.url.params["Limit"] == "24"
        assert request.url.params["SortBy"] == "DateCreated" and request.url.params["SortOrder"] == "Descending"
        assert request.headers["X-Emby-Token"] == token_file.read_text().strip()
        assert "Authorization" not in request.headers
        contact.append("read")
        return httpx.Response(200, json={"Items": [
            {"Id": "item", "Name": "Private recording", "Type": "Movie", "Path": "/media/private.mp4"},
            {"Id": "", "Name": "Incomplete item", "Type": "Movie"},
        ]})

    catalogue.resolve = resolve
    catalogue.transport = httpx.MockTransport(upstream)
    response = reader.get(MEDIA, headers=owner)
    assert response.status_code == 200, response.text
    assert response.json() == {"engine": "jellyfin", "state": "ready", "items": [
        {"id": "item", "title": "Private recording", "detail": "Movie"},
    ]}
    assert "private.mp4" not in response.text and "test-only-credential" not in response.text
    result = reader.post("/mcp", headers={**AGENT, "Accept": "application/json, text/event-stream"}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "native_library_status", "arguments": {"kind": "media"}},
    })
    assert result.status_code == 200, result.text
    assert result.json()["result"]["structuredContent"] == {"engine": "jellyfin", "state": "configured"}
    assert "Private recording" not in result.text and "test-only-credential" not in result.text
    assert contact == ["resolved", "read"]


@pytest.mark.parametrize(("reply", "state"), [
    (httpx.Response(401, json={"private": "hidden"}), "not_set_up"),
    (httpx.Response(302, headers={"Location": "https://untrusted.test/"}), "unavailable"),
    (httpx.Response(200, content=b"x" * (MAX_BYTES + 1)), "unavailable"),
    (httpx.Response(200, json={"unexpected": "private"}), "unavailable"),
])
def test_upstream_failures_do_not_return_untrusted_details_or_follow_redirects(reader, clock, tmp_path, reply, state):
    setup_owner(reader)
    gateway = reader.app.state.gateway
    gateway.repo.set_app_state("jellyfin", "installed", clock.now)
    catalogue = reader.app.state.native_library
    credential = tmp_path / "recorded-access"
    credential.write_text("test-only-credential")
    catalogue.settings = LibrarySettings(jellyfin_credential_file=credential)
    catalogue.resolve = lambda namespace, port: "jellyfin.test"
    calls = []

    def upstream(request):
        calls.append(request.url.host)
        return reply

    catalogue.transport = httpx.MockTransport(upstream)
    assert reader.get(MEDIA).json() == {"engine": "jellyfin", "state": state, "items": []}
    assert calls == ["jellyfin.test"]


def test_mcp_does_not_probe_the_credential_file_or_the_upstream(reader, clock, tmp_path):
    setup_owner(reader)
    gateway = reader.app.state.gateway
    gateway.repo.set_app_state("jellyfin", "installed", clock.now)
    catalogue = reader.app.state.native_library
    catalogue.settings = LibrarySettings(jellyfin_credential_file=tmp_path / "missing")

    def upstream(request):
        pytest.fail("the gateway must not send an upstream request without a usable credential")

    catalogue.resolve = lambda namespace, port: "jellyfin.test"
    catalogue.transport = httpx.MockTransport(upstream)
    assert reader.get(MEDIA).json() == {"engine": "jellyfin", "state": "not_set_up", "items": []}
    assert mcp(reader, AGENT, "tools/call", name="native_library_status", arguments={"kind": "media"})[
        "structuredContent"
    ] == {"engine": "jellyfin", "state": "configured"}


@pytest.mark.parametrize("reader,kind,port,route,header,credential,payload,item", [
    ("freshrss", "news", 80, "/api/greader.php/reader/api/0/stream/contents/reading-list",
     "GoogleLogin auth=reader-fixture", "reader-fixture",
     b'{"items":[{"id":"story","title":"Saved feed article","summary":{"content":"<strong>Plain</strong> &amp; safe"}}]}',
     {"id": "story", "title": "Saved feed article", "detail": "Plain & safe"}),
    ("calibre-web", "library", 8083, "/opds/new", "Basic cmVhZGVyOmZpeHR1cmU=", "reader:fixture",
     b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>book</id><title>Stored book</title>'
     b'<author><name>Example Author</name></author></entry></feed>',
     {"id": "book", "title": "Stored book", "detail": "Example Author"}),
], indirect=["reader"])
def test_news_and_books_use_their_fixed_local_read_protocols(reader, clock, tmp_path, kind, port, route, header,
                                                            credential, payload, item):
    owner = setup_bearer_owner(reader)
    engine = "freshrss" if kind == "news" else "calibre-web"
    reader.app.state.gateway.repo.set_app_state(engine, "installed", clock.now)
    catalogue = reader.app.state.native_library
    token_file = tmp_path / "read-access"
    token_file.write_text(credential)
    catalogue.settings = LibrarySettings(**{engine.replace("-", "_") + "_credential_file": token_file})

    def resolve(namespace, resolved_port):
        assert namespace == "app-" + engine and resolved_port == port
        return "library.test"

    def upstream(request):
        assert request.method == "GET" and request.url.path == route
        assert request.headers["Authorization"] == header
        assert request.url.host == "library.test" and (request.url.port or 80) == port
        return httpx.Response(200, content=payload)

    catalogue.resolve = resolve
    catalogue.transport = httpx.MockTransport(upstream)
    result = reader.get("/v1/native-library/" + kind, headers=owner)
    assert result.status_code == 200, result.text
    assert result.json() == {"engine": engine, "state": "ready", "items": [item]}
