// SPDX-License-Identifier: Apache-2.0
import { useMemo } from 'react';
import { OneMind, type components } from '@onemind/sdk';
import { Card, StatusPill, type Tone } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';

type View = components['schemas']['AppStateView'];
type Row = View['items'][number];
const states: Record<Row['state'], { label: string; tone: Tone }> = {
  running: { label: 'Running', tone: 'ok' },
  starting: { label: 'Starting', tone: 'neutral' },
  needs_attention: { label: 'Needs attention', tone: 'warn' },
  unknown: { label: 'Not checked yet', tone: 'neutral' },
};
const drift: Record<string, string> = {
  missing: 'No pod of this app is running.',
  wrong_node: 'It runs on a machine you did not pick.',
  wrong_digest: 'It runs an image you did not approve.',
};

export function AppStateList({ view, nameFor }: { view: View; nameFor: (id: string) => string }) {
  if (view.items.length === 0) return <p>No app has an approved state yet. It is recorded when you approve an install.</p>;
  return <>
    <ul>{view.items.map((row) => {
      const s = states[row.state] ?? states.unknown;
      return <li key={row.app}>
        <strong>{row.app}</strong> {row.version ? `v${row.version} ` : ''}
        {row.node ? `on ${nameFor(row.node)} ` : ''}<StatusPill label={s.label} tone={s.tone} />
        {row.update_available && <> <StatusPill label="Update available" tone="neutral" /></>}
        {row.drift.length > 0 && <ul>{row.drift.map((k) => <li key={k}>{drift[k] ?? k} Nothing was changed; you decide what to do.</li>)}</ul>}
      </li>;
    })}</ul>
    {view.source === 'local' && <p className="om-hint">Read from this box's database: {view.reason || 'the shared copy is not reachable'}.</p>}
  </>;
}

export function AppFabricState({ nameFor }: { nameFor: (id: string) => string }) {
  const { token, mock } = useSignedIn();
  const sdk = useMemo(() => new OneMind({ baseUrl: window.location.origin, token, retries: 1 }), [token]);
  const response = usePoll(() => mock ? Promise.resolve(undefined) : sdk.call<View>({ method: 'GET', path: '/v1/app-state' }), 0);
  return <Card title="Where your apps run">
    {response.loading ? <p role="status">Reading app state…</p> :
      response.error || !response.data ? <p role="alert">App state could not be read.</p> :
        <AppStateList view={response.data} nameFor={nameFor} />}
  </Card>;
}
