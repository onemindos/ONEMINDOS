// SPDX-License-Identifier: Apache-2.0
import { makeActions, makeNodes } from '../api/fixtures';
import type { Action } from '../api/types';
import { moments, pickUps, RAIL_MAX, type Moment } from './moments';
import { agentsSetUp, aiRows, needsYou, NEEDS_MAX } from './now';
import { parsePrefs } from './usePrefs';
import { bumpHabit, quickActions, windowOf, type QuickContext } from './quickActions';
import { appOfLink, askFirst, rankOpenables, score } from './rank';

const NOW = Date.parse('2026-12-02T15:00:00Z');
const ago = (s: number) => new Date(NOW - s * 1000).toISOString();
const act = (id: string, state: Action['state'], kind: 'agent' | 'person', secs = 60): Action =>
  ({ ...makeActions(NOW)[0]!, id, state, requested_by: { id: 'helper', kind }, created_at: ago(secs), updated_at: ago(secs) });

describe('Now layer', () => {
  it('lists at most three decisions, newest first, and counts the rest', () => {
    const list = [1, 2, 3, 4, 5].map((n) => act(`p${n}`, 'awaiting_approval', 'agent', n * 100));
    const r = needsYou(list, makeNodes(NOW));
    expect(r.rows.map((x) => x.id)).toEqual(['p1', 'p2', 'p3']);
    expect(r.rows).toHaveLength(NEEDS_MAX);
    expect(r.more).toBe(2);
    expect(r.rows[0]!.who).toBe('Agent helper');
  });

  it('names the machine a request concerns, and says nothing when it names none', () => {
    const nodes = makeNodes(NOW);
    const withNode = { ...act('a', 'awaiting_approval', 'agent'), target: { kind: 'app', id: 'x', node_id: nodes[0]!.node_id } };
    expect(needsYou([withNode], nodes).rows[0]!.place).toBe(nodes[0]!.hostname);
    expect(needsYou([{ ...withNode, target: null }], nodes).rows[0]!.place).toBeUndefined();
  });

  it('has nothing when nothing waits', () => {
    expect(needsYou([act('d', 'succeeded', 'agent')], undefined)).toEqual({ rows: [], more: 0 });
    expect(needsYou(undefined, undefined)).toEqual({ rows: [], more: 0 });
  });

  it('shows agent work in flight with how long it has run, and never a person request', () => {
    const rows = aiRows([act('r1', 'dispatched', 'agent', 125), act('r2', 'accepted', 'person'), act('r3', 'awaiting_approval', 'agent')], undefined, NOW);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ id: 'r1', agent: 'helper', seconds: 125 });
  });

  it('only says "No AI tasks running" once an agent has asked something', () => {
    expect(agentsSetUp([act('a', 'succeeded', 'person')])).toBe(false);
    expect(agentsSetUp([act('a', 'succeeded', 'agent')])).toBe(true);
    expect(agentsSetUp(undefined)).toBe(false);
  });
});

describe('Ask box ranking', () => {
  const items = ['Files', 'Photo backup', 'Backups', 'Terminal', 'Fileshare'].map((title) => ({ key: title, title, kind: 'App' }));
  it('ranks an exact name, then a prefix, then a word prefix, then a substring', () => {
    expect(score('files', 'Files')).toBe(4);
    expect(score('file', 'Files')).toBe(3);
    expect(score('back', 'Photo backup')).toBe(2);
    expect(score('ack', 'Backups')).toBe(1);
    expect(score('zzz', 'Files')).toBe(0);
    expect(score('', 'Files')).toBe(0);
    expect(rankOpenables('back', items).map((i) => i.title)).toEqual(['Backups', 'Photo backup']);
  });
  it('drops duplicates and keeps at most six', () => {
    const many = Array.from({ length: 10 }, (_, n) => ({ key: `k${n}`, title: `Note ${n}`, kind: 'App' }));
    expect(rankOpenables('note', many)).toHaveLength(6);
    expect(rankOpenables('files', [...items, items[0]!])).toHaveLength(2);
  });
  it('turns a sentence that matches nothing strongly into Ask Legacy, but not a name that matches', () => {
    expect(askFirst('why is the camera offline', rankOpenables('why is the camera offline', items))).toBe(true);
    expect(askFirst('files', rankOpenables('files', items))).toBe(false);
    expect(askFirst('', [])).toBe(false);
  });
  it('reads the app out of a box search link', () => {
    expect(appOfLink('onemind://app/photos/albums')).toBe('photos');
    expect(appOfLink('https://example.com')).toBeUndefined();
  });
});

