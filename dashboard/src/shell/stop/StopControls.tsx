// SPDX-License-Identifier: Apache-2.0
import { createContext, useContext, useRef, useState, type ReactNode } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Dialog } from '@onemind/ui';
import { agentKillSwitch, isResumeVerificationCancelled, resumeCancelledMessage } from '../../data/agentStop';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import './stop.css';

export type Agent = components['schemas']['AgentView'];
export type Rule = { id: string; name: string; enabled?: boolean };

export type Change = { stop: boolean } & (
  { kind: 'all' } | { kind: 'agent' | 'rule'; id: string; name: string }
);

function changeKey(change: Change) {
  return change.kind === 'all' ? 'all' : `${change.kind}:${change.id}`;
}

function label(change: Change) {
  if (change.kind === 'all') return change.stop ? 'Stop AI agent requests' : 'Resume AI agents';
  return `${change.stop ? (change.kind === 'agent' ? 'Cancel' : 'Pause') : 'Resume'} ${change.name}`;
}

function description(change: Change) {
  if (change.kind === 'all') return change.stop
    ? 'The kill switch blocks AI agent requests and their approvals until you resume. Work already dispatched may continue.'
    : 'The box checks who you are before AI agents can request actions again. Physical actions still require a person’s approval.';
  if (change.kind === 'agent') return change.stop
    ? 'This cancels queued requests and revokes the agent’s credentials. Work already dispatched may continue.'
    : 'This allows the agent to request actions again. Revoked credentials stay revoked.';
  return change.stop
    ? 'This disables the rule and prevents new runs. Requests already filed keep their existing state.'
    : 'This enables the rule again if the hub has a recent successful dry run for this revision.';
}

const possibleRule = (value: unknown): Rule | undefined => {
  if (!value || typeof value !== 'object' || !('id' in value) || typeof value.id !== 'string'
    || !('name' in value) || typeof value.name !== 'string') return undefined;
  return { id: value.id, name: value.name, enabled: 'enabled' in value && typeof value.enabled === 'boolean' ? value.enabled : undefined };
};

/** Why the last change was not confirmed. `stopRefused`: every agent should have stopped and the box did not take it. */
type Failure = { message: string; stopRefused: boolean; resumeCancelled: boolean };

type Controls = ReturnType<typeof useLiveControls>;
const StopContext = createContext<Controls | null>(null);
export const useStopControls = () => useContext(StopContext);

function useLiveControls(active: boolean, owner: boolean, showing: boolean) {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const [tracked, setTracked] = useState<ReadonlySet<string>>(new Set());
  const [pending, setPending] = useState<string>();
  const [failed, setFailed] = useState<Failure>();
  const [confirm, setConfirm] = useState<Change>();
  const inFlight = useRef(false);
  const observeItems = active && owner && (showing || tracked.size > 0);
  const kill = usePoll(() => active ? agentKillSwitch(sdk, 'GET') : Promise.resolve(undefined), active ? 15_000 : 0);
  const agents = usePoll(async () => {
    if (!observeItems) return undefined;
    const rows = await viaSdk(() => sdk.call<Agent[]>({ method: 'GET', path: '/v1/agents' }));
    if (!Array.isArray(rows)) throw new Error('The hub returned an invalid agent list.');
    return rows.filter(row => row && typeof row.id === 'string');
  }, observeItems ? 15_000 : 0);
  const rules = usePoll(async () => {
    if (!observeItems) return undefined;
    const rows = await viaSdk(() => sdk.call<unknown>({ method: 'GET', path: '/v1/automation/rules' }));
    if (!Array.isArray(rows)) throw new Error('The hub returned an invalid rules list.');
    return rows.flatMap(row => possibleRule(row) ?? []);
  }, observeItems ? 15_000 : 0);

  async function apply(change: Change) {
    if (!active || !owner || inFlight.current) return;
    const key = changeKey(change);
    inFlight.current = true;
    setConfirm(undefined);
    setPending(key);
    setFailed(undefined);
    if (change.kind !== 'all') setTracked(previous => new Set(previous).add(key));

    const verify = (actual: boolean | undefined) => {
      if (actual !== change.stop) throw new Error('The hub did not confirm the requested state.');
    };
    let stopRefused = change.kind === 'all' && change.stop;
    try {
      if (change.kind === 'all') {
        verify((await agentKillSwitch(sdk, 'PUT', { on: change.stop })).on);
        stopRefused = false; // taken; if only the check below cannot be read, nobody may say the agents still run
        const readBack = await agentKillSwitch(sdk, 'GET');
        stopRefused = change.stop && !readBack.on;
        verify(readBack.on);
      } else if (change.kind === 'agent') {
        const path = `/v1/agents/${encodeURIComponent(change.id)}`;
        const acknowledged = await sdk.call<Agent>({ method: 'POST', path: `${path}/${change.stop ? 'cancel' : 'resume'}` });
        verify(acknowledged?.id === change.id ? acknowledged.cancelled : undefined);
        const readBack = await sdk.call<Agent>({ method: 'GET', path });
        verify(readBack?.id === change.id ? readBack.cancelled : undefined);
      } else {
        const path = `/v1/automation/rules/${encodeURIComponent(change.id)}`;
        const paused = (result: unknown) => {
          const rule = possibleRule(result);
          return rule?.id === change.id && rule.enabled !== undefined ? !rule.enabled : undefined;
        };
        verify(paused(await sdk.call<unknown>({ method: 'POST', path: `${path}/${change.stop ? 'disable' : 'enable'}` })));
        verify(paused(await sdk.call<unknown>({ method: 'GET', path })));
      }
    } catch (error) {
      const resumeCancelled = change.kind === 'all' && !change.stop && isResumeVerificationCancelled(error);
      setFailed({ stopRefused, resumeCancelled, message: error instanceof Error ? error.message : 'The hub did not confirm the change.' });
      if (stopRefused) { // the button works again at once, not after a read that may have to wait its turn
        setPending(undefined);
        inFlight.current = false;
        void kill.reload();
        return;
      }
    }
    await (change.kind === 'all' ? kill : change.kind === 'agent' ? agents : rules).reload();
    setPending(undefined);
    inFlight.current = false;
  }

  return { owner, kill, agents, rules, pending, failed, confirm, setConfirm, apply, tracked };
}

