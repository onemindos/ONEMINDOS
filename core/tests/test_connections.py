# SPDX-License-Identifier: Apache-2.0
"""Accounts and connections (#775): a person's own API-key connections, sealed in, never shown back.

Acceptance: no response, log or audit entry contains the key; disconnect deletes the secret and the
data; an agent cannot list another person's connections (an agent cannot list any); an agent cannot
connect an account (owner approval is the person doing it themselves in Settings).
"""

import json
import logging
import os
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from conftest import ADULT, AGENT, GUEST, OWNER
from onemind_core.appsecrets.crypto import seal, unb64u
from onemind_core.connections.store import ConnectionRow

# Generated per run: nothing that looks like a credential is committed.
KEY = "sk-test-" + os.urandom(16).hex()


def sealed_key(client, provider: str, key: str = KEY, headers=OWNER) -> dict:
    pk = client.get("/v1/secrets/public-key", headers=headers).json()
    body = json.dumps({"key": key}).encode()
    return seal(unb64u(pk["key"]), body, f"onemind/connections/{provider}", pk["key_id"])


def connect(client, provider="openai", headers=OWNER, label="Work key"):
    return client.post("/v1/connections", json={"provider": provider, "label": label, "sealed": sealed_key(client, provider, headers=OWNER)},
                       headers=headers)


def provider_answers(client, status: int | None, seen: list | None = None):
    """Answer the provider check with `status`; None: the provider cannot be reached."""

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        if status is None:
            raise httpx.ConnectError("no route")
        return httpx.Response(status, json={"data": []})

    client.app.state.connections.transport = httpx.MockTransport(handler)


def rows(client) -> int:
    db = client.app.state.connections.repo.db
    with db.session() as s:
        return s.scalar(select(func.count()).select_from(ConnectionRow))


def everything_written(client, settings) -> str:
    parts = [settings.audit_path.read_text() if settings.audit_path.exists() else ""]
    if settings.db_url.startswith("sqlite:///"):
        parts.append(Path(settings.db_url[len("sqlite:///"):]).read_bytes().decode("latin-1"))
    return "\n".join(parts)


def test_connect_check_and_disconnect_never_show_the_key(client, settings, clock, caplog):
    caplog.set_level(logging.DEBUG)
    seen: list[httpx.Request] = []
    r = connect(client)
    assert r.status_code == 201, r.text
    con = r.json()
    assert con["provider"] == "openai" and con["label"] == "Work key"
    assert con["state"] == "stale" and con["last_sync_at"] is None  # connected, never checked yet
    cid = con["id"]
    answers = [r.text]

    provider_answers(client, 200, seen)
    r = client.post(f"/v1/connections/{cid}/check", headers=OWNER)
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "live" and r.json()["last_sync_at"]
    # The key went to the provider (and only there), as its documented header.
    assert seen[0].url.host == "api.openai.com" and seen[0].headers["authorization"] == f"Bearer {KEY}"
    answers.append(r.text)

    clock.advance(int(timedelta(hours=25).total_seconds()))
    r = client.get(f"/v1/connections/{cid}", headers=OWNER)
    assert r.json()["state"] == "stale"
    answers.append(r.text)

    provider_answers(client, 401)
    r = client.post(f"/v1/connections/{cid}/check", headers=OWNER)
    assert r.json()["state"] == "needs-sign-in"
    answers.append(r.text)
    listing = client.get("/v1/connections", headers=OWNER)
    assert [c["id"] for c in listing.json()["connections"]] == [cid]
    assert {p["id"] for p in listing.json()["providers"]} >= {"openai", "anthropic", "github"}
    answers.append(listing.text)

    written = everything_written(client, settings)
    assert KEY not in written and KEY not in caplog.text
    assert all(KEY not in a for a in answers)
    audit = settings.audit_path.read_text()
    assert "connection.connected" in audit and "connection.checked" in audit

    r = client.delete(f"/v1/connections/{cid}", headers=OWNER)
    assert r.status_code == 200 and r.json() == {"id": cid, "removed": True}
    assert rows(client) == 0
    assert client.get(f"/v1/connections/{cid}", headers=OWNER).status_code == 404
    assert client.get("/v1/connections", headers=OWNER).json()["connections"] == []
    assert "connection.disconnected" in settings.audit_path.read_text()
    assert KEY not in everything_written(client, settings) and KEY not in caplog.text


