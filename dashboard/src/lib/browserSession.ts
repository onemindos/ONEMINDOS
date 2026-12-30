// SPDX-License-Identifier: Apache-2.0
// The browser's half of a person's sign-in (WO-79, contract H-16; docs/leap/core/IDENTITY.md).
//
// A person signs in as a browser: the hub sets a cookie no script can read, and a second, readable one whose value
// the page repeats in the OneMind-CSRF header on every change. So this app holds no credential of theirs. Its own
// token string is '' then; only a token sign-in ("Need help?" on the sign-in page, the demo, a contact's or a recovery's own
// key) still sends an Authorization header, and such a request never carries the CSRF header.

type FetchFn = (input: string, init?: RequestInit) => Promise<Response>;

export const CSRF_HEADER = 'OneMind-CSRF';
const CSRF_COOKIES = ['__Host-onemind_csrf', 'onemind_csrf']; // with TLS, and on a hub without it (development)
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS']);

/** The readable half of the sign-in, or '' when this browser has none: then nobody is signed in here. */
export function csrfToken(): string {
  const jar = new Map(document.cookie.split('; ').map((c) => [c.slice(0, c.indexOf('=')), c.slice(c.indexOf('=') + 1)]));
  return CSRF_COOKIES.map((name) => jar.get(name)).find(Boolean) ?? '';
}

/** The Authorization header of a token sign-in; nothing for a browser sign-in, whose cookie goes along by itself. */
export function bearer(token: string): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

/** Why the hub refused a request of the browser sign-in without ending it: the box's screen is locked, or this page is. */
export type LockReason = 'screen_locked' | 'session_locked';
const LOCK_REASONS: ReadonlySet<unknown> = new Set<LockReason>(['screen_locked', 'session_locked']);
const listeners = new Set<(reason: LockReason) => void>();
/** The hub's latest word on this browser's sign-in was "locked". */
let lockedNow = false;

