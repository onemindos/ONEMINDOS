// SPDX-License-Identifier: Apache-2.0
import type { BuiltinRecord, OneMindApi } from '../api/client';
import { ApiError } from '../api/types';
import { nodeDb } from '../test/nodeSqlite';
import { SyncEngine } from './engine';
import { SYNC_MIGRATIONS, SyncStore, type Db } from './store';

type Box = Map<string, BuiltinRecord>;
const rec = (id: string, over: Partial<BuiltinRecord> = {}): BuiltinRecord => ({
  id, kind: 'note', title: `Note ${id}`, body: '', tags: [], author: 'me', version: 1, deleted: false,
  created_at: '2026-12-01T00:00:00Z', updated_at: '2026-12-01T00:00:00Z', ...over,
}) as BuiltinRecord;

/** A box that keeps records, versions and idempotency keys, and can be switched off. */
function fakeBox(initial: BuiltinRecord[] = [], pageSize = 2) {
  const box: Box = new Map(initial.map((r) => [r.id, r]));
  const keys = new Map<string, BuiltinRecord>();
  const state = { up: true, n: 0, calls: [] as string[], loseAnswer: false };
  const gate = () => { if (!state.up) throw new ApiError(0, 'network', 'offline'); };
  const api = {
    builtinRecords: jest.fn(async (_app: string, cursor?: string) => {
      gate();
      const all = [...box.values()];
      const start = cursor ? Number(cursor) : 0;
      const next = start + pageSize < all.length ? String(start + pageSize) : undefined;
      return { records: all.slice(start, start + pageSize), next };
    }),
    builtinRecord: jest.fn(async (_app: string, id: string) => {
      gate();
      const r = box.get(id);
      if (!r) throw new ApiError(404, 'not_found', 'gone');
      return r;
    }),
    createBuiltinRecord: jest.fn(async (_app: string, body: { kind: string; title: string; body?: string; tags?: string[] }, key: string) => {
      gate();
      state.calls.push('create');
      const seen = keys.get(key);
      if (seen) return seen;
      const r = rec(`box-${++state.n}`, { ...body, body: body.body ?? '', version: 1 } as Partial<BuiltinRecord>);
      box.set(r.id, r);
      keys.set(key, r);
      if (state.loseAnswer) throw new ApiError(0, 'network', 'answer lost');
      return r;
    }),
    updateBuiltinRecord: jest.fn(async (_app: string, id: string, body: { version: number; title: string; kind: string; body?: string; tags?: string[] }) => {
      gate();
      state.calls.push('update');
      const cur = box.get(id);
      if (!cur) throw new ApiError(404, 'not_found', 'gone');
      if (cur.version !== body.version) throw new ApiError(409, 'stale_precondition', 'record changed');
      const next = { ...cur, ...body, body: body.body ?? '', version: cur.version + 1 } as BuiltinRecord;
      box.set(id, next);
      return next;
    }),
    deleteBuiltinRecord: jest.fn(async (_app: string, id: string, version: number) => {
      gate();
      state.calls.push('delete');
      const cur = box.get(id);
      if (!cur) throw new ApiError(404, 'not_found', 'gone');
      if (cur.version !== version) throw new ApiError(409, 'stale_precondition', 'record changed');
      box.delete(id);
    }),
  };
  return { box, state, api: api as unknown as OneMindApi };
}

async function setup(initial: BuiltinRecord[] = []) {
  const db: Db = nodeDb();
  for (const m of SYNC_MIGRATIONS) await m(db as never);
  const store = new SyncStore(db);
  const b = fakeBox(initial);
  let t = 1_000;
  let k = 0;
  const engine = new SyncEngine(store, b.api, () => (t += 10), () => `key-${++k}`);
  return { store, engine, ...b };
}

