// SPDX-License-Identifier: Apache-2.0
// Settings > Remote access (founder 2026-12-13/14): the owner's one switch for reaching this box away from home through
// its own mesh, on or off, and how: the home router's port, or the owner's own relay (paste the text `onemindd relay
// pair` printed on it). This card is only a client of the owner API, /v1/mesh/reach (the same calls as `onemind mesh
// remote-access`): it reads GET /v1/mesh/reach, sends POST /v1/mesh/reach and POST /v1/mesh/reach/test, and nothing
// else. The gateway decides everything: owner only, every turn-on or method change waits in Approvals for the owner's
// passkey, and off applies at once and closes the router mapping, the firewall opening and the relay link.
// remoteAccess.agreement.json lists the fields and refusals the page and the API share; both sides test against it.
import { useState } from 'react';
import { Link } from 'react-router';
import type { components } from '@onemind/sdk';
import { Button, Card, StatusPill, type Tone } from '@onemind/ui';
import { ApiError } from '../api/types';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { useShell } from '../shell/Shell';
import { Load } from './parts';
import { record, str } from './records';

type Body = components['schemas']['ReachBody'];
type Method = 'port_forward' | 'relay';

/** The ways in this page offers (remoteAccess.agreement.json `methods`): no default, the owner picks one. */
export const METHODS: ReadonlyArray<{ id: Method; label: string; hint: string }> = [
  { id: 'port_forward', label: 'My home router opens a port',
    hint: 'The box asks your router (UPnP or NAT-PMP) to forward the mesh ports and opens them in its own firewall. Your home address can change, and some internet providers share one address among many homes, where this cannot work.' },
  { id: 'relay', label: 'My own relay',
    hint: 'A small server of yours on the internet. The box dials out to it, so nothing opens on your router. Paste the text `onemindd relay pair` printed on the relay.' },
];

const STATE: Record<string, { tone: Tone; label: string }> = {
  off: { tone: 'neutral', label: 'Off' }, connecting: { tone: 'warn', label: 'Connecting' }, on: { tone: 'ok', label: 'On' },
};
const MODE: Record<string, string> = { off: 'Off', port_forward: 'Home router port', relay: 'Own relay', domain: 'Your own domain' };

/** One refusal in the page's words (remoteAccess.agreement.json `refusals`). */
export function refusalText(e: unknown): string {
  if (!(e instanceof ApiError)) return 'The box could not be reached. Nothing changed.';
  if (e.status === 403) return 'Only an owner can change Remote access.';
  if (e.status === 401 && e.reason === 'step_up_required') return 'Turning Remote access on, or changing how, needs your passkey. Nothing changed.';
  if (e.status === 422 && e.reason === 'invalid_request') return 'That is not the pairing text your relay printed. Nothing changed.';
  if (e.status === 422) return 'This box does not offer that way in. Nothing changed.';
  return e.message;
}

const when = (v: unknown) => (typeof v === 'string' && v ? new Date(v).toLocaleString() : undefined);

export function RemoteAccessCard() {
  const { token, mock } = useSignedIn();
  const { role } = useShell();
  const sdk = useGateway(token);
  const view = usePoll(async () => record(await viaSdk(() => sdk.call<unknown>({ method: 'GET', path: '/v1/mesh/reach' }))), 30_000);
  if (mock) return null;
  return <Card as="article" title="Remote access"
    subtitle="Reach this box from your phone and computers away from home, through its own mesh. No outside account.">
    <Load res={view} what="Reading Remote access">{(v) => {
      const status = record(v.status);
      const st = STATE[str(status.state, '')];
      const mode = str(v.mode, 'off');
      const shake = when(status.last_handshake);
      const passed = when(status.last_check_passed);
      return <>
        {st ? <p><StatusPill tone={st.tone} label={st.label} /> {MODE[mode] ?? mode}. {str(status.detail, '')}</p>
          : <p>{MODE[mode] ?? mode}.</p>}
        {shake && <p className="om-hint">Last handshake with your relay: {shake}</p>}
        {passed && <p className="om-hint">Last outside check that passed: {passed}</p>}
        {role === 'owner' ? <Form key={`${mode}:${str(v.updated_at, '')}`} mode={mode} onChanged={() => view.reload()} />
          : <p className="om-hint">Only an owner can change Remote access.</p>}
      </>;
    }}</Load>
  </Card>;
}

