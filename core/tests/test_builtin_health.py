# SPDX-License-Identifier: Apache-2.0
from conftest import GUEST, OWNER


def test_health_links_to_real_monitoring_and_respects_roles(client):
    apps = client.get("/v1/builtin-apps", headers=OWNER).json()
    health = next(app for app in apps if app["id"] == "health")
    assert health["route"] == "/usage" and health["state"] == "existing"
    assert health["cli_group"] == "health"
    assert health["mcp_tools"] == ["list_nodes", "get_node"]
    assert client.get("/v1/usage", headers=OWNER).status_code == 200
    assert "health" not in {x["id"] for x in client.get("/v1/builtin-apps", headers=GUEST).json()}
