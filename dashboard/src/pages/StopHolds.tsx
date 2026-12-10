// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { uuid4, type components } from '@onemind/sdk';
import { Button, Card, Dialog, StatusPill } from '@onemind/ui';
import { formatDate } from '../i18n';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';

type StopView = components['schemas']['StopView'];
type StopRequest = components['schemas']['StopRequest'];
type Level = StopRequest['level'];
type Duration = StopRequest['duration'];

// "everything", or one of the categories the hub accepts for a scoped Stop (routers/stop.py).
const SCOPES = {
  everything: 'Everything',
  agents: 'AI agents',
  actions: 'Requested actions',
  apps: 'Apps',
  machines: 'Machines',
  sessions: 'Other sessions',
  tokens: 'Agent and plugin tokens',
  network: 'Network',
  physical: 'Physical actions',
} as const;
type ScopeChoice = keyof typeof SCOPES;
const LEVELS: Record<Level, string> = { pause: 'Pause', freeze: 'Freeze', safe_state: 'Safe state' };
const DURATIONS: Record<Duration, string> = { '15m': '15 minutes', '1h': '1 hour', until_resumed: 'Until resumed' };

type Pending = { key: string } & ({ kind: 'apply'; request: StopRequest; choice: ScopeChoice } | { kind: 'release'; stop: StopView });

function scopeLabel(scope: StopView['scope']) {
  if (scope.kind === 'everything') return SCOPES.everything;
  if (scope.kind === 'category' && scope.id && scope.id in SCOPES) return SCOPES[scope.id as ScopeChoice];
  return `${scope.kind.replace('_', ' ')} ${scope.id ?? ''}`.trim();
}

function consequence(choice: ScopeChoice, level: Level) {
  const strict = level !== 'pause';
  if (choice === 'sessions') return 'This signs out every other session. Resume does not sign them back in.';
  if (choice === 'tokens') return 'This revokes agent and plugin tokens. Resume does not restore them.';
  if (choice === 'apps') return 'This stops the installed apps until you resume.';
  if (choice === 'machines') return 'This pauses the machines until you resume.';
  if (choice === 'everything' && strict) {
    return 'This blocks AI agents, denies waiting approvals, signs out other sessions, revokes agent and plugin tokens, stops apps and pauses machines. Resume does not restore sessions or tokens.';
  }
  if (choice === 'everything') return 'This blocks AI agents and holds waiting approvals until you resume.';
  return strict ? 'This denies matching approvals that are waiting and holds new ones.' : 'This holds matching approvals at the hub.';
}

/** The owner's scoped software Stops: apply one, see what the hub confirmed, release it (C9). */
export function StopHolds() {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const stops = usePoll(async () => {
    const rows = await viaSdk(() => sdk.call<StopView[]>({ method: 'GET', path: '/v1/stop' }));
    if (!Array.isArray(rows)) throw new Error('The hub returned an invalid Stop list.');
    return rows;
  }, 15_000);
  const [choice, setChoice] = useState<ScopeChoice>('everything');
  const [level, setLevel] = useState<Level>('pause');
  const [duration, setDuration] = useState<Duration>('until_resumed');
  const [pending, setPending] = useState<Pending>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string>();
  const active = (stops.data ?? []).filter(stop => stop.active);

  function ask() {
    const scope = choice === 'everything' ? { kind: 'everything' as const } : { kind: 'category' as const, id: choice };
    // One key per confirmation: a retry of this request can never apply a second Stop.
    setPending({ kind: 'apply', key: uuid4(), choice, request: { scope, level, duration } });
  }

  async function run(change: Pending) {
    setPending(undefined);
    setBusy(true);
    setFailed(undefined);
    const headers = { 'Idempotency-Key': change.key };
    try {
      if (change.kind === 'apply') {
        await viaSdk(() => sdk.call<StopView>({ method: 'POST', path: '/v1/stop', body: change.request, headers }));
      } else {
        // The hub asks the owner to verify their identity before it releases a Stop; the SDK shows that step.
        await viaSdk(() => sdk.call<StopView>({ method: 'DELETE', path: `/v1/stop/${encodeURIComponent(change.stop.id)}`, headers }));
      }
    } catch (error) {
      setFailed(error instanceof Error ? error.message : 'The hub did not confirm the change.');
    } finally {
      await stops.reload();
      setBusy(false);
    }
  }

  return <Card title="Scoped Stop">
    <p>Hold one part of the hub, or everything. The hub lists each target and whether it confirmed the stop.</p>
    {!stops.error && stops.data && <div className="stop-filters">
      <label>Stop scope <select value={choice} onChange={event => setChoice(event.currentTarget.value as ScopeChoice)}>
        {Object.entries(SCOPES).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
      <label>Stop level <select value={level} onChange={event => setLevel(event.currentTarget.value as Level)}>
        {Object.entries(LEVELS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
      <label>Hold for <select value={duration} onChange={event => setDuration(event.currentTarget.value as Duration)}>
        {Object.entries(DURATIONS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
      <Button variant="danger" size="sm" disabled={busy} onClick={ask}>Apply Stop</Button>
    </div>}
    {busy && <p role="status">Waiting for hub confirmation…</p>}
    {failed && <p role="alert">Stop change unconfirmed. {failed}</p>}
    {stops.error ? <p role="status">Hub state unconfirmed for scoped Stops.</p>
      : !stops.data ? <p>Checking the hub…</p>
      : active.length === 0 ? <p>No scoped Stop is active.</p>
      : <ul className="stop-rows">{active.map(stop => {
        const confirmed = stop.targets.filter(target => target.status === 'confirmed').length;
        const name = `${scopeLabel(stop.scope)} · ${LEVELS[stop.level] ?? stop.level}`;
        return <li key={stop.id}>
          <strong>{name}</strong>
          <StatusPill dot={false} tone={confirmed === stop.targets.length ? 'bad' : 'neutral'}
            label={`${confirmed} of ${stop.targets.length} confirmed`} />
          <span className="om-hint">{stop.expires_at ? `Until ${formatDate(stop.expires_at, { timeStyle: 'short' })}` : 'Until resumed'}</span>
          <Button size="sm" variant="secondary" disabled={busy} aria-label={`Release ${name}`}
            onClick={() => setPending({ kind: 'release', key: uuid4(), stop })}>Release</Button>
          <details className="stop-targets">
            <summary>Targets</summary>
            <ul>{stop.targets.map(target => <li key={`${target.kind}:${target.id}`}>
              {target.kind} {target.id}: {target.status === 'confirmed' ? 'confirmed' : 'unconfirmed'}. {target.detail}
            </li>)}</ul>
          </details>
        </li>;
      })}</ul>}
    <Dialog open={!!pending} role="alertdialog" onClose={() => setPending(undefined)}
      title={pending?.kind === 'release' ? 'Release this Stop?' : 'Apply this Stop?'}
      description={pending && (pending.kind === 'apply'
        ? `${SCOPES[pending.choice]}, ${LEVELS[pending.request.level]}, ${DURATIONS[pending.request.duration].toLowerCase()}. ${consequence(pending.choice, pending.request.level)} Work already dispatched may continue.`
        : `${scopeLabel(pending.stop.scope)} can run again. The hub asks you to verify it is you first.`)}
      actions={<>
        <Button variant="ghost" onClick={() => setPending(undefined)}>Cancel</Button>
        {pending && <Button variant={pending.kind === 'apply' ? 'danger' : 'primary'} onClick={() => void run(pending)}>
          {pending.kind === 'apply' ? 'Apply Stop' : 'Release Stop'}
        </Button>}
      </>} />
  </Card>;
}