function Form({ mode, onChanged }: { mode: string; onChanged: () => Promise<unknown> }) {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const [method, setMethod] = useState<Method | undefined>(mode === 'port_forward' || mode === 'relay' ? mode : undefined);
  const [pairing, setPairing] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ tone: 'ok' | 'bad'; text: string; action?: string }>();
  const [test, setTest] = useState<Record<string, unknown>>();
  const send = async (body: Body) => {
    setBusy(true); setNote(undefined); setTest(undefined);
    try {
      const out = record(await viaSdk(() => sdk.call<unknown>({ method: 'POST', path: '/v1/mesh/reach', body })));
      if (typeof out.id === 'string' && typeof out.type === 'string') {
        setNote({ tone: 'ok', text: 'Request sent. Nothing opens until you approve it in Approvals with your passkey.', action: out.id });
        setPairing('');
      } else {
        const closed = record(out.closed);
        const still = Object.values(closed).map(record).filter((c) => str(c.state, '') !== 'ok' && str(c.state, '') !== 'removed');
        setNote(still.length ? { tone: 'bad', text: `Remote access is off, but check this: ${still.map((c) => str(c.detail, '')).join(' ')}` }
          : { tone: 'ok', text: 'Remote access is off. The router forward, the firewall opening and the relay link are closed.' });
        await onChanged();
      }
    } catch (e) {
      setNote({ tone: 'bad', text: refusalText(e) });
    } finally { setBusy(false); }
  };
  const runTest = async () => {
    setBusy(true); setNote(undefined);
    try { setTest(record(await viaSdk(() => sdk.call<unknown>({ method: 'POST', path: '/v1/mesh/reach/test' })))); await onChanged(); }
    catch (e) { setNote({ tone: 'bad', text: refusalText(e) }); }
    finally { setBusy(false); }
  };
  const ready = method === 'port_forward' || (method === 'relay' && pairing.trim() !== '');
  return <>
    <fieldset disabled={busy}>
      <legend>How devices away from home reach this box</legend>
      {METHODS.map((m) => <label key={m.id}>
        <input type="radio" name="remote-access-method" value={m.id} checked={method === m.id} onChange={() => setMethod(m.id)} /> {m.label}
        <span className="om-hint"> {m.hint}</span>
      </label>)}
      {method === 'relay' && <label>Pairing text from your relay{' '}
        <textarea value={pairing} rows={3} spellCheck={false} autoComplete="off" placeholder="onemind-relay:v2?host=…"
          onChange={(e) => setPairing(e.target.value)} /></label>}
    </fieldset>
    <p className="om-hint">Turning it on, or changing how, waits for you to approve it with your passkey. Turning it off happens at once.</p>
    <div className="dash-actions">
      <Button variant="primary" disabled={busy || !ready}
        onClick={() => void send(method === 'relay' ? { mode: 'relay', relay_pairing: pairing.trim() } : { mode: 'port_forward' })}>
        {mode === 'off' ? 'Turn on' : 'Change how'}</Button>
      {mode !== 'off' && <Button disabled={busy} onClick={() => void send({ mode: 'off' })}>Turn off</Button>}
      {mode !== 'off' && <Button disabled={busy} onClick={() => void runTest()}>Run the live test</Button>}
    </div>
    {note && <p role={note.tone === 'bad' ? 'alert' : 'status'} className={`om-note om-tone-${note.tone}`}>{note.text}
      {note.action && <> <Link to={href.approval(note.action)}>Open in Approvals</Link></>}</p>}
    {test && <div role="status">
      <p>{str(test.detail, '')}</p>
      <ul>{(Array.isArray(test.checks) ? test.checks : []).map(record).map((c) =>
        <li key={str(c.id, '')}><StatusPill tone={c.state === 'ok' ? 'ok' : c.state === 'unknown' ? 'neutral' : 'bad'} label={c.state === 'ok' ? 'OK' : c.state === 'unknown' ? 'Unknown' : 'Missing'} /> {str(c.detail, '')}</li>)}</ul>
      {typeof test.proof === 'string' && <p className="om-hint">{test.proof}</p>}
    </div>}
  </>;
}