export function onLockedAnswer(listener: (reason: LockReason) => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

/** For the one read that does not leave through withBrowserSession, the map's feed: the hub answered `screen_locked`. The
 *  session then hides the page and asks the hub until the unlock, as after any other read. */
export function heardScreenLocked() {
  lockedNow = true;
  listeners.forEach((l) => l('screen_locked'));
}

/** A refusal that means "locked", not "signed out": the session answers for the whole page (session.tsx). Also true
 *  when a screen passed the refusal on without its reason. */
export function isLocked(e: { reason?: string } | null | undefined): boolean {
  return LOCK_REASONS.has(e?.reason) || (lockedNow && !e?.reason);
}

function sameOrigin(input: string): boolean {
  try {
    return new URL(input, window.location.origin).origin === window.location.origin;
  } catch {
    return false;
  }
}

/** Every request of the page leaves through this: a change in a browser sign-in carries the CSRF header, to this hub
 *  only, and an answer that says "locked" reaches the session. */
export function withBrowserSession<F extends FetchFn>(
  fetchFn: F, checkResponse?: (signal: RequestInit['signal']) => void,
): F {
  return (async (input: string, init?: RequestInit) => {
    const headers = new Headers(init?.headers);
    if (!sameOrigin(input)) return fetchFn(input, init);
    if (headers.has('Authorization')) {
      lockedNow = false; // a token's refusal is its own, whatever this browser's sign-in last heard
      return fetchFn(input, init);
    }
    const csrf = SAFE_METHODS.has((init?.method ?? 'GET').toUpperCase()) || headers.has(CSRF_HEADER) ? '' : csrfToken();
    // Keep a plain object when given one: callers and tests read init.headers as a record.
    const given = init?.headers;
    if (csrf && given instanceof Headers) headers.set(CSRF_HEADER, csrf);
    const res = await fetchFn(input, !csrf ? init
      : { ...init, headers: given instanceof Headers ? headers : { ...(given as Record<string, string> | undefined), [CSRF_HEADER]: csrf } });
    checkResponse?.(init?.signal);
    if (res.status === 401 && typeof res.clone === 'function') {
      const body: unknown = await res.clone().json().catch(() => undefined);
      // The owner may have discarded this response while its body was pending.
      checkResponse?.(init?.signal);
      const reason = (body as { reason?: unknown } | undefined)?.reason;
      lockedNow = LOCK_REASONS.has(reason);
      if (lockedNow) listeners.forEach((l) => l(reason as LockReason));
    }
    if (res.ok) lockedNow = false;
    return res;
  }) as F;
}

// ---- what this browser remembers about the sign-in ---------------------------------------------------------------
// Never a credential: only whether the page is locked or signed out, and whether the hub has heard it. Every tab reads
// the same record, so a lock or a sign-out in one shows in all of them, also after the browser was closed.

export interface LockSummary {
  boxName: string;
  /** Decisions waiting when it was locked; absent when the page was locked before it had read them. */
  waiting?: number;
  /** The display name of the person who locked, for "Welcome back" (never a token or an id). */
  person?: string;
  /** Only at the box's own screen: the sign-in name of the person who locked, because nobody else unlocks there. */
  username?: string;
  /** Open the switch-person form in the tab that requested it. */
  switching?: boolean;
}

export function parseSummary(value: unknown): LockSummary | null {
  if (!value || typeof value !== 'object') return null;
  const { boxName, waiting, person, username } = value as Record<string, unknown>;
  if (typeof boxName !== 'string') return null;
  if (waiting !== undefined && !(Number.isSafeInteger(waiting) && (waiting as number) >= 0)) return null;
  return {
    boxName,
    ...(waiting === undefined ? {} : { waiting: waiting as number }),
    ...(typeof person === 'string' && person.trim() ? { person: person.trim().slice(0, 64) } : {}),
    ...(typeof username === 'string' && username ? { username } : {}),
  };
}

export type BrowserRecord =
  | { state: 'in'; at: number }
  | { state: 'locked'; at: number; told: boolean; summary: LockSummary }
  /** `left`: the person pressed Sign out, so text that was not saved leaves every tab. Absent when a sign-in ran out. */
  | { state: 'out'; at: number; told: boolean; left?: true;
    /** The box's own lock takes over its screen, so its other windows show no form meanwhile. It lets nobody in. */
    lockComing?: true };

const RECORD = 'onemind.sign-in';
const LAST_USE = 'onemind.last-use';
const APP_SESSION = 'onemind.app-session';

function read(key: string): string | null {
  try { return window.localStorage.getItem(key); } catch { return null; }
}
function write(key: string, value: string | null) {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch { /* Storage blocked: this tab still knows, and the hub's own lock still holds. */ }
}

export function readRecord(raw: string | null = read(RECORD)): BrowserRecord | null {
  try {
    const v = JSON.parse(raw ?? 'null') as Record<string, unknown> | null;
    if (!v || typeof v.at !== 'number') return null;
    if (v.state === 'in') return { state: 'in', at: v.at };
    if (v.state === 'out') return { state: 'out', at: v.at, told: v.told === true, ...(v.left === true ? { left: true } : {}),
      ...(v.lockComing === true ? { lockComing: true } : {}) };
    if (v.state === 'locked') return { state: 'locked', at: v.at, told: v.told === true, summary: parseSummary(v.summary) ?? { boxName: 'OneMind' } };
  } catch { /* Not ours. */ }
  return null;
}
export function writeRecord(record: BrowserRecord) {
  const saved = record.state === 'locked'
    ? { ...record, summary: parseSummary(record.summary) ?? { boxName: 'OneMind' } }
    : record;
  write(RECORD, JSON.stringify(saved));
}

/** Hear what another tab of this browser wrote. */
export function onRecord(listener: (record: BrowserRecord) => void): () => void {
  const heard = (e: StorageEvent) => {
    const record = e.key === RECORD ? readRecord(e.newValue) : null;
    if (record) listener(record);
  };
  window.addEventListener('storage', heard);
  return () => window.removeEventListener('storage', heard);
}

/** When somebody last touched the signed-in page in this browser, in any tab. An app's own traffic never counts. */
export function readLastUse(): number | null {
  const at = Number(read(LAST_USE) ?? NaN);
  return Number.isFinite(at) && at > 0 ? at : null;
}
export function writeLastUse(at: number) { write(LAST_USE, String(at)); }

/** Hear at once that somebody touched the page in another tab. */
export function onLastUse(listener: () => void): () => void {
  const heard = (e: StorageEvent) => { if (e.key === LAST_USE) listener(); };
  window.addEventListener('storage', heard);
  return () => window.removeEventListener('storage', heard);
}

/** A time that is still to come proves no use: the clock was set back, or somebody wrote it. A minute is let through,
 *  for a clock that is being corrected. */
export function inFuture(at: number, now = Date.now()): boolean { return at > now + 60_000; }

/** A page that opens asks again after this long without use when the person has no lock time (0: never set, or off). */
export const REOPEN_MINUTES = 15;

/** True when a page may open without asking again: used less than the person's lock time ago. Without a lock time it is
 *  REOPEN_MINUTES, for opening only, so nobody stays signed in for days after closing the browser; a page that stays
 *  open still never locks by itself then. No time, or one from the future, proves nothing, so the page locks. */
export function usedWithin(minutes: number, now = Date.now()): boolean {
  const at = readLastUse();
  return at !== null && !inFuture(at, now) && now - at < (minutes || REOPEN_MINUTES) * 60_000;
}

// ---- installed apps ------------------------------------------------------------------------------------------------
// The credential an app name accepts holds for an hour (POST /v1/auth/app-session). While the page is open and not
// locked it asks for a new one in good time, so an app somebody works in does not stop. Closed or locked: it ends.
export const APP_SESSION_MS = 60 * 60_000;
export const APP_RENEW_MS = 45 * 60_000;

export interface AppSessionNote { person: string; at: number }
export function readAppSession(): AppSessionNote | null {
  try {
    const v = JSON.parse(read(APP_SESSION) ?? 'null') as Partial<AppSessionNote> | null;
    return v && typeof v.person === 'string' && typeof v.at === 'number' ? { person: v.person, at: v.at } : null;
  } catch { return null; }
}
export function writeAppSession(note: AppSessionNote | null) { write(APP_SESSION, note && JSON.stringify(note)); }
