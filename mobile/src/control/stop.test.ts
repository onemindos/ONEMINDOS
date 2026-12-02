// SPDX-License-Identifier: Apache-2.0
// G1c/G1d rules without a screen: who may use Stop and modes, what the sheet offers, and the routes the phone sends.
import { Features, HttpApi, OP, type FetchLike } from '../api/client';
import type { GeoSite, ModeState, Principal, StopView } from '../api/types';
import { effectiveMode, modeAccess, omniMinutesLeft } from './modes';
import { activeStops, confirmation, consequence, EVERYTHING, kindChoices, placeChoices, scopeLabel, stopAccess, stopRequest } from './stop';

const person = (role: Principal['role']): Principal => ({ id: 'p', kind: 'person', role });
const ALL = new Features([OP.stopList, OP.stopApply, OP.stopResume, OP.mode, OP.modeSet], 'openapi');

const site = { id: 'site-farm', name: 'Farm', areas: [{ id: 'area-barn', name: 'Barn' }] } as unknown as GeoSite;

function stop(over: Partial<StopView> = {}): StopView {
  return {
    id: 'stop_1', scope: { kind: 'everything' }, level: 'freeze', duration: 'until_resumed', active: true,
    created_at: '2026-12-02T10:00:00Z', expires_at: null, resumed_at: null,
    targets: [{ kind: 'nats', id: 'agents', status: 'confirmed', detail: 'ok' }, { kind: 'action', id: 'a1', status: 'unconfirmed', detail: 'running' }],
    ...over,
  };
}

describe('Stop access', () => {
  it('gives the sheet to the owner only, as the hub does', () => {
    expect(stopAccess(person('owner'), ALL)).toBe('owner');
    expect(stopAccess(person('adult'), ALL)).toBe('not-owner');
    expect(stopAccess(person('child'), ALL)).toBe('not-owner');
    expect(stopAccess({ id: 'a', kind: 'agent', role: 'owner' }, ALL)).toBe('not-owner');
    expect(stopAccess(undefined, ALL)).toBe('not-owner');
  });

  it('says a box without the Stop routes has no Stop, whoever signs in', () => {
    expect(stopAccess(person('owner'), new Features([OP.mode], 'openapi'))).toBe('unsupported');
    expect(stopAccess(person('owner'), Features.none())).toBe('unsupported');
  });
});

describe('Stop choices', () => {
  it('offers only the places the box really has', () => {
    expect(placeChoices(undefined)).toEqual([]);
    expect(placeChoices([site]).map((c) => [c.label, c.scope])).toEqual([
      ['Farm', { kind: 'place', id: 'site-farm' }],
      ['Farm · Barn', { kind: 'place', id: 'area-barn' }],
    ]);
  });

  it('offers every category the hub accepts and nothing else', () => {
    expect(kindChoices().map((c) => c.scope.id).sort()).toEqual(['actions', 'agents', 'apps', 'machines', 'network', 'physical', 'sessions', 'tokens']);
  });

  it('builds the body the hub validates', () => {
    expect(stopRequest(EVERYTHING, 'pause', 'until_resumed')).toEqual({ scope: { kind: 'everything' }, level: 'pause', duration: 'until_resumed' });
    expect(stopRequest(placeChoices([site])[1]!, 'safe_state', '1h')).toEqual({ scope: { kind: 'place', id: 'area-barn' }, level: 'safe_state', duration: '1h' });
  });

  it('warns about what resume does not undo', () => {
    expect(consequence(EVERYTHING, 'freeze')).toMatch(/Resume does not restore sessions or tokens/);
    expect(consequence(EVERYTHING, 'pause')).toMatch(/holds waiting approvals/);
    const sessions = kindChoices().find((c) => c.scope.id === 'sessions')!;
    expect(consequence(sessions, 'pause')).toMatch(/does not sign them back in/);
  });

  it('names a Stop the box reports, even for a place the phone has no name for', () => {
    const places = placeChoices([site]);
    expect(scopeLabel({ kind: 'everything' }, places)).toBe('Everything');
    expect(scopeLabel({ kind: 'category', id: 'physical' }, places)).toBe('Physical actions');
    expect(scopeLabel({ kind: 'place', id: 'area-barn' }, places)).toBe('Farm · Barn');
    expect(scopeLabel({ kind: 'place', id: 'gone' }, places)).toBe('Place gone');
    expect(scopeLabel({ kind: 'started_by', id: 'hermes' }, places)).toBe('Started by hermes');
  });

  it('counts confirmed targets without rounding up and lists only active Stops', () => {
    expect(confirmation(stop())).toEqual({ confirmed: 1, total: 2, all: false });
    expect(confirmation(stop({ targets: [] }))).toEqual({ confirmed: 0, total: 0, all: false });
    expect(activeStops([stop(), stop({ id: 'old', active: false })]).map((s) => s.id)).toEqual(['stop_1']);
  });
});

