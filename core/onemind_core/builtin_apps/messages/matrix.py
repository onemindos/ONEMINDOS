# SPDX-License-Identifier: Apache-2.0
"""A restricted Matrix client for the box's dedicated Messages application service."""

from dataclasses import dataclass
from hashlib import sha256
from ipaddress import ip_address
from pathlib import Path
from secrets import token_hex
from threading import RLock
from typing import Literal
from urllib.parse import quote, urlsplit

import httpx
from pydantic import BaseModel, Field

from ...errors import ApiError
from ...sections import config_section


@config_section("messages")
@dataclass(frozen=True)
class MessagesSettings:
    origin: str | None = None
    server_name: str = "messages.onemind.internal"
    credential_file: Path | None = None

    def validate(self) -> None:
        if self.origin is None and self.credential_file is None:
            return
        try:
            url = urlsplit(self.origin or "")
            if (url.scheme in {"http", "https"} and url.port and ip_address(url.hostname or "").is_loopback
                    and not (url.username or url.password or url.path or url.query or url.fragment)
                    and self.credential_file):
                return
        except ValueError:
            pass
        raise ValueError("Messages needs a loopback origin and an application-service credential file")


class Room(BaseModel):
    id: str
    name: str
    invited: bool


class Message(BaseModel):
    id: str
    sender: str
    text: str
    timestamp_ms: int


class Chat(BaseModel):
    state: Literal["not_set_up", "activation_required", "ready"]
    address: str | None = None
    rooms: list[Room] = Field(default_factory=list)
    messages: list[Message] = Field(default_factory=list)
    older: str | None = None


def unavailable() -> ApiError:
    return ApiError(503, "unavailable", "The local Messages engine is unavailable", reason="engine_unavailable")


def _label(events, fallback):
    return next((event["content"]["name"] for event in events
                 if event.get("type") == "m.room.name" and isinstance(event.get("content", {}).get("name"), str)),
                fallback)


