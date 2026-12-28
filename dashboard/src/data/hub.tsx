// SPDX-License-Identifier: Apache-2.0
// One poll of the hub shared by every screen: instance, nodes, apps and actions (contract §3).
// Screens read from here instead of fetching on their own, so Home, the Market, the bell and the
// palette always agree. Requests and decisions go through `request` and `decide`, which follow
// an action by polling `GET /v1/actions/{id}` until it ends (live install progress).
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { ApiError, type Action, type ActionType, type CatalogApp, type MachineActionType, type MachineParams, type Instance, type NodeRecord, type NodeStatus } from '../api/types';
import { approveWithStepUp, type ApproveOpts } from '../lib/approve';
import type { HubState } from '@onemind/ui';
import { usePoll, type Polled } from '../lib/hooks';
import { steadyNow, wallTime } from '../lib/steadyClock';
import { effectiveStatus, OFFLINE_AFTER_S, STALE_AFTER_S } from '../lib/time';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn, type DecideAbility } from '../session';
import { isActive } from './adapters';
import { CONNECT_MS, hubState, latest, PAUSE_MS, QUIET_MS, type Asked, type Watch } from './hubState';
import type { AppParams } from '../api/types';

/** How long an owner has to decide on a request (§11.3 and §12.1 use 24 h). */
export const REQUEST_TTL_MS = 24 * 60 * 60 * 1000;
/** Poll interval while an action is moving, and otherwise (heartbeats arrive every 10 s, §1). */
export const FOLLOW_MS = 2000;
export const POLL_MS = 10_000;

export type HubFreshness = 'live' | 'stale' | 'offline' | 'unknown';

export interface Hub {
  /** Hub clock (ms), ticking every second. */
  now: number;
  instance: Polled<Instance>;
  nodes: Polled<NodeRecord[]>;
  apps: Polled<CatalogApp[]>;
  actions: Polled<Action[]>;
  /** The actions list with followed actions merged in (newest answer per id). */
  actionList: Action[];
  /** Node status aged on the hub clock: never shown as live after the answer gets old. */
  nodeStatus: (n: NodeRecord) => NodeStatus;
  /** How the hub is (data/hubState.ts): the one answer every Home and "Installed" use. */
  state: HubState;
  /** The first second of connecting, in which nobody says anything about it. */
  quiet: boolean;
  /**
   * Set just after a pause (a laptop that slept, a page that was in the background): the hub time of the last
   * answer before it. What was on the screen keeps showing as it was then until each list has a new answer.
   */
  heldAt: number | undefined;
  /** When this list's own answer came, on the hub clock (ISO); undefined before the first. */
  timeOf: (list: Pick<Polled<unknown>, 'fetchedAt'>) => string | undefined;
  /** How fresh the hub's answers are, from the oldest of the polls. */
  freshness: HubFreshness;
  /** Age (s) of the oldest answer, undefined before the first. */
  ageS: number | undefined;
  /** When the oldest list on the screen was fetched, on the hub clock (ISO); undefined while there is none. */
  asOf: string | undefined;
  appName: (id: string) => string;
  canDecide: DecideAbility;
  canRequest: DecideAbility;
  /** Ids of actions with a decision in flight. */
  busy: ReadonlySet<string>;
  request: (type: ActionType, appId: string, extra?: Omit<AppParams, 'app_id'>, planSha?: string, input?: 'voice') => Promise<Action>;
  /** MACH-01: files a machine.* request (it waits in Approvals; nothing runs before an owner approves). */
  requestMachine: (type: MachineActionType, params: MachineParams) => Promise<Action>;
  decide: (id: string, how: 'approve' | 'deny', opts?: ApproveOpts) => Promise<Action>;
  reloadAll: () => void;
}

const Ctx = createContext<Hub | null>(null);

export function useHub(): Hub {
  const h = useContext(Ctx);
  if (!h) throw new Error('useHub outside HubProvider');
  return h;
}

function newest(a: Action, b: Action): Action {
  const ta = Date.parse(a.updated_at ?? '') || 0;
  const tb = Date.parse(b.updated_at ?? '') || 0;
  return tb > ta ? b : a;
}

/**
 * The page's clock, which also notices a pause: the last answer is then old because nobody asked, so the page
 * asks again before it says anything about the hub. `news` is the last answer or failure, `heard` the last answer.
 * The unlock of the box's own screen ends a pause too: while it was locked the hub refused every list.
 * All of it on the steady clock, so a computer whose clock is set back raises no alarm.
 */
