// SPDX-License-Identifier: Apache-2.0
import { readFile } from 'node:fs/promises';
import { setTimeout } from 'node:timers/promises';

export type CredentialProvider = () => string | undefined | Promise<string | undefined>;

export interface ApprovalOptions {
  gateway: string;
  credential: CredentialProvider;
  signal?: AbortSignal;
  pollIntervalMs?: number;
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

export class McpClient {
  #url: URL;
  #token: string;

  private constructor(gateway: string, token: string) {
    this.#url = new URL('/mcp', gateway);
    const local = new Set(['localhost', '127.0.0.1', '[::1]']);
    if (this.#url.username || this.#url.password || (this.#url.protocol !== 'https:' &&
        !(this.#url.protocol === 'http:' && local.has(this.#url.hostname)))) {
      throw new Error('The gateway must use HTTPS or local loopback HTTP');
    }
    this.#token = token;
  }

  static async waitForApproval({ gateway, credential, signal, pollIntervalMs = 2_000 }: ApprovalOptions): Promise<McpClient> {
    while (true) {
      signal?.throwIfAborted();
      const token = await credential();
      if (token) {
        const candidate = new McpClient(gateway, token);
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
    const timeout = AbortSignal.timeout(10_000);
    const response = await fetch(this.#url, {
      method: 'POST', redirect: 'error', signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      headers: { Authorization: `Bearer ${this.#token}`, 'Content-Type': 'application/json',
        Accept: 'application/json, text/event-stream', 'MCP-Protocol-Version': '2025-06-18' },
      body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }),
    });
    if (!response.ok) throw new GatewayStatus(response.status);
    const result = await response.json() as { jsonrpc?: string; id?: number; result?: T; error?: unknown } | null;
    if (result?.jsonrpc !== '2.0' || result.id !== 1 || result.error || !result.result) {
      throw new Error(`OneMind gateway could not complete ${method}`);
    }
    return result.result;
  }
}
