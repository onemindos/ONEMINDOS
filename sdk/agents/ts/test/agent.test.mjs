// SPDX-License-Identifier: Apache-2.0
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { setTimeout } from 'node:timers/promises';
import test from 'node:test';
import { createInbox, nkeyAuthenticator } from '@nats-io/nats-core';
import { createUser } from '@nats-io/nkeys';
import { connect } from '@nats-io/transport-node';
import { Agent, credentialFromFile, publicKey } from '../dist/index.js';

async function probe0(server, key, subject) {
  const probe = await connect({ servers: server, authenticator: nkeyAuthenticator(key.getSeed()) });
  try { await probe.request(subject, '', { timeout: 300 }); } finally { await probe.close(); }
}

async function readPrompt(connection, data) {
  const inbox = createInbox();
  const sub = connection.subscribe(inbox);
  const messages = [];
  const timer = globalThis.setTimeout(() => sub.unsubscribe(), 2000);
  try {
    connection.publish('agents.prompt.test-agent.system.session', Buffer.from(data), { reply: inbox });
    for await (const message of sub) {
      if (!message.data.length && !message.headers) return messages;
      messages.push(message.data.length ? message.json() : { error: message.headers.get('Nats-Service-Error-Code') });
    }
    assert.fail('Response stream ended without a headerless terminator');
  } finally {
    clearTimeout(timer);
    sub.unsubscribe();
  }
}

