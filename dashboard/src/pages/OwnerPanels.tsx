// SPDX-License-Identifier: Apache-2.0
// Small owner detail panels that sit inside screens that already exist: a bridge (World > Sources), a community
// source (Market > Sources), a custom app (Market > Custom apps), an alert (Monitoring), an app's own login (App >
// Access), push devices (My devices), join codes (Add a machine) and signing out of app windows. Each reads one item
// from the gateway and offers only the change the API has. Secrets are shown only after a click, never kept.
import { useState, type ReactNode } from 'react';
import { Button, Card, Dialog, StatusPill } from '@onemind/ui';
import type { OneMindApi } from '../api/client';
import { NoteLine, useOp } from '../lib/ownerOp';
import { usePoll, type Polled } from '../lib/hooks';

/** A button that opens its panel in place; the panel (and its request) only exists while open. */
export function Toggle({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return <>
    <Button size="sm" variant="ghost" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? `Hide ${label}` : `Show ${label}`}</Button>
    {open && children}
  </>;
}

function Waiting<T>({ res, what, children }: { res: Polled<T>; what: string; children: (d: T) => ReactNode }) {
  if (res.data !== undefined) return <>{children(res.data)}</>;
  return <p role={res.error ? 'alert' : 'status'} className={res.error ? 'om-note om-tone-bad' : undefined}>{res.error ? `Could not read ${what}: ${res.error.message}` : `Loading ${what}…`}</p>;
}
const when = (iso: string | null | undefined) => (iso && Number.isFinite(Date.parse(iso)) ? new Date(iso).toLocaleString() : 'never');
const unsupported = () => Promise.reject(new Error('This gateway cannot show this.'));

export function BridgeDetail({ api, id, name }: { api: Pick<OneMindApi, 'bridge' | 'resumeBridge'>; id: string; name: string }) {
  const res = usePoll(() => (api.bridge ? api.bridge(id) : unsupported()), 15_000);
  const op = useOp();
  return <section aria-label={`${name} details`}>
    <Waiting res={res} what={name}>{(b) => <>
      <p><StatusPill tone={b.state === 'active' ? 'ok' : b.state === 'paused' ? 'warn' : 'neutral'} label={b.state === 'active' ? 'Receiving' : b.state === 'paused' ? 'Paused' : 'Not running'} /> {b.app_status ? `The app is ${b.app_status}.` : ''}</p>
      <dl className="om-facts">
        <div><dt>Last event</dt><dd>{when(b.last_event_at)}</dd></div>
        <div><dt>Accepted</dt><dd>{b.accepted ?? 0}</dd></div>
        <div><dt>Turned away</dt><dd>{b.rejected ?? 0}{b.last_reject_reason ? `, last because ${b.last_reject_reason}` : ''}</dd></div>
        <div><dt>Slowed down</dt><dd>{b.throttled ?? 0}</dd></div>
        <div><dt>Limit</dt><dd>{b.events_per_second} events a second</dd></div>
      </dl>
      {b.state === 'paused' && <>
        <p>{b.paused_reason ? `Paused because ${b.paused_reason}.` : 'Paused.'} It stays paused until an owner resumes it.</p>
        <Button variant="primary" disabled={op.busy} onClick={() => void op.run(async () => { await api.resumeBridge!(id); await res.reload(); }, `${name} is receiving again.`)}>Resume {name}</Button>
      </>}
      <NoteLine note={op.note} />
    </>}</Waiting>
  </section>;
}

export function SourceDetail({ api, id, name }: { api: Pick<OneMindApi, 'source'>; id: string; name: string }) {
  const res = usePoll(() => (api.source ? api.source(id) : unsupported()), 0);
  return <section aria-label={`${name} details`}>
    <Waiting res={res} what={name}>{(s) => <>
      <p>Added {when(s.added_at)}. Pinned at <code>{s.commit}</code>. Status: {s.state.replace(/_/g, ' ')}.</p>
      {s.apps.length === 0 ? <p>No app was found in this source.</p> : <ul aria-label={`Apps from ${name}`}>{s.apps.map((a) => <li key={a.id}>{a.id} {a.version}, scan: {a.scan ? `${a.scan.result} on ${when(a.scan.scanned_at)}` : 'not scanned yet'}</li>)}</ul>}
      {s.errors.length > 0 && <p role="alert">Skipped: {s.errors.join('; ')}</p>}
    </>}</Waiting>
  </section>;
}

