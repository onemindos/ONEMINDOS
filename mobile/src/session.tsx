// SPDX-License-Identifier: Apache-2.0
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Features, HttpApi, normalizeHubUrl, OP, type OneMindApi, type TokenSource } from './api/client';
import { platformPasskeys } from './lib/passkeys';
import type { LoginResult, Me, Principal } from './api/types';
import { clearConnection, loadConnection, saveConnection, type Connection, type LiveConnection } from './storage';
import { forgetBox, listBoxes, loadBox, movedHub, pickAddress, pinBox, rememberBox, type BoxSummary } from './boxes/boxes';
import { forgetPin, loadPin, loadPinDer, restorePin } from './pair/pair';
import { defaultTrust } from './pair/trust';
import { learnRelay, withRelay } from './boxes/relay';
import { activateLocalDatabases, lockLocalDatabases, resumeLocalDatabases, wipeLocalDatabases } from './device/localDb';

/**
 * Can this person approve, deny or request? With `GET /v1/me` (§12.6) the hub says so. On a v0 hub
 * there is no "who am I" route, so the answer is 'unknown' until the hub says 403; the buttons stay
 * on and the gateway enforces owner-only. Same rule as the dashboard.
 */
export type Ability = 'yes' | 'no' | 'unknown';

export interface Session {
  connection: Connection;
  api: OneMindApi;
  principal: Principal | undefined;
  /** §12.6 identity, when the hub serves /v1/me. */
  me: Me | undefined;
  /** Which §12 routes this hub serves (read from /openapi.json after connecting). */
  features: Features;
  canDecide: Ability;
  canRequest: Ability;
  /** Shown in the header: the hub host. */
  label: string;
  /** False when the secure store refused the save: the session lasts until the app closes. */
  remembered: boolean;
}

export interface SessionDeps {
  /** Builds the gateway client. The app always talks HTTP to the hub; tests inject a fake here. */
  makeApi?: (c: Connection, tokens: TokenSource) => OneMindApi;
  load?: () => Promise<Connection | null>;
  save?: (c: Connection) => Promise<void>;
  clear?: () => Promise<void>;
  /** Device-bound renewal (lib/device: DPoP proof with this phone's key). Undefined when not registered. */
  renewWithDevice?: (api: OneMindApi, features: Features, hubUrl: string) => Promise<LoginResult | undefined>;
}

interface SessionCtx {
  ready: boolean;
  session: Session | null;
  /** Set when a sign-in expired and could not be renewed: the Connect screen offers this hub again. */
  expiredHub: string | undefined;
  connect(c: Connection): Promise<void>;
  /** Every box this phone is paired with (G5), the connected one included. */
  boxes: BoxSummary[];
  /** Switch to another saved box: finds it on the home network or its mesh/outside address, then signs in with what the phone kept. */
  switchBox(id: string): Promise<void>;
  /** The Connect screen is open on top of a signed-in session, to pair one more box. */
  addingBox: boolean;
  startAddBox(): void;
  cancelAddBox(): Promise<void>;
  /** Forget this hub on this phone (secure store entries, best-effort sign-out on the hub). */
  disconnect(): Promise<void>;
  /** The hub refused the session: back to sign-in with the hub address kept. */
  expire(): Promise<void>;
  markForbidden(): void;
  /** Re-read /v1/me (after adding a passkey, for example). */
  refreshIdentity(): Promise<void>;
}

const Ctx = createContext<SessionCtx | null>(null);

/** Things to forget with the hub (device link, push registration); modules add theirs. */
const forgetHooks = new Set<(api: OneMindApi, hubUrl: string) => Promise<void>>();
export function onForgetHub(fn: (api: OneMindApi, hubUrl: string) => Promise<void>): () => void {
  forgetHooks.add(fn);
  return () => forgetHooks.delete(fn);
}

function defaultApi(c: Connection, tokens: TokenSource): OneMindApi {
  return new HttpApi({ tokens, baseUrl: c.hubUrl, passkeys: platformPasskeys() });
}

