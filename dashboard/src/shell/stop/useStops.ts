// SPDX-License-Identifier: Apache-2.0
// What the STOP panel can stop, what the hub says about each of them, and the calls. The same calls as the Stop page:
// the agent kill switch, the motion lockout, and a scoped Stop (/v1/stop) for the rest and for every stop with a time.
import { useRef, useState } from 'react';
import { uuid4, type components } from '@onemind/sdk';
import { agentKillSwitch } from '../../data/agentStop';
import { formatDate } from '../../i18n';
import { sessionLapsed, useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { keyErrorText } from '../../lib/keyErrors';
import { useSignedIn } from '../../session';
import type { useStopControls } from './StopControls';
import { namedLabel, namedScope, type NamedId } from './namedStops';

type StopView = components['schemas']['StopView'];
type Scope = components['schemas']['StopRequest']['scope'];
type Lockout = components['schemas']['MotionLockoutState'];
export type Duration = components['schemas']['StopRequest']['duration'];

/** In the order they are sent. Sessions, tokens and the network are not here: Resume does not bring them back, or the
 *  person could shut themselves out. They stay on the Stop page, with a question first. */
export const PARTS = [
  { id: 'agents', name: 'AI agents', what: 'They can ask for nothing. Work already sent out may continue.' },
  { id: 'physical', name: 'Things that move', what: 'No new command. A movement already sent out may continue.' },
  { id: 'actions', name: 'Waiting requests', what: 'Nothing that waits for a yes can go ahead.' },
  { id: 'machines', name: 'Virtual machines', what: 'They are paused where they are.' },
  { id: 'apps', name: 'Apps', what: 'All installed apps are switched off.' },
] as const;
type PartId = (typeof PARTS)[number]['id'];
export type TargetId = PartId | `agent:${string}` | NamedId;
/** As the panel lists them. */
export const SHOWN = (['agents', 'apps', 'machines', 'physical', 'actions'] as const).map(id => PARTS.find(part => part.id === id)!);
export const agentOf = (id: TargetId) => id.startsWith('agent:') ? id.slice('agent:'.length) : undefined;
export function nameOf(id: TargetId) {
  const named = namedScope(id);
  return named ? namedLabel(named.kind, named.id) : agentOf(id)?.replace(/^agent:/, '') ?? PARTS.find(part => part.id === id)!.name;
}
/** The time of a stop ends these holds; what was switched off stays off until somebody resumes it. */
export const STAYS_OFF: readonly TargetId[] = ['apps', 'machines'];

const scopeOf = (id: TargetId): Scope => {
  const agent = agentOf(id);
  return namedScope(id) ?? (agent !== undefined ? { kind: 'started_by', id: agent } : { kind: 'category', id });
};
const isScope = (stop: StopView, scope: Scope) => stop.scope.kind === scope.kind && (stop.scope.id ?? null) === (scope.id ?? null);

export type State = 'free' | 'waiting' | 'stopped' | 'part' | 'unknown' | 'failed';
export interface Status { state: State; text: string; resume?: boolean; again?: boolean; problem?: string }

const list = (names: string[]) => names.length > 4 ? `${names.slice(0, 3).join(', ')} and ${names.length - 3} more` : names.join(', ');
const until = (stop: StopView) => !stop.expires_at ? ''
  : Date.parse(stop.expires_at) > Date.now() ? ` until ${formatDate(stop.expires_at, { timeStyle: 'short' })}` : '. The time is over, but it is still off: press Resume';

/** What the hub itself confirmed for one scoped Stop, target by target. */
export function judge(stop: StopView): Status {
  const open = stop.targets.filter(target => target.status !== 'confirmed');
  // A request that had already gone out cannot be called back. That is no failure of the stop, but it is said.
  const out = open.filter(target => target.kind === 'action').length;
  const tail = out ? ` ${out === 1 ? '1 request' : `${out} requests`} already sent out may still finish.` : '';
  const parts = stop.targets.filter(target => target.kind !== 'action');
  const failed = open.filter(target => target.kind !== 'action');
  if (!failed.length) return { state: 'stopped', text: `Stopped${until(stop)}, confirmed by the hub.${tail}` };
  if (parts.some(target => target.kind === 'agent' && target.status === 'confirmed') && failed.every(target => target.kind === 'nats')) return { state: 'part', text: `The hub refuses them${until(stop)}. Not confirmed: that their connections are closed.${tail}` };
  if (stop.scope.id === 'physical') return { state: 'part', text: `The hub holds new commands${until(stop)}. Not confirmed: ${list(failed.map(target => target.id === 'all' ? 'what already moves' : target.id))}.${tail}` };
  return { state: 'part', text: `${parts.length - failed.length} of ${parts.length} stopped${until(stop)}. Not confirmed: ${list(failed.map(target => target.id))}.${tail}` };
}

/** The hub's sentence without the code in front of it. */
const plain = (text: string) => text.replace(/^(HTTP \d+ )?[a-z_]+: /, '');

interface Failure { text: string; duration: Duration; resume?: boolean; /** The hub never answered: the same key again cannot stop it twice. */ key?: string }

export function useStops({ kill, owner }: Pick<NonNullable<ReturnType<typeof useStopControls>>, 'kill' | 'owner'>) {
  const { token, signOut } = useSignedIn();
  const sdk = useGateway(token);
  const scoped = usePoll(async () => {
    if (!owner) return undefined;
    const rows = await viaSdk(() => sdk.call<StopView[]>({ method: 'GET', path: '/v1/stop' }));
    if (!Array.isArray(rows)) throw new Error('The hub returned an invalid Stop list.');
    return rows.filter(row => row?.active && row.scope && Array.isArray(row.targets));
  }, owner ? 30_000 : 0);
  const readLock = async () => {
    const state = await viaSdk(() => sdk.call<Lockout>({ method: 'GET', path: '/v1/physical/lockout' }));
    if (typeof state?.locked !== 'boolean') throw new Error('The hub returned an invalid motion lockout.');
    return state;
  };
  const lock = usePoll(async () => owner ? readLock() : undefined, owner ? 30_000 : 0);
  const [waiting, setWaiting] = useState<ReadonlySet<TargetId>>(new Set());
  const [failures, setFailures] = useState<Partial<Record<TargetId, Failure>>>({});
  /** The hub took the switch but could not confirm that the agents' connections are closed. Only its answer says so. */
  const [lineOpen, setLineOpen] = useState(false);
  const [other, setOther] = useState<string>();
  const inFlight = useRef(new Set<TargetId>());

  const holds = (id: TargetId) => (scoped.data ?? []).filter(stop => isScope(stop, scopeOf(id)));
  const everything = (scoped.data ?? []).filter(stop => stop.scope.kind === 'everything');
  /** A stop of everything holds agents, requests and what moves; apps and machines only when it is more than a pause. */
  const inEverything = (id: TargetId) => everything.some(stop => !(STAYS_OFF.includes(id) || namedScope(id)) || stop.level !== 'pause');

  function held(id: TargetId): Status | undefined {
    const switched = id === 'agents' ? !kill.error && kill.data?.on : id === 'physical' && !lock.error && lock.data?.locked;
    if (switched) return id === 'physical' ? { state: 'stopped', text: 'Locked, confirmed by the hub.', resume: true }
      : lineOpen ? { state: 'part', text: 'The hub refuses them. Not confirmed: that their connections are closed.', resume: true, again: true }
      : { state: 'stopped', text: 'Stopped, confirmed by the hub.', resume: true };
    if (scoped.error) return undefined;
    const [newest] = holds(id).sort((a, b) => b.created_at.localeCompare(a.created_at));
    if (newest) { const said = judge(newest); return { ...said, resume: true, again: said.state === 'part' }; }
    if (inEverything(id)) return { state: 'stopped', text: 'Held by the stop of everything.' };
    if (agentOf(id) !== undefined && held('agents')) return { state: 'stopped', text: 'Stopped with all AI agents.' };
    const named = namedScope(id);
    if (named && held(named.kind === 'app' ? 'apps' : 'machines')) {
      return { state: 'stopped', text: 'Covered by the category Stop.' };
    }
    return undefined;
  }
  function status(id: TargetId): Status {
    if (waiting.has(id)) return { state: 'waiting', text: 'Waiting for the hub…' };
    const now = held(id), failure = failures[id];
    if (now) return failure?.resume ? { ...now, problem: `Not resumed: ${failure.text}` } : now;
    const own = id === 'physical' ? lock : kill;
    // Only the owner may read the scoped stops and the lockout; the switch for all agents everyone may.
    const unread = (['agents', 'physical'].includes(id) && (own.error || !own.data)) || (owner && (scoped.error || !scoped.data));
    if (failure && !failure.resume) return { state: 'failed', again: true, text: `${failure.key || unread ? 'Not confirmed' : 'Not stopped'}: ${failure.text}` };
    if (unread) return { state: 'unknown', text: 'Not confirmed: the hub does not say.' };
    return { state: 'free', text: id === 'agents' ? 'Allowed to work' : id === 'physical' ? 'Allowed' : 'Not stopped' };
  }

  const reload = (id: TargetId) => Promise.all([scoped.reload(), ...(id === 'agents' ? [kill.reload()] : id === 'physical' ? [lock.reload()] : [])]);
  const settle = (id: TargetId, failure?: Failure) => {
    inFlight.current.delete(id);
    setWaiting(previous => new Set([...previous].filter(other => other !== id)));
    setFailures(previous => ({ ...previous, [id]: failure }));
  };
  const start = (ids: readonly TargetId[]) => {
    const fresh = ids.filter(id => !inFlight.current.has(id));
    fresh.forEach(id => inFlight.current.add(id));
    setWaiting(new Set(inFlight.current));
    return fresh;
  };

  async function send(id: TargetId, duration: Duration, key: string) {
    if (duration === 'until_resumed' && id === 'agents') {
      const answer = await agentKillSwitch(sdk, 'PUT', { on: true });
      // Read back, as the Stop page does. A read that fails does not undo what the hub has just confirmed.
      const after = await agentKillSwitch(sdk, 'GET').catch(() => answer);
      if (!answer.on || !after.on) throw new Error('the hub did not take the stop.');
      setLineOpen(answer.broker_cutoff_confirmed === false);
    } else if (duration === 'until_resumed' && id === 'physical') {
      const answer = await viaSdk(() => sdk.call<Lockout>({ method: 'PUT', path: '/v1/physical/lockout', body: { locked: true } }));
      const after = await readLock().catch(() => answer);
      if (!answer?.locked || !after.locked) throw new Error('the hub did not take the lock.');
    } else {
      // Switching off every app and reading each one back takes the hub a while.
      const answer = await viaSdk(() => sdk.call<StopView>({
        method: 'POST', path: '/v1/stop', timeoutMs: 60_000, headers: { 'Idempotency-Key': key }, body: { scope: scopeOf(id), level: 'pause', duration },
      }));
      if (!answer?.active) throw new Error('the hub did not take the stop.');
      if (namedScope(id) && (!answer.scope || !isScope(answer, scopeOf(id)))) throw new Error('the hub did not confirm the requested target.');
    }
  }
  /** Each part by itself and all at once: a slow or failing one never holds up the others. A part that waits is not sent again. */
  function stop(ids: readonly TargetId[], duration: Duration) {
    if (!owner) return;
    for (const id of start(PARTS.map(part => part.id as TargetId).filter(part => ids.includes(part))
      .concat(ids.filter(one => agentOf(one) !== undefined || namedScope(one))))) {
      const before = failures[id];
      const key = (before?.duration === duration && before.key) || uuid4();
      void (async () => {
        let failure: Failure | undefined;
        try { await send(id, duration, key); }
        catch (error) {
          if (sessionLapsed(error)) signOut();
          const silent = !!error && typeof error === 'object' && 'status' in error && error.status === 0;
          failure = { duration, text: silent ? 'the hub did not answer.' : plain(error instanceof Error ? error.message : String(error)), key: silent ? key : undefined };
        }
        await reload(id);
        settle(id, failure);
      })();
    }
  }
  const again = (id: TargetId) => stop([id], failures[id]?.duration ?? (id === 'agents' && kill.data?.on ? undefined : holds(id)[0]?.duration) ?? 'until_resumed');

  /** Lifts every stop of these. The hub checks who asks, and shows its own step for that, so they go one after another. */
  async function resume(ids: readonly TargetId[], others: readonly StopView[] = []) {
    if (!owner) return;
    const release = async (one: StopView) => {
      const answer = await viaSdk(() => sdk.call<StopView>({ method: 'DELETE', path: `/v1/stop/${encodeURIComponent(one.id)}`, timeoutMs: 60_000, headers: { 'Idempotency-Key': uuid4() } }));
      if ((one.scope.kind === 'app' || one.scope.kind === 'machine') && (answer?.id !== one.id || answer.active !== false)) {
        throw new Error('the hub did not confirm the requested resume.');
      }
    };
    for (const one of others) {
      try { await release(one); setOther(undefined); }
      catch (error) { if (sessionLapsed(error)) signOut(); setOther(`Not resumed: ${plain(keyErrorText(error))}`); }
      await scoped.reload();
    }
    for (const id of start(ids)) {
      let failure: Failure | undefined;
      try {
        if (id === 'agents' && kill.data?.on) { if ((await agentKillSwitch(sdk, 'PUT', { on: false })).on) throw new Error('the hub did not confirm it.'); setLineOpen(false); }
        if (id === 'physical' && lock.data?.locked) {
          const answer = await viaSdk(() => sdk.call<Lockout>({ method: 'PUT', path: '/v1/physical/lockout', body: { locked: false } }));
          if (answer?.locked !== false) throw new Error('the hub did not confirm it.');
        }
        for (const one of holds(id)) await release(one);
      } catch (error) {
        if (sessionLapsed(error)) signOut();
        failure = { duration: 'until_resumed', resume: true, text: plain(keyErrorText(error)) };
      }
      await reload(id);
      settle(id, failure);
    }
  }

  /** Named rows that are stopped, wait for the hub, or were not stopped. */
  const exactIds = [...new Set([
    ...(scoped.data ?? []).flatMap((one): TargetId[] => {
      const { kind, id } = one.scope;
      if (!id) return [];
      if (kind === 'started_by') return [`agent:${id}`];
      return kind === 'app' || kind === 'machine' ? [`${kind}:${id}`] : [];
    }),
    ...waiting, ...(Object.keys(failures) as TargetId[]).filter(id => failures[id]),
  ])].filter(id => agentOf(id) !== undefined || namedScope(id));
  const agentIds = exactIds.filter(id => agentOf(id) !== undefined);
  const namedIds = exactIds.filter(id => namedScope(id));
  /** Stops from the Stop page that are no row of the panel. */
  const elsewhere = (scoped.data ?? []).filter(one => !(['started_by', 'app', 'machine'].includes(one.scope.kind)
    || PARTS.some(part => isScope(one, scopeOf(part.id)))));
  return { owner, status, stop, again, resume, waiting, agentIds, namedIds, elsewhere, elsewhereProblem: other, scopedKnown: !!scoped.data && !scoped.error };
}
export type Stops = ReturnType<typeof useStops>;