describe('moments and Pick up', () => {
  const m = (id: string, cls: Moment['class'], expires: number, created = 100): Moment => ({ id, app: 'cameras', title: id, class: cls, expires_at: new Date(NOW + expires).toISOString(), created_at: ago(created) });
  it('holds at most five, attention first, then timely, then info, newest first within a class', () => {
    const list = [m('i1', 'info', 1e6), m('t1', 'timely', 1e6, 50), m('a1', 'attention', 1e6, 300), m('a2', 'attention', 1e6, 10), m('t2', 'timely', 1e6, 5), m('i2', 'info', 1e6, 1)];
    const out = moments(list, NOW);
    expect(out).toHaveLength(RAIL_MAX);
    expect(out.map((x) => x.id)).toEqual(['a2', 'a1', 't2', 't1', 'i2']);
  });
  it('never shows an expired moment or one with no valid expiry', () => {
    expect(moments([m('old', 'info', -1), { ...m('x', 'info', 1e6), expires_at: '' }], NOW)).toEqual([]);
    expect(moments(undefined, NOW)).toEqual([]);
  });
  it('picks up the newest item per device, within 12 hours only', () => {
    const at = (device: string, secs: number) => ({ device, title: `${device}-${secs}`, opened_at: ago(secs) });
    const out = pickUps([at('hub', 600), at('hub', 60), at('mac', 13 * 3600), at('mac2', 3600)], NOW);
    expect(out.map((p) => p.title)).toEqual(['hub-60', 'mac2-3600']);
    expect(pickUps(undefined, NOW)).toEqual([]);
  });
});

describe('quick actions', () => {
  const ALL = ['GET /v1/legacy/briefing', 'POST /v1/legacy/turns', 'GET /v1/notifications', 'GET /v1/files/roots', 'GET /v1/backups/status'];
  const ctx = (over: Partial<QuickContext> = {}): QuickContext => ({ role: 'owner', hour: 9, has: (op) => ALL.includes(op), canMode: true, canStop: true, ...over });
  const ids = (c: QuickContext) => quickActions(c).map((x) => x.id);

  it('finds the window of the day', () => {
    expect([windowOf(7), windowOf(13), windowOf(20), windowOf(2)]).toEqual(['morning', 'day', 'evening', 'evening']);
    expect(windowOf(8, { morning: 9, day: 12, evening: 20 })).toBe('evening');
  });

  it('always ends with Mode then STOP for an owner, and never has more than eight', () => {
    const out = ids(ctx());
    expect(out.slice(-2)).toEqual(['mode', 'stop']);
    expect(out.length).toBeLessThanOrEqual(8);
  });

  it('shows a guest only what a guest may use: no Backups, no Photo backup, no STOP', () => {
    const out = ids(ctx({ role: 'guest', canMode: false, canStop: false }));
    for (const hidden of ['backups', 'photos', 'stop', 'night']) expect(out).not.toContain(hidden);
    expect(out).toContain('talk');
  });

  it('does not draw a chip whose app the box does not offer', () => {
    const out = ids(ctx({ has: () => false }));
    for (const gone of ['brief', 'talk', 'files', 'backups', 'inbox']) expect(out).not.toContain(gone);
    expect(out).toContain('spaces');
  });

  it('puts Brief me first in the morning and Night mode first in the evening, with the reason', () => {
    const morning = quickActions(ctx({ hour: 8 }));
    expect(morning[0]).toMatchObject({ id: 'brief', reason: 'Shown first because it is morning.' });
    const evening = quickActions(ctx({ hour: 21 }));
    expect(evening[0]).toMatchObject({ id: 'night', reason: 'Shown first because it is evening.' });
  });

  it('adds the two things this phone used most in this window, counted on the phone', () => {
    let habits = {};
    for (let i = 0; i < 3; i++) habits = bumpHabit(habits, 'day', 'files');
    habits = bumpHabit(habits, 'day', 'map');
    habits = bumpHabit(habits, 'morning', 'backups');
    const out = quickActions(ctx({ hour: 13, habits }));
    expect(out[0]).toMatchObject({ id: 'files' });
    expect(out[0]!.reason).toContain('you use it most in the daytime on this phone');
    expect(out[1]!.id).toBe('map');
  });

  it('keeps pinned chips first and never shows a hidden one', () => {
    const out = quickActions(ctx({ hour: 8, pinned: ['files'], hidden: ['brief'] }));
    expect(out[0]).toMatchObject({ id: 'files', pinned: true, reason: 'Shown because you pinned it.' });
    expect(out.map((x) => x.id)).not.toContain('brief');
  });

  it('keeps everything in a fixed order when adapting is off', () => {
    const a = ids(ctx({ fixed: true, hour: 8 }));
    const b = ids(ctx({ fixed: true, hour: 21 }));
    expect(a).toEqual(b);
    expect(quickActions(ctx({ fixed: true }))[0]!.reason).toBe('Shown because you keep your quick actions fixed.');
  });

  it('draws no Mode or STOP chip when the phone has no such sheet yet', () => {
    const out = ids(ctx({ canMode: false, canStop: false }));
    expect(out).not.toContain('mode');
    expect(out).not.toContain('stop');
    expect(out).not.toContain('night');
  });

  it('reads saved settings safely', () => {
    expect(parsePrefs(null)).toEqual({ pinned: [], hidden: [], fixed: false, habits: {} });
    expect(parsePrefs('not json').pinned).toEqual([]);
    expect(parsePrefs(JSON.stringify({ pinned: ['files', 3], fixed: true })).pinned).toEqual(['files']);
  });
});
