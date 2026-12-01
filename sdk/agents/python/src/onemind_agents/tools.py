# SPDX-License-Identifier: Apache-2.0
"""Scoped gateway MCP with credentials provisioned by the owner."""

import asyncio
from pathlib import Path
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

CredentialProvider = Callable[[], Awaitable[str | None]]


class Tools:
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
        response = await self._http.post("/mcp", json={
            "jsonrpc": "2.0", "id": request_id, "method": method, "params": params,
        })
        response.raise_for_status()
        message = response.json()
        if message.get("id") != request_id or "result" not in message or "error" in message:
            raise ValueError("The gateway did not return a matching MCP result")
        return message["result"]

    async def list(self) -> list[dict]:
        return (await self._call("tools/list", {}))["tools"]

    async def call(self, name: str, arguments: dict) -> dict:
        return await self._call("tools/call", {"name": name, "arguments": arguments})

    async def request_action(self, action_type: str, app_id: str, reason: str = "") -> dict:
        return await self.call("request_action", {"type": action_type, "app_id": app_id, "reason": reason})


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
