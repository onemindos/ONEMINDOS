// SPDX-License-Identifier: Apache-2.0
// Synthetic hub for the "Pause installed apps" tests: made-up apps, people and Stops. It never leaves the test.
import { vi } from 'vitest';

export type Json = Record<string, unknown>;
export interface Sent { call: string; body?: unknown; key: string | null; grant: string | null }

export const app = (id: string, status = 'installed'): Json => ({ id, name: `Example ${id}`, status, installed: status === 'installed' });
export const target = (id: string, status = 'confirmed', kind = 'app'): Json => ({ kind, id, status, detail: `fixture detail for ${id}` });
export const stop = (id: string, scope: Json = { kind: 'category', id: 'apps' }, extra: Json = {}): Json => ({
  id, scope, level: 'pause', duration: 'until_resumed', active: true, created_at: '2026-12-01T10:00:00Z', expires_at: null, resumed_at: null,
  targets: [target('alpha'), target('beta')], ...extra,
});
export const refuse = (status: number, error: string, message: string, extra: Json = {}) => Response.json({ error, message, ...extra }, { status });

/** `answer` may take over any request; undefined leaves it to the fixture. */
export function pauseHub(state: { apps?: Json[]; stops?: Json[]; me?: Json } = {}) {
  const hub = {
    apps: state.apps ?? [app('alpha'), app('beta')],
    stops: state.stops ?? [],
    me: state.me ?? { id: 'owner', kind: 'person', role: 'owner' },
    sent: [] as Sent[],
    answer: undefined as ((call: string) => Response | Promise<Response> | undefined) | undefined,
    changes: () => hub.sent.filter(one => /^(POST|DELETE) \/v1\/stop/.test(one.call)),
  };
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const { pathname } = new URL(String(url), window.location.origin);
    const call = `${init?.method ?? 'GET'} ${pathname}`;
    const headers = new Headers(init?.headers);
    const body = init?.body ? JSON.parse(String(init.body)) as Json : undefined;
    const grant = headers.get('OneMind-Step-Up');
    hub.sent.push({ call, body, key: headers.get('Idempotency-Key'), grant });
    const own = await hub.answer?.(call);
    if (own) return own;
    if (call === 'GET /v1/me') return Response.json({ principal: hub.me });
    if (call === 'GET /v1/apps') return Response.json(hub.apps);
    if (call === 'GET /v1/stop') return Response.json(hub.stops);
    if (call === 'POST /v1/stop') {
      const made = stop('stop_new', body!.scope as Json, { targets: hub.apps.filter(one => one.installed).map(one => target(String(one.id))) });
      hub.stops = [made, ...hub.stops];
      return Response.json(made);
    }
    if (call === 'POST /v1/auth/step-up/options') return Response.json({ challenge: 'fixture-challenge', publicKey: { challenge: 'fixture' } });
    if (call === 'POST /v1/auth/step-up') return Response.json({ step_up: 'fixture-grant', level: 'L2' });
    const id = /^DELETE \/v1\/stop\/(.+)$/.exec(call)?.[1];
    const held = hub.stops.find(one => one.id === id);
    if (held) {
      if (grant !== 'fixture-grant') return refuse(401, 'unauthenticated', 'Verify this release.', {
        reason: 'step_up_required', details: [{ step_up: { op: 'stop.resume', target: id, body: {}, required_level: 'L2' } }],
      });
      hub.stops = hub.stops.filter(one => one !== held);
      return Response.json({ ...held, active: false, resumed_at: '2026-12-01T11:00:00Z' });
    }
    return refuse(404, 'not_found', 'Not in this fixture');
  }));
  return hub;
}
