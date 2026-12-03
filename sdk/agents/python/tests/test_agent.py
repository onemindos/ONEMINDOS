# SPDX-License-Identifier: Apache-2.0

import asyncio
import json
import os
import re
import shutil
import socket
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import nats
import nkeys
import pytest

from onemind_agents import Agent, Identity, public_key

NATS_SERVER = shutil.which("nats-server")


@pytest.fixture
def broker(tmp_path):
    def key(name):
        path = tmp_path / name
        path.write_bytes(nkeys.encode_seed(os.urandom(32), nkeys.PREFIX_BYTE_USER))
        path.chmod(0o600)
        return path

    agent_seed, hub_seed = key("agent.nk"), key("hub.nk")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    config = tmp_path / "broker.conf"
    config.write_text(f"""listen: 127.0.0.1:{port}
authorization {{
 users: [
   {{nkey: "{public_key(hub_seed)}"}}
   {{nkey: "{public_key(agent_seed)}", permissions: {{
     publish: {{allow: ["agents.hb.test.*.*", "onemind.request.agent.test.mcp", "_INBOX_test.>"]}},
     subscribe: {{allow: ["agents.prompt.test.*.*", "agents.status.test.*.*", "$SRV.>", "_INBOX_test.>"]}},
     allow_responses: {{max: 1000, expires: "10m"}}
   }}}}
 ]
}}
""")
    with (tmp_path / "nats.log").open("w+") as log:
        with subprocess.Popen([NATS_SERVER, "-c", str(config)], stdout=log, stderr=log) as process:
            try:
                for _ in range(60):
                    if process.poll() is not None:
                        break
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                            yield f"nats://127.0.0.1:{port}", agent_seed, hub_seed
                            return
                    except OSError:
                        time.sleep(0.05)
                log.seek(0)
                pytest.fail(log.read() or "NATS did not start")
            finally:
                process.terminate()
                process.wait(timeout=5)


