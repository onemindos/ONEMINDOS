# SPDX-License-Identifier: Apache-2.0
import json

from conftest import OWNER
from onemind_core.builtin_apps.contacts.record import PREFIX, Contact

RECORDS = "/v1/builtin-apps/contacts/records"
REQUESTS = "/v1/builtin-apps/contacts/record-requests"
EMAIL = "@".join(("fixture", "example.test"))


def test_contacts_keep_legacy_rows_and_search_actual_contact_fields(client):
    events = []

    def collect(subject, data):
        if subject.startswith("onemind.event.contacts."):
            events.append((subject, json.loads(data)["data"]))

    client.app.state.gateway.events.publish = collect
    row = {"kind": "contact", "title": "Test contact", "place_id": "workshop"}
    legacy = client.post(RECORDS, headers={**OWNER, "Idempotency-Key": "legacy-contact"},
                         json={**row, "body": "Former address book note"})
    assert legacy.status_code == 201, legacy.text
    assert client.get(RECORDS, headers=OWNER).json() == [legacy.json()]
    address = Contact(phone="202-555-0134", email=EMAIL, address="Fixture Lane",
                      notes=legacy.json()["body"])
    detail = RECORDS + "/" + legacy.json()["id"]
    saved = client.put(detail, headers=OWNER,
                       json={**row, "body": PREFIX + address.model_dump_json(), "version": 1})
    assert saved.status_code == 200, saved.text
    assert saved.json()["place_id"] == "workshop"
    assert client.get(detail, headers=OWNER).json() == saved.json()
    assert client.get(RECORDS, params={"q": EMAIL}, headers=OWNER).json() == [saved.json()]
    hits = client.get("/v1/search", params={"q": "Fixture Lane", "types": "contact"}, headers=OWNER).json()
    assert [hit["id"] for hit in hits] == [saved.json()["id"]]
    assert client.get(RECORDS, params={"q": "onemind.contact"}, headers=OWNER).json() == []
    history = client.get(detail + "/history", headers=OWNER).json()
    assert [revision["version"] for revision in history] == [1, 2]
    assert history[0]["body"] == "Former address book note"
    assert events == [
        ("onemind.event.contacts.created", {"record_id": saved.json()["id"], "version": 1}),
        ("onemind.event.contacts.updated", {"record_id": saved.json()["id"], "version": 2}),
    ]


def test_invalid_contact_documents_neither_mutate_nor_file_for_approval(client):
    row = {"kind": "contact", "title": "Test contact", "body": PREFIX + json.dumps({"email": 12})}
    headers = {**OWNER, "Idempotency-Key": "bad-contact"}
    for path, body in ((RECORDS, row), (REQUESTS, {"change": "create", "record": row})):
        response = client.post(path, headers=headers, json=body)
        assert response.status_code == 422, response.text
        assert response.json()["reason"] == "invalid_contact"
    assert client.get(RECORDS, headers=OWNER).json() == []
