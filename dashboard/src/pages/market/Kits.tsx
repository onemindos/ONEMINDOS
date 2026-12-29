// SPDX-License-Identifier: Apache-2.0
// Market 3.0 task 13: kits. A kit is a named set of apps (apps/_bundles/<id>/bundle.json). "Install kit" files one
// kit.install request: every chosen app's own install plan and risks on one card, approved once by the owner, installed
// in order and undone if one app fails. Apps a kit cannot cover (a licence to accept, secrets to type, a Red app) can
// still be requested one by one, each its own reviewed app.install.
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { Button, PageHeader, StatusPill, TableScroll } from '@onemind/ui';
import { ApiError, type Kit, type KitMember } from '../../api/types';
import { useHub } from '../../data/hub';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { useShell } from '../../shell/Shell';
import { StoreTabs } from '../Market';
import { Load } from '../parts';

const RISK_TONE: Record<string, 'ok' | 'warn' | 'bad' | 'neutral'> = { green: 'ok', amber: 'warn', red: 'bad' };
const toInstall = (kit: Kit) => kit.apps.filter((m) => m.installable && m.status === 'not_installed');

function Members({ kit, picked, toggle }: { kit: Kit; picked: Set<string>; toggle: (id: string) => void }) {
  return <TableScroll label={`Apps in ${kit.name}`}><table aria-label={`Apps in ${kit.name}`}>
    <thead><tr><th><span className="om-visually-hidden">Include</span></th><th>App</th><th>Why</th><th>Status</th><th>Tier</th><th>Risk</th></tr></thead>
    <tbody>{kit.apps.map((m: KitMember) => <tr key={m.id}>
      <td>{m.installable && m.status === 'not_installed'
        ? <input type="checkbox" aria-label={`Install ${m.id}`} checked={picked.has(m.id)} onChange={() => toggle(m.id)} /> : null}</td>
      <td>{m.in_catalog ? <a href={href.app(m.id)}>{m.id}{m.optional ? ' (optional)' : ''}</a> : `${m.id}${m.optional ? ' (optional)' : ''}`}</td>
      <td>{m.why}</td>
      <td>{m.in_catalog ? m.status.replace(/_/g, ' ') : 'not in this catalogue'}</td>
      <td>{m.tier ?? '-'}</td>
      <td>{m.risk ? <StatusPill tone={RISK_TONE[m.risk] ?? 'neutral'} label={m.risk} /> : '-'}</td>
    </tr>)}</tbody>
  </table></TableScroll>;
}

function KitCard({ kit, open }: { kit: Kit; open?: boolean }) {
  const { api } = useSignedIn();
  const hub = useHub();
  const shell = useShell();
  const navigate = useNavigate();
  const [picked, setPicked] = useState(() => new Set(toInstall(kit).filter((m) => !m.optional).map((m) => m.id)));
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string>();
  const toggle = (id: string) => setPicked((s) => { const n = new Set(s); if (!n.delete(id)) n.add(id); return n; });
  const blocked = hub.canRequest === 'no' ? 'Your account can look but not request installs. Ask the owner.' : undefined;
  // One kit.install for every chosen app: one card, one approval; the gateway checks each app again at approval.
  const installKit = async () => {
    if (!api.installKit) return;
    setBusy(true);
    setNote(undefined);
    try {
      const action = await api.installKit(kit.id, toInstall(kit).filter((m) => picked.has(m.id)).map((m) => m.id));
      navigate(href.approval(action.id));
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : 'The kit request was not sent.');
    } finally {
      setBusy(false);
    }
  };
  // One reviewed request per app, one at a time: each shows its exact plan and waits in Approvals.
  const install = async () => {
    setBusy(true);
    setNote(undefined);
    let last: string | undefined;
    let sent = 0;
    const ids = toInstall(kit).filter((m) => picked.has(m.id)).map((m) => m.id);
    for (const id of ids) {
      const action = await shell.requestApp('app.install', id);
      if (!action) break;
      last = action;
      sent++;
    }
    setBusy(false);
    if (sent < ids.length) setNote(sent === 0 ? 'No request was sent.' : `${sent} of ${ids.length} requests were sent; the rest were not.`);
    if (last) navigate(href.approval(last));
  };
  return <section aria-label={kit.name}>
    <h2>{open ? kit.name : <a href={href.kit(kit.id)}>{kit.name}</a>} {kit.ready ? <StatusPill tone="ok" label="all installed" /> : null}</h2>
    <p>{kit.description}</p>
    {kit.profiles.length > 0 && <p className="om-hint">For: {kit.profiles.join(', ')}</p>}
    <details open={open}>
      <summary>Details: {kit.apps.length} {kit.apps.length === 1 ? 'app' : 'apps'}</summary>
      <Members kit={kit} picked={picked} toggle={toggle} />
    </details>
    {toInstall(kit).length === 0 ? <p>{kit.ready ? 'Every app in this kit is installed.' : 'No app in this kit can be requested right now.'}</p>
      : <p>{api.installKit && <><Button variant="primary" disabled={busy || picked.size === 0 || !!blocked} onClick={() => void installKit()}>Install kit</Button>{' '}</>}
        <Button disabled={busy || picked.size === 0 || !!blocked} onClick={() => void install()}>{`Request ${picked.size} ${picked.size === 1 ? 'install' : 'installs'}`}</Button>{' '}
        <span className="om-hint">{blocked ?? 'Install kit puts every chosen app and its risks on one card for one approval; if one app fails, the others are removed again. Or request each app on its own.'}</span></p>}
    {note && <p role="status">{note}</p>}
  </section>;
}

function KitDetails({ id }: { id: string }) {
  const { api } = useSignedIn();
  const kit = usePoll(async () => {
    if (!api.kit) throw new Error('Kits cannot be read by this gateway client.');
    return api.kit(id);
  }, 30_000);
  return <>
    <PageHeader title="Kit" lede="Install the kit under one approval, or request each app on its own. Nothing installs until an owner approves." />
    <StoreTabs current="kits" />
    {kit.error?.status === 404 ? <p role="status">This box has no kit called {id}. <a href={href.kits}>See all kits</a>.</p>
      : <Load res={kit} what="Loading kit">{(k) => <KitCard kit={k} open />}</Load>}
  </>;
}

export function Kits() {
  const { api } = useSignedIn();
  const { kitId } = useParams();
  const kits = usePoll(async () => {
    if (kitId) return [];
    if (!api.kits) throw new Error('Kits cannot be read by this gateway client.');
    return api.kits();
  }, 30_000);
  if (kitId) return <KitDetails id={kitId} />;
  return <>
    <PageHeader title="Kits" lede="Sets of apps that belong together. Install a kit under one approval, or request each app on its own. Nothing installs until an owner approves." />
    <StoreTabs current="kits" />
    <Load res={kits} what="Loading kits">{(rows) => rows.length === 0
      ? <p>No kit is on this box's catalogue yet.</p>
      : <>{rows.map((k) => <KitCard key={k.id} kit={k} />)}</>}</Load>
  </>;
}
