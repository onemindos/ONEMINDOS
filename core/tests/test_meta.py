"""Contract §3: /healthz, /openapi.json, auth (401), /v1/instance, static dashboard."""

import json
from pathlib import Path

import pytest

from conftest import ADULT, AGENT, GUEST, OWNER, make_client
from onemind_core.guard import CSP


def test_healthz_is_open(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_recorder_microphone_and_draft_media_are_scoped_to_capture_document(client):
    capture = client.get("/apps/recorder/capture")
    assert capture.status_code == 200
    assert capture.headers["Permissions-Policy"] == "camera=(), microphone=(self), geolocation=(), payment=(), usb=()"
    assert capture.headers["Content-Security-Policy"] == CSP + "; media-src 'self' blob:"
    for path in ("/", "/apps/recorder", "/apps/recorder/capture/", "/apps/recorder/capture/other",
                 "/apps/recorder/playback/", "/apps/recorder/playback/other", "/v1/recorder"):
        response = client.get(path)
        assert response.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
        assert response.headers["Content-Security-Policy"] == CSP


def test_base_csp_allows_no_blob_media_outside_the_recorder(client):
    assert "media-src" not in CSP and "blob:" not in CSP
    for path in ("/", "/apps/notes", "/apps/calls/live", "/settings", "/v1/instance", "/healthz"):
        policy = client.get(path).headers["Content-Security-Policy"]
        assert "blob:" not in policy, path
        assert "media-src" not in policy, path


def test_recorder_playback_allows_only_extra_media_sources(client):
    playback = client.get("/apps/recorder/playback?file=recording-00000000-0000-0000-0000-000000000001.wav")
    assert playback.status_code == 200
    assert playback.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    assert playback.headers["Content-Security-Policy"] == CSP + "; media-src 'self' blob:"


def test_openapi_published_with_contract_paths(client):
    r = client.get("/openapi.json")
    assert r.status_code == 200
    paths = r.json()["paths"]
    for p in [
        "/healthz",
        "/v1/instance",
        "/v1/nodes",
        "/v1/nodes/{node_id}",
        "/v1/apps",
        "/v1/actions",
        "/v1/actions/{action_id}",
        "/v1/actions/{action_id}/approve",
        "/v1/actions/{action_id}/deny",
    ]:
        assert p in paths, p


def test_openapi_documents_contract_statuses_and_error_body(client):
    doc = client.get("/openapi.json").json()
    paths = doc["paths"]
    create = paths["/v1/actions"]["post"]["responses"]
    assert {"200", "201", "401", "403", "404", "409", "422"} <= set(create)
    assert "invalid_request with OneMind-Errors: 2, otherwise conflict" in create["422"]["description"]
    approve = paths["/v1/actions/{action_id}/approve"]["post"]["responses"]
    assert {"200", "401", "403", "404", "409"} <= set(approve)
    assert approve["403"]["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorBody")
    for path in ("/v1/instance", "/v1/nodes", "/v1/apps"):
        assert "401" in paths[path]["get"]["responses"], path
    err = doc["components"]["schemas"]["ErrorBody"]
    assert set(err["properties"]["error"]["enum"]) == {
        "permission_denied", "stale_precondition", "expired", "conflict",
        "outcome_unknown", "not_found", "unauthenticated",
        "rate_limited", "payload_too_large", "policy_refused", "unavailable",  # contract §12.2; §12.2: feature off or dependency down (backups, files storage, fabric joins); always with a reason
        "upgrade_required", "invalid_request", "method_not_allowed",
    }


def test_openapi_operations_are_routed(client):
    spec_path = Path(__file__).resolve().parents[2] / "sdk/openapi/onemind-v1.json"
    documents = (client.get("/openapi.json").json(), json.loads(spec_path.read_text(encoding="utf-8")))
    routed = {
        (method, route.path_format)
        for route in client.app.routes
        for method in getattr(route, "methods", ())
    }
    http_methods = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
    for source, doc in zip(("live", "committed"), documents, strict=True):
        listed = {(method.upper(), path) for path, item in doc["paths"].items()
                  for method in item if method in http_methods}
        assert listed
        assert not (missing := listed - routed), (source, sorted(missing))


def test_every_error_is_documented_as_json_error_body(client):
    # The gateway answers every error, validation failures included, with a JSON ErrorBody. Routes
    # that do not list 422 must not advertise FastAPI's HTTPValidationError (and its `loc` union),
    # and a text route (app logs) must not file its errors under text/plain.
    doc = client.get("/openapi.json").json()
    for path, ops in doc["paths"].items():
        for method, op in ops.items():
            for code, r in op["responses"].items():
                if code >= "400" and r.get("content"):
                    assert set(r["content"]) == {"application/json"}, (method, path, code)
                    assert r["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorBody"), (method, path)
    assert "HTTPValidationError" not in doc["components"]["schemas"]
    assert "ValidationError" not in doc["components"]["schemas"]


@pytest.mark.parametrize(
    "path",
    ["/v1/instance", "/v1/nodes", "/v1/nodes/x", "/v1/apps", "/v1/actions", "/v1/actions/x"],
)
@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer nope-not-a-real-token"}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer "}],
)
def test_missing_or_unknown_token_is_401(client, path, headers):
    r = client.get(path, headers=headers)
    assert r.status_code == 401
    assert r.json()["error"] == "unauthenticated"
    assert r.headers.get("www-authenticate") == "Bearer"


