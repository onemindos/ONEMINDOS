// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { gatewayFetch } from '../../lib/gateway';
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

const desktopMarker = 'onemind.desktop';
const fallbackMarker = 'onemind.desktop-fallback';
const waybarMarker = 'onemind.waybar';
export const localScreenHost = () => ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname);
/** Any window on the box's own screen: its launcher's mark, or the box's own address, which the windows opened later have
 *  too. Asks nobody, so it is right from the first moment; a tunnel to that address counts as the screen as well. There
 *  the person changes through "Someone else" on the box's lock, or after a sign-out. */
export const onBoxScreen = () => inKiosk() || localScreenHost();

function screenMarker(key: string, parameter: string) {
  if (!localScreenHost()) return false;
  try {
    if (new URLSearchParams(window.location.search).get(parameter) === '1') window.sessionStorage.setItem(key, '1');
    return window.sessionStorage.getItem(key) === '1';
  } catch { return false; }
}

// These are launch hints. Every protected request still needs independent gateway verification.
const desktopHint = () => screenMarker(desktopMarker, 'desktop');
/** Both the native handoff and separately opened desktop commands can use the on-box strip. Layout only. */
export const onManagedDesktop = () => desktopHint() || screenMarker(waybarMarker, 'waybar');
export const desktopArrivalHint = () => localScreenHost() && new URLSearchParams(window.location.search).get('desktop') === '1';
/** The fixed Waybar launch, used only to select read-only lease verification and confirmation. */
export function isWaybarSignOut(path: string, search: string): boolean {
  const query = new URLSearchParams(search);
  return localScreenHost() && path === '/' && query.get('kiosk') === '1'
    && query.get('open') === 'sign-out' && query.get('waybar') === '1';
}

function verifiedIdleUntil(data: { lease_ms?: number; idle_seconds?: number; covered?: boolean } | null, started: number, limit?: IdleMinutes) {
  const ms = data?.lease_ms;
  const seconds = data?.idle_seconds;
  if (limit !== undefined && (data?.covered !== false || typeof seconds !== 'number' || seconds <= 0 || (limit > 0 && seconds > limit * 60))) return 0;
  return typeof ms === 'number' && ms > 0 && ms <= 7000 && performance.now() < started + ms ? started + ms : 0;
}

export async function confirmDesktopArrival(limit?: IdleMinutes) {
  const started = performance.now();
  try {
    const response = await gatewayFetch('/v1/auth/screen/handoff/idle', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ minutes: 0, arrival: true }),
    });
    const data = response.ok ? await response.json() : null;
    return { fresh: data?.fresh === true, idleUntil: limit === undefined ? 0 : verifiedIdleUntil(data, started, limit) };
  } catch { return { fresh: false, idleUntil: 0 }; }
}
export const desktopFallbackHint = () => screenMarker(fallbackMarker, 'desktop-fallback');
desktopHint();
onManagedDesktop();
desktopFallbackHint();

export function useDesktopFallback(enabled: boolean) {
  const [verified, setVerified] = useState(false);
  useEffect(() => {
    if (!enabled || !desktopFallbackHint()) return;
    const request = new AbortController();
    void fetch('/v1/auth/screen/handoff/fallback-lock', { signal: request.signal }).then((response) => {
      if (!request.signal.aborted) setVerified(response.status === 204);
    }).catch(() => undefined);
    return () => request.abort();
  }, [enabled]);
  return enabled && verified;
}

export async function requestNativeScreenLock() {
  const response = await gatewayFetch('/v1/auth/screen/handoff/fallback-lock', { method: 'POST' });
  return response.status === 204;
}

const SHOWN_WAIT_MS = 300;
const SHOWN_TRIES = 5;

/** The box's own lock stays in front of this page until the page says that it can be seen: the person's OneMind, their
 *  setup, or the question for the code from their phone. The gateway counts it only for the password that was just
 *  accepted there, and gives nothing for it. A window behind the lock may get no frames, so a short wait counts as drawn.
 *  Only a window of the box's own screen says it. Its launcher and the way in from the lock mark each one (?kiosk=1, kept
 *  for the window when the address changes); any other page on this address sends nothing. */