describe('pull', () => {
  it('copies every page, drops what the box no longer has, and records when it last synced', async () => {
    const s = await setup([rec('a'), rec('b'), rec('c')]);
    await s.engine.pull('notes');
    expect((await s.store.records('notes')).map((r) => r.id).sort()).toEqual(['a', 'b', 'c']);
    expect(await s.store.lastSynced('notes')).toBeGreaterThan(0);
    s.box.delete('b');
    await s.engine.pull('notes');
    expect((await s.store.records('notes')).map((r) => r.id).sort()).toEqual(['a', 'c']);
  });

  it('does not claim a sync when the box is out of reach, and keeps the saved copy', async () => {
    const s = await setup([rec('a')]);
    await s.engine.pull('notes');
    const at = await s.store.lastSynced('notes');
    s.state.up = false;
    await expect(s.engine.pull('notes')).rejects.toThrow('offline');
    expect(await s.store.lastSynced('notes')).toBe(at);
    expect(await s.store.records('notes')).toHaveLength(1);
  });

  it('leaves a record with a change waiting as the person made it', async () => {
    const s = await setup([rec('a')]);
    await s.engine.pull('notes');
    s.state.up = false;
    await s.engine.update('notes', 'a', { kind: 'note', title: 'Mine' });
    s.state.up = true;
    s.box.set('a', rec('a', { title: 'Theirs', version: 2 }));
    await s.engine.pull('notes');
    expect((await s.store.record('notes', 'a'))?.title).toBe('Mine');
  });
});

describe('offline queue', () => {
  it('keeps changes made offline, in order, and replays them once when the box is back', async () => {
    const s = await setup([rec('a')]);
    await s.engine.pull('notes');
    s.state.up = false;
    const made = await s.engine.create('notes', { kind: 'note', title: 'New one' });
    await s.engine.update('notes', 'a', { kind: 'note', title: 'Edited' });
    expect(await s.engine.flush()).toEqual({ sent: 0, offline: true });
    expect((await s.store.outbox()).map((e) => e.op)).toEqual(['create', 'update']);
    expect((await s.store.record('notes', made.id))?.local).toBe(true);

    s.state.up = true;
    expect(await s.engine.flush()).toEqual({ sent: 2, offline: false });
    expect(await s.store.outbox()).toEqual([]);
    expect(s.state.calls).toEqual(['create', 'update']);
    expect(await s.store.record('notes', made.id)).toBeUndefined();
    expect((await s.store.records('notes')).map((r) => r.title).sort()).toEqual(['Edited', 'New one']);
    expect(s.box.get('a')?.version).toBe(2);
  });

  it('folds repeated edits into one change and sends a retried create only once', async () => {
    const s = await setup([rec('a')]);
    await s.engine.pull('notes');
    await s.engine.update('notes', 'a', { kind: 'note', title: 'One' });
    await s.engine.update('notes', 'a', { kind: 'note', title: 'Two' });
    expect(await s.store.outbox()).toHaveLength(1);
    await s.engine.create('notes', { kind: 'note', title: 'Fresh' });
    // First try: the box takes the create but the answer is lost. The retry carries the same key.
    s.state.loseAnswer = true;
    expect((await s.engine.flush()).offline).toBe(true);
    s.state.loseAnswer = false;
    expect(await s.engine.flush()).toEqual({ sent: 1, offline: false });
    expect([...s.box.values()].filter((r) => r.title === 'Fresh')).toHaveLength(1);
    expect(s.box.get('a')?.title).toBe('Two');
    expect(await s.store.outbox()).toEqual([]);
  });

  it('drops a record made and deleted before the box was ever reached', async () => {
    const s = await setup();
    const r = await s.engine.create('notes', { kind: 'note', title: 'Oops' });
    await s.engine.remove('notes', r.id);
    expect(await s.store.outbox()).toEqual([]);
    expect(await s.store.records('notes')).toEqual([]);
  });

  it('queues a delete and treats "already gone" on the box as done', async () => {
    const s = await setup([rec('a')]);
    await s.engine.pull('notes');
    await s.engine.remove('notes', 'a');
    s.box.delete('a');
    expect(await s.engine.flush()).toEqual({ sent: 1, offline: false });
    expect(await s.store.outbox()).toEqual([]);
  });
});