@pytest.mark.parametrize("path", ["/v1/actions", "/v1/actions/x/approve", "/v1/actions/x/deny"])
def test_post_without_token_is_401(client, path):
    r = client.post(path, json={})
    assert r.status_code == 401
    assert r.json()["error"] == "unauthenticated"


@pytest.mark.parametrize("headers", [OWNER, ADULT, GUEST, AGENT])
def test_instance_for_any_principal(client, headers):
    r = client.get("/v1/instance", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body == {"name": "Test OneMind", "version": "0.1.0", "hub_node_id": "abc123def456"}


def test_node_id_fallback_chain_matches_onemindd(tmp_path):
    import hashlib

    from onemind_core.config import derive_node_id

    etc, dbus = tmp_path / "etc-machine-id", tmp_path / "dbus-machine-id"
    h = lambda v: hashlib.sha256(v.encode()).hexdigest()[:12]
    dbus.write_text("dbus-id\n")
    assert derive_node_id((etc, dbus), "box") == h("dbus-id")  # /etc/machine-id missing
    etc.write_text("etc-id\n")
    assert derive_node_id((etc, dbus), "box") == h("etc-id")
    etc.write_text("")
    dbus.unlink()
    assert derive_node_id((etc, dbus), "box") == h("hostname:box")


def test_spa_serves_index_and_assets(client):
    r = client.get("/")
    assert r.status_code == 200 and "onemind-test-dist" in r.text
    r = client.get("/nodes/abc")  # client-side route -> index.html
    assert r.status_code == 200 and "onemind-test-dist" in r.text
    r = client.get("/assets/app.js")
    assert r.status_code == 200 and "asset" in r.text
    r = client.get("/assets/missing.js")
    assert r.status_code == 404


@pytest.mark.parametrize("path", ["/docs", "/redoc"])
def test_no_open_docs_uis(client, path):
    # Only /healthz and /openapi.json are open (section 3); /docs is just a dashboard route now.
    r = client.get(path)
    assert "swagger" not in r.text.lower() and "redoc" not in r.text.lower()


@pytest.mark.parametrize("path", ["/v1x", "/healthzone", "/docs-page", "/redocs/a"])
def test_spa_reserves_whole_segments_only(client, path):
    r = client.get(path)
    assert r.status_code == 200 and "onemind-test-dist" in r.text


def test_spa_does_not_swallow_api_routes(client):
    r = client.get("/v1/does-not-exist", headers=OWNER)
    assert r.status_code == 404
    assert r.json()["error"] == "not_found"


@pytest.mark.parametrize("path", ["/..%2Fsecret.txt", "/assets/..%2F..%2Fsecret.txt"])
def test_spa_blocks_path_traversal(settings, clock, tmp_path, path):
    # A real file just outside dist: without the is_relative_to guard it would be served.
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("onemind-test-dist")
    (tmp_path / "secret.txt").write_text("SENTINEL-outside-dist")
    with make_client(settings, clock, dashboard_dist=dist) as c:
        r = c.get(path)
        assert r.status_code == 404
        assert "SENTINEL" not in r.text


def test_no_dashboard_dist_means_404(settings, clock):
    with make_client(settings, clock, dashboard_dist=None) as c:
        r = c.get("/")
        assert r.status_code == 404
        assert r.json()["error"] == "not_found"


def test_tokens_file_missing_means_everything_401(settings, clock, tmp_path):
    with make_client(settings, clock, tokens_file=tmp_path / "nope.yaml") as c:
        assert c.get("/v1/instance", headers=OWNER).status_code == 401
        assert c.get("/healthz").status_code == 200
