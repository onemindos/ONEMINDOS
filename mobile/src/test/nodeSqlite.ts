// SPDX-License-Identifier: Apache-2.0
// A real SQLite (Node's built-in node:sqlite) behind the same four calls as expo-sqlite, so sync tests run the
// store's actual SQL. Test-only: the phone uses expo-sqlite through device/localDb.
import type { Db } from '../sync/store';

// (No @types/node in this package: the few calls used are typed here.)
interface Statement { run(...p: unknown[]): unknown; all(...p: unknown[]): unknown[]; get(...p: unknown[]): unknown }
interface NodeDatabase { exec(sql: string): void; prepare(sql: string): Statement; close(): void }

type P = Array<string | number | null>;

export function nodeDb(): Db & { close(): void } {
  const { DatabaseSync } = jest.requireActual<{ DatabaseSync: new (path: string) => NodeDatabase }>('node:sqlite');
  const db = new DatabaseSync(':memory:');
  return {
    async execAsync(sql) { db.exec(sql); },
    async runAsync(sql, ...p: P) { return db.prepare(sql).run(...p); },
    async getAllAsync<T>(sql: string, ...p: P) { return db.prepare(sql).all(...p) as T[]; },
    async getFirstAsync<T>(sql: string, ...p: P) { return (db.prepare(sql).get(...p) as T | undefined) ?? null; },
    close() { db.close(); },
  };
}