describe('conflicts are shown, never dropped', () => {
  async function conflicted() {
    const s = await setup([rec('a', { title: 'Original' })]);
    await s.engine.pull('notes');
    s.state.up = false;
    await s.engine.update('notes', 'a', { kind: 'note', title: 'Mine', body: 'my text' });
    s.state.up = true;
    s.box.set('a', rec('a', { title: 'Theirs', version: 2 }));
    const out = await s.engine.flush();
    return { s, out };
  }

  it('keeps my change and the box version side by side', async () => {
    const { s, out } = await conflicted();
    expect(out).toEqual({ sent: 0, offline: false });
    const [e] = await s.store.outbox();
    expect(e).toMatchObject({ state: 'conflict', fields: { title: 'Mine' } });
    expect(e!.box?.title).toBe('Theirs');
    expect(s.box.get('a')?.title).toBe('Theirs'); // not overwritten
  });

  it('does not send later edits of a conflicted record, but still sends other records', async () => {
    const { s } = await conflicted();
    await s.engine.create('notes', { kind: 'note', title: 'Other' });
    const out = await s.engine.flush();
    expect(out.sent).toBe(1);
    expect((await s.store.outbox()).map((e) => e.state)).toEqual(['conflict']);
  });

  it('keep mine sends my version on top of the box version', async () => {
    const { s } = await conflicted();
    const [e] = await s.store.outbox();
    await s.engine.resolve(e!.seq, 'keep_mine');
    expect((await s.store.record('notes', 'a'))?.title).toBe('Mine');
    await s.engine.flush();
    expect(s.box.get('a')).toMatchObject({ title: 'Mine', version: 3 });
    expect(await s.store.outbox()).toEqual([]);
  });

  it('use the box version drops my change and takes theirs', async () => {
    const { s } = await conflicted();
    const [e] = await s.store.outbox();
    await s.engine.resolve(e!.seq, 'use_box');
    expect((await s.store.record('notes', 'a'))?.title).toBe('Theirs');
    expect(await s.store.outbox()).toEqual([]);
    expect(s.box.get('a')?.title).toBe('Theirs');
  });

  it('an edit of a record the box deleted can be brought back as a new record', async () => {
    const s = await setup([rec('a')]);
    await s.engine.pull('notes');
    await s.engine.update('notes', 'a', { kind: 'note', title: 'Still wanted' });
    s.box.delete('a');
    await s.engine.flush();
    const [e] = await s.store.outbox();
    expect(e).toMatchObject({ state: 'conflict', box: null });
    await s.engine.resolve(e!.seq, 'keep_mine');
    await s.engine.flush();
    expect([...s.box.values()].map((r) => r.title)).toEqual(['Still wanted']);
  });

  it('a delete of a record the box changed asks first, and a refusal stays visible until discarded', async () => {
    const s = await setup([rec('a')]);
    await s.engine.pull('notes');
    await s.engine.remove('notes', 'a');
    s.box.set('a', rec('a', { title: 'Changed', version: 2 }));
    await s.engine.flush();
    expect((await s.store.outbox())[0]).toMatchObject({ op: 'delete', state: 'conflict' });
    expect(s.box.has('a')).toBe(true);

    s.api.createBuiltinRecord = jest.fn(async () => { throw new ApiError(422, 'conflict', 'kind not allowed'); }) as never;
    await s.engine.create('notes', { kind: 'nope', title: 'Bad' });
    await s.engine.flush();
    const refused = (await s.store.outbox()).find((e) => e.state === 'rejected');
    expect(refused?.error).toContain('kind not allowed');
    await s.engine.discard(refused!.seq);
    expect((await s.store.outbox()).some((e) => e.state === 'rejected')).toBe(false);
  });

  it('treats an edit the box already holds as done (the answer was lost the first time)', async () => {
    const s = await setup([rec('a')]);
    await s.engine.pull('notes');
    await s.engine.update('notes', 'a', { kind: 'note', title: 'Same' });
    s.box.set('a', rec('a', { title: 'Same', version: 2 }));
    await s.engine.flush();
    expect(await s.store.outbox()).toEqual([]);
    expect((await s.store.record('notes', 'a'))?.version).toBe(2);
  });
});
