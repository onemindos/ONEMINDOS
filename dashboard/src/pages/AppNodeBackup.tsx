// SPDX-License-Identifier: Apache-2.0
import { type OneMind, type components } from '@onemind/sdk';
import { StatusPill, type Tone } from '@onemind/ui';
import { usePoll } from '../lib/hooks';

type Card = components['schemas']['AppBackupCard'];
const states: Record<Card['state'], { label: string; tone: Tone }> = {
  hub: { label: 'Backed up from the hub', tone: 'neutral' },
  ok: { label: 'Backed up', tone: 'ok' },
  partial: { label: 'Partly backed up', tone: 'warn' },
  failing: { label: 'Backup failing', tone: 'bad' },
  none: { label: 'No backup yet', tone: 'warn' },
  no_agent: { label: 'Nothing backed up yet', tone: 'warn' },
  unreachable: { label: 'Machine not reachable', tone: 'warn' },
};

/** Where one app is backed up from, and only what that machine itself reported. */
export function NodeBackupDetails({ card }: { card: Card }) {
  const state = states[card.state] ?? { label: 'Not reported', tone: 'neutral' as Tone };
  return <>
    <p><StatusPill label={state.label} tone={state.tone} /></p>
    {card.where === 'machine' && <dl className="om-facts">
      <div><dt>Machine</dt><dd>{card.hostname ?? card.node_id}</dd></div>
      <div><dt>Its last backup run</dt><dd>{card.last_run_at ?? 'Not reported'}</dd></div>
      <div><dt>Result</dt><dd>{card.last_result ?? 'Not reported'}</dd></div>
      <div><dt>Hub last asked it</dt><dd>{card.last_job_sent_at ?? 'Not yet'}</dd></div>
    </dl>}
    {card.reason && <p role="status">{card.reason}</p>}
  </>;
}

export function AppNodeBackup({ appId, sdk }: { appId: string; sdk: OneMind }) {
  const res = usePoll(() => sdk.call<Card>({ method: 'GET', path: `/v1/backups/apps/${encodeURIComponent(appId)}` }), 60_000);
  if (res.loading) return <p role="status">Checking where this app is backed up…</p>;
  if (res.error || !res.data) return <p role="status">The hub could not say where this app is backed up.</p>;
  return <NodeBackupDetails card={res.data} />;
}
