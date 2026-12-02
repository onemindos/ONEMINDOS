# SPDX-License-Identifier: Apache-2.0
"""Scoped gateway MCP with credentials provisioned by the owner."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

CredentialProvider = Callable[[], Awaitable[str | None]]


class _ToolMethods:
    async def list(self) -> list[dict]:
        tools = (await self._call("tools/list", {})).get("tools")
        if not isinstance(tools, list):
            raise ValueError("The gateway did not return an MCP tool list")
        return tools

    async def call(self, name: str, arguments: dict) -> dict:
        return await self._call("tools/call", {"name": name, "arguments": arguments})

    async def request_action(self, action_type: str, app_id: str, reason: str = "") -> dict:
        return await self.call("request_action", {"type": action_type, "app_id": app_id, "reason": reason})


def _request(request_id: str, method: str, params: dict) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


def _result(message, request_id: str) -> dict:
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or message.get("id") != request_id:
        raise ValueError("The gateway did not return a matching MCP result")
    error = message.get("error")
    if isinstance(error, dict) and isinstance(error.get("code"), int):
        raise _GatewayError(error["code"])
    if not isinstance(message.get("result"), dict) or "error" in message:
        raise ValueError("The gateway did not return a matching MCP result")
    return message["result"]


class _GatewayError(ValueError):
    def __init__(self, code: int):
        self.code = code
        super().__init__(f"OneMind MCP error {code}")


class Tools(_ToolMethods):
    def __init__(self, gateway_url: str, credential: str, *, verify=True):
        parsed = urlsplit(gateway_url)
        if (not parsed.hostname or parsed.username is not None or parsed.query or parsed.fragment
                or parsed.path not in ("", "/")
                or not (parsed.scheme == "https" or (parsed.scheme == "http"
                        and parsed.hostname in {"localhost", "127.0.0.1", "::1"}))):
            raise ValueError("Use a gateway HTTPS URL or a local loopback test URL")
        self._http = httpx.AsyncClient(base_url=gateway_url, verify=verify, timeout=10, trust_env=False,
                                      headers={"Authorization": f"Bearer {credential}"})

    async def close(self):
        await self._http.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.close()

    async def _call(self, method: str, params: dict) -> dict:
        request_id = str(uuid4())
        response = await self._http.post("/mcp", json=_request(request_id, method, params))
        response.raise_for_status()
        return _result(response.json(), request_id)


class NatsTools(_ToolMethods):
    """Scoped tools provided through an agent's authenticated broker connection."""

    def __init__(self, connection, subject: str):
        self._connection = connection
        self._subject = subject

    async def _call(self, method: str, params: dict) -> dict:
        request_id = str(uuid4())
        body = json.dumps(_request(request_id, method, params), ensure_ascii=False).encode()
        reply = await self._connection.request(self._subject, body, timeout=3)
        return _result(json.loads(reply.data), request_id)


async def wait_for_nats_approval(connection, subject: str, *, timeout=300, poll_interval=1) -> NatsTools:
    tools = NatsTools(connection, subject)
    async with asyncio.timeout(timeout):
        while True:
            try:
                await tools.list()
                return tools
            except _GatewayError as error:
                if error.code != -32003:
                    raise
            await asyncio.sleep(poll_interval)


async def wait_for_approval(gateway_url: str, provider: CredentialProvider, *, timeout=300, verify=True) -> Tools:
    """Wait for credential delivery and verify it with tools/list."""
    async with asyncio.timeout(timeout):
        while True:
            credential = await provider()
            if credential:
                tools = Tools(gateway_url, credential, verify=verify)
                try:
                    await tools.list()
                except httpx.HTTPStatusError as error:
                    await tools.close()
                    if error.response.status_code not in {401, 403}:
                        raise
                except BaseException:
                    await tools.close()
                    raise
                else:
                    return tools
            await asyncio.sleep(1)


def credential_from_file(path: Path) -> CredentialProvider:
    async def read() -> str | None:
        try:
            return (await asyncio.to_thread(path.read_text)).strip() or None
        except FileNotFoundError:
            return None

    return read
