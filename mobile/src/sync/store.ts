// SPDX-License-Identifier: Apache-2.0
// The phone's one local store for what it shows from the box (G3): a copy of each built-in app's records,
// the queue of changes made while the box was out of reach, and when each app last synced. It lives in the
// private, per-account database from `device/localDb` (wiped on sign-out), never in a shared folder.
import type { LocalMigration } from '../device/localDb';

/** The few SQLite calls the store makes; `SQLiteDatabase` from expo-sqlite satisfies it, and so does a Node test adapter. */
export interface Db {
  execAsync(sql: string): Promise<unknown>;
  runAsync(sql: string, ...params: Array<string | number | null>): Promise<unknown>;
  getAllAsync<T>(sql: string, ...params: Array<string | number | null>): Promise<T[]>;
  getFirstAsync<T>(sql: string, ...params: Array<string | number | null>): Promise<T | null>;
}

export const SYNC_DB = 'sync';

/** Append only. Index 0 creates schema version 1. */
export const SYNC_MIGRATIONS: readonly LocalMigration[] = [
  async (db) => {
    await db.execAsync(`
      CREATE TABLE records (
        app_id TEXT NOT NULL, id TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
        tags TEXT NOT NULL DEFAULT '[]', version INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL DEFAULT '',
        local INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (app_id, id));
      CREATE TABLE outbox (
        seq INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE, op TEXT NOT NULL, app_id TEXT NOT NULL,
        record_id TEXT NOT NULL, base_version INTEGER NOT NULL DEFAULT 0, payload TEXT NOT NULL DEFAULT '{}',
        created_at INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'pending',
        error TEXT, box TEXT);
      CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);`);
  },
  // Version 2 (G3b): read-only copies of what the box showed last (Spaces, approvals, Inbox, map items), one per box and kind.
  async (db) => {
    await db.execAsync(`
      CREATE TABLE snapshots (
        box TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL, saved_at INTEGER NOT NULL, PRIMARY KEY (box, kind));`);
  },
];

export type Op = 'create' | 'update' | 'delete';
/** `pending`: waiting to be sent. `conflict`: the box changed the same record; the person decides. `rejected`: the box refused it. */
export type OutboxState = 'pending' | 'conflict' | 'rejected';

/** What a change carries: the fields of the box's record input. */
export interface Fields {
  kind: string;
  title: string;
  body?: string;
  tags?: string[];
}

export interface LocalRecord {
  appId: string;
  id: string;
  kind: string;
  title: string;
  body: string;
  tags: string[];
  version: number;
  updatedAt: string;
  /** True for a record made on this phone that the box has not accepted yet. */
  local: boolean;
}

export interface OutboxEntry {
  seq: number;
  key: string;
  op: Op;
  appId: string;
  recordId: string;
  baseVersion: number;
  fields?: Fields;
  createdAt: number;
  attempts: number;
  state: OutboxState;
  error?: string;
  /** The box's current record when it conflicted; null when the box has deleted it. */
  box?: LocalRecord | null;
}

interface RecordRow { app_id: string; id: string; kind: string; title: string; body: string; tags: string; version: number; updated_at: string; local: number }
interface OutboxRow {
  seq: number; key: string; op: Op; app_id: string; record_id: string; base_version: number; payload: string;
  created_at: number; attempts: number; state: OutboxState; error: string | null; box: string | null;
}

const toRecord = (r: RecordRow): LocalRecord => ({
  appId: r.app_id, id: r.id, kind: r.kind, title: r.title, body: r.body, tags: JSON.parse(r.tags) as string[],
  version: r.version, updatedAt: r.updated_at, local: r.local === 1,
});
const toEntry = (r: OutboxRow): OutboxEntry => ({
  seq: r.seq, key: r.key, op: r.op, appId: r.app_id, recordId: r.record_id, baseVersion: r.base_version,
  fields: r.op === 'delete' ? undefined : (JSON.parse(r.payload) as Fields), createdAt: r.created_at, attempts: r.attempts,
  state: r.state, error: r.error ?? undefined, box: r.box === null ? undefined : (JSON.parse(r.box) as LocalRecord | null),
});

export class SyncStore {
  constructor(private readonly db: Db) {}

  async upsertRecord(r: LocalRecord): Promise<void> {
    await this.db.runAsync(
      `INSERT INTO records (app_id, id, kind, title, body, tags, version, updated_at, local) VALUES (?,?,?,?,?,?,?,?,?)
       ON CONFLICT(app_id, id) DO UPDATE SET kind=excluded.kind, title=excluded.title, body=excluded.body, tags=excluded.tags,
         version=excluded.version, updated_at=excluded.updated_at, local=excluded.local`,
      r.appId, r.id, r.kind, r.title, r.body, JSON.stringify(r.tags), r.version, r.updatedAt, r.local ? 1 : 0,
    );
  }

  async removeRecord(appId: string, id: string): Promise<void> {
    await this.db.runAsync('DELETE FROM records WHERE app_id = ? AND id = ?', appId, id);
  }

  async record(appId: string, id: string): Promise<LocalRecord | undefined> {
    const r = await this.db.getFirstAsync<RecordRow>('SELECT * FROM records WHERE app_id = ? AND id = ?', appId, id);
    return r ? toRecord(r) : undefined;
  }

