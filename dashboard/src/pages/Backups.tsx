// SPDX-License-Identifier: Apache-2.0
// Backup read responses are unconstrained in OpenAPI: validate JSON, never invent API interfaces.
import { useRef, useState } from 'react';
import { Link } from 'react-router';
import { OneMindError, uuid4, type components } from '@onemind/sdk';
import { Button, Card, Dialog, EmptyState, PageHeader, RecoveryKit, StatusPill } from '@onemind/ui';
import { recoveryKit } from '../data/recoveryKit';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { Load } from './parts';
import { object, read, rows, stateWord, text, when } from './backups/shared';
import { RestoreSection } from './backups/Restore';
import { OtherBoxRestore } from './backups/OtherBox';
import { DestinationForm, DestinationItem } from './backups/Destinations';
import { RunDetail } from './backups/Detail';
import { FindCopy } from './backups/Copies';
import { KitAttach } from './backups/KitAttach';
import { BoxBundle } from './backups/BoxBundle';
import { ContentSection, VerificationsSection } from './backups/Content';
import { GithubIssuesBackup } from './backups/GithubIssuesBackup';
import { useGateway } from '../lib/gateway';

type PendingBackup = { key: string; body: components['schemas']['RunBody'] };
// In-tab navigation must not turn a lost reply into a second logical request. No tokens here.
const pendingBackups = new Map<string, PendingBackup | undefined>();

function backupStatus(value: unknown) {
  try {
    const s = object(value);
    if (typeof s.health !== 'string' || typeof object(object(s.badges).box).state !== 'string') throw new Error();
    return s;
  } catch { throw new Error('The hub returned an invalid backup status.'); }
}

export function Backups() {
  const { token, person, mock, principal } = useSignedIn();
  // The same empty state as Home's Backups widget; "Set up backups" leads to the Backups settings page.
  if (mock) return <><PageHeader title="Backups" lede="Backup health and destinations reported by your hub." /><EmptyState icon="backups" title="No backup proved yet" action={<Link className="om-btn om-btn-primary" to={href.setting('backups')}>Set up backups</Link>}>A backup counts once a restore test has passed. Demo mode has no backup data; connect a real hub to set one up.</EmptyState></>;
  return <LiveBackups key={person} token={token} person={person} owner={principal?.role === 'owner'} />;
}

function EmergencyKit() {
  const { api } = useSignedIn();
  const status = usePoll(async () => api.kitState?.(), 0);
  if (!api.kitState) return null;
  return <Load res={status} what="Loading the emergency kit">{(state) => {
    const kit = state && recoveryKit(api, state);
    return kit && <RecoveryKit kit={kit} allowReplacement onConfirmed={() => void status.reload()} />;
  }}</Load>;
}

