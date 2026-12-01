# SPDX-License-Identifier: Apache-2.0
from conftest import OWNER


def test_legacy_saves_conversations_without_requiring_a_model(client):
    apps = client.get("/v1/builtin-apps", headers=OWNER).json()
    legacy = next(row for row in apps if row["id"] == "legacy")
    assert legacy["state"] == "records"
    assert legacy["kinds"] == ["conversation"]
    assert "get_legacy_records" in legacy["mcp_tools"]
    records = "/v1/builtin-apps/legacy/records"
    response = client.post(records, headers={**OWNER, "Idempotency-Key": "conversation"},
                           json={"kind": "conversation", "title": "Planning notes", "body": "Discuss budget"})
    assert response.status_code == 201, response.text
    assert client.get(records + "?q=budget", headers=OWNER).json()[0]["id"] == response.json()["id"]