for (const transport of ['http', 'nats']) test(`registers, waits for ${transport} approval, then streams`, { timeout: 10_000 }, async (t) => {
  const dir = await mkdtemp(join(tmpdir(), 'onemind-agent-test-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const agentKey = createUser(), gatewayKey = createUser(), probeKey = createUser();
  const seed = Buffer.from(agentKey.getSeed()).toString();
  assert.equal(publicKey(seed), agentKey.getPublicKey());
  const config = join(dir, 'nats.conf');
  await writeFile(config, `
accounts {
  HUB {
    users: [{ nkey: "${gatewayKey.getPublicKey()}" }]
    exports: [{ service: "onemind.request.agent.>", accounts: ["AGENTS"] }]
    imports: [{ service: { account: "AGENTS", subject: "agents.prompt.>" } },
              { stream: { account: "AGENTS", subject: "agents.hb.>" } }]
  }
  AGENTS {
    imports: [{ service: { account: "HUB", subject: "onemind.request.agent.>" } }]
    users: [{ nkey: "${probeKey.getPublicKey()}" }, { nkey: "${agentKey.getPublicKey()}", permissions: {
      publish: { allow: ["agents.prompt.test-agent.*.*", "agents.hb.test-agent.*.*", "agents.status.test-agent.*.*", "_INBOX_test-agent.>", "onemind.request.agent.test-agent.mcp"] },
      subscribe: { allow: ["agents.prompt.test-agent.*.*", "agents.status.test-agent.*.*", "$SRV.>", "_INBOX_test-agent.>"] },
      allow_responses: { max: 1000, expires: "10m" }
    } }]
    exports: [{ service: "agents.prompt.>", accounts: ["HUB"], response_type: "stream" },
              { stream: "agents.hb.>", accounts: ["HUB"] }]
  }
}
`);
  const broker = spawn('nats-server', ['-a', '127.0.0.1', '-p', '-1', '-c', config], { stdio: ['ignore', 'ignore', 'pipe'] });
  t.after(() => broker.kill());
  let log = '';
  const port = await Promise.race([
    new Promise((resolve, reject) => {
      broker.on('error', reject);
      broker.on('exit', (code) => reject(new Error(`Test broker exited (${code}): ${log}`)));
      broker.stderr.on('data', (data) => {
        log += data;
        const ready = log.match(/Listening for client connections on 127\.0\.0\.1:(\d+)/);
        if (ready) resolve(ready[1]);
      });
    }),
    setTimeout(3000, undefined, { ref: false }).then(() => { throw new Error(`Test broker did not start: ${log}`); }),
  ]);
  const server = `nats://127.0.0.1:${port}`;
  const hub = await connect({ servers: server, authenticator: nkeyAuthenticator(gatewayKey.getSeed()) });
  t.after(() => hub.close());
  const heartbeats = hub.subscribe('agents.hb.>', { max: 2, timeout: 2000 });
  await hub.flush();
  const agent = await Agent.connect({ server, seed, name: 'test-agent', owner: 'system', session: 'session',
    capabilities: ['text'], async *handler(prompt) { yield `${prompt} `; yield 'reply'; } });
  t.after(() => agent.close());
  const beats = heartbeats[Symbol.asyncIterator]();
  const heartbeat = (await beats.next()).value.json();
  assert.equal(heartbeat.agent, 'test-agent');
  assert.equal(heartbeat.interval_s, 30);
  assert.deepEqual(heartbeat.capabilities, ['text']);
  const status = await agent.connection.request('agents.status.test-agent.system.session', undefined, { timeout: 2000 });
  assert.equal(status.json().instance_id, heartbeat.instance_id);
  assert.equal(heartbeat.endpoints.prompt, undefined);
  assert.equal(heartbeat.session, 'session');
  await assert.rejects(probe0(server, probeKey, '$SRV.INFO.agents'));
  const ack = { type: 'status', data: 'ack' };
  await assert.rejects(hub.request('agents.prompt.test-agent.system.session', Buffer.from('hello'), { timeout: 200 }));

  const calls = [];
  const resultFor = (rpc) => rpc.method === 'tools/list' ? { tools: [{ name: 'request_action', inputSchema: {} }] }
    : { content: [], structuredContent: { action_id: 'act_fixture', state: 'awaiting_approval' } };
  let attempts = 0;
  let mcp;
  if (transport === 'nats') {
    hub.subscribe('onemind.request.agent.test-agent.mcp', { callback: (error, message) => {
      if (error) return;
      const rpc = message.json();
      calls.push([rpc.method, rpc.params]);
      const result = ++attempts === 1
        ? { error: { code: -32003, message: 'Agent is awaiting approval' } }
        : { result: resultFor(rpc) };
      message.respond(Buffer.from(JSON.stringify({ jsonrpc: '2.0', id: rpc.id, ...result })));
    } });
    await hub.flush();
    mcp = await agent.waitForApproval({ pollIntervalMs: 10, timeoutMs: 2000 });
    assert.equal(attempts, 2);
    assert.deepEqual(calls, [['tools/list', {}], ['tools/list', {}]]);
  } else {
    const endpoint = createServer(async (request, reply) => {
      if (request.headers.authorization !== 'Bearer fixture-approved') { reply.writeHead(403).end(); return; }
      assert.equal(request.method, 'POST');
      assert.equal(request.url, '/mcp');
      const rpc = JSON.parse(await new Response(request).text());
      calls.push([rpc.method, rpc.params]);
      reply.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify({ ...rpc, result: resultFor(rpc) }));
    });
    endpoint.listen(0, '127.0.0.1');
    await once(endpoint, 'listening');
    t.after(() => endpoint.close());
    const credentialFile = join(dir, 'agent-token');
    const credential = credentialFromFile(credentialFile);
    assert.equal(await credential(), undefined);
    mcp = await agent.waitForApproval({ gateway: `http://127.0.0.1:${endpoint.address().port}`,
      pollIntervalMs: 10, credential: async () => {
        if (++attempts === 1) return 'fixture-pending';
        await writeFile(credentialFile, 'fixture-approved\n', { mode: 0o600 });
        return credential();
      }, signal: AbortSignal.timeout(2000) });
    assert.equal(attempts, 2);
    assert.deepEqual(calls, [['tools/list', {}]]);
  }
  const ready = (await beats.next()).value.json();
  assert.equal(ready.endpoints.prompt.subject, 'agents.prompt.test-agent.system.session');
  assert.deepEqual((await mcp.requestAction('app.install', 'whoami')).structuredContent,
    { action_id: 'act_fixture', state: 'awaiting_approval' });
  assert.deepEqual(calls.at(-1), ['tools/call',
    { name: 'request_action', arguments: { type: 'app.install', app_id: 'whoami' } }]);
  assert.deepEqual(await readPrompt(hub, '{broken'), [{ error: '400' }]);
  assert.deepEqual(await readPrompt(hub, '{"prompt":"hello"}'),
    [ack, { type: 'response', data: 'hello ' }, { type: 'response', data: 'reply' }]);
  assert.deepEqual(await readPrompt(hub, JSON.stringify({ prompt: 'x', attachments: [{ filename: 'a', content: 'aGk=' }] })),
    [{ error: '400' }]);
  const probe = await connect({ servers: server, authenticator: nkeyAuthenticator(probeKey.getSeed()) });
  t.after(() => probe.close());
  const info = (await probe.request('$SRV.INFO.agents', '', { timeout: 2000 })).json();
  assert.equal(info.name, 'agents');
  assert.deepEqual(info.metadata, { agent: 'test-agent', owner: 'system', session: 'session', protocol_version: '0.3' });
  const prompt = info.endpoints.find((endpoint) => endpoint.name === 'prompt');
  assert.equal(prompt.queue_group, 'agents');
  assert.match(prompt.metadata.max_payload, /^\d+(B|KB|MB|GB)$/);
  assert.equal(prompt.metadata.attachments_ok, 'false');
  assert.equal(ready.session, 'session');
  assert.equal(ready.protocol_version, '0.3');
  assert.equal(ready.endpoints.prompt.metadata.max_payload, '16KB');
  assert.deepEqual(ready.capabilities, ['text']);
});