/** Abilities from §12.6 `/v1/me`. Unknown roles count as the least privileged (§12.6). */
export function abilitiesFromMe(me: Me): { canDecide: Ability; canRequest: Ability } {
  const caps = new Set(me.capabilities ?? []);
  const owner = me.principal.kind === 'person' && me.principal.role === 'owner';
  const canDecide: Ability = caps.has('can_approve') ? 'yes' : owner && caps.size === 0 ? 'unknown' : 'no';
  const requestScope = (me.token?.scopes ?? []).some((s) => s === 'actions:request' || s.startsWith('actions:request:'));
  const canRequest: Ability = caps.has('can_request') || requestScope || owner ? 'yes' : 'no';
  return { canDecide, canRequest };
}

export function buildSession(c: Connection, makeApi: (c: Connection, tokens: TokenSource) => OneMindApi = defaultApi, tokens?: TokenSource): Session {
  // Who you are and what you may do come from the hub (/v1/me, see enrich); until then the gateway decides.
  let label: string;
  try {
    label = new URL(c.hubUrl).host;
  } catch {
    label = c.hubUrl;
  }
  const t = tokens ?? { current: () => c.token };
  return { connection: c, api: makeApi(c, t), principal: undefined, me: undefined, features: Features.none(), canDecide: 'unknown', canRequest: 'unknown', label, remembered: true };
}

/** The key for a person's local app data; undefined (so: locked) when the hub gives no node id. */
export function localAccountKey(hubNodeId: string | undefined, p: Pick<Principal, 'kind' | 'id'>): string | undefined {
  return hubNodeId ? JSON.stringify([hubNodeId, p.kind, p.id]) : undefined;
}

/** Read features and identity from the hub. Never throws: a v0 hub simply has neither. */
async function enrich(s: Session): Promise<Session> {
  const features = await s.api.features().catch(() => Features.none());
  let me: Me | undefined;
  if (features.has(OP.me)) me = await s.api.me().catch(() => undefined);
  if (!me) return { ...s, features };
  const { kind, role, id } = me.principal;
  return { ...s, features, me, principal: { id, kind, role }, ...abilitiesFromMe(me) };
}

