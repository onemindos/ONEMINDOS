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

/**
 * `answer` may take over any request; undefined leaves it to the fixture. With `loseAnswer` the hub makes the pause but
 * its answer never arrives. Like the hub (core/onemind_core/stop.py, activate), a pause with a known Idempotency-Key makes
 * nothing new: it gets the first Stop back as it is now, also when that one was resumed since.
 */
export function pauseHub(state: { apps?: Json[]; stops?: Json[]; me?: Json } = {}) {
  const byKey = new Map<string, Json>();
  const hub = {
    apps: state.apps ?? [app('alpha'), app('beta')],
    stops: state.stops ?? [],
    me: state.me ?? { id: 'owner', kind: 'person', role: 'owner' },
    sent: [] as Sent[],
    answer: undefined as ((call: string) => Response | Promise<Response> | undefined) | undefined,
    loseAnswer: false,
    /** End a Stop, here or on another device; the key that made it keeps answering with it. */
    resumed(id: string): Json {
      const ended = { ...hub.stops.find(one => one.id === id), active: false, resumed_at: '2026-12-01T11:00:00Z' };
      hub.stops = hub.stops.filter(one => one.id !== id);
      for (const [key, row] of byKey) if (row.id === id) byKey.set(key, ended);
      return ended;
    },
    changes: () => hub.sent.filter(one => /^(POST|DELETE) \/v1\/stop/.test(one.call)),
  };
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const { pathname } = new URL(String(url), window.location.origin);
    const call = `${init?.method ?? 'GET'} ${pathname}`;
    const headers = new Headers(init?.headers);
    const body = init?.body ? JSON.parse(String(init.body)) as Json : undefined;
    const grant = headers.get('OneMind-Step-Up');
    const key = headers.get('Idempotency-Key');
    hub.sent.push({ call, body, key, grant });
    const own = await hub.answer?.(call);
    if (own) return own;
    if (call === 'GET /v1/me') return Response.json({ principal: hub.me });
    if (call === 'GET /v1/apps') return Response.json(hub.apps);
    if (call === 'GET /v1/stop') return Response.json(hub.stops);
    if (call === 'POST /v1/stop') {
      const known = byKey.get(key ?? '');
      if (known) return Response.json(known);
      const made = stop(byKey.size ? `stop_new_${byKey.size + 1}` : 'stop_new', body!.scope as Json, { targets: hub.apps.filter(one => one.installed).map(one => target(String(one.id))) });
      hub.stops = [made, ...hub.stops];
      byKey.set(key ?? '', made);
      if (hub.loseAnswer) throw new TypeError('fixture: the answer got lost');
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
      return Response.json(hub.resumed(String(id)));
    }
    return refuse(404, 'not_found', 'Not in this fixture');
  }));
  return hub;
}
