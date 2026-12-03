# SPDX-License-Identifier: Apache-2.0
"""K4: the box walks its own read tools (GET /v1/selftest and the run_selftest MCP tool), read only."""

from __future__ import annotations

from conftest import AGENT, GUEST, OWNER
from onemind_core.selftest import SCHEMA, SELF
from onemind_core.surfaces.core import CORE_TOOLS
from test_mcp_read_tools import AREA, c, call  # noqa: F401  (c is the fixture)


def states(body):
    return {f["id"]: f for f in body["features"]}


def test_rest_walk_reports_each_read_tool_with_a_state_and_never_itself(c):
    r = c.get("/v1/selftest", headers=OWNER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["schema"] == SCHEMA and body["read_only"] is True
    got = states(body)
    assert SELF not in got
    assert {"get_instance", "list_nodes", "list_apps", "get_storage", "list_alerts"} <= set(got)
    assert got["get_instance"]["state"] == "works"
    assert got["get_node"]["state"] == "skipped" and "node_id" in got["get_node"]["detail"]
    s = body["summary"]
    assert s["total"] == len(body["features"]) == s["works"] + s["partly"] + s["broken"] + s["skipped"]
    assert {f["state"] for f in body["features"]} <= {"works", "partly", "broken", "skipped"}


def test_a_feature_that_is_off_is_partly_not_broken(c):
    got = states(c.get("/v1/selftest", headers=OWNER).json())
    # The test box has no weather, Nearby or backups set up: an honest "not here", never a failure.
    assert got["get_backup_status"]["state"] in ("works", "partly")
    assert all(f["state"] != "broken" for f in got.values()), {k: v for k, v in got.items() if v["state"] == "broken"}


def test_walk_only_runs_read_only_tools_and_changes_nothing(c):
    before = c.get("/v1/actions", headers=OWNER).json()
    body = c.get("/v1/selftest", headers=OWNER).json()
    reads = {t.name for t in CORE_TOOLS if t.effect == "read"}
    assert set(states(body)) <= reads
    assert "request_action" not in states(body)
    assert c.get("/v1/actions", headers=OWNER).json() == before


def test_mcp_tool_walks_with_the_callers_scopes_only(c):
    res = call(c, SELF)
    assert res["isError"] is False, res
    got = states(res["structuredContent"])
    assert SELF not in got and got["get_instance"]["state"] == "works"
    # The agent's own token has no logs:read or files:read, so those tools are not walked at all.
    assert "read_app_logs" not in states(call(c, SELF, headers={**AREA, "Authorization": AGENT["Authorization"]})["structuredContent"])


def test_children_and_strangers_cannot_run_it(c):
    assert c.get("/v1/selftest").status_code == 401
    assert c.get("/v1/selftest", headers=GUEST).status_code == 403
