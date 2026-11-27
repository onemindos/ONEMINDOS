# SPDX-License-Identifier: Apache-2.0
"""Tip search for people and agents (#1286): GET /v1/tips/search and the read-only MCP tool tips_search.

Only shipped tip text: no one's seen or dismissed state reaches an agent. The person-only routes stay
person-only. Switching Tips off hides and refuses the tool, as BuiltinGate refuses the route.
"""

from __future__ import annotations

import copy
import json
from dataclasses import replace

import pytest
import yaml
from fastapi.testclient import TestClient

from conftest import ADULT, OWNER
from onemind_core.app import create_app
from onemind_core.mcp.authz import TOOL_SCOPES
from onemind_core.surfaces.core import CORE_TOOLS
from test_appstore import run
from test_mcp import H, rpc
from test_tips import PACK, box, tip, with_tips, write_pack  # noqa: F401 (pytest fixture)

DOCS_TOKEN = "docs-reader-agent-token-0123456789"
DOCS = {**H, "Authorization": f"Bearer {DOCS_TOKEN}"}
PLAIN = H  # the conftest agent: no `scopes:` (v0), so no docs:read


@pytest.fixture
def c(settings, clock, executor, tmp_path, box):  # noqa: F811
    doc = copy.deepcopy(PACK)
    doc["tips"] += [tip("turn-on-backups", "getting-started", body="Switch backups on in Settings."),
                    tip("restore-a-backup", "getting-started", roles=["owner"], body="Restore a backup snapshot.")]
    write_pack(box["dir"], doc)
    f = tmp_path / "tokens.yaml"
    tokens = yaml.safe_load(settings.tokens_file.read_text())
    tokens["tokens"][DOCS_TOKEN] = {"id": "docs-agent", "kind": "agent", "role": "agent", "scopes": ["v0", "docs:read"]}
    f.write_text(yaml.safe_dump(tokens))
    s = with_tips(replace(settings, tokens_file=f), box)
    with TestClient(create_app(s, clock=clock, executor=executor)) as client:
        yield client


def call(c, name, args, headers=DOCS):
    return rpc(c, "tools/call", {"name": name, "arguments": args}, headers=headers).json()["result"]


def test_people_search_shipped_text_by_role_with_no_state(c):
    assert c.post("/v1/tips/turn-on-backups/state", json={"state": "dismissed"}, headers=OWNER).status_code == 200
    r = c.get("/v1/tips/search", params={"q": "backup"}, headers=OWNER)
    assert r.status_code == 200, r.text
    assert [t["id"] for t in r.json()["tips"]] == ["turn-on-backups", "restore-a-backup"]
    assert all(set(t) == {"id", "title", "collection", "body", "opens"} for t in r.json()["tips"])
    assert "dismissed" not in r.text  # the person's own state stays on the person-only routes
    assert [t["id"] for t in c.get("/v1/tips/search", params={"q": "backup"}, headers=ADULT).json()["tips"]] \
        == ["turn-on-backups"]  # the owner-only tip follows the same role filter as GET /v1/tips
    assert c.get("/v1/tips/search", params={"q": "backup snapshot"}, headers=OWNER).json()["tips"][0]["id"] \
        == "restore-a-backup"  # every word must match
    assert c.get("/v1/tips/search", headers=OWNER).status_code == 422


def test_an_agent_reads_tip_text_with_docs_read_and_nothing_else(c):
    r = c.get("/v1/tips/search", params={"q": "backup"}, headers=DOCS)
    assert r.status_code == 200 and [t["id"] for t in r.json()["tips"]] == ["turn-on-backups"]  # everyone's tips only
    # Over REST an agent's role read scopes include docs:read: the same shipped text, never anyone's state.
    # The MCP tool is the one granted by name (below).
    assert [t["id"] for t in c.get("/v1/tips/search", params={"q": "backup"}, headers=PLAIN).json()["tips"]] \
        == ["turn-on-backups"]
    for path in ("/v1/tips", "/v1/tips/collections", "/v1/tips/turn-on-backups"):
        assert c.get(path, headers=DOCS).status_code == 403, path  # person-only routes stay person-only
    assert c.post("/v1/tips/turn-on-backups/state", json={"state": "done"}, headers=DOCS).status_code == 403


def test_tips_search_is_a_read_tool_granted_by_name(c):
    t = next(t for t in CORE_TOOLS if t.name == "tips_search")
    assert t.effect == "read" and t.route == "GET /v1/tips/search" and TOOL_SCOPES["tips_search"] == "docs:read"
    listed = {x["name"]: x for x in rpc(c, "tools/list", headers=DOCS).json()["result"]["tools"]}
    assert listed["tips_search"]["annotations"]["readOnlyHint"] is True
    assert "tips_search" not in {x["name"] for x in rpc(c, "tools/list", headers=PLAIN).json()["result"]["tools"]}
    surfaced = next(x for x in c.get("/v1/surfaces", headers=OWNER).json()["tools"] if x["name"] == "tips_search")
    assert surfaced["effect"] == "read" and surfaced["action_type"] is None

    actions_before = c.get("/v1/actions", headers=OWNER).json()
    res = call(c, "tips_search", {"q": "backup"})
    assert not res["isError"]
    assert c.get("/v1/actions", headers=OWNER).json() == actions_before  # no write, no request, nothing to approve
    assert [x["id"] for x in res["structuredContent"]["tips"]] == ["turn-on-backups"]
    assert "state" not in json.dumps(res["structuredContent"]["tips"])
    denied = call(c, "tips_search", {"q": "backup"}, headers=PLAIN)
    assert denied["isError"] and denied["structuredContent"]["error"] == "permission_denied"


def test_switching_tips_off_hides_and_refuses_the_tool(c, clock):
    assert run(c, clock, "app.disable", {"app_id": "tips"}).json()["state"] == "succeeded"
    assert "tips_search" not in {x["name"] for x in rpc(c, "tools/list", headers=DOCS).json()["result"]["tools"]}
    assert call(c, "tips_search", {"q": "backup"})["structuredContent"]["error"] == "app_disabled"
    r = c.get("/v1/tips/search", params={"q": "backup"}, headers=DOCS)
    assert r.status_code == 409 and r.json()["reason"] == "app_disabled"
    assert run(c, clock, "app.enable", {"app_id": "tips"}).json()["state"] == "succeeded"
    assert not call(c, "tips_search", {"q": "backup"})["isError"]
