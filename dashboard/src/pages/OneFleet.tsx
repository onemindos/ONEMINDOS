// SPDX-License-Identifier: Apache-2.0
// The list of Fabric's Overview, which was the page OneFleet (founder app list, 2026-12-06): every machine and device that joined this OneMind in one list
// (GET /v1/fleet): the hub, worker and leaf machines, virtual machines, phones and app installs, people's devices on
// the mesh and devices an integration registered. Health, OS version, update and rollout state, and the position when
// the source knows one. The actions are the ones the API already offers, listed by the gateway for owners: a request
// only FILES it in Approvals (nothing happens until an owner approves); a direct one (taking a device off) is the same
// call that device's own screen makes. The staged rollouts below are the Updates screen's own card.
import { useMemo, useRef, useState } from 'react';
import { Link } from 'react-router';
import { OneMindError, type components } from '@onemind/sdk';
import { Button, Card, Dialog, StatusPill } from '@onemind/ui';
import { useGateway } from '../lib/gateway';
import { usePoll, type Polled } from '../lib/hooks';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { asApiError } from './records';
import { Fleet } from './updates/Fleet';

export type FleetView = components['schemas']['FleetView'];
export type Member = components['schemas']['FleetMember'];
type FleetAction = components['schemas']['FleetAction'];

export const KIND_WORDS: Record<string, string> = {
  hub: 'The box', node: 'Computer', vm: 'Virtual machine', phone: 'Phone', app_device: 'App or browser',
  mesh_device: 'Mesh device', integration_device: 'Integration device',
};
/** The hub's own web app. Whoever signs in here is listed under this name (dashboard/src/api/client.ts, client_name):
 *  it is a part of the hub and not something that joined it. */
export const isHubsOwn = (m: Member) => m.kind === 'app_device' && m.name.trim().toLowerCase() === 'dashboard';
/** The hub never says how an app or a browser is, so its silence means nothing. Everything else should report. */
export const reports = (m: Member) => m.kind !== 'app_device';
export const kindWord = (m: Member) => (isHubsOwn(m) ? 'Part of the hub' : KIND_WORDS[m.kind] ?? m.kind);
export const HEALTH_TONE: Record<string, 'ok' | 'warn' | 'bad' | 'neutral'> = { online: 'ok', stale: 'warn', offline: 'bad', unknown: 'neutral' };
export const ROLLOUT_WORDS: Record<string, string> = { waiting: 'Waiting for its wave', offered: 'Offered the update', succeeded: 'Updated', failed: 'Failed' };
export const SOURCE_WORDS: Record<string, string> = { off: 'is off', unavailable: 'could not be read', not_allowed: 'is not shown to you' };

export function useFleet(token: string) {
  const sdk = useGateway(token);
  return usePoll(async () => (await sdk.call<FleetView>({ method: 'GET', path: '/v1/fleet' }).catch((e) => { throw asApiError(e); })), 15_000);
}

/** What the hub offers for one member, for an owner. A request only files it in Approvals; a direct one asks first. */
export function FleetActions({ member, reload, onDone }: { member: Member; reload: () => Promise<void>; /** Told outside this row, because the member may be gone after it. */ onDone: (what: string) => void }) {
  const { token } = useSignedIn();
  const sdk = useGateway(token);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [filed, setFiled] = useState<{ id: string; what: string }>();
  const [confirming, setConfirming] = useState<FleetAction>();
  const [typed, setTyped] = useState('');
  const key = useRef<{ sig: string; key: string } | undefined>(undefined);

  const run = async (action: FleetAction, confirm?: string) => {
    if (busy) return;
    setBusy(true); setError(''); onDone(''); setFiled(undefined);
    try {
      if (action.kind === 'request' && action.type) {
        const params = { ...(action.params ?? {}), ...(action.confirm ? { [action.confirm]: confirm ?? '' } : {}) };
        const sig = action.type + JSON.stringify(params);
        if (key.current?.sig !== sig) key.current = { sig, key: uuidv4() };
        // One idempotency key per exact request, kept until it succeeds, so a lost reply is never two requests.
        const a = await sdk.call<{ id?: string; type?: string }>({
          method: 'POST', path: '/v1/actions',
          body: { type: action.type, params, idempotency_key: key.current.key, expires_at: new Date(sdk.hubNow() + 24 * 3600_000).toISOString() },
        });
        if (typeof a.id !== 'string') throw new Error('The hub sent back a reply this page does not understand');
        key.current = undefined;
        setFiled({ id: a.id, what: `${action.label}: ${member.name}` });
      } else if (action.kind === 'direct' && action.method && action.path) {
        await sdk.call<unknown>({ method: action.method as 'POST' | 'DELETE', path: action.path, ...(action.body ? { body: action.body } : {}) });
        onDone(`${action.label}: ${member.name}. Done.`);
      }
      setConfirming(undefined); setTyped('');
      await reload();
    } catch (e) {
      setError(e instanceof OneMindError && (e.status === 409 || e.status === 403) ? e.message : `${e instanceof Error ? e.message : String(e)}. Try again; the request may already have been filed.`);
    } finally { setBusy(false); }
  };

  return <>
    {(member.actions ?? []).map((a) => <Button key={a.id} size="sm" variant="secondary" disabled={busy}
      onClick={() => { if (a.confirm || a.kind === 'direct') { setError(''); setTyped(''); setConfirming(a); } else void run(a); }}>
      {a.kind === 'request' ? `Ask: ${a.label}` : a.label}
    </Button>)}
    {filed && <p role="status">{filed.what}: waiting for an owner. <Link to={href.approval(filed.id)}>Open it in Approvals</Link></p>}
    {error && !confirming && <p role="alert" className="om-note om-tone-bad">{error}</p>}
    <Dialog open={!!confirming} role="alertdialog" title={confirming ? `${confirming.label}: ${member.name}?` : ''}
      onClose={() => { if (!busy) setConfirming(undefined); }}
      actions={<Button disabled={busy || (!!confirming?.confirm && typed !== member.name)} onClick={() => confirming && void run(confirming, typed)}>{busy ? 'Working…' : confirming?.kind === 'request' ? 'Ask for it' : 'Yes, do it'}</Button>}>
      {confirming?.confirm
        ? <><p>This erases it for good once an owner approves. Type its name to ask.</p>
          <label htmlFor="fleet-confirm">Name</label>{' '}<input id="fleet-confirm" className="om-input" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" /></>
        : <p>{confirming?.kind === 'direct' ? 'This happens now.' : 'This files a request in Approvals.'}</p>}
      {error && <p role="alert">{error}</p>}
    </Dialog>
  </>;
}

