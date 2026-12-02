// SPDX-License-Identifier: Apache-2.0
import { randomUUID } from 'node:crypto';
import type { NatsConnection } from '@nats-io/nats-core';
import { readFile } from 'node:fs/promises';
import { setTimeout } from 'node:timers/promises';

export type CredentialProvider = () => string | undefined | Promise<string | undefined>;

export interface NatsApprovalOptions {
  signal?: AbortSignal;
  pollIntervalMs?: number;
  timeoutMs?: number;
}

export interface ApprovalOptions extends NatsApprovalOptions {
  gateway: string;
  credential: CredentialProvider;
}

export interface Tool {
  name: string;
  description?: string;
  inputSchema: Record<string, unknown>;
}

export interface ToolResult {
  content: unknown[];
  structuredContent?: Record<string, unknown>;
  isError?: boolean;
  _meta?: Record<string, unknown>;
}

export function credentialFromFile(path: string): CredentialProvider {
  return async () => {
    try {
      return (await readFile(path, 'utf8')).trim() || undefined;
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code === 'ENOENT') return undefined;
      throw error;
    }
  };
}

class GatewayStatus extends Error {
  constructor(readonly status: number) {
    super(`OneMind gateway returned HTTP ${status}`);
  }
}

class GatewayRpcError extends Error {
  constructor(readonly code: number) {
    super(`OneMind MCP error ${code}`);
  }
}

type Transport = (body: string, signal?: AbortSignal) => Promise<unknown>;

export class McpClient {
  private constructor(private readonly transport: Transport) {}

  private static http(gateway: string, token: string): McpClient {
    const url = new URL('/mcp', gateway);
    const local = new Set(['localhost', '127.0.0.1', '[::1]']);
    if (url.username || url.password || (url.protocol !== 'https:' &&
        !(url.protocol === 'http:' && local.has(url.hostname)))) {
      throw new Error('The gateway must use HTTPS or local loopback HTTP');
    }
    return new McpClient(async (body, signal) => {
      const timeout = AbortSignal.timeout(10_000);
      const response = await fetch(url, {
        method: 'POST', redirect: 'error', signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json',
          Accept: 'application/json, text/event-stream', 'MCP-Protocol-Version': '2025-06-18' },
        body,
      });
      if (!response.ok) throw new GatewayStatus(response.status);
      return response.json();
    });
  }

  static async waitForApproval({ gateway, credential, signal, pollIntervalMs = 2_000 }: ApprovalOptions): Promise<McpClient> {
    while (true) {
      signal?.throwIfAborted();
      const token = await credential();
      if (token) {
        const candidate = McpClient.http(gateway, token);
        try {
          await candidate.listTools(signal);
          return candidate;
        } catch (error) {
          if (!(error instanceof GatewayStatus) || ![401, 403].includes(error.status)) throw error;
        }
      }
      await setTimeout(pollIntervalMs, undefined, { signal });
    }
  }

  static async waitForNatsApproval(connection: NatsConnection, subject: string,
                                   { signal, pollIntervalMs = 2_000 }: NatsApprovalOptions): Promise<McpClient> {
    const candidate = new McpClient(async (body, callSignal) => {
      callSignal?.throwIfAborted();
      const reply = await connection.request(subject, new TextEncoder().encode(body), { timeout: 3_000 });
      callSignal?.throwIfAborted();
      return reply.json();
    });
    while (true) {
      signal?.throwIfAborted();
      try {
        await candidate.listTools(signal);
        return candidate;
      } catch (error) {
        if (!(error instanceof GatewayRpcError) || error.code !== -32003) throw error;
      }
      await setTimeout(pollIntervalMs, undefined, { signal });
    }
  }

  async listTools(signal?: AbortSignal): Promise<Tool[]> {
    const result = await this.#rpc<{ tools: Tool[] }>('tools/list', {}, signal);
    if (!Array.isArray(result.tools)) throw new Error('Invalid tools/list response from the OneMind gateway');
    return result.tools;
  }

  callTool(name: string, args: Record<string, unknown>, signal?: AbortSignal): Promise<ToolResult> {
    return this.#rpc('tools/call', { name, arguments: args }, signal);
  }

  requestAction(type: string, appId: string, reason?: string, signal?: AbortSignal): Promise<ToolResult> {
    return this.callTool('request_action', { type, app_id: appId, reason }, signal);
  }

  async #rpc<T>(method: string, params: object, signal?: AbortSignal): Promise<T> {
    const id = randomUUID();
    const body = JSON.stringify({ jsonrpc: '2.0', id, method, params });
    const response = await this.transport(body, signal) as
      { jsonrpc?: string; id?: string; result?: T; error?: { code?: number } } | null;
    if (response?.jsonrpc !== '2.0' || response.id !== id) {
      throw new Error(`OneMind gateway could not complete ${method}`);
    }
    if (typeof response.error?.code === 'number') throw new GatewayRpcError(response.error.code);
    if (response.error || !response.result) throw new Error(`OneMind gateway could not complete ${method}`);
    return response.result;
  }
}
