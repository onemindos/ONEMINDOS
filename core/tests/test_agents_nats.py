# SPDX-License-Identifier: Apache-2.0
"""#627: the AGENTS NATS account and one user per agent principal (natsconf.py, agents_nats.py).

internal/leaf/agents_accounts_test.go loads hub-accounts-agents.golden.conf into a real nats-server
v2.15 and proves the acceptance test: an agent serves its prompt and heartbeat and sends a request,
cannot publish a core subject or read another agent's prompt, has no JetStream, and is refused on
its next connect once its user line is gone. These tests pin the file it loads and the gateway side.
"""
from __future__ import annotations

import itertools
import re
from pathlib import Path

import pytest

from conftest import ADULT, AGENT, OWNER
from onemind_core import subjects
from onemind_core.agents_nats import agent_token
from onemind_core.mcp.tools import TOOL_NAMES
from onemind_core.natsconf import (AGENTS_LIMITS, AgentBinding, AgentUser, NodeAccount, agent_subjects_overlap,
                                   render_accounts)
from onemind_core.netconf import FabricSettings
from test_net import fabric_of, hs, kube, nc, net_settings  # noqa: F401 (pytest fixtures)

GOLDEN = Path(__file__).resolve().parents[2] / "internal" / "leaf" / "testdata" / "hub-accounts-agents.golden.conf"
PUB_A = "UBBUEVU3RVFLTSYWTDDLUC2TLY3YDZKKYWVTUOW4UFVUY6BICGH55O2Y"
PUB_B = "UC3WGTQV7ERIG2GOPKU7CXZ6B6DPY4S2DC4ZIUZ4XVZENDHGM3RRMZF3"
AGENTS = [AgentUser("bbb", PUB_B), AgentUser("aaa", PUB_A)]
KEY_PATH = "/v1/agents/agent:aaa/nats-key"
# MH-3: two Claude Code agents share the harness token "cc"; agent:aaa is a key from before MH-3.
BOUND_GOLDEN = GOLDEN.with_name("hub-accounts-agents-bound.golden.conf")
PUB_C = "UCH4Q6WXSDRREIN4FT4ZBC52YUC4MEINENCDUWFRI7AQDEBIVE7OP6JX"
MAC, LAPTOP = AgentBinding("cc", "zeus", "mac"), AgentBinding("cc", "zeus", "laptop")
BOUND = [AgentUser("cc-mac", PUB_A, binding=MAC), AgentUser("cc-laptop", PUB_B, binding=LAPTOP), AgentUser("aaa", PUB_C)]


def agents_block(text: str) -> str:
    return text[text.index("  AGENTS: {"):]


def allow_lists(line: str) -> tuple[list[str], list[str]]:
    pub = re.search(r"publish: \{allow: \[(.*?)\]\}", line).group(1)
    sub = re.search(r"subscribe: \{allow: \[(.*?)\]\}", line).group(1)
    return re.findall(r'"([^"]+)"', pub), re.findall(r'"([^"]+)"', sub)


# ---- the file the Go test loads -------------------------------------------------------------------
def test_agents_golden_matches_the_go_acceptance_test():
    assert render_accounts([], [], 0, AGENTS) == GOLDEN.read_text()


def test_removing_an_agent_removes_exactly_its_line():
    """The Go test revokes B by deleting B's line and reloading; that must be what the gateway writes."""
    without_b = "".join(line for line in GOLDEN.read_text().splitlines(keepends=True) if PUB_B not in line)
    assert render_accounts([], [], 0, [AgentUser("aaa", PUB_A)]) == without_b


def test_no_agents_leaves_the_file_as_before():
    nodes = [NodeAccount("aaa111", PUB_A)]
    plain = render_accounts(nodes)
    assert "AGENTS" not in plain and "agents." not in plain
    assert render_accounts(nodes, agents=[]) == plain


