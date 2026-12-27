# SPDX-License-Identifier: Apache-2.0
"""Shared pieces of the permission proof: a harmless recorder instead of real effects, and synthetic requesters."""

from __future__ import annotations

import itertools
import json
import socket
from datetime import timedelta

import pytest

from onemind_core.actions import ExecResult, FeatureAction, StandingGrant
from onemind_core.auth import Principal
from onemind_core.errors import ApiError

from conftest import OWNER

AGENT_P = Principal(id="hermes", kind="agent", role="agent")
OWNER_P = Principal(id="owner", kind="person", role="owner")
AUTOMATION_P = Principal(id="automation:proof", kind="automation", role="automation")
WRITE, SENSITIVE, DESTRUCTIVE, PHYSICAL = "proof.write", "proof.sensitive", "proof.destructive", "proof.physical"
_keys = itertools.count()


class Recorder:
    """Stands in for every effect: it only remembers that it was called."""

    def __init__(self):
        self.ran: list[str] = []

    def run(self, action, finish):
        self.ran.append(action.id)
        finish(ExecResult("succeeded", "recorded"))


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """The proof never leaves this process: any internet socket connection fails the test."""
    real = socket.socket.connect

    def connect(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            raise AssertionError(f"the test subject tried to connect to {address}")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


@pytest.fixture
def recorder(client):
    r = Recorder()
    who = frozenset({"person", "agent", "automation"})
    for name, risk in ((WRITE, "write"), (SENSITIVE, "sensitive"), (DESTRUCTIVE, "destructive")):
        client.app.state.actions.register_type(name, FeatureAction(risk=risk, run=r.run, requesters=who))
    client.app.state.actions.register_type(PHYSICAL, FeatureAction(
        risk="write", run=r.run, requesters=frozenset({"person", "agent"}), physical=True))
    return r


def ask(client, clock, who=AGENT_P, type_=WRITE, params=None, key=None):
    a, _ = client.app.state.actions.request_feature(
        who, type_, params or {}, idempotency_key=key or f"proof-{next(_keys)}", expires_at=clock.now + timedelta(minutes=10))
    return a


def answer(client, clock, **kw) -> str:
    """'refused' or the state the request ended in."""
    try:
        return ask(client, clock, **kw)["state"]
    except ApiError as e:
        assert e.status in (403, 409), e
        return "refused"


def rule(client, clock, types=(WRITE,), who=("agent:hermes",)):
    r = client.post("/v1/approval-policies", headers=OWNER, json={
        "allow": {"types": list(types), "requested_by": list(who), "params": {}}, "limits": {"per_day": 50},
        "expires_at": (clock.now + timedelta(days=7)).isoformat().replace("+00:00", "Z")})
    assert r.status_code == 201, r.text
    return r.json()


def yes_to_everything(client) -> None:
    """A rule store gone wrong: it says yes to every request it is asked about. Later checks must still hold."""
    client.app.state.actions.standing_approvals.insert(0, lambda _a: StandingGrant(
        Principal("policy:proof@1", "policy", "policy"), {"approved_via": "policy"}, lambda: None))


def audit(client) -> list[dict]:
    return [json.loads(x) for x in client.app.state.settings.audit_path.read_text().splitlines()]
