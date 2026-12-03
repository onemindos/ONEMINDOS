// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { OneMind, type components, type paths } from '@onemind/sdk';
import { Button, Card, StatusPill } from '@onemind/ui';

type View = components['schemas']['SelftestView'];
type Feature = View['features'][number];
const tone = { works: 'ok', partly: 'warn', broken: 'bad', skipped: 'neutral' } as const;
const words = { works: 'Works', partly: 'Partly', broken: 'Broken', skipped: 'Skipped' } as const;

/** K4: ask the box to try every read tool this sign-in may use and say which features work. Read only. */
export function SelfTest({ sdk }: { sdk: OneMind }) {
  const [view, setView] = useState<View | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const run = async () => {
    setBusy(true); setError('');
    try { setView(await sdk.call<View>({ method: 'GET', path: '/v1/selftest' satisfies keyof paths })); }
    catch { setError('The self-test could not run. Check that the hub is reachable and try again.'); }
    finally { setBusy(false); }
  };
  const odd = view?.features.filter((f: Feature) => f.state !== 'works') ?? [];
  return <Card title="Feature self-test" aside={view && <StatusPill tone={view.summary.broken ? 'bad' : 'ok'}
    label={view.summary.broken ? `${view.summary.broken} broken` : 'Nothing broken'} />}>
    <p>Tries every read-only feature this sign-in can see, once. Nothing on the box changes.</p>
    <Button variant="secondary" disabled={busy} onClick={() => void run()}>{busy ? 'Running…' : 'Run self-test'}</Button>
    {error && <p role="alert">{error}</p>}
    {view && <p role="status">{view.summary.works} work, {view.summary.partly} partly, {view.summary.broken} broken, {view.summary.skipped} skipped.</p>}
    {view && <ul aria-label="Features that do not fully work">{odd.map((f: Feature) => <li key={f.id}>
      <StatusPill tone={tone[f.state]} label={words[f.state]} /> {f.feature}{f.detail ? `: ${f.detail}` : ''}</li>)}</ul>}
  </Card>;
}
