# SPDX-License-Identifier: Apache-2.0
import json
from uuid import UUID

import httpx

from conftest import ADULT, AGENT, GUEST, OWNER
from onemind_core.builtin_apps.messages.matrix import Matrix, MessagesSettings
from test_builtin_apps import credentials, mcp
from test_identity import csrf, enrol, idc, setup_owner  # noqa: F401 (fixture)

PATH = "/v1/messages/chat"
ROOM = "!private:messages.onemind.internal"
KEY = str(UUID(int=1))


def test_unconfigured_and_private_to_people(client):
    response = client.get(PATH, headers=OWNER)
    assert response.status_code == 200
    assert response.json()["state"] == "not_set_up"
    assert response.headers["Cache-Control"] == "no-store"
    assert client.get(PATH).status_code == 401
    assert client.get(PATH, headers=GUEST).status_code == 403
    assert client.get(PATH, headers=AGENT).status_code == 403
    assert client.post(PATH, headers=OWNER, json={"action": "activate"}).status_code == 422


def test_agent_sees_setup_status_and_no_chat(settings, clock, tmp_path):
    from conftest import make_client

    tokens, (_, agent, unscoped) = credentials(tmp_path)
    with make_client(settings, clock, tokens_file=tokens) as client:
        assert "get_messages_status" in {tool["name"] for tool in mcp(client, agent, "tools/list")["tools"]}
        assert "get_messages_status" not in {tool["name"] for tool in mcp(client, unscoped, "tools/list")["tools"]}
        reply = mcp(client, agent, "tools/call", name="get_messages_status", arguments={})
        assert reply["structuredContent"] == {"state": "not_set_up"}
        assert client.get(PATH, headers=agent).status_code == 403


