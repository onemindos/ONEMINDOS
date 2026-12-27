// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState } from 'react';
import { personStorage } from '../../data/prefs';
import { inFuture, onLastUse, parseSummary, readLastUse, writeLastUse, type LockSummary } from '../../lib/browserSession';

export type { LockSummary };

const storedLock = 'onemind.locked';
const idlePreference = 'idle-lock-minutes';
export const idleOptions = [0, 5, 15, 60] as const;
export type IdleMinutes = (typeof idleOptions)[number];

/** The lock of a token sign-in, which is this tab's own. A browser sign-in's lock is every tab's (lib/browserSession.ts). */
export function saveLock(summary: LockSummary | null) {
  try {
    if (summary) window.sessionStorage.setItem(storedLock, JSON.stringify({ ...summary, switching: undefined }));
    else window.sessionStorage.removeItem(storedLock);
  } catch { /* Storage is optional, even when credentials have been cleared in memory. */ }
}

export function readLock(): LockSummary | null {
  try {
    return parseSummary(JSON.parse(window.sessionStorage.getItem(storedLock) ?? 'null'));
  } catch { /* No usable snapshot. */ }
  return null;
}

// The box's own screen (kiosk): its launcher opens the dashboard with ?kiosk=1 (onemind_kiosk.py KIOSK_URL). The
// marker is kept for the tab, because the router drops the query. There a signed-in session always locks when
// idle, for every role, and nobody can switch that off: anyone can walk up to that screen.
const kioskMarker = 'onemind.kiosk';
export const KIOSK_IDLE_MINUTES: IdleMinutes = 5;
export function inKiosk(): boolean {
  try {
    if (new URLSearchParams(window.location.search).get('kiosk') === '1') window.sessionStorage.setItem(kioskMarker, '1');
    return window.sessionStorage.getItem(kioskMarker) === '1';
  } catch {
    return false;
  }
}
inKiosk(); // read the marker at start, before the router rewrites the address

export function readIdleLock(person: string | undefined, isOwner: boolean): IdleMinutes {
  let minutes: IdleMinutes = isOwner ? 15 : 0;
  try {
    const value = person && personStorage(person)?.getItem(idlePreference);
    const stored = idleOptions.find((m) => String(m) === value);
    if (stored !== undefined) minutes = stored;
  } catch { /* Fall back to the role default. */ }
  return minutes === 0 && inKiosk() ? KIOSK_IDLE_MINUTES : minutes;
}

export const idleChangeEvent = 'onemind:idle-lock-change';

export function saveIdleLock(person: string, minutes: IdleMinutes) {
  if (minutes === 0 && inKiosk()) return false;   // never "Off" on the box's own screen
  try { personStorage(person)?.setItem(idlePreference, String(minutes)); } catch { return false; }
  window.dispatchEvent(new Event(idleChangeEvent));
  return true;
}

export function useIdleLockPreference(person: string | undefined, isOwner: boolean) {
  const [, setRevision] = useState(0);
  useEffect(() => {
    const update = () => setRevision((value) => value + 1);
    window.addEventListener(idleChangeEvent, update);
    window.addEventListener('storage', update);
    return () => {
      window.removeEventListener(idleChangeEvent, update);
      window.removeEventListener('storage', update);
    };
  }, []);
  return readIdleLock(person, isOwner);
}

const NOTE_EVERY_MS = 5_000; // a moving pointer need not write to storage on every event

/** Lock after `minutes` without a touch (0 = never). `everyTab`: the browser sign-in, which one lock ends in every tab,
 *  so a touch in any tab counts, and the last one is kept for the next time the page opens. A computer that slept locks
 *  when it wakes: the first touch after the limit finds the time already over.
 *
 *  Two clocks measure the time since the last touch, and the page locks when either says it is over. The computer's
 *  clock (Date.now) also counts a sleep, but it can be set back; the page's own (performance.now) cannot be set, but
 *  may stand still in a sleep. */
export function useIdleLock(minutes: IdleMinutes, lock: () => void, everyTab = false) {
  const onLock = useRef(lock);
  onLock.current = lock;
  useEffect(() => {
    if (!minutes && !everyTab) return;
    const limit = minutes ? minutes * 60_000 : Infinity;
    let timer: number | undefined;
    // How far the computer's clock was ahead of the page's, at most: a time from storage maps to no later than it was.
    let ahead = Date.now() - performance.now();
    let seen = everyTab ? readLastUse() : null;
    let noted = seen ?? 0;
    let last = seen === null ? { at: Date.now(), tick: performance.now() }
      : inFuture(seen) ? { at: -Infinity, tick: -Infinity }
        : { at: Math.min(seen, Date.now()), tick: performance.now() - Math.max(0, Date.now() - seen) };
    /** A touch in another tab. Heard as it was written (`now`), or found later: then its time is all there is to go by.
     *  One from the future is no use, and does not become one when the clock gets there. */
    function lookElsewhere(now = false) {
      ahead = Math.max(ahead, Date.now() - performance.now());
      const at = everyTab ? readLastUse() : null;
      if (at === null || at === seen) return;
      seen = at;
      if (inFuture(at)) return;
      const tick = now ? performance.now() - Math.max(0, Date.now() - at) : Math.min(performance.now(), at - ahead);
      if (tick > last.tick) last = { at: Math.min(at, Date.now()), tick };
    }
    const left = () => limit - Math.max(Date.now() - last.at, performance.now() - last.tick);
    function check() {
      window.clearTimeout(timer);
      if (!minutes) return;
      lookElsewhere();
      const rest = left();
      if (rest <= 0) onLock.current();
      else timer = window.setTimeout(check, rest);
    }
    function activity() {
      lookElsewhere();
      if (left() <= 0) return check();
      last = { at: Date.now(), tick: performance.now() };
      if (everyTab && Math.abs(last.at - noted) >= NOTE_EVERY_MS) writeLastUse((noted = seen = last.at));
    }
    const stopLastUse = everyTab ? onLastUse(() => lookElsewhere(true)) : undefined;
    const events = ['pointerdown', 'pointermove', 'keydown', 'wheel'] as const;
    events.forEach((event) => window.addEventListener(event, activity, { passive: true }));
    document.addEventListener('visibilitychange', check);
    check();
    return () => {
      window.clearTimeout(timer);
      stopLastUse?.();
      events.forEach((event) => window.removeEventListener(event, activity));
      document.removeEventListener('visibilitychange', check);
    };
  }, [minutes, everyTab]);
}
