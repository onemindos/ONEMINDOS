# SPDX-License-Identifier: Apache-2.0
from conftest import GUEST, OWNER


def test_tak_registry_uses_catalog_status_without_synthesizing_devices(client):
    apps = client.get("/v1/builtin-apps", headers=OWNER).json()
    tak = next(row for row in apps if row["id"] == "tak")
    assert tak["route"] == "/tak"
    assert tak["kinds"] == ["device"]
    assert tak["mcp_tools"] == ["list_apps", "get_app"]
    assert "tak" not in {row["id"] for row in client.get("/v1/builtin-apps", headers=GUEST).json()}
    assert client.get("/v1/builtin-apps/tak/records", headers=OWNER).status_code == 409
