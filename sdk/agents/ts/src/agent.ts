// SPDX-License-Identifier: Apache-2.0
import { randomUUID } from 'node:crypto';
import { headers, nkeyAuthenticator, type Msg, type NatsConnection } from '@nats-io/nats-core';
import { fromSeed } from '@nats-io/nkeys';
import { connect, type NodeConnectionOptions } from '@nats-io/transport-node';
import { McpClient, type ApprovalOptions } from './mcp.js';

const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', { fatal: true });
const HEARTBEAT_SECONDS = 30;
const MAX_PROMPT_BYTES = 16_384;
const MAX_CHUNKS = 997; // Hub response allowance also covers ACK, error, and terminator.
const json = (value: unknown) => encoder.encode(JSON.stringify(value));

export interface AgentOptions {
  server: string;
  seed: string;
  name: string;
  owner: string;
  session: string;
  capabilities?: readonly string[];
  tls?: NodeConnectionOptions['tls'];
  handler: (prompt: string, mcp: McpClient, signal: AbortSignal) => AsyncIterable<string>;
}

export function publicKey(seed: string): string {
  const key = fromSeed(encoder.encode(seed.trim()));
  try {
    const publicKey = key.getPublicKey();
    if (!publicKey.startsWith('U')) throw new Error('Use a NATS user seed');
    return publicKey;
  } finally {
    key.clear();
  }
}

function readPrompt(data: Uint8Array): string {
  if (!data.length || data.length > MAX_PROMPT_BYTES) throw new Error('Prompt size is out of bounds');
  const text = decoder.decode(data);
  const body = text.trimStart().startsWith('{') ? JSON.parse(text) : { prompt: text };
  if (!body || typeof body.prompt !== 'string' || !body.prompt.trim() ||
      (body.attachments !== undefined && (!Array.isArray(body.attachments) || body.attachments.length))) {
    throw new Error('Expected a nonempty prompt without attachments');
  }
  return body.prompt;
}

function refuse(message: Msg, code: number, description: string): void {
  const error = headers();
  error.set('Nats-Service-Error-Code', String(code));
  error.set('Nats-Service-Error', description);
  message.respond(undefined, { headers: error });
}

export class Agent {
  readonly #life = new AbortController();
  readonly #instance = randomUUID();
  #mcp?: McpClient;
  #busy = false;

  private constructor(readonly connection: NatsConnection, private readonly handler: AgentOptions['handler']) {
    void connection.closed().then(() => this.#life.abort());
  }

  static async connect(options: AgentOptions): Promise<Agent> {
    const { name, owner, session, capabilities = [] } = options;
    const label = /^[a-z0-9_-]{1,63}$/;
    if (!label.test(name) || !label.test(owner) || !label.test(session)) {
      throw new Error('Invalid agent, owner, or session subject token');
    }
    publicKey(options.seed);
    const connection = await connect({ servers: options.server, tls: options.tls,
      inboxPrefix: `_INBOX_${name}`, authenticator: nkeyAuthenticator(encoder.encode(options.seed.trim())) });
    const agent = new Agent(connection, options.handler);
    const suffix = `${name}.${owner}.${session}`;
    const prompt = `agents.prompt.${suffix}`;
    const status = () => json({ agent: name, owner, session, instance_id: agent.#instance,
      ts: new Date().toISOString(), interval_s: HEARTBEAT_SECONDS, protocol_version: '0.3', capabilities,
      endpoints: { prompt: { subject: prompt, metadata: { max_payload: String(MAX_PROMPT_BYTES), attachments_ok: 'false' } } } });
    try {
      connection.subscribe(prompt, { queue: 'agents', callback: (error, message) => {
        if (!error) void agent.#reply(message).catch(() => connection.close());
      } });
      connection.subscribe(`agents.status.${suffix}`, { callback: (error, message) => {
        if (!error && !message.data.length) message.respond(status());
      } });
      const heartbeat = () => connection.publish(`agents.hb.${suffix}`, status());
      heartbeat();
      await connection.flush();
      const interval = setInterval(heartbeat, HEARTBEAT_SECONDS * 1000);
      void connection.closed().then(() => clearInterval(interval));
      return agent;
    } catch (error) {
      await connection.close();
      throw error;
    }
  }

  async waitForApproval(options: ApprovalOptions): Promise<McpClient> {
    const signals = [this.#life.signal];
    if (options.signal) signals.push(options.signal);
    this.#mcp = await McpClient.waitForApproval({ ...options, signal: AbortSignal.any(signals) });
    return this.#mcp;
  }

  close(): Promise<void> {
    this.#life.abort();
    return this.connection.close();
  }

  async #reply(message: Msg): Promise<void> {
    if (!message.reply) return;
    try {
      let prompt: string;
      try {
        prompt = readPrompt(message.data);
      } catch {
        refuse(message, 400, 'Invalid prompt');
        return;
      }
      if (!this.#mcp) { refuse(message, 403, 'Agent approval is required'); return; }
      if (this.#busy) { refuse(message, 429, 'Agent is busy'); return; }
      message.respond(json({ type: 'status', data: 'ack' }));
      this.#busy = true;
      try {
        const signal = AbortSignal.any([this.#life.signal, AbortSignal.timeout(540_000)]);
        let chunks = 0;
        for await (const text of this.handler(prompt, this.#mcp, signal)) {
          signal.throwIfAborted();
          const frame = json({ type: 'response', data: { text } });
          if (++chunks > MAX_CHUNKS || frame.length > MAX_PROMPT_BYTES) throw new Error('Response limit exceeded');
          message.respond(frame);
        }
      } catch {
        if (!this.connection.isClosed()) refuse(message, 500, 'Agent failed to answer');
      } finally {
        this.#busy = false;
      }
    } finally {
      if (!this.connection.isClosed()) message.respond();
    }
  }
}