describe('Modes', () => {
  const now = Date.parse('2026-12-02T10:00:00Z');
  const state = (over: Partial<ModeState>): ModeState => ({ mode: 'calm', observed_at: '2026-12-02T10:00:00Z', ...over });

  it('lets everyone read the mode and only the owner change it', () => {
    expect(modeAccess(person('owner'), ALL)).toBe('owner');
    expect(modeAccess(person('adult'), ALL)).toBe('read');
    expect(modeAccess(person('owner'), new Features([OP.mode], 'openapi'))).toBe('read');
    expect(modeAccess(person('owner'), Features.none())).toBe('unsupported');
  });

  it('reads an Omni that has run out as the mode before it', () => {
    expect(effectiveMode(undefined, now)).toBeUndefined();
    expect(effectiveMode(state({ mode: 'night' }), now)).toBe('night');
    expect(effectiveMode(state({ mode: 'omni', previous_mode: 'focus', expires_at: '2026-12-02T10:10:00Z' }), now)).toBe('omni');
    expect(effectiveMode(state({ mode: 'omni', previous_mode: 'focus', expires_at: '2026-12-02T09:59:00Z' }), now)).toBe('focus');
    expect(effectiveMode(state({ mode: 'omni', expires_at: null }), now)).toBe('calm');
    expect(omniMinutesLeft(state({ mode: 'omni', expires_at: '2026-12-02T10:09:30Z' }), now)).toBe(10);
    expect(omniMinutesLeft(state({ mode: 'calm' }), now)).toBeUndefined();
  });
});

describe('Stop and mode routes', () => {
  function fake(body: unknown) {
    const calls: { url: string; init?: RequestInit }[] = [];
    const fn: FetchLike = async (url, init) => {
      calls.push({ url, init });
      return new Response(JSON.stringify(body), { status: 200 });
    };
    return { api: new HttpApi({ token: 't', baseUrl: 'http://h', fetchFn: fn }), calls };
  }
  const header = (init: RequestInit | undefined, name: string) => (init?.headers as Record<string, string>)[name];

  it('applies and resumes a Stop with the Idempotency-Key the hub requires', async () => {
    const apply = fake(stop());
    await apply.api.applyStop({ scope: { kind: 'everything' }, level: 'pause', duration: '15m' }, 'key-1');
    expect(apply.calls[0]!.url).toBe('http://h/v1/stop');
    expect(apply.calls[0]!.init!.method).toBe('POST');
    expect(header(apply.calls[0]!.init, 'Idempotency-Key')).toBe('key-1');
    expect(JSON.parse(String(apply.calls[0]!.init!.body))).toEqual({ scope: { kind: 'everything' }, level: 'pause', duration: '15m' });

    const resume = fake(stop({ active: false }));
    await resume.api.resumeStop('stop/1', 'key-2');
    expect(resume.calls[0]!.url).toBe('http://h/v1/stop/stop%2F1');
    expect(resume.calls[0]!.init!.method).toBe('DELETE');
    expect(header(resume.calls[0]!.init, 'Idempotency-Key')).toBe('key-2');
  });

  it('reads and sets the mode on /v1/instance/mode', async () => {
    const set = fake({ mode: 'night', observed_at: '2026-12-02T10:00:00Z' });
    await expect(set.api.setMode('night')).resolves.toMatchObject({ mode: 'night' });
    expect(set.calls[0]!.url).toBe('http://h/v1/instance/mode');
    expect(set.calls[0]!.init!.method).toBe('PUT');
    expect(JSON.parse(String(set.calls[0]!.init!.body))).toEqual({ mode: 'night' });
  });
});