def test_unreachable_provider_keeps_the_state_and_says_why(client):
    cid = connect(client).json()["id"]
    provider_answers(client, 200)
    client.post(f"/v1/connections/{cid}/check", headers=OWNER)
    provider_answers(client, None)
    r = client.post(f"/v1/connections/{cid}/check", headers=OWNER)
    assert r.status_code == 200
    assert r.json()["state"] == "live" and r.json()["last_error"] == "unreachable"


def test_an_agent_cannot_list_see_or_connect(client, settings):
    cid = connect(client).json()["id"]
    r = client.get("/v1/connections", headers=AGENT)
    assert r.status_code == 403
    assert client.get(f"/v1/connections/{cid}", headers=AGENT).status_code == 403
    assert client.post(f"/v1/connections/{cid}/check", headers=AGENT).status_code == 403
    assert client.delete(f"/v1/connections/{cid}", headers=AGENT).status_code == 403
    r = client.post("/v1/connections", json={"provider": "github", "sealed": sealed_key(client, "github")}, headers=AGENT)
    assert r.status_code == 403 and r.json()["reason"] == "owner_approval_required"
    assert rows(client) == 1
    denied = [json.loads(line) for line in settings.audit_path.read_text().splitlines() if '"authz.denied"' in line]
    assert len(denied) == 5 and all(d["principal"]["kind"] == "agent" for d in denied)


def test_a_person_sees_and_changes_only_their_own(client):
    cid = connect(client).json()["id"]
    assert client.get("/v1/connections", headers=ADULT).json()["connections"] == []
    assert client.get(f"/v1/connections/{cid}", headers=ADULT).status_code == 404
    assert client.post(f"/v1/connections/{cid}/check", headers=ADULT).status_code == 404
    assert client.delete(f"/v1/connections/{cid}", headers=ADULT).status_code == 404
    mine = connect(client, "github", headers=ADULT)
    assert mine.status_code == 201
    assert [c["id"] for c in client.get("/v1/connections", headers=ADULT).json()["connections"]] == [mine.json()["id"]]
    assert [c["id"] for c in client.get("/v1/connections", headers=OWNER).json()["connections"]] == [cid]


def test_a_guest_cannot_connect(client):
    assert client.get("/v1/connections", headers=GUEST).status_code == 200
    assert connect(client, headers=GUEST).status_code == 403
    assert rows(client) == 0


@pytest.mark.parametrize("body", [
    {"provider": "github"},  # sealed to openai's context, sent as github: cannot be replayed
    {"provider": "no-such-provider"},
])
def test_sealed_key_for_another_provider_or_unknown_provider_is_refused(client, body):
    r = client.post("/v1/connections", json={**body, "sealed": sealed_key(client, "openai")}, headers=OWNER)
    assert r.status_code == 422
    assert KEY not in r.text
    assert rows(client) == 0


def test_plain_key_in_the_body_is_refused(client):
    r = client.post("/v1/connections", json={"provider": "openai", "key": KEY}, headers=OWNER)
    assert r.status_code == 422 and KEY not in r.text
    assert rows(client) == 0


def test_a_repeated_idempotency_key_returns_the_first_connection(client):
    body = {"provider": "openai", "sealed": sealed_key(client, "openai")}
    first = client.post("/v1/connections", json=body, headers={**OWNER, "Idempotency-Key": "k-1"})
    again = client.post("/v1/connections", json=body, headers={**OWNER, "Idempotency-Key": "k-1"})
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["id"] == first.json()["id"] and rows(client) == 1
    # The key is the person's own: another person's request with the same key is a new connection.
    other = client.post("/v1/connections", json=body, headers={**ADULT, "Idempotency-Key": "k-1"})
    assert other.status_code == 201 and rows(client) == 2
