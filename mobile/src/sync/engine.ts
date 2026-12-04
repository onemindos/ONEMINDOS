// SPDX-License-Identifier: Apache-2.0
// Sync between the local store and the box (G3). Pull reads each app's records into the store. Changes made on
// the phone go to the outbox first and replay to the box when it is reachable. A change the box cannot take
// because the record moved on is kept and shown to the person (conflict), never dropped or overwritten.
import type { BuiltinRecord, OneMindApi } from '../api/client';
import { ApiError } from '../api/types';
import { uuidv4 } from '../lib/uuid';
import { SyncStore, type Fields, type LocalRecord, type OutboxEntry } from './store';

const MAX_PAGES = 20;

export interface FlushResult {
  sent: number;
  /** The box could not be reached; the rest stays queued. */
  offline: boolean;
}

export type Resolution = 'keep_mine' | 'use_box';

const unreachable = (e: unknown) =>
  e instanceof ApiError && (e.code === 'network' || e.code === 'unavailable' || e.code === 'rate_limited' || e.code === 'outcome_unknown' || e.status >= 500);

function fromBox(appId: string, r: BuiltinRecord): LocalRecord {
  return {
    appId, id: r.id, kind: r.kind, title: r.title, body: r.body ?? '', tags: r.tags ?? [], version: r.version,
    updatedAt: r.updated_at, local: false,
  };
}

const sameFields = (a: LocalRecord, f: Fields) =>
  a.kind === f.kind && a.title === f.title && a.body === (f.body ?? '') && JSON.stringify(a.tags) === JSON.stringify(f.tags ?? []);

export class SyncEngine {
  constructor(
    private readonly store: SyncStore,
    private readonly api: OneMindApi,
    private readonly now: () => number = Date.now,
    private readonly newKey: () => string = uuidv4,
  ) {}

  /** Read every page of one app's records. Records with a change still waiting are left as the person made them. */
  async pull(appId: string): Promise<void> {
    if (!this.api.builtinRecords) return;
    const seen = new Set<string>();
    let cursor: string | undefined;
    for (let page = 0; page < MAX_PAGES; page++) {
      const { records, next } = await this.api.builtinRecords(appId, cursor);
      for (const r of records) {
        seen.add(r.id);
        if (r.deleted) continue;
        const open = await this.store.openEntry(appId, r.id);
        if (!open) await this.store.upsertRecord(fromBox(appId, r));
      }
      if (!next) {
        // The whole list was read: a record the box no longer lists is gone there. Keep it only while a change waits.
        for (const id of await this.store.recordIds(appId)) {
          if (!seen.has(id) && !(await this.store.openEntry(appId, id))) await this.store.removeRecord(appId, id);
        }
        await this.store.markSynced(appId, this.now());
        return;
      }
      cursor = next;
    }
    // Too many pages to read in one go: keep what was read, and do not claim a full sync.
  }

  async create(appId: string, fields: Fields): Promise<LocalRecord> {
    const key = this.newKey();
    const rec: LocalRecord = { appId, id: `local-${key}`, kind: fields.kind, title: fields.title, body: fields.body ?? '', tags: fields.tags ?? [], version: 0, updatedAt: new Date(this.now()).toISOString(), local: true };
    await this.store.upsertRecord(rec);
    await this.store.enqueue({ key, op: 'create', appId, recordId: rec.id, baseVersion: 0, fields, createdAt: this.now() });
    return rec;
  }

  /** Edit a record. Edits made again before the box was reached fold into the one waiting change. */
  async update(appId: string, id: string, fields: Fields): Promise<void> {
    const current = await this.store.record(appId, id);
    if (!current) throw new Error('This record is not on this phone.');
    const open = await this.store.openEntry(appId, id);
    await this.store.upsertRecord({ ...current, kind: fields.kind, title: fields.title, body: fields.body ?? '', tags: fields.tags ?? [], updatedAt: new Date(this.now()).toISOString() });
    if (open && (open.op === 'create' || open.op === 'update')) {
      await this.store.setPayload(open.seq, fields);
      return;
    }
    await this.store.enqueue({ key: this.newKey(), op: 'update', appId, recordId: id, baseVersion: current.version, fields, createdAt: this.now() });
  }

  async remove(appId: string, id: string): Promise<void> {
    const current = await this.store.record(appId, id);
    if (!current) return;
    const open = await this.store.openEntry(appId, id);
    if (current.local) {
      // Never reached the box: nothing to send.
      if (open) await this.store.drop(open.seq);
      await this.store.removeRecord(appId, id);
      return;
    }
    // A waiting edit of a record that is now being deleted is superseded by the delete.
    if (open) await this.store.drop(open.seq);
    await this.store.removeRecord(appId, id);
    await this.store.enqueue({ key: this.newKey(), op: 'delete', appId, recordId: id, baseVersion: open?.op === 'update' && open.state === 'conflict' && open.box ? open.box.version : current.version, createdAt: this.now() });
  }