function LiveBackups({ token, person, owner }: { token: string; person: string; owner: boolean }) {
  const sdk = useGateway(token);
  const status = usePoll(async () => backupStatus(await read(sdk, '/v1/backups/status')), 30_000);
  const targets = usePoll(async () => rows(await read(sdk, '/v1/backups/destinations')), 30_000);
  const runs = usePoll(async () => rows(await read(sdk, '/v1/backups/runs')), 15_000);
  const [open, setOpen] = useState(false);
  const [openRun, setOpenRun] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [expired, setExpired] = useState(false);
  const sending = useRef(false);
  const attempt = useRef(pendingBackups.get(person));
  const [receipt, setReceipt] = useState<{ id: string; state: string }>();
  const [error, setError] = useState(attempt.current ? 'An earlier reply was not confirmed. Retry the same request; it may already have been filed.' : '');
  const send = async () => {
    if (sending.current) return;
    sending.current = true; setBusy(true); setError('');
    const pending = attempt.current ??= { key: uuid4(), body: { scope: 'box', approve: false, expires_at: new Date(sdk.hubNow() + 24 * 60 * 60 * 1000).toISOString() } };
    pendingBackups.set(person, pending);
    try {
      const action = object(await sdk.call<unknown>({ method: 'POST', path: '/v1/backups/runs', body: pending.body, retry: true, headers: { 'Idempotency-Key': pending.key } }));
      if (typeof action.id !== 'string' || !action.id.trim() || action.type !== 'backup.run'
        || action.idempotency_key !== pending.key || object(action.params).scope !== 'box'
        || typeof action.expires_at !== 'string' || Date.parse(action.expires_at) !== Date.parse(pending.body.expires_at ?? '')
        || typeof action.state !== 'string' || !['requested', 'awaiting_approval', 'accepted', 'dispatched', 'succeeded', 'failed', 'cancelled', 'expired', 'outcome_unknown'].includes(action.state)) {
        throw new Error('The hub returned an incomplete or mismatched request reply');
      }
      setReceipt({ id: action.id, state: action.state });
      attempt.current = undefined; setOpen(false);
      pendingBackups.set(person, undefined);
    } catch (e) {
      if (e instanceof OneMindError && e.status === 409 && e.code === 'expired') {
        // The gateway replays existing keys before testing expiry. This refusal confirms
        // the old body cannot create a request. Never rotate identity on a lost reply.
        attempt.current = undefined;
        pendingBackups.set(person, undefined);
        setExpired(true);
        setError('The gateway confirmed the old request has expired. You may explicitly start a new request.');
      } else setError(`${e instanceof Error ? e.message : String(e)}. Retry the same request; it may already have been filed.`);
    }
    finally { sending.current = false; setBusy(false); }
  };
  const refresh = () => { void status.reload(); void targets.reload(); void runs.reload(); };
  return <div className="dash-stack">
    <PageHeader title="Backups" lede="Backup health and destinations reported by your hub." />
    <Button variant="secondary" onClick={refresh}>Refresh backups</Button>
    <Button onClick={() => setOpen(true)}>Request backup</Button>
    {receipt && <p role="status">Request {receipt.id}: {receipt.state}. No approval was sent. <Link to={href.approval(receipt.id)}>Open request in Approvals</Link></p>}
    <Dialog role="alertdialog" open={open} onClose={() => { if (!busy) setOpen(false); }} title="Request a whole-box backup" description="Nothing runs until the owner approves. This files a request for the configured backup destination, not an approval." actions={expired
      ? <Button onClick={() => { setExpired(false); setError(''); }}>Start a new request</Button>
      : <Button disabled={busy} onClick={() => void send()}>{busy ? 'Sending request…' : error ? 'Retry same request' : 'Send request'}</Button>}>
      <p>Scope: whole box. The gateway checks setup and backup permissions.</p>
      {error && <p role="alert">{error}</p>}
    </Dialog>
    {[status, targets, runs].some((r) => r.error && r.data !== undefined) && <p role="status">Could not refresh. Showing previously fetched backup data; refresh to check again.</p>}
    <Load res={status} what="Loading backup health">{(s) => <Card as="article" title="Backup health" variant="sunken">
      <StatusPill tone="neutral" label={text(s.health)} />
      {typeof s.reason === 'string' && <p>{s.reason}</p>}
      <dl className="om-facts">
        <div><dt>Last successful backup</dt><dd>{text(s.last_success_at, 'No successful run reported')}</dd></div>
        <div><dt>Most recent verified restore</dt><dd>{text(s.last_verified_restore_at, 'Not verified')}</dd></div>
        <div><dt>Next run</dt><dd>{text(s.next_run_at, 'Not scheduled')}</dd></div>
        <div><dt>Box protection</dt><dd>{text(object(object(s.badges).box).state)}</dd></div>
      </dl>
    </Card>}</Load>
    <Load res={targets} what="Loading backup destinations">{(items) => <Card title="Backup destinations">
      {items.length === 0 ? <p>No backup destinations configured.</p> : <ul>{items.map((d) => {
        const id = text(d.id);
        const reported = rows(status.data?.destinations ?? []).find((x) => x.id === d.id);
        const last = runs.data?.filter((r) => r.destination_id === d.id).sort((a, b) => Date.parse(text(b.started_at, '')) - Date.parse(text(a.started_at, '')))[0];
        return <DestinationItem key={id} sdk={sdk} owner={owner} onOpenRun={setOpenRun} onFiled={refresh}
          dest={{ id, label: text(d.label), kind: text(d.kind), primary: d.primary === true, appendOnly: d.append_only === true }}
          status={reported?.status} lastSuccess={reported?.last_success_at} lastRun={last} nextRun={status.data?.next_run_at} />;
      })}</ul>}
      <DestinationForm sdk={sdk} />
    </Card>}</Load>
    <Card as="section" title="What a restore covers today">
      <p>This box restores one app at a time: all of its data, or one folder or file inside it, from a restore point below. It can also restore an app from another box’s backup. Each restore waits for the owner’s approval.</p>
      <p>Restoring the whole box in one step (its settings, every app and the app platform together) is not on this image yet. If the box is lost, set up a new box with the same backup destination and restore each app.</p>
    </Card>
    <RestoreSection sdk={sdk} />
    {owner && <EmergencyKit />}
    {owner && targets.data && <KitAttach sdk={sdk} destinations={targets.data.flatMap((d) => (typeof d.id === 'string' ? [{ id: d.id, label: text(d.label, d.id) }] : []))} />}
    {owner && <BoxBundle sdk={sdk} />}
    {owner && <GithubIssuesBackup client={sdk} />}
    {targets.data && <OtherBoxRestore sdk={sdk} destinations={targets.data.flatMap((d) => (typeof d.id === 'string' ? [{ id: d.id, label: text(d.label, d.id) }] : []))} />}
    {owner && targets.data && <Card title="Find a whole-box copy (fresh box only)"><FindCopy sdk={sdk} destinations={targets.data.flatMap((d) => (typeof d.id === 'string' ? [{ id: d.id, label: text(d.label, d.id) }] : []))} /></Card>}
    <VerificationsSection sdk={sdk} />
    <ContentSection sdk={sdk} owner={owner} />
    <Load res={runs} what="Loading backup runs">{(items) => <Card title="Backup runs">
      {items.length === 0 ? <p>No backup runs reported.</p> : <ul>{items.map((r) => <li key={text(r.id)}><StatusPill tone={stateWord(r.state).tone} label={stateWord(r.state).word} /> {typeof r.started_at === 'string' ? `Started ${when(r.started_at)}` : 'Backup run'}{typeof r.finished_at === 'string' ? ` · finished ${when(r.finished_at)}` : ''}{typeof r.error === 'string' && r.error ? ` · ${r.error}` : ''}{' '}
        <Button size="sm" variant="ghost" onClick={() => setOpenRun(text(r.id))} aria-label={`Details of the run ${typeof r.started_at === 'string' ? `from ${when(r.started_at)}` : ''}`}>Details</Button></li>)}</ul>}
    </Card>}</Load>
    {openRun && <RunDetail sdk={sdk} id={openRun} onClose={() => setOpenRun(undefined)} />}
  </div>;
}