  /** Newest first; records waiting to be sent come first so the person sees what they just made. */
  async records(appId: string, limit = 500): Promise<LocalRecord[]> {
    const rows = await this.db.getAllAsync<RecordRow>(
      'SELECT * FROM records WHERE app_id = ? ORDER BY local DESC, updated_at DESC, id LIMIT ?', appId, limit);
    return rows.map(toRecord);
  }

  async recordIds(appId: string): Promise<string[]> {
    const rows = await this.db.getAllAsync<{ id: string }>('SELECT id FROM records WHERE app_id = ? AND local = 0', appId);
    return rows.map((r) => r.id);
  }

  async counts(): Promise<Record<string, number>> {
    const rows = await this.db.getAllAsync<{ app_id: string; n: number }>('SELECT app_id, COUNT(*) AS n FROM records GROUP BY app_id');
    return Object.fromEntries(rows.map((r) => [r.app_id, r.n]));
  }

  async lastSynced(appId: string): Promise<number | undefined> {
    const r = await this.db.getFirstAsync<{ value: string }>('SELECT value FROM meta WHERE key = ?', `synced:${appId}`);
    return r ? Number(r.value) : undefined;
  }

  async markSynced(appId: string, at: number): Promise<void> {
    await this.db.runAsync('INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value', `synced:${appId}`, String(at));
  }

  /** Keep the latest copy of one screen's data for one box. A copy is replaced, never queued: it is never sent back. */
  async putSnapshot(box: string, kind: string, body: string, savedAt: number): Promise<void> {
    await this.db.runAsync(
      'INSERT INTO snapshots (box, kind, body, saved_at) VALUES (?,?,?,?) ON CONFLICT(box, kind) DO UPDATE SET body = excluded.body, saved_at = excluded.saved_at',
      box, kind, body, savedAt,
    );
  }

  /** The saved copy, or undefined when there is none or it cannot be read (a damaged copy is treated as absent). */
  async getSnapshot<T>(box: string, kind: string): Promise<{ value: T; savedAt: number } | undefined> {
    const r = await this.db.getFirstAsync<{ body: string; saved_at: number }>('SELECT body, saved_at FROM snapshots WHERE box = ? AND kind = ?', box, kind);
    if (!r) return undefined;
    try {
      return { value: JSON.parse(r.body) as T, savedAt: r.saved_at };
    } catch {
      return undefined;
    }
  }

  async snapshotTimes(box: string): Promise<Record<string, number>> {
    const rows = await this.db.getAllAsync<{ kind: string; saved_at: number }>('SELECT kind, saved_at FROM snapshots WHERE box = ?', box);
    return Object.fromEntries(rows.map((r) => [r.kind, r.saved_at]));
  }

  async enqueue(e: { key: string; op: Op; appId: string; recordId: string; baseVersion: number; fields?: Fields; createdAt: number }): Promise<void> {
    await this.db.runAsync(
      'INSERT INTO outbox (key, op, app_id, record_id, base_version, payload, created_at) VALUES (?,?,?,?,?,?,?)',
      e.key, e.op, e.appId, e.recordId, e.baseVersion, JSON.stringify(e.fields ?? {}), e.createdAt,
    );
  }

  async outbox(): Promise<OutboxEntry[]> {
    return (await this.db.getAllAsync<OutboxRow>('SELECT * FROM outbox ORDER BY seq')).map(toEntry);
  }

  /** The not-yet-sent change for this record, if any (create or update; a delete is final). */
  async openEntry(appId: string, recordId: string): Promise<OutboxEntry | undefined> {
    const r = await this.db.getFirstAsync<OutboxRow>(
      "SELECT * FROM outbox WHERE app_id = ? AND record_id = ? ORDER BY seq DESC LIMIT 1", appId, recordId);
    return r ? toEntry(r) : undefined;
  }

  async setPayload(seq: number, fields: Fields): Promise<void> {
    await this.db.runAsync('UPDATE outbox SET payload = ?, state = ?, error = NULL, box = NULL WHERE seq = ?', JSON.stringify(fields), 'pending', seq);
  }

  async setState(seq: number, state: OutboxState, error?: string, box?: LocalRecord | null): Promise<void> {
    await this.db.runAsync('UPDATE outbox SET state = ?, error = ?, box = ?, attempts = attempts + 1 WHERE seq = ?',
      state, error ?? null, box === undefined ? null : JSON.stringify(box), seq);
  }

  async retarget(seq: number, op: Op, recordId: string, baseVersion: number): Promise<void> {
    await this.db.runAsync("UPDATE outbox SET op = ?, record_id = ?, base_version = ?, state = 'pending', error = NULL, box = NULL WHERE seq = ?", op, recordId, baseVersion, seq);
  }

  async touchAttempt(seq: number): Promise<void> {
    await this.db.runAsync('UPDATE outbox SET attempts = attempts + 1 WHERE seq = ?', seq);
  }

  async drop(seq: number): Promise<void> {
    await this.db.runAsync('DELETE FROM outbox WHERE seq = ?', seq);
  }
}
