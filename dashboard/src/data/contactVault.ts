// SPDX-License-Identifier: Apache-2.0
// Where a person's contact token and contact key live in this browser (F-01, F-02; second review V-1606-1).
// One record per signed-in person, in IndexedDB, never in localStorage: the private key is a non-extractable
// WebCrypto CryptoKey (script can ask it to sign, never read it out), the record is found only by the signed-in
// person's id, and `clearContactVault` (called at sign-out and lock, see session.tsx) deletes every record. Where
// IndexedDB is missing or blocked the vault is memory only: the material then ends with the tab, never leaks.
// The legacy access key is not stored here at all: it is shown once at accept, and typed back when claiming.
export type ContactRole = 'recovery' | 'legacy';
export interface ContactCred { role: ContactRole; contactId: string; token: string; key: CryptoKey }

const DB = 'onemind-contact-vault';
const STORE = 'contacts';
const OLD_LOCAL_STORE = 'onemind.contact.v1';

const memory = new Map<string, ContactCred[]>();

function open(): Promise<IDBDatabase | null> {
  return new Promise((resolve) => {
    try {
      const idb = typeof indexedDB === 'undefined' ? null : indexedDB;
      if (!idb) return resolve(null);
      const req = idb.open(DB, 1);
      req.onupgradeneeded = () => { req.result.createObjectStore(STORE); };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
      req.onblocked = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

function run<T>(db: IDBDatabase, mode: IDBTransactionMode, job: (s: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> {
  return new Promise((resolve) => {
    try {
      const req = job(db.transaction(STORE, mode).objectStore(STORE));
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(undefined);
    } catch {
      resolve(undefined);
    }
  });
}

/** Drop what an earlier build kept in localStorage (token, extractable key, access key): it was readable by anyone. */
export function purgeOldContactStore(): void {
  try { localStorage.removeItem(OLD_LOCAL_STORE); } catch { /* storage blocked */ }
}

export async function loadContacts(person: string): Promise<ContactCred[]> {
  purgeOldContactStore();
  const db = await open();
  if (!db) return memory.get(person) ?? [];
  try {
    const rows = await run<unknown>(db, 'readonly', (s) => s.get(person));
    return Array.isArray(rows) ? (rows as ContactCred[]).filter((c) => c && typeof c.token === 'string' && c.key) : [];
  } finally {
    db.close();
  }
}

export async function saveContacts(person: string, rows: ContactCred[]): Promise<void> {
  const db = await open();
  if (!db) {
    if (rows.length === 0) memory.delete(person);
    else memory.set(person, rows);
    return;
  }
  try {
    await (rows.length === 0 ? run(db, 'readwrite', (s) => s.delete(person)) : run(db, 'readwrite', (s) => s.put(rows, person)));
  } finally {
    db.close();
  }
}

/** Sign-out and lock: forget every person's contact material in this browser. */
export async function clearContactVault(): Promise<void> {
  memory.clear();
  purgeOldContactStore();
  const db = await open();
  if (!db) return;
  try { await run(db, 'readwrite', (s) => s.clear()); } finally { db.close(); }
}
