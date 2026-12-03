# SPDX-License-Identifier: Apache-2.0
"""spec.web.ownAuth: the phone's push client reaches ntfy's topic streams with ntfy's own credential,
and nothing else on an app host skips the OneMind sign-in (notifications leg 2, #1458)."""

from __future__ import annotations

import secrets
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from onemind_core.auth import TokenStore
from onemind_core.catalog import Catalog
from onemind_core.proxy import (
    AppProxy, AppProxyMiddleware, Timeouts, own_auth_matches, own_auth_patterns, token_session_resolver,
)
from test_proxy import manifest, upstream_port  # noqa: F401  (the fake upstream fixture)

PATHS = ["/*/json", "/*/sse", "/v1/health"]


@pytest.fixture
def env(tmp_path: Path, upstream_port):  # noqa: F811
    owner = secrets.token_urlsafe(24)
    (tmp_path / "tokens.yaml").write_text(yaml.safe_dump({"tokens": {owner: {"id": "owner", "kind": "person", "role": "owner"}}}))
    apps = tmp_path / "apps"
    for app_id, own in [("ntfy", {"paths": PATHS}), ("plain", None), ("broken", {"paths": ["/*/json", "/../x"]})]:
        m = manifest(app_id, upstream_port)
        if own:
            m["spec"]["web"]["ownAuth"] = own
        (apps / app_id).mkdir(parents=True)
        (apps / app_id / "onemind.app.yaml").write_text(yaml.safe_dump(m))
    proxy = AppProxy(Catalog(apps), lambda _id: "installed", token_session_resolver(TokenStore(tmp_path / "tokens.yaml")),
                     lambda ns, port: "127.0.0.1", box_domains=("onemind.local",),
                     timeouts=Timeouts(connect=1, read=0.5, ws_open=2), route_ttl=0)
    gw = FastAPI()

    @gw.get("/{rest:path}")
    def gateway(rest: str):
        return {"gateway": rest}

    gw.add_middleware(AppProxyMiddleware, proxy=proxy)
    return {"app": gw, "owner": owner}


def get(env, app, path, headers=None, method="GET"):
    c = TestClient(env["app"], base_url=f"http://{app}.onemind.local")
    return c.request(method, path, headers=headers or {})


def test_declared_path_reaches_the_app_with_its_own_credential_and_no_identity(env):
    r = get(env, "ntfy", "/up123/json?since=0", {"Authorization": "Bearer tk_abc", "Cookie": "onemind_session=x; a=1"})
    assert r.status_code == 200, r.text
    h = r.json()["headers"]
    assert r.json()["path"] == "/up123/json" and h["authorization"] == "Bearer tk_abc"
    assert "x-onemind-principal" not in h and "x-onemind-role" not in h
    assert h["cookie"] == "a=1"
    assert get(env, "ntfy", "/v1/health").status_code == 200


def test_basic_auth_of_the_app_is_forwarded_too(env):
    r = get(env, "ntfy", "/up123/sse", {"Authorization": "Basic dXNlcjpwYXNz"})
    assert r.status_code == 200 and r.json()["headers"]["authorization"] == "Basic dXNlcjpwYXNz"


@pytest.mark.parametrize("path", ["/", "/up123", "/up123/json/x", "/up123/raw", "/app/", "/v1/account", "/../json",
                                  "/%2e%2e/json", "/a%2Fb/json", "/v1/json/health"])
def test_every_other_path_still_needs_a_sign_in(env, path):
    assert get(env, "ntfy", path, {"Authorization": "Bearer tk_abc"}).status_code == 401


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_only_reads_skip_the_sign_in(env, method):
    assert get(env, "ntfy", "/up123/json", {"Authorization": "Bearer tk_abc"}, method).status_code == 401


def test_a_onemind_credential_is_never_forwarded(env):
    """A revoked or foreign om_ token on a declared path is dropped, not handed to the app."""
    for value in ("Bearer om_ses_deadbeef", "Bearer om_pat_x", "Bearer om_x"):
        r = get(env, "ntfy", "/up123/json", {"Authorization": value})
        assert r.status_code == 200 and "authorization" not in r.json()["headers"]


def test_apps_without_the_declaration_or_with_a_bad_one_are_unchanged(env):
    assert get(env, "plain", "/up123/json", {"Authorization": "Bearer tk_abc"}).status_code == 401
    assert get(env, "broken", "/up123/json", {"Authorization": "Bearer tk_abc"}).status_code == 401  # one bad entry voids all
    assert get(env, "nosuch", "/up123/json").status_code in (401, 404)


def test_a_signed_in_person_keeps_the_normal_path(env):
    r = get(env, "ntfy", "/up123/json", {"Authorization": f"Bearer {env['owner']}"})
    assert r.status_code == 200 and r.json()["headers"]["x-onemind-principal"] == "person:owner"


def test_pattern_parsing_fails_closed():
    assert own_auth_patterns({"ownAuth": {"paths": ["/*/json"]}}) == (("*", "json"),)
    for bad in (None, {}, {"ownAuth": {"paths": "/x"}}, {"ownAuth": {"paths": ["x"]}}, {"ownAuth": {"paths": ["/"]}},
                {"ownAuth": {"paths": ["/a/../b"]}}, {"ownAuth": {"paths": ["/a b"]}}, {"ownAuth": {"paths": ["/*"] * 17}},
                {"ownAuth": {"paths": ["/ok", 5]}}):
        assert own_auth_patterns(bad) == (), bad
    pats = (("*", "json"),)
    assert own_auth_matches(pats, "GET", "/abc,def/json") and not own_auth_matches(pats, "GET", "/a b/json")
    assert not own_auth_matches(pats, "GET", "//json") and not own_auth_matches(pats, "OPTIONS", "/a/json")