@pytest.fixture
def gateway():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path != "/mcp" or self.headers.get("Authorization") != "Bearer fixture-approved":
                self.send_error(403)
                return
            calls.append(request)
            result = {"tools": [{"name": "request_action"}]} if request["method"] == "tools/list" else {
                "structuredContent": {"action_id": "act_fixture", "state": "awaiting_approval"},
            }
            response = json.dumps({"jsonrpc": "2.0", "id": request["id"], "result": result}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{http.server_port}", calls
        finally:
            http.shutdown()
            thread.join()


@pytest.mark.skipif(NATS_SERVER is None, reason="nats-server is not installed")
@pytest.mark.parametrize("transport", ["http", "nats"])
def test_scoped_approval_and_live_stream(broker, gateway, transport):
    url, seed, hub_seed = broker
    gateway_url, calls = gateway
    identity = Identity("test", "household", "default")

    async def scenario():
        hub = await nats.connect(url, nkeys_seed=str(hub_seed))
        try:
            attempts = 0

            async def mcp(msg):
                nonlocal attempts
                request = json.loads(msg.data)
                calls.append(request)
                response = {"jsonrpc": "2.0", "id": request["id"]}
                if request["method"] == "tools/list":
                    attempts += 1
                    if attempts == 1:
                        response["error"] = {"code": -32003, "message": "Agent is awaiting approval"}
                    else:
                        response["result"] = {"tools": [{"name": "request_action"}]}
                else:
                    response["result"] = {"structuredContent": {"state": "awaiting_approval"}}
                await msg.respond(json.dumps(response).encode())

            if transport == "nats":
                await hub.subscribe("onemind.request.agent.test.mcp", cb=mcp)
            heartbeat = await hub.subscribe(identity.subject("hb"))
            await hub.flush()
            async with await Agent.connect(url, seed=seed, identity=identity) as agent:
                async def respond(text):
                    yield "Echo "
                    yield text

                await agent.serve(respond, capabilities=["echo"])
                packet = json.loads((await heartbeat.next_msg(timeout=2)).data)
                status = json.loads((await hub.request(identity.subject("status"), b"", timeout=2)).data)
                assert packet["instance_id"] == status["instance_id"]
                assert packet["interval_s"] == 30 and packet["capabilities"] == ["echo"]
                assert "prompt" not in packet["endpoints"] and packet["session"] == "default"
                with pytest.raises(nats.errors.NoRespondersError):
                    await hub.request("$SRV.INFO.agents", b"", timeout=0.3)
                assert agent.nc.new_inbox().startswith("_INBOX_test.")
                inbox = hub.new_inbox()
                replies = await hub.subscribe(inbox)
                with pytest.raises(nats.errors.NoRespondersError):
                    await hub.request(identity.subject("prompt"), b"Example", timeout=2)

                async def credential():
                    return "fixture-approved"

                if transport == "nats":
                    tools = await agent.wait_for_approval(poll_interval=0.01)
                    assert attempts == 2
                else:
                    tools = await agent.wait_for_approval(gateway_url, credential)
                ready = json.loads((await heartbeat.next_msg(timeout=2)).data)
                assert ready["endpoints"]["prompt"]["subject"] == identity.subject("prompt")
                assert ready["session"] == "default" and ready["protocol_version"] == "0.3"
                assert ready["endpoints"]["prompt"]["metadata"]["max_payload"] == "16KB"
                assert ready["endpoints"]["prompt"]["metadata"]["attachments_ok"] == "false"
                info = json.loads((await hub.request("$SRV.INFO.agents", b"", timeout=2)).data)
                assert info["name"] == "agents" and info["id"] == ready["instance_id"]
                assert info["metadata"] == {"agent": "test", "owner": "household", "session": "default",
                                            "protocol_version": "0.3"}
                endpoint = {e["name"]: e for e in info["endpoints"]}["prompt"]
                assert endpoint["queue_group"] == "agents" and endpoint["metadata"]["max_payload"] == "16KB"
                assert re.fullmatch(r"\d+(B|KB|MB|GB)", endpoint["metadata"]["max_payload"])
                result = await tools.request_action("app.start", "example", "Asked by the operator")
                assert result["structuredContent"]["state"] == "awaiting_approval"
                assert calls[-1]["params"]["arguments"]["app_id"] == "example"
                await hub.publish(identity.subject("prompt"), b'{"prompt":"Example"}', reply=inbox)
                events = [json.loads((await replies.next_msg(timeout=2)).data) for _ in range(3)]
                assert events == [{"type": "status", "data": "ack"},
                                  {"type": "response", "data": "Echo "},
                                  {"type": "response", "data": "Example"}]
                end = await replies.next_msg(timeout=2)
                assert not end.headers and end.data == b""
        finally:
            await hub.close()

    asyncio.run(scenario())


@pytest.mark.skipif(NATS_SERVER is None, reason="nats-server is not installed")
@pytest.mark.parametrize("enabled", [False, True])
def test_attachments_are_optional(broker, gateway, enabled):
    url, seed, hub_seed = broker
    gateway_url, _ = gateway
    identity = Identity("test", "household", "default")
    envelope = json.dumps({"prompt": "Read", "attachments": [{"filename": "a.txt", "content": "aGk="}]}).encode()

    async def scenario():
        hub = await nats.connect(url, nkeys_seed=str(hub_seed))
        try:
            async with await Agent.connect(url, seed=seed, identity=identity) as agent:
                async def respond(text, files=()):
                    yield f"{text}:{','.join(f.filename for f in files)}"

                await agent.serve(respond, attachments=enabled)

                async def credential():
                    return "fixture-approved"

                await agent.wait_for_approval(gateway_url, credential)
                inbox = hub.new_inbox()
                replies = await hub.subscribe(inbox)
                await hub.publish(identity.subject("prompt"), envelope, reply=inbox)
                first = await replies.next_msg(timeout=2)
                if enabled:
                    assert json.loads(first.data) == {"type": "status", "data": "ack"}
                    assert json.loads((await replies.next_msg(timeout=2)).data)["data"] == "Read:a.txt"
                else:
                    assert first.headers["Nats-Service-Error-Code"] == "400"
                end = await replies.next_msg(timeout=2)
                assert not end.headers and end.data == b""
        finally:
            await hub.close()

    asyncio.run(scenario())


@pytest.mark.skipif(NATS_SERVER is None, reason="nats-server is not installed")
def test_stock_synadia_caller_discovers_and_prompts(broker, gateway):
    """The upstream caller SDK finds the agent through `$SRV.INFO.agents` and streams a prompt unchanged."""
    from synadia_ai.agents import Agents

    url, seed, hub_seed = broker
    gateway_url, _ = gateway
    identity = Identity("test", "household", "default")

    async def scenario():
        hub = await nats.connect(url, nkeys_seed=str(hub_seed))
        try:
            async with await Agent.connect(url, seed=seed, identity=identity) as agent:
                async def respond(text):
                    yield f"Echo {text}"

                await agent.serve(respond)

                async def credential():
                    return "fixture-approved"

                await agent.wait_for_approval(gateway_url, credential)
                found = await Agents(nc=hub).discover()
                assert [(a.agent, a.owner, a.session_name) for a in found] == [("test", "household", "default")]
                info = found[0]
                assert info.protocol_version == "0.3"
                text = ""
                async for message in found[0].prompt("Example"):
                    text += getattr(message, "text", "") or ""
                assert text == "Echo Example"
        finally:
            await hub.close()

    asyncio.run(scenario())