def test_matrix_invitation_delivery_identity_and_private_event(idc, tmp_path):
    client = idc
    setup_owner(client)
    member = enrol(client, "adult", "test-household-member")
    previous = client.app.state.messages_matrix
    credential_file = tmp_path / "matrix"
    credential_file.write_text("test-fixture-key")
    settings = MessagesSettings(origin="http://localhost:8008", credential_file=credential_file)
    attendees = set()
    invites = []
    logins = {}
    matrix = Matrix(settings, httpx.MockTransport(lambda request: respond(request)))
    previous.settings = settings
    previous.transport = matrix.transport
    owner = matrix.address(client.get("/v1/me").json()["principal"]["id"])
    adult = matrix.address(member.get("/v1/me").json()["principal"]["id"])

    def respond(request):
        method, path, authorization = request.method, request.url.path, request.headers["Authorization"]
        body = json.loads(request.content) if request.content else {}
        if path.endswith("/register"):
            assert authorization == "Bearer test-fixture-key"
            assert body == {
                "type": "m.login.application_service",
                "username": body["username"],
                "inhibit_login": True,
            }
            user = "@" + body["username"] + ":messages.onemind.internal"
            assert user in {owner, adult}
            return httpx.Response(200, json={"user_id": user, "home_server": "messages.onemind.internal"})
        if "/profile/" in path:
            return httpx.Response(200, json={})
        if path.endswith("/login"):
            assert authorization == "Bearer test-fixture-key"
            assert body["type"] == "m.login.application_service" and body["device_id"] == "ONEMIND_GATEWAY"
            assert body["identifier"]["type"] == "m.id.user"
            user = "@" + body["identifier"]["user"] + ":messages.onemind.internal"
            assert user in {owner, adult}
            token = "fixture-device-" + str(len(logins))
            logins["Bearer " + token] = user
            return httpx.Response(200, json={"user_id": user, "access_token": token})
        person = logins[authorization]
        if path.endswith("/createRoom"):
            assert person == owner
            assert body["creation_content"] == {"m.federate": False}
            assert body["initial_state"][0]["content"] == {"history_visibility": "joined"}
            assert body["visibility"] == "private"
            invites.extend(body["invite"])
            attendees.add(person)
            return httpx.Response(200, json={"room_id": ROOM})
        if path.endswith("/sync"):
            rooms = {"invite": {ROOM: {}}} if person in invites and person not in attendees else {}
            return httpx.Response(200, json={"rooms": rooms})
        if "/join/" in path:
            assert person in invites
            attendees.add(person)
            return httpx.Response(200, json={"room_id": ROOM})
        if "/state/m.room.member/" in path:
            assert path.endswith(person)
            return httpx.Response(200, json={"membership": "join" if person in attendees else "invite"})
        if method == "PUT":
            assert person in attendees
            assert path.endswith("/send/m.room.message/" + KEY)
            assert body["body"] == "Private workshop chat"
            return httpx.Response(200, json={"event_id": "$test"})
        assert path.endswith("/messages") and person in attendees
        return httpx.Response(200, json={"chunk": [{
            "type": "m.room.message", "sender": owner, "event_id": "$test", "origin_server_ts": 1000,
            "content": {"msgtype": "m.text", "body": "Private workshop chat"},
        }]})

    def write(actor, **body):
        return actor.post(PATH, headers={**csrf(actor), "Idempotency-Key": KEY}, json=body)

    assert client.get(PATH).json()["address"] == owner
    assert member.get(PATH).json()["address"] == adult
    assert owner != adult
    assert client.post(PATH, headers={**OWNER, "Idempotency-Key": KEY}, json={"action": "activate"}).status_code == 403
    assert write(client, action="activate").status_code == 200
    assert write(member, action="activate").status_code == 200
    assert write(client, action="create", name="Workshop", invite=[adult]).json()["room_id"] == ROOM
    assert member.get(PATH, params={"room": ROOM}).status_code == 404
    assert member.get(PATH).json()["rooms"][0]["invited"]
    assert write(member, action="join", room_id=ROOM).status_code == 200
    assert write(client, action="send", room_id=ROOM, text="Private workshop chat").json()["event_id"] == "$test"
    history = member.get(PATH, params={"room": ROOM}).json()["messages"]
    assert history == [{"id": "$test", "sender": owner, "text": "Private workshop chat", "timestamp_ms": 1000}]
    assert client.get("/v1/search", headers=OWNER, params={"q": "Private workshop chat"}).json() == []
    assert "Private workshop chat" not in client.app.state.gateway.settings.audit_path.read_text()


def test_cli_proposal_requires_human_approval_and_keeps_text_private(client, monkeypatch):
    matrix = client.app.state.messages_matrix
    monkeypatch.setattr(matrix, "registered", lambda address: True)
    sends = []
    monkeypatch.setattr(matrix, "send", lambda *args: sends.append(args) or "$approved")
    body = {"action": "send", "room_id": ROOM, "text": "Private CLI draft"}
    owner = {**OWNER, "Idempotency-Key": KEY}
    queue = PATH + "?approval=true"
    assert client.post(queue, headers={**ADULT, "Idempotency-Key": KEY}, json=body).status_code == 403
    response = client.post(queue, headers=owner, json=body)
    assert response.status_code == 200, response.text
    action_id = response.json()["action_id"]
    assert sends == []
    assert client.get(PATH + "/requests/" + action_id, headers=OWNER).json() == body
    assert client.get(PATH + "/requests/" + action_id, headers=ADULT).status_code == 403
    assert client.post(queue, headers=owner, json={**body, "text": "Other"}).status_code == 409
    result = client.post(f"/v1/actions/{action_id}/approve", headers=OWNER)
    assert result.status_code == 200 and result.json()["state"] == "succeeded", result.text
    assert sends[0][1:3] == (ROOM, body["text"])
    assert len(sends) == 1
    assert body["text"] not in client.app.state.gateway.settings.audit_path.read_text()
    assert client.get(PATH + "/requests/" + action_id, headers=OWNER).status_code == 409
