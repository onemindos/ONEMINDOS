// SPDX-License-Identifier: Apache-2.0
import { randomUUID } from 'node:crypto';
import { nkeyAuthenticator, type NatsConnection } from '@nats-io/nats-core';
import { fromSeed } from '@nats-io/nkeys';
import { AgentService, RequestRejectedError, type PromptResponse } from '@synadia-ai/agent-service';
import type { RequestAttachment, RequestEnvelope } from '@synadia-ai/agents';
import { connect, type NodeConnectionOptions } from '@nats-io/transport-node';
import { McpClient, type ApprovalOptions, type NatsApprovalOptions } from './mcp.js';

const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', { fatal: true });
const HEARTBEAT_SECONDS = 30;
const MAX_PROMPT_BYTES = 16_384;
const MAX_PAYLOAD = '16KB'; // core-protocol §2.1 grammar \d+(B|KB|MB|GB); equals MAX_PROMPT_BYTES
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
  /** Advertise `attachments_ok: true`; the handler then receives the prompt's attachments as a 4th argument. */
  attachments?: boolean;
  handler: (prompt: string, mcp: McpClient, signal: AbortSignal,
            attachments: readonly RequestAttachment[]) => AsyncIterable<string>;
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

export class Agent {
  readonly #life = new AbortController();
  readonly #instance = randomUUID();
  #mcp?: McpClient;
  #service?: AgentService;
  #status?: { unsubscribe(): void };
  #busy = false;
  readonly #suffix: string;
  readonly #identity: Pick<AgentOptions, 'name' | 'owner' | 'session' | 'capabilities' | 'attachments'>;
  readonly #handler: AgentOptions['handler'];

  private constructor(readonly connection: NatsConnection, { name, owner, session, capabilities, attachments, handler }: AgentOptions) {
    this.#identity = { name, owner, session, capabilities, attachments };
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
      agent.#listenStatus();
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

  #listenStatus(): void {
    this.#status = this.connection.subscribe(`agents.status.${this.#suffix}`, { callback: (error, message) => {
      if (!error && !message.data.length) message.respond(this.#beacon());
    } });
  }

  #beacon(): Uint8Array {
    const { name, owner, session, capabilities = [] } = this.#identity;
    const endpoints = { status: { subject: `agents.status.${this.#suffix}` } };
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
    if (!this.#service) await this.#register();
    return candidate;
  }

  /**
   * Register the `agents` micro service (prompt and status endpoints plus its own heartbeat) on
   * `@synadia-ai/agent-service`. Only after approval: until then the broker lets a candidate publish a
   * heartbeat and answer status, so those stay hand-rolled and the service replaces them.
   */
  async #register(): Promise<void> {
    const { name, owner, session, capabilities = [], attachments = false } = this.#identity;
    const service = new AgentService({
      nc: this.connection, agent: name, owner, name: session, session,
      description: `OneMind agent ${name}`, version: '0.1.0',
      maxPayload: MAX_PAYLOAD, attachmentsOk: attachments, heartbeatIntervalS: HEARTBEAT_SECONDS,
      heartbeatExtras: () => ({ capabilities }),
      interceptors: [{ aroundRequest: async (ctx, next) => {
        if (ctx.envelope.attachments?.length && !attachments) {
          throw new RequestRejectedError(400, 'Attachments are not supported by this endpoint');
        }
        if (this.#busy) throw new RequestRejectedError(429, 'Agent is busy');
        this.#busy = true;
        try { await next(); } finally { this.#busy = false; }
      } }],
    });
    service.onPrompt((envelope, response) => this.#reply(envelope, response));
    this.#status?.unsubscribe(); // the service answers status itself: never two replies
    this.#status = undefined;
    try {
      await service.start();
    } catch (error) {
      await service.stop().catch(() => undefined);
      this.#listenStatus();
      throw error;
    }
    this.#service = service;
  }

  async close(): Promise<void> {
    this.#life.abort();
    await this.#service?.stop().catch(() => undefined);
    return this.connection.close();
  }

  async #reply(envelope: RequestEnvelope, response: PromptResponse): Promise<void> {
    if (!envelope.prompt.trim()) throw new RequestRejectedError(400, 'Invalid prompt');
    if (!this.#mcp) throw new RequestRejectedError(403, 'Agent approval is required');
    const signal = AbortSignal.any([this.#life.signal, AbortSignal.timeout(540_000)]);
    let chunks = 0;
    for await (const text of this.#handler(envelope.prompt, this.#mcp, signal, envelope.attachments ?? [])) {
      signal.throwIfAborted();
      if (++chunks > MAX_CHUNKS || encoder.encode(text).length > MAX_PROMPT_BYTES) throw new Error('Response limit exceeded');
      await response.send(text);
    }
  }
}
