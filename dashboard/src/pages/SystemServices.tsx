// SPDX-License-Identifier: Apache-2.0
// System services (Settings > Activity monitor): the units that make this box work, from GET /v1/system/services.
// An owner can read the last lines a service wrote (GET /v1/system/services/{unit}/logs, already redacted by the box)
// and ask for a restart (POST /v1/system/services/{unit}/restart). A restart is only ever a REQUEST: it waits in
// Approvals and nothing is touched until an owner approves it. The CLI twin is `onemind system services`.
import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { OneMindError, uuid4, type components } from '@onemind/sdk';
import { Button, Card, Dialog, EmptyState, StatusPill, type Tone } from '@onemind/ui';
import { bearer } from '../lib/browserSession';
import { gatewayFetch, useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { useShell } from '../shell/Shell';
import { Load } from './parts';

type Service = components['schemas']['ServiceCard'];
type Action = components['schemas']['Action'];

const RISK: Record<Service['risk'], string> = {
  low: 'A background job pauses while it restarts.',
  medium: 'A feature stops for everyone while it restarts.',
  high: 'Boot, data or access is at stake. Restart only if you know why.',
  unknown: 'The box does not know what depends on this.',
};
function stateOf(s: Service): { tone: Tone; label: string } {
  if (!s.installed) return { tone: 'neutral', label: 'Not on this box' };
  if (s.active_state === 'active') return { tone: 'ok', label: 'Running' };
  if (s.active_state === 'failed') return { tone: 'bad', label: 'Failed' };
  if (s.active_state === 'activating') return { tone: 'info', label: 'Starting' };
  return { tone: 'warn', label: s.active_state === 'inactive' ? 'Stopped' : 'Not reported' };
}
const MB = 2 ** 20;

export function SystemServices() {
  const { token, mock } = useSignedIn();
  const { role } = useShell();
  const sdk = useGateway(token);
  const owner = role === 'owner';
  const list = usePoll(() => viaSdk(() => sdk.call<components['schemas']['ServicesView']>({ method: 'GET', path: '/v1/system/services' })), 15_000);
  const [logs, setLogs] = useState<Service>();
  const [restarting, setRestarting] = useState<Service>();
  const [filed, setFiled] = useState<{ name: string; id: string }>();
  if (mock) return <Card title="System services"><p role="status">Connect to a real hub to see its services. Demo mode has none.</p></Card>;
  return <Card title="System services" subtitle="The parts of the box that run in the background. Restarting one is a request: it waits in Approvals until an owner approves it.">
    <Load res={list} what="Loading system services">
      {(v) => !v.available ? <p className="om-note om-tone-warn" role="status">{v.message ?? 'The box could not read its services right now.'}</p>
        : v.services.length === 0 ? <EmptyState icon="nodes" title="No services reported"><p>This box has not listed any services yet.</p></EmptyState>
        : <ul aria-label="System services">{v.services.filter((s) => s.installed || s.known).map((s) => {
          const st = stateOf(s);
          return <li key={s.unit}>
            <strong>{s.name}</strong> <StatusPill tone={st.tone} label={st.label} />
            {s.description && <p className="om-hint">{s.description}</p>}
            {s.memory_bytes != null && <p className="om-hint">Using {(s.memory_bytes / MB).toFixed(0)} MB of memory.</p>}
            {owner && s.installed && <div className="om-row">
              <Button size="sm" variant="ghost" aria-label={`Logs of ${s.name}`} onClick={() => setLogs(s)}>Logs</Button>
              {s.restartable && <Button size="sm" aria-label={`Request restart of ${s.name}`} onClick={() => setRestarting(s)}>Request restart</Button>}
            </div>}
          </li>;
        })}</ul>}
    </Load>
    {filed && <p role="status" className="om-note om-tone-ok">Restart of {filed.name} requested. Nothing restarts until an owner approves it. <Link to={href.approval(filed.id)}>Open in Approvals</Link></p>}
    {!owner && <p className="om-hint">Only an owner can read service logs or ask for a restart.</p>}
    <LogsDialog service={logs} token={token} onClose={() => setLogs(undefined)} />
    <RestartDialog service={restarting} onClose={() => setRestarting(undefined)} onFiled={(name, id) => { setFiled({ name, id }); setRestarting(undefined); }} />
  </Card>;
}

function LogsDialog({ service, token, onClose }: { service?: Service; token: string; onClose: () => void }) {
  const [text, setText] = useState<string>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const unit = service?.unit;
  const load = async (u: string) => {
    setBusy(true); setError('');
    try {
      const res = await gatewayFetch(`${window.location.origin}/v1/system/services/${encodeURIComponent(u)}/logs?tail=200`, { method: 'GET', headers: bearer(token) });
      if (!res.ok) throw new Error(res.status === 403 ? 'Only an owner can read service logs.' : `The box answered ${res.status}.`);
      setText(await res.text());
    } catch (e) { setText(undefined); setError(e instanceof Error ? e.message : 'The logs could not be read.'); }
    finally { setBusy(false); }
  };
  useEffect(() => {
    setText(undefined);
    if (unit) void load(unit);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- reload only when another service is opened
  }, [unit]);
  return <Dialog open={!!service} title={`Logs of ${service?.name ?? ''}`} onClose={onClose}
    description="The last 200 lines. Tokens, keys, passwords, e-mail and IP addresses are hidden by the box before they get here."
    actions={<><Button variant="ghost" disabled={busy} onClick={() => unit && void load(unit)}>Refresh</Button><Button onClick={onClose}>Close</Button></>}>
    {busy && text === undefined && <p className="om-hint" role="status">Loading logs</p>}
    {error && <p className="om-note om-tone-bad" role="alert">{error}</p>}
    {text !== undefined && (text.trim() === '' ? <p>This service has written nothing yet.</p> : <pre aria-label="Service log" style={{ maxHeight: '50vh', overflow: 'auto', whiteSpace: 'pre-wrap' }}>{text}</pre>)}
  </Dialog>;
}

function RestartDialog({ service, onClose, onFiled }: { service?: Service; onClose: () => void; onFiled: (name: string, id: string) => void }) {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [key, setKey] = useState(() => uuid4());
  const send = async () => {
    if (!service || busy) return;
    setBusy(true); setError('');
    try {
      const body: components['schemas']['ServiceRestartRequest'] = { idempotency_key: key, ...(reason.trim() ? { reason: reason.trim() } : {}) };
      const a = await sdk.call<Action>({ method: 'POST', path: `/v1/system/services/${encodeURIComponent(service.unit)}/restart`, body });
      setReason(''); setKey(uuid4()); onFiled(service.name, a.id);
    } catch (e) {
      setError(e instanceof OneMindError && e.status === 409 ? `${e.message} Nothing was requested.` : e instanceof Error ? e.message : String(e));
    } finally { setBusy(false); }
  };
  return <Dialog open={!!service} role="alertdialog" title={`Request restart of ${service?.name ?? ''}`} onClose={() => { if (!busy) onClose(); }}
    description={service ? RISK[service.risk] : undefined}
    actions={<><Button variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button><Button variant="danger" disabled={busy} onClick={() => void send()}>{busy ? 'Sending' : 'Send restart request'}</Button></>}>
    <label>Why (optional) <input value={reason} maxLength={500} disabled={busy} onChange={(e) => setReason(e.target.value)} /></label>
    <p className="om-hint">An owner approves this in Approvals first. Nothing restarts before that.</p>
    {error && <p className="om-note om-tone-bad" role="alert">{error}</p>}
  </Dialog>;
}