export function CustomAppDetail({ api, id }: { api: Pick<OneMindApi, 'customApp'>; id: string }) {
  const res = usePoll(() => (api.customApp ? api.customApp(id) : unsupported()), 0);
  return <section aria-label={`${id} details`}>
    <Waiting res={res} what={id}>{(a) => <>
      <p>Linked {when(a.added_at)} from {a.url} at <code>{a.ref}</code>. Status: {a.status.replace(/_/g, ' ')}.</p>
      <p>Running revision {a.deployed_revision ?? 'none yet'}. Next revision {a.current_revision ?? 'none'}. {a.rollback_to !== null && a.rollback_to !== undefined ? `Rolling back would return to revision ${a.rollback_to}.` : 'There is no earlier revision to roll back to.'}</p>
    </>}</Waiting>
  </section>;
}

export function AlertDetail({ api, id }: { api: Pick<OneMindApi, 'alertById'>; id: string }) {
  const res = usePoll(() => (api.alertById ? api.alertById(id) : unsupported()), 0);
  return <section aria-label="Alert details">
    <Waiting res={res} what="this alert">{(a) => <>
      <dl className="om-facts">
        <div><dt>Kind</dt><dd>{a.type}</dd></div>
        <div><dt>First seen</dt><dd>{when(a.opened_at)}</dd></div>
        <div><dt>Last update</dt><dd>{when(a.updated_at)}</dd></div>
        <div><dt>Times seen</dt><dd>{a.occurrences}{a.flapping ? ', keeps flapping' : ''}</dd></div>
        <div><dt>Acknowledged</dt><dd>{a.acked_at ? when(a.acked_at) : 'not yet'}</dd></div>
      </dl>
      {a.fix && typeof (a.fix as { label?: unknown }).label === 'string' && <p>Suggested fix: {(a.fix as { label: string }).label}</p>}
      {a.learn_more_url && /^https?:\/\//.test(a.learn_more_url) && <p><a href={a.learn_more_url} rel="noreferrer noopener" target="_blank">Learn more</a></p>}
    </>}</Waiting>
  </section>;
}

/** The app's generated login (owner only, audited by the box) and whether the owner override applies. */
export function AppLogin({ api, appId }: { api: Pick<OneMindApi, 'appCredentials' | 'appOwnerOverride'>; appId: string }) {
  const op = useOp();
  const [login, setLogin] = useState<{ username: string | null; password: string }>();
  const override = usePoll(() => (api.appOwnerOverride ? api.appOwnerOverride(appId) : unsupported()), 0);
  const o = override.data as { enabled?: boolean; eligible?: boolean; refusal?: string | null; scan_problem?: string | null } | undefined;
  const forbidden = override.error?.status === 403;
  if (forbidden) return null; // owner only: say nothing to everyone else
  return <Card title="Sign-in and owner override" level={3} variant="sunken">
    {login ? <>
      <dl className="om-facts"><div><dt>User name</dt><dd>{login.username ?? 'None needed'}</dd></div><div><dt>Password</dt><dd><code>{login.password}</code></dd></div></dl>
      <Button onClick={() => setLogin(undefined)}>Hide the login</Button>
    </> : <Button disabled={op.busy} onClick={() => void op.run(async () => { setLogin(await api.appCredentials!(appId)); }, 'Here is the login. Hide it when you are done; the box records that it was read.')}>Show this app’s login</Button>}
    <NoteLine note={op.note} />
    <p className="om-hint">The box made this login when the app was installed. It is never stored in this browser.</p>
    {o && <p>{o.enabled ? (o.eligible ? 'The owner override is on, and this app could be installed over its failed scan with your confirmation.' : `The owner override is on, but this app is not eligible${o.refusal ? `: ${o.refusal}` : ''}.`) : 'The owner override is off, so a failed scan always blocks this app.'}{o.scan_problem ? ` Scan problem: ${o.scan_problem}.` : ''}</p>}
  </Card>;
}

export function PushDevices({ api }: { api: Pick<OneMindApi, 'pushRegistrations' | 'removePushRegistration'> }) {
  const res = usePoll(() => (api.pushRegistrations ? api.pushRegistrations() : unsupported()), 30_000);
  const op = useOp();
  const [ask, setAsk] = useState<{ id: string; label: string }>();
  return <Card title="Devices that get notifications" level={3}>
    <Waiting res={res} what="notification devices">{(rows) => rows.length === 0 ? <p>No phone or browser is registered for notifications.</p> : <ul aria-label="Notification devices">
      {rows.map((r) => <li key={r.id}>{r.label} ({r.platform}), added {when(r.created_at)}, last seen {when(r.last_seen_at)}{' '}
        <Button size="sm" variant="ghost" disabled={op.busy} aria-label={`Stop notifications to ${r.label}`} onClick={() => setAsk({ id: r.id, label: r.label })}>Stop notifications</Button></li>)}
    </ul>}</Waiting>
    <NoteLine note={op.note} />
    <Dialog open={!!ask} onClose={() => setAsk(undefined)} title={`Stop notifications to ${ask?.label ?? ''}?`} description="It stops getting alerts from this box. It can register again by signing in."
      actions={<><Button onClick={() => setAsk(undefined)}>Keep it</Button><Button variant="danger" onClick={() => { const a = ask!; setAsk(undefined); void op.run(async () => { await api.removePushRegistration!(a.id); await res.reload(); }, `${a.label} no longer gets notifications.`); }}>Stop notifications</Button></>} />
  </Card>;
}

export function JoinTickets({ api }: { api: Pick<OneMindApi, 'joinTickets' | 'revokeJoinTicket'> }) {
  const res = usePoll(() => (api.joinTickets ? api.joinTickets() : unsupported()), 20_000);
  const op = useOp();
  const label = (r: { role: string; expires_at: string; used_at: string | null; revoked: boolean }) =>
    `${r.role === 'phone' ? 'Phone' : r.role === 'worker' ? 'Worker machine' : r.role === 'leaf' ? 'Small device' : r.role} code, ${r.revoked ? 'cancelled' : r.used_at ? `used ${when(r.used_at)}` : Date.parse(r.expires_at) < Date.now() ? 'expired' : `unused, valid until ${when(r.expires_at)}`}`;
  return <Card title="Join codes" level={2}>
    <Waiting res={res} what="join codes">{(rows) => rows.length === 0 ? <p>No join code has been made.</p> : <ul aria-label="Join codes">
      {rows.map((r) => <li key={r.ticket_id}>{label(r)}{!r.revoked && !r.used_at && Date.parse(r.expires_at) >= Date.now() && <>{' '}
        <Button size="sm" variant="ghost" disabled={op.busy} aria-label={`Cancel the ${r.role} code`} onClick={() => void op.run(async () => { await api.revokeJoinTicket!(r.ticket_id); await res.reload(); }, 'The code is cancelled and can no longer be used.')}>Cancel code</Button></>}</li>)}
    </ul>}</Waiting>
    <NoteLine note={op.note} />
  </Card>;
}

export function AppSignOut({ api }: { api: Pick<OneMindApi, 'clearAppSession'> }) {
  const op = useOp();
  return <Card title="App windows" level={3}>
    <p>Apps open in their own windows and trust a sign-in cookie this browser got from the box. Remove it to sign this browser out of every app window.</p>
    <Button disabled={op.busy} onClick={() => void op.run(() => api.clearAppSession!(), 'This browser is signed out of the app windows. Opening an app signs it in again.')}>Sign out of app windows</Button>
    <NoteLine note={op.note} />
  </Card>;
}