/** The list view of Fabric's Overview: every joined thing with what the hub says about it and what it offers for it. */
export function FleetList({ fleet, first = 'all' }: { fleet: Polled<FleetView>; /** The kind it opens with. */ first?: string }) {
  const [done, setDone] = useState('');
  const [kind, setKind] = useState(first);
  const kinds = useMemo(() => [...new Set((fleet.data?.members ?? []).map((m) => m.kind))], [fleet.data]);
  const f = fleet.data;
  if (!f) return null;
  const shown = f.members.filter((m) => kind === 'all' || m.kind === kind);
  return <section aria-label="Everything joined, as a list" className="dash-stack">
      <Card title="Everything that joined this OneMind">
        <p className="om-note">{f.members.filter((m) => !isHubsOwn(m)).length} in all, {f.counts.online ?? 0} online.{f.versions.length > 0 && ` OS versions: ${f.versions.map((v) => `${String(v.version)} on ${String(v.count)}`).join(', ')}.`}</p>
        {kinds.length > 1 && <p>
          <label htmlFor="fleet-kind">Show</label>{' '}
          <select id="fleet-kind" className="om-input" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="all">Everything</option>
            {kinds.map((k) => <option key={k} value={k}>{KIND_WORDS[k] ?? k}</option>)}
          </select>
        </p>}
        {shown.length === 0 ? <p>Nothing has joined yet. Add a machine from Add machine, or pair a phone from the OneMind app.</p> : <ul aria-label="Fleet members">{shown.map((m) => <li key={m.id}>
          <strong><Link to={`/fabric/joined/${encodeURIComponent(m.id)}`}>{m.name}</Link></strong> · {kindWord(m)}{(reports(m) || m.health !== 'unknown') && <> · <StatusPill tone={HEALTH_TONE[m.health] ?? 'neutral'} label={m.health === 'unknown' ? 'not heard from yet' : m.health} /></>}
          <dl className="om-facts">
            {m.detail && <div><dt>About</dt><dd>{m.detail}</dd></div>}
            {m.os && <div><dt>OS</dt><dd>{m.os.version ?? 'Not reported'}{m.os.update_state ? ` · ${m.os.update_state}` : ''}{m.os.available_version && m.os.available_version !== m.os.version ? ` · ${m.os.available_version} on offer` : ''}</dd></div>}
            {m.rollout && <div><dt>Rollout</dt><dd>{m.rollout.version ?? ''} · {ROLLOUT_WORDS[m.rollout.state] ?? m.rollout.state}</dd></div>}
            {m.location && <div><dt>Where</dt><dd>{m.location.latitude.toFixed(4)}, {m.location.longitude.toFixed(4)}{typeof m.location.accuracy_m === 'number' ? ` (±${Math.round(m.location.accuracy_m)} m)` : ''} · from the {m.location.source}</dd></div>}
            {m.last_seen && <div><dt>Last seen</dt><dd>{new Date(m.last_seen).toLocaleString()}</dd></div>}
          </dl>
          <FleetActions member={m} reload={fleet.reload} onDone={setDone} />
        </li>)}</ul>}
        {done && <p role="status">{done}</p>}
      </Card>
    <Fleet />
  </section>;
}