def test_each_agent_may_use_only_its_own_subjects():
    text = agents_block(render_accounts([], [], 0, AGENTS))
    line = next(x for x in text.splitlines() if PUB_A in x)
    pub, sub = allow_lists(line)
    assert pub == ["agents.prompt.aaa.*.*", "agents.status.aaa.*.*", "agents.hb.aaa.*.*", "_INBOX_aaa.>",
                   "onemind.request.agent.aaa.*"]
    assert sub == ["agents.prompt.aaa.*.*", "agents.status.aaa.*.*", "agents.hb.aaa.*.*", "_INBOX_aaa.>",
                   "$SRV.PING", "$SRV.INFO", "$SRV.STATS", "$SRV.*.aaa", "$SRV.*.aaa.*",
                   "$SRV.*.agents", "$SRV.*.agents.*"]  # MH-4: the stock Synadia "agents" micro service
    assert 'allowed_connection_types: ["STANDARD"]' in line and "allow_responses" in line
    for s in pub + sub:
        assert "bbb" not in s and s not in (">", "*") and not s.startswith(("$JS", "_INBOX.", "onemind.event",
                                                                              "onemind.asset", "onemind.node",
                                                                              "onemind.audit", "onemind.plugin"))
    # The one request subject is inside the registered tree, under the agent's own id.
    assert subjects.load().covers("onemind.request.agent.aaa.*").ok


def test_agents_account_has_limits_and_no_jetstream():
    text = agents_block(render_accounts([], [], 1 << 30, AGENTS))
    assert "jetstream" not in text
    # nats-server v2.15.3 parseAccountLimits knows exactly these four; any other name fails the config.
    assert {k for k, _ in AGENTS_LIMITS} == {"max_connections", "max_subscriptions", "max_payload", "max_leafnodes"}
    assert "limits: {max_connections: 64, max_subscriptions: 1024, max_payload: 262144, max_leafnodes: 0}" in text


@pytest.mark.parametrize("token", ["", "Hermes", "a.b", "a b", "a*", "a>", "x" * 64])
def test_agent_user_refuses_names_that_are_not_one_token(token):
    with pytest.raises(ValueError):
        AgentUser(token, PUB_A)


def test_agent_user_refuses_a_non_user_key():
    with pytest.raises(ValueError):
        AgentUser("aaa", "N" + PUB_A[1:])


@pytest.mark.parametrize("pid", ["hermes", "agent:a.b", "agent:", "user:aaa"])
def test_only_one_token_agent_principals_get_a_nats_user(pid):
    with pytest.raises(ValueError):
        agent_token(pid)
    assert agent_token("agent:aaa") == "aaa"


def test_no_generic_publish_or_kv_tool_for_agents():
    """Must refuse: generic publish or KV-put tools. Agents talk on their own subjects only."""
    assert not [t for t in TOOL_NAMES if re.search(r"publish|kv|put|nats|subject", t)]


# ---- the owner's routes and the accounts file ----------------------------------------------------
def accounts(client) -> str:
    path = client.app.state.gateway.settings.section(FabricSettings).nats_accounts_file
    return path.read_text() if path.exists() else ""