export function StopProvider({ active, owner, showing, children }: { active: boolean; owner: boolean; showing: boolean; children: ReactNode }) {
  const controls = useLiveControls(active, owner, showing);
  const { confirm, setConfirm, apply } = controls;
  return <StopContext.Provider value={active ? controls : null}>
    {children}
    <Dialog open={active && !!confirm} role="alertdialog" title={confirm ? `${label(confirm)}?` : 'Confirm Stop'} onClose={() => setConfirm(undefined)}
      description={confirm && description(confirm)} actions={<>
        <Button variant="ghost" onClick={() => setConfirm(undefined)}>Cancel</Button>
        {confirm && <Button variant={confirm.stop ? 'danger' : 'primary'} onClick={() => void apply(confirm)}>{label(confirm)}</Button>}
      </>} />
  </StopContext.Provider>;
}

export function StopNotice() {
  const state = useStopControls();
  if (!state) return null;
  const { kill, agents, rules, tracked, owner, pending, failed, setConfirm } = state;
  const global = !kill.error && kill.data?.on === true && pending !== 'all';
  const stopped = [
    ...(global ? ['AI agent requests blocked'] : []),
    ...(!agents.error ? (agents.data ?? []).filter(row => row.cancelled === true && tracked.has(`agent:${row.id}`) && pending !== `agent:${row.id}`)
      .map(row => `${row.id} cancelled`) : []),
    ...(!rules.error ? (rules.data ?? []).filter(row => row.enabled === false && tracked.has(`rule:${row.id}`) && pending !== `rule:${row.id}`)
      .map(row => `${row.name} paused`) : []),
  ];
  const resumeCancelled = failed?.resumeCancelled && !pending;
  const uncertain = Boolean((failed && !failed.resumeCancelled) || (kill.error && kill.data?.on) || (agents.error && tracked.size) || (rules.error && tracked.size));
  if (!stopped.length && !uncertain && !pending && !resumeCancelled) return null;
  return <aside className="stop-notice" data-confirmed={stopped.length > 0 || undefined} aria-label="Stop status">
    <span role="status">
      {stopped.length > 0 && <>Confirmed: {stopped.join(', ')}. </>}
      {pending && 'Waiting for confirmation. '}
      {resumeCancelled && <>{resumeCancelledMessage(kill.error ? undefined : kill.data?.on)} </>}
      {uncertain && 'A Stop state is unconfirmed.'}
    </span>
    <a href="/stop">Review</a>
    {global && owner && <Button size="sm" variant="secondary" disabled={!!pending} onClick={() => setConfirm({ kind: 'all', stop: false })}>Resume AI agents</Button>}
  </aside>;
}