function useWatch(last: { current: { news?: number; heard?: number } }, locked: boolean): Watch & { held?: number } {
  const [watch, setWatch] = useState<Watch & { held?: number }>(() => ({ now: steadyNow(), since: steadyNow(), woke: false }));
  const ticked = useRef(watch.now);
  const woken = useRef(0);
  useEffect(() => {
    const wake = (t: number) => {
      if (t - woken.current < 1000) return; // the clock and the page can both report the same wake-up
      woken.current = t;
      setWatch({ now: t, since: t, woke: true, held: last.current.heard });
    };
    const id = window.setInterval(() => {
      const t = steadyNow();
      const slept = t - ticked.current > PAUSE_MS;
      ticked.current = t;
      if (slept && document.visibilityState !== 'hidden') wake(t);
      else setWatch((w) => ({ ...w, now: t }));
    }, 1000);
    const shown = () => {
      const t = steadyNow();
      if (document.visibilityState === 'hidden' || t - (last.current.news ?? t) <= POLL_MS + PAUSE_MS) return;
      ticked.current = t;
      wake(t);
    };
    document.addEventListener('visibilitychange', shown);
    return () => {
      window.clearInterval(id);
      document.removeEventListener('visibilitychange', shown);
    };
  }, [last]);
  const [wasLocked, setWasLocked] = useState(locked);
  if (wasLocked !== locked) {
    setWasLocked(locked);
    if (!locked) setWatch({ now: steadyNow(), since: steadyNow(), woke: true, held: last.current.heard });
  }
  return watch;
}

