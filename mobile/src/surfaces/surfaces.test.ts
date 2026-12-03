// SPDX-License-Identifier: Apache-2.0
import { GLANCE_PATH, GlanceClient, GlanceError, parseGlance, type GlanceFetch } from './glance';
import { enabledSurfaces, SURFACES, surfaceVisible } from './registry';
import { SURFACE_RULES, stopHoldComplete, voiceMayDo, WATCH_STOP_HOLD_MS } from './rules';

// The shape core/tests/test_glance.py gets from a real box.
const answer = () => ({
  schema: 'onemind.glance/v1',
  generated_at: '2026-12-02T12:00:00Z',
  role: 'owner',
  needs_you: { count: 1, items: [{ id: 'a1', kind: 'approval', title: 'Approval: app.install', severity: null, at: '2026-12-02T11:00:00Z' }], unavailable: [] },
  stop: { active: false, holds: 0 },
  mode: { mode: 'calm', expires_at: null },
  brief: '1 needs you · calm mode.',
  calendar: 'ready',
  next_event: { id: 'e1', title: 'Standup', starts_at: '2026-12-02T14:00:00Z', ends_at: '2026-12-02T15:00:00Z' },
});

function fetchOf(status: number, body: unknown): { fn: GlanceFetch; calls: Array<{ url: string; init?: RequestInit }> } {
  const calls: Array<{ url: string; init?: RequestInit }> = [];
  return { calls, fn: async (url, init) => (calls.push({ url, init }), new Response(typeof body === 'string' ? body : JSON.stringify(body), { status })) };
}

describe('parseGlance', () => {
  it('reads a real answer', () => {
    const g = parseGlance(answer());
    expect(g.needs_you.items[0]?.kind).toBe('approval');
    expect(g.stop).toEqual({ active: false, holds: 0 });
    expect(g.next_event?.title).toBe('Standup');
  });
  it('keeps a part the box could not read as null, never filling it in', () => {
    const g = parseGlance({ ...answer(), stop: null, mode: null, next_event: null, calendar: 'not_set_up' });
    expect([g.stop, g.mode, g.next_event, g.calendar]).toEqual([null, null, null, 'not_set_up']);
  });
  it('refuses another schema, a bad count and an unknown item kind', () => {
    expect(() => parseGlance({ ...answer(), schema: 'x/v9' })).toThrow(GlanceError);
    expect(() => parseGlance({ ...answer(), needs_you: { count: -1, items: [], unavailable: [] } })).toThrow(/count/);
    const bad = answer();
    bad.needs_you.items[0]!.kind = 'chat';
    expect(() => parseGlance(bad)).toThrow(/kind/);
    expect(() => parseGlance('nope')).toThrow(/not an object/);
  });
});

describe('GlanceClient', () => {
  it('sends the bearer token to /v1/glance and parses the answer', async () => {
    const { fn, calls } = fetchOf(200, answer());
    const g = await new GlanceClient({ hubUrl: 'https://box.local:8080/', token: () => 'tok', fetch: fn }).get();
    expect(g.brief).toBe('1 needs you · calm mode.');
    expect(calls[0]?.url).toBe('https://box.local:8080' + GLANCE_PATH);
    expect((calls[0]?.init?.headers as Record<string, string>).Authorization).toBe('Bearer tok');
    expect(calls[0]?.init?.method).toBeUndefined();
  });
  it('does not call the box when signed out', async () => {
    const { fn, calls } = fetchOf(200, answer());
    await expect(new GlanceClient({ hubUrl: 'http://b', token: () => null, fetch: fn }).get()).rejects.toMatchObject({ status: 401 });
    expect(calls).toHaveLength(0);
  });
  it('reports refusals, network loss and non-JSON honestly', async () => {
    await expect(new GlanceClient({ hubUrl: 'http://b', token: () => 't', fetch: fetchOf(403, {}).fn }).get()).rejects.toMatchObject({ status: 403 });
    const down: GlanceFetch = async () => { throw new TypeError('offline'); };
    await expect(new GlanceClient({ hubUrl: 'http://b', token: () => 't', fetch: down }).get()).rejects.toThrow(/could not be reached/);
    await expect(new GlanceClient({ hubUrl: 'http://b', token: () => 't', fetch: fetchOf(200, '<html>').fn }).get()).rejects.toThrow(/not JSON/);
  });
  it('rejects a hub address without http(s)', () => {
    expect(() => new GlanceClient({ hubUrl: 'box.local', token: () => 't' })).toThrow(/http/);
  });
});

describe('surface rules', () => {
  it('voice never approves, denies, stops or resumes', () => {
    for (const intent of ['approve', 'deny', 'stop', 'resume'] as const) expect(voiceMayDo(intent)).toBe(false);
    for (const intent of ['ask', 'read-brief', 'read-needs-you'] as const) expect(voiceMayDo(intent)).toBe(true);
  });
  it('Stop on a watch needs a hold, and the car never offers it', () => {
    expect(stopHoldComplete(WATCH_STOP_HOLD_MS - 1)).toBe(false);
    expect(stopHoldComplete(WATCH_STOP_HOLD_MS)).toBe(true);
    expect(stopHoldComplete(NaN)).toBe(false);
    expect(SURFACE_RULES['wear-os'].stop).toBe('hold');
    expect(SURFACE_RULES['apple-watch'].stop).toBe('hold');
    expect(SURFACE_RULES['android-auto']).toMatchObject({ stop: 'never', readOnly: true });
    expect(SURFACE_RULES.carplay).toMatchObject({ stop: 'never', readOnly: true });
  });
});

describe('surface registry', () => {
  it('shows no surface to a person until it is live, and each carries a coming note', () => {
    expect(SURFACES.filter(surfaceVisible)).toEqual([]);
    for (const s of SURFACES) expect(s.coming).toMatch(/^Coming:/);
  });
  it('is off unless the build switch names a known surface', () => {
    expect(enabledSurfaces(undefined)).toEqual([]);
    expect(enabledSurfaces('')).toEqual([]);
    expect(enabledSurfaces('android-auto, nonsense,wear-os')).toEqual(['android-auto', 'wear-os']);
  });
});