export function useTellLockShown(shown: boolean) {
  useEffect(() => {
    if (!shown || !localScreenHost() || !inKiosk()) return;
    let timer = 0;
    let frame = 0;
    let live = true;
    let tries = 0;
    const tell = async () => {
      window.clearTimeout(timer);
      window.cancelAnimationFrame(frame);
      const status = await gatewayFetch('/v1/auth/screen/handoff/shown', { method: 'POST' }).then((r) => r.status, () => 0);
      if (live && (status === 0 || status >= 500) && ++tries < SHOWN_TRIES) timer = window.setTimeout(() => void tell(), SHOWN_WAIT_MS);
    };
    timer = window.setTimeout(() => void tell(), SHOWN_WAIT_MS);
    frame = window.requestAnimationFrame(() => { frame = window.requestAnimationFrame(() => void tell()); });
    return () => {
      live = false;
      window.clearTimeout(timer);
      window.cancelAnimationFrame(frame);
    };
  }, [shown]);
}

let coverUntil = 0;
const coverListeners = new Set<() => void>();
function publishCover(until: number) {
  coverUntil = until;
  coverListeners.forEach((listener) => listener());
}
function subscribeCover(listener: () => void) {
  coverListeners.add(listener);
  return () => { coverListeners.delete(listener); };
}
export function useNativeScreenCover() {
  return useSyncExternalStore(subscribeCover, () => performance.now() < coverUntil);
}

const LOCK_COMES_MS = 6_000;
const SEEN_FRAMES = 10;
/** True while the box's own lock covers this desktop, and from the moment the desktop hears that it is locked: the lock is
 *  just coming. What a window draws last before it is covered is what a person sees first after the unlock, so it must not
 *  be the word that it is locked. It ends when no lock came: some seconds, and then a few frames that were really shown,
 *  because the compositor gives a window behind the lock none. */
export function useBehindNativeLock(heardLocked: boolean) {
  const cover = useNativeScreenCover();
  const [over, setOver] = useState(false);
  const comes = heardLocked && desktopHint();
  useEffect(() => {
    if (!comes) return;
    let frame = 0;
    const count = (left: number) => {
      if (left) frame = window.requestAnimationFrame(() => count(left - 1));
      else setOver(true);
    };
    const timer = window.setTimeout(() => count(SEEN_FRAMES), LOCK_COMES_MS);
    return () => { window.clearTimeout(timer); window.cancelAnimationFrame(frame); setOver(false); };
  }, [comes]);
  return cover || (comes && !over);
}

// The gateway answers the idle question only for the session that the box's own sign-in screen opened and still watches,
// and only on the box's screen: when that session ends, that screen's lock takes over.
const SEAT_ANSWER_MS = 7_000;
export const SIGN_OUT_LIMIT_MS = 10_000;
let seatUntil = 0;
export const SEAT_QUESTION_MS = 1_000;
/** Ask once, just before a sign-out, whether the lock takes over: for the windows without the desktop mark, which do not
 *  go on asking (useNativeIdle). Only for a page that the hub has already said is on the box's own screen: there only a
 *  clear 404 means no, and a busy hub that says nothing in time means yes. `arrival` leaves the person's idle time in the
 *  hub as it is. It ends after a second at the latest and never fails, so a sign-out can wait for it. */
export async function askSeatBeforeSignOut(): Promise<void> {
  if (!localScreenHost()) return;
  const request = new AbortController();
  const asked = performance.now();
  let timer: number | undefined;
  const limit = new Promise<undefined>((resolve) => { timer = window.setTimeout(() => resolve(undefined), SEAT_QUESTION_MS); });
  try {
    const result = await Promise.race([gatewayFetch('/v1/auth/screen/handoff/idle', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ minutes: 0, arrival: true }),
      signal: request.signal,
    }), limit]);
    seatUntil = result?.status === 404 ? 0 : asked + SEAT_ANSWER_MS;
    if (!result) request.abort();
  } catch {
    seatUntil = asked + SEAT_ANSWER_MS;
  } finally {
    window.clearTimeout(timer);
  }
}

/** This window knows that the box's lock takes over when the sign-in ends now. */
export const lockTakesOver = () => localScreenHost() && performance.now() < seatUntil;
/** Another window of this browser has just said so in the record of its sign-out (lib/browserSession.ts). */
export function heardLockTakesOver() {
  if (localScreenHost()) seatUntil = performance.now() + SEAT_ANSWER_MS;
}

/** True from the end of a sign-in on the box's own screen until its lock has had time to cover the page. It only hides
 *  the sign-in form: the end of the session itself does not wait for it, and after the limit the form comes anyway. */
