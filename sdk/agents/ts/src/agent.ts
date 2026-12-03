// SPDX-License-Identifier: Apache-2.0
import { randomUUID } from 'node:crypto';
import { headers, nkeyAuthenticator, type Msg, type NatsConnection, type Subscription } from '@nats-io/nats-core';
import { fromSeed } from '@nats-io/nkeys';
import { connect, type NodeConnectionOptions } from '@nats-io/transport-node';
import { McpClient, type ApprovalOptions, type NatsApprovalOptions } from './mcp.js';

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
  #prompt?: Subscription;
  #busy = false;
  readonly #suffix: string;
  readonly #identity: Pick<AgentOptions, 'name' | 'owner' | 'session' | 'capabilities'>;
  readonly #handler: AgentOptions['handler'];

  private constructor(readonly connection: NatsConnection, { name, owner, session, capabilities, handler }: AgentOptions) {
    this.#identity = { name, owner, session, capabilities };
    this.#handler = handler;
    this.#suffix = `${name}.${owner}.${session}`;
    void connection.closed().then(() => this.#life.abort());
  }

  static async connect(options: AgentOptions): Promise<Agent> {
    const { name, owner, session } = options;
    const label = /^[a-z0-9_-]{1,63}$/;
    if (!label.test(name) || !label.test(owner) || !label.test(session)) {
      throw new Error('Invalid agent, owner, or session subject token');
    }
    publicKey(options.seed);
    const connection = await connect({ servers: options.server, tls: options.tls,
      inboxPrefix: `_INBOX_${name}`, authenticator: nkeyAuthenticator(encoder.encode(options.seed.trim())) });
    const agent = new Agent(connection, options);
    try {
      connection.subscribe(`agents.status.${agent.#suffix}`, { callback: (error, message) => {
        if (!error && !message.data.length) message.respond(agent.#beacon());
      } });
      agent.#announce();
      await connection.flush();
      const interval = setInterval(() => agent.#announce(), HEARTBEAT_SECONDS * 1000);
      void connection.closed().then(() => clearInterval(interval));
      return agent;
    } catch (error) {
      await connection.close();
      throw error;
    }
  }

  #beacon(): Uint8Array {
    const { name, owner, session, capabilities = [] } = this.#identity;
    const prompt = `agents.prompt.${this.#suffix}`;
    const endpoints = {
      status: { subject: `agents.status.${this.#suffix}` },
      ...(this.#prompt ? {
        prompt: { subject: prompt, metadata: { max_payload: String(MAX_PROMPT_BYTES), attachments_ok: 'false' } },
      } : {}),
    };
    return json({ agent: name, owner, session, instance_id: this.#instance,
      ts: new Date().toISOString(), interval_s: HEARTBEAT_SECONDS, protocol_version: '0.3', capabilities, endpoints });
  }

  #announce(): void {
    this.connection.publish(`agents.hb.${this.#suffix}`, this.#beacon());
  }

  async waitForApproval(options: ApprovalOptions | NatsApprovalOptions = {}): Promise<McpClient> {
    const signals = [this.#life.signal];
    if (options.signal) signals.push(options.signal);
    if (options.timeoutMs !== undefined || !('gateway' in options)) {
      signals.push(AbortSignal.timeout(options.timeoutMs ?? 300_000));
    }
    const signal = AbortSignal.any(signals);
    const candidate = 'gateway' in options
      ? await McpClient.waitForApproval({ ...options, signal })
      : await McpClient.waitForNatsApproval(this.connection, `onemind.request.agent.${this.#identity.name}.mcp`,
                                               { ...options, signal });
    this.#mcp = candidate;
    if (!this.#prompt) {
      this.#prompt = this.connection.subscribe(`agents.prompt.${this.#suffix}`, {
        queue: 'agents',
        callback: (error, message) => {
          if (!error) void this.#reply(message).catch(() => this.connection.close());
        },
      });
      this.#announce();
      await this.connection.flush();
    }
    return candidate;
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
        for await (const text of this.#handler(prompt, this.#mcp, signal)) {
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
