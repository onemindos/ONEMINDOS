// SPDX-License-Identifier: Apache-2.0
import { createContext, useCallback, useEffect, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { HttpApi, type OneMindApi } from './api/client';
import { DEMO_TOKENS } from './api/fixtures';
import { MockApi } from './api/mock';
import type { Principal, PrincipalRole } from './api/types';
import { forgetOthers } from './apps/notes/kept';
import { clearContactVault } from './data/contactVault';
import { personKey } from './data/prefs';
import type { PrincipalInfo } from './api/wiring';
import { readLock, saveLock, type LockSummary } from './shell/lock/state';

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
  token: string;
  api: OneMindApi;
  /** Who is signed in: known at once in the demo, filled from GET /v1/me on a real hub (principalFromMe). */
  principal: Principal | undefined;
  /** Whose preferences this browser shows: the principal id, or a token fingerprint (prefs.ts). */
  person: string;
  account?: PrincipalInfo;
  setupPending?: boolean;
  canDecide: DecideAbility;
  canRequest: DecideAbility;
  /** True once GET /v1/me has set the two abilities from the token's scopes (or the role was known). */
  scoped: boolean;
  mock: boolean;
}

interface SessionCtx {
  session: Session | null;
  locked: LockSummary | null;
  lock(summary: LockSummary): void;
  signIn(token: string): Promise<void>;
  /** A client with no credentials, for the routes that sign a person in (login, setup, enrol). */
  anon: OneMindApi;
  /** The sign-in is over, also when the hub says it ran out. Text that was not saved waits for the same person. */
  signOut(): void;
  /** The person pressed Sign out: as signOut, and their text that was not saved leaves the tab too. */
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
  return { token, api, principal, person: personKey(principal?.id, token), canDecide, canRequest,
    scoped: !!principal, setupPending: api.setupStatus ? undefined : false, mock: deps.mock };
}

export function SessionProvider({ deps, children }: { deps: SessionDeps; children: ReactNode }) {
  const [locked, setLocked] = useState(readLock);
  const [session, setSession] = useState<Session | null>(() => {
    const t = locked ? null : readStored();
    return t ? build(t, deps) : null;
  });

  const sessionRef = useRef(session);
  const authEpoch = useRef(0);
  sessionRef.current = session;

  // Text that was not saved waits through the screen lock and a sign-in that ran out, for the same person. When the person
  // presses Sign out, or somebody else signs in, it leaves the tab. An effect, because the pages hand their text over
  // while they go away.
  const [left, setLeft] = useState(false);
  const personId = (session?.account ?? session?.principal)?.id;
  useEffect(() => { if (left || personId) forgetOthers(left ? undefined : personId); }, [left, personId]);

  // Reuse the same lookup for role abilities and the first-run recovery-kit gate.
  const needsMe = !!session && (!session.scoped || session.setupPending === undefined);
  const meToken = session?.token;
  useEffect(() => {
    if (!needsMe) return;
    let live = true;
    const ask = (attempt: number) => {
      sessionRef.current?.api.me().then(
        (me) => {
          if (!live) return;
          const a = abilitiesFromMe(me);
          setSession((s) => (s && s.token === meToken ? { ...s, canDecide: s.canDecide === 'no' ? 'no' : a.canDecide,
            canRequest: a.canRequest, account: me.principal, principal: s.principal ?? principalFromMe(me.principal),
            scoped: true, setupPending: !!me.setup_pending } : s));
        },
        () => {
          if (!live) return;
          if (!attempt) setSession((s) => s && s.token === meToken ? { ...s, setupPending: false } : s);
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
  }, [needsMe, meToken]);

  const signIn = useCallback(
    async (token: string) => {
      const epoch = authEpoch.current;
      const s = build(token.trim(), deps);
      await s.api.instance(); // throws ApiError(401) on a bad token
      if (epoch !== authEpoch.current) return;
      saveLock(null);
      writeStored(s.token);
      sessionRef.current = s;
      setLeft(false);
      setLocked(null);
      setSession(s);
    },
    [deps],
  );

  const endSession = useCallback((summary: LockSummary | null) => {
    ++authEpoch.current;
    // An authenticated logout is best effort. Forget the credential immediately.
    const current = sessionRef.current;
    sessionRef.current = null;
    writeStored(null);
    void clearContactVault(); // a contact token and key belong to this sign-in only
    saveLock(summary);
    setLocked(summary);
    setSession(null);
    void current?.api.logout().catch(() => undefined);
  }, []);

  const signOut = useCallback(() => endSession(null), [endSession]);
  const leave = useCallback(() => { setLeft(true); endSession(null); }, [endSession]);
  const lock = useCallback((summary: LockSummary) => endSession(summary), [endSession]);

  const markForbidden = useCallback(() => {
    setSession((s) => (s ? { ...s, canDecide: 'no' } : s));
  }, []);

  const anon = useMemo(() => (deps.makeApi ? deps.makeApi('') : deps.mock ? new MockApi('') : new HttpApi({ token: '' })), [deps]);
  const value = useMemo(() => ({ session, locked, lock, signIn, anon, signOut, leave, markForbidden }), [session, locked, lock, signIn, anon, signOut, leave, markForbidden]);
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
  return { ...c.session, locked: c.locked, lock: c.lock, signIn: c.signIn, anon: c.anon, signOut: c.signOut, leave: c.leave, markForbidden: c.markForbidden };
}
