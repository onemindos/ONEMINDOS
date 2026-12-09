// SPDX-License-Identifier: Apache-2.0
// The Mesh settings of the Network screen: whether the box runs its own mesh (so phones and machines reach it from
// anywhere), which provider, and the https address they connect to. GET /v1/mesh says where it stands and the one next
// step; an owner changes it with PUT /v1/mesh/settings. Turning it OFF applies at once. Anything that adds reach (on,
// a provider, an address) is a REQUEST that waits in Approvals with a proven key; nothing changes before that.
import { useState } from 'react';
import { Link } from 'react-router';
import { OneMindError, type components } from '@onemind/sdk';
import { Button, Card, StatusPill, type Tone } from '@onemind/ui';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { useShell } from '../shell/Shell';
import { Load } from './parts';
import { record, str } from './records';

type Body = components['schemas']['MeshSettingsBody'];
const STATE: Record<string, { tone: Tone; label: string }> = { ready: { tone: 'ok', label: 'On' }, off: { tone: 'neutral', label: 'Off' }, not_set_up: { tone: 'warn', label: 'Not set up' } };

export function MeshSettingsCard() {
  const { token, mock } = useSignedIn();
  const { role } = useShell();
  const sdk = useGateway(token);
  const view = usePoll(async () => {
    const v = record(await viaSdk(() => sdk.call<unknown>({ method: 'GET', path: '/v1/mesh' })));
    return { settings: record(v.settings), setup: record(v.setup) };
  }, 30_000);
  if (mock) return null;
  return <Card as="article" title="Mesh" subtitle="Your own private network, so your phone and machines reach this box from anywhere without an outside account.">
    <Load res={view} what="Reading the mesh settings">{({ settings, setup }) => {
      const st = STATE[str(setup.state, '')] ?? { tone: 'neutral' as Tone, label: 'Unknown' };
      return <>
        <p><StatusPill tone={st.tone} label={st.label} /> {str(setup.detail, '')}</p>
        {typeof setup.next_step === 'string' && setup.next_step && <p className="om-hint">Next step: {setup.next_step}</p>}
        {role === 'owner' ? <Form key={JSON.stringify(settings)} settings={settings} onSaved={() => view.reload()} />
          : <p className="om-hint">Only an owner can change the mesh.</p>}
      </>;
    }}</Load>
  </Card>;
}

function Form({ settings, onSaved }: { settings: Record<string, unknown>; onSaved: () => Promise<unknown> }) {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const [enabled, setEnabled] = useState(settings.enabled === true);
  const [provider, setProvider] = useState(typeof settings.provider === 'string' ? settings.provider : 'none');
  const [url, setUrl] = useState(typeof settings.control_url === 'string' ? settings.control_url : '');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ tone: 'ok' | 'bad'; text: string; action?: string }>();
  const urlOk = url === '' || /^https:\/\/[^\s/]+(\/\S*)?$/.test(url);
  const changed = enabled !== (settings.enabled === true) || provider !== (typeof settings.provider === 'string' ? settings.provider : 'none') || url !== (typeof settings.control_url === 'string' ? settings.control_url : '');
  const save = async () => {
    setBusy(true); setNote(undefined);
    const body: Body = { enabled, provider: provider as Body['provider'], control_url: url === '' ? null : url };
    try {
      const out = record(await viaSdk(() => sdk.call<unknown>({ method: 'PUT', path: '/v1/mesh/settings', body })));
      // A filed request is an action (it has an id and a type); a change that applied answers the settings.
      if (typeof out.id === 'string' && typeof out.type === 'string') setNote({ tone: 'ok', text: 'Request sent. Nothing changes until an owner approves it in Approvals.', action: out.id });
      else { setNote({ tone: 'ok', text: 'Saved.' }); await onSaved(); }
    } catch (e) {
      setNote({ tone: 'bad', text: e instanceof OneMindError ? e.message : 'The box could not be reached.' });
    } finally { setBusy(false); }
  };
  return <>
    <label><input type="checkbox" checked={enabled} disabled={busy} onChange={(e) => setEnabled(e.target.checked)} /> Run the mesh on this box</label>
    <label>Provider{' '}<select value={provider} disabled={busy} onChange={(e) => setProvider(e.target.value)}>
      <option value="none">None chosen</option><option value="headscale">Headscale (runs on this box)</option></select></label>
    <label>Address machines and phones connect to{' '}<input value={url} disabled={busy} aria-invalid={!urlOk} placeholder="https://mesh.example.org" onChange={(e) => setUrl(e.target.value)} /></label>
    {!urlOk && <p role="alert" className="om-hint">Use a full https address, or leave it empty.</p>}
    <p className="om-hint">Turning the mesh off happens at once but does not disconnect what already joined. Turning it on, or changing the provider or address, waits for an owner to approve it with a proven key.</p>
    <div className="dash-actions"><Button variant="primary" disabled={busy || !changed || !urlOk} onClick={() => void save()}>{busy ? 'Updating…' : 'Update the mesh'}</Button></div>
    {note && <p role="status" className={`om-note om-tone-${note.tone}`}>{note.text}{note.action && <> <Link to={href.approval(note.action)}>Open in Approvals</Link></>}</p>}
  </>;
}