export function SessionProvider({ deps = {}, children }: { deps?: SessionDeps; children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [session, setSession] = useState<Session | null>(null);
  const [expiredHub, setExpiredHub] = useState<string>();
  const [boxes, setBoxes] = useState<BoxSummary[]>([]);
  const [addingBox, setAddingBox] = useState(false);
  const { makeApi = defaultApi, load = loadConnection, save = saveConnection, clear = clearConnection, renewWithDevice } = deps;
  const conn = useRef<Connection | null>(null);
  const live = useRef<Session | null>(null);
  const signingOut = useRef(false);
  // The start-up check for a moved box (#1719) runs before connect is defined in this render.
  const connectRef = useRef<((c: Connection) => Promise<void>) | null>(null);
  live.current = session;

  const refreshBoxes = useCallback(() => listBoxes().then(setBoxes, () => undefined), []);
  useEffect(() => {
    void refreshBoxes();
  }, [refreshBoxes, session?.connection.hubUrl]);
  /** Save the sign-in, and keep it in the list of boxes on this phone. */
  const persist = useCallback(
    async (c: Connection, label?: string) => {
      await save(c);
      await rememberBox(c, label).then(refreshBoxes, () => undefined);
    },
    [save, refreshBoxes],
  );

  /** Bearer for every request; renews a passkey session once when the hub says it expired. */
  const tokens = useMemo<TokenSource>(
    () => ({
      current: () => conn.current?.token,
      refresh: async () => {
        const c = conn.current;
        const s = live.current;
        if (!c || c.auth !== 'passkey' || !s || signingOut.current) return undefined;
        // Right after start the session may not know the hub's routes yet (enrich still running): ask now.
        const features = s.features.source === 'unknown' ? await s.api.features().catch(() => s.features) : s.features;
        let r: LoginResult | undefined;
        try {
          r = await renewWithDevice?.(s.api, features, c.hubUrl);
        } catch {
          r = undefined;
        }
        if (!r && c.refreshToken && features.has(OP.authRefresh)) r = await s.api.refreshSession(c.refreshToken).catch(() => undefined);
        if (!r || conn.current !== c || signingOut.current) return undefined;
        const next: LiveConnection = { ...c, token: r.access_token, expiresAt: r.expires_at, refreshToken: r.refresh_token ?? c.refreshToken };
        conn.current = next;
        await persist(next).catch(() => undefined);
        setSession((x) => (x ? { ...x, connection: next } : x));
        return next.token;
      },
    }),
    [renewWithDevice, persist],
  );

  const adopt = useCallback(
    (c: Connection) => {
      conn.current = c;
      return buildSession(c, makeApi, tokens);
    },
    [makeApi, tokens],
  );

  useEffect(() => {
    let alive = true;
    void load().then(async (c) => {
      await resumeLocalDatabases(c?.localAccount).catch(() => undefined);
      if (!alive) return;
      if (c) {
        void rememberBox(c).then(refreshBoxes, () => undefined);
        const s = adopt(c);
        setSession(s);
        // The box's LAN IP may have changed since pairing (#1719): find it at its other saved addresses (its own
        // .local name, then the mesh) and switch over, in the background so the app still shows at once.
        void (async () => {
          const rec = (await listBoxes()).find((b) => b.addresses.includes(c.hubUrl));
          const url = rec ? await movedHub(c.hubUrl, withRelay(rec.addresses, defaultTrust())) : undefined;
          if (url && alive && conn.current === c) await connectRef.current?.({ ...c, hubUrl: url });
        })().catch(() => undefined);
        // Away from home: learn the owner's relay (Remote access), a way in held to the box CA alone (boxes/relay.ts).
        void learnRelay(s.api.meshReach?.bind(s.api), defaultTrust()).catch(() => undefined);
        // Show the app at once; features and identity follow (an unreachable hub must not block the start).
        void enrich(s).then(async (e) => {
          // A sign-in saved before local data existed has no account key: derive it once the hub names the person.
          let localAccount = c.localAccount;
          if (!localAccount && e.principal) {
            const key = localAccountKey((await s.api.instance().catch(() => undefined))?.hub_node_id, e.principal);
            if (key && alive && conn.current === c) {
              const ok = await activateLocalDatabases(key).then(() => true, () => false);
              if (ok) {
                localAccount = key;
                const next = { ...conn.current, localAccount: key };
                conn.current = next;
                await persist(next).catch(() => undefined);
              }
            }
          }
          if (alive) setSession((cur) => (cur?.api === s.api ? { ...e, connection: { ...cur.connection, localAccount } } : cur));
        });
      }
      setReady(true);
    });
    return () => {
      alive = false;
    };
    // Load once at start; deps are stable for the app's lifetime.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const connect = useCallback(
    async (raw: Connection) => {
      const c: Connection = { ...raw, hubUrl: normalizeHubUrl(raw.hubUrl), token: raw.token.trim(), localAccount: undefined };
      const candidate = buildSession(c, makeApi);
      const instance = await candidate.api.instance(); // wrong tokens fail before changing the session
      const verified = await enrich(candidate);
      const key = verified.principal ? localAccountKey(instance.hub_node_id, verified.principal) : undefined;
      if (key) {
        c.localAccount = key;
        await activateLocalDatabases(key).catch(() => undefined);
      } else {
        await lockLocalDatabases().catch(() => undefined);
      }
      const s = adopt(c);
      let remembered = true;
      try {
        await persist(c, instance.name);
      } catch {
        // Secure store unavailable (e.g. an unsigned build without keychain entitlement).
        // Never fall back to plain storage; keep the session in memory only.
        remembered = false;
      }
      setExpiredHub(undefined);
      setAddingBox(false);
      setSession({ ...verified, api: s.api, connection: c, remembered });
      void learnRelay(s.api.meshReach?.bind(s.api), defaultTrust()).catch(() => undefined);
    },
    [adopt, makeApi, persist],
  );
  connectRef.current = connect;

  const disconnect = useCallback(async () => {
    signingOut.current = true;
    const before = conn.current;
    try {
      // The wipe records its intent on disk before closing or deleting anything.
      await wipeLocalDatabases().catch(() => undefined);
      const s = live.current;
      if (s) {
        for (const fn of forgetHooks) await fn(s.api, s.connection.hubUrl).catch(() => undefined);
        if (s.connection.auth === 'passkey') await s.api.logout().catch(() => undefined);
      }
    } finally {
      conn.current = null;
      try {
        // Forget the stored sign-in while the signed-in screen is still up, so a failure can be shown there
        // and Disconnect tried again (the stored sign-in would otherwise return on the next launch).
        await clear();
        if (before) await forgetBox(before.hubUrl).then(refreshBoxes, () => undefined);
      } catch (e) {
        conn.current = before;
        throw e;
      } finally {
        signingOut.current = false;
      }
      setExpiredHub(undefined);
      setSession(null);
    }
  }, [clear, refreshBoxes]);

  const switchBox = useCallback(
    async (id: string) => {
      const rec = await loadBox(id);
      if (!rec) throw new Error('This box is no longer saved on this phone. Add it again by scanning its code.');
      const [prevPin, prevDer] = [await loadPin(), await loadPinDer()];
      const restore = () => (prevPin && prevDer ? restorePin(prevPin, prevDer) : forgetPin()).catch(() => undefined);
      await pinBox(rec);
      const trust = defaultTrust();
      // The relay belongs to the box that named it; the next box names its own once signed in.
      trust.setRelay?.(null);
      try {
        const url = await pickAddress(withRelay(rec.addresses, trust));
        if (!url) throw new Error(`Could not reach ${rec.label}. Join its Wi-Fi, or turn on the mesh app (Tailscale) when you are away, then try again.`);
        let c: LiveConnection = { ...rec.connection, hubUrl: url };
        if (c.auth === 'passkey' && c.refreshToken) {
          const r = await makeApi(c, { current: () => c.token }).refreshSession(c.refreshToken).catch(() => undefined);
          if (r) c = { ...c, token: r.access_token, expiresAt: r.expires_at, refreshToken: r.refresh_token ?? c.refreshToken };
        }
        await connect(c);
      } catch (e) {
        await restore();
        throw e;
      }
    },
    [connect, makeApi],
  );

  const startAddBox = useCallback(() => setAddingBox(true), []);
  const cancelAddBox = useCallback(async () => {
    setAddingBox(false);
    // Pairing another box pins its CA; put the connected box's back.
    const here = live.current?.connection.hubUrl;
    const rec = here ? await loadBox((await listBoxes()).find((b) => b.hubUrl === here)?.id ?? '') : undefined;
    if (rec) await pinBox(rec).catch(() => undefined);
  }, []);

  const expire = useCallback(async () => {
    if (signingOut.current) return;
    const c = conn.current;
    conn.current = null;
    setExpiredHub(c?.hubUrl);
    setSession(null);
    await lockLocalDatabases().catch(() => undefined);
    await clear();
  }, [clear]);

  const markForbidden = useCallback(() => setSession((s) => (s ? { ...s, canDecide: 'no' } : s)), []);

  const refreshIdentity = useCallback(async () => {
    const s = live.current;
    if (!s) return;
    const e = await enrich(s);
    setSession((cur) => (cur?.api === s.api ? { ...e, connection: cur.connection, remembered: cur.remembered } : cur));
  }, []);

  const value = useMemo(
    () => ({ ready, session, expiredHub, connect, boxes, switchBox, addingBox, startAddBox, cancelAddBox, disconnect, expire, markForbidden, refreshIdentity }),
    [ready, session, expiredHub, connect, boxes, switchBox, addingBox, startAddBox, cancelAddBox, disconnect, expire, markForbidden, refreshIdentity],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): SessionCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error('useSession outside SessionProvider');
  return c;
}

export function useSignedIn(): Session & Pick<SessionCtx, 'disconnect' | 'markForbidden' | 'refreshIdentity'> {
  const c = useSession();
  if (!c.session) throw new Error('not signed in');
  return { ...c.session, disconnect: c.disconnect, markForbidden: c.markForbidden, refreshIdentity: c.refreshIdentity };
}