  /** Send waiting changes in the order they were made. Stops at the first sign the box is out of reach. */
  async flush(): Promise<FlushResult> {
    let sent = 0;
    const blocked = new Set<string>();
    for (const e of await this.store.outbox()) {
      const slot = `${e.appId}/${e.recordId}`;
      if (e.state !== 'pending' || blocked.has(slot)) { blocked.add(slot); continue; }
      try {
        await this.send(e);
        sent++;
      } catch (err) {
        if (unreachable(err)) {
          await this.store.touchAttempt(e.seq);
          return { sent, offline: true };
        }
        blocked.add(slot);
        await this.fail(e, err);
      }
    }
    return { sent, offline: false };
  }

  private async send(e: OutboxEntry): Promise<void> {
    const a = this.api;
    if (e.op === 'create') {
      if (!a.createBuiltinRecord) throw new ApiError(404, 'not_found', 'This box cannot create records here.');
      const made = await a.createBuiltinRecord(e.appId, { ...e.fields!, body: e.fields!.body ?? '' }, e.key);
      await this.store.removeRecord(e.appId, e.recordId);
      await this.store.upsertRecord(fromBox(e.appId, made));
    } else if (e.op === 'update') {
      if (!a.updateBuiltinRecord) throw new ApiError(404, 'not_found', 'This box cannot edit records here.');
      const done = await a.updateBuiltinRecord(e.appId, e.recordId, { ...e.fields!, body: e.fields!.body ?? '', version: e.baseVersion });
      await this.store.upsertRecord(fromBox(e.appId, done));
    } else {
      if (!a.deleteBuiltinRecord) throw new ApiError(404, 'not_found', 'This box cannot delete records here.');
      try {
        await a.deleteBuiltinRecord(e.appId, e.recordId, e.baseVersion);
      } catch (err) {
        if (!(err instanceof ApiError && err.code === 'not_found')) throw err; // already gone on the box
      }
    }
    await this.store.drop(e.seq);
  }

  private async fail(e: OutboxEntry, err: unknown): Promise<void> {
    const message = err instanceof Error ? err.message : String(err);
    const stale = err instanceof ApiError && (err.code === 'stale_precondition' || err.code === 'conflict');
    const gone = err instanceof ApiError && err.code === 'not_found' && e.op === 'update';
    if ((!stale && !gone) || e.op === 'create') {
      await this.store.setState(e.seq, 'rejected', message);
      return;
    }
    let box: LocalRecord | null = null;
    if (!gone) {
      try {
        box = fromBox(e.appId, await this.api.builtinRecord!(e.appId, e.recordId));
        if (box && e.fields && e.op === 'update' && sameFields(box, e.fields)) {
          // The box already holds exactly this edit (an earlier try got through): nothing to decide.
          await this.store.upsertRecord(box);
          await this.store.drop(e.seq);
          return;
        }
      } catch (readErr) {
        if (unreachable(readErr)) { await this.store.touchAttempt(e.seq); return; }
        box = null; // deleted on the box
      }
    }
    await this.store.setState(e.seq, 'conflict', 'The box has a different version of this record.', box);
  }

  /**
   * Settle a conflict. `keep_mine`: send my version on top of the box's (or recreate the record if the box deleted it).
   * `use_box`: drop my change and take the box's version.
   */
  async resolve(seq: number, how: Resolution): Promise<void> {
    const e = (await this.store.outbox()).find((x) => x.seq === seq);
    if (!e || e.state === 'pending') return;
    if (how === 'use_box') {
      if (e.box) await this.store.upsertRecord(e.box);
      else if (e.state === 'conflict') await this.store.removeRecord(e.appId, e.recordId);
      await this.store.drop(seq);
      return;
    }
    if (e.state === 'rejected') {
      await this.store.retarget(seq, e.op, e.recordId, e.baseVersion);
      return;
    }
    if (e.op === 'delete') {
      if (e.box) await this.store.retarget(seq, 'delete', e.recordId, e.box.version);
      else await this.store.drop(seq); // already deleted on the box
      return;
    }
    if (e.box) {
      // Show my text right away, on the box's version number.
      const mine = e.fields!;
      await this.store.upsertRecord({ ...e.box, kind: mine.kind, title: mine.title, body: mine.body ?? '', tags: mine.tags ?? [] });
      await this.store.retarget(seq, 'update', e.recordId, e.box.version);
    } else {
      // The box deleted it while I edited: keeping mine brings it back as a new record.
      await this.store.removeRecord(e.appId, e.recordId);
      const id = `local-${e.key}`;
      const f = e.fields!;
      await this.store.upsertRecord({ appId: e.appId, id, kind: f.kind, title: f.title, body: f.body ?? '', tags: f.tags ?? [], version: 0, updatedAt: new Date(this.now()).toISOString(), local: true });
      await this.store.retarget(seq, 'create', id, 0);
    }
  }

  /** Drop a change that was refused, without sending it again. */
  async discard(seq: number): Promise<void> {
    const e = (await this.store.outbox()).find((x) => x.seq === seq);
    if (!e) return;
    if (e.op === 'create') await this.store.removeRecord(e.appId, e.recordId);
    await this.store.drop(seq);
  }
}