export function HubProvider({ children }: { children: ReactNode }) {
  const { api, canDecide, canRequest, markForbidden, waiting } = useSignedIn();
  const last = useRef<{ news?: number; heard?: number }>({});
  const watch = useWatch(last, waiting === 'screen_locked');
  const browserNow = wallTime(watch.now);
  const [followed, setFollowed] = useState<Record<string, Action>>({});
  const [busy, setBusy] = useState<ReadonlySet<string>>(new Set());
  // One idempotency key per (type, app) until the hub gives a definite answer (§3): a retry after
  // a lost response returns the same action instead of creating a second one.
  const keys = useRef(new Map<string, { key: string; expiresAt: string }>());

  const instance = usePoll(() => api.instance(), 60_000);
  const nodes = usePoll(() => api.nodes(), POLL_MS);
  const following = Object.values(followed).some(isActive);
  const actions = usePoll(() => api.actions(), following ? FOLLOW_MS : POLL_MS);
  const apps = usePoll(() => api.apps(), following ? FOLLOW_MS : POLL_MS * 3);

  // Follow each moving action by id until it ends (the list poll may be slower or paginated later).
  useEffect(() => {
    const ids = Object.values(followed).filter(isActive).map((a) => a.id);
    if (ids.length === 0) return;
    const t = window.setInterval(() => {
      for (const id of ids)
        api.action(id).then(
          (a) => setFollowed((f) => ({ ...f, [id]: f[id] ? newest(f[id]!, a) : a })),
          () => undefined,
        );
    }, FOLLOW_MS);
    return () => window.clearInterval(t);
  }, [api, followed]);

  const actionList = useMemo(() => {
    const byId = new Map((actions.data ?? []).map((a) => [a.id, a]));
    for (const f of Object.values(followed)) byId.set(f.id, byId.has(f.id) ? newest(byId.get(f.id)!, f) : f);
    return [...byId.values()].sort((x, y) => Date.parse(y.created_at ?? '') - Date.parse(x.created_at ?? ''));
  }, [actions.data, followed]);

  const offset = api.hubOffsetMs() ?? 0;
  const now = browserNow + offset;
  // A poll the hub answered with "not for your role" has still been answered: it must not hold the
  // connection pill on "connecting" for a child, teen or guest (who may not read every list).
  const refused = (p: Polled<unknown>) => p.data === undefined && p.error?.code === 'permission_denied';
  const answered = [nodes, apps, actions].filter((p) => !refused(p));
  const fetched = answered.map((p) => p.fetchedAt);
  const oldest = fetched.length === 0 || fetched.some((f) => f === undefined) ? undefined : Math.min(...(fetched as number[]));
  const ageS = oldest === undefined ? undefined : Math.max(0, Math.floor((browserNow - oldest) / 1000));
  const asked: Asked[] = [{ ...nodes.asked, everyMs: POLL_MS }, { ...apps.asked, everyMs: POLL_MS * 3 }, { ...actions.asked, everyMs: POLL_MS }];
  const heard = latest(asked.map((l) => l.answeredAt));
  last.current = { heard, news: latest([heard, ...asked.map((l) => l.missedAt)]) };
  // A request that broke off while the machine slept can report before the clock ticks again: still a pause.
  const waking = steadyNow() - watch.now > PAUSE_MS;
  const state = waking ? 'connecting' : hubState(watch, asked);
  const connectingFor = waking ? 0 : watch.now - watch.since;
  const carried = watch.woke && connectingFor < CONNECT_MS
    && asked.some((l) => l.fetchedAt !== undefined && Math.max(l.answeredAt ?? 0, l.missedAt ?? 0) < watch.since);
  const held = waking ? heard : state === 'connecting' || carried ? watch.held : undefined;
  const shown = asked.flatMap((l) => (l.fetchedAt === undefined ? [] : [l.fetchedAt]));
  const timeOf = useCallback((list: Pick<Polled<unknown>, 'fetchedAt'>) => (list.fetchedAt === undefined ? undefined : new Date(list.fetchedAt + offset).toISOString()), [offset]);
  const freshness: HubFreshness = ageS === undefined ? 'unknown' : ageS >= OFFLINE_AFTER_S ? 'offline' : ageS >= STALE_AFTER_S ? 'stale' : 'live';

  const names = useMemo(() => new Map((apps.data ?? []).map((a) => [a.id, a.name || a.id])), [apps.data]);
  const appName = useCallback((id: string) => names.get(id) ?? id, [names]);
  const nodeFetched = nodes.fetchedAt;
  const nodeStatus = useCallback(
    (n: NodeRecord) => effectiveStatus(n.status, n.last_seen, browserNow, { fetchedAt: nodeFetched, hubOffsetMs: api.hubOffsetMs() }),
    [browserNow, nodeFetched, api],
  );

  const { reload: reloadActions } = actions;
  const { reload: reloadApps } = apps;
  const file = useCallback(
    async (type: ActionType | MachineActionType, params: AppParams | MachineParams, planSha?: string, input?: 'voice') => {
      const slot = JSON.stringify([type, params, planSha]);
      let k = keys.current.get(slot);
      if (!k) {
        k = { key: uuidv4(), expiresAt: new Date(Date.now() + offset + REQUEST_TTL_MS).toISOString() };
        keys.current.set(slot, k);
      }
      try {
        const a = await api.createAction({ type, params, ...(planSha ? { plan_sha256: planSha } : {}), ...(input ? { input } : {}), idempotency_key: k.key, expires_at: k.expiresAt });
        keys.current.delete(slot);
        setFollowed((f) => ({ ...f, [a.id]: a }));
        void reloadActions();
        return a;
      } catch (e) {
        // Keep the key only when the outcome is unknown (network error or 5xx).
        if (!(e instanceof ApiError) || (e.status >= 400 && e.status < 500)) keys.current.delete(slot);
        throw e;
      }
    },
    [api, offset, reloadActions],
  );
  const request = useCallback(
    (type: ActionType, appId: string, extra: Omit<AppParams, 'app_id'> = {}, planSha?: string, input?: 'voice') => file(type, { ...extra, app_id: appId }, planSha, input),
    [file],
  );
  const requestMachine = useCallback((type: MachineActionType, params: MachineParams) => file(type, params), [file]);

  const decide = useCallback(
    async (id: string, how: 'approve' | 'deny', opts?: ApproveOpts) => {
      setBusy((b) => new Set(b).add(id));
      try {
        const a = how === 'approve' ? await approveWithStepUp(api, actionList.find((x) => x.id === id) ?? { id }, opts) : await api.deny(id);
        setFollowed((f) => ({ ...f, [a.id]: a }));
        void reloadActions();
        void reloadApps();
        return a;
      } catch (e) {
        if (e instanceof ApiError && e.code === 'permission_denied') markForbidden();
        void reloadActions();
        throw e;
      } finally {
        setBusy((b) => {
          const n = new Set(b);
          n.delete(id);
          return n;
        });
      }
    },
    [api, actionList, reloadActions, reloadApps, markForbidden],
  );

  // When a followed action ends, refresh the catalog once so "installed" shows at once.
  const ended = Object.values(followed).filter((a) => !isActive(a)).map((a) => a.id).join(',');
  useEffect(() => {
    if (ended) void reloadApps();
  }, [ended, reloadApps]);

  const reloadAll = useCallback(() => {
    void instance.reload();
    void nodes.reload();
    void apps.reload();
    void actions.reload();
  }, [instance, nodes, apps, actions]);

  // After a pause the page asks at once instead of waiting for the next poll.
  const reload = useRef(reloadAll);
  reload.current = reloadAll;
  useEffect(() => {
    if (watch.woke) reload.current();
  }, [watch.woke, watch.since]);

  const value: Hub = {
    now,
    state,
    quiet: state === 'connecting' && connectingFor < QUIET_MS,
    heldAt: held === undefined ? undefined : wallTime(held) + offset,
    timeOf,
    instance,
    nodes,
    apps,
    actions,
    actionList,
    nodeStatus,
    freshness,
    ageS,
    asOf: shown.length ? new Date(wallTime(Math.min(...shown)) + offset).toISOString() : undefined,
    appName,
    canDecide,
    canRequest,
    busy,
    request,
    requestMachine,
    decide,
    reloadAll,
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** What an action is about: the app's name, else the machine's name. */
export function subjectOf(hub: Pick<Hub, 'appName'>, a: Pick<Action, 'params'>): string {
  const { app_id: appId, name } = a.params;
  return typeof appId === 'string' ? hub.appName(appId) : typeof name === 'string' ? name : '';
}

/** Plain words for an ApiError, for toasts. */
export function errorText(e: unknown): { code: string; message: string } {
  if (e instanceof ApiError) {
    if (e.code === 'permission_denied') return { code: e.code, message: 'Your account is not allowed to do this. Only the owner approves; owners and agents request.' };
    if (e.code === 'stale_precondition') return { code: e.code, message: `The hub refused: ${e.message}` };
    if (e.code === 'network') return { code: e.code, message: 'The hub did not answer. Nothing was changed; try again.' };
    return { code: e.code, message: e.message };
  }
  return { code: 'unknown', message: e instanceof Error ? e.message : String(e) };
}