def test_owner_registers_and_removes_an_agent_key(nc):  # noqa: F811
    r = nc.get(KEY_PATH, headers=OWNER)
    assert r.status_code == 200 and r.json()["nkey"] is None and r.json()["subjects"] == []
    r = nc.put(KEY_PATH, json={"nkey": PUB_A}, headers=OWNER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["account"] == "AGENTS" and body["nkey"] == PUB_A and body["tools"] == []
    assert body["inbox_prefix"] == "_INBOX_aaa" and body["request_subject"] == "onemind.request.agent.aaa.mcp"
    text = accounts(nc)
    assert f'{{nkey: "{PUB_A}"' in text and "# agent:aaa" in text
    assert '{service: "onemind.request.agent.>", accounts: ["AGENTS"]}' in text
    # A new key replaces the old one: one user per agent principal.
    assert nc.put(KEY_PATH, json={"nkey": PUB_B}, headers=OWNER).status_code == 200
    assert PUB_A not in accounts(nc) and PUB_B in accounts(nc)
    r = nc.delete(KEY_PATH, headers=OWNER)
    assert r.status_code == 200 and r.json()["nkey"] is None
    assert "AGENTS" not in accounts(nc)
    assert nc.delete(KEY_PATH, headers=OWNER).status_code == 200  # removing twice is fine


def test_a_restart_writes_the_agent_users_back(nc):  # noqa: F811
    assert nc.put(KEY_PATH, json={"nkey": PUB_A}, headers=OWNER).status_code == 200
    path = nc.app.state.gateway.settings.section(FabricSettings).nats_accounts_file
    path.unlink()
    fabric_of(nc).reconcile()  # what the gateway runs at start
    assert PUB_A in path.read_text()


def test_cancelling_an_agent_removes_its_nats_user(nc):  # noqa: F811
    assert nc.put(KEY_PATH, json={"nkey": PUB_A}, headers=OWNER).status_code == 200
    r = nc.post("/v1/agents/agent:aaa/cancel", json={}, headers=OWNER)
    assert r.status_code == 200, r.text
    assert PUB_A not in accounts(nc)
    assert nc.get(KEY_PATH, headers=OWNER).json()["nkey"] is None


def fail_next_write(monkeypatch):
    """The next accounts-file write raises an OSError (a full or read-only disk); later ones work."""
    from onemind_core import fabric as fabric_mod
    real = fabric_mod.write_accounts
    calls = {"n": 0}

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError(28, "No space left on device")
        return real(*args, **kwargs)

    monkeypatch.setattr(fabric_mod, "write_accounts", flaky)


def test_a_retried_delete_after_a_failed_write_still_revokes(nc, monkeypatch):  # noqa: F811
    assert nc.put(KEY_PATH, json={"nkey": PUB_A}, headers=OWNER).status_code == 200
    fail_next_write(monkeypatch)
    r = nc.delete(KEY_PATH, headers=OWNER)
    assert r.status_code == 503, r.text
    assert r.json()["reason"] == "nats_accounts_unwritable"
    assert PUB_A in accounts(nc)  # the row is gone but the user line is still there
    r = nc.delete(KEY_PATH, headers=OWNER)  # the retry must take the line out, not just say 200
    assert r.status_code == 200 and r.json()["nkey"] is None
    assert PUB_A not in accounts(nc) and "AGENTS" not in accounts(nc)


def test_a_retried_cancel_after_a_failed_write_still_revokes(nc, monkeypatch):  # noqa: F811
    assert nc.put(KEY_PATH, json={"nkey": PUB_A}, headers=OWNER).status_code == 200
    fail_next_write(monkeypatch)
    r = nc.post("/v1/agents/agent:aaa/cancel", json={}, headers=OWNER)
    assert r.status_code == 503, r.text
    assert PUB_A in accounts(nc)
    r = nc.post("/v1/agents/agent:aaa/cancel", json={}, headers=OWNER)
    assert r.status_code == 200, r.text
    assert PUB_A not in accounts(nc)


@pytest.mark.parametrize("headers", [AGENT, ADULT])
def test_only_the_owner_sets_an_agent_key(nc, headers):  # noqa: F811
    assert nc.put(KEY_PATH, json={"nkey": PUB_A}, headers=headers).status_code == 403
    assert nc.delete(KEY_PATH, headers=headers).status_code == 403
    assert PUB_A not in accounts(nc)


@pytest.mark.parametrize("path,body", [
    ("/v1/agents/hermes/nats-key", {"nkey": PUB_A}),          # a static id: no subject token
    ("/v1/agents/agent:a.b/nats-key", {"nkey": PUB_A}),       # dotted: would own a prefix of another
    (KEY_PATH, {"nkey": "U" + "A" * 55}),                      # the checksum is wrong
    (KEY_PATH, {"nkey": PUB_A, "extra": 1}),
])
def test_bad_agent_keys_are_refused(nc, path, body):  # noqa: F811
    r = nc.put(path, json=body, headers=OWNER)
    assert r.status_code == 422, r.text
    assert "AGENTS" not in accounts(nc)


# ---- MH-3: bind by NKEY, not by the third subject token --------------------------------------------
def test_bound_golden_matches_the_go_acceptance_test():
    """internal/leaf TestBoundAgentsShareAHarnessButNotASubject loads this file into a real nats-server."""
    assert render_accounts([], [], 0, BOUND) == BOUND_GOLDEN.read_text()


def test_bound_agents_share_a_harness_but_never_a_subject():
    text = agents_block(render_accounts([], [], 0, BOUND))
    line = {pub: next(x for x in text.splitlines() if pub in x) for pub in (PUB_A, PUB_B, PUB_C)}
    own = ["agents.prompt.cc.zeus.mac", "agents.status.cc.zeus.mac", "agents.hb.cc.zeus.mac", "_INBOX_cc-mac.>"]
    pub, sub = allow_lists(line[PUB_A])
    assert pub == [*own, "onemind.request.agent.cc-mac.*"]
    assert sub == [*own, "$SRV.PING", "$SRV.INFO", "$SRV.STATS", "$SRV.*.cc-mac", "$SRV.*.cc-mac.*",
                   "$SRV.*.agents", "$SRV.*.agents.*"]
    assert not [s for s in pub + sub if "laptop" in s or ".aaa." in s or s.startswith("agents.") and "*" in s]
    # The key from before MH-3 keeps exactly the grant it had (same line as the #627 golden).
    old_line = next(x for x in agents_block(GOLDEN.read_text()).splitlines() if PUB_A in x)
    assert line[PUB_C] == old_line.replace(PUB_A, PUB_C)
    assert not any(agent_subjects_overlap(a, b) for a, b in itertools.combinations(BOUND, 2))


@pytest.mark.parametrize("a,b", [
    (AgentUser("cc", PUB_C), AgentUser("cc-mac", PUB_A, binding=MAC)),  # old token grant over the harness
    (AgentUser("cc-spy", PUB_C, binding=MAC), AgentUser("cc-mac", PUB_A, binding=MAC)),  # the same subjects
    (AgentUser("cc-all", PUB_C, binding=AgentBinding("cc", "zeus", "*")), AgentUser("cc-mac", PUB_A, binding=MAC)),
])
def test_overlapping_subjects_are_never_written(a, b):
    assert agent_subjects_overlap(a, b) and agent_subjects_overlap(b, a)
    with pytest.raises(ValueError, match="share protocol subjects"):
        render_accounts([], [], 0, [a, b])


@pytest.mark.parametrize("a,b", [
    (AgentBinding("cc", "zeus", "*"), AgentBinding("cc", "ann", "*")),
    (AgentBinding("cc", "zeus", "mac"), AgentBinding("codex", "zeus", "mac")),
    (AgentBinding("cc", "zeus", "mac"), None),  # agent:aaa keeps agents.*.aaa.*.*
])
def test_distinct_subjects_do_not_overlap(a, b):
    assert not agent_subjects_overlap(AgentUser("cc-mac", PUB_A, binding=a), AgentUser("aaa", PUB_B, binding=b))


@pytest.mark.parametrize("fields", [
    ("legacy", "zeus", "x"),  # the hub runtime's own harness
    ("Cc", "zeus", "mac"), ("-cc", "zeus", "mac"), ("cc", "ze.us", "mac"), ("cc", "*", "mac"), ("cc", "zeus", ">"),
    ("cc", "zeus", "mac.>"), ("cc", 'ze"us', "mac"), ("cc", "zeus", ""), ("cc", "zeus", "a b"), ("*", "zeus", "mac"),
])
def test_a_binding_is_three_plain_tokens(fields):
    with pytest.raises(ValueError):
        AgentBinding(*fields)


BOUND_PATH = "/v1/agents/agent:cc-mac/nats-key"
MAC_BODY = {"harness": "cc", "owner": "zeus", "instance": "mac"}


def test_owner_binds_keys_to_harness_subjects_without_overlap(nc):  # noqa: F811
    r = nc.put(BOUND_PATH, json={"nkey": PUB_A, "binding": MAC_BODY}, headers=OWNER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["binding"] == MAC_BODY and body["request_subject"] == "onemind.request.agent.cc-mac.mcp"
    assert body["subjects"] == ["agents.prompt.cc.zeus.mac", "agents.status.cc.zeus.mac", "agents.hb.cc.zeus.mac",
                                "_INBOX_cc-mac.>"]
    assert '"agents.hb.cc.zeus.mac"' in accounts(nc) and "agents.hb.cc-mac" not in accounts(nc)
    assert nc.put(BOUND_PATH, json={"nkey": PUB_A, "binding": MAC_BODY}, headers=OWNER).status_code == 200
    # A second Claude Code agent: the same harness, its own instance.
    laptop = {"nkey": PUB_B, "binding": {**MAC_BODY, "instance": "laptop"}}
    assert nc.put("/v1/agents/agent:cc-laptop/nats-key", json=laptop, headers=OWNER).status_code == 200
    # Nobody else may take the mac's subjects: the same binding, every session of cc for zeus, or the
    # pre-MH-3 token grant of an agent named "cc".
    for path, attempt in [("/v1/agents/agent:cc-spy/nats-key", {"nkey": PUB_C, "binding": MAC_BODY}),
                          ("/v1/agents/agent:cc-all/nats-key", {"nkey": PUB_C, "binding": {**MAC_BODY, "instance": "*"}}),
                          ("/v1/agents/agent:cc/nats-key", {"nkey": PUB_C})]:
        r = nc.put(path, json=attempt, headers=OWNER)
        assert r.status_code == 409 and r.json()["reason"] == "agent_subjects_taken", r.text
    assert PUB_C not in accounts(nc)
    # Another owner label is other subjects.
    ann = {"nkey": PUB_C, "binding": {**MAC_BODY, "owner": "ann", "instance": "*"}}
    assert nc.put("/v1/agents/agent:cc-ann/nats-key", json=ann, headers=OWNER).status_code == 200
    # The same key keeps its broker user, so it cannot silently move to other subjects.
    for attempt in ({"nkey": PUB_A, "binding": {**MAC_BODY, "instance": "studio"}}, {"nkey": PUB_A}):
        r = nc.put(BOUND_PATH, json=attempt, headers=OWNER)
        assert r.status_code == 409 and r.json()["reason"] == "agent_binding_changed", r.text
    assert nc.get(BOUND_PATH, headers=OWNER).json()["binding"] == MAC_BODY


def test_a_token_grant_blocks_a_binding_over_its_subjects(nc):  # noqa: F811
    assert nc.put("/v1/agents/agent:cc/nats-key", json={"nkey": PUB_C}, headers=OWNER).status_code == 200
    r = nc.put(BOUND_PATH, json={"nkey": PUB_A, "binding": MAC_BODY}, headers=OWNER)
    assert r.status_code == 409 and r.json()["reason"] == "agent_subjects_taken"
    assert PUB_A not in accounts(nc)


@pytest.mark.parametrize("headers", [AGENT, ADULT])
def test_only_the_owner_binds_a_key(nc, headers):  # noqa: F811
    assert nc.put(BOUND_PATH, json={"nkey": PUB_A, "binding": MAC_BODY}, headers=headers).status_code == 403
    assert PUB_A not in accounts(nc)


@pytest.mark.parametrize("binding", [
    {**MAC_BODY, "harness": "legacy"}, {**MAC_BODY, "owner": "ze.us"}, {**MAC_BODY, "instance": ">"},
    {**MAC_BODY, "extra": "x"}, {"harness": "cc", "owner": "zeus"},
])
def test_bad_bindings_are_refused(nc, binding):  # noqa: F811
    r = nc.put(BOUND_PATH, json={"nkey": PUB_A, "binding": binding}, headers=OWNER)
    assert r.status_code == 422, r.text
    assert "AGENTS" not in accounts(nc)