export function useSigningOut(signedIn: boolean): boolean {
  const [phase, setPhase] = useState({ signedIn, waiting: false });
  // Settled while drawing, so the form is not drawn even once.
  if (phase.signedIn !== signedIn) setPhase({ signedIn, waiting: !signedIn && performance.now() < seatUntil });
  useEffect(() => {
    if (!phase.waiting) return;
    seatUntil = 0;
    const timer = window.setTimeout(() => setPhase((now) => ({ ...now, waiting: false })), SIGN_OUT_LIMIT_MS);
    return () => window.clearTimeout(timer);
  }, [phase.waiting]);
  return !signedIn && phase.waiting;
}

export function useNativeIdle(minutes: IdleMinutes, enabled: boolean, readOnly?: { until: number }) {
  const readOnlyMode = readOnly !== undefined;
  const initialUntil = readOnly?.until ?? 0;
  const [verified, setVerified] = useState<{ minutes: IdleMinutes; until: number } | undefined>(() =>
    initialUntil ? { minutes, until: initialUntil } : undefined);
  useEffect(() => {
    if (!enabled || (!readOnlyMode && !desktopHint())) return;
    const request = new AbortController();
    let renew: number | undefined;
    let expire: number | undefined;
    let leaseEnd: { tick: number; wall: number } | undefined;
    function retire() {
      if (leaseEnd && !readOnlyMode) {
        const ended = Math.min(Date.now(), leaseEnd.wall);
        const last = readLastUse();
        if (last === null || inFuture(last) || ended > last) writeLastUse(ended);
        leaseEnd = undefined;
      }
      window.clearTimeout(expire);
      setVerified(undefined);
      publishCover(0);
    }
    if (initialUntil) expire = window.setTimeout(retire, Math.max(0, initialUntil - performance.now()));
    const check = async () => {
      const started = performance.now();
      const wall = Date.now();
      try {
        const result = await gatewayFetch('/v1/auth/screen/handoff/idle', {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(readOnlyMode ? { minutes: 0, arrival: true } : { minutes }),
          signal: request.signal,
        });
        const data = result.ok ? await result.json() : null;
        if (request.signal.aborted) return;
        // 404: this box has no such lock, or this is not its screen. Any other refusal, such as 401 for a session that is
        // over, says nothing about the lock, so the last good answer stands for the rest of its time.
        if (!readOnlyMode && result.ok) seatUntil = started + SEAT_ANSWER_MS;
        else if (!readOnlyMode && result.status === 404) seatUntil = 0;
        const until = verifiedIdleUntil(data, started, readOnlyMode ? minutes : undefined);
        if (until) {
          window.clearTimeout(expire);
          leaseEnd = { tick: until, wall: wall + until - started };
          setVerified({ minutes, until: leaseEnd.tick });
          publishCover(data.covered === true ? leaseEnd.tick : 0);
          expire = window.setTimeout(retire, leaseEnd.tick - performance.now());
        } else retire();
      } catch {
        // A failed request cannot renew the current lease. Its existing expiry retires it once.
      }
      if (!request.signal.aborted) renew = window.setTimeout(check, 1500);
    };
    void check();
    return () => {
      request.abort();
      window.clearTimeout(renew);
      retire();
    };
  }, [enabled, minutes, initialUntil, readOnlyMode]);
  return enabled && verified?.minutes === minutes && performance.now() < verified.until;
}

export function readIdleLock(person: string | undefined, isOwner: boolean, preserveOff = false): IdleMinutes {
  let minutes: IdleMinutes = isOwner ? 15 : 0;
  try {
    const value = person && personStorage(person)?.getItem(idlePreference);
    const stored = idleOptions.find((m) => String(m) === value);
    if (stored !== undefined) minutes = stored;
  } catch { /* Fall back to the role default. */ }
  return minutes === 0 && !preserveOff && inKiosk() ? KIOSK_IDLE_MINUTES : minutes;
}

export const idleChangeEvent = 'onemind:idle-lock-change';

export function saveIdleLock(person: string, minutes: IdleMinutes) {
  if (minutes === 0 && inKiosk()) return false;   // never "Off" on the box's own screen
  try { personStorage(person)?.setItem(idlePreference, String(minutes)); } catch { return false; }
  window.dispatchEvent(new Event(idleChangeEvent));
  return true;
}

export function useIdleLockPreference(person: string | undefined, isOwner: boolean, preserveOff = false) {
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
  return readIdleLock(person, isOwner, preserveOff);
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