class Matrix:
    def __init__(self, settings: MessagesSettings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self.transport = transport
        self.tokens: dict[str, str] = {}
        self.auth_lock = RLock()

    def address(self, account: str) -> str:
        return f"@om_{sha256(account.encode()).hexdigest()}:{self.settings.server_name}"

    def call(self, method, path, address=None, *, data=None, params=None, accept=(), retry=True):
        settings = self.settings
        if settings.origin is None or settings.credential_file is None:
            raise unavailable()
        try:
            credential = self.login(address) if address else settings.credential_file.read_text(encoding="utf-8").strip()
            if not credential:
                raise unavailable()
            with httpx.Client(timeout=5, trust_env=False, transport=self.transport) as client:
                result = client.request(method, settings.origin + "/_matrix/client/v3/" + path, params=params,
                                        headers={"Authorization": f"Bearer {credential}"}, json=data)
            body = result.json()
            if not isinstance(body, dict):
                raise unavailable()
        except (httpx.HTTPError, OSError, ValueError):
            raise unavailable() from None
        if result.is_success or body.get("errcode") in accept:
            return body
        if address and retry and result.status_code == 401:
            with self.auth_lock:
                if self.tokens.get(address) == credential:
                    self.tokens.pop(address)
            return self.call(method, path, address, data=data, params=params, accept=accept, retry=False)
        if result.status_code in (403, 404) and address:
            raise ApiError(404, "not_found", "Conversation is unavailable to this account")
        if result.status_code == 429:
            raise ApiError(429, "rate_limited", "Messages is busy. Try again shortly.")
        raise unavailable()

    def login(self, address):
        # Conduit uses a device to track sync and history. Log in on behalf of the
        # scoped Matrix user on a stable gateway device, keeping its credential in RAM.
        with self.auth_lock:
            if cached := self.tokens.get(address):
                return cached
            data = self.call("POST", "login", data={
                "type": "m.login.application_service", "device_id": "ONEMIND_GATEWAY",
                "identifier": {"type": "m.id.user", "user": address.split(":")[0][1:]},
            })
            if data.get("user_id") != address or not (credential := data.get("access_token")):
                raise unavailable()
            self.tokens[address] = credential
            return credential

    def registered(self, address):
        return "errcode" not in self.call(
            "GET", f"profile/{quote(address, safe='')}", accept=("M_NOT_FOUND",),
        )

    def read(self, account, room=None, before=None):
        if self.settings.origin is None:
            return Chat(state="not_set_up")
        address = self.address(account)
        if not self.registered(address):
            return Chat(state="activation_required", address=address)
        if room:
            return self.history(address, room, before)
        matrix_filter = '{"presence":{"types":[]},"account_data":{"types":[]},"room":{"timeline":{"limit":0},"state":{"types":["m.room.name"]},"ephemeral":{"types":[]},"account_data":{"types":[]}}}'
        rooms = self.call("GET", "sync", address, params={"filter": matrix_filter}).get("rooms", {})
        return Chat(state="ready", address=address, rooms=[
            Room(id=room_id, name=_label(room_state.get(section, {}).get("events", []), room_id), invited=invited)
            for membership, section, invited in (("join", "state", False), ("invite", "invite_state", True))
            for room_id, room_state in rooms.get(membership, {}).items()
        ])

    def history(self, address, room, before):
        path = f"rooms/{quote(room, safe='')}"
        member = self.call("GET", f"{path}/state/m.room.member/{quote(address, safe='')}", address)
        if member.get("membership") != "join":
            raise ApiError(404, "not_found", "Conversation is unavailable to this account")
        params = {"dir": "b", "limit": 50, "filter": '{"types":["m.room.message"]}'}
        if before:
            params["from"] = before
        data = self.call("GET", f"{path}/messages", address, params=params)
        return Chat(state="ready", address=address, older=data.get("end"), messages=[
            Message(id=event["event_id"], sender=event["sender"], text=event["content"]["body"],
                    timestamp_ms=event["origin_server_ts"])
            for event in reversed(data.get("chunk", []))
            if event.get("type") == "m.room.message" and event.get("content", {}).get("msgtype") == "m.text"
            and isinstance(event["content"].get("body"), str)
        ])

    def activate(self, address):
        # Conduit treats accounts with no password hash as deactivated. Its exclusive
        # namespace bars password login; this value only establishes an active account.
        self.call("POST", "register", data={"type": "m.login.application_service",
                  "username": address.split(":")[0][1:], "password": token_hex(32), "inhibit_login": True}, accept=("M_USER_IN_USE",))

    def create(self, address, name, invite, transaction):
        local = self.settings.server_name
        if any(not person.endswith(f":{local}") or not self.registered(person) for person in invite):
            raise ApiError(404, "not_found", "Invitees must activate Messages on this box")
        alias = "om_" + sha256(f"{address}:{transaction}".encode()).hexdigest()
        data = self.call("POST", "createRoom", address, data={
            "room_alias_name": alias, "name": name, "invite": invite, "visibility": "private", "preset": "private_chat",
            "creation_content": {"m.federate": False},
            "initial_state": [{"type": "m.room.history_visibility", "state_key": "",
                               "content": {"history_visibility": "joined"}}],
        }, accept=("M_ROOM_IN_USE",))
        if data.get("errcode") == "M_ROOM_IN_USE":
            return self.call("GET", f"directory/room/{quote(f'#{alias}:{local}', safe='')}", address)["room_id"]
        return data["room_id"]

    def join(self, account, address, room):
        if not any(item.id == room for item in self.read(account).rooms):
            raise ApiError(404, "not_found", "Conversation is unavailable to this account")
        return self.call("POST", f"join/{quote(room, safe='')}", address, data={})["room_id"]

    def send(self, address, room, text, transaction):
        return self.call("PUT", f"rooms/{quote(room, safe='')}/send/m.room.message/{transaction}", address,
                         data={"msgtype": "m.text", "body": text})["event_id"]
