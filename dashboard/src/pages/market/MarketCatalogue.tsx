// SPDX-License-Identifier: Apache-2.0
// Market 2.0 (M2-6, #1515): the signed catalogue of upstream references (every app the OS image or the signed
// channel offers, with the registry reference, tag and digest of each image) and the update proposals. Proposing
// files app.update requests that the owner reviews in Approvals; nothing is ever applied from this screen.
import { useState } from 'react';
import { Button, EmptyState, PageHeader, StatusPill } from '@onemind/ui';
import { errorText, useHub } from '../../data/hub';
import { proposeUpdates, readCatalogue, readUpdates, type ProposeResult } from '../../data/marketCatalogue';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { Load } from '../parts';
import { MarketLayout } from './MarketSidebar';

const short = (digest: string | null | undefined) => (digest ? digest.replace('sha256:', '').slice(0, 12) : 'no digest');

export function MarketCatalogue() {
  const { token, mock, canDecide } = useSignedIn();
  return (
    <MarketLayout current="catalogue">
      <PageHeader title="Signed catalogue" lede="Where each app comes from: the signed upstream references this box checks for new versions. Proposing an update files a request. An owner reviews it in Approvals; nothing is applied from here." />
      {mock ? <p role="status">Connect to a real hub to see the signed catalogue. Demo mode has none.</p> : <Live token={token} owner={canDecide === 'yes'} />}
    </MarketLayout>
  );
}

function Live({ token, owner }: { token: string; owner: boolean }) {
  const client = useGateway(token);
  const hub = useHub();
  const catalogue = usePoll(() => readCatalogue(client), 60_000);
  const updates = usePoll(() => readUpdates(client), 60_000);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ProposeResult>();
  const [failed, setFailed] = useState<string>();
  const pageFor = (id: string) => hub.apps.data?.some((a) => a.id === id);

  const propose = async () => {
    setBusy(true); setFailed(undefined); setResult(undefined);
    try { setResult(await proposeUpdates(client)); await updates.reload(); } catch (e) { setFailed(`Could not propose updates: ${errorText(e).message}`); } finally { setBusy(false); }
  };

  return (
    <div className="dash-stack">
      <section aria-labelledby="mkt-updates-h">
        <h2 id="mkt-updates-h">Update proposals</h2>
        <Load res={updates} what="Loading update proposals">{(rows) => <>
          {rows.length === 0
            ? <EmptyState icon="updates" title="No updates to propose" command="onemind market updates"><p>Every installed app matches the signed catalogue.</p></EmptyState>
            : <ul aria-label="Update proposals">{rows.map((u) => <li key={u.app_id}>
              <a href={href.app(u.app_id)}>{u.name}</a> · {u.from_version ?? 'unknown version'} to {u.to_version ?? 'unknown version'} · signed by {u.signed_by}{' '}
              <StatusPill tone={u.verdict === 'ready' ? 'ok' : 'bad'} label={u.verdict === 'ready' ? 'Ready' : 'Blocked'} />
              {u.verdict === 'blocked' && u.reason ? <> · {u.reason}</> : null}
              {u.action_id ? <> · <a href={href.approval(u.action_id)}>Request waiting in Approvals</a></> : null}
            </li>)}</ul>}
          {owner
            ? <p><Button disabled={busy || rows.every((u) => u.verdict !== 'ready' || !!u.action_id)} onClick={() => void propose()}>Propose updates now</Button> <span className="om-hint">Files one request per ready app. An owner approves each one.</span></p>
            : <p className="om-hint">Only an owner can file update proposals.</p>}
        </>}</Load>
        {failed && <p className="om-note om-tone-bad" role="alert">{failed}</p>}
        {result && <div role="status">
          {result.filed.length === 0 && result.skipped.length === 0 && <p>Nothing to propose.</p>}
          {result.filed.length > 0 && <ul aria-label="Filed requests">{result.filed.map((f) => <li key={f.action_id}>{f.app_id}: request filed. <a href={href.approval(f.action_id)}>Review in Approvals</a></li>)}</ul>}
          {result.skipped.length > 0 && <ul aria-label="Skipped apps">{result.skipped.map((s) => <li key={s.app_id}>{s.app_id}: skipped, {s.reason}</li>)}</ul>}
        </div>}
      </section>
      <section aria-labelledby="mkt-cat-h">
        <h2 id="mkt-cat-h">Upstream references</h2>
        <Load res={catalogue} what="Loading the signed catalogue">{(rows) => rows.length === 0
          ? <EmptyState icon="apps" title="The signed catalogue is empty" command="onemind market catalogue"><p>This box has no signed references yet.</p></EmptyState>
          : <ul aria-label="Signed catalogue">{rows.map((c) => <li key={c.id}>
            <strong>{pageFor(c.id) ? <a href={href.app(c.id)}>{c.name}</a> : c.name}</strong> · {c.version ?? 'no version'} · {c.licence ?? 'licence not reported'} ({c.licence_class}) · signed by {c.signed_by}
            {c.images.length > 0 && <ul aria-label={`Images of ${c.name}`}>{c.images.map((i) => <li key={`${i.ref}:${i.tag ?? ''}:${i.digest ?? ''}`}><code>{i.ref}{i.tag ? `:${i.tag}` : ''}</code> · {short(i.digest)}</li>)}</ul>}
          </li>)}</ul>}</Load>
      </section>
    </div>
  );
}
