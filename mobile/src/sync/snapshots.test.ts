// SPDX-License-Identifier: Apache-2.0
import type { Action } from '../api/types';
import { makeActions } from '../api/fixtures';
import { nodeDb } from '../test/nodeSqlite';
import { KEEP_DECIDED, openAlerts, trimApprovals } from './snapshots';
import { SYNC_MIGRATIONS, SyncStore } from './store';

const NOW = Date.parse('2026-12-02T12:00:00Z');
const decided = (n: number): Action => ({ ...makeActions(NOW)[0]!, id: `old-${n}`, state: 'accepted', updated_at: new Date(NOW - n * 1000).toISOString() });

async function store() {
  const db = nodeDb();
  for (const m of SYNC_MIGRATIONS) await m(db as never);
  return new SyncStore(db);
}

describe('what is kept of the approvals', () => {
  it('keeps every request still waiting and only the newest decided ones', () => {
    const waiting = makeActions(NOW).filter((a) => a.state === 'awaiting_approval');
    const kept = trimApprovals([...Array.from({ length: KEEP_DECIDED + 10 }, (_, i) => decided(i)), ...waiting]);
    expect(kept.filter((a) => a.state === 'awaiting_approval')).toHaveLength(waiting.length);
    expect(kept.filter((a) => a.state === 'accepted')).toHaveLength(KEEP_DECIDED);
    expect(kept.some((a) => a.id === 'old-0')).toBe(true);
    expect(kept.some((a) => a.id === `old-${KEEP_DECIDED + 5}`)).toBe(false);
  });

  it('drops resolved alerts and leaves an absent list absent', () => {
    expect(openAlerts(undefined)).toBeUndefined();
    const a = (state: string) => ({ id: state, state }) as never;
    expect(openAlerts([a('open'), a('resolved'), a('acknowledged')])?.map((x) => x.id)).toEqual(['open', 'acknowledged']);
  });
});

describe('the snapshot table', () => {
  it('replaces a copy, keeps one per box and kind, and never touches records or the outbox', async () => {
    const s = await store();
    await s.putSnapshot('https://a', 'inbox', JSON.stringify({ n: 1 }), 100);
    await s.putSnapshot('https://a', 'inbox', JSON.stringify({ n: 2 }), 200);
    await s.putSnapshot('https://b', 'inbox', JSON.stringify({ n: 9 }), 300);
    expect(await s.getSnapshot('https://a', 'inbox')).toEqual({ value: { n: 2 }, savedAt: 200 });
    expect(await s.getSnapshot('https://b', 'inbox')).toEqual({ value: { n: 9 }, savedAt: 300 });
    expect(await s.getSnapshot('https://a', 'spaces')).toBeUndefined();
    expect(await s.snapshotTimes('https://a')).toEqual({ inbox: 200 });
    expect(await s.outbox()).toEqual([]);
    expect(await s.counts()).toEqual({});
  });

  it('treats a damaged copy as absent', async () => {
    const s = await store();
    await s.putSnapshot('https://a', 'map', '{not json', 1);
    expect(await s.getSnapshot('https://a', 'map')).toBeUndefined();
  });

  it('upgrades a version 1 database without losing records or queued changes', async () => {
    const db = nodeDb();
    await SYNC_MIGRATIONS[0]!(db as never);
    const s = new SyncStore(db);
    await s.upsertRecord({ appId: 'notes', id: 'n1', kind: 'note', title: 'Keep me', body: '', tags: [], version: 1, updatedAt: 't', local: false });
    await s.enqueue({ key: 'k', op: 'delete', appId: 'notes', recordId: 'n1', baseVersion: 1, createdAt: 1 });
    await SYNC_MIGRATIONS[1]!(db as never);
    expect((await s.record('notes', 'n1'))?.title).toBe('Keep me');
    expect(await s.outbox()).toHaveLength(1);
    await s.putSnapshot('b', 'spaces', '{}', 5);
    expect(await s.snapshotTimes('b')).toEqual({ spaces: 5 });
  });
});
