// SPDX-License-Identifier: Apache-2.0
/** Thin REST helpers over contract §3 (used to set up, cross-check and clean up, never to replace the UI). */
import { randomUUID } from 'node:crypto';
import { expect, type APIRequestContext } from '@playwright/test';

type Answer = { status(): number; headers(): Record<string, string> } | Response;
const statusOf = (r: Answer) => (typeof r.status === 'function' ? r.status() : r.status);
const retryAfterOf = (r: Answer) =>
  (r instanceof Response ? r.headers.get('retry-after') : (r as { headers(): Record<string, string> }).headers()['retry-after']) ?? '';

/**
 * Send again when the gateway refused only for pace: 429 with a short Retry-After (core guard.py,
 * contract §12.1). Every call a spec makes with the owner token shares that token's read budget
 * (20 a second, burst 180) with the dashboard pages the spec signs in, and each cold desktop load
 * spends about 70 reads; the dashboard waits and retries such a 429 itself (dashboard/src/lib/rateLimit.ts).
 * The guard answers before any route runs, so a refused call changed nothing and is safe to resend.
 * A long wait (the 15-minute wrong-token back-off) or a 429 without Retry-After is returned as is.
 */
export async function paced<R extends Answer>(send: () => Promise<R>, tries = 3): Promise<R> {
  let r = await send();
  for (let i = 0; i < tries && statusOf(r) === 429; i++) {
    const raw = retryAfterOf(r).trim();
    if (!/^\d+$/.test(raw) || Number(raw) > 3) return r;
    await new Promise((resolve) => setTimeout(resolve, Math.max(1, Number(raw)) * 1000));
    r = await send();
  }
  return r;
}

export interface Action {
  id: string;
  type: string;
  state: string;
  params: { app_id: string };
  requested_by?: { id: string; kind: string };
  /** The fingerprint of the plan an approval must name (G-03); absent when the action has no plan. */
  plan_sha256?: string | null;
}
export interface CatalogApp {
  id: string;
  name: string;
  installed: boolean;
  status: string;
  scan?: { scanned_at: string; result: string } | null;
}
export interface NodeRecord {
  node_id: string;
  hostname: string;
  role: string;
  status: string;
}

export class Hub {
  constructor(
    private readonly request: APIRequestContext,
    readonly url: string,
    private readonly token: string,
  ) {}

  private headers(token = this.token) {
    return { Authorization: `Bearer ${token}` };
  }

  async get<T>(path: string): Promise<T> {
    const r = await paced(() => this.request.get(`${this.url}${path}`, { headers: this.headers() }));
    expect(r.status(), `GET ${path}`).toBe(200);
    return (await r.json()) as T;
  }

  nodes = () => this.get<NodeRecord[]>('/v1/nodes');
  apps = () => this.get<CatalogApp[]>('/v1/apps');
  actions = () => this.get<Action[]>('/v1/actions');

  async app(id: string): Promise<CatalogApp> {
    const a = (await this.apps()).find((x) => x.id === id);
    expect(a, `app ${id} in the catalog`).toBeDefined();
    return a!;
  }

  /** Request and approve in one go (setup and cleanup only). */
  async requestAndApprove(type: 'app.install' | 'app.remove', appId: string, timeout: number): Promise<Action> {
    const data = {
      type,
      params: { app_id: appId },
      idempotency_key: randomUUID(),
      expires_at: new Date(Date.now() + 3_600_000).toISOString(),
    };
    const created = await paced(() => this.request.post(`${this.url}/v1/actions`, { headers: this.headers(), data }));
    expect([200, 201], `create ${type}`).toContain(created.status());
    const a = (await created.json()) as Action;
    const approved = await paced(() => this.request.post(`${this.url}/v1/actions/${encodeURIComponent(a.id)}/approve`, {
      headers: this.headers(),
      // An approval names the plan the owner read (G-03).
      data: a.plan_sha256 ? { plan_sha256: a.plan_sha256 } : {},
      timeout,
    }));
    expect(approved.status(), `approve ${type}`).toBe(200);
    return (await approved.json()) as Action;
  }

  /** POST with another principal's token; returns status and body. */
  async postAs(token: string, path: string, data?: unknown) {
    const r = await paced(() => this.request.post(`${this.url}${path}`, { headers: this.headers(token), data }));
    let body: unknown;
    try {
      body = await r.json();
    } catch {
      body = undefined;
    }
    return { status: r.status(), body: body as { error?: string } | undefined };
  }

  /** Paths in /openapi.json: a §12 route exists only once its module ships (§12 "Compatibility"). */
  async openapiPaths(): Promise<Set<string>> {
    const r = await this.request.get(`${this.url}/openapi.json`);
    expect(r.status()).toBe(200);
    const doc = (await r.json()) as { paths?: Record<string, unknown> };
    return new Set(Object.keys(doc.paths ?? {}));
  }
}
