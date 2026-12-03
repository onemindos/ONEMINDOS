# SPDX-License-Identifier: Apache-2.0
"""MH-12: spec.agent names a harness; approving the install is the join approval, and the gateway mints the
app's bus key and hands the seed to the app Secret only."""

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from conftest import OWNER, action_body
from onemind_core.agents_nats import AgentNatsKeyRow
from onemind_core.catalog import Catalog, agent_spec_errors
from onemind_core.executors import AgentSecret
from onemind_core.natsconf import is_user_public_nkey, public_nkey_bytes

APP = "hermes-like"
SECRET = "hermes-like-onemind"
BASE = {"principal": True, "secret": SECRET}


def harness_app(settings, **fields):
    p = Path(settings.apps_dir) / APP / "onemind.app.yaml"
    agent = ", ".join(f"{k}: {json.dumps(v)}" for k, v in {**BASE, **fields}.items())
    p.write_text(p.read_text().replace(f"agent: {{principal: true, secret: {SECRET}}}", f"agent: {{{agent}}}"))


def run(client, clock, type_="app.install", key="k1"):
    r = client.post("/v1/actions", json=action_body(clock, app_id=APP, type_=type_, key=key), headers=OWNER)
    assert r.status_code == 201, r.text
    r = client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER)
    assert r.status_code == 200, r.text
    return r.json()


def keys(client):
    with client.app.state.repo._session() as s:
        return list(s.scalars(select(AgentNatsKeyRow)))


@pytest.mark.parametrize("agent,ok", [
    ({**BASE, "harness": "hermes"}, True),
    ({**BASE, "harness": "claude-code", "sessions": "multi", "scopes": ["apps:read", "actions:request"],
      "permissionMode": "always_ask"}, True),
    ({**BASE, "sessions": "multi"}, False),                                    # fields need a harness
    ({**BASE, "harness": "lobby"}, False),                                     # reserved for the hub
    ({**BASE, "harness": "Has.Dots"}, False),
    ({**BASE, "harness": "x", "sessions": "many"}, False),
    ({**BASE, "harness": "x", "permissionMode": "bypass"}, False),             # a manifest never loosens D-028
    ({**BASE, "harness": "x", "scopes": ["users:admin"]}, False),              # an agent may never hold it
    ({**BASE, "harness": "x", "scopes": ["actions:approve"]}, False),
    ({**BASE, "harness": "x", "scopes": ["nope:read"]}, False),
    ({**BASE, "harness": "x", "scopes": ["apps:read", "apps:read"]}, False),
    ({"principal": False, "harness": "x"}, False),
    ({**BASE, "harness": "x", "shell": True}, False),
])
def test_spec_agent_harness_validation(agent, ok):
    assert (agent_spec_errors({"agent": agent}) == []) is ok, agent_spec_errors({"agent": agent})


def test_catalog_reads_the_harness_fields(settings):
    harness_app(settings, harness="hermes", sessions="multi", scopes=["apps:read"])
    spec = Catalog(settings.apps_dir).load()[APP].agent
    assert (spec.harness, spec.sessions, spec.scopes, spec.permission_mode) == ("hermes", "multi", ("apps:read",), "always_ask")


def test_install_mints_the_seed_into_the_secret_and_registers_the_key(client, clock, executor, settings):
    harness_app(settings, harness="hermes", scopes=["apps:read"])
    client.app.state.catalog.load()  # pick up the edited manifest
    assert run(client, clock)["state"] == "succeeded"
    grant = executor.agents[-1]
    assert grant.nkey_seed and grant.nkey_seed.startswith("SU") and grant.nkey_seed not in repr(grant)
    (row,) = keys(client)
    assert row.principal_id == f"agent:{APP}" and is_user_public_nkey(row.nkey)
    assert (row.harness, row.owner_label, row.instance) == ("hermes", APP, "main")
    assert row.added_by == "owner"  # the approver of the install
    # the seed is the private half of the registered key, and is in the Secret only
    secret = json.loads(AgentSecret(grant.name, grant.principal_id, grant.gateway_url, grant.token,
                                    nkey_seed=grant.nkey_seed).manifest("app-x", APP))
    assert "ONEMIND_AGENT_NKEY_SEED" in secret["data"]
    assert public_nkey_bytes(row.nkey) is not None
    audit = settings.audit_path.read_text()
    assert grant.nkey_seed not in audit and grant.token not in audit
    joined = [json.loads(line) for line in audit.splitlines() if '"agent.harness.joined"' in line]
    assert joined and joined[0]["data"]["scopes"] == ["apps:read"] and joined[0]["data"]["permission_mode"] == "always_ask"


def test_multi_session_binds_every_instance(client, clock, executor, settings):
    harness_app(settings, harness="hermes", sessions="multi")
    client.app.state.catalog.load()
    run(client, clock)
    assert keys(client)[0].instance == "*"


def test_remove_drops_the_bus_key(client, clock, executor, settings):
    harness_app(settings, harness="hermes")
    client.app.state.catalog.load()
    run(client, clock)
    assert len(keys(client)) == 1
    run(client, clock, type_="app.remove", key="k2")
    assert keys(client) == []


def test_app_without_a_harness_gets_no_bus_key(client, clock, executor):
    run(client, clock)
    assert executor.agents[-1].nkey_seed is None and keys(client) == []
