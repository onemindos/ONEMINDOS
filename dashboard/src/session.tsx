// SPDX-License-Identifier: Apache-2.0
import { createContext, useCallback, useEffect, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { HttpApi, type OneMindApi } from './api/client';
import { DEMO_TOKENS } from './api/fixtures';
import { MockApi } from './api/mock';
import { ApiError, type Principal, type PrincipalRole } from './api/types';
import { brand } from './brand.generated';
import { forgetOthers } from './apps/notes/kept';
import { clearContactVault } from './data/contactVault';
import { personKey } from './data/prefs';
import type { LoginResult, Me, PrincipalInfo } from './api/wiring';
import {
  APP_RENEW_MS, APP_SESSION_MS, csrfToken, onLockedAnswer, onRecord, readAppSession, readRecord, usedWithin,
  writeAppSession, writeLastUse, writeRecord, type BrowserRecord, type LockSummary,
} from './lib/browserSession';
import { tellHub } from './lib/tellHub';
import { t } from './i18n';
import { nativePanel } from './shell/nativePanel';
import { confirmDesktopArrival, desktopArrivalHint, heardLockTakesOver, isWaybarSignOut, lockTakesOver, onBoxScreen, readIdleLock, readLock, saveLock } from './shell/lock/state';

/**
 * Can the signed-in principal approve or deny?
 * - 'yes' / 'no' when we know the role (mock mode, or after the gateway said 403).
 * - 'unknown' against a real gateway until GET /v1/me answers (abilitiesFromMe);
 *   a 403 permission_denied also switches it to 'no'. The gateway is the
 *   security boundary; the UI only avoids offering what will be refused.
 */
export type DecideAbility = 'yes' | 'no' | 'unknown';

/** The abilities GET /v1/me reports: the gateway computes them from the token's scopes. */
export function abilitiesFromMe(me: { scopes: string[]; capabilities: string[] }): { canDecide: DecideAbility; canRequest: DecideAbility } {
  const all = me.scopes.includes('*');
  const has = (scope: string) => all || me.scopes.some((x) => x === scope || x.startsWith(`${scope}:`));
  return {
    canDecide: me.capabilities.includes('can_approve') || has('actions:approve') ? 'yes' : 'no',
    canRequest: me.capabilities.includes('can_request') || has('actions:request') ? 'yes' : 'no',
  };
}

const PERSON_ROLES: ReadonlySet<string> = new Set<PrincipalRole>(['owner', 'adult', 'guest', 'child', 'teen']);

/**
 * The session principal from the GET /v1/me answer (#1284). A real hub's session starts with no principal
 * (main.tsx passes no knownPrincipal), so every screen that gates on `principal.role` hid its owner controls
 * until this filled it in. The gateway is the authority: it reads the role from the token's user row and
 * still checks it on every owner route; this only decides what the UI offers. An agent is always role
 * 'agent' whatever its tokens file says (core auth.Principal.is_owner refuses agents too). Any other kind
 * (plugin, automation, node) or a role this dashboard does not know leaves the principal unknown.
 */
export function principalFromMe(p: PrincipalInfo | null | undefined): Principal | undefined {
  if (!p || typeof p.id !== 'string' || !p.id) return undefined;
  if (p.kind === 'agent') return { id: p.id, kind: 'agent', role: 'agent' };
  if (p.kind === 'person' && typeof p.role === 'string' && PERSON_ROLES.has(p.role)) {
    return { id: p.id, kind: 'person', role: p.role as PrincipalRole };
  }
  return undefined;
}

export interface Session {
  /** One value per sign-in: a new one means another sign-in, so the workspace starts afresh. Never a credential to send. */
  key: string;
  /** The token of a token sign-in. '' for a browser sign-in: its credential is a cookie that no script can read. */
  token: string;
  api: OneMindApi;
  /** Who is signed in: known at once in the demo, filled from GET /v1/me on a real hub (principalFromMe). */
  principal: Principal | undefined;
  /** Whose preferences this browser shows: the principal id, or a token fingerprint (prefs.ts). */
  person: string;
  account?: PrincipalInfo;
  setupPending?: boolean;
  nativeIdleUntil?: number;
  canDecide: DecideAbility;
  canRequest: DecideAbility;
  /** True once GET /v1/me has set the two abilities from the token's scopes (or the role was known). */
  scoped: boolean;
  mock: boolean;
}

/** What the page is waiting for before it shows a person's OneMind: the hub's first answer, a hub that does not answer,
 *  or the unlock of the box's own screen (which shows over the open work, and goes away by itself). */
export type Waiting = 'asking' | 'unreachable' | 'screen_locked';

interface SessionCtx {
  session: Session | null;
  locked: LockSummary | null;
  waiting: Waiting | null;
  lock(summary: LockSummary): void;
  /** Sign in with an access token, for this tab only ("Need help?" on the sign-in page, and the demo's people). */
  signIn(token: string): Promise<void>;
  /** After the hub accepted a person (password, passkey, setup, invite, recovery): the sign-in is this browser's. */
  signedIn(answer?: Partial<Pick<LoginResult, 'access_token'>>): Promise<void>;
  /** While the page is locked or waits for an unlock: end the locked sign-in and go to the sign-in page. */
  leaveLock(): void;
  /** A client with no credentials, for the routes that sign a person in (login, setup, enrol). */
  anon: OneMindApi;
  /** The sign-in is over, also when the hub says it ran out. Text that was not saved waits for the same person. */
  signOut(): void;
  /** The person pressed Sign out, on the page or on the lock screen: their text that was not saved leaves every tab this signs out. */
  leave(): void;
  markForbidden(): void;
}

const Ctx = createContext<SessionCtx | null>(null);

export interface SessionDeps {
  mock: boolean;
  makeApi?: (token: string) => OneMindApi;
  knownPrincipal?: (token: string) => Principal | undefined;
}

const STORAGE_KEY = 'onemind.token';

function readStored(): string | null {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}
function writeStored(token: string | null) {
  try {
    if (token) window.sessionStorage.setItem(STORAGE_KEY, token);
    else window.sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    /* storage blocked: the session just won't survive a reload */
  }
}

function build(token: string, deps: SessionDeps): Session {
  const api: OneMindApi = deps.makeApi ? deps.makeApi(token) : deps.mock ? new MockApi(token) : new HttpApi({ token });
  const principal = deps.knownPrincipal ? deps.knownPrincipal(token) : deps.mock ? DEMO_TOKENS[token] : undefined;
  const canDecide: DecideAbility = principal ? (principal.role === 'owner' ? 'yes' : 'no') : 'unknown';
  const canRequest: DecideAbility = principal
    ? principal.role === 'owner' || principal.kind === 'agent'
      ? 'yes'
      : 'no'
    : 'unknown';
  return { key: token, token, api, principal, person: personKey(principal?.id, token), canDecide, canRequest,
    scoped: !!principal, setupPending: api.setupStatus ? undefined : false, mock: deps.mock };
}

/** At the box's own screen a lock of the browser's sign-in also says whose it is: only they unlock there. */
const lockedBy = (who: PrincipalInfo | undefined) => (onBoxScreen() && who?.username ? { username: who.username } : {});

let browserSignIns = 0;

/** The session of a browser sign-in: who it is comes from the hub (GET /v1/me), before anything is shown. */
function buildBrowser(api: OneMindApi, me: Me, mock: boolean): Session {
  const person = me.principal.id;
  const open = api.openAppSession?.bind(api);
  // Remember when an app was last let in, so the page can renew it in time (useAppRenewal).
  if (open) api.openAppSession = async () => { await open(); writeAppSession({ person, at: Date.now() }); };
  return { key: `browser-${++browserSignIns}`, token: '', api, principal: principalFromMe(me.principal), person, account: me.principal,
    ...abilitiesFromMe(me), scoped: true, setupPending: api.setupStatus ? !!me.setup_pending : false, mock };
}

// The box's own lock waits for this page after the password, so there the page asks more often.
const screenCheckMs = () => (onBoxScreen() ? 1_000 : 3_000);
const LONGEST_WAIT_MS = 10_000;

/** What the page shows first, before any answer: a token sign-in of this tab, else what this browser remembers. */
function start(deps: SessionDeps): { session: Session | null; locked: LockSummary | null; waiting: Waiting | null } {
  const mine = readLock();
  const token = mine ? null : readStored();
  if (mine || token) return { session: token ? build(token, deps) : null, locked: mine, waiting: null };
  const record = deps.mock ? null : readRecord();
  if (record?.state === 'locked') return { session: null, locked: record.summary, waiting: null };
  const ask = !deps.mock && !(record?.state === 'out' && !record.told) && (csrfToken() !== '' || desktopArrivalHint());
  return { session: null, locked: null, waiting: ask ? 'asking' : null };
}

/** While the page is open and not locked, ask for a new app credential before the hour is over (WO-83 seals it to this
 *  sign-in). Nothing is asked when no app was opened, and a closed or locked page lets the apps end at their hour. */
function useAppRenewal(session: Session | null, paused: boolean) {
  const off = useRef(paused);
  off.current = paused;
  const current = session && !session.mock && !session.token ? session : null;
  useEffect(() => {
    if (!current) return;
    const note = readAppSession();
    if (note && (note.person !== current.person || Date.now() - note.at >= APP_SESSION_MS)) writeAppSession(null);
    const renew = () => {
      const last = readAppSession();
      if (off.current || last?.person !== current.person || Date.now() - last.at < APP_RENEW_MS) return;
      void current.api.openAppSession?.().catch(() => undefined); // tried again a minute later
    };
    renew();
    const timer = window.setInterval(renew, 60_000);
    document.addEventListener('visibilitychange', renew);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', renew);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one timer per sign-in
  }, [current?.key]);
}

export function SessionProvider({ deps, children }: { deps: SessionDeps; children: ReactNode }) {
  const [first] = useState(() => start(deps));
  const [locked, setLocked] = useState(first.locked);
  const [session, setSession] = useState<Session | null>(first.session);
  const [waiting, setWaiting] = useState(first.waiting);
  const anon = useMemo(() => (deps.makeApi ? deps.makeApi('') : deps.mock ? new MockApi('') : new HttpApi({ token: '' })), [deps]);

  const sessionRef = useRef(session);
  const authEpoch = useRef(0);
  sessionRef.current = session;
  /** Whose lock is on screen: this tab's token sign-in, or the browser's sign-in in every tab. */
  const tabLock = useRef(!!readLock());
  /** The lock or sign-out of the browser's sign-in that this tab shows now. */
  const closedBy = useRef<Exclude<BrowserRecord, { state: 'in' }> | null>(null);
  const stopTelling = useRef(() => {});
  const screenWait = useRef<number | undefined>(undefined);
  const freshDesktop = useRef(desktopArrivalHint());

  // Text that was not saved waits through the screen lock and a sign-in that ran out, for the same person. When somebody
  // else signs in, or the person presses Sign out in any tab of this browser, it leaves the tab. Effects, because the
  // pages hand their text over while they go away.
  const [timesLeft, setTimesLeft] = useState(0);
  const personId = (session?.account ?? session?.principal)?.id;
  useEffect(() => { if (personId) forgetOthers(personId); }, [personId]);
  useEffect(() => { if (timesLeft) forgetOthers(); }, [timesLeft]);
  const forgetAll = useCallback(() => {
    forgetOthers(); // now, so no page that opens next can read it, and again once the open pages are gone
    setTimesLeft((n) => n + 1);
  }, []);

  // Reuse the same lookup for role abilities and the first-run recovery-kit gate.
  const needsMe = !!session && (!session.scoped || session.setupPending === undefined);
  const meKey = session?.key;
  useEffect(() => {
    if (!needsMe) return;
    let live = true;
    const ask = (attempt: number) => {
      sessionRef.current?.api.me().then(
        (me) => {
          if (!live) return;
          const a = abilitiesFromMe(me);
          setSession((s) => (s && s.key === meKey ? { ...s, canDecide: s.canDecide === 'no' ? 'no' : a.canDecide,
            canRequest: a.canRequest, account: me.principal, principal: s.principal ?? principalFromMe(me.principal),
            scoped: true, setupPending: !!me.setup_pending } : s));
        },
        () => {
          if (!live) return;
          if (!attempt) setSession((s) => s && s.key === meKey ? { ...s, setupPending: false } : s);
          if (attempt < 3) timer = window.setTimeout(() => ask(attempt + 1), 1000 * 2 ** attempt);
        },
      );
    };
    let timer = 0;
    ask(0);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [needsMe, meKey]);

  /** Put one sign-in, or none, on screen. Every answer still on its way for the one before is then ignored. */
  const show = useCallback((next: Session | null, lock: LockSummary | null = null) => {
    ++authEpoch.current;
    window.clearTimeout(screenWait.current);
    screenWait.current = undefined;
    if (!next) void clearContactVault(); // a contact token and key belong to this sign-in only
    sessionRef.current = next;
    closedBy.current = null;
    setLocked(lock);
    setWaiting(null);
    setSession(next);
  }, []);

  const signIn = useCallback(
    async (token: string) => {
      const epoch = authEpoch.current;
      const s = build(token.trim(), deps);
      await s.api.instance(); // throws ApiError(401) on a bad token
      if (epoch !== authEpoch.current) return;
      saveLock(null);
      tabLock.current = false;
      writeStored(s.token);
      show(s);
    },
    [deps, show],
  );

  // ---- the browser's sign-in: one for every tab ------------------------------------------------------------------
  /** Lock or end it here at once, in every tab, and tell the hub until it has heard (point 5 and 7 of WO-79). */
  const close = useCallback((record: Exclude<BrowserRecord, { state: 'in' }>, fromHere = true) => {
    stopTelling.current();
    if (fromHere) writeRecord(record.state === 'out' && lockTakesOver() ? { ...record, lockComing: true } : record);
    if (record.state === 'out') writeAppSession(null);
    if (record.state === 'out' && record.left) forgetAll();
    tabLock.current = false;
    show(null, record.state === 'locked' ? record.summary : null);
    closedBy.current = record;
    const csrf = csrfToken();
    if (record.told || !csrf) return; // without its CSRF value the sign-in can change nothing and opens no page
    stopTelling.current = tellHub(anon, record.state, csrf, () => {
      const now = readRecord();
      if (now && now.state === record.state && !now.told) writeRecord({ ...now, told: true });
    });
  }, [anon, forgetAll, show]);

  /** Locked without a snapshot of the workspace: the time was over when the page opened, or the hub said so. */
  const closeUnseen = useCallback((told: boolean, who?: PrincipalInfo) => {
    const before = readRecord();
    if (before?.state === 'locked') return close({ ...before, told: before.told || told });
    const summary: LockSummary = { boxName: brand.shortName, ...(who?.display_name ? { person: who.display_name } : {}), ...lockedBy(who) };
    close({ state: 'locked', at: Date.now(), told, summary });
    const epoch = authEpoch.current;
    void anon.instanceName?.().then(({ name }) => {
      const now = readRecord();
      if (epoch !== authEpoch.current || !name) return;
      setLocked({ ...summary, boxName: name });
      if (now?.state === 'locked') writeRecord({ ...now, summary: { ...now.summary, boxName: name } });
    }).catch(() => undefined);
  }, [anon, close]);

  /** Ask the hub who is signed in here, and open their OneMind: on opening the page, and when another tab signed in. */
  const ask = useCallback(async () => {
    const epoch = ++authEpoch.current;
    window.clearTimeout(screenWait.current);
    screenWait.current = undefined;
    setWaiting('asking');
    let unlocked = false;
    for (let wait = 1000; ; wait = Math.min(LONGEST_WAIT_MS, wait * 2)) {
      const cookie = csrfToken();
      const { api } = build('', deps);
      try {
        const me = await api.me();
        if (epoch !== authEpoch.current) return;
        if (cookie !== csrfToken()) continue;
        const p = principalFromMe(me.principal);
        if (unlocked) writeLastUse(Date.now()); // somebody just gave a password at the box's screen
        const personId = p?.kind === 'person' ? p.id : undefined;
        const idle = readIdleLock(personId, p?.role === 'owner');
        const { pathname, search } = window.location;
        const waybarSignOut = isWaybarSignOut(pathname, search);
        const readOnlyIdle = Boolean(nativePanel(pathname)) || waybarSignOut;
        let nativeIdleUntil: number | undefined;
        if (freshDesktop.current || (readOnlyIdle && !usedWithin(idle))) {
          // The box's own lock enforces the household limit. As on the main desktop, only the person's own limit can be
          // stricter: the page's 5 minute kiosk fallback is for stale web use (below), not for the native lease.
          const leaseLimit = waybarSignOut ? readIdleLock(personId, p?.role === 'owner', true) : idle;
          const arrival = await confirmDesktopArrival(readOnlyIdle ? leaseLimit : undefined);
          if (epoch !== authEpoch.current) return;
          if (cookie !== csrfToken()) continue;
          if (freshDesktop.current && arrival.fresh) writeLastUse(Date.now());
          freshDesktop.current = false;
          nativeIdleUntil = arrival.idleUntil;
        }
        if (!usedWithin(idle) && performance.now() >= (nativeIdleUntil ?? 0)) return closeUnseen(false, me.principal);
        if (sessionRef.current?.person === me.principal.id) return setWaiting(null); // the same person signed in again elsewhere
        return show({ ...buildBrowser(api, me, deps.mock), nativeIdleUntil });
      } catch (e) {
        if (epoch !== authEpoch.current) return;
        const err = e instanceof ApiError ? e : new ApiError(0, 'unknown', String(e));
        if (err.reason === 'session_locked') return closeUnseen(true);
        if (err.reason === 'screen_locked') {
          setWaiting('screen_locked');
          unlocked = true;
          wait = screenCheckMs();
        } else if (err.status === 0 || err.status === 429 || err.status >= 500) setWaiting('unreachable');
        else return show(null); // nobody is signed in here
      }
      await new Promise((resolve) => window.setTimeout(resolve, wait));
      if (epoch !== authEpoch.current) return;
    }
  }, [closeUnseen, deps, show]);

  const signedIn = useCallback(async (answer?: Partial<Pick<LoginResult, 'access_token'>>) => {
    // The demo's hub has no cookies: it answers with the token of one of its people. A box asked for a browser
    // sign-in never sends one.
    if (answer?.access_token) return signIn(answer.access_token);
    const epoch = authEpoch.current;
    const { api } = build('', deps);
    const me = await api.me().catch((e: unknown) => {
      // The hub accepted the person, and yet does not know them a moment later: this browser kept no cookie.
      if (e instanceof ApiError && e.status === 401 && !csrfToken()) throw new ApiError(403, 'permission_denied', t('signin.noCookies'));
      throw e;
    });
    if (epoch !== authEpoch.current) return;
    stopTelling.current();
    const now = Date.now();
    const app = readAppSession();
    // Signing in again ended the locked session, and with it the apps it had opened: let the same person's in again now.
    if (app) writeAppSession(app.person === me.principal.id && now - app.at < APP_SESSION_MS ? { ...app, at: Math.min(app.at, now - APP_RENEW_MS) } : null);
    writeLastUse(now);
    writeRecord({ state: 'in', at: now });
    saveLock(null);
    tabLock.current = false;
    writeStored(null);
    show(buildBrowser(api, me, deps.mock));
  }, [deps, show, signIn]);

  useEffect(() => {
    if (deps.mock) return;
    const ofThisTab = () => tabLock.current || !!sessionRef.current?.token; // a token sign-in is nobody else's business
    if (!ofThisTab()) {
      const record = readRecord();
      if (record && record.state !== 'in' && !record.told) close(record, false);
      else if (first.waiting) void ask();
      else if (record?.state === 'locked') closedBy.current = record;
    }
    const stopRecord = onRecord((record) => {
      if (ofThisTab()) return;
      if (record.state === 'in') {
        stopTelling.current();
        void ask();
        return;
      }
      const mine = closedBy.current;
      if (mine?.state !== record.state || mine.at !== record.at) {
        if (record.state === 'out' && record.lockComing) heardLockTakesOver();
        return close(record, false);
      }
      // Another tab only added to the lock this one shows already: the hub has heard it, or the box's name. That is no
      // new lock, so a sign-in on its way goes on.
      closedBy.current = record;
      if (record.told) stopTelling.current();
      if (record.state === 'locked') setLocked(record.summary);
    });
    const stopLocked = onLockedAnswer((reason) => {
      const s = sessionRef.current;
      if (!s || s.token) return;
      if (reason === 'session_locked') return closeUnseen(true, s.account);
      if (screenWait.current !== undefined) return;
      setWaiting('screen_locked');
      const epoch = authEpoch.current;
      const look = () => {
        const cookie = csrfToken();
        const { api } = build('', deps);
        api.me().then((me) => {
          if (sessionRef.current !== s || epoch !== authEpoch.current) return;
          if (cookie !== csrfToken()) {
            screenWait.current = window.setTimeout(look, screenCheckMs());
            return;
          }
          screenWait.current = undefined;
          writeLastUse(Date.now()); // the unlock was a use
          if (me.principal.id === s.person) setWaiting(null);
          else show(buildBrowser(api, me, deps.mock));
        }, (e: unknown) => {
          if (sessionRef.current !== s || epoch !== authEpoch.current) return;
          const err = e instanceof ApiError ? e : undefined;
          if (err?.status === 401 && !err.reason) close({ state: 'out', at: Date.now(), told: true });
          else screenWait.current = window.setTimeout(look, screenCheckMs());
        });
      };
      screenWait.current = window.setTimeout(look, screenCheckMs());
    });
    const dropAnswers = () => { ++authEpoch.current; };
    return () => {
      dropAnswers();
      stopRecord();
      stopLocked();
      stopTelling.current();
      window.clearTimeout(screenWait.current);
      screenWait.current = undefined;
    };
  }, [ask, close, closeUnseen, deps, first, show]);

  // ---- ending a sign-in --------------------------------------------------------------------------------------------
  const endToken = useCallback((summary: LockSummary | null) => {
    // An authenticated logout is best effort. Forget the credential immediately.
    const current = sessionRef.current;
    writeStored(null);
    saveLock(summary);
    tabLock.current = !!summary;
    show(null, summary);
    void current?.api.logout().catch(() => undefined);
  }, [show]);

  const signOut = useCallback(() => {
    const s = sessionRef.current;
    if (s && !s.token) close({ state: 'out', at: Date.now(), told: false });
    else if (s) endToken(null);
  }, [close, endToken]);
  const lock = useCallback((summary: LockSummary) => {
    const s = sessionRef.current;
    if (s && !s.token) close({ state: 'locked', at: Date.now(), told: false, summary: { ...summary, ...lockedBy(s.account) } });
    else endToken(summary);
  }, [close, endToken]);
  const leaveLock = useCallback(() => {
    if (tabLock.current) endToken(null);
    else close({ state: 'out', at: Date.now(), told: false });
  }, [close, endToken]);
  const leave = useCallback(() => {
    if (tabLock.current || sessionRef.current?.token) { // a token sign-in is this tab's own, so is its Sign out
      forgetAll();
      endToken(null);
    } else close({ state: 'out', at: Date.now(), told: false, left: true });
  }, [close, endToken, forgetAll]);

  const markForbidden = useCallback(() => {
    setSession((s) => (s ? { ...s, canDecide: 'no' } : s));
  }, []);

  useAppRenewal(session, waiting !== null);

  const value = useMemo(() => ({ session, locked, waiting, lock, signIn, signedIn, leaveLock, anon, signOut, leave, markForbidden }), [session, locked, waiting, lock, signIn, signedIn, leaveLock, anon, signOut, leave, markForbidden]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): SessionCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error('useSession outside SessionProvider');
  return c;
}

/** For screens rendered behind the sign-in gate. */
export function useSignedIn(): Session & Omit<SessionCtx, 'session'> {
  const c = useSession();
  if (!c.session) throw new Error('not signed in');
  return { ...c.session, locked: c.locked, waiting: c.waiting, lock: c.lock, signIn: c.signIn, signedIn: c.signedIn, leaveLock: c.leaveLock, anon: c.anon, signOut: c.signOut, leave: c.leave, markForbidden: c.markForbidden };
}
