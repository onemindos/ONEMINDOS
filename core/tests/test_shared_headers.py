# SPDX-License-Identifier: Apache-2.0
"""The shared header dicts in conftest cannot leak a change from one test into the next (core train #1627).

Starlette's TestClient.websocket_connect writes sec-websocket-key and friends into the headers dict it
is given. A test that passed OWNER itself left that key in OWNER, and a later real WebSocket handshake
in the same worker sent Sec-WebSocket-Key twice and was refused with 400.
"""

from __future__ import annotations

from starlette.applications import Starlette
from starlette.routing import WebSocketRoute
from starlette.testclient import TestClient

from conftest import OWNER, SHARED_HEADERS, restore_shared_headers


async def _hello(ws):
    await ws.accept()
    await ws.send_json({"ok": True})
    await ws.close()


def test_websocket_connect_writes_into_the_dict_it_is_given_so_tests_pass_a_copy():
    headers = {**OWNER}
    with TestClient(Starlette(routes=[WebSocketRoute("/ws", _hello)])).websocket_connect("/ws", headers=headers) as ws:
        assert ws.receive_json() == {"ok": True}
    assert "sec-websocket-key" in headers  # why passing OWNER itself leaked
    assert "sec-websocket-key" not in OWNER


def test_a_changed_shared_header_dict_is_reported_and_put_back():
    before = {name: dict(value) for name, value in SHARED_HEADERS.items()}
    OWNER.setdefault("sec-websocket-key", "testserver==")
    assert restore_shared_headers() == ["OWNER"]
    assert {name: dict(value) for name, value in SHARED_HEADERS.items()} == before
    assert restore_shared_headers() == []
